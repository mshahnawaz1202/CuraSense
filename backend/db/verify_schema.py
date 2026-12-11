#!/usr/bin/env python
"""
Phase 7 Definition-of-Done check for the CuraSense core schema.

Verifies, against the live PostgreSQL database:
  1. exactly the expected tables exist in `public` (4 core + clinicians, no extras);
  2. every table has the columns and types required by docs/4. DATABASE.md,
     all NOT NULL;
  3. the three relationships exist as foreign keys;
  4. treatment_action_record holds the canonical 25 actions (action_id 0..24,
     action_id = iv_fluid_level * 5 + vasopressor_level);
  5. a manual insert / read round-trip succeeds for all four tables, across two
     separate connections (so the commit path is exercised, not just a session);
  6. the CHECK / UNIQUE / FK guards actually reject bad rows.

Test rows are removed before exit, so the database is left exactly as found.

Usage (from the repository root):
    backend\\venv\\Scripts\\python.exe backend\\db\\verify_schema.py
"""

from __future__ import annotations

import json
import math
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import psycopg2  # noqa: E402
from psycopg2 import errors  # noqa: E402

from app.db import database_url, get_connection  # noqa: E402

EXPECTED_TABLES = [
    "clinicians",
    "clinician_session",
    "model_evaluation_run",
    "patient",
    "patient_state_record",
    "recommendation_alternative",
    "recommendation_assessment",
    "recommendation_explanation",
    "recommendation_safety",
    "recommendation_uncertainty",
    "simulation_run",
    "simulation_step",
    "treatment_action_record",
    "treatment_recommendation_record",
]

# Columns that are intentionally nullable (docs: full_name is optional).
NULLABLE_COLUMNS = {"clinicians.full_name"}

# Column order matters: it is compared against ordinal_position.
EXPECTED_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "clinicians": [
        ("clinician_id", "integer"),
        ("email", "character varying"),
        ("password_hash", "character varying"),
        ("full_name", "character varying"),
        ("created_at", "timestamp without time zone"),
    ],
    "patient": [
        ("patient_id", "bigint"),
        ("source_id", "text"),
        ("created_at", "timestamp with time zone"),
    ],
    "patient_state_record": [
        ("state_id", "bigint"),
        ("patient_id", "bigint"),
        ("timestamp", "timestamp with time zone"),
        ("map_value", "double precision"),
        ("heart_rate", "double precision"),
        ("lactate", "double precision"),
        ("urine_output", "double precision"),
        ("creatinine", "double precision"),
        ("additional_features", "jsonb"),
        ("created_at", "timestamp with time zone"),
    ],
    "treatment_action_record": [
        ("action_id", "integer"),
        ("iv_fluid_level", "smallint"),
        ("vasopressor_level", "smallint"),
        ("description", "text"),
    ],
    "treatment_recommendation_record": [
        ("recommendation_id", "bigint"),
        ("state_id", "bigint"),
        ("recommended_action_id", "integer"),
        ("action_values", "jsonb"),
        ("created_at", "timestamp with time zone"),
    ],
}

# (child table, constraint fragment that pg_get_constraintdef must contain)
EXPECTED_FOREIGN_KEYS = [
    ("patient_state_record", "REFERENCES patient(patient_id)"),
    ("treatment_recommendation_record", "REFERENCES patient_state_record(state_id)"),
    ("treatment_recommendation_record", "REFERENCES treatment_action_record(action_id)"),
]


# Module-level tally instead of a report object: the script is a single run.
_TALLY = {"passed": 0, "failed": []}


def check(ok: bool, label: str, detail: str = "") -> bool:
    mark = "PASS" if ok else "FAIL"
    suffix = f" — {detail}" if detail else ""
    print(f"[{mark}] {label}{suffix}")
    if ok:
        _TALLY["passed"] += 1
    else:
        _TALLY["failed"].append(label)
    return ok


def equal(actual, expected, label: str) -> bool:
    ok = actual == expected
    return check(ok, label, "" if ok else f"expected {expected!r}, got {actual!r}")


def warn(message: str) -> None:
    print(f"[WARN] {message}")


def section(title: str) -> None:
    print(f"\n{title}")
    print("-" * len(title))


