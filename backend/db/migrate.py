#!/usr/bin/env python
"""
Apply the CuraSense SQL migrations, in filename order.

Design notes
------------
* No migration framework and no ``schema_migrations`` table: the 40% milestone
  allows exactly four tables, so migrations are written to be idempotent
  (``CREATE TABLE IF NOT EXISTS``, ``ON CONFLICT DO NOTHING``) and re-applied on
  every run instead of being recorded.
* The target database is created automatically when it is missing and the role
  has CREATEDB. Otherwise the script explains how to create it manually.
* Each file runs in its own transaction, so a failing migration names the file
  and leaves earlier files applied.

Usage (from the repository root):
    backend\\venv\\Scripts\\python.exe backend\\db\\migrate.py
    backend\\venv\\Scripts\\python.exe backend\\db\\migrate.py --list
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from urllib.parse import urlsplit

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import psycopg2  # noqa: E402  (import after sys.path setup)
from psycopg2 import sql  # noqa: E402

from app.db import database_name, database_url, get_connection, maintenance_url  # noqa: E402

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
EXPECTED_TABLES = {
    "patient",
    "patient_state_record",
    "treatment_action_record",
    "treatment_recommendation_record",
    "clinicians",
    # 100% milestone linked records (migration 009).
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


def discover_migrations() -> list[Path]:
    if not MIGRATIONS_DIR.is_dir():
        raise SystemExit(f"ERROR: migrations directory not found: {MIGRATIONS_DIR}")
    files = sorted(p for p in MIGRATIONS_DIR.glob("*.sql") if p.is_file())
    if not files:
        raise SystemExit(f"ERROR: no .sql migrations in {MIGRATIONS_DIR}")
    return files


def target_label(url: str) -> str:
    """Host/port/database only — never echo the password."""
    parts = urlsplit(url)
    host = parts.hostname or "localhost"
    port = f":{parts.port}" if parts.port else ""
    return f"{host}{port}/{database_name(url)}"


def ensure_database(url: str) -> bool:
    """Create the target database if it does not exist. Returns True if created."""
    name = database_name(url)
    try:
        conn = psycopg2.connect(url)
        conn.close()
        return False
    except psycopg2.OperationalError as exc:
        # 3D000 = invalid_catalog_name (database does not exist).
        missing = getattr(exc, "pgcode", None) == "3D000" or "does not exist" in str(exc)
        if not missing:
            raise

    try:
        with get_connection(maintenance_url(url), autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    except psycopg2.Error as exc:
        raise SystemExit(
            f"ERROR: database '{name}' does not exist and could not be created ({exc}).\n"
            f"Create it manually, e.g.: createdb -U <user> {name}"
        ) from exc
    return True


def table_names(url: str) -> list[str]:
    with get_connection(url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                ORDER BY table_name
                """
            )
            return [row[0] for row in cur.fetchall()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply CuraSense SQL migrations in order.")
    parser.add_argument("--list", action="store_true", help="List migration files and exit.")
    args = parser.parse_args(argv)

    files = discover_migrations()
    if args.list:
        for path in files:
            print(path.name)
        return 0

    url = database_url()
    print("CuraSense — core schema migrations (Phase 7)")
    print(f"Target : {target_label(url)}")
    print(f"Files  : {len(files)}")

    created = ensure_database(url)
    if created:
        print(f"Created: database '{database_name(url)}'")

    for path in files:
        script = path.read_text(encoding="utf-8")
        try:
            # One transaction per file: a failure aborts only this migration.
            with get_connection(url) as conn:
                with conn.cursor() as cur:
                    cur.execute(script)
        except psycopg2.Error as exc:
            raise SystemExit(
                f"\nERROR: migration {path.name} failed ({exc.__class__.__name__}).\n"
                f"{str(exc).strip()}\n"
                "Fix the SQL and re-run; earlier files are already applied and are safe "
                "to re-apply."
            ) from exc
        print(f"Applied: {path.name}")

    tables = table_names(url)
    missing = EXPECTED_TABLES - set(tables)
    extra = set(tables) - EXPECTED_TABLES
    print(f"Tables : {', '.join(tables) if tables else '(none)'} ({len(tables)})")
    if missing:
        raise SystemExit(f"ERROR: expected tables missing after migration: {sorted(missing)}")
    if extra:
        print(f"WARNING: unexpected tables present: {sorted(extra)}")

    print("OK — core schema is up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
