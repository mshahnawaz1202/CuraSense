"""Persisted multi-step simulation (FR-23–FR-27).

A simulation starts from one stored state and advances an in-memory copy of the
trailing window. At each hour the frozen policy proposes an action, the
level-jump rule can replace it, confidence/OOD is recorded, and a fitted
one-hour transition model predicts the next values. Only ``simulation_run`` and
``simulation_step`` rows are written; patient state history is untouched.

Runs are keyed on (state, horizon, model version, transition version), so a
reload returns the stored rollout instead of recomputing it.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query

from . import (
    analysis_artifacts,
    analysis_repository,
    analysis_service,
    model_service,
    repository,
    safety,
    transitions,
    uncertainty,
)
from .db import get_connection
from .features import FEATURE_COLUMNS
from .schemas import SimulationOut, SimulationRequest, SimulationStepOut
from .security import current_clinician

logger = logging.getLogger("curasense.simulation")

router = APIRouter(prefix="/simulations", tags=["simulations"])

INTERPRETATION_LIMIT = (
    "Model-based simulation, not a clinical prediction of this patient's course."
)


def _step_out(step: dict[str, Any]) -> SimulationStepOut:
    return SimulationStepOut(
        step_number=int(step["step_number"]),
        map_value=float(step["map_value"]),
        heart_rate=float(step["heart_rate"]),
        lactate=float(step["lactate"]),
        urine_output=float(step["urine_output"]),
        creatinine=float(step["creatinine"]),
        action_id=int(step["action_id"]),
        action_label=f"A{int(step['action_id'])}",
        iv_fluid_level=int(step["iv_fluid_level"]),
        vasopressor_level=int(step["vasopressor_level"]),
        candidate_action_id=step.get("candidate_action_id"),
        selection_reason=step.get("selection_reason"),
        safety_status=step["safety_status"],
        safety_reason=step.get("safety_reason"),
        confidence_score=float(step["confidence_score"]),
        is_ood=bool(step["ood_flag"]),
    )


def _simulation_out(run: dict[str, Any], steps: list[dict[str, Any]]) -> SimulationOut:
    return SimulationOut(
        simulation_id=int(run["simulation_id"]),
        state_id=int(run["state_id"]),
        steps_requested=int(run["steps_requested"]),
        model_version=run["model_version"],
        transition_version=run["transition_version"],
        status=run["status"],
        error=run["error"],
        created_at=run["created_at"],
        model_based=True,
        interpretation_limit=INTERPRETATION_LIMIT,
        steps=[_step_out(step) for step in steps],
    )


def _load_simulation(cur, simulation_id: int, clinician_id: int) -> SimulationOut:
    run = analysis_repository.fetch_simulation_for_clinician(
        cur, simulation_id, clinician_id
    )
    if run is None:
        raise HTTPException(
            status_code=404, detail=f"Simulation {simulation_id} not found"
        )
    steps = analysis_repository.fetch_simulation_steps(cur, simulation_id)
    return _simulation_out(run, steps)


def _rollout(
    cur,
    state: dict[str, Any],
    steps: int,
    levels: dict[int, tuple[int, int]],
    version: str,
) -> list[dict[str, Any]]:
    bundle = model_service.get_bundle()
    rows = repository.fetch_window_with_flags(
        cur, state["patient_id"], state["timestamp"], bundle.window_hours
    )
    values = np.asarray([row["values"] for row in rows], dtype=np.float32)
    missing = bundle.window_hours - values.shape[0]
    if missing > 0:
        values = np.concatenate(
            [np.repeat(values[:1], missing, axis=0), values], axis=0
        )

    previous = repository.fetch_previous_recommendation_levels(
        cur, state["patient_id"], state["timestamp"]
    )
    window = values.copy()
    produced: list[dict[str, Any]] = []

    for step_number in range(1, steps + 1):
        current = window[-1].copy()
        action_id, action_values, _ = model_service.recommend(window)
        selection = safety.select_action(
            action_values,
            lambda action: levels.get(action, analysis_service._level_pair(action)),
            previous,
        )
        selected_id = int(selection["selected_action_id"])
        assessment = selection["assessment"]

        safety_status = str(assessment["status"])
        safety_reason = assessment.get("flag_reason")
        if safety_status == "unavailable":
            safety_reason = "No earlier treatment level for the discontinuity check."

        try:
            result = uncertainty.assess(window, action_values, version=version)
            confidence = float(result["confidence_score"])
            is_ood = bool(result["is_ood"])
        except (analysis_artifacts.AnalysisUnavailable, ValueError) as exc:
            logger.warning("Step %s confidence unavailable: %s", step_number, exc)
            confidence = 0.0
            is_ood = True

        produced.append(
            {
                "step_number": step_number,
                "map_value": float(current[0]),
                "heart_rate": float(current[1]),
                "lactate": float(current[2]),
                "urine_output": float(current[3]),
                "creatinine": float(current[4]),
                "action_id": selected_id,
                "iv_fluid_level": int(levels.get(selected_id, (0, 0))[0]),
                "vasopressor_level": int(levels.get(selected_id, (0, 0))[1]),
                "candidate_action_id": int(selection["candidate_action_id"]),
                "selection_reason": (
                    "retained" if selected_id == int(selection["candidate_action_id"])
                    else "replaced_by_level_jump_rule"
                ),
                "safety_status": safety_status,
                "safety_reason": safety_reason,
                "confidence_score": confidence,
                "is_ood": is_ood,
            }
        )

        nxt = transitions.predict_next(current, selected_id, version=version)
        window = np.concatenate([window[1:], nxt["values"][None, :]], axis=0)
        previous = levels.get(selected_id, analysis_service._level_pair(selected_id))

    return produced


@router.post("", response_model=SimulationOut)
def create_simulation(
    payload: SimulationRequest,
    clinician: dict = Depends(current_clinician),
) -> SimulationOut:
    """Run or reload a rollout for one owned state."""
    clinician_id = int(clinician["sub"])
    version = model_service.artifact_version()
    if not version:
        raise HTTPException(status_code=503, detail="Model version unavailable")

    try:
        transition_version = analysis_artifacts.load_transition(version)[
            "transition_version"
        ]
    except analysis_artifacts.AnalysisUnavailable as exc:
        raise HTTPException(
            status_code=503, detail=f"Simulation unavailable: {exc}"
        ) from exc

    with get_connection() as conn:
        with conn.cursor() as cur:
            state = repository.fetch_state(cur, payload.state_id, clinician_id)
            if state is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Patient state {payload.state_id} not found",
                )

            existing = analysis_repository.fetch_simulation_for_state(
                cur, payload.state_id, clinician_id
            )
            if (
                existing is not None
                and int(existing["steps_requested"]) == payload.steps
                and existing["model_version"] == version
                and existing["transition_version"] == transition_version
            ):
                return _load_simulation(
                    cur, int(existing["simulation_id"]), clinician_id
                )

            levels = analysis_service.action_levels(cur)
            try:
                produced = _rollout(cur, state, payload.steps, levels, version)
                status = "complete"
                error = None
            except Exception as exc:  # noqa: BLE001 - stored, then reported
                logger.exception("Simulation failed")
                produced = []
                status = "failed"
                error = str(exc)

            simulation_id = analysis_repository.insert_simulation(
                cur,
                payload.state_id,
                payload.steps,
                version,
                transition_version,
                status,
                error,
                produced,
            )
            return _load_simulation(cur, simulation_id, clinician_id)


@router.get("", response_model=SimulationOut)
def latest_simulation(
    state_id: int = Query(ge=1),
    clinician: dict = Depends(current_clinician),
) -> SimulationOut:
    """Latest stored rollout for a state, so the UI can recover after reload."""
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            state = repository.fetch_state(cur, state_id, clinician_id)
            if state is None:
                raise HTTPException(
                    status_code=404, detail=f"Patient state {state_id} not found"
                )
            row = analysis_repository.fetch_simulation_for_state(
                cur, state_id, clinician_id
            )
            if row is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"No simulation for state {state_id}",
                )
            return _load_simulation(cur, int(row["simulation_id"]), clinician_id)


@router.get("/{simulation_id}", response_model=SimulationOut)
def get_simulation(
    simulation_id: int,
    clinician: dict = Depends(current_clinician),
) -> SimulationOut:
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            return _load_simulation(cur, simulation_id, clinician_id)
