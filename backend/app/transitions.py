"""Action-conditioned one-hour state transition (FR-24).

The transition is a ridge-regularised linear model fitted offline on training
transitions:

    delta_feature = intercept + sum_f beta_f * current_f + action_one_hot

It is deliberately a compact statistical model, not a mechanistic simulator.
Validation MAE/RMSE per feature are stored with the coefficients and reported
with every rollout so the estimate is not mistaken for clinical prediction.
Predicted values are clipped to the plausible measurement ranges used by the
database, and clipping is recorded by the caller.

The observed patient history is never modified: simulation reads a stored
state, advances an in-memory window, and writes only simulation tables.
"""

from __future__ import annotations

import numpy as np

from . import analysis_artifacts
from .features import FEATURE_COLUMNS

PLAUSIBLE_RANGES = {
    "map_value": (20.0, 200.0),
    "heart_rate": (20.0, 250.0),
    "lactate": (0.1, 30.0),
    "urine_output": (0.0, 2000.0),
    "creatinine": (0.1, 25.0),
}


def _design_row(current: np.ndarray, action_id: int, n_actions: int) -> np.ndarray:
    row = np.zeros(1 + len(FEATURE_COLUMNS) + n_actions, dtype=np.float64)
    row[0] = 1.0
    row[1:1 + len(FEATURE_COLUMNS)] = current
    row[1 + len(FEATURE_COLUMNS) + int(action_id)] = 1.0
    return row


def predict_next(
    current_values: np.ndarray, action_id: int, *, version: str | None = None
) -> dict:
    """Return the next raw feature vector and clipping information."""
    model = analysis_artifacts.load_transition(version)
    if list(model["feature_columns"]) != list(FEATURE_COLUMNS):
        raise ValueError("transition model feature order does not match the runtime")

    current = np.asarray(current_values, dtype=np.float64)
    if current.shape != (len(FEATURE_COLUMNS),):
        raise ValueError(f"expected {len(FEATURE_COLUMNS)} current values")

    n_actions = int(model.get("n_actions", 25))
    design = _design_row(current, action_id, n_actions)

    raw_next = []
    clipped = []
    for name in FEATURE_COLUMNS:
        coefficients = np.asarray(model["coefficients"][name], dtype=np.float64)
        if coefficients.shape != design.shape:
            raise ValueError(f"transition coefficients for {name} have the wrong shape")
        value = float(design @ coefficients) + float(current[FEATURE_COLUMNS.index(name)])
        low, high = PLAUSIBLE_RANGES[name]
        bounded = min(high, max(low, value))
        raw_next.append(bounded)
        clipped.append(bool(abs(bounded - value) > 1e-9))

    return {
        "values": np.asarray(raw_next, dtype=np.float32),
        "clipped": dict(zip(FEATURE_COLUMNS, clipped)),
        "transition_version": model["transition_version"],
        "metrics": model.get("metrics", {}),
    }
