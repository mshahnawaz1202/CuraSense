"""Patient list and detail for the dashboard and per-patient wizard.

These routes are authenticated (clinician bearer token) because they expose the
cohort; the two model-facing endpoints (`POST /patient-states`,
`POST /recommendations`) remain unauthenticated as documented in docs/11.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from . import repository, safety
from .db import get_connection
from .schemas import (
    PatientDetailResponse,
    PatientListItem,
    PatientListResponse,
    PatientOut,
    RecommendationOut,
    RecommendationSummary,
    StateOut,
)
from .security import current_clinician

router = APIRouter(prefix="/patients", tags=["patients"])


def _patient_out(row: dict[str, Any]) -> PatientOut:
    context = row.get("additional_features") or {}
    weight = context.get("weight_kg")
    return PatientOut(
        patient_id=int(row["patient_id"]),
        full_name=row.get("full_name"),
        bed_number=context.get("bed_number"),
        age=context.get("age"),
        sex=context.get("sex"),
        weight_kg=float(weight) if weight is not None else None,
        sepsis_day=context.get("sepsis_day"),
        hours_post_triage=context.get("hours_post_triage"),
        created_at=row["patient_created_at"],
    )


def _state_out(row: dict[str, Any]) -> StateOut | None:
    if row.get("latest_state_id") is None:
        return None
    return StateOut(
        state_id=int(row["latest_state_id"]),
        timestamp=row["latest_state_timestamp"],
        map_value=float(row["map_value"]),
        heart_rate=float(row["heart_rate"]),
        lactate=float(row["lactate"]),
        urine_output=float(row["urine_output"]),
        creatinine=float(row["creatinine"]),
    )


def _safety_for(cur, row: dict[str, Any]) -> dict[str, object]:
    previous = repository.fetch_previous_recommendation_levels(
        cur,
        int(row["patient_id"]),
        row["recommendation_state_timestamp"],
    )
    levels = (int(row["iv_fluid_level"]), int(row["vasopressor_level"]))
    return safety.assess(levels, previous)


@router.get("", response_model=PatientListResponse)
def list_patients(_: dict = Depends(current_clinician)) -> PatientListResponse:
    """Every patient with their latest state and recommendation safety status."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            rows = repository.list_patients(cur)
            items = []
            for row in rows:
                recommendation = None
                if row["recommendation_id"] is not None:
                    result = _safety_for(cur, row)
                    recommendation = RecommendationSummary(
                        recommendation_id=int(row["recommendation_id"]),
                        state_id=int(row["recommendation_state_id"]),
                        action_label=f"A{int(row['recommended_action_id'])}",
                        iv_fluid_level=int(row["iv_fluid_level"]),
                        vasopressor_level=int(row["vasopressor_level"]),
                        is_safe=bool(result["is_safe"]),
                        flag_reason=result["flag_reason"],
                        safety_baseline=result["safety_baseline"],
                        created_at=row["recommendation_created_at"],
                    )
                items.append(
                    PatientListItem(
                        patient=_patient_out(row),
                        latest_state=_state_out(row),
                        latest_recommendation=recommendation,
                    )
                )
    return PatientListResponse(patients=items)


@router.get("/{patient_id}", response_model=PatientDetailResponse)
def get_patient(
    patient_id: int, _: dict = Depends(current_clinician)
) -> PatientDetailResponse:
    """One patient, their state history, and their latest full recommendation."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            row = repository.fetch_patient(cur, patient_id)
            if row is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Patient {patient_id} not found",
                )

            history = repository.fetch_state_history(cur, patient_id)
            recommendation = None
            if row["recommendation_id"] is not None:
                result = _safety_for(cur, row)
                recommendation = RecommendationOut(
                    recommendation_id=int(row["recommendation_id"]),
                    iv_fluid_level=int(row["iv_fluid_level"]),
                    vasopressor_level=int(row["vasopressor_level"]),
                    action_label=f"A{int(row['recommended_action_id'])}",
                    action_values={
                        str(action_id): float(value)
                        for action_id, value in row["action_values"].items()
                    },
                    is_safe=bool(result["is_safe"]),
                    flag_reason=result["flag_reason"],
                    safety_baseline=result["safety_baseline"],
                    created_at=row["recommendation_created_at"],
                )

    return PatientDetailResponse(
        patient=_patient_out(row),
        latest_state=_state_out(row),
        latest_recommendation=recommendation,
        history=[StateOut(**state) for state in history],
    )
