"""Orchestration for the persisted recommendation assessments.

The policy produces an action; this module produces the four linked results
(safety, confidence/OOD, grouped SHAP, ranked alternatives), stores them with
the recommendation, and reads them back for a reload. Computation failures are
contained: a missing analysis artifact marks that part ``unavailable`` and the
recommendation itself is still stored and returned.

Nothing here writes to the model artifact directory or to patient history.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from . import (
    analysis_artifacts,
    analysis_repository,
    explain,
    model_service,
    repository,
    safety,
    uncertainty,
)
from .features import FEATURE_COLUMNS

logger = logging.getLogger("curasense.analysis")

ASSESSMENT_PARTS = ("safety", "uncertainty", "explanation", "alternatives")


def _level_pair(action_id: int) -> tuple[int, int]:
    """Action grid contract: action_id = iv_fluid_level * 5 + vasopressor_level."""
    return action_id // 5, action_id % 5


def build_window(
    cur, state: dict[str, Any], window_hours: int
) -> tuple[np.ndarray, list[str], list[str]]:
    """Trailing window plus observed/imputed feature names for the last row.

    Older states stored before observed flags existed have ``{}``; those are
    reported as unknown instead of being labelled imputed.
    """
    rows = repository.fetch_window_with_flags(
        cur, state["patient_id"], state["timestamp"], window_hours
    )
    if not rows:
        raise ValueError(f"no usable history for state {state['state_id']}")
    values = np.asarray([row["values"] for row in rows], dtype=np.float32)
    missing = window_hours - values.shape[0]
    if missing > 0:
        values = np.concatenate(
            [np.repeat(values[:1], missing, axis=0), values], axis=0
        )

    observed = rows[-1].get("observed") or {}
    imputed = [
        name for name in FEATURE_COLUMNS if observed and not observed.get(name, True)
    ]
    missing_features = [name for name in FEATURE_COLUMNS if observed and not observed.get(name, True)]
    # A feature that was supplied but is out of range is rejected upstream, so
    # the imputed set and the missing set coincide for stored states.
    return values, missing_features, imputed


def rank_alternatives(
    action_values: dict[str, float],
    selected_action_id: int,
    levels: dict[int, tuple[int, int]],
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Rank every stored Q-value; the selected action is marked, never moved."""
    ranked = sorted(
        ((int(action_id), float(value)) for action_id, value in action_values.items()),
        key=lambda item: (-item[1], item[0]),
    )
    if limit is not None:
        ranked = ranked[:limit]
    rows = []
    for rank, (action_id, value) in enumerate(ranked, start=1):
        iv_level, vasopressor_level = levels.get(action_id, _level_pair(action_id))
        rows.append(
            {
                "rank": rank,
                "action_id": action_id,
                "iv_fluid_level": int(iv_level),
                "vasopressor_level": int(vasopressor_level),
                "q_value": round(value, 6),
                "is_selected": action_id == int(selected_action_id),
                "action_label": f"A{action_id}",
            }
        )
    return rows


def compute(
    window: np.ndarray,
    action_values: dict[str, float],
    selected_action_id: int,
    levels: dict[int, tuple[int, int]],
    *,
    missing_features: list[str],
    imputed_features: list[str],
    version: str,
) -> tuple[dict[str, Any], dict[str, str | None]]:
    """Compute explanation, uncertainty and alternatives; report per-part status.

    Safety is computed by the caller because it needs the previous treatment
    levels. A part that cannot be produced is recorded as ``unavailable`` with
    the reason, and the remaining parts are still returned.
    """
    results: dict[str, Any] = {}
    statuses: dict[str, str | None] = {}

    try:
        results["uncertainty"] = uncertainty.assess(
            window,
            action_values,
            missing_features=missing_features,
            imputed_features=imputed_features,
            version=version,
        )
        statuses["uncertainty"] = "complete"
    except (analysis_artifacts.AnalysisUnavailable, ValueError) as exc:
        logger.warning("Uncertainty assessment unavailable: %s", exc)
        statuses["uncertainty"] = "unavailable"

    try:
        results["explanation"] = explain.explain_action(
            window, selected_action_id, version=version
        )
        statuses["explanation"] = "complete"
    except (analysis_artifacts.AnalysisUnavailable, ValueError, RuntimeError) as exc:
        logger.warning("Explanation unavailable: %s", exc)
        statuses["explanation"] = "unavailable"

    try:
        results["alternatives"] = rank_alternatives(
            action_values, selected_action_id, levels
        )
        statuses["alternatives"] = "complete"
    except (KeyError, TypeError, ValueError) as exc:
        logger.warning("Ranked alternatives unavailable: %s", exc)
        statuses["alternatives"] = "unavailable"

    return results, statuses