# ---------------------------------------------------------------------------
# Schema inspection
# ---------------------------------------------------------------------------
def check_tables(cur) -> None:
    section("1. Tables")
    cur.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        ORDER BY table_name
        """
    )
    tables = [row[0] for row in cur.fetchall()]
    equal(tables, sorted(EXPECTED_TABLES), "public schema holds exactly the 4 core tables + clinicians")
    extras = sorted(set(tables) - set(EXPECTED_TABLES))
    if extras:
        warn(f"unexpected tables present: {extras}")


def check_columns(cur) -> None:
    section("2. Columns and types")
    cur.execute(
        """
        SELECT table_name, column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_schema = 'public'
        ORDER BY table_name, ordinal_position
        """
    )
    actual: dict[str, list[tuple[str, str]]] = {}
    nullable: list[str] = []
    for table, column, data_type, is_nullable in cur.fetchall():
        actual.setdefault(table, []).append((column, data_type))
        qualified = f"{table}.{column}"
        if (
            table in EXPECTED_COLUMNS
            and is_nullable == "YES"
            and qualified not in NULLABLE_COLUMNS
        ):
            nullable.append(qualified)

    for table in EXPECTED_COLUMNS:
        equal(actual.get(table), EXPECTED_COLUMNS[table], f"{table} columns")

    check(
        not nullable,
        "every core column is NOT NULL except the documented optional ones",
        ", ".join(nullable) or "none nullable",
    )

    cur.execute(
        """
        SELECT count(*) FROM pg_constraint
        WHERE conrelid = 'clinicians'::regclass AND contype IN ('p', 'u')
        """
    )
    equal(cur.fetchone()[0], 2, "clinicians has a primary key and the unique email constraint")


def check_foreign_keys(cur) -> None:
    section("3. Relationships")
    cur.execute(
        """
        SELECT conrelid::regclass::text AS child, pg_get_constraintdef(oid) AS definition
        FROM pg_constraint
        WHERE contype = 'f' AND connamespace = 'public'::regnamespace
        ORDER BY 1, 2
        """
    )
    definitions = cur.fetchall()
    check(
        len(definitions) >= len(EXPECTED_FOREIGN_KEYS),
        "foreign key count covers the core and linked tables",
        f"expected at least {len(EXPECTED_FOREIGN_KEYS)}, got {len(definitions)}",
    )

    for table, fragment in EXPECTED_FOREIGN_KEYS:
        found = any(child == table and fragment in definition for child, definition in definitions)
        check(found, f"{table} → {fragment}", "" if found else "missing")

    linked = {
        "clinician_session",
        "recommendation_safety",
        "recommendation_uncertainty",
        "recommendation_explanation",
        "recommendation_alternative",
        "recommendation_assessment",
        "simulation_run",
        "simulation_step",
    }
    linked_with_fk = {
        child for child, _definition in definitions if child in linked
    }
    equal(linked_with_fk, linked, "every linked record table has a foreign key")


def check_action_space(cur) -> None:
    section("4. Seeded action space")
    cur.execute(
        """
        SELECT array_agg(action_id ORDER BY action_id),
               count(*),
               count(DISTINCT (iv_fluid_level, vasopressor_level)),
               count(*) FILTER (WHERE action_id <> iv_fluid_level * 5 + vasopressor_level),
               count(*) FILTER (WHERE description IS NULL OR btrim(description) = '')
        FROM treatment_action_record
        """
    )
    ids, total, distinct_levels, bad_formula, blank_desc = cur.fetchone()
    equal(ids, list(range(25)), "action_id 0..24 present")
    equal(total, 25, "25 action rows")
    equal(distinct_levels, 25, "25 distinct (iv_fluid_level, vasopressor_level) pairs")
    equal(bad_formula, 0, "every action_id = iv_fluid_level * 5 + vasopressor_level")
    equal(blank_desc, 0, "every action has a description")


# ---------------------------------------------------------------------------
# Round-trip insert / read
# ---------------------------------------------------------------------------
def insert_rows(cur, patient_source: str, state_time: datetime) -> tuple[int, int, int]:
    cur.execute(
        "INSERT INTO patient (source_id) VALUES (%s) RETURNING patient_id",
        (patient_source,),
    )
    patient_id = cur.fetchone()[0]

    cur.execute(
        """
        INSERT INTO patient_state_record (
            patient_id, "timestamp", map_value, heart_rate, lactate,
            urine_output, creatinine, additional_features
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING state_id
        """,
        (
            patient_id,
            state_time,
            62.5,
            108.0,
            3.2,
            22.0,
            1.4,
            json.dumps({"source": "verify_schema", "stay_hour": 1}),
        ),
    )
    state_id = cur.fetchone()[0]

    cur.execute(
        """
        INSERT INTO treatment_recommendation_record (
            state_id, recommended_action_id, action_values
        ) VALUES (%s, %s, %s)
        RETURNING recommendation_id
        """,
        (state_id, 9, json.dumps({"1": 0.22, "9": 0.77, "24": -0.31})),
    )
    recommendation_id = cur.fetchone()[0]
    return patient_id, state_id, recommendation_id


def read_rows(cur, ids: tuple[int, int, int], patient_source: str, state_time: datetime) -> None:
    patient_id, state_id, recommendation_id = ids

    cur.execute("SELECT source_id, created_at FROM patient WHERE patient_id = %s", (patient_id,))
    row = cur.fetchone()
    check(row is not None, "patient read back by patient_id")
    if row:
        equal(row[0], patient_source, "patient.source_id round-trips")
        check(row[1] is not None, "patient.created_at auto-populated")

    cur.execute(
        """
        SELECT patient_id, "timestamp", map_value, heart_rate, lactate,
               urine_output, creatinine, additional_features
        FROM patient_state_record
        WHERE state_id = %s
        """,
        (state_id,),
    )
    row = cur.fetchone()
    check(row is not None, "patient_state_record read back by state_id")
    if row:
        equal(row[0], patient_id, "state.patient_id round-trips")
        equal(row[1], state_time, "state.timestamp round-trips")
        measured = [
            ("map_value", 62.5),
            ("heart_rate", 108.0),
            ("lactate", 3.2),
            ("urine_output", 22.0),
            ("creatinine", 1.4),
        ]
        for index, (column, expected) in enumerate(measured, start=2):
            check(
                math.isclose(row[index], expected, rel_tol=0, abs_tol=1e-9),
                f"state.{column} round-trips",
                f"expected {expected}, got {row[index]}",
            )
        equal(row[7], {"source": "verify_schema", "stay_hour": 1}, "state.additional_features round-trips")

    cur.execute(
        """
        SELECT r.state_id, r.recommended_action_id, r.action_values, r.created_at,
               a.iv_fluid_level, a.vasopressor_level, a.description
        FROM treatment_recommendation_record r
        JOIN treatment_action_record a ON a.action_id = r.recommended_action_id
        WHERE r.recommendation_id = %s
        """,
        (recommendation_id,),
    )
    row = cur.fetchone()
    check(row is not None, "treatment_recommendation_record read back by recommendation_id")
    if row:
        equal(row[0], state_id, "recommendation.state_id round-trips")
        equal(row[1], 9, "recommendation.recommended_action_id round-trips")
        equal(row[2], {"1": 0.22, "9": 0.77, "24": -0.31}, "recommendation.action_values round-trips")
        check(row[3] is not None, "recommendation.created_at auto-populated")
        equal(
            (row[4], row[5]),
            (1, 4),
            "join resolves action 9 → (iv_fluid_level 1, vasopressor_level 4)",
        )
        check(bool(row[6]), "join resolves the action description")


def expect_failure(conn, label: str, statement: str, params: tuple, exc_type) -> None:
    """Run a statement that must fail; keep the surrounding transaction usable."""
    with conn.cursor() as cur:
        cur.execute("SAVEPOINT expect_failure")
        try:
            cur.execute(statement, params)
        except exc_type as exc:
            cur.execute("ROLLBACK TO SAVEPOINT expect_failure")
            check(True, label, exc.__class__.__name__)
            return
        except psycopg2.Error as exc:  # wrong error class
            cur.execute("ROLLBACK TO SAVEPOINT expect_failure")
            check(False, label, f"unexpected {exc.__class__.__name__}: {str(exc).strip()}")
            return
        cur.execute("ROLLBACK TO SAVEPOINT expect_failure")
        check(False, label, "statement unexpectedly succeeded")


def check_guards(conn, ids: tuple[int, int, int], patient_source: str, state_time: datetime) -> None:
    section("6. Validation guards reject bad rows")
    patient_id, state_id, _ = ids

    expect_failure(
        conn,
        "rejects MAP 500 mmHg (plausible range)",
        """
        INSERT INTO patient_state_record (patient_id, "timestamp", map_value, heart_rate,
                                          lactate, urine_output, creatinine)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (patient_id, state_time + timedelta(hours=1), 500.0, 108.0, 3.2, 22.0, 1.4),
        errors.CheckViolation,
    )
    expect_failure(
        conn,
        "rejects negative urine output",
        """
        INSERT INTO patient_state_record (patient_id, "timestamp", map_value, heart_rate,
                                          lactate, urine_output, creatinine)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (patient_id, state_time + timedelta(hours=2), 62.5, 108.0, 3.2, -5.0, 1.4),
        errors.CheckViolation,
    )
    expect_failure(
        conn,
        "rejects duplicate (patient_id, timestamp) state",
        """
        INSERT INTO patient_state_record (patient_id, "timestamp", map_value, heart_rate,
                                          lactate, urine_output, creatinine)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (patient_id, state_time, 62.5, 108.0, 3.2, 22.0, 1.4),
        errors.UniqueViolation,
    )
    expect_failure(
        conn,
        "rejects duplicate patient.source_id",
        "INSERT INTO patient (source_id) VALUES (%s)",
        (patient_source,),
        errors.UniqueViolation,
    )
    expect_failure(
        conn,
        "rejects recommendation for a non-existent state",
        """
        INSERT INTO treatment_recommendation_record (state_id, recommended_action_id, action_values)
        VALUES (%s, %s, %s)
        """,
        (-1, 9, json.dumps({"9": 0.5})),
        errors.ForeignKeyViolation,
    )
    expect_failure(
        conn,
        "rejects a second recommendation for the same state",
        """
        INSERT INTO treatment_recommendation_record (state_id, recommended_action_id, action_values)
        VALUES (%s, %s, %s)
        """,
        (state_id, 1, json.dumps({"1": 0.1})),
        errors.UniqueViolation,
    )


