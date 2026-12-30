"""Preview-only phone registration and account isolation."""
import os
import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
import server
from student_teacher_driver import ride, enrollment
from tests import fixtures


class Signup(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(ride, "DB", Path(temp) / "signup.sqlite"))
        self.enterContext(patch.dict(os.environ, DATABASE_URL="", SUPABASE_DB_URL=""))
        fixtures.seed()
        self.identity = dict(role="student", id="25cs901", phone="0000000201")
        self.pw = "Temporary test password"
        with ride.database() as c:
            c.execute("""INSERT INTO signup_roster(uid,role,phone,name,route,stop,test_only)
                VALUES('25CS901','student','0000000201','Student','04','Perumbakkam',1)""")
        self.enterContext(patch("student_teacher_driver.enrollment.enabled", return_value=True))

    def call(self, step, **extra):
        return enrollment.handle("signup-" + step, {**self.identity, **extra}, "local", "")

    def verify(self):
        r = self.call("request")
        return self.call("verify", code=r["previewCode"], challenge=r["challenge"])["proof"]

    def test_role_phone_and_identity(self):
        for body in (dict(role="teacher"),dict(id="22CS1048"),dict(phone="0000000202"),
                     dict(phone="9999999999"),dict(role="admin")):
            with self.assertRaises(ride.Problem):
                self.call("request", **body)
        with ride.database() as c:
            c.execute("UPDATE signup_roster SET test_only=0")
        with self.assertRaises(ride.Problem):
            self.call("request")

    def test_limits_and_expiry(self):
        r = self.call("request")
        with self.assertRaises(ride.Problem):
            self.call("request")
        for _ in range(5):
            with self.assertRaises(ride.Problem):
                self.call("verify", challenge=r["challenge"], code="wrong")
        with self.assertRaises(ride.Problem):
            self.call("verify", challenge=r["challenge"], code=r["previewCode"])
        with patch.object(ride, "now", return_value=ride.now()+32):
            r = self.call("request")
        with patch.object(ride, "now", return_value=ride.now()+400):
            with self.assertRaises(ride.Problem):
                self.call("verify", challenge=r["challenge"], code=r["previewCode"])

    def test_complete_once(self):
        params = dict(password=self.pw, confirm=self.pw, language="ta", route="07")
        with self.assertRaises(ride.Problem):
            self.call("complete", proof="", **params)
        params["proof"] = self.verify()
        for bad in [dict(language="hi"), dict(confirm="wrong"), dict(proof="wrong")]:
            with self.assertRaises(ride.Problem):
                self.call("complete", **{**params, **bad})
        result = self.call("complete", **params)
        with ride.database() as c:
            state = ride.operate(c, result["token"], "state", {})
            self.assertEqual(state["user"]["route"], "04")
            self.assertEqual(c.execute("select proof from signup_roster").fetchone()[0], None)
        for step in ("request","complete"):
            with self.assertRaises(ride.Problem):
                self.call(step, **params)
        saved = server.auth("login", dict(self.identity, password=self.pw))
        self.assertEqual(saved["language"], "ta")

    def test_proof_expires_and_otp_cannot_replay(self):
        r = self.call("request")
        args = dict(code=r["previewCode"], challenge=r["challenge"])
        proof = self.call("verify", **args)["proof"]
        with self.assertRaises(ride.Problem):
            self.call("verify", **args)
        with patch.object(ride,"now",return_value=ride.now()+301):
            with self.assertRaises(ride.Problem):
                self.call("complete", proof=proof,password=self.pw,confirm=self.pw,language="en")


class PreviewBoundary(unittest.TestCase):
    def test_uploaded_preview_uses_dedicated_database(self):
        with patch.dict(os.environ, VERCEL_ENV="preview", VERCEL_GIT_COMMIT_REF="",
                        RIDE_INTEGERATION_DB_URL="postgresql://invalid"):
            self.assertTrue(server.api("config", {}, {})["signup"])
            with patch.dict(os.environ, RIDE_INTEGERATION_DB_URL=""):
                self.assertFalse(enrollment.enabled())


    def test_registration_disabled_elsewhere(self):
        with patch.dict(os.environ, RIDE_INTEGERATION_DB_URL="postgresql://invalid",
                        VERCEL_GIT_COMMIT_REF="integeration",VERCEL_ENV="production"):
            self.assertFalse(enrollment.enabled())
            with self.assertRaises(ride.Problem):
                server.api("signup-request", {}, {})
            with patch.dict(os.environ, VERCEL_ENV="preview", VERCEL_GIT_COMMIT_REF="main"):
                self.assertFalse(enrollment.enabled())
