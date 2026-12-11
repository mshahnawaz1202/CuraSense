"""Confidence and out-of-distribution assessment (FR-16–FR-18).

Method
------
* OOD score. Each hourly value is standardised with the encoder's *training*
  feature mean and standard deviation. The window score is the largest absolute
  z-score in the window. The cutoff is the 95th percentile of that score over
  windows drawn from the training split, selected offline; the validation and
  test OOD rates are recorded with the reference so the cutoff can be audited.
  It is a marginal-distance detector, not a density model.
* Confidence. The policy's separation between its best and second-best action
  is passed through a logistic function whose scale is the standard deviation
  of that margin on training windows. The score is therefore a monotone
  "decisiveness" measure in [0, 1], not a calibrated probability of clinical
  correctness. An OOD window multiplies it by 0.65, so a decisive-looking
  action on unfamiliar physiology is still shown as low confidence.

Missing measurements follow the training rule at state entry (forward-fill,
else training median). The imputed feature names are retained and returned so
the display can distinguish observed from imputed values (NFR-04).
"""

from __future__ import annotations

import math

import numpy as np

from . import analysis_artifacts
from .features import FEATURE_COLUMNS

CONFIDENCE_METHOD = "q_margin_logistic_v1"
OOD_PENALTY = 0.65


def _as_window(window_states: np.ndarray, reference: dict) -> np.ndarray:
    states = np.asarray(window_states, dtype=np.float32)
    window_hours = int(reference["window_hours"])
    if states.ndim != 2 or states.shape != (window_hours, len(FEATURE_COLUMNS)):
        raise ValueError(
            f"expected ({window_hours}, {len(FEATURE_COLUMNS)}) window, got {states.shape}"
        )
    return states


def ood_score(window_states: np.ndarray, reference: dict) -> float:
    """Largest absolute training-standardised value in the window."""
    states = _as_window(window_states, reference)
    stats = reference["feature_stats"]
    means = np.array([stats[name]["mean"] for name in FEATURE_COLUMNS], dtype=np.float32)
    stds = np.array(
        [stats[name]["std"] or 1.0 for name in FEATURE_COLUMNS], dtype=np.float32
    )
    z = np.abs((states - means) / stds)
    return float(np.max(z))


def assess(
    window_states: np.ndarray,
    action_values: dict[str, float],
    *,
    missing_features: list[str] | None = None,
    imputed_features: list[str] | None = None,
    version: str | None = None,
) -> dict:
    """Return a serializable confidence/OOD result for one recommendation."""
    reference = analysis_artifacts.load_reference(version)
    states = _as_window(window_states, reference)

    scores = sorted((float(value) for value in action_values.values()), reverse=True)
    if len(scores) < 2:
        raise ValueError("action_values must contain at least two actions")
    margin = scores[0] - scores[1]

    scale = float(reference.get("confidence_scale") or 1.0)
    if not math.isfinite(scale) or scale <= 0:
        scale = 1.0
    base_confidence = 1.0 / (1.0 + math.exp(-margin / scale))

    score = ood_score(states, reference)
    threshold = float(reference["ood_threshold"])
    is_ood = bool(score > threshold)
    confidence = base_confidence * (OOD_PENALTY if is_ood else 1.0)
    confidence = float(min(0.99, max(0.01, confidence)))

    return {
        "confidence_score": round(confidence, 4),
        "confidence_method": CONFIDENCE_METHOD,
        "confidence_scale": round(scale, 6),
        "q_margin": round(margin, 6),
        "is_ood": is_ood,
        "ood_score": round(score, 4),
        "ood_threshold": round(threshold, 4),
        "reference_version": reference["reference_version"],
        "missing_features": list(missing_features or []),
        "imputed_features": list(imputed_features or []),
        "details": {
            "base_confidence": round(base_confidence, 4),
            "ood_penalty": OOD_PENALTY if is_ood else 1.0,
            "threshold_percentile": reference.get("threshold_percentile"),
            "fit_split": reference.get("fit_split"),
            "validation_ood_rate": reference.get("validation_ood_rate"),
            "test_ood_rate": reference.get("test_ood_rate"),
            "note": (
                "Monotone decisiveness score, not a calibrated probability of "
                "clinical correctness."
            ),
        },
    }