def store(
    cur,
    recommendation_id: int,
    state_id: int,
    model_version: str,
    safety_result: dict[str, Any],
    candidate_action_id: int,
    selected_action_id: int,
    decision: str,
    results: dict[str, Any],
    statuses: dict[str, str | None],
) -> None:
    """Persist every available part and the completion state, in one call."""
    analysis_repository.insert_safety(
        cur,
        recommendation_id,
        safety_result,
        candidate_action_id,
        selected_action_id,
        decision,
    )
    statuses["safety"] = "complete"

    if "uncertainty" in results:
        analysis_repository.insert_uncertainty(
            cur, recommendation_id, results["uncertainty"]
        )
    if "explanation" in results:
        analysis_repository.insert_explanation(
            cur, recommendation_id, results["explanation"]
        )
    if "alternatives" in results:
        analysis_repository.insert_alternatives(
            cur, recommendation_id, results["alternatives"]
        )

    complete = sum(1 for part in ASSESSMENT_PARTS if statuses.get(part) == "complete")
    status = "complete" if complete == len(ASSESSMENT_PARTS) else (
        "partial" if complete else "failed"
    )
    analysis_repository.upsert_assessment(
        cur,
        recommendation_id,
        state_id,
        model_version,
        status,
        statuses,
        error=None
        if status == "complete"
        else "; ".join(
            f"{part}: {statuses.get(part)}"
            for part in ASSESSMENT_PARTS
            if statuses.get(part) != "complete"
        )
        or None,
    )
    analysis_repository.update_assessment_status(cur, recommendation_id, status)


def _fetch_linked(cur, recommendation_id: int) -> dict[str, Any]:
    """Read the linked assessment rows once so callers can share them.

    ``response_fields`` and ``load`` need the same five rows; without sharing
    they double the number of network round-trips on a remote database.
    """
    return {
        "assessment": analysis_repository.fetch_assessment(cur, recommendation_id),
        "safety": analysis_repository.fetch_safety(cur, recommendation_id),
        "uncertainty": analysis_repository.fetch_uncertainty(cur, recommendation_id),
        "explanation": analysis_repository.fetch_explanation(cur, recommendation_id),
        "alternatives": analysis_repository.fetch_alternatives(cur, recommendation_id),
    }


