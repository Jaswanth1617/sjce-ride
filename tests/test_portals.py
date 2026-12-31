"""The two source directories share one set of public URLs."""

import unittest
import server


class PortalLayoutTests(unittest.TestCase):
    def get(self, path):
        response = []
        body = server.app(
            {"PATH_INFO": path, "REQUEST_METHOD": "GET"},
            lambda status, headers: response.append(status),
        )
        return int(response[0][:3]), b"".join(body)

    def test_portal_entry_points(self):
        for path, source in {
            "/": "student_teacher_driver/frontend/views/login.html",
            "/app.js": "student_teacher_driver/frontend/app.js",
            "/app.css": "student_teacher_driver/frontend/app.css",
            "/admin": "admin_portal/frontend/admin.html",
            "/admin/": "admin_portal/frontend/admin.html",
            "/views/admin.html": "admin_portal/frontend/admin.html",
            "/admin.js": "admin_portal/frontend/admin.js",
            "/admin.css": "admin_portal/frontend/admin.css",
            "/assets/leaflet.js": "shared/assets/leaflet.js",
        }.items():
            with self.subTest(path=path):
                self.assertEqual(
                    self.get(path), (200, (server.ROOT / source).read_bytes())
                )

    def test_pages_and_stylesheets(self):
        views = server.ROOT / "student_teacher_driver/frontend/views"
        for name in (
            "login",
            "register",
            "home",
            "alarm",
            "driver",
            "end",
            "gps",
            "hold",
            "language",
            "live",
            "profile",
            "routes",
            "timetable",
            "support",
        ):
            for extension in ("html", "css"):
                filename = f"{name}.{extension}"
                with self.subTest(filename=filename):
                    self.assertEqual(
                        self.get("/views/" + filename),
                        (200, (views / filename).read_bytes()),
                    )

    def test_private_files_are_outside_static_roots(self):
        for path in (
            "/server.py",
            "/../ride.py",
            "/shared/network.json",
            "/admin_portal/admin.py",
            "/assets/../schema.sql",
            "/assets/../../data/ride.sqlite3",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.get(path)[0], 404)

    def test_map_tiles_are_allowed_by_content_security_policy(self):
        response = []
        server.app(
            {"PATH_INFO": "/", "REQUEST_METHOD": "GET"},
            lambda status, headers: response.append(dict(headers)),
        )
        policy = response[0]["Content-Security-Policy"]
        self.assertIn("default-src 'self'", policy)
        self.assertIn("connect-src 'self' https://tiles.openfreemap.org", policy)
        self.assertIn("img-src 'self' data: https://tiles.openfreemap.org", policy)

    def test_map_pages_load_maplibre_stylesheet(self):
        pages = [
            server.ROOT / "admin_portal/frontend/admin.html",
            *(
                server.ROOT / f"student_teacher_driver/frontend/views/{name}.html"
                for name in ("driver", "home", "live", "routes")
            ),
        ]
        for page in pages:
            with self.subTest(page=page.name):
                self.assertIn(
                    b'href="/assets/openfreemap/maplibre-gl.css"',
                    page.read_bytes(),
                )

    def test_local_map_covers_all_scheduled_stops(self):
        import json
        import math
        import xml.etree.ElementTree as ET

        network = json.loads((server.ROOT / "tests/network.json").read_text())
        for stop, (lat, lon) in network["stops"].items():
            x = int((lon + 180) / 360 * 4096)
            y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) * 2048)
            with self.subTest(stop=stop):
                status, tile = self.get(f"/assets/campus/{x}-{y}.svg")
                self.assertEqual(status, 200)
                self.assertTrue(ET.fromstring(tile).findall("{*}path"))
        status, script = self.get("/assets/ride-map.js")
        self.assertEqual(status, 200)
        self.assertIn(b"/assets/campus/{x}-{y}.svg", script)
        self.assertNotIn(b"cartocdn.com", script)
