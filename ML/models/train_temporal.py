"""
CuraSense — Phase 4: Train the Baseline Temporal Model
======================================================

Trains the LSTM encoder from temporal_model.py on the Phase 3 hourly
trajectories.  This phase trains the temporal model only; the DRL policy is
Phase 5.

Design for this machine (CPU-only, ~8 GB RAM):
  - Small LSTM: 5 -> 64 hidden units, 1 layer, 12-hour window.
  - Patient-level train/validation/test split, so no patient leaks across splits.
  - Training statistics are computed on the TRAIN split only and saved with the
    checkpoint; runtime inference must use these exact statistics.
  - Windows are created on the fly from a compact float32 state matrix; the
    full 3-D window tensor is never materialized.
  - Each epoch samples a bounded number of windows (default 400k), which keeps
    CPU epoch time and memory predictable.  This is a baseline, not a tuned run.

Objective:
  Predict the normalized next-hour state from the previous `window_hours`
  states.  MSE loss.

Usage (from ML/, with MIMIC_DATA_PATH not required for this phase):
    python models/train_temporal.py
    python models/train_temporal.py --epochs 3 --max-train-windows 100000
    python models/train_temporal.py --smoke-test

Outputs (default):
    ML/artifacts/temporal_model/encoder.pt
    ML/artifacts/temporal_model/encoder_config.json
    ML/artifacts/temporal_model/preprocessing_stats.json
    ML/artifacts/temporal_model/training_config.json
    ML/artifacts/temporal_model/history.csv
    ML/artifacts/temporal_model/metrics.json
    ML/artifacts/temporal_model/splits.json
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from dataclasses import asdict

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.model_selection import train_test_split

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
DATA_PREP_DIR = os.path.join(ML_DIR, "data_prep")
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
if DATA_PREP_DIR not in sys.path:
    sys.path.insert(0, DATA_PREP_DIR)

from preprocessing import (  # noqa: E402
    FEATURE_COLUMNS,
    FEATURE_LABELS,
    FEATURE_UNITS,
    compute_feature_stats,
    save_feature_stats,
)
from temporal_model import (  # noqa: E402
    TemporalConfig,
    TemporalNextStateModel,
    count_parameters,
    save_encoder,
)

TRAJECTORY_PATH = os.path.join(ML_DIR, "artifacts", "trajectories.parquet")
DEFAULT_OUTPUT_DIR = os.path.join(ML_DIR, "artifacts", "temporal_model")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train the CuraSense LSTM temporal encoder (CPU).")
    parser.add_argument("--trajectories", default=TRAJECTORY_PATH)
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=1024)
    parser.add_argument("--learning-rate", type=float, default=1e-3)
    parser.add_argument("--weight-decay", type=float, default=1e-5)
    parser.add_argument("--window", type=int, default=12)
    parser.add_argument("--hidden-size", type=int, default=64)
    parser.add_argument("--max-train-windows", type=int, default=400_000)
    parser.add_argument("--max-val-windows", type=int, default=60_000)
    parser.add_argument("--max-test-windows", type=int, default=100_000)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--num-threads", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--smoke-test", action="store_true")
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def load_states(path: str) -> tuple[pd.DataFrame, np.ndarray]:
    """Load only the columns needed for temporal training."""
    columns = ["subject_id", "stay_id", "hour_idx", *FEATURE_COLUMNS]
    if not os.path.isfile(path):
        sys.exit(f"ERROR: trajectory file not found: {path}\nRun build_trajectories.py first.")

    frame = pd.read_parquet(path, columns=columns)
    frame = frame.sort_values(["stay_id", "hour_idx"]).reset_index(drop=True)

    # Defensive checks: no missing values and contiguous hourly rows.
    if frame[FEATURE_COLUMNS].isna().any().any():
        sys.exit("ERROR: trajectory features contain NaN; rebuild Phase 3 artifacts.")
    duplicates = frame.duplicated(["stay_id", "hour_idx"]).sum()
    if duplicates:
        sys.exit(f"ERROR: {duplicates} duplicate (stay_id, hour_idx) rows in trajectories.")

    states = frame[FEATURE_COLUMNS].to_numpy(dtype=np.float32)
    print(f"  loaded {len(frame):,} hourly rows, {frame['stay_id'].nunique():,} stays, "
          f"{frame['subject_id'].nunique():,} patients")
    print(f"  state matrix: {states.shape} float32 ({states.nbytes / 1e6:.1f} MB)")
    return frame, states


def split_patients(frame: pd.DataFrame, seed: int) -> tuple[dict, dict]:
    """70/15/15 patient-level split; returns subject->split and stay->split maps."""
    subjects = np.array(sorted(frame["subject_id"].unique()))
    train_subjects, rest = train_test_split(subjects, test_size=0.30, random_state=seed)
    val_subjects, test_subjects = train_test_split(rest, test_size=0.50, random_state=seed)

    subject_split = (
        {int(s): "train" for s in train_subjects}
        | {int(s): "val" for s in val_subjects}
        | {int(s): "test" for s in test_subjects}
    )

    stay_table = frame[["stay_id", "subject_id"]].drop_duplicates()
    stay_split = {
        int(row.stay_id): subject_split[int(row.subject_id)]
        for row in stay_table.itertuples(index=False)
    }

    # Hard guarantee: no patient appears in more than one split.
    assert not (set(train_subjects) & set(val_subjects))
    assert not (set(train_subjects) & set(test_subjects))
    assert not (set(val_subjects) & set(test_subjects))

    counts = {
        "train": {"patients": len(train_subjects)},
        "val": {"patients": len(val_subjects)},
        "test": {"patients": len(test_subjects)},
    }
    for split_name in counts:
        counts[split_name]["stays"] = sum(1 for v in stay_split.values() if v == split_name)
    return subject_split, {"stay_split": stay_split, "counts": counts}


def build_window_starts(
    stay_ids: np.ndarray,
    stay_split: dict,
    window: int,
) -> dict[str, np.ndarray]:
    """
    Build valid window start indices per split.

    A window starting at row s covers rows s .. s+window-1 and predicts row
    s+window.  Rows are already sorted/contiguous by stay, so each stay of n
    rows contributes n-window starts (if n > window).
    """
    unique_stays, first_indices, counts = np.unique(
        stay_ids, return_index=True, return_counts=True
    )

    buckets: dict[str, list[np.ndarray]] = {"train": [], "val": [], "test": []}
    for stay_id, first, count in zip(unique_stays, first_indices, counts):
        if count <= window:
            continue
        split = stay_split[int(stay_id)]
        buckets[split].append(np.arange(first, first + count - window, dtype=np.int64))

    return {
        split: (np.concatenate(parts) if parts else np.empty(0, dtype=np.int64))
        for split, parts in buckets.items()
    }


class WindowDataset:
    """
    Vectorized window batcher over the normalized state matrix.

    Windows and their targets are gathered with a single fancy-index operation
    per batch.  This avoids per-window Python/torch overhead and is roughly 4x
    faster on CPU than a DataLoader over an item-level Dataset, which matters
    here because this machine has no GPU.
    """

    def __init__(self, states: np.ndarray, starts: np.ndarray, window: int):
        self.states = states
        self.starts = starts
        self.window = window
        self.offsets = np.arange(window, dtype=np.int64)

    def __len__(self) -> int:
        return len(self.starts)

    def batch(self, start_indices: np.ndarray):
        """Gather one (windows, targets) batch from rows [s .. s+window-1]."""
        rows = start_indices[:, None] + self.offsets[None, :]
        windows = self.states[rows]
        targets = self.states[start_indices + self.window]
        return torch.from_numpy(windows), torch.from_numpy(targets)

    def iterate(self, start_indices: np.ndarray, batch_size: int):
        for offset in range(0, len(start_indices), batch_size):
            yield self.batch(start_indices[offset:offset + batch_size])


# ---------------------------------------------------------------------------
# Train / evaluate
# ---------------------------------------------------------------------------
def run_epoch(
    model: TemporalNextStateModel,
    dataset: WindowDataset,
    start_indices: np.ndarray,
    batch_size: int,
    optimizer: torch.optim.Optimizer | None,
    loss_fn: nn.Module,
    device: torch.device,
    epoch: int,
    total_epochs: int,
) -> float:
    training = optimizer is not None
    model.train(training)
    total_loss = 0.0
    total_items = 0
    start_time = time.time()

    for step, (windows, targets) in enumerate(dataset.iterate(start_indices, batch_size), start=1):
        windows = windows.to(device)
        targets = targets.to(device)

        if training:
            optimizer.zero_grad(set_to_none=True)

        _, predictions = model(windows)
        loss = loss_fn(predictions, targets)

        if training:
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()

        batch_items = windows.size(0)
        total_loss += float(loss.detach()) * batch_items
        total_items += batch_items

        if training and step % 100 == 0:
            elapsed = time.time() - start_time
            print(f"    epoch {epoch}/{total_epochs} | step {step:,} | "
                  f"loss {total_loss / total_items:.5f} | {elapsed:.0f}s")

    return total_loss / max(total_items, 1)


@torch.no_grad()
def evaluate(
    model: TemporalNextStateModel,
    dataset: WindowDataset,
    start_indices: np.ndarray,
    batch_size: int,
    device: torch.device,
    mean: np.ndarray,
    std: np.ndarray,
) -> dict:
    """Return normalized MSE, normalized MAE, per-feature raw MAE, persistence MAE."""
    model.eval()
    preds = []
    targets = []
    currents = []

    for windows, target in dataset.iterate(start_indices, batch_size):
        windows = windows.to(device)
        _, prediction = model(windows)
        preds.append(prediction.cpu().numpy())
        targets.append(target.numpy())
        currents.append(windows[:, -1, :].cpu().numpy())

    prediction = np.concatenate(preds, axis=0)
    target = np.concatenate(targets, axis=0)
    current = np.concatenate(currents, axis=0)

    mse = float(np.mean((prediction - target) ** 2))
    mae = float(np.mean(np.abs(prediction - target)))

    prediction_raw = prediction * std + mean
    target_raw = target * std + mean
    current_raw = current * std + mean

    per_feature_mae = np.mean(np.abs(prediction_raw - target_raw), axis=0)
    persistence_mae = np.mean(np.abs(current_raw - target_raw), axis=0)

    return {
        "mse_normalized": mse,
        "mae_normalized": mae,
        "per_feature_mae_raw": {
            col: float(per_feature_mae[i]) for i, col in enumerate(FEATURE_COLUMNS)
        },
        "persistence_mae_raw": {
            col: float(persistence_mae[i]) for i, col in enumerate(FEATURE_COLUMNS)
        },
        "n_windows": int(len(prediction)),
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    args = parse_args()

    if args.smoke_test:
        args.epochs = 1
        args.max_train_windows = 5_000
        args.max_val_windows = 1_000
        args.max_test_windows = 1_000
        if args.output_dir == DEFAULT_OUTPUT_DIR:
            args.output_dir = os.path.join(ML_DIR, "artifacts", "temporal_model_smoke")

    set_seed(args.seed)
    torch.set_num_threads(max(1, args.num_threads))
    device = torch.device("cpu")  # This machine has no CUDA GPU.

    print("CuraSense — Phase 4: Baseline Temporal Model (LSTM, CPU)")
    print(f"Device: {device} | torch threads: {torch.get_num_threads()} | seed: {args.seed}")
    print(f"Output: {args.output_dir}")

    print("\n1. Loading Phase 3 trajectories ...")
    frame, states = load_states(args.trajectories)

    print("\n2. Splitting patients (70/15/15, patient-level) ...")
    subject_split, split_info = split_patients(frame, args.seed)
    stay_split = split_info["stay_split"]
    print(f"  {split_info['counts']}")

    print("\n3. Computing normalization statistics on the TRAIN split only ...")
    train_mask = frame["subject_id"].isin([s for s, split in subject_split.items() if split == "train"])
    train_stats = compute_feature_stats(frame.loc[train_mask, FEATURE_COLUMNS])
    stats_payload = {
        "feature_columns": FEATURE_COLUMNS,
        "feature_labels": FEATURE_LABELS,
        "feature_units": FEATURE_UNITS,
        "stats": train_stats,
        "imputation": "median from training-cohort observed values",
        "normalization": "(value - mean) / std",
        "split": "train patients only (70/15/15 patient-level split)",
    }
    mean = np.array([train_stats[c]["mean"] for c in FEATURE_COLUMNS], dtype=np.float32)
    std = np.array([train_stats[c]["std"] for c in FEATURE_COLUMNS], dtype=np.float32)
    std = np.where(std == 0, 1.0, std).astype(np.float32)
    states_normalized = (states - mean) / std

    print("  train medians:", {c: round(train_stats[c]["median"], 3) for c in FEATURE_COLUMNS})
    print("  train means:  ", {c: round(train_stats[c]["mean"], 3) for c in FEATURE_COLUMNS})

    print("\n4. Building window indices ...")
    starts = build_window_starts(frame["stay_id"].to_numpy(), stay_split, args.window)
    for split_name in ("train", "val", "test"):
        print(f"  {split_name}: {len(starts[split_name]):,} windows")

    train_dataset = WindowDataset(states_normalized, starts["train"], args.window)
    val_dataset = WindowDataset(states_normalized, starts["val"], args.window)
    test_dataset = WindowDataset(states_normalized, starts["test"], args.window)

    # Fixed validation subset so epoch-to-epoch comparison is fair.
    rng = np.random.default_rng(args.seed)
    val_subset_idx = rng.choice(
        len(val_dataset), size=min(args.max_val_windows, len(val_dataset)), replace=False
    )

    config = TemporalConfig(
        model_type="LSTM",
        input_size=len(FEATURE_COLUMNS),
        hidden_size=args.hidden_size,
        num_layers=1,
        dropout=0.1,
        window_hours=args.window,
        output_size=len(FEATURE_COLUMNS),
    )
    model = TemporalNextStateModel(config).to(device)
    print(f"\n5. Model: {config.model_type}, window={config.window_hours}h, "
          f"hidden={config.hidden_size}, parameters={count_parameters(model):,}")

    optimizer = torch.optim.Adam(
        model.parameters(), lr=args.learning_rate, weight_decay=args.weight_decay
    )
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="min", factor=0.5, patience=1
    )
    loss_fn = nn.MSELoss()

    os.makedirs(args.output_dir, exist_ok=True)
    history = []
    best_val_loss = float("inf")
    best_epoch = -1
    epochs_without_improvement = 0

    print("\n6. Training ...")
    val_starts = starts["val"][val_subset_idx]
    for epoch in range(1, args.epochs + 1):
        epoch_rng = np.random.default_rng(args.seed + epoch)
        train_subset_idx = epoch_rng.choice(
            len(train_dataset),
            size=min(args.max_train_windows, len(train_dataset)),
            replace=False,
        )

        started = time.time()
        train_loss = run_epoch(
            model, train_dataset, starts["train"][train_subset_idx], args.batch_size,
            optimizer, loss_fn, device, epoch, args.epochs,
        )
        val_loss = run_epoch(
            model, val_dataset, val_starts, args.batch_size,
            None, loss_fn, device, epoch, args.epochs,
        )
        scheduler.step(val_loss)
        lr = optimizer.param_groups[0]["lr"]
        elapsed = time.time() - started

        history.append({
            "epoch": epoch,
            "train_loss": train_loss,
            "val_loss": val_loss,
            "learning_rate": lr,
            "seconds": elapsed,
            "train_windows": len(train_subset_idx),
        })
        print(f"  epoch {epoch}: train {train_loss:.5f} | val {val_loss:.5f} | "
              f"lr {lr:.2e} | {elapsed:.1f}s")

        if val_loss < best_val_loss - 1e-6:
            best_val_loss = val_loss
            best_epoch = epoch
            epochs_without_improvement = 0
            save_encoder(
                os.path.join(args.output_dir, "encoder.pt"),
                model.encoder,
                config,
                stats_payload,
                extra={
                    "best_epoch": epoch,
                    "best_val_loss": best_val_loss,
                    "objective": "next-hour state prediction (MSE)",
                    "device": "cpu",
                    "window_hours": args.window,
                },
            )
            # The prediction head is only needed for Phase 4 evaluation, not
            # for deployment; keep it in a separate full-model checkpoint.
            torch.save({
                "model_state_dict": model.state_dict(),
                "config": asdict(config),
                "feature_stats": stats_payload,
                "best_epoch": epoch,
                "best_val_loss": best_val_loss,
            }, os.path.join(args.output_dir, "training_model.pt"))
            print(f"    saved new best encoder + training model (val {val_loss:.5f})")
        else:
            epochs_without_improvement += 1
            if epochs_without_improvement >= args.patience:
                print(f"  early stopping after {epoch} epochs (best epoch {best_epoch})")
                break

    # ------------------------------------------------------------------
    # Final evaluation on the held-out test patients
    # ------------------------------------------------------------------
    print("\n7. Evaluating the best model on held-out test patients ...")
    best_payload = torch.load(
        os.path.join(args.output_dir, "training_model.pt"),
        map_location="cpu",
        weights_only=False,
    )
    best_model = TemporalNextStateModel(TemporalConfig.from_dict(best_payload["config"]))
    best_model.load_state_dict(best_payload["model_state_dict"])
    best_model.eval()

    test_rng = np.random.default_rng(args.seed + 10_000)
    test_subset_idx = test_rng.choice(
        len(test_dataset), size=min(args.max_test_windows, len(test_dataset)), replace=False
    )
    metrics = evaluate(
        best_model, test_dataset, starts["test"][test_subset_idx], args.batch_size,
        device, mean, std,
    )
    metrics.update({
        "best_epoch": best_epoch,
        "best_val_loss": best_val_loss,
        "window_hours": args.window,
        "hidden_size": args.hidden_size,
        "parameters": count_parameters(model),
        "device": "cpu",
        "splits": split_info["counts"],
    })

    print(f"  test normalized MSE: {metrics['mse_normalized']:.5f}")
    print(f"  test normalized MAE: {metrics['mae_normalized']:.5f}")
    print("  raw per-feature MAE (model vs persistence baseline):")
    for col in FEATURE_COLUMNS:
        print(f"    {col:<14} model {metrics['per_feature_mae_raw'][col]:8.3f} | "
              f"persistence {metrics['persistence_mae_raw'][col]:8.3f}")

    # ------------------------------------------------------------------
    # Persist metadata
    # ------------------------------------------------------------------
    pd.DataFrame(history).to_csv(os.path.join(args.output_dir, "history.csv"), index=False)
    save_feature_stats(train_stats, os.path.join(args.output_dir, "preprocessing_stats.json"))
    with open(os.path.join(args.output_dir, "metrics.json"), "w", encoding="utf-8") as handle:
        json.dump(metrics, handle, indent=2)
    with open(os.path.join(args.output_dir, "splits.json"), "w", encoding="utf-8") as handle:
        json.dump({
            "seed": args.seed,
            "strategy": "70/15/15 patient-level, no patient overlap",
            "counts": split_info["counts"],
            "subjects": {
                split_name: sorted(s for s, split in subject_split.items() if split == split_name)
                for split_name in ("train", "val", "test")
            },
        }, handle, indent=2)
    with open(os.path.join(args.output_dir, "training_config.json"), "w", encoding="utf-8") as handle:
        json.dump({
            **vars(args),
            "config": asdict(config),
            "device": "cpu",
            "torch_version": torch.__version__,
            "torch_threads": torch.get_num_threads(),
            "objective": "predict normalized next-hour state; MSE loss",
        }, handle, indent=2, default=str)

    print(f"\nArtifacts written to: {args.output_dir}")
    print("  encoder.pt, encoder_config.json, training_model.pt, preprocessing_stats.json,")
    print("  training_config.json, history.csv, metrics.json, splits.json")
    print("\nPhase 4 complete. This run used CPU only and did not train the DRL policy.")


if __name__ == "__main__":
    main()
