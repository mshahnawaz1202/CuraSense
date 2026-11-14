"""
CuraSense — Phase 5: Verify the Offline DRL Policy
==================================================

Checks the deployment contract of the CQL policy:

  1. policy.pt loads and matches the Phase 4 encoder (window, embedding size)
     and the Phase 3 action space.
  2. The runtime embedding path (temporal_model.build_state_window) reproduces
     the cached offline embeddings, including the edge-padded first hours.
  3. The recommendation is deterministic: the same state always yields the
     same action.
  4. Q-values are finite and the recommended action decodes correctly.

Read-only: never overwrites a checkpoint.

Usage (from the repo root):
    ML\\venv\\Scripts\\python.exe ML\\models\\check_drl.py
    ML\\venv\\Scripts\\python.exe ML\\models\\check_drl.py --samples 10
"""

from __future__ import annotations

import argparse
import json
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
from temporal_model import build_state_window, load_encoder  # noqa: E402
from drl_policy import action_to_levels, load_policy, q_values, recommend_action  # noqa: E402

POLICY_DIR = os.path.join(ML_DIR, "artifacts", "drl_policy")
DEFAULT_POLICY = os.path.join(POLICY_DIR, "policy.pt")
DEFAULT_ENCODER = os.path.join(ML_DIR, "artifacts", "temporal_model", "encoder.pt")
DEFAULT_TRAJECTORIES = os.path.join(ML_DIR, "artifacts", "trajectories.parquet")
DEFAULT_EMBEDDINGS = os.path.join(POLICY_DIR, "state_embeddings.f16.npy")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Verify the Phase 5 CQL policy.")
    parser.add_argument("--policy", default=DEFAULT_POLICY)
    parser.add_argument("--encoder", default=DEFAULT_ENCODER)
    parser.add_argument("--trajectories", default=DEFAULT_TRAJECTORIES)
    parser.add_argument("--embeddings", default=DEFAULT_EMBEDDINGS)
    parser.add_argument("--samples", type=int, default=6)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--tolerance", type=float, default=5e-3)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    failures: list[str] = []

    print("CuraSense — Phase 5 policy verification")
    print(f"Policy: {args.policy}")

    if not os.path.isfile(args.policy):
        sys.exit(f"ERROR: policy not found: {args.policy}\nRun train_drl.py first.")

    network, payload = load_policy(args.policy)
    policy_config = payload["config"]
    encoder_ref = payload["encoder"]
    action_space = payload["action_space"]

    encoder, encoder_payload = load_encoder(args.encoder)
    encoder_config = encoder_payload["config"]
    stats = encoder_payload["feature_stats"]["stats"]

    print(f"  algorithm:      {payload['extra'].get('algorithm', 'CQL')}")
    print(f"  embedding size: {policy_config['embedding_size']}")
    print(f"  hidden size:    {policy_config['hidden_size']}")
    print(f"  actions:        {policy_config['n_actions']}")
    print(f"  gamma / alpha:  {policy_config['gamma']} / {policy_config['cql_alpha']}")

    print("\n1. Checking encoder / policy / action-space agreement ...")
    if int(policy_config["embedding_size"]) != int(encoder_config["hidden_size"]):
        failures.append("policy embedding size does not match the encoder hidden size")
    if int(policy_config["n_actions"]) != int(action_space["n_actions"]):
        failures.append("policy action count does not match action_space.json")
    if int(encoder_ref["window_hours"]) != int(encoder_config["window_hours"]):
        failures.append("policy was trained on a different encoder window length")
    if int(policy_config["action_grid"]) ** 2 != int(action_space["n_actions"]):
        failures.append("action grid does not match the action space")
    print(f"  encoder window: {encoder_config['window_hours']}h | "
          f"actions: {policy_config['n_actions']} | grid {policy_config['action_grid']}x"
          f"{policy_config['action_grid']}")

    print("\n2. Sampling trajectory states ...")
    frame = pd.read_parquet(
        args.trajectories, columns=["stay_id", "hour_idx", *FEATURE_COLUMNS]
    )
    frame = frame.sort_values(["stay_id", "hour_idx"]).reset_index(drop=True)

    mean = np.array([stats[c]["mean"] for c in FEATURE_COLUMNS], dtype=np.float32)
    std = np.array([stats[c]["std"] or 1.0 for c in FEATURE_COLUMNS], dtype=np.float32)
    std = np.where(std == 0, 1.0, std).astype(np.float32)
    window = int(encoder_config["window_hours"])

    embeddings = None
    if os.path.isfile(args.embeddings):
        sidecar = os.path.join(os.path.dirname(args.embeddings), "state_embeddings.json")
        rows_match = True
        if os.path.isfile(sidecar):
            with open(sidecar, "r", encoding="utf-8") as handle:
                rows_match = int(json.load(handle).get("rows", -1)) == len(frame)
        if rows_match:
            embeddings = np.load(args.embeddings, mmap_mode="r")
        else:
            print("  [note] embedding cache does not match the trajectory file; skipping cache comparison")
    else:
        print("  [note] embedding cache not found; skipping cache comparison")

    rng = np.random.default_rng(args.seed)
    stays = frame["stay_id"].drop_duplicates().to_numpy()
    chosen_stays = rng.choice(stays, size=min(args.samples, len(stays)), replace=False)

    print("\n3. Comparing runtime embeddings with the offline cache ...")
    checked = 0
    for stay_id in chosen_stays:
        sub = frame.loc[frame["stay_id"] == stay_id]
        # First hour, last hour, and a middle hour exercise edge padding and
        # the normal full-window path.
        hours = sorted({int(sub["hour_idx"].iloc[0]), int(sub["hour_idx"].iloc[len(sub) // 2]),
                        int(sub["hour_idx"].iloc[-1])})
        stay_start = int(sub.index[0])
        normalized = (sub[FEATURE_COLUMNS].to_numpy(dtype=np.float32) - mean) / std

        for hour in hours:
            positions = sub.index[sub["hour_idx"] == hour]
            if len(positions) == 0:
                continue
            row = int(positions[0])
            state_window = build_state_window(
                normalized, row - stay_start, 0, window
            )
            with torch.no_grad():
                runtime_embedding = encoder(
                    torch.from_numpy(state_window[None, :, :])
                ).numpy()[0]

            if not np.isfinite(runtime_embedding).all():
                failures.append(f"non-finite embedding for stay {stay_id} hour {hour}")

            if embeddings is not None:
                cached = np.asarray(embeddings[row], dtype=np.float32)
                difference = float(np.max(np.abs(runtime_embedding - cached)))
                checked += 1
                if difference > args.tolerance:
                    failures.append(
                        f"runtime/cache embedding mismatch for stay {stay_id} hour {hour}: "
                        f"max diff {difference:.5f} > {args.tolerance}"
                    )
            print(f"    stay {stay_id} hour {hour:>3}: window rows "
                  f"{int(state_window.shape[0])} | embedding norm "
                  f"{float(np.linalg.norm(runtime_embedding)):.3f}")

    if embeddings is not None:
        status = "OK" if checked and not any("embedding mismatch" in f for f in failures) else "CHECK"
        print(f"  compared {checked} runtime embeddings against the cache: {status}")

    print("\n4. Checking deterministic recommendations ...")
    demo_rows = []
    for stay_id in chosen_stays[: min(3, len(chosen_stays))]:
        sub = frame.loc[frame["stay_id"] == stay_id]
        stay_start = int(sub.index[0])
        normalized = (sub[FEATURE_COLUMNS].to_numpy(dtype=np.float32) - mean) / std
        row = int(sub.index[len(sub) // 2])
        state_window = build_state_window(normalized, row - stay_start, 0, window)
        with torch.no_grad():
            embedding = encoder(torch.from_numpy(state_window[None, :, :])).numpy()[0]

        scores = q_values(network, embedding).reshape(-1)
        first = recommend_action(network, embedding, grid=int(policy_config["action_grid"]))
        second = recommend_action(network, embedding, grid=int(policy_config["action_grid"]))

        levels = action_to_levels(first["recommended_action_id"], int(policy_config["action_grid"]))
        if first["recommended_action_id"] != second["recommended_action_id"]:
            failures.append(f"recommendation is not deterministic for stay {stay_id}")
        if first["iv_fluid_level"] != levels["iv_fluid_level"]:
            failures.append(f"action decoding mismatch for stay {stay_id}")
        if first["recommended_action_id"] != int(np.argmax(scores)):
            failures.append(f"recommendation is not the arg-max Q for stay {stay_id}")
        if not np.isfinite(scores).all():
            failures.append(f"non-finite Q-values for stay {stay_id}")

        demo_rows.append({
            "stay_id": int(stay_id),
            "hour_idx": int(sub["hour_idx"].iloc[len(sub) // 2]),
            "recommended_action_id": first["recommended_action_id"],
            "iv_fluid_level": first["iv_fluid_level"],
            "vasopressor_level": first["vasopressor_level"],
            "q_value": first["q_value"],
        })
        print(f"    stay {stay_id}: A{first['recommended_action_id']} "
              f"(fluid {first['iv_fluid_level']}, vaso {first['vasopressor_level']}) "
              f"Q={first['q_value']:+.3f} | top-3 "
              f"{[item['action_id'] for item in first['top_actions']]}")

    print("\n" + "=" * 70)
    if failures:
        print("VERIFICATION FAILED")
        for item in failures:
            print(f"  - {item}")
        sys.exit(1)

    print("PHASE 5 VERIFICATION PASSED")
    print("=" * 70)
    print(f"  State:  Phase 4 embedding ({policy_config['embedding_size']}-dim, "
          f"{encoder_config['window_hours']}h window)")
    print(f"  Action: arg-max over {policy_config['n_actions']} discrete actions "
          f"(deterministic)")
    print(f"  Algorithm: CQL, gamma {policy_config['gamma']}, alpha {policy_config['cql_alpha']}")
    print(f"  Sample recommendations: {demo_rows}")


if __name__ == "__main__":
    main()
