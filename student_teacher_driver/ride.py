"""SJCE Ride. Domain operations run inside a single SQLite transaction per request."""

import json, os, sqlite3, re, math, secrets, hashlib, time, datetime as dt
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar

REQUEST_DB = ContextVar("request_db", default=None)

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.environ.get("RIDE_DB", ROOT / "data/ride.sqlite3"))
NETWORK = json.loads((ROOT / "shared/network.json").read_text())
ROUTES, POINTS, BUSES, SLOTS = (
    NETWORK[k] for k in ("routes", "stops", "buses", "slots")
)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
DEMO = os.environ.get("RIDE_DEMO", "1") == "1"
DAY = lambda t: dt.datetime.fromtimestamp(t, IST).date().isoformat()
now = lambda: int(time.time())


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password(raw, salt=None):
    salt = salt or secrets.token_hex(16)
    return (
        salt
        + ":"
        + hashlib.scrypt(
            raw.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=2, maxmem=67108864
        ).hex()
    )


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def require(test, message, status=400):
    if not test:
        raise Problem(message, status)


def one(c, sql, *args):
    row = c.execute(sql, args).fetchone()
    return dict(row) if row else None


@contextmanager
def database():
    if REQUEST_DB.get() is not None:
        with REQUEST_DB.get() as c:
            yield c
        return
    c = sqlite3.connect(DB, timeout=8)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        with c:
            c.execute("BEGIN IMMEDIATE")
            yield c
    finally:
        c.close()


def init():
    if REQUEST_DB.get() is None:
        DB.parent.mkdir(exist_ok=True, parents=True)
    with database() as c:
        c.executescript((ROOT / "shared/schema.sql").read_text())
        if DEMO and not one(c, "SELECT id FROM users LIMIT 1"):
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
        from admin_portal import admin

        admin.seed(c)
        if not DEMO:
            require(
                not one(c, "SELECT uid FROM administrators WHERE secret IS NULL"),
                "Use a separate database for real accounts.",
            )
            for row in c.execute(
                "SELECT hash FROM users WHERE id IN ('22CS1048','22CS1049','FAC-402','9000000012','9000000008')"
            ):
                require(
                    password("RideDemo!26", row[0].split(":")[0]) != row[0],
                    "Choose a fresh RIDE_DB for non-demo use.",
                )


def note(c, uid, body, kind="trip", key=None):
    c.execute(
        "INSERT OR IGNORE INTO messages(uid,created,body,kind,dedup) VALUES(?,?,?,?,?)",
        (uid, now(), body, kind, key),
    )


def audience(c, t):
    return c.execute(
        "SELECT id,stop,prefs FROM users WHERE active=1 AND route IN (SELECT route FROM claims WHERE trip=?)",
        (t["id"],),
    ).fetchall()


def info(t):
    if t:
        t["path"] = json.loads(t["path"])
    return t


def by_id(c, num):
    return info(one(c, "SELECT * FROM trips WHERE id=?", num))


def get_trip(c, u, direction):
    if u["role"] == "driver":
        return info(
            one(c, "SELECT * FROM trips WHERE driver=? AND ended IS NULL", u["id"])
        )
    return info(
        one(
            c,
            """SELECT t.* FROM trips t JOIN claims a ON t.id=a.trip
        WHERE a.route=? AND a.direction=? AND a.day=?""",
            u["route"],
            direction,
            DAY(now()),
        )
    )


def distance(a, b):
    return 111195 * math.hypot(
        a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians(a[0]))
    )


def estimates(t):
    path = t["path"]
    result = [None] * len(path)
    if t["phase"] == "ended":
        return result
    i = t["idx"]
    fresh = t["gps"] and now() - t["gps"] <= 45
    pos = (t["lat"], t["lon"]) if fresh else POINTS[path[max(0, i - 1)]]
    seconds = 0
    for j in range(i, len(path)):
        target = POINTS[path[j]]
        if j != i or t["phase"] == "moving":
            seconds += max(60, distance(pos, target) / 5.6)
        result[j] = math.ceil(seconds / 60)
        pos = target
    return result


