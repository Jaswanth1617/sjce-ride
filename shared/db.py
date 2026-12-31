"""Database adapter supporting Supabase PostgreSQL (via psycopg v3) and SQLite fallback.

When DATABASE_URL or SUPABASE_DB_URL is set in the environment (or .env), all
operations run inside a PostgreSQL transaction. Otherwise, the original local
SQLite behavior is preserved unchanged.
"""

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env", override=False)
except ImportError:
    pass

try:
    import psycopg
except ImportError:
    psycopg = None

INTEGRITY_ERRORS = (
    (sqlite3.IntegrityError, psycopg.IntegrityError)
    if psycopg is not None
    else (sqlite3.IntegrityError,)
)

DATABASE_ERRORS = (
    (sqlite3.Error, psycopg.Error) if psycopg else (sqlite3.Error, RuntimeError)
)

# Constant advisory lock key used only during PostgreSQL schema initialization.
INIT_LOCK_KEY = 4_920_184_731


def provisioned_production():
    """Only the public Vercel deployment may use the restricted production role."""
    return os.getenv("VERCEL_ENV") == "production" and bool(os.getenv("RIDE_PRODUCTION_DB_URL"))


def database_url():
    """Return the configured PostgreSQL connection URL, or None for SQLite mode."""
    if os.getenv("VERCEL_ENV") == "preview":
        # The college URL must never be used in a preview, even if inherited.
        ref = os.getenv("VERCEL_GIT_COMMIT_REF")
        if ref and ref != "integeration":
            return None
        return os.environ.get("RIDE_INTEGERATION_DB_URL") or None
    if provisioned_production():
        return os.environ["RIDE_PRODUCTION_DB_URL"]
    return os.environ.get("DATABASE_URL") or os.environ.get("SUPABASE_DB_URL") or None


def is_postgres():
    """Return True when the app is configured to use PostgreSQL."""
    return bool(database_url())


def translate_placeholders(sql):
    """Convert SQLite '?' parameter placeholders to PostgreSQL '%s' outside quotes."""
    out = []
    in_single = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_single and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_single = not in_single
        elif ch == "?" and not in_single:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def split_statements(script):
    """Split a SQL script into individual statements outside single-quoted strings and comments."""
    statements = []
    buf = []
    in_single = False
    in_line_comment = False
    i = 0
    n = len(script)
    while i < n:
        ch = script[i]
        nxt = script[i + 1] if i + 1 < n else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
                buf.append(ch)
            i += 1
            continue
        if not in_single and ch == "-" and nxt == "-":
            in_line_comment = True
            i += 2
            continue
        if ch == "'":
            buf.append(ch)
            if in_single and nxt == "'":
                buf.append("'")
                i += 2
                continue
            in_single = not in_single
        elif ch == ";" and not in_single:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


class PgRow:
    """sqlite3.Row-compatible row supporting key lookup, index lookup, iteration, and dict()."""

    __slots__ = ("_columns", "_values", "_index")

    def __init__(self, columns, values):
        self._columns = columns
        self._values = values
        self._index = {col: idx for idx, col in enumerate(columns)}

    def keys(self):
        return list(self._columns)

    def __getitem__(self, key):
        if isinstance(key, str):
            return self._values[self._index[key]]
        return self._values[key]

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def __repr__(self):
        return repr(dict(zip(self._columns, self._values)))


class PgResult:
    """Minimal sqlite3.Cursor-compatible result wrapper for PostgreSQL queries."""

    def __init__(self, cursor, lastrowid=None):
        self._cursor = cursor
        self._columns = (
            tuple(col.name for col in cursor.description)
            if cursor.description is not None
            else None
        )
        self.rowcount = cursor.rowcount
        self.lastrowid = lastrowid

    def _wrap(self, row):
        if row is None:
            return None
        return PgRow(self._columns, row)

    def fetchone(self):
        if self._columns is None:
            return None
        return self._wrap(self._cursor.fetchone())

    def fetchall(self):
        if self._columns is None:
            return []
        return [self._wrap(r) for r in self._cursor.fetchall()]

    def __iter__(self):
        if self._columns is None:
            return iter(())
        return (self._wrap(r) for r in self._cursor.fetchall())


class PgConnection:
    """Minimal sqlite3.Connection-compatible wrapper around a psycopg v3 connection."""

    is_postgres = True

    def __init__(self, raw):
        self._raw = raw

    def execute(self, sql, params=()):
        pg_sql = translate_placeholders(sql)
        cur = self._raw.cursor()
        if params:
            cur.execute(pg_sql, params)
        else:
            cur.execute(pg_sql)
        return PgResult(cur)

    def executescript(self, script):
        with self._raw.cursor() as cur:
            for stmt in split_statements(script):
                cur.execute(stmt)

    def close(self):
        self._raw.close()


def _connect_options(url):
    """Build psycopg connection kwargs compatible with Supabase poolers and SSL."""
    opts = {
        "autocommit": False,
        "connect_timeout": int(os.environ.get("PGCONNECT_TIMEOUT", "10")),
        # Required for Supabase Supavisor transaction pooling (port 6543).
        "prepare_threshold": None,
    }
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if "sslmode=" not in url.lower() and host not in ("localhost", "127.0.0.1", "::1"):
        opts["sslmode"] = "require"
    return opts


def open_postgres():
    """Open a new psycopg v3 PostgreSQL connection using DATABASE_URL / SUPABASE_DB_URL."""
    url = database_url()
    if not url:
        raise RuntimeError("DATABASE_URL or SUPABASE_DB_URL is not configured.")
    if psycopg is None:
        raise RuntimeError(
            "PostgreSQL support requires psycopg. Install dependencies with: pip install -r requirements.txt"
        )
    return psycopg.connect(url, **_connect_options(url))


@contextmanager
def connect_postgres_transaction():
    """Yield a PgConnection inside a single transaction (commit on success, rollback on error)."""
    raw = open_postgres()
    conn = PgConnection(raw)
    try:
        with raw.transaction():
            # Keep ride accounts out of the public API schema. SET LOCAL is
            # scoped to this transaction even when using a transaction pooler.
            raw.execute("SET LOCAL search_path TO sjce_ride")
            yield conn
    finally:
        raw.close()


def is_pg_conn(conn):
    """Return True if conn is a PgConnection wrapper."""
    return bool(getattr(conn, "is_postgres", False))


def acquire_init_lock(conn):
    """Serialize concurrent schema initialization on PostgreSQL."""
    if is_pg_conn(conn):
        conn.execute("SELECT pg_advisory_xact_lock(?)", (INIT_LOCK_KEY,))


def lock_update(conn, key):
    """Serialize related read-modify-write operations, including absent rows.

    SQLite is already serialized by BEGIN IMMEDIATE or the Blob version check.
    On PostgreSQL the lock expires at transaction end, including on rollback.
    """
    if is_pg_conn(conn):
        conn.execute("SELECT pg_advisory_xact_lock(54190, hashtext(?))", (key,))


def insert_id(conn, sql, params=(), pk="id"):
    """Insert a row and return its generated primary key across PostgreSQL and SQLite."""
    if is_pg_conn(conn):
        row = conn.execute(f"{sql} RETURNING {pk}", params).fetchone()
        return row[0] if row else None
    return conn.execute(sql, params).lastrowid


def schema_path(conn=None):
    """Return the appropriate schema SQL file path for the active backend."""
    if (conn is not None and is_pg_conn(conn)) or (conn is None and is_postgres()):
        return ROOT / "shared/schema.postgres.sql"
    return ROOT / "shared/schema.sql" ""
