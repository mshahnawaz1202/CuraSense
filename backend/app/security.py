"""
Password hashing and JWT session tokens.

Hashing uses the ``bcrypt`` library directly rather than passlib: passlib 1.7.4
is unmaintained and raises ``ValueError`` against bcrypt >= 5 (its self-test
hashes a >72-byte probe string). Same algorithm and cost, one less wrapper.

Tokens are signed HS256 JWTs carrying a server-side session id (``sid``).
``sessions.py`` verifies revocation and inactivity expiry on every protected
request; logout revokes the session row (FR-48, NFR-24).
"""

from __future__ import annotations

import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from . import sessions
from .db import get_connection, load_env

logger = logging.getLogger("curasense.auth")

BCRYPT_ROUNDS = 12
BCRYPT_MAX_BYTES = 72  # hard limit of the bcrypt algorithm
JWT_ALGORITHM = "HS256"
DEFAULT_TOKEN_MINUTES = 480  # one clinical shift

_bearer = HTTPBearer(auto_error=False)

_secret: str | None = None
_dummy_hash: str | None = None


def hash_password(password: str) -> str:
    """Return a bcrypt hash suitable for clinicians.password_hash."""
    return bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)
    ).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time hash comparison; False for malformed or over-long input."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except (ValueError, TypeError):
        return False


def dummy_password_hash() -> str:
    """Hash used for unknown emails so login timing does not reveal accounts."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("cura-sense-not-a-real-password")
    return _dummy_hash


def token_ttl_minutes() -> int:
    try:
        return max(1, int(os.environ.get("ACCESS_TOKEN_MINUTES", DEFAULT_TOKEN_MINUTES)))
    except ValueError:
        return DEFAULT_TOKEN_MINUTES


def jwt_secret() -> str:
    """Signing key from JWT_SECRET, else a per-process random key.

    An ephemeral key keeps the application usable without configuration while
    never shipping a hard-coded secret; all tokens simply die with the process.
    """
    global _secret
    if _secret is None:
        load_env()
        configured = os.environ.get("JWT_SECRET", "").strip()
        if configured:
            _secret = configured
        else:
            _secret = secrets.token_urlsafe(48)
            logger.warning(
                "JWT_SECRET is not set — using an ephemeral signing key. "
                "All sessions will be invalidated when the API restarts."
            )
    return _secret


def create_access_token(
    clinician: dict, session_id: str | None = None
) -> tuple[str, int]:
    """Return (token, expires_in_seconds) for a clinician row.

    ``session_id`` is the server-side session created at login. It is placed in
    the ``sid`` claim so ``current_clinician`` can check revocation and idle
    expiry on every request (FR-48, NFR-24).
    """
    ttl_minutes = token_ttl_minutes()
    issued = datetime.now(timezone.utc)
    payload = {
        "sub": str(clinician["clinician_id"]),
        "email": clinician["email"],
        "name": clinician.get("full_name"),
        "iat": int(issued.timestamp()),
        "exp": int((issued + timedelta(minutes=ttl_minutes)).timestamp()),
    }
    if session_id:
        payload["sid"] = session_id
    token = jwt.encode(payload, jwt_secret(), algorithm=JWT_ALGORITHM)
    return token, ttl_minutes * 60


def decode_token(token: str) -> dict:
    """Decode and verify a bearer token, or raise 401."""
    try:
        return jwt.decode(token, jwt_secret(), algorithms=[JWT_ALGORITHM])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


PASSWORD_RESET_PURPOSE = "password_reset"
PASSWORD_RESET_MINUTES = 10


def create_password_reset_token(clinician_id: int) -> tuple[str, int]:
    """Short-lived token proving the email OTP step succeeded."""
    expires = datetime.now(timezone.utc) + timedelta(
        minutes=PASSWORD_RESET_MINUTES
    )
    claims = {
        "sub": str(clinician_id),
        "purpose": PASSWORD_RESET_PURPOSE,
        "exp": int(expires.timestamp()),
    }
    token = jwt.encode(claims, jwt_secret(), algorithm=JWT_ALGORITHM)
    return token, PASSWORD_RESET_MINUTES * 60


def decode_password_reset_token(token: str) -> int:
    """Return the clinician id from a verified reset token, or raise 401."""
    try:
        claims = jwt.decode(token, jwt_secret(), algorithms=[JWT_ALGORITHM])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This password reset session has expired. Start again.",
        ) from exc
    if claims.get("purpose") != PASSWORD_RESET_PURPOSE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This password reset session is not valid. Start again.",
        )
    try:
        return int(claims["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This password reset session is not valid. Start again.",
        ) from exc


def current_clinician(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict:
    """FastAPI dependency: verified JWT claims plus an active server session.

    The token signature is checked first, then the session row. A token whose
    session was revoked on logout or expired through inactivity is rejected even
    though its signature and ``exp`` are still valid (FR-48, NFR-24).
    """
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    claims = decode_token(credentials.credentials)

    try:
        clinician_id = int(claims["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    with get_connection() as conn:
        with conn.cursor() as cur:
            sessions.verify_and_touch(cur, claims.get("sid"), clinician_id)

    return claims