def alerts(c, t):
    if t["phase"] in ("ended", "complete"):
        return
    estimates_by_stop = estimates(t)
    for r in audience(c, t):
        j = t["path"].index(r["stop"])
        remaining = j - t["idx"]
        if remaining < 0:
            continue
        pref = json.loads(r["prefs"])
        if (
            not pref["enabled"]
            or dt.datetime.fromtimestamp(now(), IST).weekday() not in pref["days"]
        ):
            continue
        if one(
            c,
            "SELECT id FROM holds WHERE trip=? AND uid=? AND status IN ('skipped','cancelled')",
            t["id"],
            r["id"],
        ):
            continue
        eta = estimates_by_stop[j]
        bus = f"Bus {t['bus']}"
        key = str(t["id"]) + "-"
        if remaining == 0 and t["phase"] == "waiting":
            note(c, r["id"], f"{bus} is at {r['stop']}.", "alarm", key + "here")
            continue
        # One message when both thresholds are crossed together.
        rules = []
        if pref["stops"] and remaining <= pref["stops"]:
            rules.append("distance")
        if pref["minutes"] and eta <= pref["minutes"]:
            rules.append("time")
        rules = [
            k
            for k in rules
            if not one(
                c,
                "SELECT id FROM messages WHERE uid=? AND dedup IN (?,?)",
                r["id"],
                key + k,
                key + "both",
            )
        ]
        if rules:
            text = (
                f"{remaining} stop{'s' if remaining!=1 else ''} away"
                if remaining
                else "next stop"
            )
            note(
                c,
                r["id"],
                f"{bus} • {r['stop']} is {text}. About {eta} min.",
                "alarm",
                key + ("both" if len(rules) == 2 else rules[0]),
            )


def counts(c, t):
    return {
        s: {"student": a, "teacher": b}
        for s, a, b in c.execute(
            """SELECT h.stop,sum(u.role='student'),sum(u.role='teacher')
        FROM holds h JOIN users u ON h.uid=u.id WHERE h.trip=? AND h.status='waiting' GROUP BY h.stop""",
            (t["id"],),
        )
    }


def street_tiles_enabled():
    return os.getenv("RIDE_TILES", "1") == "1"


def itinerary(routes, direction):
    path = ROUTES[routes[0]][:]
    for route in routes[1:]:
        stops = ROUTES[route]
        for i, stop in enumerate(stops):
            if stop not in path:
                common = next(s for s in stops[i + 1:] if s in path)
                path.insert(path.index(common), stop)
    return path[::-1] if direction == "home" else path


def start(c, u, p):
    routes = p["routes"]
    require(
        type(routes) == list
        and 1 <= len(routes) <= 2
        and all(r in ROUTES for r in routes)
        and len(set(routes)) == len(routes),
        "Choose one or two distinct routes.",
    )
    bus = p["bus"]
    require(
        bus in u["buses"].split(",") and bus in BUSES, "Choose an authorised bus.", 403
    )
    direction = p["direction"]
    require(
        not one(
            c,
            "SELECT report FROM case_state WHERE status='Dispatched' AND (backup=? OR replacement=?)",
            u["id"],
            bus,
        ),
        "Reserved for a replacement trip. Contact transport.",
        409,
    )
    day = DAY(now())
    path = itinerary(routes, direction)
    try:
        num = c.execute(
            """INSERT INTO trips(driver,day,direction,slot,bus,path,started,updated)
                        VALUES(?,?,?,?,?,?,?,?)""",
            (
                u["id"],
                day,
                direction,
                SLOTS[direction],
                bus,
                json.dumps(path),
                now(),
                now(),
            ),
        ).lastrowid
        for r in routes:
            c.execute(
                "INSERT INTO claims VALUES(?,?,?,?,?)",
                (day, direction, SLOTS[direction], r, num),
            )
            c.execute(
                "UPDATE holds SET trip=? WHERE day=? AND route=? AND direction=?",
                (num, day, r, direction),
            )
    except sqlite3.IntegrityError:
        raise Problem(
            "This trip slot, driver or bus is already claimed. Refresh and choose another.",
            409,
        )
    t = by_id(c, num)
    for a in audience(c, t):
        note(c, a["id"], f"Bus {bus} has started towards {direction}.")
    for s, totals in counts(c, t).items():
        note(
            c,
            u["id"],
            f"Wait at {s} • {sum(totals.values())} requested pickup.",
            "pickup",
        )
    alerts(c, t)


