"""Pydantic request/response contracts for the two in-scope endpoints."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Plausible clinical ranges — identical to ML/data_prep/preprocessing.py
# PLAUSIBLE_RANGES and to the CHECK constraints in 001_core_schema.sql.
# Values outside them are rejected with 422 before they reach the database.


class PatientStateIn(BaseModel):
    """POST /patient-states request body (docs/5. API.md §4.1)."""

    model_config = ConfigDict(extra="forbid")

    patient_id: int = Field(ge=1, le=2_147_483_647)
    map_value: float = Field(ge=20.0, le=200.0, description="Mean arterial pressure, mmHg")
    heart_rate: float = Field(ge=20.0, le=250.0, description="Beats per minute")
    lactate: float = Field(ge=0.1, le=30.0, description="mmol/L")
    urine_output: float = Field(ge=0.0, le=2000.0, description="mL/hour")
    creatinine: float = Field(ge=0.1, le=25.0, description="mg/dL")
    timestamp: datetime

    @field_validator("timestamp")
    @classmethod
    def _require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(
                "must include a timezone offset, e.g. 2026-02-10T09:00:00Z"
            )
        return value


class PatientStateCreated(BaseModel):
    state_id: int
    status: Literal["stored"] = "stored"


class RecommendationRequest(BaseModel):
    """POST /recommendations request body (docs/5. API.md §4.2)."""

    model_config = ConfigDict(extra="forbid")

    state_id: int = Field(ge=1)


class RecommendationOut(BaseModel):
    recommendation_id: int
    iv_fluid_level: int = Field(ge=0, le=4)
    vasopressor_level: int = Field(ge=0, le=4)
    action_label: str
    action_values: dict[str, float]
    note: str


# ---------------------------------------------------------------------------
# Auth (Phase 15 scope) and dashboard
# ---------------------------------------------------------------------------
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalise_email(value: str) -> str:
    email = value.strip().lower()
    if not _EMAIL_PATTERN.match(email):
        raise ValueError("must be a valid email address")
    return email


class SignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _normalise_email(value)

    @field_validator("password")
    @classmethod
    def _password_bytes(cls, value: str) -> str:
        # bcrypt hashes at most 72 bytes; reject rather than silently truncate.
        if len(value.encode("utf-8")) > 72:
            raise ValueError("must be at most 72 bytes (bcrypt limit)")
        return value

    @field_validator("full_name")
    @classmethod
    def _full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _normalise_email(value)


class ClinicianOut(BaseModel):
    clinician_id: int
    email: str
    full_name: str | None = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Token lifetime in seconds")
    clinician: ClinicianOut


class DashboardStats(BaseModel):
    patients: int
    states: int
    recommendations: int
    clinicians: int
    latest_state_at: datetime | None = None
