"""Transport office permissions, live overview and audited actions."""

import base64, hmac, re
from student_teacher_driver import ride
from student_teacher_driver.ride import one, require, note, by_id, BUSES, ROUTES

ACCESS = {
    "Super Administrator": ("fleet", "queries", "emergency", "delays", "accounts"),
    "Transport Manager": ("fleet", "queries", "emergency", "delays"),
    "Emergency Coordinator": ("fleet", "emergency", "delays"),
    "Support Staff": ("queries",),
}
DEMO_ID = "ADM-SJCE-014"


def seed(c):
    # Only upgrade an existing workspace if the original sample driver is present.
    if not ride.DEMO or one(c, "SELECT uid FROM administrators LIMIT 1"):
        return
    d = one(c, "SELECT hash FROM users WHERE id='9000000012' AND role='driver'")
    if not d or not hmac.compare_digest(
        d["hash"], ride.password("RideDemo!26", d["hash"].split(":")[0])
    ):
        return
    if c.execute(
        "INSERT OR IGNORE INTO users(id,name,role,email,hash) VALUES(?,?,'admin',?,?)",
        (
            DEMO_ID,
            "Dr. Aravind",
            "transport.admin@example.test",
            ride.password("RideDemo!26"),
        ),
    ).rowcount:
        c.execute(
            "INSERT INTO administrators(uid,scope) VALUES(?,?)",
            (DEMO_ID, next(iter(ACCESS))),
        )


def totp(secret, step):
    mac = hmac.digest(base64.b32decode(secret), step.to_bytes(8, "big"), "sha1")
    offset = mac[-1] & 15
    value = int.from_bytes(mac[offset : offset + 4], "big") & 0x7FFFFFFF
    return f"{value%1000000:06d}"


def verify(c, user, p):
    a = one(c, "SELECT * FROM administrators WHERE uid=?", user["id"])
    error = "Check your administrative role, college email and verification code."
    require(
        a
        and a["scope"] == p.get("scope")
        and user["email"] == p.get("email", "").strip().lower(),
        error,
        401,
    )
    if not a["secret"]:
        require(ride.DEMO and user["id"] == DEMO_ID, error, 401)
        return
    step = ride.now() // 30
    code = p.get("code", "")
    require(isinstance(code, str) and re.fullmatch("[0-9]{6}", code), error, 401)
    match = next(
        (
            s
            for s in (step, step - 1, step + 1)
            if hmac.compare_digest(totp(a["secret"], s), code)
        ),
        None,
    )
    require(
        match is not None
        and c.execute(
            "UPDATE administrators SET last_code=? WHERE uid=? AND last_code<?",
            (match, a["uid"], match),
        ).rowcount,
        error,
        401,
    )


CASES = """SELECT r.*,u.name,u.role,u.route,u.stop,COALESCE(s.bus,t.bus) bus,
 COALESCE(s.status,'New') status,COALESCE(s.revision,0) revision,
 COALESCE(s.urgent,0) urgent,s.minutes,s.replacement,s.backup,
 CASE WHEN u.role!='driver' THEN 'queries' WHEN r.kind='Delay' THEN 'delays' ELSE 'emergency' END AS area
 FROM reports r JOIN users u ON r.uid=u.id
 LEFT JOIN trips t ON t.id=r.trip LEFT JOIN case_state s ON s.report=r.id"""


def rows(c, sql, *args):
    return [dict(r) for r in c.execute(sql, args)]


