"""
CuraSense — Phase 5: Train the Offline DRL Policy (CQL)
=======================================================

Trains a discrete-action, dueling Q-network with Conservative Q-Learning (CQL)
on the Phase 3 historical trajectories.  Historical data only: the policy never
interacts with a live patient.

State:
  - Frozen Phase 4 LSTM encoder output (64-dim) over the trailing 12 hourly
    states.  The encoder is NOT fine-tuned here.

Action:
  - 25 discrete actions from ML/artifacts/action_space.json
    (action_id = iv_fluid_level * 5 + vasopressor_level).

Reward:
  - ML/data_prep/reward_function.py, shaping confirmed before implementation.

Algorithm (documented choice: CQL, with a dueling head):
  - TD target uses double-DQN action selection from the online network and
    evaluation from the target network.
  - Loss = MSE(Q(s,a), y) + alpha * (logsumexp_a Q(s,·) - Q(s,a))
    The second term is the discrete CQL penalty; it lowers Q-values for
    actions the behaviour data does not support, which is what makes offline
    training safe against over-estimation.

CPU-only design:
  - Embeddings are computed once with the frozen encoder and cached as float16
    (317 MB) instead of being recomputed every epoch.
  - Bounded transitions per epoch, fixed validation subset, early stopping.

Outputs (default ML/artifacts/drl_policy/):
    policy.pt, policy_config.json, reward.json, preprocessing_stats.json,
    training_config.json, history.csv, metrics.json, loss_curve.svg,
    recommendation_demo.json, state_embeddings.f16.npy (+ .json sidecar)

Usage (from the repo root):
    ML\\venv\\Scripts\\python.exe ML\\models\\train_drl.py
    ML\\venv\\Scripts\\python.exe ML\\models\\train_drl.py --smoke-test
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import sys
import time
from dataclasses import asdict

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
DATA_PREP_DIR = os.path.join(ML_DIR, "data_prep")
for path in (SCRIPT_DIR, DATA_PREP_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

from preprocessing import FEATURE_COLUMNS, save_feature_stats  # noqa: E402
from reward_function import compute_rewards, reward_metadata  # noqa: E402
from temporal_model import load_encoder  # noqa: E402
from drl_policy import (  # noqa: E402
    DuelingQNetwork,
    PolicyConfig,
    action_to_levels,
    count_parameters,
    recommend_action,
    save_policy,
)

TRAJECTORY_PATH = os.path.join(ML_DIR, "artifacts", "trajectories.parquet")
ENCODER_PATH = os.path.join(ML_DIR, "artifacts", "temporal_model", "encoder.pt")
SPLITS_PATH = os.path.join(ML_DIR, "artifacts", "temporal_model", "splits.json")
ACTION_SPACE_PATH = os.path.join(ML_DIR, "artifacts", "action_space.json")
DEFAULT_OUTPUT_DIR = os.path.join(ML_DIR, "artifacts", "drl_policy")
DEFAULT_MIMIC_PATH = os.path.normpath(
    os.path.join(ML_DIR, "..", "data", "mimic-iv-3.1", "mimic-iv-3.1")
)
MIMIC_DATA_PATH = os.environ.get("MIMIC_DATA_PATH") or DEFAULT_MIMIC_PATH

NEXT_FEATURES = [f"next_{c}" for c in FEATURE_COLUMNS]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train the CuraSense offline DRL policy (CQL, CPU).")
    parser.add_argument("--trajectories", default=TRAJECTORY_PATH)
    parser.add_argument("--encoder", default=ENCODER_PATH)
    parser.add_argument("--splits", default=SPLITS_PATH)
    parser.add_argument("--action-space", default=ACTION_SPACE_PATH)
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--mimic-path", default=MIMIC_DATA_PATH)
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=512)
    parser.add_argument("--learning-rate", type=float, default=1e-3)
    parser.add_argument("--weight-decay", type=float, default=0.0)
    parser.add_argument("--gamma", type=float, default=0.99)
    parser.add_argument("--cql-alpha", type=float, default=0.5)
    parser.add_argument("--hidden-size", type=int, default=256)
    parser.add_argument("--target-update", type=int, default=500)
    parser.add_argument("--grad-clip", type=float, default=10.0)
    parser.add_argument("--max-train-transitions", type=int, default=300_000)
    parser.add_argument("--max-val-transitions", type=int, default=50_000)
    parser.add_argument("--max-test-transitions", type=int, default=100_000)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--embedding-batch-size", type=int, default=8192)
    parser.add_argument("--num-threads", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--smoke-test", action="store_true")
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
def set_seed(seed: int) -> None:
    np.random.seed(seed)
    torch.manual_seed(seed)


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_trajectories(path: str) -> pd.DataFrame:
    if not os.path.isfile(path):
        sys.exit(f"ERROR: trajectory file not found: {path}\nRun build_trajectories.py first.")
    columns = [
        "subject_id", "stay_id", "hour_idx", "hadm_id",
        *FEATURE_COLUMNS, *NEXT_FEATURES,
        "iv_fluid_ml", "vasopressor_level", "action_id", "done",
    ]
    frame = pd.read_parquet(path, columns=columns)
    frame = frame.sort_values(["stay_id", "hour_idx"]).reset_index(drop=True)

    # Sanity: transitions must stay inside one ICU stay.
    n = len(frame)
    next_positions = np.minimum(np.arange(n, dtype=np.int64) + 1, n - 1)
    next_positions[frame["done"].to_numpy()] = np.arange(n, dtype=np.int64)[frame["done"].to_numpy()]
    same_stay = (
        frame["stay_id"].to_numpy()[next_positions] == frame["stay_id"].to_numpy()
    )
    if not bool(same_stay.all()):
        sys.exit("ERROR: some non-terminal transitions cross ICU stays; rebuild Phase 3 artifacts.")

    print(f"  loaded {n:,} hourly rows, {frame['stay_id'].nunique():,} stays, "
          f"{frame['subject_id'].nunique():,} patients")
    return frame


def load_splits(path: str) -> dict[str, set]:
    if not os.path.isfile(path):
        sys.exit(f"ERROR: split file not found: {path}\nRun train_temporal.py first.")
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    splits = {
        name: set(int(s) for s in payload["subjects"][name])
        for name in ("train", "val", "test")
    }
    assert not (splits["train"] & splits["val"])
    assert not (splits["train"] & splits["test"])
    assert not (splits["val"] & splits["test"])
    return splits


def load_survival(frame: pd.DataFrame, mimic_path: str) -> np.ndarray:
    """Hospital survival label per row, from hosp/admissions.csv.gz (read-only)."""
    if not mimic_path:
        sys.exit("ERROR: MIMIC_DATA_PATH is not set (needed for the mortality label).")
    admissions_path = os.path.join(mimic_path, "hosp", "admissions.csv.gz")
    if not os.path.isfile(admissions_path):
        sys.exit(f"ERROR: admissions table not found: {admissions_path}")

    admissions = pd.read_csv(
        admissions_path, compression="gzip", usecols=["hadm_id", "hospital_expire_flag"]
    )
    admissions["hadm_id"] = pd.to_numeric(admissions["hadm_id"], errors="coerce")
    admissions = admissions.dropna(subset=["hadm_id"]).drop_duplicates("hadm_id")
    expire_map = dict(
        zip(admissions["hadm_id"].astype("int64"), admissions["hospital_expire_flag"])
    )

    flags = frame["hadm_id"].map(expire_map)
    missing = int(flags.isna().sum())
    if missing:
        print(f"  [WARNING] {missing:,} rows had no admissions row; treating them as survived")
    survived = (flags.fillna(0).to_numpy() == 0)
    print(f"  mortality label joined: {int((~survived).sum()):,} rows from patients who died "
          f"in hospital ({(~survived).mean() * 100:.1f}%)")
    return survived.astype(bool)


# ---------------------------------------------------------------------------
# Embeddings (frozen Phase 4 encoder)
# ---------------------------------------------------------------------------
def compute_stay_starts(stay_ids: np.ndarray) -> np.ndarray:
    """For each row, the row index of the first hour of its stay."""
    unique_stays, first_indices = np.unique(stay_ids, return_index=True)
    order = np.argsort(first_indices)
    unique_stays = unique_stays[order]
    first_indices = first_indices[order]
    mapping = dict(zip(unique_stays.tolist(), first_indices.tolist()))
    return np.array([mapping[s] for s in stay_ids.tolist()], dtype=np.int64)


def embed_rows(
    encoder: nn.Module,
    normalized_states: np.ndarray,
    stay_starts: np.ndarray,
    window: int,
    batch_size: int,
    destination,
) -> None:
    """
    Write one embedding per trajectory row to `destination` (float16 NIfTI-free
    .npy memmap).  Rows with fewer than `window` hours use the same edge
    padding as temporal_model.build_state_window.
    """
    offsets = np.arange(window, dtype=np.int64)
    n = len(normalized_states)

    with torch.no_grad():
        for start in range(0, n, batch_size):
            end = min(start + batch_size, n)
            rows = np.arange(start, end, dtype=np.int64)
            first = stay_starts[rows]
            # Trailing window ending at this row, left-padded when the stay has
            # fewer than `window` hours of history.
            window_start = np.maximum(rows - window + 1, first)
            pad = window - (rows - window_start + 1)
            gather = window_start[:, None] + np.maximum(offsets[None, :] - pad[:, None], 0)
            windows = normalized_states[gather]
            destination[start:end] = encoder(
                torch.from_numpy(windows)
            ).cpu().numpy().astype(np.float16)

            if (start // batch_size + 1) % 50 == 0:
                print(f"    embedded {end:,}/{n:,} rows")


def load_or_compute_embeddings(
    frame: pd.DataFrame,
    encoder_path: str,
    stats: dict,
    output_dir: str,
    window: int,
    batch_size: int,
) -> np.ndarray:
    """
    Cache embeddings keyed by a hash of the encoder checkpoint + row count.
    Returns a read-only float16 memmap.
    """
    cache_path = os.path.join(output_dir, "state_embeddings.f16.npy")
    sidecar_path = os.path.join(output_dir, "state_embeddings.json")
    fingerprint = {
        "encoder_sha256": sha256_of(encoder_path),
        "rows": int(len(frame)),
        "window_hours": int(window),
        "hidden_size": int(stats["hidden_size"]),
        "embedding_format": "trailing-window-v2",
    }

    reusable = False
    if os.path.isfile(cache_path) and os.path.isfile(sidecar_path):
        with open(sidecar_path, "r", encoding="utf-8") as handle:
            reusable = json.load(handle) == fingerprint

    if reusable:
        print(f"  reusing cached embeddings: {cache_path}")
        return np.load(cache_path, mmap_mode="r")

    encoder, payload = load_encoder(encoder_path)
    mean = np.array([stats["stats"][c]["mean"] for c in FEATURE_COLUMNS], dtype=np.float32)
    std = np.array([stats["stats"][c]["std"] or 1.0 for c in FEATURE_COLUMNS], dtype=np.float32)
    std = np.where(std == 0, 1.0, std).astype(np.float32)
    normalized = (frame[FEATURE_COLUMNS].to_numpy(dtype=np.float32) - mean) / std
    stay_starts = compute_stay_starts(frame["stay_id"].to_numpy())

    destination = np.lib.format.open_memmap(
        cache_path, mode="w+", dtype=np.float16, shape=(len(frame), stats["hidden_size"])
    )
    print(f"  computing embeddings with the frozen encoder -> {cache_path}")
    embed_rows(encoder, normalized, stay_starts, window, batch_size, destination)
    destination.flush()
    del destination
    gc.collect()

    with open(sidecar_path, "w", encoding="utf-8") as handle:
        json.dump(fingerprint, handle, indent=2)
    print("  embedding cache written")
    return np.load(cache_path, mmap_mode="r")


# ---------------------------------------------------------------------------
# CQL training
# ---------------------------------------------------------------------------
def evaluate_transitions(
    network: DuelingQNetwork,
    target_network: DuelingQNetwork,
    embeddings: np.ndarray,
    next_index: np.ndarray,
    actions: np.ndarray,
    rewards: np.ndarray,
    done: np.ndarray,
    indices: np.ndarray,
    batch_size: int,
    gamma: float,
) -> dict:
    network.eval()
    td_total = 0.0
    cql_total = 0.0
    q_total = 0.0
    items = 0
    action_counts = np.zeros(network.config.n_actions, dtype=np.int64)
    agreement = 0
    loss_fn = nn.MSELoss(reduction="sum")

    with torch.no_grad():
        for start in range(0, len(indices), batch_size):
            batch = indices[start:start + batch_size]
            s = torch.from_numpy(np.asarray(embeddings[batch], dtype=np.float32))
            s2 = torch.from_numpy(np.asarray(embeddings[next_index[batch]], dtype=np.float32))
            a = torch.from_numpy(actions[batch].astype(np.int64)).unsqueeze(1)
            r = torch.from_numpy(rewards[batch])
            d = torch.from_numpy(done[batch].astype(np.float32))

            q_all = network(s)
            q_sa = q_all.gather(1, a).squeeze(1)

            next_online = network(s2)
            next_actions = next_online.argmax(dim=1, keepdim=True)
            next_q = target_network(s2).gather(1, next_actions).squeeze(1)
            target = r + gamma * (1.0 - d) * next_q

            td = loss_fn(q_sa, target)
            cql = torch.logsumexp(q_all, dim=1).mean() - q_sa.mean()

            count = len(batch)
            td_total += float(td)
            cql_total += float(cql) * count
            q_total += float(q_all.mean()) * count
            items += count
            action_counts += np.bincount(
                q_all.argmax(dim=1).numpy(), minlength=network.config.n_actions
            )
            agreement += int((q_all.argmax(dim=1) == a.squeeze(1)).sum())

    return {
        "td_mse": td_total / max(items, 1),
        "cql_penalty": cql_total / max(items, 1),
        "mean_q": q_total / max(items, 1),
        "n": int(items),
        "greedy_action_counts": action_counts.tolist(),
        "behavior_agreement": agreement / max(items, 1),
    }


def train(args: argparse.Namespace) -> None:
    set_seed(args.seed)
    torch.set_num_threads(max(1, args.num_threads))
    device = torch.device("cpu")

    print("CuraSense — Phase 5: Offline DRL Policy (CQL, CPU)")
    print(f"Device: {device} | torch threads: {torch.get_num_threads()} | seed: {args.seed}")
    print(f"Output: {args.output_dir}")

    os.makedirs(args.output_dir, exist_ok=True)

    print("\n1. Loading Phase 3 trajectories and mortality labels ...")
    frame = load_trajectories(args.trajectories)
    survived = load_survival(frame, args.mimic_path)

    print("\n2. Loading the patient-level split from Phase 4 ...")
    splits = load_splits(args.splits)
    subject_ids = frame["subject_id"].to_numpy()
    split_code = np.zeros(len(frame), dtype=np.int8)  # 0 unassigned, 1 train, 2 val, 3 test
    for code, name in ((1, "train"), (2, "val"), (3, "test")):
        split_code[np.isin(subject_ids, list(splits[name]))] = code
    if (split_code == 0).any():
        sys.exit("ERROR: some patients are not in the Phase 4 split; retrain the temporal model.")

    print("\n3. Loading the frozen Phase 4 encoder and its statistics ...")
    _, encoder_payload = load_encoder(args.encoder)
    encoder_config = encoder_payload["config"]
    stats_payload = encoder_payload["feature_stats"]
    stats = {
        "stats": stats_payload["stats"],
        "hidden_size": int(encoder_config["hidden_size"]),
    }
    window = int(encoder_config["window_hours"])
    print(f"  encoder: {encoder_config['model_type']}, window {window}h, "
          f"embedding {stats['hidden_size']}")

    print("\n4. Preparing state embeddings (cached after the first run) ...")
    embeddings = load_or_compute_embeddings(
        frame, args.encoder, stats, args.output_dir, window, args.embedding_batch_size
    )

    print("\n5. Building rewards and transitions ...")
    actions = frame["action_id"].to_numpy().astype(np.int8)
    iv_fluid_ml = frame["iv_fluid_ml"].to_numpy().astype(np.float32)
    vasopressor_level = frame["vasopressor_level"].to_numpy().astype(np.int8)
    done = frame["done"].to_numpy().astype(bool)

    rewards = compute_rewards(
        current=frame[FEATURE_COLUMNS].to_numpy(dtype=np.float32),
        following=frame[NEXT_FEATURES].to_numpy(dtype=np.float32),
        iv_fluid_ml=iv_fluid_ml,
        vasopressor_level=vasopressor_level,
        done=done,
        survived=survived,
    )

    n = len(frame)
    row_index = np.arange(n, dtype=np.int64)
    next_index = row_index + 1
    next_index[done] = row_index[done]
    next_index = np.minimum(next_index, n - 1)

    print(f"  rewards: mean {rewards.mean():+.4f} | dense mean "
          f"{rewards[~done].mean():+.4f} | terminal mean {rewards[done].mean():+.4f} | "
          f"min {rewards.min():+.2f} | max {rewards.max():+.2f}")

    train_idx = row_index[split_code == 1]
    val_idx = row_index[split_code == 2]
    test_idx = row_index[split_code == 3]
    print(f"  transitions: train {len(train_idx):,} | val {len(val_idx):,} | test {len(test_idx):,}")

    # Free the large dataframe columns that training no longer needs.
    frame = frame[["stay_id", "hour_idx"]].copy()
    gc.collect()

    with open(args.action_space, "r", encoding="utf-8") as handle:
        action_space = json.load(handle)

    config = PolicyConfig(
        embedding_size=int(stats["hidden_size"]),
        hidden_size=args.hidden_size,
        n_actions=int(action_space["n_actions"]),
        action_grid=int(action_space["grid"].split("x")[0]),
        gamma=args.gamma,
        cql_alpha=args.cql_alpha,
        dueling=True,
    )
    network = DuelingQNetwork(config).to(device)
    target_network = DuelingQNetwork(config).to(device)
    target_network.load_state_dict(network.state_dict())
    target_network.eval()

    print(f"\n6. Policy network: dueling MLP, parameters {count_parameters(network):,}, "
          f"gamma {config.gamma}, CQL alpha {config.cql_alpha}")

    optimizer = torch.optim.Adam(
        network.parameters(), lr=args.learning_rate, weight_decay=args.weight_decay
    )
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="min", factor=0.5, patience=1)
    loss_fn = nn.MSELoss()

    rng = np.random.default_rng(args.seed)
    val_sample = rng.choice(
        val_idx, size=min(args.max_val_transitions, len(val_idx)), replace=False
    )
    if args.smoke_test:
        val_sample = val_sample[: min(2_000, len(val_sample))]

    history = []
    best_val = float("inf")
    best_epoch = -1
    stale_epochs = 0

    reward_meta = reward_metadata()
    encoder_info = {
        "path": os.path.abspath(args.encoder),
        "model_type": encoder_config["model_type"],
        "window_hours": window,
        "embedding_size": int(encoder_config["hidden_size"]),
        "feature_columns": FEATURE_COLUMNS,
        "normalization": "use feature_stats embedded in encoder.pt",
        "feature_stats_path": os.path.join(args.output_dir, "preprocessing_stats.json"),
    }

    print("\n7. Training (CQL) ...")
    for epoch in range(1, args.epochs + 1):
        network.train()
        epoch_rng = np.random.default_rng(args.seed + epoch)
        sample = epoch_rng.choice(
            train_idx,
            size=min(args.max_train_transitions, len(train_idx)),
            replace=False,
        )
        epoch_rng.shuffle(sample)

        td_sum = 0.0
        cql_sum = 0.0
        loss_sum = 0.0
        items = 0
        steps = 0
        started = time.time()

        for start in range(0, len(sample), args.batch_size):
            batch = sample[start:start + args.batch_size]
            s = torch.from_numpy(np.asarray(embeddings[batch], dtype=np.float32))
            s2 = torch.from_numpy(np.asarray(embeddings[next_index[batch]], dtype=np.float32))
            a = torch.from_numpy(actions[batch].astype(np.int64)).unsqueeze(1)
            r = torch.from_numpy(rewards[batch])
            d = torch.from_numpy(done[batch].astype(np.float32))

            q_all = network(s)
            q_sa = q_all.gather(1, a).squeeze(1)

            with torch.no_grad():
                next_actions = network(s2).argmax(dim=1, keepdim=True)
                next_q = target_network(s2).gather(1, next_actions).squeeze(1)
                target = r + config.gamma * (1.0 - d) * next_q

            td_loss = loss_fn(q_sa, target)
            cql_penalty = torch.logsumexp(q_all, dim=1).mean() - q_sa.mean()
            loss = td_loss + config.cql_alpha * cql_penalty

            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(network.parameters(), max_norm=args.grad_clip)
            optimizer.step()

            steps += 1
            batch_items = len(batch)
            td_sum += float(td_loss.detach()) * batch_items
            cql_sum += float(cql_penalty.detach()) * batch_items
            loss_sum += float(loss.detach()) * batch_items
            items += batch_items

            if steps % args.target_update == 0:
                target_network.load_state_dict(network.state_dict())

            if steps % 100 == 0:
                print(f"    epoch {epoch}/{args.epochs} | step {steps:,} | "
                      f"td {td_sum / items:.5f} | cql {cql_sum / items:+.4f} | "
                      f"{time.time() - started:.0f}s")

        # Final hard sync so the reported val metrics use the latest weights.
        target_network.load_state_dict(network.state_dict())

        val = evaluate_transitions(
            network, target_network, embeddings, next_index, actions, rewards, done,
            val_sample, args.batch_size, config.gamma,
        )
        scheduler.step(val["td_mse"])
        lr = optimizer.param_groups[0]["lr"]
        elapsed = time.time() - started

        history.append({
            "epoch": epoch,
            "train_td_mse": td_sum / max(items, 1),
            "train_cql_penalty": cql_sum / max(items, 1),
            "train_loss": loss_sum / max(items, 1),
            "val_td_mse": val["td_mse"],
            "val_cql_penalty": val["cql_penalty"],
            "val_mean_q": val["mean_q"],
            "learning_rate": lr,
            "train_transitions": int(items),
            "seconds": elapsed,
        })
        print(f"  epoch {epoch}: train td {td_sum / max(items, 1):.5f} | "
              f"train cql {cql_sum / max(items, 1):+.4f} | val td {val['td_mse']:.5f} | "
              f"val mean Q {val['mean_q']:+.3f} | lr {lr:.2e} | {elapsed:.0f}s")

        if val["td_mse"] < best_val - 1e-6:
            best_val = val["td_mse"]
            best_epoch = epoch
            stale_epochs = 0
            save_policy(
                os.path.join(args.output_dir, "policy.pt"),
                network,
                config,
                encoder_info,
                action_space,
                reward_meta,
                extra={
                    "best_epoch": epoch,
                    "best_val_td_mse": best_val,
                    "algorithm": "CQL (discrete) with dueling Q-network",
                    "offline_only": True,
                    "state": "frozen Phase 4 LSTM embedding (64-dim, 12h window)",
                    "device": "cpu",
                },
            )
            save_feature_stats(
                stats_payload["stats"], os.path.join(args.output_dir, "preprocessing_stats.json")
            )
            with open(os.path.join(args.output_dir, "reward.json"), "w", encoding="utf-8") as handle:
                json.dump(reward_meta, handle, indent=2)
            print(f"    saved new best policy (val td {best_val:.5f})")
        else:
            stale_epochs += 1
            if stale_epochs >= args.patience:
                print(f"  early stopping after epoch {epoch} (best epoch {best_epoch})")
                break

    # ------------------------------------------------------------------
    # Best policy on held-out test patients
    # ------------------------------------------------------------------
    print("\n8. Evaluating the best policy on held-out test patients ...")
    from drl_policy import load_policy

    network, payload = load_policy(os.path.join(args.output_dir, "policy.pt"))
    target_network.load_state_dict(network.state_dict())
    target_network.eval()

    test_rng = np.random.default_rng(args.seed + 10_000)
    test_sample = test_rng.choice(
        test_idx, size=min(args.max_test_transitions, len(test_idx)), replace=False
    )
    test_metrics = evaluate_transitions(
        network, target_network, embeddings, next_index, actions, rewards, done,
        test_sample, args.batch_size, config.gamma,
    )

    counts = test_metrics.pop("greedy_action_counts")
    total = sum(counts)
    top_actions = sorted(range(len(counts)), key=lambda a: -counts[a])[:10]
    greedy_distribution = [
        {
            "action_id": a,
            **action_to_levels(a, config.action_grid),
            "share": counts[a] / max(total, 1),
        }
        for a in top_actions
    ]

    print(f"  test TD MSE: {test_metrics['td_mse']:.5f}")
    print(f"  test CQL penalty: {test_metrics['cql_penalty']:+.4f}")
    print(f"  test mean Q: {test_metrics['mean_q']:+.3f}")
    print(f"  greedy action agreement with recorded behaviour: "
          f"{test_metrics['behavior_agreement'] * 100:.1f}%")
    print("  most frequent greedy actions:")
    for item in greedy_distribution[:5]:
        print(f"    A{item['action_id']:>2} (fluid {item['iv_fluid_level']}, "
              f"vaso {item['vasopressor_level']}): {item['share'] * 100:5.1f}%")

    # ------------------------------------------------------------------
    # Deterministic recommendation demo
    # ------------------------------------------------------------------
    demo_rng = np.random.default_rng(args.seed + 20_000)
    demo_idx = demo_rng.choice(test_idx, size=3, replace=False)
    demo = []
    for row in demo_idx:
        embedding = np.asarray(embeddings[row], dtype=np.float32)
        recommendation = recommend_action(network, embedding, grid=config.action_grid)
        first = recommend_action(network, embedding, grid=config.action_grid)
        demo.append({
            "stay_id": int(frame["stay_id"].iloc[row]),
            "hour_idx": int(frame["hour_idx"].iloc[row]),
            "recorded_action_id": int(actions[row]),
            "recommended_action_id": recommendation["recommended_action_id"],
            "iv_fluid_level": recommendation["iv_fluid_level"],
            "vasopressor_level": recommendation["vasopressor_level"],
            "q_value": recommendation["q_value"],
            "repeatable": recommendation["recommended_action_id"] == first["recommended_action_id"],
            "top_actions": recommendation["top_actions"],
        })

    print("\n9. Deterministic recommendation on sample test states:")
    for item in demo:
        print(f"    stay {item['stay_id']} hour {item['hour_idx']}: "
              f"recommended A{item['recommended_action_id']} "
              f"(fluid {item['iv_fluid_level']}, vaso {item['vasopressor_level']}) "
              f"Q={item['q_value']:+.3f} | recorded A{item['recorded_action_id']}")

    # ------------------------------------------------------------------
    # Persist metrics + curves
    # ------------------------------------------------------------------
    metrics = {
        "algorithm": "CQL (discrete) with dueling Q-network",
        "offline_only": True,
        "state": "frozen Phase 4 LSTM embedding",
        "best_epoch": best_epoch,
        "best_val_td_mse": best_val,
        "test": test_metrics,
        "greedy_action_distribution": greedy_distribution,
        "n_actions": config.n_actions,
        "gamma": config.gamma,
        "cql_alpha": config.cql_alpha,
        "hidden_size": config.hidden_size,
        "parameters": count_parameters(network),
        "device": "cpu",
        "splits": {
            "train_transitions": int(len(train_idx)),
            "val_transitions": int(len(val_idx)),
            "test_transitions": int(len(test_idx)),
        },
        "reward_summary": {
            "dense_mean": float(rewards[~done].mean()),
            "terminal_mean": float(rewards[done].mean()),
            "min": float(rewards.min()),
            "max": float(rewards.max()),
        },
    }

    pd.DataFrame(history).to_csv(os.path.join(args.output_dir, "history.csv"), index=False)
    with open(os.path.join(args.output_dir, "metrics.json"), "w", encoding="utf-8") as handle:
        json.dump(metrics, handle, indent=2)
    with open(os.path.join(args.output_dir, "recommendation_demo.json"), "w", encoding="utf-8") as handle:
        json.dump(demo, handle, indent=2)
    with open(os.path.join(args.output_dir, "training_config.json"), "w", encoding="utf-8") as handle:
        json.dump({
            **vars(args),
            "config": asdict(config),
            "device": "cpu",
            "torch_version": torch.__version__,
            "torch_threads": torch.get_num_threads(),
            "reward": reward_meta,
            "objective": (
                "MSE(Q(s,a), r + gamma*(1-done)*Q_target(s', argmax Q(s',.))) "
                "+ cql_alpha*(logsumexp_a Q(s,.) - Q(s,a))"
            ),
        }, handle, indent=2, default=str)
    write_loss_curve_svg(history, os.path.join(args.output_dir, "loss_curve.svg"))

    print(f"\nArtifacts written to: {args.output_dir}")
    print("  policy.pt, policy_config.json, reward.json, preprocessing_stats.json,")
    print("  training_config.json, history.csv, metrics.json, loss_curve.svg,")
    print("  recommendation_demo.json, state_embeddings.f16.npy")
    print("\nPhase 5 complete. Training used historical trajectories only.")


# ---------------------------------------------------------------------------
# Dependency-free loss curve (no matplotlib in this environment)
# ---------------------------------------------------------------------------
def write_loss_curve_svg(history: list[dict], path: str) -> None:
    if not history:
        return
    width, height, pad = 800, 400, 60
    series = [
        ("train td MSE", [row["train_td_mse"] for row in history], "#1f77b4"),
        ("val td MSE", [row["val_td_mse"] for row in history], "#d62728"),
    ]
    values = [v for _, vals, _ in series for v in vals]
    low, high = min(values), max(values)
    span = max(high - low, 1e-6)
    n = len(history)
    inner_w = width - 2 * pad
    inner_h = height - 2 * pad

    def point(i: int, v: float) -> tuple[float, float]:
        x = pad + (inner_w * i / max(n - 1, 1))
        y = pad + inner_h * (1.0 - (v - low) / span)
        return x, y

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<rect x="{pad}" y="{pad}" width="{inner_w}" height="{inner_h}" '
        f'fill="none" stroke="#cccccc"/>',
        f'<text x="{width / 2}" y="28" text-anchor="middle" font-size="16">'
        f'CuraSense Phase 5 — CQL TD loss</text>',
    ]
    for label, vals, colour in series:
        points = " ".join(
            f"{point(i, v)[0]:.1f},{point(i, v)[1]:.1f}" for i, v in enumerate(vals)
        )
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{colour}" stroke-width="2"/>'
        )
    legend_x = pad
    for label, _, colour in series:
        parts.append(
            f'<rect x="{legend_x}" y="{height - 30}" width="12" height="12" fill="{colour}"/>'
            f'<text x="{legend_x + 18}" y="{height - 19}" font-size="12">{label}</text>'
        )
        legend_x += 160
    parts.append(
        f'<text x="{pad - 8}" y="{pad + 5}" text-anchor="end" font-size="11">{high:.4f}</text>'
    )
    parts.append(
        f'<text x="{pad - 8}" y="{height - pad + 5}" text-anchor="end" font-size="11">{low:.4f}</text>'
    )
    parts.append(f'<text x="{width / 2}" y="{height - 8}" text-anchor="middle" font-size="12">'
                 f'epochs 1–{n}</text>')
    parts.append("</svg>")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(parts))


def main() -> None:
    args = parse_args()
    if args.smoke_test:
        args.epochs = 1
        args.max_train_transitions = 5_000
        args.max_val_transitions = 1_000
        args.max_test_transitions = 1_000
        args.hidden_size = 64
        if args.output_dir == DEFAULT_OUTPUT_DIR:
            args.output_dir = os.path.join(ML_DIR, "artifacts", "drl_policy_smoke")
    train(args)


if __name__ == "__main__":
    main()