def event(c, t, action):
    c.execute(
        "INSERT INTO events(trip,stamp,stop,action) VALUES(?,?,?,?)",
        (t["id"], now(), t["path"][t["idx"]], action),
    )


def arrive(c, t):
    s = t["path"][t["idx"]]
    n = sum(counts(c, t).get(s, {}).values())
    final = t["idx"] == len(t["path"]) - 1
    phase = "complete" if final and not n else "waiting"
    c.execute(
        "UPDATE trips SET phase=?,arrived=?,deadline=?,updated=? WHERE id=?",
        (phase, now(), now() + 60 if n else None, now(), t["id"]),
    )
    event(c, t, "arrived")
    if n:
        note(
            c,
            t["driver"],
            f"Wait at {s} for {n} passenger{'s' if n!=1 else ''}.",
            "pickup",
        )
    alerts(c, by_id(c, t["id"]))


def advance(c, t, status, reason):
    s = t["path"][t["idx"]]
    for row in c.execute(
        "SELECT uid FROM holds WHERE trip=? AND stop=? AND status='waiting'",
        (t["id"], s),
    ):
        note(c, row[0], f"{s} • {reason}", "pickup")
    c.execute(
        "UPDATE holds SET status=? WHERE trip=? AND stop=? AND status='waiting'",
        (status, t["id"], s),
    )
    event(c, t, reason)
    last = t["idx"] == len(t["path"]) - 1
    c.execute(
        """UPDATE trips SET idx=?,phase=?,deadline=NULL,updated=? WHERE id=?""",
        (
            t["idx"] if last else t["idx"] + 1,
            "complete" if last else "moving",
            now(),
            t["id"],
        ),
    )
    alerts(c, by_id(c, t["id"]))


def expire(c, t):
    if t and t["phase"] == "waiting" and t["deadline"] and now() >= t["deadline"]:
        s = t["path"][t["idx"]]
        for row in c.execute(
            "SELECT uid FROM holds WHERE trip=? AND stop=? AND status='waiting'",
            (t["id"], s),
        ):
            note(c, row[0], f"Pickup window closed at {s}.", "pickup")
        c.execute(
            "UPDATE holds SET status='expired' WHERE trip=? AND stop=? AND status='waiting'",
            (t["id"], s),
        )
        c.execute("UPDATE trips SET deadline=NULL WHERE id=?", (t["id"],))
        event(c, t, "hold expired")
        t["deadline"] = None


