"""
CuraSense — Phase 4: Verify the Temporal Encoder
================================================

Loads the trained encoder checkpoint, runs it on real Phase 3 trajectory rows,
and verifies the deployment contract:

  input  : (batch, window_hours, 5) float32 normalized states
  output : (batch, hidden_size) float32 temporal embedding

This script is read-only with respect to the artifacts: it never overwrites a
checkpoint.  It fails loudly if the checkpoint is missing, its feature order
does not match preprocessing.FEATURE_COLUMNS, or the embedding shape/values are
wrong.

Usage (from the repo root):
    ML\\venv\\Scripts\\python.exe ML\\models\\check_temporal.py
    ML\\venv\\Scripts\\python.exe ML\\models\\check_temporal.py --batch-size 8
"""

from __future__ import annotations

import argparse
import os
import sys

import numpy as np
import pandas as pd
import torch

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
DATA_PREP_DIR = os.path.join(ML_DIR, "data_prep")
for path in (SCRIPT_DIR, DATA_PREP_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

from preprocessing import FEATURE_COLUMNS  # noqa: E402
from temporal_model import TemporalConfig, load_encoder  # noqa: E402

DEFAULT_CHECKPOINT = os.path.join(ML_DIR, "artifacts", "temporal_model", "encoder.pt")
DEFAULT_TRAJECTORIES = os.path.join(ML_DIR, "artifacts", "trajectories.parquet")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Verify the Phase 4 temporal encoder.")
    parser.add_argument("--checkpoint", default=DEFAULT_CHECKPOINT)
    parser.add_argument("--trajectories", default=DEFAULT_TRAJECTORIES)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--seed", type=int, default=0)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    failures: list[str] = []

    print("CuraSense — Phase 4 encoder verification")
    print(f"Checkpoint:   {args.checkpoint}")

    # ------------------------------------------------------------------
    # 1. Load checkpoint
    # ------------------------------------------------------------------
    if not os.path.isfile(args.checkpoint):
        sys.exit(f"ERROR: checkpoint not found: {args.checkpoint}\nRun train_temporal.py first.")

    encoder, payload = load_encoder(args.checkpoint)
    config = TemporalConfig.from_dict(payload["config"])
    stats_payload = payload["feature_stats"]

    print(f"  model_type:     {config.model_type}")
    print(f"  input_size:     {config.input_size}")
    print(f"  hidden_size:    {config.hidden_size}")
    print(f"  num_layers:     {config.num_layers}")
    print(f"  window_hours:   {config.window_hours}")
    print(f"  parameters:     {sum(p.numel() for p in encoder.parameters()):,}")

    # ------------------------------------------------------------------
    # 2. Contract checks
    # ------------------------------------------------------------------
    print("\n1. Checking the feature contract ...")
    checkpoint_columns = payload.get("feature_columns") or stats_payload.get("feature_columns")
    if list(checkpoint_columns) != list(FEATURE_COLUMNS):
        failures.append(
            f"feature order mismatch: checkpoint {checkpoint_columns} vs pipeline {FEATURE_COLUMNS}"
        )
    else:
        print(f"  feature order matches preprocessing.FEATURE_COLUMNS: {FEATURE_COLUMNS}")

    if config.input_size != len(FEATURE_COLUMNS):
        failures.append(
            f"input_size {config.input_size} != {len(FEATURE_COLUMNS)} pipeline features"
        )
    if config.model_type.upper() != "LSTM":
        failures.append(f"expected LSTM, found {config.model_type}")
    if config.window_hours < 1:
        failures.append(f"invalid window_hours {config.window_hours}")

    stats = stats_payload.get("stats", stats_payload)
    missing_stats = [c for c in FEATURE_COLUMNS if c not in stats]
    if missing_stats:
        failures.append(f"checkpoint is missing normalization stats for {missing_stats}")
    else:
        print(f"  normalization stats present for all {len(FEATURE_COLUMNS)} features")

    # ------------------------------------------------------------------
    # 3. Real-data forward pass
    # ------------------------------------------------------------------
    print("\n2. Running the encoder on real trajectory windows ...")
    frame = pd.read_parquet(args.trajectories, columns=["stay_id", "hour_idx", *FEATURE_COLUMNS])
    frame = frame.sort_values(["stay_id", "hour_idx"]).reset_index(drop=True)
    states = frame[FEATURE_COLUMNS].to_numpy(dtype=np.float32)

    mean = np.array([stats[c]["mean"] for c in FEATURE_COLUMNS], dtype=np.float32)
    std = np.array([stats[c]["std"] or 1.0 for c in FEATURE_COLUMNS], dtype=np.float32)
    std = np.where(std == 0, 1.0, std).astype(np.float32)
    normalized = (states - mean) / std

    # Pick contiguous windows from real stays (patient-level rows are contiguous).
    rng = np.random.default_rng(args.seed)
    window = config.window_hours
    stay_sizes = frame.groupby("stay_id").size()
    eligible = stay_sizes[stay_sizes > window].index.to_numpy()
    if len(eligible) == 0:
        sys.exit(f"ERROR: no stay has more than {window} hourly rows.")

    chosen_stays = rng.choice(eligible, size=min(args.batch_size, len(eligible)), replace=False)
    first_rows = (
        frame.reset_index()
        .groupby("stay_id")["index"]
        .min()
        .loc[chosen_stays]
        .to_numpy()
    )
    starts = first_rows  # window [start .. start+window-1] stays inside the stay

    offsets = np.arange(window, dtype=np.int64)
    batch = normalized[starts[:, None] + offsets[None, :]]
    windows = torch.from_numpy(batch)

    with torch.no_grad():
        embeddings = encoder(windows)

    expected_shape = (len(starts), config.hidden_size)
    print(f"  input batch:  {tuple(batch.shape)} float32")
    print(f"  embedding:    {tuple(embeddings.shape)} float32")
    if tuple(embeddings.shape) != expected_shape:
        failures.append(f"embedding shape {tuple(embeddings.shape)} != expected {expected_shape}")

    values = embeddings.numpy()
    print(f"  finite values: {bool(np.isfinite(values).all())}")
    print(f"  embedding mean {values.mean():+.4f} | std {values.std():.4f} | "
          f"min {values.min():+.3f} | max {values.max():+.3f}")
    if not np.isfinite(values).all():
        failures.append("embedding contains NaN or infinite values")
    if float(values.std()) == 0.0:
        failures.append("embedding is constant across the batch")

    # Determinism: the same input twice must produce the same embedding.
    with torch.no_grad():
        again = encoder(windows).numpy()
    deterministic = bool(np.array_equal(values, again))
    print(f"  deterministic in eval mode: {deterministic}")
    if not deterministic:
        failures.append("encoder output is not deterministic in eval mode")

    # Different windows should generally produce different embeddings.
    unique_rows = len(np.unique(values, axis=0))
    print(f"  distinct embeddings in batch: {unique_rows}/{len(values)}")

    # ------------------------------------------------------------------
    # 4. Single-sample deployment path
    # ------------------------------------------------------------------
    print("\n3. Checking the single-window deployment path (batch=1) ...")
    single_window = normalized[starts[0]:starts[0] + window]
    single = torch.from_numpy(single_window[None, :, :].copy())
    with torch.no_grad():
        one = encoder(single)
    print(f"  single window input: {tuple(single.shape)} -> embedding {tuple(one.shape)}")
    if tuple(one.shape) != (1, config.hidden_size):
        failures.append(f"single-window embedding shape {tuple(one.shape)} != (1, {config.hidden_size})")

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    print("\n" + "=" * 70)
    if failures:
        print("VERIFICATION FAILED")
        for item in failures:
            print(f"  - {item}")
        sys.exit(1)

    print("PHASE 4 VERIFICATION PASSED")
    print("=" * 70)
    print(f"  Encoder:      {config.model_type}, {config.num_layers} layer(s), "
          f"hidden {config.hidden_size}")
    print(f"  Input:        (batch, {config.window_hours}, {config.input_size}) normalized states")
    print(f"  Output:       (batch, {config.hidden_size}) temporal embedding")
    print("  Runtime normalization stats are embedded in the checkpoint, so the")
    print("  backend can reproduce the training-time transform exactly.")


if __name__ == "__main__":
    main()
