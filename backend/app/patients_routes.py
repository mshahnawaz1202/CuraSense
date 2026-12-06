"""Patient list and detail for the dashboard and per-patient wizard.

These routes are authenticated (clinician bearer token) because they expose the
cohort; the two model-facing endpoints (`POST /patient-states`,
`POST /recommendations`) remain unauthenticated as documented in docs/11.
"""

from __future__ import annotations

from typing import Any

import psycopg2
from fastapi import APIRouter, Depends, HTTPException, status

from . import repository, safety
from .db import get_connection
from .schemas import (
    PatientDetailResponse,
    PatientListItem,
    PatientListResponse,
    PatientOut,
    PatientStatusUpdate,
    PatientUpdateRequest,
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
        status=row.get("status") or "Stable",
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
def list_patients(clinician: dict = Depends(current_clinician)) -> PatientListResponse:
    """Every patient owned by the signed-in clinician, with latest safety status."""
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            rows = repository.list_patients(cur, clinician_id)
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


@router.patch("/{patient_id}", response_model=PatientOut)
def update_patient(
    patient_id: int,
    payload: PatientUpdateRequest,
    clinician: dict = Depends(current_clinician),
) -> PatientOut:
    """Update the editable bedside details for one patient.

    The MRN is the patient identifier, so changing it moves the patient row and
    its state history to the new identifier. Clinical measurements are stored
    separately by the next POST /patient-states call.
    """
    clinician_id = int(clinician["sub"])
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                new_id = repository.update_patient_identity(
                    cur, clinician_id, patient_id, payload.patient_id, payload.full_name
                )
                row = repository.fetch_patient(cur, clinician_id, new_id)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient {patient_id} not found",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"MRN {payload.patient_id} is already in use",
        ) from exc
    except psycopg2.errors.UniqueViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"MRN {payload.patient_id} is already in use",
        ) from exc

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient {patient_id} not found",
        )
    return _patient_out(row)


@router.patch("/{patient_id}/status", response_model=PatientOut)
def update_patient_status(
    patient_id: int,
    payload: PatientStatusUpdate,
    clinician: dict = Depends(current_clinician),
) -> PatientOut:
    """Change the clinician-facing patient status from the table or patient view."""
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            updated = repository.update_patient_status(
                cur, clinician_id, patient_id, payload.status
            )
            row = (
                repository.fetch_patient(cur, clinician_id, patient_id)
                if updated
                else None
            )

    if not updated or row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient {patient_id} not found",
        )
    return _patient_out(row)


@router.get("/{patient_id}", response_model=PatientDetailResponse)
def get_patient(
    patient_id: int, clinician: dict = Depends(current_clinician)
) -> PatientDetailResponse:
    """One patient owned by the signed-in clinician, with history and recommendation."""
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            row = repository.fetch_patient(cur, clinician_id, patient_id)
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
