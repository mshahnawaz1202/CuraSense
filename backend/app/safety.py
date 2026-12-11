"""Basic safety constraint module.

Rule
----
A recommendation is flagged when either drug level moves by more than
``SAFETY_MAX_LEVEL_JUMP`` levels from the patient's previous treatment level.

Baseline
--------
This build does not record administered treatments (the
``treatment_action_record`` table is the fixed action space, not an
administration log), so the previous level is taken from the patient's most
recent *stored recommendation* for an earlier state. When there is no earlier
recommendation the discontinuity check has no baseline: ``is_safe`` is true and
``safety_baseline`` is ``"none"`` so callers can tell "checked and safe" apart
from "nothing to check".

The threshold is read from ``SAFETY_MAX_LEVEL_JUMP`` because the clinically
validated threshold is still to be confirmed. This is a basic
discontinuity guard, not a clinically validated constraint set.
"""

from __future__ import annotations

import os

DEFAULT_MAX_LEVEL_JUMP = 2
RULE_VERSION = "level_jump_v1"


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
    """Return the stored safety fields for one action.

    ``levels`` is (iv_fluid_level, vasopressor_level) for the action being
    assessed; ``previous`` is the same pair from the prior recommendation, or
    None. The threshold, rule version and baseline levels are returned so a
    later read does not depend on the current configuration (FR-13–FR-15).
    """
    threshold = max_level_jump()

    if previous is None:
        return {
            "status": "unavailable",
            "is_safe": True,
            "flag_reason": None,
            "safety_baseline": "none",
            "rule_version": RULE_VERSION,
            "max_level_jump": threshold,
            "baseline_iv_fluid_level": None,
            "baseline_vasopressor_level": None,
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

    base = {
        "status": "flagged" if jumps else "safe",
        "is_safe": not jumps,
        "flag_reason": ("; ".join(jumps) + ".") if jumps else None,
        "safety_baseline": "previous_recommendation",
        "rule_version": RULE_VERSION,
        "max_level_jump": threshold,
        "baseline_iv_fluid_level": previous_iv,
        "baseline_vasopressor_level": previous_vasopressor,
    }
    return base


def select_action(
    action_values: dict[str, float],
    levels,
    previous: tuple[int, int] | None,
) -> dict[str, object]:
    """Apply the level-jump rule to the ranked policy candidates.

    The policy's highest-valued action is the *candidate*. If it is flagged and
    another candidate is within the jump limit, the highest-valued safe action
    becomes the selected action. The candidate, selected action and decision are
    all returned so the original flag survives in storage (FR-11, FR-15).
    """
    ranked = sorted(
        ((int(action_id), float(value)) for action_id, value in action_values.items()),
        key=lambda item: (-item[1], item[0]),
    )
    candidate_id = ranked[0][0]
    candidate_assessment = assess(levels(candidate_id), previous)

    if previous is None:
        return {
            "candidate_action_id": candidate_id,
            "selected_action_id": candidate_id,
            "decision": "no_baseline",
            "candidate_assessment": candidate_assessment,
            "assessment": candidate_assessment,
        }

    if candidate_assessment["is_safe"]:
        return {
            "candidate_action_id": candidate_id,
            "selected_action_id": candidate_id,
            "decision": "kept",
            "candidate_assessment": candidate_assessment,
            "assessment": candidate_assessment,
        }

    for action_id, _value in ranked[1:]:
        assessment = assess(levels(action_id), previous)
        if assessment["is_safe"]:
            return {
                "candidate_action_id": candidate_id,
                "selected_action_id": action_id,
                "decision": "replaced",
                "candidate_assessment": candidate_assessment,
                "assessment": assessment,
            }

    # No candidate satisfies the rule; the flagged action is retained and shown.
    return {
        "candidate_action_id": candidate_id,
        "selected_action_id": candidate_id,
        "decision": "kept",
        "candidate_assessment": candidate_assessment,
        "assessment": candidate_assessment,
    }