def state(c, u, scope):
    access = ACCESS[scope]
    stamp = ride.now()
    day = ride.DAY(stamp)
    data = dict(
        now=stamp, day=day, user={"name": u["name"], "scope": scope}, access=access
    )
    allowed = [s for s in access if s in ("queries", "emergency", "delays")]
    data["cases"] = rows(
        c,
        "SELECT * FROM ("
        + CASES
        + ") WHERE area IN ("
        + ",".join("?" for _ in allowed)
        + ") ORDER BY id DESC",
        *allowed,
    )
    visible = {r["id"]: r for r in data["cases"]}
    for r in visible.values():
        r["urgent"] = bool(
            r["urgent"] or r["kind"] in ("Accident", "Medical emergency", "Safety")
        )
        if "fleet" not in access:
            r.pop("lat", None)
            r.pop("lon", None)
        r["log"] = []
    for item in c.execute(
        """SELECT l.report,l.created,l.action,l.details,u.name FROM office_log l
    JOIN users u ON u.id=l.admin WHERE l.report IS NOT NULL ORDER BY l.id DESC"""
    ):
        if item["report"] in visible:
            visible[item["report"]]["log"].append(dict(item))
    if "accounts" in access:
        data["pending"] = rows(
            c,
            "SELECT id,name,email,role FROM users WHERE active=0 AND role IN ('teacher','driver')",
        )
        data["activity"] = rows(
            c,
            "SELECT l.created,l.action,l.details,u.name FROM office_log l JOIN users u ON u.id=l.admin WHERE l.report IS NULL ORDER BY l.id DESC LIMIT 8",
        )
    if "fleet" in access:
        trips = rows(
            c,
            "SELECT t.*,u.name FROM trips t JOIN users u ON t.driver=u.id WHERE t.ended IS NULL ORDER BY t.bus",
        )
        for t in trips:
            ride.info(t)
            ride.expire(c, t)
            t["routes"] = [
                x[0]
                for x in c.execute("SELECT route FROM claims WHERE trip=?", (t["id"],))
            ]
            t["fresh"] = bool(t["gps"] and stamp - t["gps"] <= 45)
            t["eta"] = ride.estimates(t)
            t["riders"] = len(ride.audience(c, t))
        data.update(
            trips=trips,
            tiles=ride.street_tiles_enabled(),
            buses=BUSES,
            points=ride.POINTS,
            routes=ROUTES,
            holds=rows(
                c,
                """SELECT h.direction,h.route,h.stop,h.trip,h.status,u.role,count(*) total FROM holds h
            JOIN users u ON u.id=h.uid WHERE h.day=? AND h.status IN ('waiting','boarded','expired')
            GROUP BY h.direction,h.route,h.stop,h.trip,h.status,u.role""",
                day,
            ),
            available=rows(
                c,
                """SELECT id,name,buses FROM users WHERE role='driver' AND active=1 AND
          id NOT IN (SELECT driver FROM trips WHERE ended IS NULL) AND id NOT IN
          (SELECT backup FROM case_state WHERE status='Dispatched')""",
            ),
            trends=rows(
                c,
                """SELECT a.route,count(*) total FROM reports r JOIN claims a ON a.trip=r.trip
          WHERE r.kind='Delay' AND r.created>=? GROUP BY a.route ORDER BY total DESC""",
                stamp - 30 * 86400,
            ),
        )
    data["canSample"] = can_sample(c, u) and "accounts" in access
    return data


def log(c, u, action, details, report=None):
    c.execute(
        "INSERT INTO office_log(created,admin,report,action,details) VALUES(?,?,?,?,?)",
        (ride.now(), u["id"], report, action, details),
    )


def message(p):
    text = p.get("text", "").strip()
    require(1 <= len(text) <= 800, "Write a message of up to 800 characters.")
    return text


def broadcast(c, t, text):
    require(t and not t["ended"], "An active trip is required.", 409)
    for rider in ride.audience(c, t):
        note(c, rider["id"], f"Transport office · Bus {t['bus']} · {text}", "incident")


def account(c, u, p):
    a = one(
        c,
        "SELECT * FROM users WHERE id=? AND active=0 AND role IN ('teacher','driver')",
        p["uid"],
    )
    require(a, "Application already reviewed.", 409)
    if p["op"] == "Reject":
        c.execute("UPDATE users SET active=-1 WHERE id=?", (a["id"],))
    else:
        require(p["op"] == "Approve", "Unknown approval action.")
        route = stop = None
        buses = ""
        if a["role"] == "driver":
            buses = p["bus"]
            require(buses in BUSES, "Choose an authorised bus.")
        else:
            route, stop = p["route"], p["stop"]
            require(
                route in ROUTES and stop in ROUTES[route][:-1], "Choose a valid stop."
            )
        c.execute(
            "UPDATE users SET active=1,buses=?,route=?,stop=? WHERE id=?",
            (buses, route, stop, a["id"]),
        )
        note(c, a["id"], "Your transport account has been approved.")
    log(c, u, p["op"], a["role"] + " · " + a["id"])


