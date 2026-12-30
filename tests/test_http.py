"""Verify both API entry points and one full trip through the local HTTP server."""

from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from wsgiref.simple_server import make_server

from admin_portal import admin
from api import index
import server
from student_teacher_driver import ride
from tests import fixtures


class HttpTests(unittest.TestCase):
    def test_json_requests(self):
        for app in (server.app, index.app):
            for method, mime, body, length, status in [
                ("POST", "application/json; charset=utf-8", b"{}", "2", 200),
                ("GET", "application/json", b"", "0", 405),
                ("POST", "text/plain", b"{}", "2", 415),
                ("POST", "application/json", b"[]", "2", 400),
                ("POST", "application/json", b"{", "1", 400),
                ("POST", "application/json", b"{}", "3", 400),
                ("POST", "application/json", b"", "16385", 413),
            ]:
                with self.subTest(app=app.__module__, method=method, body=body, length=length):
                    response = []
                    env = {
                        "PATH_INFO": "/api/config",
                        "REQUEST_METHOD": method,
                        "CONTENT_TYPE": mime,
                        "CONTENT_LENGTH": length,
                        "wsgi.input": BytesIO(body),
                    }
                    result = json.loads(b"".join(app(env, lambda s, h: response.append(s))))
                    self.assertEqual(int(response[0][:3]), status)
                    self.assertIn("registration" if status == 200 else "error", result)

    def test_local_trip(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(ride, "DB", Path(directory) / "ride.db"))
        self.enterContext(patch.dict(server.LIMIT, clear=True))
        fixtures.seed()
        with ride.database() as c:
            secret = ride.one(c, "SELECT secret FROM administrators WHERE uid=?", fixtures.DEMO_ID)["secret"]
        httpd = self.enterContext(make_server("127.0.0.1", 0, server.app, handler_class=server.Quiet))
        worker = threading.Thread(target=httpd.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(httpd.shutdown)
        base = f"http://127.0.0.1:{httpd.server_port}/api/"

        def post(action, session="", **fields):
            request = Request(
                base + action,
                data=json.dumps(fields).encode(),
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + session},
            )
            with urlopen(request, timeout=5) as response:
                return json.load(response)

        def login(role, uid, **fields):
            return post("login", role=role, id=uid, password="RideDemo!26", **fields)["token"]

        with urlopen(base + "health", timeout=5) as response:
            self.assertTrue(json.load(response)["storage"])
        student = login("student", "22CS1048")
        teacher = login("teacher", "FAC-402")
        driver = login("driver", "9000000012")
        office = login(
            "admin",
            fixtures.DEMO_ID,
            scope="Super Administrator",
            email="transport.admin@example.test",
            code=admin.totp(secret, ride.now() // 30),
        )
        for rider in (student, teacher):
            post("pickup", rider, status="waiting")
        state = post("start", driver, direction="college", routes=["04"], bus="12")
        self.assertEqual(state["counts"]["Perumbakkam"], {"student": 1, "teacher": 1})
        trip = state["trip"]
        self.assertEqual(post("admin-state", office)["trips"][0]["id"], trip["id"])
        for idx, stop in enumerate(trip["path"]):
            current = dict(trip=trip["id"], idx=idx)
            post("arrive", driver, **current)
            if stop == "Perumbakkam":
                for rider in (student, teacher):
                    hold = post("pickup", rider, status="boarded")["hold"]
                    self.assertEqual(hold["status"], "boarded")
            if idx < len(trip["path"]) - 1:
                post("depart", driver, **current)
        post("end", driver, empty=True, **current)
        self.assertEqual(post("state", student)["trip"]["phase"], "ended")
        self.assertEqual(post("admin-state", office)["trips"], [])
