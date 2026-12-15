"""Authentication endpoints: signup, login, logout and password reset."""

from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta, timezone
from math import ceil

import psycopg2
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse

from . import auth_repository, sessions
from .db import get_connection
from .email_service import (
    EmailDeliveryError,
    otp_debug_enabled,
    send_password_reset_code,
    send_verification_code,
)
from .schemas import (
    ClinicianOut,
    EmailChangeRequest,
    EmailChangeStarted,
    EmailChangeVerifyRequest,
    ForgotPasswordRequest,
    ForgotPasswordResetRequest,
    ForgotPasswordVerifyRequest,
    LoginRequest,
    PasswordResetToken,
    ProfileUpdateRequest,
    ResetPasswordRequest,
    SignupRequest,
    TokenResponse,
)
from .security import (
    create_access_token,
    create_password_reset_token,
    current_clinician,
    decode_password_reset_token,
    dummy_password_hash,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])

MAX_RESET_ATTEMPTS_PER_DAY = 2
OTP_TTL_SECONDS = 600
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 60


def _generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _field_error(field: str, message: str) -> JSONResponse:
    """Return the same field-error shape as the request-validation handler."""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": "Validation failed",
            "errors": [{"field": field, "message": message}],
        },
    )


@router.post("/signup", status_code=201, response_model=ClinicianOut)
def signup(payload: SignupRequest) -> ClinicianOut:
    """Create a clinician account. 409 when the email is already registered."""
    # Hash before opening a connection: bcrypt cost 12 takes ~1s.
    password_hash = hash_password(payload.password)

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                clinician = auth_repository.create_clinician(
                    cur, payload.email, password_hash, payload.full_name
                )
    except psycopg2.errors.UniqueViolation as exc:
        # The UNIQUE constraint is the authority — no check-then-insert race.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from exc

    return ClinicianOut(**clinician)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest) -> TokenResponse:
    """Verify credentials and issue a signed JWT."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            clinician = auth_repository.find_clinician_by_email(cur, payload.email)

    # Always run one bcrypt comparison so response time does not reveal whether
    # the email exists.
    stored_hash = clinician["password_hash"] if clinician else dummy_password_hash()
    password_ok = verify_password(payload.password, stored_hash)

    if clinician is None or not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # The session row is the revocation/idle authority; the token carries its id.
    with get_connection() as conn:
        with conn.cursor() as cur:
            session_id, idle_seconds = sessions.create_session(
                cur, int(clinician["clinician_id"])
            )

    token, _token_seconds = create_access_token(clinician, session_id)
    return TokenResponse(
        access_token=token,
        expires_in=idle_seconds,
        clinician=ClinicianOut(
            clinician_id=clinician["clinician_id"],
            email=clinician["email"],
            full_name=clinician["full_name"],
            created_at=clinician["created_at"],
        ),
    )


@router.get("/me", response_model=ClinicianOut)
def me(claims: dict = Depends(current_clinician)) -> ClinicianOut:
    """Verify a bearer token against the account table and return the clinician."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            clinician = auth_repository.find_clinician_by_id(
                cur, int(claims["sub"])
            )
    if clinician is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This account no longer exists",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return ClinicianOut(**clinician)


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    claims: dict = Depends(current_clinician),
):
    """Change the signed-in clinician's password.

    The old password must match. Two incorrect attempts are allowed per
    calendar day; a third attempt on the same day is locked until tomorrow.
    """
    clinician_id = int(claims["sub"])
    today = date.today()

    with get_connection() as conn:
        with conn.cursor() as cur:
            state = auth_repository.fetch_reset_state(cur, clinician_id)

    if state is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This account no longer exists",
            headers={"WWW-Authenticate": "Bearer"},
        )

    attempts_today = (
        state["failed_reset_attempts"]
        if state["reset_attempt_date"] == today
        else 0
    )
    if attempts_today >= MAX_RESET_ATTEMPTS_PER_DAY:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many incorrect attempts. Try again tomorrow.",
        )

    if not verify_password(payload.old_password, state["password_hash"]):
        # Commit the attempt before raising so the counter survives the error.
        with get_connection() as conn:
            with conn.cursor() as cur:
                attempts = auth_repository.record_failed_reset_attempt(
                    cur, clinician_id, today
                )
        if attempts >= MAX_RESET_ATTEMPTS_PER_DAY:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many incorrect attempts. Try again tomorrow.",
            )
        remaining = MAX_RESET_ATTEMPTS_PER_DAY - attempts
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Old password is incorrect. "
                f"{remaining} attempt{'s' if remaining != 1 else ''} remaining today."
            ),
        )

    if payload.new_password == payload.old_password:
        return _field_error(
            "new_password", "Old and new passwords cannot be same."
        )

    if payload.confirm_password != payload.new_password:
        return _field_error("confirm_password", "Password does not match.")

    # Hash before opening the connection: bcrypt cost 12 takes about a second.
    password_hash = hash_password(payload.new_password)
    with get_connection() as conn:
        with conn.cursor() as cur:
            auth_repository.update_password(cur, clinician_id, password_hash)

    return {"status": "password_reset"}