def dispatch(c, r, t, p):
    bus, driver = p["bus"], p["driver"]
    backup = one(
        c, "SELECT * FROM users WHERE role='driver' AND active=1 AND id=?", driver
    )
    require(
        t
        and t["phase"] in ("moving", "waiting")
        and backup
        and bus in BUSES
        and bus in backup["buses"].split(","),
        "Choose an authorised driver and bus for a live trip.",
    )
    require(
        not one(
            c,
            "SELECT id FROM trips WHERE ended IS NULL AND (bus=? OR driver=?)",
            bus,
            driver,
        )
        and not one(
            c,
            "SELECT s.report FROM case_state s JOIN reports r ON s.report=r.id WHERE s.status='Dispatched' AND (s.replacement=? OR s.backup=? OR r.trip=?)",
            bus,
            driver,
            t["id"],
        ),
        "Replacement or trip is already assigned.",
        409,
    )
    c.execute(
        "UPDATE case_state SET backup=?,replacement=? WHERE report=?",
        (driver, bus, r["id"]),
    )
    note(
        c,
        driver,
        f"Replacement requested · Bus {bus} for Bus {t['bus']} near {t['path'][t['idx']]}. Contact the office to coordinate the handover.",
        "incident",
    )
    return f"Bus {bus} · {backup['name']}"


