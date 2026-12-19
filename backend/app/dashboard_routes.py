"""Dashboard data for signed-in clinicians."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi import status as http_status

from . import analysis_repository, analysis_service, repository
from .db import get_connection
from .patients_routes import _patient_out, state_out_from_dict
from .schemas import (
    DashboardStats,
    SimulationOut,
    SimulationStepOut,
    SimulationSummary,
    StateDashboardOut,
)
from .security import current_clinician
from .simulation_routes import _simulation_out

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/stats", response_model=DashboardStats)
def dashboard_stats(clinician: dict = Depends(current_clinician)) -> DashboardStats:
    """Aggregate counts for the signed-in clinician's own patients."""
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            stats = repository.fetch_dashboard_stats(cur, clinician_id)
    return DashboardStats(**stats)


@router.get("/dashboard/{state_id}", response_model=StateDashboardOut)
def state_dashboard(
    state_id: int,
    clinician: dict = Depends(current_clinician),
) -> StateDashboardOut:
    """Every panel bound to one stored state (FR-29–FR-30).

    Ownership is scoped through ``fetch_state``: another clinician's state
    behaves exactly like a missing one (404). A stored state without a
    recommendation returns an empty recommendation and empty simulation /
    trajectory collections so the dashboard never shows another state's result.
    """
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            state = repository.fetch_state(cur, state_id, clinician_id)
            if state is None:
                raise HTTPException(
                    status_code=http_status.HTTP_404_NOT_FOUND,
                    detail=f"Patient state {state_id} not found",
                )
            patient_row = repository.fetch_patient(
                cur, clinician_id, int(state["patient_id"])
            )
            if patient_row is None:
                raise HTTPException(
                    status_code=http_status.HTTP_404_NOT_FOUND,
                    detail=f"Patient state {state_id} not found",
                )

            rec_row = repository.fetch_recommendation(cur, state_id)
            recommendation = None
            if rec_row is not None:
                previous = repository.fetch_previous_recommendation_levels(
                    cur, int(state["patient_id"]), state["timestamp"]
                )
                recommendation = analysis_service.recommendation_out(
                    cur, rec_row, previous
                )

            history_rows = repository.fetch_state_history(
                cur, int(state["patient_id"])
            )
            history = [state_out_from_dict(item) for item in history_rows]
            selected_state = state_out_from_dict(
                {
                    **state,
                    "recommendation_id": (
                        int(rec_row["recommendation_id"]) if rec_row else None
                    ),
                }
            )

            simulation_rows = analysis_repository.fetch_all_simulations_for_state(
                cur, state_id, clinician_id
            )
            simulations = [
                SimulationSummary(
                    simulation_id=int(item["simulation_id"]),
                    state_id=int(item["state_id"]),
                    steps_requested=int(item["steps_requested"]),
                    model_version=item["model_version"],
                    transition_version=item["transition_version"],
                    status=item["status"],
                    created_at=item["created_at"],
                )
                for item in simulation_rows
            ]

            latest_simulation: SimulationOut | None = None
            trajectory: list[SimulationStepOut] = []
            if recommendation is not None and simulation_rows:
                latest = simulation_rows[0]
                steps = analysis_repository.fetch_simulation_steps(
                    cur, int(latest["simulation_id"])
                )
                latest_simulation = _simulation_out(latest, steps)
                trajectory = list(latest_simulation.steps)
            if recommendation is None:
                # Unassessed state: no linked analysis or trajectory is shown.
                simulations = []
                latest_simulation = None
                trajectory = []

    return StateDashboardOut(
        state=selected_state,
        patient=_patient_out(patient_row),
        history=history,
        recommendation=recommendation,
        simulations=simulations,
        latest_simulation=latest_simulation,
        trajectory=trajectory,
    )
