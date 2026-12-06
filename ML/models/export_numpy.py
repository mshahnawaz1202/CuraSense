#!/usr/bin/env python
"""Export a saved model version's weights to a portable NumPy file.

The backend normally loads the ``.pt`` artifacts with PyTorch.  For hosts that
cannot fit PyTorch in the deployment bundle (for example Vercel Functions), the
same weights are exported once to ``numpy_weights.npz`` and evaluated by
``backend/app/numpy_inference.py`` with plain NumPy.

The export is a pure copy of the trained tensors: no training or fine-tuning
happens here, so the NumPy path reproduces the PyTorch outputs.

Usage (from the repository root):
    backend\\venv\\Scripts\\python.exe ML\\models\\export_numpy.py --version v0.1.0
    backend\\venv\\Scripts\\python.exe ML\\models\\export_numpy.py --version latest
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import torch

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from save_artifact import load_model, resolve_version_dir  # noqa: E402

GATE_ORDER = ("weight_ih_l0", "weight_hh_l0", "bias_ih_l0", "bias_hh_l0")


def _array(tensor: torch.Tensor) -> np.ndarray:
    return tensor.detach().cpu().numpy().astype(np.float32)


def export_version(version: str, storage_root: str | None = None) -> Path:
    bundle = load_model(version, storage_root=storage_root, verify_hashes=True)
    version_dir = Path(resolve_version_dir(version, storage_root))

    encoder_state = bundle.encoder.state_dict()
    policy_state = bundle.policy.state_dict()

    arrays: dict[str, np.ndarray] = {}
    for name in GATE_ORDER:
        arrays[f"lstm_{name}"] = _array(encoder_state[f"lstm.{name}"])
    arrays["encoder_norm_weight"] = _array(encoder_state["output_norm.weight"])
    arrays["encoder_norm_bias"] = _array(encoder_state["output_norm.bias"])

    for key, value in policy_state.items():
        arrays["policy_" + key.replace(".", "_")] = _array(value)

    target = version_dir / "numpy_weights.npz"
    np.savez_compressed(target, **arrays)

    # Sanity check: the exported file must round-trip.
    with np.load(target) as loaded:
        missing = set(arrays) - set(loaded.files)
    if missing:
        raise SystemExit(f"ERROR: export is missing arrays: {sorted(missing)}")

    print(f"Exported {len(arrays)} weight arrays -> {target}")
    print(f"  encoder: LSTM {bundle.encoder_payload['config']['input_size']} -> "
          f"{bundle.encoder_payload['config']['hidden_size']}, window "
          f"{bundle.window_hours}h")
    print(f"  policy : {bundle.n_actions} actions, hidden {bundle.policy_payload['config']['hidden_size']}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Export model weights to NumPy (.npz).")
    parser.add_argument("--version", default="latest", help="Version id or 'latest'")
    parser.add_argument("--storage-root", default=None,
                        help="Model Storage root (default: MODEL_STORAGE_PATH or ML/artifacts/models)")
    args = parser.parse_args()

    storage_root = args.storage_root
    if storage_root is None:
        configured = os.environ.get("MODEL_STORAGE_PATH", "").strip()
        if configured:
            storage_root = configured if os.path.isabs(configured) else str(
                (SCRIPT_DIR.parents[1] / configured).resolve()
            )

    export_version(args.version, storage_root=storage_root)


if __name__ == "__main__":
    main()
