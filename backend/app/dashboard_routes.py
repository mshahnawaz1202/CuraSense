"""Dashboard data for signed-in clinicians."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from . import repository
from .db import get_connection
from .schemas import DashboardStats
from .security import current_clinician

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/stats", response_model=DashboardStats)
def dashboard_stats(_: dict = Depends(current_clinician)) -> DashboardStats:
    """Aggregate counts shown in the dashboard's Patient Statistics panel."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            stats = repository.fetch_dashboard_stats(cur)
    return DashboardStats(**stats)
