#!/usr/bin/env python
"""Disposable migration test for the 100% milestone schema.

The production database is not modified. A throwaway PostgreSQL schema is
created inside the configured database, the migrations are replayed there, and
the schema is dropped at the end.

Checks
  1. fresh install: apply every migration, then inspect tables, the seeded
     action space and the new linked tables;
  2. upgrade path: apply 001-008, insert a legacy recommendation, then apply
     009 and confirm the legacy row survived with ``assessment_status='legacy'``
     and null model fields;
  3. idempotency: re-apply every migration and confirm row counts and the
     legacy row are unchanged;
  4. failure handling: a duplicate (patient_id, timestamp) is still rejected.

Usage (from the repository root):
    backend\\venv\\Scripts\\python.exe backend\\checks\\verify_migrations.py
"""

from __future__ import annotations

import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import psycopg2  # noqa: E402
from psycopg2 import errors, sql  # noqa: E402

from app.db import database_url, get_connection  # noqa: E402

MIGRATIONS = Path(__file__).resolve().parents[1] / "db" / "migrations"

EXPECTED_TABLES = {
    "patient",
    "patient_state_record",
    "treatment_action_record",
    "treatment_recommendation_record",
    "clinicians",
    "clinician_session",
    "recommendation_safety",
    "recommendation_uncertainty",
    "recommendation_explanation",
    "recommendation_alternative",
    "recommendation_assessment",
    "simulation_run",
    "simulation_step",
    "model_evaluation_run",
}

TALLY = {"passed": 0, "failed": []}


def check(ok: bool, label: str, detail: str = "") -> bool:
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {label}" + (f" - {detail}" if detail else ""))
    if ok:
        TALLY["passed"] += 1
    else:
        TALLY["failed"].append(label)
    return ok


def files() -> list[Path]:
    return sorted(MIGRATIONS.glob("*.sql"))


def apply_files(conn, selected: list[Path]) -> None:
    with conn.cursor() as cur:
        for path in selected:
            cur.execute(path.read_text(encoding="utf-8"))
            print(f"  applied {path.name}")


def tables(cur) -> set[str]:
    cur.execute(
        """
        SELECT table_name FROM information_schema.tables
        WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'
        """
    )
    return {row[0] for row in cur.fetchall()}


