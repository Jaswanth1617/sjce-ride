"""Run against isolated databases with python -m unittest -v."""

import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import sqlite3
import server
from student_teacher_driver import ride
from tests import fixtures


class TripTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.db = ride.DB
        ride.DB = Path(cls.temp.name) / "seed.db"
        fixtures.seed()
        cls.users = {
            "s": "22CS1048",
            "f": "FAC-402",
            "d": "9000000012",
            "d2": "9000000008",
            "s2": "22CS1049",
        }
        with ride.database() as c:
            for k, user in cls.users.items():
                c.execute(
                    "INSERT INTO sessions(token,uid,expires) VALUES(?,?,?)",
                    (ride.digest(k), user, 2000000000),
                )
        cls.seed = ride.DB

    @classmethod
    def tearDownClass(cls):
        ride.DB = cls.db
        cls.temp.cleanup()

    def setUp(self):
        self.clock = patch.object(ride, "now", return_value=1798250400)
        self.time = self.clock.start()
        self.addCleanup(self.clock.stop)
        ride.DB = Path(self.temp.name) / (self._testMethodName + ".db")
        a, b = sqlite3.connect(self.seed), sqlite3.connect(ride.DB)
        a.backup(b)
        a.close()
        b.close()

    def post(self, token, action="state", **kw):
        with ride.database() as c:
            return ride.operate(c, token, action, dict({"direction": "college"}, **kw))

    def hold(self, user="s", status="waiting"):
        return self.post(user, "pickup", status=status)

    def start(self):
        return self.post("d", "start", routes=["04"], bus="12")

    def step(self, action, **kw):
        t = self.post("d")["trip"]
        return self.post("d", action, trip=t["id"], idx=t["idx"], **kw)

    def at_pickup(self):
        self.hold()
        self.hold("f")
        self.start()
        for _ in range(2):
            self.step("arrive")
            self.step("depart")
        return self.step("arrive")

    def test_login_and_logout(self):
        payload = dict(role="student", id="22CS1048", password="RideDemo!26")
        token = server.auth("login", payload)["token"]
        self.assertEqual(self.post(token)["user"]["role"], "student")
        self.post(token, "logout")
        with self.assertRaises(ride.Problem):
            self.post(token)
        with self.assertRaises(ride.Problem):
            server.auth("login", dict(payload, role="driver"))

    def test_role_and_assignment(self):
        with self.assertRaises(ride.Problem):
            self.post("s", "start", routes=["04"], bus="12")
        with self.assertRaises(ride.Problem):
            self.post("s", "pickup", stop="Tambaram", status="waiting")
        with self.assertRaises(ride.Problem):
            self.hold("d")
        with self.assertRaises(ride.Problem):
            self.hold("s", "boarded")
        with self.assertRaises(ride.Problem):
            self.post("d", "start", routes=["04"], bus="90")

    def test_pretrip_cancellation_and_live_counts(self):
        self.hold()
        self.hold()
        self.assertEqual(self.post("d")["requests"][0]["total"], 1)
        self.start()
        self.hold("f")
        self.assertEqual(
            self.post("d")["counts"]["Perumbakkam"], {"student": 1, "teacher": 1}
        )
        self.assertTrue(
            any("Perumbakkam" in msg["body"] for msg in self.post("d")["messages"])
        )
        self.hold("s", "cancelled")
        self.assertEqual(self.post("d")["counts"]["Perumbakkam"]["student"], 0)
        self.assertIsNone(self.post("s2")["trip"])
        self.assertNotIn("driver", self.post("s")["trip"])

    def test_one_shared_deadline_and_individual_boarding(self):
        state = self.at_pickup()
        self.assertEqual(state["trip"]["deadline"], ride.now() + 60)
        self.assertNotIn("deadline", self.post("s")["trip"])
        with self.assertRaises(ride.Problem):
            self.step("depart")
        self.time.return_value += 24
        self.hold("s", "boarded")
        self.assertEqual(self.post("d")["trip"]["deadline"], state["trip"]["deadline"])
        self.time.return_value += 36
        self.assertEqual(self.post("f")["hold"]["status"], "expired")
        self.assertEqual(self.post("s")["hold"]["status"], "boarded")
        self.step("depart")
        with self.assertRaises(ride.Problem):
            self.hold("f")

    def test_board_early_and_close(self):
        self.at_pickup()
        self.step("depart", boarded=True)
        self.assertEqual(self.post("s")["hold"]["status"], "boarded")
        self.step("arrive")
        self.step("depart")
        self.step("arrive")
        with self.assertRaises(ride.Problem):
            self.step("end", empty=False)
        self.assertIsNone(self.step("end", empty=True)["trip"])
        self.assertEqual(self.post("s")["trip"]["phase"], "ended")

    def test_slot_conflict_and_atomic_rollback(self):
        self.start()
        with self.assertRaises(ride.Problem):
            self.post("d2", "start", routes=["07", "04"], bus="08")
        with self.assertRaises(ride.Problem):
            self.post("d2", "start", routes=["07"], bus="12")
        self.post("d2", "start", routes=["07"], bus="08")

    def test_merge_and_reverse(self):
        t = self.post("d", "start", routes=["04", "07"], bus="12", direction="home")[
            "trip"
        ]
        self.assertEqual(t["path"][0], "SJCE Campus")
        self.assertEqual(t["path"].count("Perumbakkam"), 1)
        self.assertIsNone(self.post("s")["trip"])
        self.assertEqual(self.post("s2", direction="home")["trip"]["id"], t["id"])

    def test_location_freshness_and_alarm_deduplication(self):
        self.start()
        for _ in range(2):
            self.step(
                "gps", lat=12.9249, lon=80.1276, accuracy=15, timestamp=ride.now()
            )
            self.time.return_value += 1
        r = self.post("s")
        self.assertTrue(r["trip"]["fresh"])
        self.assertEqual(r["trip"]["phase"], "waiting")
        self.assertEqual(len([m for m in r["messages"] if m["kind"] == "alarm"]), 1)
        self.assertIn("2 stops", r["messages"][0]["body"])
        self.time.return_value += 46
        self.assertFalse(self.post("s")["trip"]["fresh"])
        self.step("gps", lat=12.92, lon=80.14, accuracy=10, timestamp=ride.now())
        self.assertEqual(self.post("d")["trip"]["idx"], 1)
        with self.assertRaises(ride.Problem):
            self.step("gps", lat=105, lon=80, accuracy=4, timestamp=ride.now())

    def test_published_timetable_and_live_gps(self):
        with ride.database() as c:
            c.execute("UPDATE users SET route='E72',stop='SRP Tools' WHERE id='22CS1048'")
        before = self.post("s")
        self.assertEqual(before["slots"]["college"], "06:30")
        self.assertEqual(before["timetable"]["SRP Tools"], "06:35")
        self.assertNotIn("timetable", self.post("s", direction="home"))
        trip = self.post("d", "start", routes=["E72"], bus="12")["trip"]
        self.assertFalse(trip["fresh"])
        self.assertEqual(trip["slot"], "06:30")
        self.step("gps", lat=13.00658, lon=80.24593, accuracy=8, timestamp=ride.now())
        location = self.post("s")["trip"]
        self.assertTrue(location["fresh"])
        self.assertEqual(location["phase"], "moving")
        self.assertIsNone(self.post("s2")["trip"])
        self.time.return_value += 46
        self.assertFalse(self.post("s")["trip"]["fresh"])

    def test_published_route_coverage(self):
        with ride.database() as c:
            net = ride.network(c)
        self.assertEqual(len(ride.schedule.CATALOG["routes"]), 62)
        self.assertEqual(len(net["published"]), 57)
        self.assertNotIn("Jai Nagar", ride.schedule.times(net, "E11"))
        self.assertNotIn("Karumpakkam", ride.schedule.times(net, "E42"))
        self.assertNotIn("SJCE Campus", ride.schedule.times(net, "E46"))
        for code in ("E52", "E78", "E79", "E80", "E95"):
            self.assertNotIn(code, net["routes"])
        for code in net["published"]:
            stops = net["routes"][code]
            self.assertEqual(stops[-1], "SJCE Campus")
            self.assertEqual(len(set(stops)), len(stops))
            self.assertTrue(all(s in net["stops"] for s in stops))
        self.assertEqual(net["stops"]["Perumbakkam"], [12.9055, 80.2092])
        self.assertEqual(set(ride.schedule.office_config(net)["routes"]), {"04", "07", "16"})

    def test_full_bus_and_alerts(self):
        self.start()
        self.step("capacity", value="Full")
        with self.assertRaises(ride.Problem):
            self.hold()
        self.post("d", "report", kind="Accident", details="Test")
        for k in ["s", "f"]:
            self.assertEqual(self.post(k)["messages"][0]["kind"], "incident")
        self.assertEqual(self.post("s2")["messages"], [])
        self.assertEqual(self.post("d")["reports"][0]["delivery"], "Report received")

    def test_preferences_and_ticket_isolation(self):
        prefs = self.post("s")["prefs"]
        prefs["enabled"] = False
        self.post("s", "prefs", prefs=prefs)
        self.start()
        self.assertFalse(any(m["kind"] == "alarm" for m in self.post("s")["messages"]))
        self.post(
            "s",
            "report",
            kind="Stop change",
            details="New pickup requested",
            route="07",
            stop="Velachery",
            startDay=ride.DAY(ride.now()),
            endDay=ride.DAY(ride.now()),
        )
        self.assertEqual(len(self.post("s")["reports"]), 1)
        self.assertFalse(self.post("f")["reports"])


if __name__ == "__main__":
    unittest.main()
