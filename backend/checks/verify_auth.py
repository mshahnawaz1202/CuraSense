#!/usr/bin/env python
"""
Auth + dashboard check (Phase 15 scope) against the live API.

Requires the API to be running:
    backend\\venv\\Scripts\\python.exe -m uvicorn app.main:app --port 8000
then, from the repository root:
    backend\\venv\\Scripts\\python.exe backend\\checks\\verify_auth.py

Covers signup (201 / 409 / 422), login (200 / 401), the stored hash actually
being a bcrypt hash, JWT claims, the token gate on /dashboard/stats, logout, and
cleanup of the test account.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app.db import get_connection  # noqa: E402

_TALLY = {"passed": 0, "failed": []}


def check(ok: bool, label: str, detail: str = "") -> bool:
    print(f"[{'PASS' if ok else 'FAIL'}] {label}{f' — {detail}' if detail else ''}")
    if ok:
        _TALLY["passed"] += 1
    else:
        _TALLY["failed"].append(label)
    return ok


def equal(actual, expected, label: str) -> bool:
    ok = actual == expected
    return check(ok, label, "" if ok else f"expected {expected!r}, got {actual!r}")


def section(title: str) -> None:
    print(f"\n{title}")
    print("-" * len(title))


def call(base_url: str, method: str, path: str, payload=None, token: str | None = None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}", data=data, method=method, headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}


def decode_jwt_payload(token: str) -> dict:
    payload = token.split(".")[1]
    padded = payload + "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify auth + dashboard endpoints.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args(argv)

    email = f"verify-{uuid.uuid4().hex[:10]}@example.test"
    password = "correct-horse-battery-9"
    full_name = "Verify Script"

    print(f"CuraSense — auth verification against {args.base_url}")
    print(f"Account: {email}")

    try:
        section("1. POST /auth/signup")
        status, body = call(
            args.base_url,
            "POST",
            "/auth/signup",
            {"email": email.upper(), "password": password, "full_name": full_name},
        )
        equal(status, 201, "signup → 201")
        equal(body.get("email"), email, "email is normalised to lower case")
        equal(body.get("full_name"), full_name, "full_name round-trips")
        check(isinstance(body.get("clinician_id"), int), "clinician_id returned", str(body.get("clinician_id")))

        status, body = call(
            args.base_url,
            "POST",
            "/auth/signup",
            {"email": email, "password": password, "full_name": "Duplicate"},
        )
        equal(status, 409, "duplicate email → 409")
        check("already exists" in str(body.get("detail", "")).lower(), "409 explains the conflict", str(body.get("detail")))

        status, body = call(
            args.base_url,
            "POST",
            "/auth/signup",
            {"email": f"bad-{uuid.uuid4().hex[:6]}", "password": password},
        )
        equal(status, 422, "malformed email → 422")

        status, body = call(
            args.base_url,
            "POST",
            "/auth/signup",
            {"email": f"short-{uuid.uuid4().hex[:6]}@example.test", "password": "short"},
        )
        equal(status, 422, "password shorter than 8 characters → 422")

        status, body = call(
            args.base_url,
            "POST",
            "/auth/signup",
            {
                "email": f"weak-{uuid.uuid4().hex[:6]}@example.test",
                "password": "onlyletters",
            },
        )
        equal(status, 422, "password without a number → 422")

        section("2. Stored credential is a bcrypt hash")
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT password_hash FROM clinicians WHERE email = %s", (email,))
                stored = cur.fetchone()[0]
        check(stored.startswith("$2"), "password_hash is a bcrypt hash", stored[:7])
        check(stored != password, "plaintext password is not stored")
        check(len(stored) == 60, "bcrypt hash length is 60", str(len(stored)))

        section("3. POST /auth/login")
        status, body = call(args.base_url, "POST", "/auth/login", {"email": email, "password": "wrong-password"})
        equal(status, 401, "wrong password → 401")

        status, body = call(
            args.base_url,
            "POST",
            "/auth/login",
            {"email": f"nobody-{uuid.uuid4().hex[:6]}@example.test", "password": password},
        )
        equal(status, 401, "unknown email → 401")
        equal(body.get("detail"), "Invalid email or password", "unknown email and wrong password share one message")

        status, body = call(args.base_url, "POST", "/auth/login", {"email": email.upper(), "password": password})
        equal(status, 200, "valid credentials → 200")
        token = body.get("access_token", "")
        check(bool(token) and token.count(".") == 2, "JWT returned", token[:18] + "...")
        equal(body.get("token_type"), "bearer", "token_type is bearer")
        check(int(body.get("expires_in", 0)) > 0, "expires_in is positive", str(body.get("expires_in")))
        equal(body.get("clinician", {}).get("email"), email, "login echoes the clinician")

        claims = decode_jwt_payload(token)
        equal(claims.get("email"), email, "JWT carries the email claim")
        check(str(claims.get("sub", "")).isdigit(), "JWT sub is the clinician id", str(claims.get("sub")))
        check(int(claims.get("exp", 0)) > int(claims.get("iat", 0)), "JWT exp is after iat")

        section("4. /dashboard/stats is token-gated")
        status, body = call(args.base_url, "GET", "/dashboard/stats")
        equal(status, 401, "no token → 401")

        status, body = call(args.base_url, "GET", "/dashboard/stats", token="not-a-jwt")
        equal(status, 401, "garbage token → 401")

        status, body = call(args.base_url, "GET", "/dashboard/stats", token=token)
        equal(status, 200, "valid token → 200")
        for field in ("patients", "states", "recommendations", "clinicians"):
            check(isinstance(body.get(field), int), f"stats.{field} is an integer", str(body.get(field)))
        check(body.get("clinicians", 0) >= 1, "clinician count includes the new account", str(body.get("clinicians")))

        section("5. GET /auth/me is token-gated")
        status, body = call(args.base_url, "GET", "/auth/me")
        equal(status, 401, "no token → 401")

        status, body = call(args.base_url, "GET", "/auth/me", token=token)
        equal(status, 200, "valid token → 200")
        equal(body.get("email"), email, "me returns the signed-in clinician")

        section("6. POST /auth/logout")
        status, body = call(args.base_url, "POST", "/auth/logout", token=token)
        equal(status, 200, "logout → 200")
        equal(body.get("status"), "logged_out", "logout acknowledges the client-side discard")
    finally:
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM clinicians WHERE email = %s", (email,))
            print(f"\nDeleted test account {email}.")
        except Exception as exc:  # noqa: BLE001 - cleanup must not mask results
            print(f"\n[WARN] could not delete {email}: {exc}")

    print("\n" + "=" * 64)
    failed = _TALLY["failed"]
    if failed:
        print(f"RESULT: FAIL — {len(failed)} check(s) failed, {_TALLY['passed']} passed")
        for label in failed:
            print(f"  - {label}")
        return 1
    print(f"RESULT: PASS — {_TALLY['passed']} checks passed, 0 failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
