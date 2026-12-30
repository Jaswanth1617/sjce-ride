"""Safe, non-destructive SQLite-to-Supabase PostgreSQL migration script for SJCE Ride.

Usage:
  # Preview backup + source integrity + row counts without touching PostgreSQL:
  python scripts/migrate_sqlite_to_postgres.py --dry-run

  # Migrate using RIDE_DB (or --sqlite) and DATABASE_URL (or SUPABASE_DB_URL):
  python scripts/migrate_sqlite_to_postgres.py --sqlite data/college.sqlite3

Safety guarantees:
  - Opens the source SQLite database read-only and never modifies or deletes it.
  - Creates a timestamped backup via SQLite's online backup API before migration.
  - Never executes DROP, TRUNCATE, or DELETE on PostgreSQL.
  - Runs schema init, data copy, sequence resets, and verification in one transaction.
  - Refuses to write into a non-empty PostgreSQL database unless --allow-existing is set.
"""

import argparse
import datetime as dt
import os
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared import db

# Exact foreign-key dependency order for all tables in shared/schema.sql.
TABLES = [
    (
        "users",
        [
            "id",
            "role",
            "name",
            "hash",
            "route",
            "stop",
            "buses",
            "email",
            "active",
            "prefs",
        ],
    ),
    ("signup_roster", [
        "uid", "role", "phone", "name", "route", "stop", "bus", "test_only",
        "challenge", "code_hash", "sent_at", "expires", "attempts", "proof",
        "language", "registered_at",
    ]),
    ("codes", ["email", "digest", "expires", "attempts"]),
    ("sessions", ["token", "uid", "expires", "created", "ip", "device"]),
    ("administrators", ["uid", "scope", "secret", "last_code"]),
    (
        "trips",
        [
            "id",
            "driver",
            "day",
            "direction",
            "slot",
            "bus",
            "path",
            "idx",
            "phase",
            "started",
            "arrived",
            "deadline",
            "ended",
            "capacity",
            "lat",
            "lon",
            "gps",
            "gps_ts",
            "accuracy",
            "updated",
        ],
    ),
    ("claims", ["day", "direction", "slot", "route", "trip"]),
    (
        "holds",
        ["id", "day", "direction", "uid", "route", "stop", "status", "stamp", "trip"],
    ),
    ("messages", ["id", "uid", "created", "body", "kind", "seen", "dedup"]),
    (
        "reports",
        ["id", "uid", "trip", "created", "kind", "details", "lat", "lon", "delivery"],
    ),
    ("events", ["id", "trip", "stamp", "stop", "action"]),
    (
        "case_state",
        [
            "report",
            "status",
            "urgent",
            "minutes",
            "bus",
            "revision",
            "replacement",
            "backup",
            "verified_by",
            "verified_at",
        ],
    ),
    ("transport_network", ["id", "config"]),
    ("activations", ["token", "uid", "expires"]),
    ("auth_attempts", ["key", "count", "locked_until", "updated"]),
    (
        "security_log",
        ["id", "created", "severity", "event", "actor", "ip", "target", "details"],
    ),
    ("office_log", ["id", "created", "admin", "report", "action", "details"]),
    ("service_days", ["day", "label", "college", "home", "reporting", "closed"]),
    ("bus_plans", ["bus", "route", "capacity", "bay", "lat", "lon"]),
    ("pass_profiles", ["uid", "department", "batch", "valid_until", "photo"]),
    ("pass_suspensions", ["uid"]),
    (
        "stop_changes",
        [
            "report",
            "uid",
            "base_route",
            "base_stop",
            "new_route",
            "new_stop",
            "start_day",
            "end_day",
            "decision",
        ],
    ),
    ("late_runs", ["trip", "expected", "actual", "approved", "reason"]),
    ("hold_checks", ["hold", "method", "stamp"]),
    ("push_devices", ["endpoint", "uid", "session_hash", "subscription"]),
]

IDENTITY_TABLES = [
    "trips",
    "holds",
    "messages",
    "reports",
    "events",
    "office_log",
    "security_log",
]

