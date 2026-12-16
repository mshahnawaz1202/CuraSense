#!/usr/bin/env python
"""Integration check: per-clinician patient isolation, against a running API.

Creates two throwaway accounts, exercises the documented endpoints, asserts the
acceptance criteria, then deletes both accounts (and everything they own) via
direct SQL unless ``--keep`` is passed.

Usage:
    set DATABASE_URL=...                       # for cleanup only
    backend\\venv\\Scripts\\python.exe backend\\checks\\verify_data_isolation.py
    backend\\venv\\Scripts\\python.exe backend\\checks\\verify_data_isolation.py --api http://localhost:8000
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


def call(
    api: str,
    path: str,
    method: str = "GET",
    body: dict | None = None,
    token: str | None = None,
) -> tuple[int, dict | list | None]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(api + path, data=data, method=method)
    request.add_header("Accept", "application/json")
    if body is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            raw = response.read().decode("utf-8")
            return response.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            payload = json.loads(raw) if raw else None
        except ValueError:
            payload = {"raw": raw}
        return exc.code, payload


def signup_and_login(api: str, email: str, password: str) -> str:
    status, payload = call(
        api,
        "/auth/signup",
        "POST",
        {"email": email, "password": password, "full_name": "Isolation Test"},
    )
    if status != 201:
        raise SystemExit(f"signup {email} failed: {status} {payload}")
    status, payload = call(api, "/auth/login", "POST", {"email": email, "password": password})
    if status != 200:
        raise SystemExit(f"login {email} failed: {status} {payload}")
    return payload["access_token"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--api",
        default=os.environ.get("CURASENSE_API_URL", "https://curasense-api.vercel.app"),
    )
    parser.add_argument("--keep", action="store_true", help="do not delete test accounts")
    args = parser.parse_args()
    api = args.api.rstrip("/")

    suffix = f"{int(time.time())}-{os.getpid()}"
    email_a = f"isolation.a.{suffix}@example.com"
    email_b = f"isolation.b.{suffix}@example.com"
    password = "IsolationTest#2026"

    print(f"API: {api}")
    token_a = signup_and_login(api, email_a, password)
    token_b = signup_and_login(api, email_b, password)

    # 1. Fresh accounts start with zero data.
    for label, token in (("A", token_a), ("B", token_b)):
        status, stats = call(api, "/dashboard/stats", token=token)
        check(
            f"new account {label} stats are zero",
            status == 200 and stats["patients"] == 0 and stats["recommendations"] == 0,
            f"status={status} stats={stats}",
        )
        status, listing = call(api, "/patients", token=token)
        check(
            f"new account {label} patient list is empty",
            status == 200 and listing["patients"] == [],
            f"status={status}",
        )

    # 2. Account A creates a patient + state + recommendation.
    patient_id = 700000 + (int(time.time()) % 100000)
    timestamp = datetime.now(timezone.utc).isoformat()
    status, state = call(
        api,
        "/patient-states",
        "POST",
        {
            "patient_id": patient_id,
            "map_value": 66.0,
            "heart_rate": 112.0,
            "lactate": 3.4,
            "urine_output": 22.0,
            "creatinine": 1.9,
            "timestamp": timestamp,
        },
        token=token_a,
    )
    check("A can create a patient state", status == 201, f"status={status} {state}")
    state_id = state["state_id"] if status == 201 else None

    status, recommendation = call(
        api, "/recommendations", "POST", {"state_id": state_id}, token=token_a
    )
    check("A can create a recommendation", status == 200, f"status={status}")

    status, detail = call(api, f"/patients/{patient_id}", token=token_a)
    check(
        "Generating a recommendation does not change patient status",
        status == 200 and detail["patient"]["status"] == "Stable",
        f"status={status} patient_status={detail.get('patient', {}).get('status') if status == 200 else '?'}",
    )

    status, updated = call(
        api,
        f"/patients/{patient_id}/status",
        "PATCH",
        {"status": "Monitoring"},
        token=token_a,
    )
    check(
        "A can change its patient status",
        status == 200 and updated["status"] == "Monitoring",
        f"status={status} patient_status={updated.get('status') if status == 200 else '?'}",
    )

    status, detail = call(api, f"/patients/{patient_id}", token=token_a)
    check(
        "Patient status change persists",
        status == 200 and detail["patient"]["status"] == "Monitoring",
        f"status={status} patient_status={detail.get('patient', {}).get('status') if status == 200 else '?'}",
    )

    status, listing = call(api, "/patients", token=token_a)
    check(
        "A sees exactly its own patient",
        status == 200 and [p["patient"]["patient_id"] for p in listing["patients"]] == [patient_id],
        f"status={status}",
    )

    status, stats = call(api, "/dashboard/stats", token=token_a)
    check(
        "A stats count only A data",
        status == 200 and stats["patients"] == 1 and stats["recommendations"] == 1,
        f"stats={stats}",
    )

    # 3. Account B cannot see or touch A's data.
    status, listing = call(api, "/patients", token=token_b)
    check(
        "B patient list does not contain A's patient",
        status == 200 and listing["patients"] == [],
        f"status={status} count={len(listing['patients']) if status == 200 else '?'}",
    )

    status, stats = call(api, "/dashboard/stats", token=token_b)
    check(
        "B stats stay zero",
        status == 200 and stats["patients"] == 0 and stats["recommendations"] == 0,
        f"stats={stats}",
    )

    status, _ = call(api, f"/patients/{patient_id}", token=token_b)
    check("B GET A's patient returns 404", status == 404, f"status={status}")

    status, _ = call(
        api, f"/patients/{patient_id}/status", "PATCH", {"status": "Critical"}, token=token_b
    )
    check("B PATCH A's patient returns 404", status == 404, f"status={status}")

    status, _ = call(
        api,
        f"/patients/{patient_id}",
        "PATCH",
        {
            "patient_id": patient_id,
            "full_name": "Intruder Test",
            "bed_number": "ICU-99",
            "age": 40,
            "sex": "Male",
            "weight_kg": 70.0,
            "sepsis_day": 1,
            "hours_post_triage": 2,
        },
        token=token_b,
    )
    check("B PATCH A's patient details returns 404", status == 404, f"status={status}")

    status, _ = call(api, "/recommendations", "POST", {"state_id": state_id}, token=token_b)
    check("B cannot score A's state", status == 404, f"status={status}")

    status, _ = call(
        api,
        "/patient-states",
        "POST",
        {
            "patient_id": patient_id,
            "map_value": 66.0,
            "heart_rate": 112.0,
            "lactate": 3.4,
            "urine_output": 22.0,
            "creatinine": 1.9,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
        token=token_b,
    )
    check(
        "B cannot append to A's patient id",
        status in (409, 404),
        f"status={status}",
    )

    # 4. Cleanup: deleting the clinicians cascades patients -> states -> recs.
    if args.keep:
        print("\n--keep passed; test accounts left in place.")
    else:
        url = os.environ.get("DATABASE_URL", "").strip()
        if not url:
            print("\nDATABASE_URL not set; test accounts were not cleaned up.")
        else:
            import psycopg2

            conn = psycopg2.connect(url)
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "DELETE FROM clinicians WHERE email = ANY(%s)",
                        ([email_a, email_b],),
                    )
                conn.commit()
                print("\nTest accounts removed (cascade).")
            finally:
                conn.close()

    failed = [name for name, ok, _ in CHECKS if not ok]
    print(f"\n{len(CHECKS) - len(failed)}/{len(CHECKS)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
