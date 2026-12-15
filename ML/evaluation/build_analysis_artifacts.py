"""Build the versioned offline analysis artifacts for one model release.

Outputs, under ``ML/artifacts/analysis/<version>/``:

  ood_reference.json   training feature statistics, window OOD cutoff, the
                       confidence scale, and the file names used by the API
  shap_background.npz  deterministic training-split background windows
  transition_model.json action-conditioned one-hour transition coefficients
  evaluation_v1.json   offline policy evaluation (WIS, agreement, safety,
                       robustness, shift and ablations)

Nothing here retrains or modifies the released model. Inputs are the frozen
trajectories and ``splits.json``; the model is loaded through the same verified
bundle the API uses.

Run with the ML virtual environment (pandas/pyarrow/torch/sklearn):

    ML\\venv\\Scripts\\python.exe ML\\evaluation\\build_analysis_artifacts.py

The script is deterministic (fixed seed) and safe to re-run; it rewrites only
its own artifacts directory.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ML_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ML_ROOT.parent
ARTIFACTS = ML_ROOT / "artifacts"
MODELS_ROOT = ARTIFACTS / "models"
TRAJECTORIES = ARTIFACTS / "trajectories.parquet"
SPLITS = ARTIFACTS / "temporal_model" / "splits.json"

sys.path.insert(0, str(ML_ROOT / "models"))

VERSION = "v0.1.0"
SEED = 42
FEATURE_COLUMNS = [
    "map_value",
    "heart_rate",
    "lactate",
    "urine_output",
    "creatinine",
]
NEXT_COLUMNS = [f"next_{name}" for name in FEATURE_COLUMNS]
WINDOW_HOURS = 12
N_ACTIONS = 25
ACTION_GRID = 5
OOD_SAMPLE_WINDOWS = 20000
BACKGROUND_WINDOWS = 64
CONFIDENCE_WINDOWS = 4000
OOD_PERCENTILE = 95.0
REWARD_CONFIG = {
    "map_weight": 0.02,
    "map_clip": 0.5,
    "lactate_weight": 0.3,
    "lactate_clip": 1.0,
    "creatinine_weight": 1.0,
    "creatinine_clip": 1.0,
    "urine_target": 30.0,
    "urine_bonus": 0.1,
    "urine_penalty": -0.1,
    "vasopressor_penalty": 0.02,
    "fluid_penalty": 0.005,
}


def log(message: str) -> None:
    print(f"[analysis] {message}", flush=True)


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
def load_splits() -> dict:
    data = json.loads(SPLITS.read_text(encoding="utf-8"))
    return {
        "seed": int(data.get("seed", SEED)),
        "strategy": data.get("strategy"),
        "subjects": {
            "train": set(int(v) for v in data["subjects"]["train"]),
            "val": set(int(v) for v in data["subjects"]["val"]),
            "test": set(int(v) for v in data["subjects"]["test"]),
        },
    }


def load_trajectories() -> pd.DataFrame:
    columns = [
        "subject_id",
        "stay_id",
        "hour_idx",
        *FEATURE_COLUMNS,
        "iv_fluid_ml",
        "vasopressor_level",
        "iv_fluid_level",
        "action_id",
        *NEXT_COLUMNS,
        "done",
    ]
    frame = pd.read_parquet(TRAJECTORIES, columns=columns)
    frame.sort_values(["stay_id", "hour_idx"], inplace=True, ignore_index=True)
    return frame


class WindowSampler:
    """Deterministic trailing-window sampler matching the training padding rule."""

    def __init__(self, values: np.ndarray, stay_ids: np.ndarray):
        self.values = values.astype(np.float32, copy=False)
        order = np.argsort(stay_ids, kind="stable")
        self.positions = order
        bounds = np.flatnonzero(np.diff(stay_ids[order])) + 1
        self.groups = np.split(order, bounds)
        self.groups = [g for g in self.groups if g.size > 0]
        self.row_counts = np.array([g.size for g in self.groups], dtype=np.float64)
        self.group_of_position = np.empty(len(order), dtype=np.int64)
        for group_index, group in enumerate(self.groups):
            self.group_of_position[group] = group_index

    def _window_at(self, group: np.ndarray, end: int) -> np.ndarray:
        start = max(0, end - WINDOW_HOURS + 1)
        rows = self.values[group[start:end + 1]]
        missing = WINDOW_HOURS - rows.shape[0]
        if missing > 0:
            rows = np.concatenate(
                [np.repeat(rows[:1], missing, axis=0), rows], axis=0
            )
        return rows

    def sample(self, n: int, rng: np.random.Generator) -> np.ndarray:
        stay_pick = rng.choice(
            len(self.groups), size=n, p=self.row_counts / self.row_counts.sum()
        )
        windows = np.empty((n, WINDOW_HOURS, self.values.shape[1]), dtype=np.float32)
        for i, stay_index in enumerate(stay_pick):
            group = self.groups[stay_index]
            windows[i] = self._window_at(group, int(rng.integers(0, group.size)))
        return windows

    def windows_at(self, positions: np.ndarray) -> np.ndarray:
        """Trailing window ending exactly at each row position."""
        windows = np.empty(
            (len(positions), WINDOW_HOURS, self.values.shape[1]), dtype=np.float32
        )
        for i, position in enumerate(positions):
            group = self.groups[self.group_of_position[int(position)]]
            end = int(np.searchsorted(group, int(position)))
            windows[i] = self._window_at(group, end)
        return windows


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------
def load_bundle():
    import torch
    from save_artifact import load_model

    bundle = load_model(VERSION, storage_root=str(MODELS_ROOT))
    log(f"loaded model {bundle.version} (hashes verified)")
    return bundle, torch


def q_values(bundle, torch, windows: np.ndarray, batch: int = 512) -> np.ndarray:
    outputs = []
    bundle.policy.eval()
    bundle.encoder.eval()
    with torch.no_grad():
        for start in range(0, len(windows), batch):
            chunk = windows[start:start + batch]
            embeddings = bundle.embed(chunk, normalize=True)
            outputs.append(bundle.policy(torch.from_numpy(embeddings)).numpy())
    return np.concatenate(outputs, axis=0).astype(np.float32)


# ---------------------------------------------------------------------------
# Rewards (dense component only; the trajectory file has no survival label at
# the terminal hour, so terminal outcome is excluded and documented)
# ---------------------------------------------------------------------------
def dense_reward(rows: pd.DataFrame) -> np.ndarray:
    cfg = REWARD_CONFIG
    map_delta = np.clip(
        cfg["map_weight"] * (rows["next_map_value"].to_numpy() - rows["map_value"].to_numpy()),
        -cfg["map_clip"],
        cfg["map_clip"],
    )
    lactate_delta = np.clip(
        cfg["lactate_weight"] * (rows["lactate"].to_numpy() - rows["next_lactate"].to_numpy()),
        -cfg["lactate_clip"],
        cfg["lactate_clip"],
    )
    creatinine_delta = np.clip(
        cfg["creatinine_weight"] * (rows["creatinine"].to_numpy() - rows["next_creatinine"].to_numpy()),
        -cfg["creatinine_clip"],
        cfg["creatinine_clip"],
    )
    urine = np.where(
        rows["next_urine_output"].to_numpy() >= cfg["urine_target"],
        cfg["urine_bonus"],
        cfg["urine_penalty"],
    )
    vasopressor = -cfg["vasopressor_penalty"] * rows["vasopressor_level"].to_numpy()
    fluid = -cfg["fluid_penalty"] * (rows["iv_fluid_ml"].to_numpy() / 250.0)
    return map_delta + lactate_delta + creatinine_delta + urine + vasopressor + fluid


# ---------------------------------------------------------------------------
# OOD reference, SHAP background, confidence scale
# ---------------------------------------------------------------------------
def build_ood_reference(splits: dict, frame: pd.DataFrame) -> tuple[dict, np.ndarray]:
    train = frame[frame["subject_id"].isin(splits["subjects"]["train"])]
    val = frame[frame["subject_id"].isin(splits["subjects"]["val"])]
    test = frame[frame["subject_id"].isin(splits["subjects"]["test"])]
    stats = {
        name: {
            "mean": float(train[name].mean()),
            "std": float(train[name].std(ddof=0)) or 1.0,
        }
        for name in FEATURE_COLUMNS
    }
    means = np.array([stats[name]["mean"] for name in FEATURE_COLUMNS], dtype=np.float32)
    stds = np.array([stats[name]["std"] for name in FEATURE_COLUMNS], dtype=np.float32)

    def max_abs_z(windows: np.ndarray) -> np.ndarray:
        return np.max(np.abs((windows - means) / stds), axis=(1, 2))

    rng = np.random.default_rng(SEED)
    train_sampler = WindowSampler(
        train[FEATURE_COLUMNS].to_numpy(), train["stay_id"].to_numpy()
    )
    train_windows = train_sampler.sample(OOD_SAMPLE_WINDOWS, rng)
    train_scores = max_abs_z(train_windows)
    threshold = float(np.percentile(train_scores, OOD_PERCENTILE))

    def split_rate(split_frame: pd.DataFrame, count: int) -> tuple[float, int]:
        sampler = WindowSampler(
            split_frame[FEATURE_COLUMNS].to_numpy(), split_frame["stay_id"].to_numpy()
        )
        windows = sampler.sample(count, rng)
        rate = float(np.mean(max_abs_z(windows) > threshold))
        return rate, int(count)

    val_rate, val_n = split_rate(val, 5000)
    test_rate, test_n = split_rate(test, 5000)

    background = train_sampler.sample(BACKGROUND_WINDOWS, rng)

    reference = {
        "artifact_schema": 1,
        "reference_version": "ood_max_abs_z_v1",
        "background_version": "train_windows_seed42_v1",
        "model_version": VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "fit_split": "train",
        "seed": SEED,
        "window_hours": WINDOW_HOURS,
        "feature_columns": FEATURE_COLUMNS,
        "feature_labels": {
            "map_value": "Mean Arterial Pressure",
            "heart_rate": "Heart Rate",
            "lactate": "Lactate",
            "urine_output": "Urine Output",
            "creatinine": "Creatinine",
        },
        "feature_units": {
            "map_value": "mmHg",
            "heart_rate": "beats/min",
            "lactate": "mmol/L",
            "urine_output": "mL/hour",
            "creatinine": "mg/dL",
        },
        "feature_stats": stats,
        "ood_method": "max_abs_training_zscore",
        "threshold_percentile": OOD_PERCENTILE,
        "ood_threshold": round(threshold, 6),
        "train_windows_evaluated": int(OOD_SAMPLE_WINDOWS),
        "validation_ood_rate": round(val_rate, 6),
        "validation_windows_evaluated": val_n,
        "test_ood_rate": round(test_rate, 6),
        "test_windows_evaluated": test_n,
        "confidence_method": "q_margin_logistic_v1",
        "confidence_scale": None,  # filled after scoring
        "background_file": "shap_background.npy",
        "n_actions": N_ACTIONS,
        "action_grid": ACTION_GRID,
        "limitation": (
            "Marginal per-window distance detector, not a density model. The "
            "cutoff is descriptive and should be re-fitted for a new cohort."
        ),
    }
    return reference, background


def fill_confidence_scale(bundle, torch, reference: dict, frame: pd.DataFrame) -> None:
    rng = np.random.default_rng(SEED + 1)
    sampler = WindowSampler(
        frame[FEATURE_COLUMNS].to_numpy(), frame["stay_id"].to_numpy()
    )
    windows = sampler.sample(CONFIDENCE_WINDOWS, rng)
    q = q_values(bundle, torch, windows)
    top2 = np.sort(q, axis=1)[:, -2:]
    margins = top2[:, 1] - top2[:, 0]
    scale = float(np.std(margins, ddof=0)) or 1.0
    reference["confidence_scale"] = round(scale, 6)
    reference["confidence_margin_mean"] = round(float(np.mean(margins)), 6)
    reference["confidence_margin_std"] = round(scale, 6)
    reference["confidence_windows_evaluated"] = int(CONFIDENCE_WINDOWS)
    log(f"confidence scale={scale:.6f} margins mean={np.mean(margins):.6f}")


# ---------------------------------------------------------------------------
# Transition model
# ---------------------------------------------------------------------------
def design_matrix(rows: pd.DataFrame) -> np.ndarray:
    current = rows[FEATURE_COLUMNS].to_numpy(dtype=np.float64)
    actions = rows["action_id"].to_numpy(dtype=np.int64)
    design = np.empty((len(rows), 1 + len(FEATURE_COLUMNS) + N_ACTIONS), dtype=np.float64)
    design[:, 0] = 1.0
    design[:, 1:1 + len(FEATURE_COLUMNS)] = current
    design[:, 1 + len(FEATURE_COLUMNS):] = 0.0
    design[np.arange(len(rows)), 1 + len(FEATURE_COLUMNS) + actions] = 1.0
    return design


def build_transition(train: pd.DataFrame, val: pd.DataFrame) -> dict:
    ridge = 1e-3
    n_features = 1 + len(FEATURE_COLUMNS) + N_ACTIONS
    xtx = np.zeros((n_features, n_features), dtype=np.float64)
    xty = np.zeros((n_features, len(FEATURE_COLUMNS)), dtype=np.float64)

    chunk_size = 100_000
    for start in range(0, len(train), chunk_size):
        chunk = train.iloc[start:start + chunk_size]
        design = design_matrix(chunk)
        delta = (
            chunk[NEXT_COLUMNS].to_numpy(dtype=np.float64)
            - chunk[FEATURE_COLUMNS].to_numpy(dtype=np.float64)
        )
        xtx += design.T @ design
        xty += design.T @ delta

    xtx.flat[:: n_features + 1] += ridge
    coefficients = np.linalg.solve(xtx, xty)

    sample = val.iloc[:100_000]
    predicted = design_matrix(sample) @ coefficients + sample[FEATURE_COLUMNS].to_numpy()
    actual = sample[NEXT_COLUMNS].to_numpy()
    residual = predicted - actual
    metrics = {}
    for index, name in enumerate(FEATURE_COLUMNS):
        metrics[name] = {
            "mae": round(float(np.mean(np.abs(residual[:, index]))), 6),
            "rmse": round(float(np.sqrt(np.mean(residual[:, index] ** 2))), 6),
        }
    persistence = np.abs(
        sample[FEATURE_COLUMNS].to_numpy() - sample[NEXT_COLUMNS].to_numpy()
    ).mean(axis=0)
    metrics["persistence_mae"] = {
        name: round(float(persistence[index]), 6)
        for index, name in enumerate(FEATURE_COLUMNS)
    }
    metrics["validation_rows"] = int(len(sample))
    metrics["train_rows"] = int(len(train))
    metrics["ridge_penalty"] = ridge

    return {
        "artifact_schema": 1,
        "model_version": VERSION,
        "transition_version": "ridge_linear_action_v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "fitted_on": "train split",
        "feature_columns": FEATURE_COLUMNS,
        "n_actions": N_ACTIONS,
        "action_grid": ACTION_GRID,
        "design": "intercept + current features + one-hot(action_id)",
        "coefficients": {
            name: [float(value) for value in coefficients[:, index]]
            for index, name in enumerate(FEATURE_COLUMNS)
        },
        "metrics": metrics,
        "limitation": (
            "One-hour linear statistical transition. It is not a mechanistic "
            "model and its rollouts are illustrative, not clinical predictions."
        ),
    }


# ---------------------------------------------------------------------------
# Offline evaluation
# ---------------------------------------------------------------------------
def reward_vector(rows: pd.DataFrame) -> np.ndarray:
    return dense_reward(rows)


def levels_from_action(action_ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return action_ids // ACTION_GRID, action_ids % ACTION_GRID


def policy_safety_mask(action_ids: np.ndarray, baseline: np.ndarray, limit: int = 2) -> np.ndarray:
    iv, vaso = levels_from_action(action_ids)
    base_iv, base_vaso = levels_from_action(baseline)
    return (np.abs(iv - base_iv) <= limit) & (np.abs(vaso - base_vaso) <= limit)


def sample_test_rows(test: pd.DataFrame, count: int, rng: np.random.Generator) -> pd.DataFrame:
    if len(test) <= count:
        return test.copy()
    index = np.sort(rng.choice(len(test), size=count, replace=False))
    return test.iloc[index].copy()


def evaluate(bundle, torch, splits: dict, frame: pd.DataFrame) -> dict:
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    rng = np.random.default_rng(SEED + 7)
    train = frame[frame["subject_id"].isin(splits["subjects"]["train"])]
    test = frame[frame["subject_id"].isin(splits["subjects"]["test"])].copy()
    test["prev_action_id"] = (
        test.groupby("stay_id")["action_id"]
        .shift(1)
        .fillna(test["action_id"])
        .astype(np.int64)
    )

    # Behaviour model: multinomial logistic on standardised current features.
    behaviour_train = train.sample(
        n=min(150_000, len(train)), random_state=SEED
    )
    scaler = StandardScaler().fit(behaviour_train[FEATURE_COLUMNS].to_numpy())
    classifier = LogisticRegression(
        max_iter=600, n_jobs=-1, random_state=SEED
    )
    classifier.fit(
        scaler.transform(behaviour_train[FEATURE_COLUMNS].to_numpy()),
        behaviour_train["action_id"].to_numpy(),
    )
    log("behaviour model fitted")

    evaluation_rows = sample_test_rows(test, 60_000, rng)
    sampler = WindowSampler(
        test[FEATURE_COLUMNS].to_numpy(), test["stay_id"].to_numpy()
    )
    selected_positions = test.index.get_indexer(evaluation_rows.index)
    windows = sampler.windows_at(selected_positions)
    q = q_values(bundle, torch, windows)
    greedy = np.argmax(q, axis=1).astype(np.int64)
    top2 = np.sort(q, axis=1)[:, -2:]
    margins = top2[:, 1] - top2[:, 0]

    features = scaler.transform(evaluation_rows[FEATURE_COLUMNS].to_numpy())
    behaviour_probs = classifier.predict_proba(features)
    classes = classifier.classes_.astype(np.int64)
    class_index = {int(value): index for index, value in enumerate(classes)}
    observed = evaluation_rows["action_id"].to_numpy(dtype=np.int64)
    observed_index = np.array([class_index[int(value)] for value in observed])
    mu_observed = np.clip(behaviour_probs[np.arange(len(observed)), observed_index], 1e-6, 1.0)

    rewards = reward_vector(evaluation_rows)

    def epsilon_policy(epsilon: float) -> np.ndarray:
        # Epsilon-greedy: greedy action with probability 1-epsilon plus the
        # uniform share, every other action with epsilon / N.
        probs = np.full(len(observed), epsilon / N_ACTIONS, dtype=np.float64)
        probs[observed == greedy] += 1.0 - epsilon
        return np.clip(probs, 0.0, 1.0)

    def wis(epsilon: float) -> dict:
        target_prob = epsilon_policy(epsilon)
        weights = target_prob / mu_observed
        weight_sum = float(np.sum(weights))
        ess = float(weight_sum ** 2 / np.sum(weights ** 2)) if weight_sum > 0 else 0.0
        coverage = float(np.mean(mu_observed >= 1e-3))
        value = float(np.sum(weights * rewards) / weight_sum) if weight_sum > 0 else None
        return {
            "epsilon": epsilon,
            "value": round(value, 6) if value is not None else None,
            "ess": round(ess, 2),
            "ess_fraction": round(ess / len(weights), 6),
            "max_weight": round(float(weights.max()), 4),
            "coverage": round(coverage, 6),
            "supported": bool(
                weight_sum > 0 and ess / len(weights) >= 0.05 and coverage >= 0.5
            ),
            "n": int(len(weights)),
        }

    wis_runs = [wis(value) for value in (0.0, 0.05, 0.1, 0.2)]
    primary = wis_runs[2]

    greedy_match = greedy == observed
    deterministic = {
        "agreement_rate": round(float(np.mean(greedy_match)), 6),
        "n": int(len(greedy)),
        "mean_reward_on_match": round(float(np.mean(rewards[greedy_match])), 6)
        if greedy_match.any()
        else None,
        "mean_reward_on_mismatch": round(float(np.mean(rewards[~greedy_match])), 6)
        if (~greedy_match).any()
        else None,
        "note": (
            "Observed-action agreement is a descriptive behaviour-cloning check, "
            "not an unbiased policy value. The terminal survival term is absent "
            "from the trajectory file, so rewards are dense only."
        ),
    }

    baseline = evaluation_rows["prev_action_id"].to_numpy(dtype=np.int64)
    safety_mask = policy_safety_mask(greedy, baseline)
    safe_greedy = greedy.copy()
    replaced = 0
    for index in np.flatnonzero(~safety_mask):
        candidates = np.argsort(-q[index])
        for action in candidates:
            if policy_safety_mask(np.array([action]), np.array([baseline[index]]))[0]:
                safe_greedy[index] = int(action)
                replaced += 1
                break

    def policy_value(policy_actions: np.ndarray, epsilon: float = 0.1) -> float:
        probs = np.full(len(observed), epsilon / N_ACTIONS, dtype=np.float64)
        probs[observed == policy_actions] += 1.0 - epsilon
        weights = probs / mu_observed
        return float(np.sum(weights * rewards) / np.sum(weights))

    safety["value_without_filter"] = round(policy_value(greedy), 6)
    safety["value_with_filter"] = round(policy_value(safe_greedy), 6)
    safety = {
        "max_level_jump": 2,
        "baseline": "previous action in the same test stay (first hour uses its own action)",
        "flagged_fraction": round(float(np.mean(~safety_mask)), 6),
        "replaced_fraction": round(float(replaced / len(greedy)), 6),
        "value_without_filter": None,
        "value_with_filter": None,
        "n": int(len(greedy)),
        "note": "Level-jump discontinuity check applied to the greedy action.",
    }

    # Robustness: action stability under Gaussian noise at 5% of the training
    # feature standard deviation, and under single-feature drop to the median.
    stats = {
        name: {
            "mean": float(train[name].mean()),
            "std": float(train[name].std(ddof=0)) or 1.0,
            "median": float(train[name].median()),
        }
        for name in FEATURE_COLUMNS
    }
    noise_rng = np.random.default_rng(SEED + 11)
    noisy = windows.copy()
    for index, name in enumerate(FEATURE_COLUMNS):
        noisy[:, :, index] += noise_rng.normal(
            0.0, 0.05 * stats[name]["std"], size=(len(noisy), WINDOW_HOURS)
        ).astype(np.float32)
    noisy_actions = np.argmax(q_values(bundle, torch, noisy), axis=1)
    stability = float(np.mean(noisy_actions == greedy))

    drop_stability = {}
    for index, name in enumerate(FEATURE_COLUMNS):
        dropped = windows.copy()
        dropped[:, :, index] = stats[name]["median"]
        dropped_actions = np.argmax(q_values(bundle, torch, dropped), axis=1)
        drop_stability[name] = round(float(np.mean(dropped_actions == greedy)), 6)

    robustness = {
        "noise_sigma_fraction": 0.05,
        "action_stability_noise": round(stability, 6),
        "action_stability_feature_dropped": drop_stability,
        "n": int(len(windows)),
        "note": "Stability is descriptive; it does not validate clinical safety.",
    }

    # Shift: OOD rate and reward association on the test sample.
    reference = json.loads(
        (ARTIFACTS / "analysis" / VERSION / "ood_reference.json").read_text(encoding="utf-8")
    )
    means = np.array(
        [reference["feature_stats"][name]["mean"] for name in FEATURE_COLUMNS], dtype=np.float32
    )
    stds = np.array(
        [reference["feature_stats"][name]["std"] for name in FEATURE_COLUMNS], dtype=np.float32
    )
    ood_scores = np.max(np.abs((windows - means) / stds), axis=(1, 2))
    ood = ood_scores > float(reference["ood_threshold"])
    shift = {
        "threshold": reference["ood_threshold"],
        "ood_fraction": round(float(np.mean(ood)), 6),
        "mean_reward_in_distribution": round(float(np.mean(rewards[~ood])), 6)
        if (~ood).any()
        else None,
        "mean_reward_ood": round(float(np.mean(rewards[ood])), 6)
        if ood.any()
        else None,
        "agreement_in_distribution": round(float(np.mean(greedy_match[~ood])), 6)
        if (~ood).any()
        else None,
        "agreement_ood": round(float(np.mean(greedy_match[ood])), 6)
        if ood.any()
        else None,
        "n_ood": int(ood.sum()),
    }

    ablations = {
        "epsilon_sweep": [
            {
                "epsilon": run["epsilon"],
                "ess_fraction": run["ess_fraction"],
                "value": run["value"],
            }
            for run in wis_runs
        ],
        "safety_filter": {
            "flagged_fraction": safety["flagged_fraction"],
            "replaced_fraction": safety["replaced_fraction"],
            "value_without_filter": safety["value_without_filter"],
            "value_with_filter": safety["value_with_filter"],
        },
        "confidence_penalty": {
            "note": "OOD confidence multiplier is applied at serving time only; it does not change the action."
        },
    }

    metrics = {
        "wis": primary,
        "wis_runs": wis_runs,
        "deterministic_match": deterministic,
        "safety": safety,
        "robustness": robustness,
        "shift": shift,
        "ablations": ablations,
        "q_summary": {
            "mean_max_q": round(float(np.mean(np.max(q, axis=1))), 6),
            "mean_q_margin": round(float(np.mean(margins)), 6),
            "greedy_action_share": {
                str(int(action)): round(float(np.mean(greedy == action)), 6)
                for action in np.unique(greedy)
            },
        },
    }

    supported = primary["supported"]
    status = "complete" if supported else "insufficient_support"
    limitations = (
        "Offline, model-based evaluation on the held-out test subjects. The "
        "behaviour model is a multinomial logistic fit on current features; it "
        "cannot fully capture the logging policy, so importance weights are "
        "approximate and the WIS estimate is reported with its effective sample "
        "size. Rewards are dense only: the trajectory file has no survival "
        "label at the terminal hour. No causal or clinical-utility claim is made."
    )
    if not supported:
        limitations += (
            " The primary WIS estimate did not meet the minimum effective sample "
            "size and behaviour-policy coverage, so it is reported as "
            "insufficient support rather than a point estimate."
        )
    return {
        "model_version": VERSION,
        "split_id": "test_subject_split_seed42",
        "evaluator_version": "offline_policy_eval_v1",
        "status": status,
        "config": {
            "seed": SEED,
            "split_strategy": splits["strategy"],
            "test_rows": int(len(evaluation_rows)),
            "window_hours": WINDOW_HOURS,
            "primary_epsilon": 0.1,
            "behaviour_model": "multinomial_logistic_regression",
            "behaviour_train_rows": int(len(behaviour_train)),
            "ood_reference_version": reference["reference_version"],
            "reward": REWARD_CONFIG,
            "minimum_ess_fraction": 0.05,
            "minimum_coverage": 0.5,
        },
        "metrics": metrics,
        "limitations": limitations,
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    output_dir = ARTIFACTS / "analysis" / VERSION
    output_dir.mkdir(parents=True, exist_ok=True)

    splits = load_splits()
    frame = load_trajectories()
    log(f"trajectories rows={len(frame):,}")

    reference, background = build_ood_reference(splits, frame)
    bundle, torch = load_bundle()
    train_frame = frame[frame["subject_id"].isin(splits["subjects"]["train"])]
    fill_confidence_scale(bundle, torch, reference, train_frame)

    np.save(output_dir / reference["background_file"], background.astype(np.float32))
    (output_dir / "ood_reference.json").write_text(
        json.dumps(reference, indent=2), encoding="utf-8"
    )
    log(f"wrote OOD reference and background {background.shape}")

    val_frame = frame[frame["subject_id"].isin(splits["subjects"]["val"])]
    transition = build_transition(train_frame, val_frame)
    (output_dir / "transition_model.json").write_text(
        json.dumps(transition, indent=2), encoding="utf-8"
    )
    log("wrote transition model")

    evaluation = evaluate(bundle, torch, splits, frame)
    (output_dir / "evaluation_v1.json").write_text(
        json.dumps(evaluation, indent=2), encoding="utf-8"
    )
    log(f"wrote evaluation status={evaluation['status']}")
    print(json.dumps(evaluation["metrics"], indent=2))


if __name__ == "__main__":
    main()