def driver_action(c, t, action, p):
    require(t and t["id"] == p["trip"], "Trip has changed. Refresh.", 409)
    require(t["idx"] == p["idx"], "Stop has changed. Refresh.", 409)
    phase = t["phase"]
    if action == "end":
        require(
            phase == "complete" and p.get("empty") is True,
            "Confirm that the bus is empty at the final stop.",
        )
        c.execute("UPDATE trips SET phase='ended',ended=? WHERE id=?", (now(), t["id"]))
        event(c, t, "confirmed empty")
        for a in audience(c, t):
            note(c, a["id"], f"Bus {t['bus']} finished its trip.")
        return
    require(phase in ("moving", "waiting"), "Trip is complete.")
    if action == "gps":
        lat, lon, acc = [float(p[k]) for k in ("lat", "lon", "accuracy")]
        require(
            -90 <= lat <= 90 and -180 <= lon <= 180 and 0 <= acc <= 5000,
            "Invalid location.",
        )
        require(abs(float(p["timestamp"]) - now()) <= 45, "Location expired.")
        c.execute(
            "UPDATE trips SET lat=?,lon=?,accuracy=?,gps=? WHERE id=?",
            (lat, lon, acc, now(), t["id"]),
        )
        dist = distance([lat, lon], POINTS[t["path"][t["idx"]]])
        if acc <= 50 and phase == "moving" and dist <= 85:
            event(c, t, "GPS arrival")
            arrive(c, t)
        elif (
            acc <= 50
            and phase == "waiting"
            and not t["deadline"]
            and dist > 180
            and t["gps"]
            and one(
                c,
                "SELECT id FROM events WHERE trip=? AND stop=? AND action='GPS arrival'",
                t["id"],
                t["path"][t["idx"]],
            )
        ):
            advance(c, t, "expired", "Departed")
        else:
            alerts(c, by_id(c, t["id"]))
    elif action == "capacity":
        require(
            p["value"] in ("Seats available", "Standing only", "Full"),
            "Invalid capacity.",
        )
        c.execute("UPDATE trips SET capacity=? WHERE id=?", (p["value"], t["id"]))
        event(c, t, p["value"])
    elif action == "arrive":
        require(phase == "moving", "Already at this stop.", 409)
        arrive(c, t)
    elif action == "depart":
        require(phase == "waiting", "Mark arrival first.")
        boarded = p.get("boarded") is True
        require(
            not t["deadline"] or boarded,
            "Wait for passengers or confirm everyone boarded.",
            409,
        )
        advance(
            c,
            t,
            "boarded" if boarded else "expired",
            "Boarding confirmed" if boarded else "Departed",
        )
    elif action == "skip":
        require(
            phase == "moving" and t["idx"] < len(t["path"]) - 1,
            "Cannot skip this stop.",
        )
        reason = p["reason"]
        require(
            reason in ("Road blocked", "Bus full", "No requests"), "Choose a reason."
        )
        if reason == "No requests":
            require(
                t["path"][t["idx"]] not in counts(c, t),
                "Pickups are pending here.",
                409,
            )
        advance(c, t, "missed", "Skipped • " + reason)
    else:
        raise Problem("Unknown action.", 404)


def pickup(c, u, t, direction, status):
    require(
        status in ("waiting", "cancelled", "skipped", "boarded"),
        "Invalid pickup choice.",
    )
    day = DAY(now())
    stop = u["stop"]
    old = one(
        c,
        "SELECT * FROM holds WHERE day=? AND direction=? AND uid=?",
        day,
        direction,
        u["id"],
    )
    if old and old["status"] == status:
        return
    require(not old or old["status"] != "boarded", "Boarding already confirmed.", 409)
    if status == "boarded":
        require(
            t
            and t["phase"] == "waiting"
            and t["path"][t["idx"]] == stop
            and t["deadline"]
            and old
            and old["status"] == "waiting",
            "Boarding is only available during an active pickup.",
            409,
        )
    if t:
        require(
            t["phase"] in ("moving", "waiting") and t["path"].index(stop) >= t["idx"],
            "Pickup has closed.",
            409,
        )
        if t["phase"] == "waiting" and t["path"][t["idx"]] == stop:
            require(
                status != "waiting" and old and old["status"] == "waiting",
                "This stop is closed to new holds.",
                409,
            )
        require(
            status != "waiting" or t["capacity"] != "Full",
            "Bus is currently full.",
            409,
        )
    require(
        status != "cancelled" or old and old["status"] == "waiting",
        "No active request.",
    )
    c.execute(
        """INSERT INTO holds(day,direction,uid,route,stop,status,stamp,trip) VALUES(?,?,?,?,?,?,?,?)
        ON CONFLICT(day,direction,uid) DO UPDATE SET status=excluded.status,stamp=excluded.stamp,trip=excluded.trip""",
        (day, direction, u["id"], u["route"], stop, status, time.time(), t and t["id"]),
    )
    if t:
        n = sum(counts(c, t).get(stop, {}).values())
        if n == 0 and t["phase"] == "waiting" and t["path"][t["idx"]] == stop:
            c.execute("UPDATE trips SET deadline=NULL WHERE id=?", (t["id"],))
        note(
            c,
            t["driver"],
            (
                f"Wait at {stop} • {n} requested pickup."
                if n
                else f"{stop} • No pending pickups."
            ),
            "pickup",
        )
    note(
        c,
        u["id"],
        f"{stop} • "
        + {
            "waiting": "Pickup requested",
            "cancelled": "Request cancelled",
            "skipped": "Not travelling",
            "boarded": "Boarding confirmed",
        }[status],
        "pickup",
    )


