#!/usr/bin/env python
"""Create or reset a local clinician account for the CuraSense sign-in screen.

Passwords are hashed with bcrypt before they reach PostgreSQL; the plaintext is
never stored. Running the script again with the same email updates the password
and display name, which makes it safe to use as a repeatable demo seed.

Example:
    backend\\venv\\Scripts\\python.exe backend\\checks\\seed_clinician.py
    backend\\venv\\Scripts\\python.exe backend\\checks\\seed_clinician.py \
        --email demo@curasense.local --password "CuraSense#2026" --name "Dr. Demo"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import get_connection, load_env  # noqa: E402
from app.security import BCRYPT_MAX_BYTES, hash_password  # noqa: E402

DEFAULT_EMAIL = "shahnawaz@clinician.com"
DEFAULT_PASSWORD = "shahnawaz1212"
DEFAULT_NAME = "Muhammad Shahnawaz"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", default=DEFAULT_EMAIL)
    parser.add_argument("--password", default=DEFAULT_PASSWORD)
    parser.add_argument("--name", default=DEFAULT_NAME)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    email = args.email.strip().lower()

    if "@" not in email:
        print("ERROR: email must contain @", file=sys.stderr)
        return 2
    if len(args.password) < 8:
        print("ERROR: password must be at least 8 characters", file=sys.stderr)
        return 2
    if len(args.password.encode("utf-8")) > BCRYPT_MAX_BYTES:
        print(
            f"ERROR: password must be at most {BCRYPT_MAX_BYTES} bytes",
            file=sys.stderr,
        )
        return 2

    load_env()
    password_hash = hash_password(args.password)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO clinicians (email, password_hash, full_name)
                VALUES (%s, %s, %s)
                ON CONFLICT (email) DO UPDATE
                    SET password_hash = EXCLUDED.password_hash,
                        full_name = COALESCE(
                            EXCLUDED.full_name,
                            clinicians.full_name
                        )
                RETURNING clinician_id, email, full_name
                """,
                (email, password_hash, args.name.strip() or None),
            )
            clinician_id, stored_email, full_name = cur.fetchone()

    print("Clinician account ready:")
    print(f"  clinician_id: {clinician_id}")
    print(f"  email:        {stored_email}")
    print(f"  full_name:    {full_name or '—'}")
    print("  password:     the value supplied with --password")
    print("\nSign in at http://localhost:5173/login")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
