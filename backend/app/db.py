"""
CuraSense â€” PostgreSQL access helpers.

Single place that knows how to find ``DATABASE_URL`` and hand out connections.
Both the migration runner (``backend/db/migrate.py``) and the API use this module,
so credentials and connection options cannot drift apart.

"""

from __future__ import annotations

import ipaddress
import os
import select
import socket
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg2

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BACKEND_DIR / ".env"

DEFAULT_DATABASE_NAME = "curasense_db"
# Used for the CREATE DATABASE bootstrap; always present on a fresh cluster.
MAINTENANCE_DATABASE = "postgres"

_POSTGRES_SCHEMES = ("postgres", "postgresql")
_warned_foreign_url = False
_warned_ipv4 = False
_IPV4_CACHE: dict[tuple[str, int], tuple[float, str | None]] = {}
_IPV4_TTL_SECONDS = 300.0


def search_path() -> str:
    """Schema the API expects.

    Kept for diagnostics only. The value is applied with ``RESET search_path``
    after connecting (see :func:`_prepare`), never as a libpq startup option,
    because Neon's transaction pooler rejects ``search_path`` in ``options``.
    """
    return os.environ.get("CURASENSE_DB_SCHEMA", "public").strip() or "public"


def _prepare(conn):
    """Restore the default schema path on a possibly pooled connection.

    Neon's transaction pooler can hand a client a server connection that still
    carries a session-level ``SET search_path`` from an earlier client. A stale
    path makes every unqualified table name disappear, so reset it before the
    connection is used. ``RESET`` restores the server default (``"$user",
    public``), which is where the migrations create the schema.
    """
    with conn.cursor() as cur:
        cur.execute("RESET search_path")
    conn.commit()
    return conn


def url_scheme(url: str) -> str:
    """Scheme of a connection URL, or ``""`` for a keyword/value DSN."""
    if "://" not in url:
        return ""
    return url.split("://", 1)[0].strip().lower()


def is_postgres_url(url: str) -> bool:
    """True when ``url`` is something psycopg2 can actually connect with."""
    if not url:
        return False
    if url_scheme(url):
        return url_scheme(url) in _POSTGRES_SCHEMES
    # libpq keyword/value DSN, e.g. "host=db dbname=curasense_db".
    return "=" in url


