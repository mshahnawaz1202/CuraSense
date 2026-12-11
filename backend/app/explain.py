"""Grouped SHAP explanation for the selected action (FR-19–FR-20).

The policy consumes a 12 x 5 window. Explaining individual hourly cells would
produce 60 values that are hard to read and unstable across hours, so the five
physiological features are treated as feature groups: a group is either taken
from the observed window for all 12 hours or replaced from a background window.

The value function is the Q-value of the *selected* action. For a coalition S:

    v(S) = mean over background windows b of Q( x_S on b_{N\\S}, a_selected )

The contributions are the exact Shapley values of this cooperative game with
the SHAP interventional background convention (32 coalitions for five groups),
so no sampling approximation is used. The background windows are drawn from the
training split and stored with the model version. By construction

    sum(contributions) = Q(observed window) - mean_b Q(background window)

and the stored ``checksum_error`` records any floating-point deviation. A
positive contribution means the feature pushed the selected action's value up.
"""

from __future__ import annotations

import math
from itertools import combinations

import numpy as np

from . import analysis_artifacts, model_service
from .features import FEATURE_COLUMNS

METHOD = "grouped_shap_interventional_v1"
TEMPORAL_AGGREGATION = (
    "Each feature is one group across all 12 hourly rows; displayed values are "
    "the window mean."
)


def _coalition_windows(
    window: np.ndarray, background: np.ndarray
) -> tuple[np.ndarray, list[int]]:
    """Build every coalition x background window, in a deterministic order."""
    n_features = len(FEATURE_COLUMNS)
    masks = list(range(2**n_features))
    masks.sort(key=lambda mask: (bin(mask).count("1"), mask))
    built = []
    for mask in masks:
        for base in background:
            candidate = base.copy()
            for index in range(n_features):
                if mask & (1 << index):
                    candidate[:, index] = window[:, index]
            built.append(candidate)
    return np.asarray(built, dtype=np.float32), masks


def explain_action(
    window_states: np.ndarray,
    action_id: int,
    *,
    version: str | None = None,
) -> dict:
    """Return signed grouped-SHAP contributions for ``action_id``."""
    reference = analysis_artifacts.load_reference(version)
    background = analysis_artifacts.load_background(reference["model_version"])

    window = np.asarray(window_states, dtype=np.float32)
    expected = (int(reference["window_hours"]), len(FEATURE_COLUMNS))
    if window.shape != expected:
        raise ValueError(f"expected window {expected}, got {window.shape}")
    action_id = int(action_id)
    n_actions = int(reference.get("n_actions", 25))
    if action_id < 0 or action_id >= n_actions:
        raise ValueError(f"action_id {action_id} is outside the released grid")

    coalition_matrix, masks = _coalition_windows(window, background)
    q_values = model_service.action_values_batch(coalition_matrix)[:, action_id]

    n_background = background.shape[0]
    values = {
        mask: float(np.mean(q_values[index * n_background:(index + 1) * n_background]))
        for index, mask in enumerate(masks)
    }

    n_features = len(FEATURE_COLUMNS)
    contributions = []
    for feature in range(n_features):
        phi = 0.0
        for mask in masks:
            if mask & (1 << feature):
                continue
            size = bin(mask).count("1")
            weight = (
                math.factorial(size)
                * math.factorial(n_features - size - 1)
                / math.factorial(n_features)
            )
            phi += weight * (values[mask | (1 << feature)] - values[mask])
        contributions.append(phi)

    q_observed = float(model_service.action_values_batch(window[None, :, :])[0, action_id])
    base_value = values[0]
    checksum_error = float(abs(sum(contributions) - (q_observed - base_value)))

    stats = reference.get("feature_labels", {})
    units = reference.get("feature_units", {})
    rows = [
        {
            "feature": name,
            "label": stats.get(name, name.replace("_", " ").title()),
            "unit": units.get(name),
            "value": round(float(np.mean(window[:, index])), 4),
            "contribution": round(float(contributions[index]), 6),
        }
        for index, name in enumerate(FEATURE_COLUMNS)
    ]
    rows.sort(key=lambda row: (-abs(row["contribution"]), row["feature"]))

    return {
        "explained_action_id": action_id,
        "method": METHOD,
        "background_version": reference["background_version"],
        "feature_names": list(FEATURE_COLUMNS),
        "feature_values": [row["value"] for row in rows],
        "contributions": [row["contribution"] for row in rows],
        "base_value": round(base_value, 6),
        "model_output": round(q_observed, 6),
        "temporal_aggregation": TEMPORAL_AGGREGATION,
        "checksum_error": round(checksum_error, 8),
        "features": rows,
    }
