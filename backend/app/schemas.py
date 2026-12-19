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
    """POST /patient-states request body (docs/5. API.md §4.1).

    A measurement may be omitted when it was not recorded. The API applies the
    training rule (forward-fill from the patient's previous state, otherwise the
    training median) and records which values were imputed, so the missing-value
    policy is explicit rather than silent (FR-04, NFR-04).
    """

    model_config = ConfigDict(extra="forbid")

    patient_id: int = Field(ge=1, le=2_147_483_647)
    map_value: float | None = Field(default=None, ge=20.0, le=200.0, description="Mean arterial pressure, mmHg")
    heart_rate: float | None = Field(default=None, ge=20.0, le=250.0, description="Beats per minute")
    lactate: float | None = Field(default=None, ge=0.1, le=30.0, description="mmol/L")
    urine_output: float | None = Field(default=None, ge=0.0, le=2000.0, description="mL/hour")
    creatinine: float | None = Field(default=None, ge=0.1, le=25.0, description="mg/dL")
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

    @field_validator("map_value", "heart_rate", "lactate", "urine_output", "creatinine")
    @classmethod
    def _not_nan(cls, value: float | None) -> float | None:
        if value is not None and value != value:  # NaN
            raise ValueError("must be a number")
        return value


class PatientStateCreated(BaseModel):
    state_id: int
    status: Literal["stored"] = "stored"


class RecommendationRequest(BaseModel):
    """POST /recommendations request body (docs/5. API.md §4.2)."""

    model_config = ConfigDict(extra="forbid")

    state_id: int = Field(ge=1)


class SafetyAssessmentOut(BaseModel):
    """Stored safety assessment (FR-13–FR-15)."""

    recommendation_id: int
    status: Literal["safe", "flagged", "unavailable"]
    is_safe: bool
    rule_version: str
    baseline_source: Literal["previous_recommendation", "none"]
    baseline_iv_fluid_level: int | None = None
    baseline_vasopressor_level: int | None = None
    max_level_jump: int
    candidate_action_id: int
    selected_action_id: int
    decision: Literal["kept", "replaced", "no_baseline"]
    flag_reason: str | None = None
    created_at: datetime


class UncertaintyOut(BaseModel):
    """Confidence and out-of-distribution result (FR-16–FR-18)."""

    recommendation_id: int
    confidence_score: float = Field(ge=0.0, le=1.0)
    confidence_method: str
    confidence_scale: float | None = None
    q_margin: float | None = None
    is_ood: bool
    ood_score: float
    ood_threshold: float
    reference_version: str
    missing_features: list[str] = Field(default_factory=list)
    imputed_features: list[str] = Field(default_factory=list)
    details: dict = Field(default_factory=dict)
    created_at: datetime


class FeatureContribution(BaseModel):
    feature: str
    label: str
    unit: str | None = None
    value: float
    contribution: float


class ExplanationOut(BaseModel):
    """Signed grouped-SHAP explanation for the selected action (FR-19–FR-20)."""

    recommendation_id: int
    explained_action_id: int
    method: str
    background_version: str
    base_value: float
    model_output: float
    temporal_aggregation: str
    checksum_error: float
    contributions: list[FeatureContribution]
    created_at: datetime


class AlternativeOut(BaseModel):
    rank: int
    action_id: int
    action_label: str
    iv_fluid_level: int
    vasopressor_level: int
    q_value: float
    is_selected: bool


class CounterfactualOut(BaseModel):
    """Ranked model-based alternatives (FR-21–FR-22)."""

    recommendation_id: int
    selected_action_id: int
    candidate_action_id: int
    model_based: bool = True
    interpretation_limit: str = (
        "Model-based policy values, not causal estimates of individual outcome."
    )
    alternatives: list[AlternativeOut]
    created_at: datetime


class AssessmentOut(BaseModel):
    """All linked results for one recommendation (FR-31)."""

    recommendation_id: int
    state_id: int
    model_version: str
    status: Literal["pending", "complete", "partial", "failed", "legacy"]
    error: str | None = None
    safety: SafetyAssessmentOut | None = None
    uncertainty: UncertaintyOut | None = None
    explanation: ExplanationOut | None = None
    counterfactual: CounterfactualOut | None = None


