"""Patient list and detail for the dashboard and per-patient wizard.

All routes here require an authenticated clinician (bearer session token);
model-facing routes are also authenticated and ownership-scoped.
"""

from __future__ import annotations

from typing import Any

import psycopg2
from fastapi import APIRouter, Depends, HTTPException, status

from . import analysis_repository, analysis_service, repository, safety
from .db import get_connection
from .features import FEATURE_COLUMNS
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
    StoredStateListResponse,
    StoredStateOut,
)
from .security import current_clinician

router = APIRouter(prefix="/patients", tags=["patients"])
states_router = APIRouter(tags=["patients"])


def imputed_from_observed(observed: dict[str, bool] | None) -> list[str]:
    """Feature names recorded as missing/imputed at state entry (FR-04)."""
    if not observed:
        return []
    return [
        name for name in FEATURE_COLUMNS if observed.get(name) is False
    ]


def state_out_from_dict(row: dict[str, Any]) -> StateOut:
    observed = row.get("observed_features") or None
    return StateOut(
        state_id=int(row["state_id"]),
        timestamp=row["timestamp"],
        map_value=float(row["map_value"]),
        heart_rate=float(row["heart_rate"]),
        lactate=float(row["lactate"]),
        urine_output=float(row["urine_output"]),
        creatinine=float(row["creatinine"]),
        observed_features=observed,
        imputed_features=imputed_from_observed(observed),
        recommendation_id=(
            int(row["recommendation_id"])
            if row.get("recommendation_id") is not None
            else None
        ),
        additional_features=row.get("additional_features") or {},
    )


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
        source_id=row.get("source_id"),
    )


def _state_out(row: dict[str, Any]) -> StateOut | None:
    if row.get("latest_state_id") is None:
        return None
    observed = row.get("latest_state_observed_features") or None
    return StateOut(
        state_id=int(row["latest_state_id"]),
        timestamp=row["latest_state_timestamp"],
        map_value=float(row["map_value"]),
        heart_rate=float(row["heart_rate"]),
        lactate=float(row["lactate"]),
        urine_output=float(row["urine_output"]),
        creatinine=float(row["creatinine"]),
        observed_features=observed,
        imputed_features=imputed_from_observed(observed),
        recommendation_id=(
            int(row["recommendation_id"])
            if row.get("recommendation_id") is not None
            else None
        ),
        additional_features=row.get("additional_features") or {},
    )


def _safety_for(cur, row: dict[str, Any]) -> dict[str, object]:
    stored = analysis_repository.fetch_safety(cur, int(row["recommendation_id"]))
    if stored is not None:
        return {
            "is_safe": bool(stored["is_safe"]),
            "flag_reason": stored["flag_reason"],
            "safety_baseline": stored["baseline_source"],
        }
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
                    uncertainty_row = analysis_repository.fetch_uncertainty(
                        cur, int(row["recommendation_id"])
                    )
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
                        model_version=row.get("recommendation_model_version"),
                        assessment_status=(
                            row.get("recommendation_assessment_status") or "legacy"
                        ),
                        confidence_score=(
                            uncertainty_row["confidence_score"]
                            if uncertainty_row
                            else None
                        ),
                        is_ood=(
                            bool(uncertainty_row["is_ood"])
                            if uncertainty_row
                            else None
                        ),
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
                recommendation_row = (
                    analysis_repository.fetch_recommendation_for_clinician(
                        cur, int(row["recommendation_id"]), clinician_id
                    )
                )
                if recommendation_row is not None:
                    previous = repository.fetch_previous_recommendation_levels(
                        cur,
                        patient_id,
                        recommendation_row["state_timestamp"],
                    )
                    recommendation = analysis_service.recommendation_out(
                        cur, recommendation_row, previous
                    )

    return PatientDetailResponse(
        patient=_patient_out(row),
        latest_state=_state_out(row),
        latest_recommendation=recommendation,
        history=[state_out_from_dict(state) for state in history],
    )


@states_router.get("/stored-states", response_model=StoredStateListResponse)
def list_stored_states(
    clinician: dict = Depends(current_clinician),
) -> StoredStateListResponse:
    """Every stored patient state owned by the clinician (FR-01 selection).

    Includes provenance (``source_id`` and ``additional_features``), the
    observation/imputation flags and whether a recommendation is already
    stored, so the UI can select a MIMIC-derived state or switch between
    assessed and unassessed states of the same patient.
    """
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            rows = repository.list_stored_states(cur, clinician_id)
    return StoredStateListResponse(
        states=[
            StoredStateOut(
                **state_out_from_dict(row).model_dump(),
                patient_id=int(row["patient_id"]),
                full_name=row.get("full_name"),
                source_id=row.get("source_id"),
                additional_features=row.get("additional_features") or {},
            )
            for row in rows
        ]
    )