# ---------------------------------------------------------------------------
# Profile: full name (immediate) and email (six-digit code to the new address)
# ---------------------------------------------------------------------------
@router.patch("/profile", response_model=ClinicianOut)
def update_profile(
    payload: ProfileUpdateRequest,
    claims: dict = Depends(current_clinician),
) -> ClinicianOut:
    """Save the clinician's full name immediately."""
    clinician_id = int(claims["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            updated = auth_repository.update_full_name(
                cur, clinician_id, payload.full_name
            )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This account no longer exists",
        )
    return ClinicianOut(**updated)


@router.post("/profile/email", response_model=EmailChangeStarted)
def start_email_change(
    payload: EmailChangeRequest,
    claims: dict = Depends(current_clinician),
) -> EmailChangeStarted:
    """Send a six-digit code to the requested new address."""
    clinician_id = int(claims["sub"])
    now = datetime.now(timezone.utc)
    code: str | None = None
    recipient: str | None = None

    with get_connection() as conn:
        with conn.cursor() as cur:
            current = auth_repository.find_clinician_by_id(cur, clinician_id)
            if current is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="This account no longer exists",
                )
            if payload.new_email == current["email"]:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="That is already your email address.",
                )
            existing = auth_repository.find_clinician_by_email(
                cur, payload.new_email
            )
            if existing is not None and existing["clinician_id"] != clinician_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="That email address is already in use.",
                )
            pending = auth_repository.fetch_pending_email(cur, clinician_id)
            if pending and pending["sent_at"] is not None:
                elapsed = (now - pending["sent_at"]).total_seconds()
                if elapsed < OTP_RESEND_SECONDS:
                    wait = ceil(OTP_RESEND_SECONDS - elapsed)
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail=(
                            f"Please wait {wait} seconds before requesting "
                            "another code."
                        ),
                    )

            code = _generate_otp()
            recipient = payload.full_name or current["full_name"]
            auth_repository.save_pending_email(
                cur,
                clinician_id,
                payload.new_email,
                payload.full_name,
                hash_password(code),
                now + timedelta(seconds=OTP_TTL_SECONDS),
                now,
            )

    try:
        delivery = send_verification_code(payload.new_email, code, recipient)
    except EmailDeliveryError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not send the verification email. Try again later.",
        ) from exc

    return EmailChangeStarted(
        email=payload.new_email,
        expires_in=OTP_TTL_SECONDS,
        resend_after=OTP_RESEND_SECONDS,
        delivery=delivery,
        debug_otp=code if otp_debug_enabled() else None,
    )


@router.post("/profile/email/verify", response_model=ClinicianOut)
def verify_email_change(
    payload: EmailChangeVerifyRequest,
    claims: dict = Depends(current_clinician),
) -> ClinicianOut:
    """Confirm the code and apply the pending email (and optional name)."""
    clinician_id = int(claims["sub"])
    now = datetime.now(timezone.utc)
    failure: tuple[int, str] | None = None
    updated: dict | None = None

    with get_connection() as conn:
        with conn.cursor() as cur:
            pending = auth_repository.fetch_pending_email(cur, clinician_id)
            if (
                pending is None
                or not pending["pending_email"]
                or not pending["otp_hash"]
            ):
                failure = (
                    status.HTTP_400_BAD_REQUEST,
                    "No email change is pending. Start the change again.",
                )
            elif pending["expires_at"] is None or pending["expires_at"] <= now:
                auth_repository.clear_pending_email(cur, clinician_id)
                failure = (
                    status.HTTP_400_BAD_REQUEST,
                    "The verification code has expired. Request a new one.",
                )
            elif pending["attempts"] >= OTP_MAX_ATTEMPTS:
                auth_repository.clear_pending_email(cur, clinician_id)
                failure = (
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    "Too many incorrect codes. Request a new one.",
                )
            elif not verify_password(payload.otp, pending["otp_hash"]):
                attempts = auth_repository.bump_email_otp_attempts(
                    cur, clinician_id
                )
                failure = (
                    status.HTTP_429_TOO_MANY_REQUESTS
                    if attempts >= OTP_MAX_ATTEMPTS
                    else status.HTTP_401_UNAUTHORIZED,
                    "Too many incorrect codes. Request a new one."
                    if attempts >= OTP_MAX_ATTEMPTS
                    else "Incorrect verification code.",
                )
            else:
                existing = auth_repository.find_clinician_by_email(
                    cur, pending["pending_email"]
                )
                if (
                    existing is not None
                    and existing["clinician_id"] != clinician_id
                ):
                    failure = (
                        status.HTTP_409_CONFLICT,
                        "That email address is already in use.",
                    )
                else:
                    updated = auth_repository.apply_pending_email(
                        cur, clinician_id
                    )

    if failure is not None:
        raise HTTPException(status_code=failure[0], detail=failure[1])
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No email change is pending. Start the change again.",
        )
    return ClinicianOut(**updated)


