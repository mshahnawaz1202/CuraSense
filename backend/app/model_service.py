"""Loads the frozen Phase 6 artifact and turns a patient window into an action.

The artifact is validated exactly as Phase 6 saved it: hashes are re-checked on
load, the manifest's feature order is compared with ``FEATURE_COLUMNS``, and the
encoder's stored training statistics are used for normalisation (never the
all-cohort Phase 3 statistics).

Loading is lazy and thread-safe so ``/health`` keeps working even when the model
or the database is unavailable.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

from .features import FEATURE_COLUMNS

REPO_ROOT = Path(__file__).resolve().parents[2]
ML_MODELS_DIR = REPO_ROOT / "ML" / "models"
DEFAULT_STORAGE_ROOT = REPO_ROOT / "ML" / "artifacts" / "models"

_lock = threading.Lock()
_bundle = None


def storage_root() -> Path:
    """MODEL_STORAGE_PATH from the environment/.env, resolved against the repo."""
    configured = os.environ.get("MODEL_STORAGE_PATH", "").strip()
    if not configured:
        return DEFAULT_STORAGE_ROOT
    path = Path(configured)
    return path if path.is_absolute() else REPO_ROOT / path


def model_version() -> str:
    return os.environ.get("MODEL_VERSION", "latest").strip() or "latest"


def artifact_version() -> str | None:
    """Resolve the version folder the loader would use, without importing torch.

    ``model_version()`` is the *selector* (usually "latest"); this returns the
    concrete version folder (e.g. ``v0.1.0``) for display in the UI. Returns
    None when artifacts are absent so ``/health`` stays available.
    """
    root = storage_root()
    configured = model_version()
    try:
        if configured == "latest":
            candidates: list[tuple[str, str]] = []
            for name in os.listdir(root):
                path = root / name
                manifest = path / "manifest.json"
                if (
                    name.startswith(".")
                    or not path.is_dir()
                    or not manifest.is_file()
                ):
                    continue
                try:
                    data = json.loads(manifest.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                candidates.append((str(data.get("created_at", "")), name))
            if not candidates:
                return None
            return max(candidates)[1]

        manifest = root / configured / "manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        return str(data.get("version", configured))
    except (OSError, ValueError):
        return None


def get_bundle():
    """Process-wide model bundle, loaded on first use."""
    global _bundle
    if _bundle is not None:
        return _bundle
    with _lock:
        if _bundle is None:
            _bundle = _load()
    return _bundle


def _load():
    from .db import load_env

    # .env is the documented place for MODEL_STORAGE_PATH / MODEL_VERSION.
    load_env()

    if str(ML_MODELS_DIR) not in sys.path:
        sys.path.insert(0, str(ML_MODELS_DIR))

    # Local installs carry PyTorch and load the .pt artifacts directly.  Hosts
    # where torch does not fit in the deployment bundle (Vercel Functions) use
    # the NumPy twin of the same frozen weights.
    try:
        import torch
        from save_artifact import load_model as load_torch_model
    except (ImportError, OSError):
        from .numpy_inference import load_model as load_numpy_model

        return load_numpy_model(
            model_version(),
            storage_root=str(storage_root()),
            verify_hashes=True,
        )

    # Tiny LSTM forward passes: more threads cost latency and memory here.
    torch.set_num_threads(int(os.environ.get("TORCH_NUM_THREADS", "1")))

    bundle = load_torch_model(model_version(), storage_root=str(storage_root()), verify_hashes=True)

    if tuple(bundle.feature_columns) != FEATURE_COLUMNS:
        raise RuntimeError(
            "model feature order does not match the backend contract: "
            f"{tuple(bundle.feature_columns)} != {FEATURE_COLUMNS}"
        )
    return bundle


def recommend(window_states) -> tuple[int, dict[str, float], str]:
    """Run one deterministic policy step.

    ``window_states`` is (window_hours, 5) of *raw clinical* values; the bundle
    z-scores them with its own training statistics (``normalize=True``).

    Returns (recommended_action_id, {action_id: q_value for all actions}, version).
    """
    bundle = get_bundle()
    result = bundle.predict_action(window_states, normalize=True, top_k=bundle.n_actions)

    action_values = {
        str(int(item["action_id"])): round(float(item["q_value"]), 6)
        for item in sorted(result["top_actions"], key=lambda item: item["action_id"])
    }
    return int(result["recommended_action_id"]), action_values, bundle.version


def action_values_batch(window_states) -> np.ndarray:
    """Score a batch of raw windows; returns (n, n_actions) float32 Q-values.

    Used by the explanation and simulation paths, which need many forward
    passes against the same frozen model. The Torch and NumPy bundles expose
    the same embedding/network pieces, so both deployment paths are supported.
    """
    import numpy as np

    bundle = get_bundle()
    windows = np.asarray(window_states, dtype=np.float32)
    if windows.ndim == 2:
        windows = windows[None, :, :]
    if windows.ndim != 3:
        raise ValueError(f"expected 2-D or 3-D windows, got {windows.shape}")

    embeddings = bundle.embed(windows, normalize=True)
    embeddings = np.asarray(embeddings, dtype=np.float32)

    if hasattr(bundle, "policy"):
        import torch

        with torch.no_grad():
            q = bundle.policy(torch.from_numpy(embeddings)).cpu().numpy()
    else:
        q = bundle._q_network(embeddings)
    return np.asarray(q, dtype=np.float32)

