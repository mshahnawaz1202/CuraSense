"""
CuraSense — Shared preprocessing contract
==========================================

Single source of truth for the patient-state feature definition, imputation
values, and normalization statistics.  The SAME functions are used by the
offline trajectory builder (Phase 3), model training (Phase 4+), and the
runtime backend (Phase 8+).  This is deliberate: Guide.md rule 3 requires
training-time and runtime preprocessing to be identical logic, never two
implementations that can drift apart.

A patient state is the vector:
    [map_value, heart_rate, lactate, urine_output, creatinine]

Units:
    map_value     mmHg
    heart_rate    beats/min
    lactate       mmol/L
    urine_output  mL/hour  (trailing 6-hour average at training time)
    creatinine    mg/dL

Runtime callers that only have a single urine-output measurement can still
supply mL/hour directly; the backend is responsible for validating its input
range (Phase 8).

No third-party ML libraries are imported here on purpose, so this module can
be used by both the backend and the ML pipeline.
"""

from __future__ import annotations

import json
import os
from typing import Mapping, Sequence

import numpy as np

# ---------------------------------------------------------------------------
# Feature contract
# ---------------------------------------------------------------------------
FEATURE_COLUMNS = [
    "map_value",
    "heart_rate",
    "lactate",
    "urine_output",
    "creatinine",
]

FEATURE_LABELS = {
    "map_value": "Mean Arterial Pressure",
    "heart_rate": "Heart Rate",
    "lactate": "Lactate",
    "urine_output": "Urine Output",
    "creatinine": "Creatinine",
}

FEATURE_UNITS = {
    "map_value": "mmHg",
    "heart_rate": "beats/min",
    "lactate": "mmol/L",
    "urine_output": "mL/hour",
    "creatinine": "mg/dL",
}

# Clinically plausible bounds used for light cleaning.  Values outside these
# are treated as data-entry/measurement errors and dropped before aggregation.
PLAUSIBLE_RANGES = {
    "map_value": (20.0, 200.0),
    "heart_rate": (20.0, 250.0),
    "lactate": (0.1, 30.0),
    "urine_output": (0.0, 2000.0),   # per-hour average, deliberately generous
    "creatinine": (0.1, 25.0),
}


# ---------------------------------------------------------------------------
# Statistics / imputation
# ---------------------------------------------------------------------------
def compute_feature_stats(frame) -> dict:
    """
    Compute imputation and normalization statistics from a state table.

    `frame` must contain the FEATURE_COLUMNS.  Statistics are computed on the
    values the model will actually see (after forward-fill and imputation), so
    normalization matches inference exactly.

    NOTE: when a train/validation/test split is introduced, recompute these
    statistics on the training split only, to avoid any split leakage.
    """
    stats = {}
    for col in FEATURE_COLUMNS:
        values = frame[col].astype(float).to_numpy()
        values = values[np.isfinite(values)]
        if values.size == 0:
            raise ValueError(f"No finite values available to compute stats for {col!r}")
        stats[col] = {
            "median": float(np.median(values)),
            "mean": float(np.mean(values)),
            "std": float(np.std(values)),
            "min": float(np.min(values)),
            "max": float(np.max(values)),
            "count": int(values.size),
        }
    return stats


def save_feature_stats(stats: dict, path: str) -> None:
    """Persist feature statistics as JSON next to the trajectory artifact."""
    payload = {
        "feature_columns": FEATURE_COLUMNS,
        "feature_labels": FEATURE_LABELS,
        "feature_units": FEATURE_UNITS,
        "stats": stats,
        "imputation": "median from training-cohort observed values",
        "normalization": "(value - mean) / std",
    }
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)


def load_feature_stats(path: str) -> dict:
    """
    Load the JSON written by save_feature_stats.

    Returns the full payload (feature metadata + a "stats" mapping).  The
    functions below also accept this payload directly, so callers can pass the
    result straight through without unwrapping it.
    """
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _unwrap_stats(stats: dict) -> dict:
    """Accept either the saved payload or the inner column->stats mapping."""
    if "stats" in stats and "feature_columns" in stats:
        return stats["stats"]
    return stats


def normalize_features(frame, stats: dict) -> np.ndarray:
    """Return a float32 matrix of z-scored features, in FEATURE_COLUMNS order."""
    stats = _unwrap_stats(stats)
    columns = []
    for col in FEATURE_COLUMNS:
        mean = stats[col]["mean"]
        std = stats[col]["std"] or 1.0
        columns.append((frame[col].astype(float).to_numpy() - mean) / std)
    return np.stack(columns, axis=1).astype(np.float32)


def build_state_vector(measurements: Mapping[str, float], stats: dict) -> np.ndarray:
    """
    Build one normalized state vector from raw measurements.

    Missing values are imputed with the training median, the same rule used by
    the offline pipeline.  Unknown keys are ignored; only FEATURE_COLUMNS are
    consumed.
    """
    stats = _unwrap_stats(stats)
    vector = []
    for col in FEATURE_COLUMNS:
        raw = measurements.get(col)
        value = stats[col]["median"] if raw is None else float(raw)
        mean = stats[col]["mean"]
        std = stats[col]["std"] or 1.0
        vector.append((value - mean) / std)
    return np.asarray(vector, dtype=np.float32)


def denormalize_vector(vector: Sequence[float], stats: dict) -> dict:
    """Convert a normalized vector back to named raw clinical values."""
    stats = _unwrap_stats(stats)
    values = np.asarray(vector, dtype=float)
    return {
        col: float(values[i] * (stats[col]["std"] or 1.0) + stats[col]["mean"])
        for i, col in enumerate(FEATURE_COLUMNS)
    }