def snapshot(c, u, direction):
    t = get_trip(c, u, direction)
    expire(c, t)
    day = DAY(now())
    data = dict(
        user={k: u[k] for k in ("id", "name", "role", "route", "stop")},
        prefs=json.loads(u["prefs"]),
        now=now(),
        day=day,
        trip=t,
        direction=direction,
        demo=DEMO,
        slots=SLOTS,
        office=os.getenv("RIDE_OFFICE_PHONE", ""),
        tiles=street_tiles_enabled(),
    )
    if t:
        if t["phase"] == "complete":
            t["covered"] = one(
                c,
                "SELECT count(*) AS n FROM events WHERE trip=? AND action='arrived'",
                t["id"],
            )["n"]
        t["eta"] = estimates(t)
        t["fresh"] = bool(t["gps"] and now() - t["gps"] <= 45)
    if u["role"] == "driver":
        data.update(
            routes=ROUTES,
            points=POINTS,
            buses={k: BUSES[k] for k in u["buses"].split(",") if k in BUSES},
            taken=[
                r[0]
                for r in c.execute(
                    "SELECT route FROM claims WHERE day=? AND direction=?",
                    (day, direction),
                )
            ],
            counts=counts(c, t) if t else {},
            requests=[
                dict(r)
                for r in c.execute(
                    """SELECT route,stop,count(*) AS total FROM holds WHERE day=? AND direction=?
             AND status='waiting' AND trip IS NULL GROUP BY route,stop""",
                    (day, direction),
                )
            ],
        )
    else:
        plan = ROUTES[u["route"]][:]
        if direction == "home":
            plan.reverse()
        hold = one(
            c,
            "SELECT status,stamp FROM holds WHERE day=? AND uid=? AND direction=?",
            day,
            u["id"],
            direction,
        )
        if hold and hold["status"] == "waiting":
            hold["position"] = one(
                c,
                """SELECT count(*) AS n FROM holds WHERE day=? AND direction=? AND stop=? AND status='waiting'
                AND stamp<=? AND ((trip IS NULL AND route=?) OR trip=?)""",
                day,
                direction,
                u["stop"],
                hold["stamp"],
                u["route"],
                t and t["id"],
            )["n"]
        data.update(
            plan=plan,
            hold=hold,
            points={s: POINTS[s] for s in (t["path"] if t else plan)},
        )
        if t:
            t.pop("driver")
            t.pop("deadline")
            if t["phase"] == "ended":
                t["lat"] = t["lon"] = t["gps"] = None
                t["fresh"] = False
    data["reports"] = [
        dict(r)
        for r in c.execute(
            "SELECT r.id,r.created,r.kind,r.details,r.delivery,COALESCE(s.status,'New') status FROM reports r LEFT JOIN case_state s ON s.report=r.id WHERE r.uid=? ORDER BY r.id DESC LIMIT 12",
            (u["id"],),
        )
    ]
    data["messages"] = [
        dict(r)
        for r in c.execute(
            "SELECT id,created,kind,body,seen FROM messages WHERE uid=? ORDER BY id DESC LIMIT 40",
            (u["id"],),
        )
    ]
    return data


