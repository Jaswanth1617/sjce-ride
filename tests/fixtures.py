"""Synthetic data for isolated tests only."""

from pathlib import Path
from student_teacher_driver import ride
from student_teacher_driver.ride import database, password, one, require
from admin_portal.admin import log
import base64, secrets

DEMO_ID = "ADM-SJCE-014"


def seed():
    ride.init()
    with database() as c:
        c.execute(
            "INSERT INTO transport_network VALUES(1,?)",
            ((Path(__file__).parent / "network.json").read_text(),),
        )
        if not one(c, "SELECT id FROM users LIMIT 1"):
            rows = [
                ("22CS1048", "student", "Karthik S.", "04", "Perumbakkam", ""),
                ("FAC-402", "teacher", "Priya R.", "04", "Perumbakkam", ""),
                ("22CS1049", "student", "Meera P.", "07", "Pallikaranai", ""),
                ("9000000012", "driver", "Rajasekar", None, None, "12,08"),
                ("9000000008", "driver", "Kumar", None, None, "08,12"),
            ]
            for uid, role, name, route, stop, buses in rows:
                c.execute(
                    "INSERT INTO users(id,role,name,route,stop,buses,hash) VALUES(?,?,?,?,?,?,?)",
                    (uid, role, name, route, stop, buses, password("RideDemo!26")),
                )

        c.execute(
            "INSERT INTO users(id,name,role,email,hash) VALUES(?,?,'admin',?,?)",
            (
                DEMO_ID,
                "Dr. Aravind",
                "transport.admin@example.test",
                password("RideDemo!26"),
            ),
        )
        c.execute(
            "INSERT INTO administrators(uid,scope,secret) VALUES(?,?,?)",
            (
                DEMO_ID,
                "Super Administrator",
                base64.b32encode(secrets.token_bytes(20)).decode(),
            ),
        )


def trip():
    with database() as c:
        u = one(c, "SELECT * FROM users WHERE id=?", DEMO_ID)
        require(not one(c, "SELECT id FROM trips"), "Trip already started.")
        example(c, u)


def example(c, u):
    driver, student, teacher = [
        one(c, "SELECT * FROM users WHERE id=?", uid)
        for uid in ("9000000012", "22CS1048", "FAC-402")
    ]
    ride.start(c, driver, dict(routes=["04"], bus="12", direction="college"))
    t = ride.get_trip(c, driver, "college")
    for rider in (student, teacher):
        ride.pickup(c, rider, t, "college", "waiting")
    for uid, kind, details, minutes in (
        (
            student["id"],
            "Pickup issue",
            "Can you confirm the pickup point near Perumbakkam junction?",
            None,
        ),
        (driver["id"], "Delay", "Traffic near Tambaram. Expect a 15 minute delay.", 15),
        (
            driver["id"],
            "Tyre puncture",
            "Parked safely near Tambaram. Please arrange a replacement.",
            None,
        ),
    ):
        rid = c.execute(
            "INSERT INTO reports(uid,trip,created,kind,details,delivery) VALUES(?,?,?,?,?,'Demo report')",
            (uid, t["id"], ride.now(), kind, details),
        ).lastrowid
        c.execute(
            "INSERT INTO case_state(report,bus,minutes) VALUES(?,?,?)",
            (rid, t["bus"], minutes),
        )
    log(c, u, "Example trip", "Created sample activity in this demo.")
