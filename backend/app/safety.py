"""Basic safety constraint module (Guide Phase 10).

Rule
----
A recommendation is flagged when either drug level moves by more than
``SAFETY_MAX_LEVEL_JUMP`` levels from the patient's previous treatment level.

Baseline
--------
This prototype does not record administered treatments (the
``treatment_action_record`` table is the fixed action space, not an
administration log), so the previous level is taken from the patient's most
recent *stored recommendation* for an earlier state. When there is no earlier
recommendation the discontinuity check has no baseline: ``is_safe`` is true and
``safety_baseline`` is ``"none"`` so callers can tell "checked and safe" apart
from "nothing to check".

The threshold is read from ``SAFETY_MAX_LEVEL_JUMP`` because the clinically
validated threshold is still to be confirmed (Guide Phase 10). This is a basic
discontinuity guard, not a clinically validated constraint set.
"""

from __future__ import annotations

import os

DEFAULT_MAX_LEVEL_JUMP = 2


def max_level_jump() -> int:
    raw = os.environ.get("SAFETY_MAX_LEVEL_JUMP", str(DEFAULT_MAX_LEVEL_JUMP))
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return DEFAULT_MAX_LEVEL_JUMP


def assess(
    levels: tuple[int, int],
    previous: tuple[int, int] | None,
) -> dict[str, object]:
    """Return ``is_safe``, ``flag_reason`` and ``safety_baseline``.

    ``levels`` is (iv_fluid_level, vasopressor_level) for the new recommendation;
    ``previous`` is the same pair from the prior recommendation, or None.
    """
    threshold = max_level_jump()

    if previous is None:
        return {
            "is_safe": True,
            "flag_reason": None,
            "safety_baseline": "none",
        }

    iv_level, vasopressor_level = levels
    previous_iv, previous_vasopressor = previous
    jumps = []
    if abs(iv_level - previous_iv) > threshold:
        jumps.append(
            f"IV fluid level {previous_iv} -> {iv_level} "
            f"(change of {abs(iv_level - previous_iv)}; limit {threshold})"
        )
    if abs(vasopressor_level - previous_vasopressor) > threshold:
        jumps.append(
            f"vasopressor level {previous_vasopressor} -> {vasopressor_level} "
            f"(change of {abs(vasopressor_level - previous_vasopressor)}; "
            f"limit {threshold})"
        )

    if jumps:
        return {
            "is_safe": False,
            "flag_reason": "; ".join(jumps) + ".",
            "safety_baseline": "previous_recommendation",
        }

    return {
        "is_safe": True,
        "flag_reason": None,
        "safety_baseline": "previous_recommendation",
    }
