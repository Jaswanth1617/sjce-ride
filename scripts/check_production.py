"""Read-only checks for the first cutover to the populated SJCE database.

Run as a private deployment check, never as a web endpoint. No credentials,
account details, hashes, row data or connection errors are printed.
"""
import os
import sqlite3
import zlib
from contextlib import closing

from api import index
from shared import db


def previous_store_empty():
    raw, _ = index.stored_request("college/v1/transport.bin")
    if raw is None:
        return True
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.deserialize(zlib.decompress(raw))
        conn.execute("PRAGMA query_only=ON")
        return not any(conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
                       for table in ("users", "administrators", "trips", "reports", "transport_network"))


def ready():
    if not db.provisioned_production():
        raise SystemExit("Production connection is missing.")
    with db.connect_postgres_transaction() as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        row = conn.execute("""
            SELECT count(DISTINCT role) AS roles,
                EXISTS(SELECT 1 FROM transport_network WHERE id=1) AS routes,
                has_table_privilege('sessions','INSERT') AND
                has_table_privilege('sessions','DELETE') AND
                has_table_privilege('security_log','INSERT') AND
                has_table_privilege('auth_attempts','UPDATE') AS can_login,
                has_schema_privilege('sjce_ride','CREATE') OR
                has_column_privilege('users','hash','UPDATE') AS privileged
            FROM users WHERE active=1 AND role IN ('student','teacher','driver')
            """).fetchone()
        if row["roles"] != 3 or not row["routes"] or not row["can_login"] or row["privileged"]:
            raise SystemExit("Production account, network or access check failed.")
    if os.environ.get("BLOB_READ_WRITE_TOKEN") and not previous_store_empty():
        raise SystemExit("Existing college records need review before switching storage.")
    print("Production connection, role permissions and previous store checked.")


if __name__ == "__main__":
    try:
        ready()
    except Exception as exc:
        raise SystemExit("Production check failed: " + type(exc).__name__) from None
