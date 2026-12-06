"""
CuraSense — FastAPI application entry point.

Clinical decision-support system for a Final Year Project (FAST-NUCES, 2026).
It does NOT administer treatment, interact with real patients, or replace
physicians.

Phase 8 scope: exactly two endpoints (docs/5. API.md §4). No safety, confidence,
explanation, counterfactual or simulation logic is implemented yet.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

import numpy as np
import psycopg2
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import model_service, repository, safety
from .auth_routes import router as auth_router
from .dashboard_routes import router as dashboard_router
from .db import get_connection, load_env
from .patients_routes import router as patients_router
from .security import current_clinician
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
    """Basic liveness probe — confirms the API is running."""
    return {
        "status": "ok",
        "project": "CuraSense",
        "phase": 8,
        "model_artifact": model_service.artifact_version(),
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
                state_id = repository.insert_state(cur, patient_id, payload.model_dump())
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
    """Return the deterministic policy action for a stored state (UC-02 core slice).

    Safety is the basic level-jump check. Its baseline is the
    patient's previous stored recommendation because this build has no
    administered-treatment log (see app/safety.py).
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
                safety_result = safety.assess(
                    (existing["iv_fluid_level"], existing["vasopressor_level"]),
                    previous,
                )
                return _to_response(existing, safety_result)

            window = _build_window(cur, state)

    action_id, action_values = _recommend(window)

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                recommendation_id, created_at = repository.insert_recommendation(
                    cur, payload.state_id, action_id, action_values
                )
                levels = repository.fetch_action_levels(cur, action_id)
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
        safety_result = safety.assess(
            (existing["iv_fluid_level"], existing["vasopressor_level"]), previous
        )
        return _to_response(existing, safety_result)

    safety_result = safety.assess(levels, previous)
    return RecommendationOut(
        recommendation_id=recommendation_id,
        iv_fluid_level=levels[0],
        vasopressor_level=levels[1],
        action_label=f"A{action_id}",
        action_values=action_values,
        is_safe=bool(safety_result["is_safe"]),
        flag_reason=safety_result["flag_reason"],
        safety_baseline=safety_result["safety_baseline"],
        created_at=created_at,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _build_window(cur, state: dict) -> np.ndarray:
    """Trailing window ending at the requested state, shaped (window_hours, 5).

    Rows older than the window are ignored and short histories are padded by
    repeating the earliest available state — the same rule the Phase 4 offline
    pipeline applies in ``temporal_model.build_state_window``, so runtime and
    training preprocessing stay identical.
    """
    window_hours = _bundle_or_503().window_hours
    rows = repository.fetch_window(
        cur, state["patient_id"], state["timestamp"], window_hours
    )
    states = np.asarray(rows, dtype=np.float32)
    if states.ndim != 2 or states.shape[0] == 0:
        raise HTTPException(
            status_code=500,
            detail=f"no usable history for state {state['state_id']}",
        )
    missing = window_hours - states.shape[0]
    if missing > 0:
        states = np.concatenate([np.repeat(states[:1], missing, axis=0), states], axis=0)
    return states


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


def _to_response(
    recommendation: dict, safety_result: dict[str, object]
) -> RecommendationOut:
    return RecommendationOut(
        recommendation_id=recommendation["recommendation_id"],
        iv_fluid_level=recommendation["iv_fluid_level"],
        vasopressor_level=recommendation["vasopressor_level"],
        action_label=f"A{recommendation['recommended_action_id']}",
        action_values={
            str(key): float(value)
            for key, value in recommendation["action_values"].items()
        },
        is_safe=bool(safety_result["is_safe"]),
        flag_reason=safety_result["flag_reason"],
        safety_baseline=safety_result["safety_baseline"],
        created_at=recommendation["created_at"],
    )
