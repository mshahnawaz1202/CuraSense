"""Dashboard data for signed-in clinicians."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from . import repository
from .db import get_connection
from .schemas import DashboardStats
from .security import current_clinician

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/stats", response_model=DashboardStats)
def dashboard_stats(clinician: dict = Depends(current_clinician)) -> DashboardStats:
    """Aggregate counts for the signed-in clinician's own patients."""
    clinician_id = int(clinician["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            stats = repository.fetch_dashboard_stats(cur, clinician_id)
    return DashboardStats(**stats)