class RecommendationOut(BaseModel):
    recommendation_id: int
    state_id: int | None = None
    iv_fluid_level: int = Field(ge=0, le=4)
    vasopressor_level: int = Field(ge=0, le=4)
    action_label: str
    action_values: dict[str, float]
    is_safe: bool
    flag_reason: str | None = None
    safety_baseline: Literal["previous_recommendation", "none"]
    created_at: datetime

    # 100% milestone additions (all optional so older rows still serialize).
    model_version: str | None = None
    assessment_status: Literal["pending", "complete", "partial", "failed", "legacy"] = "legacy"
    safety_status: Literal["safe", "flagged", "unavailable"] | None = None
    candidate_action_id: int | None = None
    candidate_action_label: str | None = None
    was_replaced: bool = False
    selection_reason: str | None = None
    confidence_score: float | None = None
    confidence_method: str | None = None
    is_ood: bool | None = None
    ood_score: float | None = None
    ood_threshold: float | None = None
    reference_version: str | None = None
    missing_features: list[str] = Field(default_factory=list)
    imputed_features: list[str] = Field(default_factory=list)
    alternatives: list[AlternativeOut] = Field(default_factory=list)
    assessment: AssessmentOut | None = None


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


class ResetPasswordRequest(BaseModel):
    """POST /auth/reset-password request body."""

    model_config = ConfigDict(extra="forbid")

    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=1, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _new_password_bytes(cls, value: str) -> str:
        # Same policy as signup: bcrypt hashes at most 72 bytes, and the
        # password must carry at least one letter and one number.
        if len(value.encode("utf-8")) > 72:
            raise ValueError("must be at most 72 bytes (bcrypt limit)")
        if not any(char.isalpha() for char in value) or not any(
            char.isdigit() for char in value
        ):
            raise ValueError("must include at least one letter and one number")
        return value


_CLINICIAN_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z .'-]*$")


def _normalise_full_name(value: str, *, required: bool = True) -> str | None:
    text = value.strip()
    if not text:
        if required:
            raise ValueError("is required")
        return None
    if not _CLINICIAN_NAME_PATTERN.match(text):
        raise ValueError("must contain English letters only")
    return text


class ProfileUpdateRequest(BaseModel):
    """PATCH /auth/profile — the clinician-editable account fields."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=255)

    @field_validator("full_name")
    @classmethod
    def _full_name(cls, value: str) -> str:
        return str(_normalise_full_name(value))


class EmailChangeRequest(BaseModel):
    """POST /auth/profile/email — start a verified email change."""

    model_config = ConfigDict(extra="forbid")

    new_email: str = Field(min_length=3, max_length=255)
    full_name: str | None = Field(default=None, max_length=255)

    @field_validator("new_email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _normalise_email(value)

    @field_validator("full_name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalise_full_name(value, required=False)


class EmailChangeVerifyRequest(BaseModel):
    """POST /auth/profile/email/verify — confirm the six-digit code."""

    model_config = ConfigDict(extra="forbid")

    otp: str = Field(min_length=6, max_length=6)

    @field_validator("otp")
    @classmethod
    def _otp_digits(cls, value: str) -> str:
        text = value.strip()
        if len(text) != 6 or not text.isdigit():
            raise ValueError("must be a 6-digit code")
        return text


class EmailChangeStarted(BaseModel):
    status: Literal["otp_sent"] = "otp_sent"
    email: str
    expires_in: int = Field(description="Code lifetime in seconds")
    resend_after: int = Field(description="Resend cooldown in seconds")
    delivery: Literal["email", "console"] = "email"
    debug_otp: str | None = Field(
        default=None,
        description="Only present when EMAIL_OTP_DEBUG is enabled locally.",
    )


def _validate_new_password(value: str) -> str:
    if len(value.encode("utf-8")) > 72:
        raise ValueError("must be at most 72 bytes (bcrypt limit)")
    if not any(char.isalpha() for char in value) or not any(
        char.isdigit() for char in value
    ):
        raise ValueError("must include at least one letter and one number")
    return value


class ForgotPasswordRequest(BaseModel):
    """POST /auth/forgot-password — send a code to the account address."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=255)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _normalise_email(value)