def load_env(path: Path | None = None) -> None:
    """Minimal ``.env`` loader (no extra dependency).

    Values already present in the process environment win, so tests and CI can
    override ``DATABASE_URL`` without editing files. The one exception is a
    ``DATABASE_URL`` that is not a PostgreSQL DSN: this service only speaks
    PostgreSQL, so such a value (for example a leftover MongoDB URI in the OS
    environment) can only break every request. In that case ``.env`` wins and a
    one-time warning is printed.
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
        if not key:
            continue
        if key == "DATABASE_URL" and is_postgres_url(value):
            existing = os.environ.get(key, "").strip()
            if existing and not is_postgres_url(existing):
                global _warned_foreign_url
                if not _warned_foreign_url:
                    _warned_foreign_url = True
                    print(
                        "[db] Ignoring non-PostgreSQL DATABASE_URL from the "
                        f"environment (scheme: {url_scheme(existing) or 'none'}); "
                        f"using the PostgreSQL URL from {env_file}.",
                        file=sys.stderr,
                    )
                os.environ[key] = value
            else:
                os.environ.setdefault(key, value)
        else:
            os.environ.setdefault(key, value)


def database_url() -> str:
    """Return the configured ``DATABASE_URL``, or fail with a usable message."""
    load_env()
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not set.\n"
            f"Create {ENV_FILE} and fill in your PostgreSQL credentials."
        )
    if not is_postgres_url(url):
        raise RuntimeError(
            "DATABASE_URL must be a PostgreSQL connection URL "
            "(postgresql://user:password@host/dbname).\n"
            f"Got scheme: {url_scheme(url) or 'none'}.\n"
            f"Set it in {ENV_FILE} or in the environment."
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


def prefer_ipv4() -> bool:
    """Whether to resolve the database host and connect over IPv4.

    Managed PostgreSQL providers (Neon included) publish AAAA records before A
    records. On a machine whose IPv6 route is broken, libpq tries every IPv6
    address first and only then falls back to IPv4, which costs ~20 s of dead
    waiting per address on *every* new connection. Passing the IPv4 address as
    ``hostaddr`` â€” while keeping the hostname for TLS â€” removes that stall.

    Set ``CURASENSE_DB_IPV4=0`` on an IPv6-only network.
    """
    value = os.environ.get("CURASENSE_DB_IPV4", "1").strip().lower()
    return value not in ("0", "false", "off", "no")


def _ipv4_hostaddr(host: str, port: int) -> str | None:
    """First IPv4 address for ``host``, cached briefly so DNS changes still apply."""
    key = (host, port)
    now = time.monotonic()
    cached = _IPV4_CACHE.get(key)
    if cached is not None and now - cached[0] < _IPV4_TTL_SECONDS:
        return cached[1]

    resolved: str | None = None
    try:
        infos = socket.getaddrinfo(
            host, port, family=socket.AF_INET, type=socket.SOCK_STREAM
        )
    except OSError:
        infos = []
    for info in infos:
        candidate = info[4][0]
        try:
            if ipaddress.ip_address(candidate).version == 4:
                resolved = candidate
                break
        except ValueError:
            continue

    _IPV4_CACHE[key] = (now, resolved)
    return resolved


def _open(dsn: str):
    """One connection attempt, with an IPv4 ``hostaddr`` hint for URL DSNs."""
    global _warned_ipv4

    if not prefer_ipv4() or "://" not in dsn:
        return psycopg2.connect(dsn)

    parts = urlsplit(dsn)
    host = parts.hostname
    if not host or "hostaddr=" in (parts.query or ""):
        return psycopg2.connect(dsn)

    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass  # A DNS name: worth resolving ourselves.
    else:
        return psycopg2.connect(dsn)  # Already an IP literal.

    try:
        port = parts.port or 5432
    except ValueError:
        port = 5432

    addr = _ipv4_hostaddr(host, port)
    if not addr:
        return psycopg2.connect(dsn)

    if not _warned_ipv4:
        _warned_ipv4 = True
        print(
            f"[db] Connecting to {host} through IPv4 {addr} "
            "(skips IPv6 routes that would otherwise time out).",
            file=sys.stderr,
        )
    return psycopg2.connect(dsn, hostaddr=addr)


def _connect(dsn: str):
    """Open a connection, retrying a small number of transient failures.

    The managed PostgreSQL endpoint occasionally answers a fresh connection
    with ``Authentication timed out`` or ``SSL error: unexpected eof``. Those
    happen before the transaction starts, so retrying cannot duplicate a write.
    """
    attempts = 3
    for attempt in range(1, attempts + 1):
        try:
            return _open(dsn)
        except psycopg2.OperationalError:
            if attempt == attempts:
                raise
            time.sleep(0.4 * attempt)
    raise RuntimeError("unreachable")  # pragma: no cover


# ---------------------------------------------------------------------------
# Idle connection reuse
# ---------------------------------------------------------------------------
# Keyed by DSN so the migration runner and the API never mix connections.
# Limits are deliberately small: Neon's pooler multiplexes server connections,
# and serverless instances each keep only a handful of warm sockets.
_IDLE: dict[str, list[tuple[object, float]]] = {}
_IDLE_LOCK = threading.Lock()
_IDLE_TTL_SECONDS = float(os.environ.get("DB_POOL_IDLE_SECONDS", "30"))
_POOL_MAX = max(0, int(os.environ.get("DB_POOL_MAX", "4")))


def _socket_alive(conn) -> bool:
    """Non-blocking check that the server has not closed the connection.

    psycopg2 only notices a peer close on the next query. Peeking at the socket
    reports EOF before the connection is handed to a request, at no network
    cost.
    """
    if conn.closed:
        return False
    try:
        fd = conn.fileno()
    except (psycopg2.InterfaceError, OSError):
        return False
    if fd < 0:
        return False
    try:
        readable, _, _ = select.select([fd], [], [], 0)
    except (OSError, ValueError):
        return False
    if not readable:
        return True
    try:
        probe = socket.socket(fileno=os.dup(fd))
    except OSError:
        return False
    try:
        probe.setblocking(False)
        return probe.recv(1, socket.MSG_PEEK) != b""
    except BlockingIOError:
        return True
    except OSError:
        return False
    finally:
        probe.close()


def _checkout(dsn: str):
    """Return a parked live connection for ``dsn`` or open a fresh one."""
    now = time.monotonic()
    with _IDLE_LOCK:
        parked = _IDLE.get(dsn)
        while parked:
            conn, stamp = parked.pop()
            if now - stamp <= _IDLE_TTL_SECONDS and _socket_alive(conn):
                return conn
            try:
                conn.close()
            except Exception:
                pass
    return _prepare(_connect(dsn))


def _checkin(dsn: str, conn) -> None:
    """Park a connection for reuse, or close it when it cannot be reused."""
    try:
        if conn.closed:
            return
        if not conn.autocommit:
            conn.rollback()
        conn.autocommit = False
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        return

    if _POOL_MAX > 0:
        with _IDLE_LOCK:
            parked = _IDLE.setdefault(dsn, [])
            if len(parked) < _POOL_MAX:
                parked.append((conn, time.monotonic()))
                return
    conn.close()


@contextmanager
def get_connection(url: str | None = None, *, autocommit: bool = False):
    """Yield a connection; commit on success, roll back on error, then reuse it.

    The database is remote, so opening a TLS connection costs seconds while a
    request may open more than one. Finished connections are parked per DSN and
    handed to the next request. A parked connection is only reused while it is
    recent and its socket still reports open; anything else is closed and
    replaced, so a server-side idle timeout can never surface as a request
    error. Import-time connection handling is avoided on purpose: the API must
    start even when the database is briefly unavailable (``/health`` stays
    truthful).
    """
    dsn = url or database_url()
    conn = _checkout(dsn)
    reusable = True
    try:
        conn.autocommit = autocommit
        yield conn
        if not autocommit:
            conn.commit()
    except Exception as exc:
        # A broken socket must not go back into the pool; a business error
        # (validation, not-found) leaves the connection perfectly usable.
        reusable = not isinstance(
            exc, (psycopg2.OperationalError, psycopg2.InterfaceError)
        )
        try:
            if not conn.closed and not autocommit:
                conn.rollback()
        except Exception:
            reusable = False
        raise
    finally:
        if reusable:
            _checkin(dsn, conn)
        else:
            try:
                conn.close()
            except Exception:
                pass

