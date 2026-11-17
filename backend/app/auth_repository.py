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
