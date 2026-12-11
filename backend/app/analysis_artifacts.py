"""Loading of the versioned offline analysis artifacts.

The runtime never fits a reference, explainer background or transition model.
Those are produced offline and stored beside the model version in
``ML/artifacts/analysis/<version>/``. This module resolves and caches them, and
fails explicitly when a compatible artifact is missing.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

import numpy as np

from . import model_service

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ANALYSIS_ROOT = REPO_ROOT / "ML" / "artifacts" / "analysis"

_lock = threading.Lock()
_cache: dict[str, dict] = {}


class AnalysisUnavailable(RuntimeError):
    """Raised when a versioned analysis artifact cannot be loaded."""


def analysis_root() -> Path:
    configured = os.environ.get("ANALYSIS_STORAGE_PATH", "").strip()
    if not configured:
        return DEFAULT_ANALYSIS_ROOT
    path = Path(configured)
    return path if path.is_absolute() else REPO_ROOT / path


def _version_dir(version: str) -> Path:
    return analysis_root() / version


def load_reference(version: str | None = None) -> dict:
    """Return the uncertainty/OOD reference for a concrete model version."""
    version = version or model_service.artifact_version()
    if not version:
        raise AnalysisUnavailable("No model version is available for analysis")
    key = f"reference:{version}"
    if key in _cache:
        return _cache[key]

    with _lock:
        if key in _cache:
            return _cache[key]

        path = _version_dir(version) / "ood_reference.json"
        if not path.is_file():
            raise AnalysisUnavailable(
                f"OOD reference missing for model {version}: {path}"
            )
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("model_version") != version:
            raise AnalysisUnavailable(
                "OOD reference model version does not match the requested model"
            )
        data["_dir"] = str(path.parent)
        _cache[key] = data
        return data


def load_background(version: str | None = None) -> np.ndarray:
    """Return the SHAP background windows, shaped (n, window_hours, features)."""
    reference = load_reference(version)
    key = f"background:{reference['model_version']}"
    if key in _cache:
        return _cache[key]

    with _lock:
        if key in _cache:
            return _cache[key]
        path = Path(reference["_dir"]) / reference["background_file"]
        if not path.is_file():
            raise AnalysisUnavailable(f"SHAP background missing: {path}")
        background = np.load(path)
        if background.ndim != 3:
            raise AnalysisUnavailable(
                f"SHAP background must be 3-D, got {background.shape}"
            )
        expected = (
            int(reference["window_hours"]),
            len(reference["feature_columns"]),
        )
        if background.shape[1:] != expected:
            raise AnalysisUnavailable(
                f"SHAP background shape {background.shape} does not match {expected}"
            )
        _cache[key] = background.astype(np.float32)
        return _cache[key]


def load_transition(version: str | None = None) -> dict:
    """Return the fitted action-conditioned transition model."""
    version = version or model_service.artifact_version()
    if not version:
        raise AnalysisUnavailable("No model version is available for simulation")
    key = f"transition:{version}"
    if key in _cache:
        return _cache[key]

    with _lock:
        if key in _cache:
            return _cache[key]
        path = _version_dir(version) / "transition_model.json"
        if not path.is_file():
            raise AnalysisUnavailable(
                f"Transition model missing for model {version}: {path}"
            )
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("model_version") != version:
            raise AnalysisUnavailable(
                "Transition model version does not match the requested model"
            )
        _cache[key] = data
        return data


def clear_cache() -> None:
    """Test helper: drop cached artifacts after generating new files."""
    with _lock:
        _cache.clear()
