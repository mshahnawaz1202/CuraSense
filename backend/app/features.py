"""Feature contract shared by the API layer, the repository and the model loader.

Order matters: it must match ``ML/data_prep/preprocessing.py`` FEATURE_COLUMNS,
which is also what the Phase 6 manifest records. ``model_service`` re-checks this
at load time, so a mismatch fails loudly instead of feeding the LSTM the wrong
columns.
"""

from __future__ import annotations

FEATURE_COLUMNS: tuple[str, ...] = (
    "map_value",
    "heart_rate",
    "lactate",
    "urine_output",
    "creatinine",
)