def operate(c, token, action, p):
    u = one(
        c,
        "SELECT users.* FROM sessions JOIN users ON uid=users.id WHERE token=? AND expires>? AND active=1",
        digest(token),
        now(),
    )
    require(u, "Sign in to continue.", 401)
    if action == "logout":
        c.execute("DELETE FROM sessions WHERE token=?", (digest(token),))
        return {}
    if u["role"] == "admin":
        from admin_portal import admin

        return admin.operate(c, u, action, p)
    require(not action.startswith("admin-"), "Office access required.", 403)

    direction = p.get("direction", "college")
    require(direction in SLOTS, "Choose a direction.")
    t = get_trip(c, u, direction)
    expire(c, t)
    if action == "read":
        c.execute(
            "UPDATE messages SET seen=1 WHERE uid=? AND id<=?",
            (u["id"], int(p["last"])),
        )
    elif action == "report":
        kind, details = p["kind"], p["details"].strip()
        allowed = (
            [
                "Accident",
                "Breakdown",
                "Tyre puncture",
                "Medical emergency",
                "Delay",
                "Road blocked",
            ]
            if u["role"] == "driver"
            else ["Stop change", "Pickup issue", "Safety", "Other"]
        )
        require(
            kind in allowed and 0 < len(details) <= 1200,
            "Choose a category and add details.",
        )
        fresh = t and t["gps"] and now() - t["gps"] <= 45 and t["phase"] != "ended"
        rid = c.execute(
            "INSERT INTO reports(uid,trip,created,kind,details,lat,lon) VALUES(?,?,?,?,?,?,?)",
            (
                u["id"],
                t and t["id"],
                now(),
                kind,
                details,
                t["lat"] if fresh else None,
                t["lon"] if fresh else None,
            ),
        ).lastrowid
        minutes = p.get("minutes") if kind == "Delay" else None
        require(
            minutes is None or (type(minutes) == int and 1 <= minutes <= 720),
            "Enter a valid delay.",
        )
        c.execute(
            "INSERT INTO case_state(report,bus,minutes) VALUES(?,?,?)",
            (rid, t and t["bus"], minutes),
        )
        if t and u["role"] == "driver":
            for a in audience(c, t):
                note(
                    c,
                    a["id"],
                    f"Bus {t['bus']} • {kind} reported. "
                    + (
                        f"Estimated delay {minutes} min."
                        if minutes
                        else "Trip timing may change."
                    ),
                    "incident",
                )
        return {"id": rid}
    elif action == "pickup":
        require(u["role"] != "driver", "Rider access required.", 403)
        require(
            "stop" not in p or p["stop"] == u["stop"],
            "Only your assigned stop is permitted.",
            403,
        )
        pickup(c, u, t, direction, p["status"])
    elif action == "prefs":
        require(u["role"] != "driver", "Rider access required.", 403)
        r = p["prefs"]
        require(
            r["stops"] in [0, 1, 2, 3]
            and r["minutes"] in [0, 5, 10, 15]
            and type(r["enabled"]) == bool
            and type(r["vibrate"]) == bool
            and type(r["days"]) == list
            and all(type(i) == int and 0 <= i <= 6 for i in r["days"])
            and len(r["days"]) <= 7,
            "Invalid reminder settings.",
        )
        c.execute(
            "UPDATE users SET prefs=? WHERE id=?",
            (
                json.dumps(
                    {
                        k: r[k]
                        for k in ["stops", "minutes", "enabled", "vibrate", "days"]
                    }
                ),
                u["id"],
            ),
        )
        u = one(c, "SELECT * FROM users WHERE id=?", u["id"])
    elif action != "state":
        require(u["role"] == "driver", "Driver access required.", 403)
        if action == "start":
            start(c, u, p)
        else:
            driver_action(c, t, action, p)
    return snapshot(c, u, direction)
