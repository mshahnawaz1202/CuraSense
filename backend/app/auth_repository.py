"""SQL for clinician accounts (auth scope)."""

from __future__ import annotations

from typing import Any

_COLUMNS = "clinician_id, email, full_name, created_at"


def create_clinician(
    cur,
    email: str,
    password_hash: str,
    full_name: str | None,
) -> dict[str, Any]:
    """Insert a clinician and return the public fields (never the hash)."""
    cur.execute(
        """
        INSERT INTO clinicians (email, password_hash, full_name)
        VALUES (%s, %s, %s)
        RETURNING clinician_id, email, full_name, created_at
        """,
        (email, password_hash, full_name),
    )
    row = cur.fetchone()
    return {
        "clinician_id": int(row[0]),
        "email": row[1],
        "full_name": row[2],
        "created_at": row[3],
    }


def find_clinician_by_id(cur, clinician_id: int) -> dict[str, Any] | None:
    """Return the public fields for a verified session, or None if removed."""
    cur.execute(
        f"SELECT {_COLUMNS} FROM clinicians WHERE clinician_id = %s",
        (clinician_id,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return {
        "clinician_id": int(row[0]),
        "email": row[1],
        "full_name": row[2],
        "created_at": row[3],
    }


def find_clinician_by_email(cur, email: str) -> dict[str, Any] | None:
    """Return the row needed to verify a password, or None."""
    cur.execute(
        f"SELECT {_COLUMNS}, password_hash FROM clinicians WHERE email = %s",
        (email,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return {
        "clinician_id": int(row[0]),
        "email": row[1],
        "full_name": row[2],
        "created_at": row[3],
        "password_hash": row[4],
    }


def fetch_reset_state(cur, clinician_id: int) -> dict[str, Any] | None:
    """Password hash and daily reset-attempt counters for one account."""
    cur.execute(
        """
        SELECT password_hash, failed_reset_attempts, reset_attempt_date
        FROM clinicians
        WHERE clinician_id = %s
        """,
        (clinician_id,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return {
        "password_hash": row[0],
        "failed_reset_attempts": int(row[1] or 0),
        "reset_attempt_date": row[2],
    }


def record_failed_reset_attempt(cur, clinician_id: int, today) -> int:
    """Increment today's counter (resetting it on a new day) and return it."""
    cur.execute(
        """
        UPDATE clinicians
        SET failed_reset_attempts = CASE
                WHEN reset_attempt_date = %s THEN failed_reset_attempts + 1
                ELSE 1
            END,
            reset_attempt_date = %s
        WHERE clinician_id = %s
        RETURNING failed_reset_attempts
        """,
        (today, today, clinician_id),
    )
    row = cur.fetchone()
    return int(row[0]) if row is not None else 0


def update_password(cur, clinician_id: int, password_hash: str) -> None:
    """Persist a new hash and clear both daily-attempt and OTP state."""
    cur.execute(
        """
        UPDATE clinicians
        SET password_hash = %s,
            failed_reset_attempts = 0,
            reset_attempt_date = NULL,
            password_reset_otp_hash = NULL,
            password_reset_otp_expires_at = NULL,
            password_reset_otp_attempts = 0,
            password_reset_otp_sent_at = NULL
        WHERE clinician_id = %s
        """,
        (password_hash, clinician_id),
    )


def _public(row) -> dict[str, Any]:
    return {
        "clinician_id": int(row[0]),
        "email": row[1],
        "full_name": row[2],
        "created_at": row[3],
    }


def update_full_name(
    cur, clinician_id: int, full_name: str
) -> dict[str, Any] | None:
    cur.execute(
        """
        UPDATE clinicians
        SET full_name = %s
        WHERE clinician_id = %s
        RETURNING clinician_id, email, full_name, created_at
        """,
        (full_name, clinician_id),
    )
    row = cur.fetchone()
    return None if row is None else _public(row)


# ---------------------------------------------------------------------------
# Verified email change
# ---------------------------------------------------------------------------
def fetch_pending_email(cur, clinician_id: int) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT pending_email, pending_full_name, email_otp_hash,
               email_otp_expires_at, email_otp_attempts, email_otp_sent_at
        FROM clinicians
        WHERE clinician_id = %s
        """,
        (clinician_id,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return {
        "pending_email": row[0],
        "pending_full_name": row[1],
        "otp_hash": row[2],
        "expires_at": row[3],
        "attempts": int(row[4] or 0),
        "sent_at": row[5],
    }


def save_pending_email(
    cur,
    clinician_id: int,
    new_email: str,
    pending_full_name: str | None,
    otp_hash: str,
    expires_at,
    sent_at,
) -> None:
    cur.execute(
        """
        UPDATE clinicians
        SET pending_email = %s,
            pending_full_name = %s,
            email_otp_hash = %s,
            email_otp_expires_at = %s,
            email_otp_attempts = 0,
            email_otp_sent_at = %s
        WHERE clinician_id = %s
        """,
        (new_email, pending_full_name, otp_hash, expires_at, sent_at, clinician_id),
    )


def bump_email_otp_attempts(cur, clinician_id: int) -> int:
    cur.execute(
        """
        UPDATE clinicians
        SET email_otp_attempts = email_otp_attempts + 1
        WHERE clinician_id = %s
        RETURNING email_otp_attempts
        """,
        (clinician_id,),
    )
    row = cur.fetchone()
    return int(row[0]) if row is not None else 0


def apply_pending_email(
    cur, clinician_id: int
) -> dict[str, Any] | None:
    cur.execute(
        """
        UPDATE clinicians
        SET email = pending_email,
            full_name = COALESCE(pending_full_name, full_name),
            pending_email = NULL,
            pending_full_name = NULL,
            email_otp_hash = NULL,
            email_otp_expires_at = NULL,
            email_otp_attempts = 0,
            email_otp_sent_at = NULL
        WHERE clinician_id = %s AND pending_email IS NOT NULL
        RETURNING clinician_id, email, full_name, created_at
        """,
        (clinician_id,),
    )
    row = cur.fetchone()
    return None if row is None else _public(row)


def clear_pending_email(cur, clinician_id: int) -> None:
    cur.execute(
        """
        UPDATE clinicians
        SET pending_email = NULL,
            pending_full_name = NULL,
            email_otp_hash = NULL,
            email_otp_expires_at = NULL,
            email_otp_attempts = 0,
            email_otp_sent_at = NULL
        WHERE clinician_id = %s
        """,
        (clinician_id,),
    )


# ---------------------------------------------------------------------------
# Forgotten password (unauthenticated email OTP)
# ---------------------------------------------------------------------------
def fetch_password_reset_otp(cur, clinician_id: int) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT password_reset_otp_hash, password_reset_otp_expires_at,
               password_reset_otp_attempts, password_reset_otp_sent_at
        FROM clinicians
        WHERE clinician_id = %s
        """,
        (clinician_id,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return {
        "otp_hash": row[0],
        "expires_at": row[1],
        "attempts": int(row[2] or 0),
        "sent_at": row[3],
    }


def save_password_reset_otp(
    cur,
    clinician_id: int,
    otp_hash: str,
    expires_at,
    sent_at,
) -> None:
    cur.execute(
        """
        UPDATE clinicians
        SET password_reset_otp_hash = %s,
            password_reset_otp_expires_at = %s,
            password_reset_otp_attempts = 0,
            password_reset_otp_sent_at = %s
        WHERE clinician_id = %s
        """,
        (otp_hash, expires_at, sent_at, clinician_id),
    )


def bump_password_reset_attempts(cur, clinician_id: int) -> int:
    cur.execute(
        """
        UPDATE clinicians
        SET password_reset_otp_attempts = password_reset_otp_attempts + 1
        WHERE clinician_id = %s
        RETURNING password_reset_otp_attempts
        """,
        (clinician_id,),
    )
    row = cur.fetchone()
    return int(row[0]) if row is not None else 0


def clear_password_reset_otp(cur, clinician_id: int) -> None:
    cur.execute(
        """
        UPDATE clinicians
        SET password_reset_otp_hash = NULL,
            password_reset_otp_expires_at = NULL,
            password_reset_otp_attempts = 0,
            password_reset_otp_sent_at = NULL
        WHERE clinician_id = %s
        """,
        (clinician_id,),
    )
