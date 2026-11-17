"""Authentication endpoints: signup, login, logout (Phase 15 scope)."""

from __future__ import annotations

import psycopg2
from fastapi import APIRouter, Depends, HTTPException, status

from . import auth_repository
from .db import get_connection
from .schemas import ClinicianOut, LoginRequest, SignupRequest, TokenResponse
from .security import (
    create_access_token,
    current_clinician,
    dummy_password_hash,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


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

    token, expires_in = create_access_token(clinician)
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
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


@router.post("/logout")
def logout() -> dict[str, str]:
    """Acknowledge logout.

    Tokens are stateless JWTs, so there is no server-side session to revoke:
    the frontend deletes the token. This endpoint exists so the client has a
    single, explicit call to make (and a place to add revocation later).
    """
    return {"status": "logged_out"}
