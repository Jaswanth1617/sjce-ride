"""Exercise the hosted adapter without writing to a real Blob store."""

import unittest, os, secrets, base64
from admin_portal import admin
from unittest.mock import patch
from api import index
from student_teacher_driver import ride


class HostedTests(unittest.TestCase):
    def setUp(self):
        self.files = {}
        self.env = {"HTTP_X_RIDE_SPACE": "a" * 48, "REMOTE_ADDR": self._testMethodName}
        self.conflict = False
        mock = patch.object(index, "stored_request", self.request)
        mock.start()
        self.addCleanup(mock.stop)

    def request(self, path, body=None, etag=None):
        old, version = self.files.get(path, (None, None))
        if body is None:
            return old, version
        if self.conflict:
            self.conflict = False
            raise index.Conflict()
        self.assertEqual(version, etag)
        self.files[path] = body, (version or 0) + 1

    def call(self, action, session="", **params):
        return index.run(
            action,
            {"direction": "college", **params},
            {**self.env, "HTTP_AUTHORIZATION": "Bearer " + session},
        )

    def setup_office(self):
        self.key = secrets.token_urlsafe(36)
        secret = base64.b32encode(secrets.token_bytes(20)).decode()
        env = patch.dict(os.environ, RIDE_SETUP_KEY=self.key)
        env.start()
        self.addCleanup(env.stop)
        self.info = dict(
            key=self.key,
            email="office@example.org",
            id="OFFICE",
            name="Transport Office",
            secret=secret,
            password="Initial-password-only",
            code=admin.totp(secret, ride.now() // 30 - 1),
        )
        self.call("setup", **self.info)
        return self.call(
            "login",
            role="admin",
            scope="Super Administrator",
            id="OFFICE",
            email=self.info["email"],
            password=self.info["password"],
            code=admin.totp(secret, ride.now() // 30),
        )["token"]

    def route(self, a):
        self.call(
            "admin-route",
            a,
            route="04",
            college="07:10",
            home="16:00",
            stops="Lake | 12.84 | 80.14\nCampus | 12.85 | 80.16",
        )
        self.call("admin-bus", a, bus="12", plate="TN 00 XX 0000")

    def test_first_run_is_empty_and_private(self):
        with self.assertRaises(ride.Problem):
            self.call("login", role="student", id="22CS1048", password="RideDemo!26")
        with self.assertRaises(ride.Problem):
            self.call("setup", key="wrong")
        self.assertFalse(self.files)
        token = self.setup_office()
        s = self.call("admin-state", token)
        for key in ("routes", "buses", "trips", "cases", "holds", "pending"):
            self.assertFalse(s[key])
        with self.assertRaises(ride.Problem):
            self.call("setup", **self.info)
        with self.assertRaises(ride.Problem):
            self.call("admin-example", token)
        with self.assertRaises(ride.Problem):
            self.call(
                "admin-route",
                token,
                route="02",
                stops="stop | 15 | 202",
                college="08:00",
                home="15:30",
            )
        self.assertFalse(self.call("admin-state", token)["routes"])
        self.assertIsNone(ride.REQUEST_DB.get())

    def test_activation_revoke(self):
        a = self.setup_office()
        self.route(a)
        key = self.call(
            "admin-enrol",
            a,
            role="student",
            uid="ABC123",
            name="Rider",
            route="04",
            stop="Lake",
        )["activation"]
        new = self.call("admin-reissue", a, uid="ABC123")["activation"]
        pw = "Private password 235"
        with self.assertRaises(ride.Problem):
            self.call("activate", token=key, password=pw)
        self.call("activate", token=new, password=pw)
        with self.assertRaises(ride.Problem):
            self.call("activate", token=new, password=pw)
        person = self.call("login", role="student", id="ABC123", password=pw)["token"]
        with self.assertRaises(ride.Problem):
            self.call("admin-enrol", person, role="driver")
        self.call("admin-disable", a, uid="ABC123")
        with self.assertRaises(ride.Problem):
            self.call("state", person)

    def test_shared_ride_and_conflict_retry(self):
        a = self.setup_office()
        self.route(a)
        roles = {}
        for role, uid in (
            ("teacher", "FAC001"),
            ("driver", "9000000011"),
            ("student", "ABC123"),
        ):
            key = self.call(
                "admin-enrol",
                a,
                role=role,
                uid=uid,
                name=role,
                route="04",
                stop="Lake",
                bus="12",
            )["activation"]
            pw = "Test account only 5681"
            self.call("activate", token=key, password=pw)
            self.env.pop("HTTP_X_RIDE_SPACE", None)
            roles[role] = self.call("login", role=role, id=uid, password=pw)["token"]
        d = roles["driver"]
        self.call("start", d, routes=["04"], bus="12")
        self.conflict = True
        self.call("pickup", roles["teacher"], status="waiting")
        self.call("pickup", roles["student"], status="waiting")
        self.assertEqual(
            self.call("state", d)["counts"]["Lake"], dict(teacher=1, student=1)
        )
        self.assertEqual(self.call("state", roles["teacher"])["trip"]["bus"], "12")
        self.call("report", roles["student"], kind="Overcrowding", details="Full bus")
        self.assertEqual(
            self.call("admin-state", a)["cases"][0]["kind"], "Overcrowding"
        )
        self.assertEqual(len(self.files), 1)
        self.call("logout", d)
        with self.assertRaises(ride.Problem):
            self.call("state", d)