def load(
    cur,
    recommendation_row: dict[str, Any],
    linked: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read the stored parts for one recommendation (legacy rows stay legacy)."""
    recommendation_id = int(recommendation_row["recommendation_id"])
    if linked is None:
        linked = _fetch_linked(cur, recommendation_id)
    assessment = linked["assessment"]
    data: dict[str, Any] = {
        "recommendation_id": recommendation_id,
        "state_id": int(recommendation_row["state_id"]),
        "model_version": recommendation_row.get("model_version")
        or (assessment or {}).get("model_version")
        or "unknown",
        "status": (assessment or {}).get("status")
        or recommendation_row.get("assessment_status")
        or "legacy",
        "error": (assessment or {}).get("error"),
        "safety": None,
        "uncertainty": None,
        "explanation": None,
        "counterfactual": None,
    }
    if data["status"] == "legacy":
        return data

    data["safety"] = linked["safety"]
    data["uncertainty"] = linked["uncertainty"]
    explanation = linked["explanation"]
    if explanation is not None:
        details = explanation.get("details") or {}
        explanation["features"] = details.get("features", [])
        data["explanation"] = explanation
    alternatives = linked["alternatives"]
    if alternatives:
        for item in alternatives:
            item["action_label"] = f"A{item['action_id']}"
        selected = next(
            (
                int(item["action_id"])
                for item in alternatives
                if item.get("is_selected")
            ),
            int(recommendation_row["recommended_action_id"]),
        )
        data["counterfactual"] = {
            "recommendation_id": recommendation_id,
            "selected_action_id": selected,
            "candidate_action_id": int(
                recommendation_row.get("candidate_action_id") or selected
            ),
            "model_based": True,
            "interpretation_limit": (
                "Model-based policy values, not causal estimates of individual "
                "outcome."
            ),
            "alternatives": alternatives,
            "created_at": recommendation_row.get("created_at"),
        }
    return data


def response_fields(
    cur,
    recommendation: dict[str, Any],
    linked: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Flat fields for RecommendationOut from stored rows (no recomputation)."""
    recommendation_id = int(recommendation["recommendation_id"])
    if linked is None:
        linked = _fetch_linked(cur, recommendation_id)
    uncertainty_row = linked["uncertainty"]
    safety_row = linked["safety"]
    alternatives = linked["alternatives"]
    fields: dict[str, Any] = {
        "model_version": recommendation.get("model_version"),
        "candidate_action_id": recommendation.get("candidate_action_id"),
        "selection_reason": recommendation.get("selection_reason"),
        "assessment_status": recommendation.get("assessment_status") or "legacy",
    }
    if safety_row is not None:
        fields["safety_status"] = safety_row["status"]
    if recommendation.get("candidate_action_id") is not None:
        fields["candidate_action_label"] = f"A{recommendation['candidate_action_id']}"
        fields["was_replaced"] = (
            int(recommendation["candidate_action_id"])
            != int(recommendation["recommended_action_id"])
        )
    if uncertainty_row is not None:
        fields.update(
            {
                "confidence_score": uncertainty_row["confidence_score"],
                "confidence_method": uncertainty_row["confidence_method"],
                "is_ood": uncertainty_row["is_ood"],
                "ood_score": uncertainty_row["ood_score"],
                "ood_threshold": uncertainty_row["ood_threshold"],
                "reference_version": uncertainty_row["reference_version"],
                "missing_features": uncertainty_row["missing_features"] or [],
                "imputed_features": uncertainty_row["imputed_features"] or [],
            }
        )
    if alternatives:
        fields["alternatives"] = [
            {
                "rank": item["rank"],
                "action_id": item["action_id"],
                "action_label": f"A{item['action_id']}",
                "iv_fluid_level": item["iv_fluid_level"],
                "vasopressor_level": item["vasopressor_level"],
                "q_value": item["q_value"],
                "is_selected": item["is_selected"],
            }
            for item in alternatives
        ]
    return fields


def action_levels(cur) -> dict[int, tuple[int, int]]:
    """Action grid read from the database (frozen treatment action space)."""
    cur.execute(
        "SELECT action_id, iv_fluid_level, vasopressor_level FROM treatment_action_record"
    )
    return {
        int(row[0]): (int(row[1]), int(row[2])) for row in cur.fetchall()
    }


def ensure_analysis_ready() -> tuple[bool, str | None]:
    """Cheap pre-flight used by /health and the UI banner.

    Never raises: a missing or corrupt artefact is reported as a degraded
    capability so the API still answers liveness checks.
    """
    version = model_service.artifact_version()
    if not version:
        return False, "No model version"
    try:
        analysis_artifacts.load_reference(version)
        analysis_artifacts.load_background(version)
    except analysis_artifacts.AnalysisUnavailable as exc:
        return False, str(exc)
    except Exception as exc:  # corrupt JSON, bad numpy file, wrong schema
        return False, f"{exc.__class__.__name__}: {exc}"
    return True, None

# ---------------------------------------------------------------------------
# Response builders (shared by the recommendation and patient routes)
# ---------------------------------------------------------------------------
def _safety_out(row: dict[str, Any]) -> "SafetyAssessmentOut":
    from .schemas import SafetyAssessmentOut

    return SafetyAssessmentOut(
        recommendation_id=int(row["recommendation_id"]),
        status=row["status"],
        is_safe=bool(row["is_safe"]),
        rule_version=row["rule_version"],
        baseline_source=row["baseline_source"],
        baseline_iv_fluid_level=row["baseline_iv_fluid_level"],
        baseline_vasopressor_level=row["baseline_vasopressor_level"],
        max_level_jump=int(row["max_level_jump"]),
        candidate_action_id=int(row["candidate_action_id"]),
        selected_action_id=int(row["selected_action_id"]),
        decision=row["decision"],
        flag_reason=row["flag_reason"],
        created_at=row["created_at"],
    )


def _uncertainty_out(row: dict[str, Any]) -> "UncertaintyOut":
    from .schemas import UncertaintyOut

    return UncertaintyOut(
        recommendation_id=int(row["recommendation_id"]),
        confidence_score=float(row["confidence_score"]),
        confidence_method=row["confidence_method"],
        confidence_scale=row["confidence_scale"],
        q_margin=row["q_margin"],
        is_ood=bool(row["is_ood"]),
        ood_score=float(row["ood_score"]),
        ood_threshold=float(row["ood_threshold"]),
        reference_version=row["reference_version"],
        missing_features=list(row["missing_features"] or []),
        imputed_features=list(row["imputed_features"] or []),
        details=row["details"] or {},
        created_at=row["created_at"],
    )


def _explanation_out(row: dict[str, Any]) -> "ExplanationOut":
    from .schemas import ExplanationOut, FeatureContribution

    return ExplanationOut(
        recommendation_id=int(row["recommendation_id"]),
        explained_action_id=int(row["explained_action_id"]),
        method=row["method"],
        background_version=row["background_version"],
        base_value=float(row["base_value"]),
        model_output=float(row["model_output"]),
        temporal_aggregation=row["temporal_aggregation"],
        checksum_error=float(row["checksum_error"]),
        contributions=[
            FeatureContribution(
                feature=item["feature"],
                label=item.get("label", item["feature"]),
                unit=item.get("unit"),
                value=float(item["value"]),
                contribution=float(item["contribution"]),
            )
            for item in row.get("features", [])
        ],
        created_at=row["created_at"],
    )


def _counterfactual_out(data: dict[str, Any]) -> "CounterfactualOut":
    from .schemas import AlternativeOut, CounterfactualOut

    return CounterfactualOut(
        recommendation_id=int(data["recommendation_id"]),
        selected_action_id=int(data["selected_action_id"]),
        candidate_action_id=int(data["candidate_action_id"]),
        model_based=True,
        interpretation_limit=data["interpretation_limit"],
        alternatives=[
            AlternativeOut(
                rank=int(item["rank"]),
                action_id=int(item["action_id"]),
                action_label=item["action_label"],
                iv_fluid_level=int(item["iv_fluid_level"]),
                vasopressor_level=int(item["vasopressor_level"]),
                q_value=float(item["q_value"]),
                is_selected=bool(item["is_selected"]),
            )
            for item in data["alternatives"]
        ],
        created_at=data.get("created_at") or _now(),
    )


def _now():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc)


