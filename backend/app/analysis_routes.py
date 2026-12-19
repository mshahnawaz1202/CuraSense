"""Read endpoints for stored assessments and offline evaluation results."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from . import analysis_repository, analysis_service, repository
from .db import get_connection
from .schemas import (
    AssessmentOut,
    CounterfactualOut,
    EvaluationOut,
    ExplanationOut,
    RecommendationOut,
    SafetyAssessmentOut,
    UncertaintyOut,
)
from .security import current_clinician

router = APIRouter(tags=["analysis"])


def _owned_recommendation(cur, recommendation_id: int, clinician_id: int) -> dict:
    row = analysis_repository.fetch_recommendation_for_clinician(
        cur, recommendation_id, clinician_id
    )
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"Recommendation {recommendation_id} not found",
        )
    return row


@router.get(
    "/recommendations/{recommendation_id}",
    response_model=RecommendationOut,
)
def get_recommendation(
    recommendation_id: int,
    clinician: dict = Depends(current_clinician),
) -> RecommendationOut:
    """Stored recommendation with every persisted assessment part."""
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            row = analysis_repository.fetch_recommendation_for_clinician(
                cur, recommendation_id, clinician_id
            )
            if row is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Recommendation {recommendation_id} not found",
                )
            previous = repository.fetch_previous_recommendation_levels(
                cur, int(row["patient_id"]), row["state_timestamp"]
            )
            return analysis_service.recommendation_out(cur, row, previous)


@router.get(
    "/recommendations/{recommendation_id}/assessment",
    response_model=AssessmentOut,
)
def get_assessment(
    recommendation_id: int,
    clinician: dict = Depends(current_clinician),
) -> AssessmentOut:
    """Safety, confidence/OOD, SHAP and ranked alternatives for one row.

    Older recommendations that predate the linked tables return
    ``status: "legacy"`` with null parts instead of a 404; the identifier is
    still valid and must not look missing.
    """
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            row = analysis_repository.fetch_recommendation_for_clinician(
                cur, recommendation_id, clinician_id
            )
            if row is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Recommendation {recommendation_id} not found",
                )
            data = analysis_service.load(cur, row)
            return analysis_service.assessment_out(data)


@router.get(
    "/recommendations/{recommendation_id}/safety",
    response_model=SafetyAssessmentOut,
)
def get_safety(
    recommendation_id: int,
    clinician: dict = Depends(current_clinician),
) -> SafetyAssessmentOut:
    """Stored safety assessment for one owned recommendation (FR-13–FR-15)."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            row = _owned_recommendation(
                cur, recommendation_id, int(clinician["sub"])
            )
            data = analysis_service.load(cur, row)
    if not data.get("safety"):
        raise HTTPException(
            status_code=404,
            detail="Safety assessment is not stored for this recommendation",
        )
    return analysis_service._safety_out(data["safety"])


@router.get(
    "/recommendations/{recommendation_id}/uncertainty",
    response_model=UncertaintyOut,
)
def get_uncertainty(
    recommendation_id: int,
    clinician: dict = Depends(current_clinician),
) -> UncertaintyOut:
    """Stored confidence/OOD assessment (FR-16–FR-18)."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            row = _owned_recommendation(
                cur, recommendation_id, int(clinician["sub"])
            )
            data = analysis_service.load(cur, row)
    if not data.get("uncertainty"):
        raise HTTPException(
            status_code=404,
            detail="Uncertainty assessment is not stored for this recommendation",
        )
    return analysis_service._uncertainty_out(data["uncertainty"])


@router.get(
    "/recommendations/{recommendation_id}/explanation",
    response_model=ExplanationOut,
)
def get_explanation(
    recommendation_id: int,
    clinician: dict = Depends(current_clinician),
) -> ExplanationOut:
    """Stored grouped SHAP explanation (FR-19–FR-20)."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            row = _owned_recommendation(
                cur, recommendation_id, int(clinician["sub"])
            )
            data = analysis_service.load(cur, row)
    if not data.get("explanation"):
        raise HTTPException(
            status_code=404,
            detail="Explanation is not stored for this recommendation",
        )
    return analysis_service._explanation_out(data["explanation"])


@router.get(
    "/recommendations/{recommendation_id}/counterfactual",
    response_model=CounterfactualOut,
)
def get_counterfactual(
    recommendation_id: int,
    clinician: dict = Depends(current_clinician),
) -> CounterfactualOut:
    """Stored ranked model-based alternatives (FR-21–FR-22)."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            row = _owned_recommendation(
                cur, recommendation_id, int(clinician["sub"])
            )
            data = analysis_service.load(cur, row)
    if not data.get("counterfactual"):
        raise HTTPException(
            status_code=404,
            detail="Counterfactual alternatives are not stored for this recommendation",
        )
    return analysis_service._counterfactual_out(data["counterfactual"])


@router.get("/evaluations", response_model=list[EvaluationOut])
def list_evaluations(
    model_version: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    clinician: dict = Depends(current_clinician),
) -> list[EvaluationOut]:
    """Offline evaluation runs, newest first (aggregate metrics only)."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            rows = analysis_repository.fetch_evaluations(cur, model_version, limit)
    return [
        EvaluationOut(
            evaluation_id=int(row["evaluation_id"]),
            model_version=row["model_version"],
            split_id=row["split_id"],
            evaluator_version=row["evaluator_version"],
            status=row["status"],
            config=row["config"] or {},
            metrics=row["metrics"] or {},
            limitations=row["limitations"],
            created_at=row["created_at"],
        )
        for row in rows
    ]
