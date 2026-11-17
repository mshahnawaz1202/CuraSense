"""Pydantic request/response contracts for the two in-scope endpoints."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Plausible clinical ranges — identical to ML/data_prep/preprocessing.py
# PLAUSIBLE_RANGES and to the CHECK constraints in 001_core_schema.sql.
# Values outside them are rejected with 422 before they reach the database.


class PatientContext(BaseModel):
    """Bedside metadata captured by the dashboard wizard.

    Persisted in ``patient_state_record.additional_features`` — the schema's
    existing forward-compatible JSONB slot — so the four core tables and their
    column definitions stay unchanged.
    """

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=120)
    bed_number: str = Field(min_length=1, max_length=32)
    age: int = Field(ge=0, le=120)
    sex: Literal["Male", "Female", "Other"]
    weight_kg: float = Field(ge=1.0, le=400.0)
    sepsis_day: int = Field(ge=0, le=365)
    hours_post_triage: int = Field(ge=0, le=23)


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
    additional_features: PatientContext | None = Field(
        default=None,
        description="Optional bedside context (bed, demographics, sepsis clock).",
    )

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
    is_safe: bool
    flag_reason: str | None = None
    safety_baseline: Literal["previous_recommendation", "none"]
    created_at: datetime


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
        if not any(char.isalpha() for char in value) or not any(
            char.isdigit() for char in value
        ):
            raise ValueError("must include at least one letter and one number")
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


# ---------------------------------------------------------------------------
# Patient list / detail (dashboard + wizard)
# ---------------------------------------------------------------------------
class PatientOut(BaseModel):
    patient_id: int
    full_name: str | None = None
    bed_number: str | None = None
    age: int | None = None
    sex: str | None = None
    weight_kg: float | None = None
    sepsis_day: int | None = None
    hours_post_triage: int | None = None
    created_at: datetime


class StateOut(BaseModel):
    state_id: int
    timestamp: datetime
    map_value: float
    heart_rate: float
    lactate: float
    urine_output: float
    creatinine: float


class RecommendationSummary(BaseModel):
    recommendation_id: int
    state_id: int
    action_label: str
    iv_fluid_level: int = Field(ge=0, le=4)
    vasopressor_level: int = Field(ge=0, le=4)
    is_safe: bool
    flag_reason: str | None = None
    safety_baseline: Literal["previous_recommendation", "none"]
    created_at: datetime


class PatientListItem(BaseModel):
    patient: PatientOut
    latest_state: StateOut | None = None
    latest_recommendation: RecommendationSummary | None = None


class PatientListResponse(BaseModel):
    patients: list[PatientListItem]


class PatientDetailResponse(BaseModel):
    patient: PatientOut
    latest_state: StateOut | None = None
    latest_recommendation: RecommendationOut | None = None
    history: list[StateOut]
