"""Server-side login sessions.

The signed JWT identifies a clinician and carries a session id (``sid``). The
``clinician_session`` row is the authority: it can be revoked on logout and it
expires after inactivity, independent of the token's own expiry (FR-48,
NFR-24). Every protected request verifies and touches the session in one
atomic UPDATE, so concurrent requests cannot revive a revoked or expired row.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime

from fastapi import HTTPException, status

DEFAULT_IDLE_MINUTES = 60


def idle_minutes() -> int:
    """SESSION_IDLE_MINUTES, with a safe default for an unconfigured install."""
    try:
        return max(1, int(os.environ.get("SESSION_IDLE_MINUTES", DEFAULT_IDLE_MINUTES)))
    except ValueError:
        return DEFAULT_IDLE_MINUTES


def idle_seconds() -> int:
    return idle_minutes() * 60


def _as_uuid(value: object) -> str | None:
    try:
        return str(uuid.UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        return None


def create_session(cur, clinician_id: int) -> tuple[str, int]:
    """Insert a session row and return ``(session_id, idle_seconds)``."""
    session_id = str(uuid.uuid4())
    minutes = idle_minutes()
    cur.execute(
        """
        INSERT INTO clinician_session
            (session_id, clinician_id, last_activity_at, expires_at)
        VALUES (%s::uuid, %s, now(), now() + make_interval(mins => %s))
        """,
        (session_id, clinician_id, minutes),
    )
    return session_id, minutes * 60


def verify_and_touch(cur, session_id: object, clinician_id: int) -> datetime:
    """Validate an active session and slide its idle deadline.

    A single conditional UPDATE is both the check and the extension. If it
    updates no row the session is unknown, revoked or expired, and the caller
    receives 401.
    """
    normalised = _as_uuid(session_id)
    if normalised is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired. Sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    cur.execute(
        """
        UPDATE clinician_session
        SET last_activity_at = now(),
            expires_at = now() + make_interval(mins => %s)
        WHERE session_id = %s::uuid
          AND clinician_id = %s
          AND revoked_at IS NULL
          AND expires_at > now()
        RETURNING expires_at
        """,
        (idle_minutes(), normalised, clinician_id),
    )
    row = cur.fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired or was signed out. Sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return row[0]


def revoke(cur, session_id: object) -> bool:
    """Revoke one session. Returns False when it was already gone."""
    normalised = _as_uuid(session_id)
    if normalised is None:
        return False
    cur.execute(
        """
        UPDATE clinician_session
        SET revoked_at = now()
        WHERE session_id = %s::uuid AND revoked_at IS NULL
        """,
        (normalised,),
    )
    return cur.rowcount > 0


def revoke_all(cur, clinician_id: int, except_session_id: object = None) -> int:
    """Revoke every active session for an account, optionally keeping one."""
    keep = _as_uuid(except_session_id)
    if keep is None:
        cur.execute(
            """
            UPDATE clinician_session
            SET revoked_at = now()
            WHERE clinician_id = %s AND revoked_at IS NULL
            """,
            (clinician_id,),
        )
    else:
        cur.execute(
            """
            UPDATE clinician_session
            SET revoked_at = now()
            WHERE clinician_id = %s
              AND revoked_at IS NULL
              AND session_id <> %s::uuid
            """,
            (clinician_id, keep),
        )
    return cur.rowcount