def main() -> int:
    url = database_url()
    schema = f"curasense_migtest_{uuid.uuid4().hex[:10]}"
    print(f"Disposable schema: {schema}")

    admin = psycopg2.connect(url)
    admin.autocommit = True
    try:
        with admin.cursor() as cur:
            cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    finally:
        admin.close()

    def connect():
        conn = psycopg2.connect(url)
        with conn.cursor() as cur:
            # SET LOCAL is transaction-scoped, so nothing can leak into the
            # transaction pooler for the next client.
            cur.execute(
                sql.SQL("SET LOCAL search_path TO {}").format(
                    sql.Identifier(schema)
                )
            )
        return conn

    try:
        all_files = files()
        print("\n1. Fresh install")
        with connect() as conn:
            apply_files(conn, all_files)
            with conn.cursor() as cur:
                actual = tables(cur)
                check(
                    actual == EXPECTED_TABLES,
                    "fresh install creates exactly the expected tables",
                    f"missing={sorted(EXPECTED_TABLES - actual)} extra={sorted(actual - EXPECTED_TABLES)}",
                )
                cur.execute("SELECT count(*), min(action_id), max(action_id) FROM treatment_action_record")
                total, low, high = cur.fetchone()
                check(
                    (total, low, high) == (25, 0, 24),
                    "action space seeded with action_id 0..24",
                    f"count={total}, range={low}..{high}",
                )
                cur.execute(
                    """
                    SELECT count(*) FROM information_schema.columns
                    WHERE table_schema = current_schema()
                      AND table_name = 'treatment_recommendation_record'
                      AND column_name IN ('model_version', 'candidate_action_id',
                                          'selection_reason', 'assessment_status')
                    """
                )
                check(
                    cur.fetchone()[0] == 4,
                    "recommendation record has the assessment columns",
                )
                cur.execute(
                    "SELECT count(*) FROM clinician_session"
                )
                check(cur.fetchone()[0] == 0, "clinician_session starts empty")

        print("\n2. Upgrade path (001-008, legacy row, then 009)")
        with connect() as conn:
            apply_files(conn, [p for p in all_files if p.name < "009"])
            state_time = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=2)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO clinicians (email, password_hash, full_name)
                    VALUES (%s, %s, %s) RETURNING clinician_id
                    """,
                    (
                        f"legacy-{uuid.uuid4().hex[:8]}@example.test",
                        "not-a-real-hash",
                        "Legacy Tester",
                    ),
                )
                clinician_id = cur.fetchone()[0]
                cur.execute(
                    "INSERT INTO patient (source_id, clinician_id) VALUES (%s, %s) RETURNING patient_id",
                    (f"legacy-{uuid.uuid4().hex[:8]}", clinician_id),
                )
                patient_id = cur.fetchone()[0]
                cur.execute(
                    """
                    INSERT INTO patient_state_record
                        (patient_id, "timestamp", map_value, heart_rate, lactate,
                         urine_output, creatinine)
                    VALUES (%s, %s, 70, 90, 2.0, 40, 1.1)
                    RETURNING state_id
                    """,
                    (patient_id, state_time),
                )
                state_id = cur.fetchone()[0]
                cur.execute(
                    """
                    INSERT INTO treatment_recommendation_record
                        (state_id, recommended_action_id, action_values)
                    VALUES (%s, 5, '{"5": 1.0}')
                    RETURNING recommendation_id
                    """,
                    (state_id,),
                )
                legacy_id = cur.fetchone()[0]

            apply_files(conn, [p for p in all_files if p.name >= "009"])
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT assessment_status, model_version, candidate_action_id
                    FROM treatment_recommendation_record
                    WHERE recommendation_id = %s
                    """,
                    (legacy_id,),
                )
                status, version, candidate = cur.fetchone()
                check(
                    status == "legacy" and version is None and candidate is None,
                    "legacy recommendation preserved and marked legacy",
                    f"status={status}, model_version={version}, candidate={candidate}",
                )
                cur.execute(
                    "SELECT count(*) FROM recommendation_safety WHERE recommendation_id = %s",
                    (legacy_id,),
                )
                check(
                    cur.fetchone()[0] == 0,
                    "no assessment rows invented for the legacy recommendation",
                )
                cur.execute(
                    "SELECT observed_features FROM patient_state_record WHERE state_id = %s",
                    (state_id,),
                )
                check(
                    cur.fetchone()[0] == {},
                    "legacy state keeps an empty observed-feature map",
                )

            print("\n3. Idempotency")
            apply_files(conn, all_files)
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM treatment_action_record")
                action_count = cur.fetchone()[0]
                cur.execute("SELECT count(*) FROM treatment_recommendation_record")
                recommendation_count = cur.fetchone()[0]
                cur.execute(
                    "SELECT assessment_status FROM treatment_recommendation_record WHERE recommendation_id = %s",
                    (legacy_id,),
                )
                still_legacy = cur.fetchone()[0]
                check(action_count == 25, "re-apply keeps 25 actions")
                check(recommendation_count == 1, "re-apply keeps the legacy recommendation")
                check(still_legacy == "legacy", "re-apply does not back-fill legacy rows")

            print("\n4. Guards still reject bad rows")
            with conn.cursor() as cur:
                cur.execute("SAVEPOINT dup")
                try:
                    cur.execute(
                        """
                        INSERT INTO patient_state_record
                            (patient_id, "timestamp", map_value, heart_rate, lactate,
                             urine_output, creatinine)
                        VALUES (%s, %s, 70, 90, 2.0, 40, 1.1)
                        """,
                        (patient_id, state_time),
                    )
                except errors.UniqueViolation:
                    cur.execute("ROLLBACK TO SAVEPOINT dup")
                    check(True, "duplicate (patient_id, timestamp) rejected")
                else:
                    cur.execute("ROLLBACK TO SAVEPOINT dup")
                    check(False, "duplicate (patient_id, timestamp) rejected")
    finally:
        cleanup = psycopg2.connect(url)
        cleanup.autocommit = True
        try:
            with cleanup.cursor() as cur:
                cur.execute(
                    sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(
                        sql.Identifier(schema)
                    )
                )
            print(f"\nDropped disposable schema {schema}")
        finally:
            cleanup.close()

    print("\n" + "=" * 64)
    if TALLY["failed"]:
        print(f"RESULT: FAIL - {len(TALLY['failed'])} failed, {TALLY['passed']} passed")
        for label in TALLY["failed"]:
            print(f"  - {label}")
        return 1
    print(f"RESULT: PASS - {TALLY['passed']} checks passed, 0 failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