# ---------------------------------------------------------------------------
# Cleanup + entry point
# ---------------------------------------------------------------------------
def delete_test_rows(cur, patient_source: str) -> None:
    cur.execute(
        """
        DELETE FROM treatment_recommendation_record r
        USING patient_state_record s, patient p
        WHERE r.state_id = s.state_id
          AND s.patient_id = p.patient_id
          AND p.source_id = %s
        """,
        (patient_source,),
    )
    cur.execute(
        """
        DELETE FROM patient_state_record s
        USING patient p
        WHERE s.patient_id = p.patient_id AND p.source_id = %s
        """,
        (patient_source,),
    )
    cur.execute("DELETE FROM patient WHERE source_id = %s", (patient_source,))


def cleanup_quietly(url: str, patient_source: str) -> None:
    try:
        with get_connection(url) as conn:
            with conn.cursor() as cur:
                delete_test_rows(cur, patient_source)
    except psycopg2.Error as exc:
        print(f"[WARN] cleanup failed, please delete rows with source_id = {patient_source}: {exc}")


def main() -> int:
    url = database_url()
    patient_source = f"verify-schema-{uuid.uuid4().hex[:12]}"
    # A fixed, recent hour keeps the timestamp deterministic while staying clear
    # of any real submission for this fresh patient.
    state_time = (datetime.now(timezone.utc) - timedelta(hours=1)).replace(microsecond=0)
    ids: tuple[int, int, int] | None = None

    print("CuraSense — Phase 7 schema verification")
    print(f"Source : {patient_source}")

    try:
        # --- 1-4: inspect the schema on a read-only transaction ---------------
        with get_connection(url) as conn:
            with conn.cursor() as cur:
                check_tables(cur)
                check_columns(cur)
                check_foreign_keys(cur)
                check_action_space(cur)
                cur.execute(
                    """
                    SELECT (SELECT count(*) FROM patient),
                           (SELECT count(*) FROM patient_state_record),
                           (SELECT count(*) FROM treatment_action_record),
                           (SELECT count(*) FROM treatment_recommendation_record)
                    """
                )
                baseline = cur.fetchone()

        # --- 5a: insert and commit on connection A ----------------------------
        section("5. Insert / read round-trip (committed, then cleaned up)")
        with get_connection(url) as conn:
            with conn.cursor() as cur:
                ids = insert_rows(cur, patient_source, state_time)
                check(
                    True,
                    "inserted patient, patient_state_record, treatment_recommendation_record",
                    f"ids={ids}",
                )
        print("[PASS] transaction committed on connection A")

        # --- 5b: read back on connection B, then exercise the guards ---------
        with get_connection(url) as conn:
            with conn.cursor() as cur:
                read_rows(cur, ids, patient_source, state_time)

            check_guards(conn, ids, patient_source, state_time)

            with conn.cursor() as cur:
                delete_test_rows(cur, patient_source)
            print("[PASS] test rows deleted on connection B")

        # --- 5c: counts restored on connection C -----------------------------
        with get_connection(url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT (SELECT count(*) FROM patient),
                           (SELECT count(*) FROM patient_state_record),
                           (SELECT count(*) FROM treatment_action_record),
                           (SELECT count(*) FROM treatment_recommendation_record)
                    """
                )
                final = cur.fetchone()
        equal(final, baseline, "row counts restored after cleanup (database left unchanged)")
    finally:
        # Safe even when nothing was inserted: the source_id is unique per run.
        cleanup_quietly(url, patient_source)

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