class ForgotPasswordVerifyRequest(BaseModel):
    """POST /auth/forgot-password/verify — exchange the code for a token."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=255)
    otp: str = Field(min_length=6, max_length=6)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _normalise_email(value)

    @field_validator("otp")
    @classmethod
    def _otp_digits(cls, value: str) -> str:
        text = value.strip()
        if len(text) != 6 or not text.isdigit():
            raise ValueError("must be a 6-digit code")
        return text


class ForgotPasswordResetRequest(BaseModel):
    """POST /auth/forgot-password/reset — save the new password."""

    model_config = ConfigDict(extra="forbid")

    reset_token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=1, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _new_password(cls, value: str) -> str:
        return _validate_new_password(value)


class PasswordResetToken(BaseModel):
    reset_token: str
    expires_in: int = Field(description="Token lifetime in seconds")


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
    status: str = "Stable"
    created_at: datetime
    source_id: str | None = None


_PATIENT_STATUSES = ("Stable", "Monitoring", "Critical", "Discharged")
_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z .'-]*$")
_BED_PATTERN = re.compile(r"^ICU-[0-9]+$")


class PatientUpdateRequest(BaseModel):
    """PATCH /patients/{patient_id}: editable bedside details.

    The MRN is the patient identifier, so a changed MRN moves the existing
    patient row (and its state history) to the new id rather than creating a
    duplicate patient. Clinical measurements belong to patient states and are
    stored by the subsequent POST /patient-states call.
    """

    model_config = ConfigDict(extra="forbid")

    patient_id: int = Field(ge=1, le=999_999)
    full_name: str = Field(min_length=1, max_length=120)
    bed_number: str = Field(min_length=1, max_length=32)
    age: int = Field(ge=0, le=120)
    sex: Literal["Male", "Female", "Other"]
    weight_kg: float = Field(ge=1.0, le=400.0)
    sepsis_day: int = Field(ge=0, le=365)
    hours_post_triage: int = Field(ge=0, le=23)

    @field_validator("full_name")
    @classmethod
    def _full_name_letters(cls, value: str) -> str:
        text = value.strip()
        if not _NAME_PATTERN.match(text):
            raise ValueError("must contain English letters only")
        return text

    @field_validator("bed_number")
    @classmethod
    def _bed_number_format(cls, value: str) -> str:
        text = value.strip()
        if not _BED_PATTERN.match(text):
            raise ValueError("must use the format ICU-<digits>")
        return text


class PatientStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["Stable", "Monitoring", "Critical", "Discharged"]


class StateOut(BaseModel):
    state_id: int
    timestamp: datetime
    map_value: float
    heart_rate: float
    lactate: float
    urine_output: float
    creatinine: float
    observed_features: dict[str, bool] | None = None
    imputed_features: list[str] = Field(default_factory=list)
    recommendation_id: int | None = None
    additional_features: dict = Field(default_factory=dict)


class StoredStateOut(StateOut):
    """One owned stored state for the FR-01 state picker."""

    patient_id: int
    full_name: str | None = None
    source_id: str | None = None
    additional_features: dict = Field(default_factory=dict)


class StoredStateListResponse(BaseModel):
    states: list[StoredStateOut]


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

    # 100% milestone additions (optional for older rows).
    model_version: str | None = None
    assessment_status: str = "legacy"
    confidence_score: float | None = None
    is_ood: bool | None = None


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

# ---------------------------------------------------------------------------
# Simulation (FR-23–FR-27)
# ---------------------------------------------------------------------------
class SimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state_id: int = Field(ge=1)
    steps: int = Field(ge=1, le=12, description="Hourly steps to simulate (1-12).")


class SimulationStepOut(BaseModel):
    step_number: int
    map_value: float
    heart_rate: float
    lactate: float
    urine_output: float
    creatinine: float
    action_id: int
    action_label: str
    iv_fluid_level: int
    vasopressor_level: int
    candidate_action_id: int | None = None
    selection_reason: str | None = None
    safety_status: Literal["safe", "flagged", "unavailable"]
    safety_reason: str | None = None
    confidence_score: float = Field(ge=0.0, le=1.0)
    is_ood: bool


class SimulationOut(BaseModel):
    simulation_id: int
    state_id: int
    steps_requested: int
    model_version: str
    transition_version: str
    status: Literal["complete", "failed"]
    error: str | None = None
    created_at: datetime
    model_based: bool = True
    interpretation_limit: str = (
        "Model-based simulation, not a clinical prediction of this patient's course."
    )
    steps: list[SimulationStepOut] = Field(default_factory=list)


class SimulationSummary(BaseModel):
    simulation_id: int
    state_id: int
    steps_requested: int
    model_version: str
    transition_version: str
    status: Literal["complete", "failed"]
    created_at: datetime


class StateDashboardOut(BaseModel):
    """Everything bound to one selected stored state (FR-29–FR-30).

    An owned state without a recommendation returns ``recommendation: null``
    and empty ``simulations`` / ``trajectory`` collections so the UI can offer
    "generate a recommendation" instead of showing another state's results.
    """

    state: StateOut
    patient: PatientOut
    history: list[StateOut] = Field(default_factory=list)
    recommendation: RecommendationOut | None = None
    simulations: list[SimulationSummary] = Field(default_factory=list)
    latest_simulation: SimulationOut | None = None
    trajectory: list[SimulationStepOut] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Offline evaluation metrics (FR-41–FR-42, NFR-12)
# ---------------------------------------------------------------------------
class EvaluationOut(BaseModel):
    evaluation_id: int
    model_version: str
    split_id: str
    evaluator_version: str
    status: Literal["complete", "insufficient_support", "failed"]
    config: dict
    metrics: dict
    limitations: str | None = None
    created_at: datetime
