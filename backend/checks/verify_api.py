#!/usr/bin/env python
"""
Phase 8 Definition-of-Done check — exercises the two live endpoints over HTTP.

Requires the API to be running, e.g.:
    backend\\venv\\Scripts\\python.exe -m uvicorn app.main:app --port 8000
then, from the repository root:
    backend\\venv\\Scripts\\python.exe backend\\checks\\verify_api.py

Covered: 201 happy path, 422 (field range, missing field, naive timestamp,
duplicate patient+timestamp), 404 unknown state, 200 recommendation with all
25 Q-values, idempotent re-post, and a full 12-hour history window. Test
patients use ids 990000000-990999999 and are deleted at the end unless --keep
is passed.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app.db import get_connection  # noqa: E402

TEST_ID_MIN = 990_000_000
TEST_ID_MAX = 990_999_999

STATE_TEMPLATE = {
    "map_value": 62.5,
    "heart_rate": 108.0,
    "lactate": 3.2,
    "urine_output": 22.0,
    "creatinine": 1.4,
}


# Module-level tally instead of a report object: the script is a single run.
_TALLY: dict = {"passed": 0, "failed": []}
_TOKEN: str | None = None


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


def call(base_url: str, method: str, path: str, payload=None) -> tuple[int, dict]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if _TOKEN:
        headers["Authorization"] = f"Bearer {_TOKEN}"
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}{path}",
        data=data,
        method=method,
        headers=headers,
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


def error_fields(body: dict) -> dict[str, str]:
    return {item["field"]: item["message"] for item in body.get("errors", [])}


def check_422(base_url: str, label: str, payload: dict, field: str, message: str) -> None:
    status, body = call(base_url, "POST", "/patient-states", payload)
    equal(status, 422, f"{label} → 422")
    if status == 422:
        equal(body.get("detail"), "Validation failed", f"{label} → detail")
        fields = error_fields(body)
        check(field in fields, f"{label} → error names '{field}'", str(fields))
        if field in fields:
            check(
                message in fields[field],
                f"{label} → message mentions '{message}'",
                fields[field],
            )


def cleanup() -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM patient WHERE patient_id BETWEEN %s AND %s",
                (TEST_ID_MIN, TEST_ID_MAX),
            )
    print(f"\nDeleted test patients {TEST_ID_MIN}-{TEST_ID_MAX} (cascade removes their records).")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify the Phase 8 endpoints over HTTP.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--email", default="shahnawaz@clinician.com")
    parser.add_argument("--password", default="shahnawaz1212")
    parser.add_argument("--keep", action="store_true", help="Keep test rows for inspection.")
    args = parser.parse_args(argv)

    now = datetime.now(timezone.utc).replace(microsecond=0)
    patient_a = TEST_ID_MIN + 1
    patient_b = TEST_ID_MIN + 2

    print(f"CuraSense — Phase 8 API verification against {args.base_url}")

    global _TOKEN

    try:
        section("0. Authentication")
        status, body = call(args.base_url, "GET", "/health")
        equal(status, 200, "GET /health → 200")
        equal(body.get("phase"), 100, "health reports phase 100")

        status, body = call(
            args.base_url,
            "POST",
            "/auth/login",
            {"email": args.email, "password": args.password},
        )
        if status != 200:
            print(f"ERROR: login failed ({status}): {body}")
            return 1
        _TOKEN = body.get("access_token")
        check(bool(_TOKEN), "clinician session established")

        # Writes must reject anonymous callers now that clinical endpoints are gated.
        _TOKEN = None
        status, _ = call(
            args.base_url,
            "POST",
            "/patient-states",
            {"patient_id": patient_a, **STATE_TEMPLATE, "timestamp": now.isoformat()},
        )
        equal(status, 401, "anonymous write → 401")
        status, login_body = call(
            args.base_url,
            "POST",
            "/auth/login",
            {"email": args.email, "password": args.password},
        )
        _TOKEN = login_body.get("access_token")
        check(bool(_TOKEN), "clinician session restored")

        section("1. POST /patient-states — happy path")
        payload = {"patient_id": patient_a, **STATE_TEMPLATE, "timestamp": now.isoformat()}
        status, body = call(args.base_url, "POST", "/patient-states", payload)
        equal(status, 201, "valid state → 201")
        state_a = body.get("state_id")
        check(isinstance(state_a, int) and state_a > 0, "response carries a positive state_id", str(state_a))
        equal(body.get("status"), "stored", "response status is 'stored'")

        section("2. POST /patient-states — 422 paths")
        check_422(
            args.base_url, "heart_rate 999",
            {"patient_id": patient_a, **{**STATE_TEMPLATE, "heart_rate": 999.0}, "timestamp": now.isoformat()},
            "heart_rate", "must be <= 250",
        )
        missing = {"patient_id": patient_a, "map_value": 62.5, "heart_rate": 108.0,
                   "urine_output": 22.0, "creatinine": 1.4,
                   "timestamp": (now + timedelta(minutes=5)).isoformat()}
        status, body = call(args.base_url, "POST", "/patient-states", missing)
        equal(status, 201, "missing lactate is accepted (imputed with the training rule)")
        check(isinstance(body.get("state_id"), int) and body["state_id"] > 0,
              "imputed state returns a positive state_id", str(body.get("state_id")))
        naive = {"patient_id": patient_a, **STATE_TEMPLATE, "timestamp": "2026-02-10T09:00:00"}
        check_422(args.base_url, "naive timestamp", naive, "timestamp", "timezone")
        check_422(
            args.base_url, "duplicate patient+timestamp", payload, "timestamp", "already exists"
        )

        section("3. POST /recommendations — 404 path")
        status, body = call(args.base_url, "POST", "/recommendations", {"state_id": TEST_ID_MAX})
        equal(status, 404, "unknown state_id → 404")
        check("not found" in str(body.get("detail", "")).lower(), "404 detail mentions not found", str(body.get("detail")))

        section("4. POST /recommendations — happy path")
        status, body = call(args.base_url, "POST", "/recommendations", {"state_id": state_a})
        equal(status, 200, "stored state → 200")
        recommendation_id = body.get("recommendation_id")
        check(isinstance(recommendation_id, int) and recommendation_id > 0, "recommendation_id returned", str(recommendation_id))

        iv_level = body.get("iv_fluid_level")
        vaso_level = body.get("vasopressor_level")
        check(iv_level in range(5), "iv_fluid_level is a valid level", str(iv_level))
        check(vaso_level in range(5), "vasopressor_level is a valid level", str(vaso_level))
        equal(body.get("action_label"), f"A{iv_level * 5 + vaso_level}", "action_label encodes the levels")

        values = body.get("action_values") or {}
        equal(len(values), 25, "action_values covers all 25 actions")
        equal(sorted(values, key=int), [str(i) for i in range(25)], "action_values keys are 0..24")

        best = max(values, key=lambda key: values[key])
        equal(best, str(iv_level * 5 + vaso_level), "recommended action is the arg-max Q-value")

        status, again = call(args.base_url, "POST", "/recommendations", {"state_id": state_a})
        equal(status, 200, "re-posting the same state → 200")
        equal(again.get("recommendation_id"), recommendation_id, "re-post is idempotent (same recommendation_id)")

        section("5. Twelve-hour history window")
        state_ids = []
        for hour in range(12):
            stamp = now - timedelta(hours=11 - hour)
            status, body = call(
                args.base_url, "POST", "/patient-states",
                {"patient_id": patient_b, **STATE_TEMPLATE, "timestamp": stamp.isoformat()},
            )
            check(status == 201, f"stored hour {hour + 1}/12", f"status={status}")
            state_ids.append(body.get("state_id"))

        status, body = call(args.base_url, "POST", "/recommendations", {"state_id": state_ids[-1]})
        equal(status, 200, "recommendation on a full 12-hour history → 200")
        equal(len(body.get("action_values") or {}), 25, "full-window response still has 25 Q-values")

        status, body = call(args.base_url, "POST", "/recommendations", {"state_id": state_ids[0]})
        equal(status, 200, "recommendation on a 1-hour history (padded window) → 200")
    finally:
        if not args.keep:
            cleanup()
        else:
            print("\n--keep set: test rows left in the database.")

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