def assessment_out(data: dict[str, Any]) -> "AssessmentOut":
    from .schemas import AssessmentOut

    return AssessmentOut(
        recommendation_id=int(data["recommendation_id"]),
        state_id=int(data["state_id"]),
        model_version=data["model_version"],
        status=data["status"],
        error=data.get("error"),
        safety=_safety_out(data["safety"]) if data.get("safety") else None,
        uncertainty=(
            _uncertainty_out(data["uncertainty"])
            if data.get("uncertainty")
            else None
        ),
        explanation=(
            _explanation_out(data["explanation"])
            if data.get("explanation")
            else None
        ),
        counterfactual=(
            _counterfactual_out(data["counterfactual"])
            if data.get("counterfactual")
            else None
        ),
    )


def recommendation_out(
    cur, row: dict[str, Any], previous_levels: tuple[int, int] | None
) -> "RecommendationOut":
    """Build the API recommendation from stored rows only."""
    from .schemas import RecommendationOut

    recommendation_id = int(row["recommendation_id"])
    linked = _fetch_linked(cur, recommendation_id)
    fields = response_fields(cur, row, linked=linked)
    data = load(cur, row, linked=linked)

    if data.get("safety"):
        safety_row = data["safety"]
        is_safe = bool(safety_row["is_safe"])
        flag_reason = safety_row["flag_reason"]
        baseline = safety_row["baseline_source"]
    else:
        result = safety.assess(
            (int(row["iv_fluid_level"]), int(row["vasopressor_level"])),
            previous_levels,
        )
        is_safe = bool(result["is_safe"])
        flag_reason = result["flag_reason"]
        baseline = result["safety_baseline"]

    return RecommendationOut(
        recommendation_id=recommendation_id,
        state_id=int(row["state_id"]),
        iv_fluid_level=int(row["iv_fluid_level"]),
        vasopressor_level=int(row["vasopressor_level"]),
        action_label=f"A{int(row['recommended_action_id'])}",
        action_values={
            str(key): float(value) for key, value in (row["action_values"] or {}).items()
        },
        is_safe=is_safe,
        flag_reason=flag_reason,
        safety_baseline=baseline,
        created_at=row["created_at"],
        assessment=assessment_out(data),
        **fields,
    )