# ---------------------------------------------------------------------------
# Forgotten password (unauthenticated): email code, then token, then new hash
# ---------------------------------------------------------------------------
@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest) -> dict[str, object]:
    """Send a reset code. The response is identical for unknown addresses."""
    now = datetime.now(timezone.utc)
    code: str | None = None
    recipient: str | None = None

    with get_connection() as conn:
        with conn.cursor() as cur:
            clinician = auth_repository.find_clinician_by_email(
                cur, payload.email
            )
            if clinician is not None:
                state = auth_repository.fetch_password_reset_otp(
                    cur, clinician["clinician_id"]
                )
                cooling_down = (
                    state is not None
                    and state["sent_at"] is not None
                    and (now - state["sent_at"]).total_seconds()
                    < OTP_RESEND_SECONDS
                )
                if not cooling_down:
                    code = _generate_otp()
                    recipient = clinician["full_name"]
                    auth_repository.save_password_reset_otp(
                        cur,
                        clinician["clinician_id"],
                        hash_password(code),
                        now + timedelta(seconds=OTP_TTL_SECONDS),
                        now,
                    )

    if code is not None:
        try:
            send_password_reset_code(payload.email, code, recipient)
        except EmailDeliveryError:
            # Never reveal account existence or delivery failures here.
            pass

    return {"status": "otp_sent", "expires_in": OTP_TTL_SECONDS}


@router.post("/forgot-password/verify", response_model=PasswordResetToken)
def verify_forgot_password(
    payload: ForgotPasswordVerifyRequest,
) -> PasswordResetToken:
    """Exchange a valid six-digit code for a short-lived reset token."""
    now = datetime.now(timezone.utc)
    failure: tuple[int, str] | None = None
    clinician_id: int | None = None

    with get_connection() as conn:
        with conn.cursor() as cur:
            clinician = auth_repository.find_clinician_by_email(
                cur, payload.email
            )
            if clinician is None:
                failure = (
                    status.HTTP_401_UNAUTHORIZED,
                    "Invalid or expired code.",
                )
            else:
                state = auth_repository.fetch_password_reset_otp(
                    cur, clinician["clinician_id"]
                )
                if (
                    state is None
                    or not state["otp_hash"]
                    or state["expires_at"] is None
                    or state["expires_at"] <= now
                ):
                    failure = (
                        status.HTTP_401_UNAUTHORIZED,
                        "Invalid or expired code.",
                    )
                elif state["attempts"] >= OTP_MAX_ATTEMPTS:
                    auth_repository.clear_password_reset_otp(
                        cur, clinician["clinician_id"]
                    )
                    failure = (
                        status.HTTP_429_TOO_MANY_REQUESTS,
                        "Too many incorrect codes. Request a new one.",
                    )
                elif not verify_password(payload.otp, state["otp_hash"]):
                    attempts = auth_repository.bump_password_reset_attempts(
                        cur, clinician["clinician_id"]
                    )
                    failure = (
                        status.HTTP_429_TOO_MANY_REQUESTS
                        if attempts >= OTP_MAX_ATTEMPTS
                        else status.HTTP_401_UNAUTHORIZED,
                        "Too many incorrect codes. Request a new one."
                        if attempts >= OTP_MAX_ATTEMPTS
                        else "Incorrect code.",
                    )
                else:
                    clinician_id = clinician["clinician_id"]

    if failure is not None:
        raise HTTPException(status_code=failure[0], detail=failure[1])
    if clinician_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired code.",
        )

    reset_token, expires_in = create_password_reset_token(clinician_id)
    return PasswordResetToken(reset_token=reset_token, expires_in=expires_in)


@router.post("/forgot-password/reset")
def reset_forgotten_password(payload: ForgotPasswordResetRequest) -> dict[str, str]:
    """Save the new password after the code was verified."""
    if payload.confirm_password != payload.new_password:
        return _field_error("confirm_password", "Password does not match.")

    clinician_id = decode_password_reset_token(payload.reset_token)
    password_hash = hash_password(payload.new_password)
    with get_connection() as conn:
        with conn.cursor() as cur:
            auth_repository.update_password(cur, clinician_id, password_hash)
            # A password change ends every other session for this account.
            sessions.revoke_all(cur, clinician_id, claims.get("sid"))

    return {"status": "password_reset"}


@router.post("/logout")
def logout(claims: dict = Depends(current_clinician)) -> dict[str, str]:
    """Revoke the current server-side session (FR-48).

    The browser also discards its token, but the database row is the authority:
    replaying the old token after logout returns 401.
    """
    clinician_id = int(claims["sub"])
    with get_connection() as conn:
        with conn.cursor() as cur:
            sessions.revoke(cur, claims.get("sid"))
    return {"status": "logged_out", "clinician_id": str(clinician_id)}