FK_CHECKS = [
    ("activations.uid -> users.id", "activations", "uid", "users", "id"),
    (
        "case_state.verified_by -> administrators.uid",
        "case_state",
        "verified_by",
        "administrators",
        "uid",
    ),
    ("sessions.uid -> users.id", "sessions", "uid", "users", "id"),
    ("administrators.uid -> users.id", "administrators", "uid", "users", "id"),
    ("trips.driver -> users.id", "trips", "driver", "users", "id"),
    ("claims.trip -> trips.id", "claims", "trip", "trips", "id"),
    ("holds.uid -> users.id", "holds", "uid", "users", "id"),
    ("holds.trip -> trips.id", "holds", "trip", "trips", "id"),
    ("messages.uid -> users.id", "messages", "uid", "users", "id"),
    ("stop_changes.uid -> users.id", "stop_changes", "uid", "users", "id"),
    ("stop_changes.report -> reports.id", "stop_changes", "report", "reports", "id"),
    ("reports.uid -> users.id", "reports", "uid", "users", "id"),
    ("reports.trip -> trips.id", "reports", "trip", "trips", "id"),
    ("events.trip -> trips.id", "events", "trip", "trips", "id"),
    ("case_state.report -> reports.id", "case_state", "report", "reports", "id"),
    ("case_state.backup -> users.id", "case_state", "backup", "users", "id"),
    (
        "office_log.admin -> administrators.uid",
        "office_log",
        "admin",
        "administrators",
        "uid",
    ),
    ("office_log.report -> reports.id", "office_log", "report", "reports", "id"),
]


