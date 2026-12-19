"""
CuraSense — FastAPI application entry point.

Clinical decision-support system for a Final Year Project (FAST-NUCES, 2026).
It does NOT administer treatment, interact with real patients, or replace
physicians.

Runtime scope: patient state entry and stored-state selection (FR-01–FR-06),
the frozen LSTM + offline DRL recommendation with persisted safety, confidence
/OOD, grouped SHAP, ranked alternatives and multi-step simulation
(FR-07–FR-27), dashboard reads and offline evaluation retrieval
(FR-28–FR-42), and authenticated clinician sessions (FR-43–FR-48).
"""

from __future__ import annotations

import json
import logging
import os
from contextlib import asynccontextmanager

import numpy as np
import psycopg2
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import analysis_repository, analysis_service, model_service, repository, safety, sessions
from .analysis_routes import router as analysis_router
from .auth_routes import router as auth_router
from .dashboard_routes import router as dashboard_router
from .db import get_connection, load_env
from .features import FEATURE_COLUMNS
from .patients_routes import router as patients_router, states_router
from .security import current_clinician
from .simulation_routes import router as simulation_router
from .schemas import (
    PatientStateCreated,
    PatientStateIn,
    RecommendationOut,
    RecommendationRequest,
)

logger = logging.getLogger("curasense.api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    load_env()
    logger.info(
        "CuraSense API starting — model storage=%s version=%s (loaded on first request)",
        model_service.storage_root(),
        model_service.model_version(),
    )
    yield


app = FastAPI(
    title="CuraSense API",
    description="Clinical decision-support API.",
    version="0.1.0",
    lifespan=lifespan,
)

# Allow the Vite dev server (localhost:5173) and any deployed frontend.
# Deployed origins come from ALLOWED_ORIGINS (comma-separated) so no code
# change is needed when the frontend URL changes.
_default_origins = ["http://localhost:5173", "http://localhost:4173"]
_extra_origins = [
    origin.strip()
    for origin in os.environ.get("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=[*_default_origins, *_extra_origins],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(patients_router)
app.include_router(states_router)
app.include_router(analysis_router)
app.include_router(simulation_router)


# ---------------------------------------------------------------------------
# Validation errors — the documented 422 shape (docs/5. API.md §4.1)
# ---------------------------------------------------------------------------
def _validation_message(error: dict) -> str:
    kind = error.get("type", "")
    ctx = error.get("ctx") or {}
    if kind == "missing":
        return "required"
    if kind in ("float_parsing", "int_parsing", "float_type", "int_type", "bool_parsing"):
        return "must be a number"
    if kind in ("datetime_parsing", "datetime_from_date_parsing", "datetime_type"):
        return "must be a valid ISO-8601 timestamp"
    if kind == "greater_than_equal":
        return f"must be >= {ctx.get('ge')}"
    if kind == "less_than_equal":
        return f"must be <= {ctx.get('le')}"
    if kind == "extra_forbidden":
        return "not allowed"
    if kind == "value_error":
        return str(ctx.get("error", "invalid value")).replace("Value error, ", "")
    return str(error.get("msg", "invalid value"))


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    errors = []
    for error in exc.errors():
        parts = [str(part) for part in error.get("loc", ()) if part != "body" and not isinstance(part, int)]
        errors.append(
            {
                "field": ".".join(parts) or "body",
                "message": _validation_message(error),
            }
        )
    return JSONResponse(
        status_code=422,
        content={"detail": "Validation failed", "errors": errors},
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
def root():
    """Landing payload so the API root is not a bare 404."""
    return {
        "status": "ok",
        "project": "CuraSense API",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health_check():
    """Liveness plus the concrete model and analysis-artifact state."""
    analysis_ready, analysis_error = analysis_service.ensure_analysis_ready()
    return {
        "status": "ok",
        "project": "CuraSense",
        "phase": 100,
        "model_artifact": model_service.artifact_version(),
        "analysis_ready": analysis_ready,
        "analysis_error": analysis_error,
        "session_idle_minutes": sessions.idle_minutes(),
    }


@app.post("/patient-states", status_code=201, response_model=PatientStateCreated)
def create_patient_state(
    payload: PatientStateIn,
    clinician: dict = Depends(current_clinician),
):
    """Validate and store one patient state (UC-01, FR-01–FR-06)."""
    clinician_id = int(clinician["sub"])
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                context = payload.additional_features
                patient_id = repository.get_or_create_patient(
                    cur,
                    clinician_id,
                    payload.patient_id,
                    context.full_name if context else None,
                )
                values = payload.model_dump()
                imputed = _impute_missing(cur, patient_id, values)
                values["observed_features"] = {
                    name: name not in imputed for name in FEATURE_COLUMNS
                }
                state_id = repository.insert_state(cur, patient_id, values)
    except repository.PatientOwnershipError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except psycopg2.errors.UniqueViolation as exc:
        if exc.diag.constraint_name != "patient_state_record_patient_timestamp_key":
            raise
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Validation failed",
                "errors": [
                    {
                        "field": "timestamp",
                        "message": (
                            "a state for this patient already exists at "
                            f"{payload.timestamp.isoformat()} (states are append-only)"
                        ),
                    }
                ],
            },
        )

    return PatientStateCreated(state_id=state_id, status="stored")


@app.post("/recommendations", response_model=RecommendationOut)
def create_recommendation(
    payload: RecommendationRequest,
    clinician: dict = Depends(current_clinician),
) -> RecommendationOut:
    """Return the policy action with its persisted safety and assessment records.

    The policy's highest-valued action is the candidate. The level-jump rule can
    replace it with the best action inside the discontinuity limit; the
    candidate, the replacement decision and the rule inputs are all stored
    (FR-11, FR-13–FR-15). Confidence/OOD, grouped SHAP and ranked alternatives
    are computed for the final selected action and stored with it (FR-16–FR-22).
    Re-posting the same state returns the stored result rather than recomputing.
    """
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            state = repository.fetch_state(cur, payload.state_id, clinician_id)
            if state is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Patient state {payload.state_id} not found",
                )

            previous = repository.fetch_previous_recommendation_levels(
                cur, state["patient_id"], state["timestamp"]
            )

            existing = repository.fetch_recommendation(cur, payload.state_id)
            if existing is not None:
                # One state produces one recommendation; re-posting returns it.
                return analysis_service.recommendation_out(cur, existing, previous)

            bundle = _bundle_or_503()
            window, missing, imputed = analysis_service.build_window(
                cur, state, bundle.window_hours
            )
            levels = analysis_service.action_levels(cur)

    candidate_id, action_values = _recommend(window)
    selection = safety.select_action(
        action_values, lambda action: levels.get(action, analysis_service._level_pair(action)), previous
    )
    selected_id = int(selection["selected_action_id"])
    selection_reason = _selection_reason(candidate_id, selected_id, selection)

    results, statuses = analysis_service.compute(
        window,
        action_values,
        selected_id,
        levels,
        missing_features=missing,
        imputed_features=imputed,
        version=bundle.version,
    )

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                recommendation_id, _created_at = repository.insert_recommendation(
                    cur,
                    payload.state_id,
                    selected_id,
                    action_values,
                    model_version=bundle.version,
                    candidate_action_id=candidate_id,
                    selection_reason=selection_reason,
                    assessment_status="pending",
                )
                analysis_service.store(
                    cur,
                    recommendation_id,
                    payload.state_id,
                    bundle.version,
                    selection["assessment"],
                    candidate_id,
                    selected_id,
                    selection["decision"],
                    results,
                    statuses,
                )
                row = analysis_repository.fetch_recommendation_for_clinician(
                    cur, recommendation_id, clinician_id
                )
                if row is None:  # pragma: no cover - ownership was checked above
                    raise HTTPException(
                        status_code=404,
                        detail=f"Recommendation {recommendation_id} not found",
                    )
                return analysis_service.recommendation_out(cur, row, previous)
    except psycopg2.errors.UniqueViolation:
        # Concurrent request won the race — return the stored row instead.
        with get_connection() as conn:
            with conn.cursor() as cur:
                existing = repository.fetch_recommendation(cur, payload.state_id)
                if existing is None:
                    raise
                previous = repository.fetch_previous_recommendation_levels(
                    cur, state["patient_id"], state["timestamp"]
                )
                return analysis_service.recommendation_out(cur, existing, previous)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _training_medians() -> dict[str, float]:
    """Training-cohort medians used when a measurement is absent and the
    patient has no earlier value. The bundle is preferred; the frozen Phase 4
    statistics file is the fallback so state entry never depends on torch."""
    try:
        stats = model_service.get_bundle().feature_stats
        return {name: float(stats[name]["median"]) for name in FEATURE_COLUMNS}
    except (FileNotFoundError, RuntimeError, ImportError, OSError, KeyError):
        pass
    path = model_service.REPO_ROOT / "ML" / "artifacts" / "temporal_model" / "preprocessing_stats.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {
            name: float(data["stats"][name]["median"]) for name in FEATURE_COLUMNS
        }
    except (OSError, ValueError, KeyError):
        return {
            "map_value": 75.0,
            "heart_rate": 89.0,
            "lactate": 1.4,
            "urine_output": 43.3333,
            "creatinine": 1.2,
        }


def _impute_missing(cur, patient_id: int, values: dict) -> list[str]:
    """Apply the training rule to omitted measurements (FR-04, NFR-04).

    Forward-fill from the patient's previous state when one exists, otherwise
    the training median. The returned names are stored as imputed so the
    confidence panel can distinguish observed from imputed values.
    """
    missing = [name for name in FEATURE_COLUMNS if values.get(name) is None]
    if not missing:
        return []
    previous = repository.fetch_previous_state_values(
        cur, patient_id, values["timestamp"]
    )
    medians = None
    for name in missing:
        value = previous.get(name) if previous else None
        if value is None:
            if medians is None:
                medians = _training_medians()
            value = medians[name]
        values[name] = float(value)
    return missing


def _selection_reason(candidate_id: int, selected_id: int, selection: dict) -> str:
    if selection["decision"] == "no_baseline":
        return (
            "No earlier recommendation for this patient, so the level-jump rule "
            "has no baseline; the highest-valued action was retained."
        )
    if selection["decision"] == "replaced":
        flag = selection["candidate_assessment"].get("flag_reason") or "level jump"
        return (
            f"Candidate A{candidate_id} was flagged ({flag}); A{selected_id} is "
            "the highest-valued action within the level-jump limit."
        )
    if selection["assessment"]["is_safe"]:
        return "The highest-valued action satisfies the level-jump rule."
    return (
        "The highest-valued action exceeds the level-jump limit and no candidate "
        "inside the limit was available; it is retained and flagged."
    )


def _bundle_or_503():
    try:
        return model_service.get_bundle()
    except (FileNotFoundError, RuntimeError, ImportError, OSError, KeyError) as exc:
        logger.exception("Model artifact unavailable")
        raise HTTPException(
            status_code=503,
            detail=f"Model artifact unavailable: {exc}",
        ) from exc


def _recommend(window: np.ndarray) -> tuple[int, dict[str, float]]:
    try:
        action_id, action_values, _version = model_service.recommend(window)
    except (RuntimeError, ValueError, ImportError, OSError) as exc:
        logger.exception("Policy inference failed")
        raise HTTPException(status_code=503, detail=f"Policy inference failed: {exc}") from exc
    return action_id, action_values