def change(c, u, p, access):
    rid = p["id"]
    r = one(c, CASES + " WHERE r.id=?", rid)
    require(r and r["area"] in access, "No access to that report.", 403)
    require(
        r["revision"] == p["revision"] and r["status"] != "Resolved",
        "Report changed. Refresh to review.",
        409,
    )
    c.execute(
        "INSERT OR IGNORE INTO case_state(report,bus) VALUES(?,?)", (rid, r["bus"])
    )
    t = by_id(c, r["trip"])
    op = p["op"]
    current = status = r["status"]
    text = ""
    if op in ("Reply", "Internal note", "Notify riders"):
        text = message(p)
        if op == "Notify riders":
            require(r["area"] != "queries", "Use a private reply for tickets.", 403)
            broadcast(c, t, text)
        elif op == "Reply" and current == "New":
            status = "In progress" if r["area"] == "queries" else "Acknowledged"
    elif op == "Escalate":
        c.execute("UPDATE case_state SET urgent=1 WHERE report=?", (rid,))
    elif op == "Update delay" and r["area"] == "delays":
        minutes = p["minutes"]
        require(
            type(minutes) == int and 1 <= minutes <= 720,
            "Enter a delay between 1 and 720 minutes.",
        )
        c.execute("UPDATE case_state SET minutes=? WHERE report=?", (minutes, rid))
        text = f"{minutes} min"
        status = "Acknowledged"
    elif op == "Acknowledge" and current == "New":
        status = "In progress" if r["area"] == "queries" else "Acknowledged"
    elif (
        op == "Dispatch"
        and r["area"] == "emergency"
        and current in ("Acknowledged", "Assistance")
    ):
        text = dispatch(c, r, t, p)
        status = "Dispatched"
    elif op == "Assistance" and r["area"] == "emergency" and current == "Acknowledged":
        status = "Assistance"
        text = message(p)
    elif op == "Transfer" and current == "Dispatched":
        require(
            t and t["phase"] in ("moving", "waiting") and p.get("confirmed") is True,
            "Confirm the physical handover first.",
        )
        require(
            one(
                c,
                "SELECT id FROM users WHERE id=? AND active=1 AND role='driver'",
                r["backup"],
            ),
            "The replacement driver is no longer available.",
            409,
        )
        c.execute(
            """UPDATE trips SET bus=?,driver=?,lat=NULL,lon=NULL,gps=NULL,accuracy=NULL,
        capacity='Not reported',updated=? WHERE id=?""",
            (r["replacement"], r["backup"], ride.now(), t["id"]),
        )
        text = f"Service transferred to Bus {r['replacement']}."
        broadcast(c, t, text)
        note(c, r["backup"], text + " Continue the active trip.", "incident")
        status = "Transferred"
    elif op == "Approve stop" and r["kind"] == "Stop change":
        require(
            "accounts" in access,
            "Only super administrators can change assignments.",
            403,
        )
        route, stop = p["route"], p["stop"]
        require(
            route in ROUTES
            and stop in ROUTES[route][:-1]
            and p.get("confirmed") is True,
            "Check the new stop and confirm approval.",
        )
        require(
            (route, stop) != (r["route"], r["stop"]),
            "Choose a different pickup assignment.",
        )
        require(
            (r["route"], r["stop"]) == (p["fromRoute"], p["fromStop"]),
            "The current assignment has changed. Refresh.",
            409,
        )
        require(
            not one(
                c,
                """SELECT id FROM holds WHERE uid=? AND day=? AND status='waiting'
            UNION ALL SELECT t.id FROM trips t JOIN claims a ON a.trip=t.id
            WHERE t.ended IS NULL AND a.route IN (?,?) LIMIT 1""",
                r["uid"],
                ride.DAY(ride.now()),
                r["route"],
                route,
            ),
            "Wait until both routes are idle and any pending pickup has cleared.",
            409,
        )
        c.execute("UPDATE users SET route=?,stop=? WHERE id=?", (route, stop, r["uid"]))
        text = f"Pickup changed from Route {r['route']} · {r['stop']} to Route {route} · {stop}."
        status = "Resolved"
    elif op == "Resolve":
        text = message(p)
        if r["area"] == "emergency":
            require(
                p.get("confirmed") is True,
                "Confirm passenger safety before resolution.",
            )
        if current == "Dispatched":
            note(
                c,
                r["backup"],
                f"Incident #{rid} closed. Replacement assignment cancelled.",
                "incident",
            )
        status = "Resolved"
    else:
        raise ride.Problem("Invalid report action.")
    if op not in ("Internal note", "Notify riders", "Escalate"):
        note(
            c,
            r["uid"],
            f"Transport office · #{rid} · {status}" + (" · " + text if text else ""),
            "incident",
        )
    c.execute(
        "UPDATE case_state SET status=?,revision=revision+1 WHERE report=?",
        (status, rid),
    )
    log(c, u, op, text, rid)


def operate(c, u, action, p):
    a = one(c, "SELECT * FROM administrators WHERE uid=?", u["id"])
    require(
        a and a["scope"] in ACCESS and (a["secret"] or ride.DEMO),
        "Office access required.",
        403,
    )
    access = ACCESS[a["scope"]]
    if action == "admin-example" and "accounts" in access:
        example(c, u)
    elif action == "admin-case":
        change(c, u, p, access)
    elif action == "admin-account" and "accounts" in access:
        account(c, u, p)
    elif action == "admin-announce" and "fleet" in access:
        t = by_id(c, p["trip"])
        text = message(p)
        broadcast(c, t, text)
        note(c, t["driver"], "Transport office · " + text, "incident")
        log(c, u, "Announcement", f"Bus {t['bus']} · {text}")
    else:
        require(action == "admin-state", "Not available for your role.", 403)
    return state(c, u, a["scope"])


def can_sample(c, u):
    return bool(
        ride.DEMO
        and u["id"] == DEMO_ID
        and not one(
            c,
            "SELECT id FROM trips UNION ALL SELECT id FROM reports UNION ALL SELECT id FROM holds LIMIT 1",
        )
        and one(
            c,
            "SELECT COUNT(*) n FROM users WHERE active=1 AND id IN ('9000000012','22CS1048','FAC-402')",
        )["n"]
        == 3
    )


def example(c, u):
    require(can_sample(c, u), "Examples require a fresh demo.", 409)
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
