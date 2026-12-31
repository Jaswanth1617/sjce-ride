"""Adapter, schema, migration backup, and optional live PostgreSQL tests.

Live PostgreSQL tests run only when TEST_DATABASE_URL is explicitly set to a
dedicated disposable test database (so they never touch a production DB).
"""

import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from api import index
from tests import fixtures
from admin_portal import admin, office
from shared import security
from scripts import migrate_sqlite_to_postgres as migrator
from shared import db
from student_teacher_driver import ride


class AdapterUnitTests(unittest.TestCase):
    def test_translate_placeholders_preserves_quoted_strings(self):
        sql = "SELECT * FROM users WHERE name='who?''s?' AND id=? AND role=?"
        self.assertEqual(
            db.translate_placeholders(sql),
            "SELECT * FROM users WHERE name='who?''s?' AND id=%s AND role=%s",
        )

    def test_split_statements_ignores_comments_and_quoted_semicolons(self):
        script = (
            "-- comment; with semicolon\n"
            "CREATE TABLE t (a TEXT DEFAULT 'x;y');\n"
            "CREATE INDEX idx ON t (a);"
        )
        stmts = db.split_statements(script)
        self.assertEqual(len(stmts), 2)
        self.assertTrue(stmts[0].startswith("CREATE TABLE t"))
        self.assertTrue(stmts[1].startswith("CREATE INDEX idx"))

    def test_pg_row_matches_sqlite_row_semantics(self):
        row = db.PgRow(("id", "role", "name"), (7, "student", "Test Rider"))
        self.assertEqual(row["id"], 7)
        self.assertEqual(row[1], "student")
        self.assertEqual(len(row), 3)
        self.assertEqual(tuple(row), (7, "student", "Test Rider"))
        self.assertEqual(dict(row), {"id": 7, "role": "student", "name": "Test Rider"})

    def test_postgres_schema_covers_all_sqlite_tables_and_indexes(self):
        sqlite_schema = (ride.ROOT / "shared/schema.sql").read_text(encoding="utf-8")
        pg_schema = (ride.ROOT / "shared/schema.postgres.sql").read_text(
            encoding="utf-8"
        )
        expected_tables = [t for t, _ in migrator.TABLES]
        for table in expected_tables:
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", sqlite_schema)
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", pg_schema)
        for idx in (
            "driver_busy",
            "bus_busy",
            "inbox",
            "reserved_bus",
            "reserved_driver",
            "case_activity",
            "security_created",
        ):
            self.assertIn(f"INDEX IF NOT EXISTS {idx}", sqlite_schema)
            self.assertIn(f"INDEX IF NOT EXISTS {idx}", pg_schema)
        self.assertIn("stamp DOUBLE PRECISION", pg_schema)
        self.assertNotIn("PRAGMA", pg_schema)

    def test_health_endpoint_reports_postgres_when_configured(self):
        captured = []
        with patch.dict(
            os.environ, {"DATABASE_URL": "postgresql://example/db"}, clear=False
        ):
            body = index.app(
                {
                    "PATH_INFO": "/api/health",
                    "QUERY_STRING": "op=health",
                    "REQUEST_METHOD": "GET",
                },
                lambda status, headers: captured.append(status),
            )
        self.assertTrue(captured[0].startswith("200"))
        payload = b"".join(body).decode()
        self.assertIn('"database": "postgres"', payload)
        self.assertIn('"storage": true', payload)

    def test_public_uses_preprovisioned_data_only(self):
        with patch.dict(os.environ, VERCEL_ENV="production",
                        RIDE_PRODUCTION_DB_URL="postgresql://restricted/db",
                        DATABASE_URL="postgresql://other/db",
                        RIDE_INTEGERATION_DB_URL="postgresql://preview/db",
                        RIDE_TRIAL="not-used", RIDE_SETUP_KEY="x"*40):
            self.assertEqual(db.database_url(), "postgresql://restricted/db")
            self.assertIsNone(index.practice_config())
            self.assertFalse(index.run("config", {}, {})["signup"])
            with self.assertRaises(ride.Problem) as denied:
                index.run("setup", {"key": "x"*40}, {})
            self.assertEqual(denied.exception.status, 403)
            with patch.object(index, "_ensure_pg_init") as ddl, patch.object(
                index, "stored_request"
            ) as blob, patch.object(index.server, "api", return_value={"ok": True}):
                self.assertTrue(index.run("login", {}, {})["ok"])
                ddl.assert_not_called()
                blob.assert_not_called()
            with patch.object(db, "open_postgres", side_effect=RuntimeError("offline")):
                status = []
                index.app({"PATH_INFO": "/api/health", "REQUEST_METHOD": "GET"},
                          lambda s, h: status.append(s))
                self.assertTrue(status[0].startswith("503"))
            with patch.dict(os.environ, VERCEL_ENV="preview", VERCEL_GIT_COMMIT_REF="integeration"):
                self.assertEqual(db.database_url(), "postgresql://preview/db")
            with patch.dict(os.environ, VERCEL_ENV="development"):
                self.assertEqual(db.database_url(), "postgresql://other/db")

    def test_preview_connection_is_separate_and_does_not_fall_back(self):
        with patch.dict(os.environ, VERCEL_ENV="preview", VERCEL_GIT_COMMIT_REF="integeration",
                        RIDE_INTEGERATION_DB_URL="postgresql://preview/db",
                        DATABASE_URL="postgresql://production/db"):
            self.assertEqual(db.database_url(), "postgresql://preview/db")
            self.assertIsNone(index.practice_config())
            with patch.object(db, "open_postgres", side_effect=RuntimeError("offline")), \
                 patch.object(index, "stored_request") as blob:
                status = []
                index.app({"PATH_INFO": "/api/health", "REQUEST_METHOD": "GET"},
                          lambda s, h: status.append(s))
                self.assertTrue(status[0].startswith("503"))
                blob.assert_not_called()
            with patch.dict(os.environ, VERCEL_GIT_COMMIT_REF="bus2.0"):
                self.assertIsNone(db.database_url())
            with patch.dict(os.environ, VERCEL_ENV="production"):
                self.assertEqual(db.database_url(), "postgresql://production/db")

    def test_migration_backup_and_dry_run_do_not_modify_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "source.sqlite3"
            with patch.object(ride, "DB", src):
                fixtures.seed()
                with ride.database() as c:
                    c.execute(
                        "INSERT INTO sessions(token,uid,expires) VALUES(?,?,?)",
                        (ride.digest("tok"), "22CS1048", ride.now() + 3600),
                    )
                original_bytes = src.read_bytes()
                result = migrator.migrate(
                    src, dry_run=True, backup_dir=tmp_path / "backups"
                )
                self.assertFalse(result["migrated"])
                self.assertTrue(Path(result["backup"]).is_file())
                self.assertEqual(src.read_bytes(), original_bytes)
                self.assertEqual(result["source_counts"]["users"], 6)
                self.assertEqual(result["source_counts"]["sessions"], 1)
                # Ensure backup itself is a valid SQLite copy with matching data.
                bconn = sqlite3.connect(result["backup"])
                try:
                    self.assertEqual(
                        bconn.execute("SELECT COUNT(*) FROM users").fetchone()[0], 6
                    )
                finally:
                    bconn.close()

    def test_migration_includes_every_sqlite_column(self):
        with sqlite3.connect(":memory:") as c:
            c.executescript((ride.ROOT / "shared/schema.sql").read_text())
            tables = {
                t
                for t, in c.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            self.assertEqual(tables, set(dict(migrator.TABLES)))
            for name, cols in migrator.TABLES:
                self.assertEqual(
                    set(cols), {r[1] for r in c.execute(f"PRAGMA table_info({name})")}
                )


@unittest.skipUnless(
    os.environ.get("TEST_DATABASE_URL"),
    "Set TEST_DATABASE_URL to a disposable PostgreSQL database to run live tests.",
)
class LivePostgresTests(unittest.TestCase):
    def test_migrate_and_run_office_and_rider_workflows(self):
        import server

        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        source = tmp / "college.sqlite3"
        with patch.object(ride, "DB", source):
            fixtures.seed()
            fixtures.trip()
            with ride.database() as c:
                secret = ride.one(
                    c, "SELECT secret FROM administrators WHERE uid=?", fixtures.DEMO_ID
                )["secret"]
                office.invite(c, "22CS1049")
                security.record_auth_failure(c, "fixture", ride.now())
                security.audit(c, "migration_fixture", actor="fixture")
                c.execute(
                    "UPDATE case_state SET verified_by=?,verified_at=?",
                    (fixtures.DEMO_ID, ride.now()),
                )
                c.execute("UPDATE trips SET gps_ts=?", (ride.now(),))
        self.enterContext(
            patch.dict(os.environ, DATABASE_URL=os.environ["TEST_DATABASE_URL"])
        )
        self.enterContext(
            patch.object(
                index,
                "stored_request",
                side_effect=AssertionError("Unexpected Blob access"),
            )
        )
        self.addCleanup(index._ensure_pg_init.cache_clear)
        result = migrator.migrate(source)
        self.assertEqual(result["source_counts"], result["postgres_counts"])
        self.assertEqual(len(result["source_counts"]), 25)
        self.assertEqual(result["mismatches"], [])
        self.assertTrue(server.local_health()["storage"])

        def call(action, token="", **params):
            return index.run(
                action,
                params,
                {
                    "REMOTE_ADDR": "database-test",
                    "HTTP_AUTHORIZATION": "Bearer " + token,
                },
            )

        student = call("login", role="student", id="22CS1048", password="RideDemo!26")[
            "token"
        ]
        with patch.dict(os.environ, VERCEL_ENV="preview", VERCEL_GIT_COMMIT_REF="integeration",
                        RIDE_INTEGERATION_DB_URL=os.environ["TEST_DATABASE_URL"],
                        DATABASE_URL="postgresql://invalid/production"), patch.object(
                            index, "_ensure_pg_init", side_effect=AssertionError("Unexpected DDL")
                        ):
            status = []
            health = index.app({"PATH_INFO": "/api/health", "REQUEST_METHOD": "GET"},
                               lambda s, h: status.append(s))
            self.assertTrue(status[0].startswith("200"))
            self.assertIn(b'"database": "postgres"', b"".join(health))
            self.assertEqual(call("state", student)["user"]["id"], "22CS1048")
            with ride.database() as c:
                c.execute("""INSERT INTO signup_roster(uid,role,phone,name,route,stop,test_only)
                    VALUES('PRE901','student','0000000201','New student','04','Perumbakkam',1)""")
            fields = dict(role="student", id="PRE901", phone="0000000201")
            challenge = call("signup-request", **fields)
            proof = call("signup-verify", challenge=challenge["challenge"],
                         code=challenge["previewCode"], **fields)
            password = "Private test password"
            signed = call("signup-complete", proof=proof["proof"], language="ta",
                          password=password, confirm=password, **fields)
            self.assertEqual(call("state", signed["token"])["user"]["stop"], "Perumbakkam")
            call("logout", signed["token"])
            self.assertEqual(call("login", password=password, **fields)["language"], "ta")
        rider = call("state", student)
        self.assertEqual(rider["user"]["role"], "student")
        self.assertEqual(rider["trip"]["bus"], "12")
        self.assertIn("Perumbakkam", rider["plan"])
        session = call("devices", student)["devices"][0]["id"]
        with patch.object(server, "deliver", side_effect=lambda rid: {"id": rid}):
            report = call("report", student, kind="Overcrowding", details="Test case")
        self.assertGreater(report["id"], result["source_counts"]["reports"])
        token = call(
            "login",
            role="admin",
            id=fixtures.DEMO_ID,
            password="RideDemo!26",
            scope="Super Administrator",
            email="transport.admin@example.test",
            code=admin.totp(secret, ride.now() // 30),
        )["token"]
        state = call("admin-state", token)
        call("admin-plan", token, route="04", bus="12", capacity=52, bay="Bay 02")
        self.assertEqual(call("state", student)["parking"]["bay"], "Bay 02")
        issued = call("ride-pass", student)
        self.assertEqual(issued["id"], "22CS1048")
        self.assertEqual(issued["bus"], "12")
        self.assertNotIn("code", issued)
        call("admin-pass-status", token, uid="22CS1048", suspend=True)
        self.assertEqual(call("ride-pass", student)["status"], "Suspended")
        call("admin-pass-status", token, uid="22CS1048", suspend=False)
        tomorrow = ride.DAY(ride.now() + 86400)
        with patch.object(server, "deliver", side_effect=lambda rid: {"id": rid}):
            request = call(
                "report",
                student,
                kind="Stop change",
                details="Temporary stay",
                route="07",
                stop="Velachery",
                startDay=tomorrow,
                endDay=tomorrow,
            )
        call(
            "admin-case",
            token,
            id=request["id"],
            revision=0,
            op="Approve stop",
            confirmed=True,
        )
        self.assertEqual(call("state", student)["user"]["stop"], "Perumbakkam")
        call("ready", student, method="manual")
        self.assertEqual(
            call("admin-analytics", token, month=state["day"][:7])["totals"]["trips"], 1
        )
        self.assertTrue(
            any(x["event"] == "migration_fixture" for x in state["security"])
        )
        self.assertTrue(
            any(x["verified_by"] == fixtures.DEMO_ID for x in state["cases"])
        )
        teacher = call("login", role="teacher", id="FAC-402", password="RideDemo!26")["token"]
        call("pickup", teacher, direction="college", status="cancelled")
        day = ride.DAY(ride.now())
        change = dict(kind="Stop change", route="04", stop="Tambaram", startDay=day, endDay=day)
        with patch.object(server, "deliver", side_effect=lambda rid: {"id": rid}):
            self.assertTrue(call("report", teacher, intent="change", **change)["applied"])
            self.assertEqual(call("ride-pass", teacher)["stop"], "Tambaram")
            change.update(route="07", stop="Velachery", details="Exam duty")
            rid = call("report", teacher, intent="request", **change)["id"]
        self.assertEqual(call("ride-pass", teacher)["stop"], "Tambaram")
        call("admin-case", token, id=rid, revision=0, op="Approve stop", confirmed=True)
        self.assertEqual(call("ride-pass", teacher)["stop"], "Velachery")
        call("admin-bus", token, bus="55", plate="TN 00 XX 1555")
        invitation = call(
            "admin-enrol",
            token,
            role="student",
            uid="S103",
            name="New Rider",
            route="04",
            stop="Perumbakkam",
        )
        key = call("admin-reissue", token, uid="S103")["activation"]
        self.assertNotEqual(key, invitation["activation"])
        index.run(
            "activate",
            {"token": key, "password": "New student password"},
            {"REMOTE_ADDR": "activation-test"},
        )
        call("admin-revoke-session", token, id=session)
        with self.assertRaises(ride.Problem):
            call("state", student)
        call("logout", token)


if __name__ == "__main__":
    unittest.main()