def backup_sqlite(source_path, backup_dir=None):
    """Create a timestamped online backup copy of source_path without modifying it."""
    if not source_path.is_file():
        raise FileNotFoundError(f"SQLite database not found: {source_path}")
    target_dir = Path(backup_dir) if backup_dir else source_path.parent / "backups"
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    backup_path = target_dir / f"{source_path.stem}.backup.{stamp}{source_path.suffix}"
    # Create the backup privately before opening the SQLite connection.
    os.close(os.open(backup_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    src_uri = f"{source_path.resolve().as_uri()}?mode=ro"
    src = sqlite3.connect(src_uri, uri=True)
    dst = sqlite3.connect(backup_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return backup_path


def inspect_sqlite(sqlite_path):
    """Return table counts and verify SQLite foreign-key integrity (read-only)."""
    src_uri = f"{sqlite_path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(src_uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        existing = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        counts = {}
        for table, _ in TABLES:
            if table in existing:
                counts[table] = conn.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]
            else:
                counts[table] = None
        fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk_errors:
            sample = [tuple(r) for r in fk_errors[:5]]
            raise RuntimeError(
                f"Source SQLite failed foreign_key_check ({len(fk_errors)} issue(s)): {sample}"
            )
        return counts, existing
    finally:
        conn.close()


def reset_sequences(pg_conn):
    """Advance PostgreSQL identity sequences so future inserts never collide with migrated IDs."""
    for table in IDENTITY_TABLES:
        pg_conn.execute(
            "SELECT setval("
            f"pg_get_serial_sequence('{table}', 'id'), "
            f"COALESCE((SELECT MAX(id) FROM {table}), 1), "
            f"(SELECT MAX(id) IS NOT NULL FROM {table}))"
        )


def verify_postgres(pg_conn, source_counts):
    """Verify row counts and foreign-key relationships in PostgreSQL."""
    mismatches = []
    pg_counts = {}
    for table, _ in TABLES:
        if source_counts[table] is None:
            continue
        pg_count = pg_conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        pg_counts[table] = pg_count
        if pg_count != source_counts[table]:
            mismatches.append((table, source_counts[table], pg_count))
    orphans = []
    for label, child, child_col, parent, parent_col in FK_CHECKS:
        bad = pg_conn.execute(
            f"SELECT COUNT(*) FROM {child} c "
            f"WHERE c.{child_col} IS NOT NULL "
            f"AND NOT EXISTS (SELECT 1 FROM {parent} p WHERE p.{parent_col} = c.{child_col})"
        ).fetchone()[0]
        if bad:
            orphans.append((label, bad))
    return pg_counts, mismatches, orphans


def migrate(sqlite_path, dry_run=False, allow_existing=False, backup_dir=None):
    """Back up SQLite, inspect source data, and migrate into PostgreSQL atomically."""
    sqlite_path = Path(sqlite_path).resolve()
    backup_path = backup_sqlite(sqlite_path, backup_dir=backup_dir)
    print(f"SQLite backup created: {backup_path}")

    source_counts, existing_tables = inspect_sqlite(backup_path)
    print("Source SQLite row counts (foreign_key_check passed):")
    for table, _ in TABLES:
        count = source_counts[table]
        status = f"{count}" if count is not None else "missing (skipped)"
        print(f"  - {table}: {status}")

    if dry_run:
        print("Dry run complete. PostgreSQL was not modified.")
        return {
            "backup": str(backup_path),
            "source_counts": source_counts,
            "migrated": False,
        }

    if not db.is_postgres():
        raise RuntimeError(
            "DATABASE_URL or SUPABASE_DB_URL is not set. Configure .env or environment first."
        )

    src_uri = f"{backup_path.resolve().as_uri()}?mode=ro"
    src = sqlite3.connect(src_uri, uri=True)
    src.row_factory = sqlite3.Row
    try:
        with db.connect_postgres_transaction() as pg:
            db.acquire_init_lock(pg)
            pg.executescript(db.schema_path(pg).read_text(encoding="utf-8"))

            if not allow_existing:
                non_empty = []
                for table, _ in TABLES:
                    n = pg.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    if n > 0:
                        non_empty.append((table, n))
                if non_empty:
                    summary = ", ".join(f"{t}={n}" for t, n in non_empty)
                    raise RuntimeError(
                        f"Target PostgreSQL database is not empty ({summary}). "
                        "Use --allow-existing to insert only non-conflicting rows."
                    )

            for table, cols in TABLES:
                if table not in existing_tables:
                    continue
                available = {
                    r["name"]
                    for r in src.execute(f"PRAGMA table_info({table})").fetchall()
                }
                selected = [col for col in cols if col in available]
                if not selected:
                    continue
                col_list = ", ".join(selected)
                placeholders = ", ".join("?" for _ in selected)
                insert_sql = (
                    f"INSERT INTO {table} ({col_list}) VALUES ({placeholders}) "
                    "ON CONFLICT DO NOTHING"
                )
                rows = src.execute(f"SELECT {col_list} FROM {table}").fetchall()
                for row in rows:
                    pg.execute(insert_sql, tuple(row))

            pg_counts, mismatches, orphans = verify_postgres(pg, source_counts)

            if orphans:
                raise RuntimeError(
                    f"Aborted and rolled back: foreign-key orphans detected: {orphans}"
                )
            if mismatches and not allow_existing:
                raise RuntimeError(
                    f"Aborted and rolled back: row count mismatches: {mismatches}"
                )

            reset_sequences(pg)
            print("PostgreSQL verification passed:")
            for table, _ in TABLES:
                if table in pg_counts:
                    print(
                        f"  - {table}: source={source_counts[table]} postgres={pg_counts[table]}"
                    )
            return {
                "backup": str(backup_path),
                "source_counts": source_counts,
                "postgres_counts": pg_counts,
                "mismatches": mismatches,
                "migrated": True,
            }
    finally:
        src.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sqlite",
        default=os.environ.get("RIDE_DB", str(ROOT / "data/college.sqlite3")),
        help="Path to the source SQLite database (defaults to RIDE_DB or data/college.sqlite3).",
    )
    parser.add_argument(
        "--backup-dir",
        default=None,
        help="Directory for the pre-migration SQLite backup copy.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Create SQLite backup and verify source integrity without writing to PostgreSQL.",
    )
    parser.add_argument(
        "--allow-existing",
        action="store_true",
        help="Allow migrating into non-empty PostgreSQL tables using ON CONFLICT DO NOTHING.",
    )
    args = parser.parse_args()
    migrate(
        args.sqlite,
        dry_run=args.dry_run,
        allow_existing=args.allow_existing,
        backup_dir=args.backup_dir,
    )


if __name__ == "__main__":
    main()
