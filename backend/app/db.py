"""
CuraSense — PostgreSQL access helpers.

Single place that knows how to find ``DATABASE_URL`` and hand out connections.
Both the migration runner (``backend/db/migrate.py``) and the API use this module,
so credentials and connection options cannot drift apart.

"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg2

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BACKEND_DIR / ".env"

DEFAULT_DATABASE_NAME = "curasense_db"
# Used for the CREATE DATABASE bootstrap; always present on a fresh cluster.
MAINTENANCE_DATABASE = "postgres"


def load_env(path: Path | None = None) -> None:
    """Minimal ``.env`` loader (no extra dependency).

    Values already present in the process environment win, so tests and CI can
    override ``DATABASE_URL`` without editing files.
    """
    env_file = Path(path) if path is not None else ENV_FILE
    if not env_file.is_file():
        return

    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


def database_url() -> str:
    """Return the configured ``DATABASE_URL``, or fail with a usable message."""
    load_env()
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set.\n"
            f"Create {ENV_FILE} from backend/.env.example and fill in your "
            "PostgreSQL credentials."
        )
    return url


def database_name(url: str | None = None) -> str:
    """Database name from a connection URL (the part after the slash)."""
    path = urlsplit(url or database_url()).path
    return path.lstrip("/") or DEFAULT_DATABASE_NAME


def maintenance_url(url: str | None = None) -> str:
    """Same server/credentials, connected to the ``postgres`` maintenance DB."""
    parts = urlsplit(url or database_url())
    return urlunsplit((parts.scheme, parts.netloc, f"/{MAINTENANCE_DATABASE}", parts.query, parts.fragment))


@contextmanager
def get_connection(url: str | None = None, *, autocommit: bool = False):
    """Yield a connection; commit on success, roll back on error, always close.

    Import-time connection handling is avoided on purpose: the API must start
    even when the database is briefly unavailable (``/health`` stays truthful).
    """
    conn = psycopg2.connect(url or database_url())
    conn.autocommit = autocommit
    try:
        yield conn
        if not autocommit:
            conn.commit()
    except Exception:
        if not autocommit:
            conn.rollback()
        raise
    finally:
        conn.close()
