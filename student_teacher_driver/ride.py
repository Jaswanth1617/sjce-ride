"""SJCE Ride. Domain operations run inside a single database transaction per request."""

import json, os, sqlite3, re, math, secrets, hashlib, time, datetime as dt
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar
from shared import db, security, push
from . import schedule

REQUEST_DB = ContextVar("request_db", default=None)

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.environ.get("RIDE_DB", ROOT / "data/college.sqlite3"))
NETWORK = json.loads((ROOT / "shared/network.json").read_text())
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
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
    if db.is_postgres():
        with db.connect_postgres_transaction() as c:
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
    if REQUEST_DB.get() is None and not db.is_postgres():
        DB.parent.mkdir(exist_ok=True, parents=True)
    with database() as c:
        db.acquire_init_lock(c)
        c.executescript(db.schema_path(c).read_text(encoding="utf-8"))
        if not db.is_pg_conn(c):
            cols = {r[1] for r in c.execute("PRAGMA table_info(trips)")}
            if "gps_ts" not in cols:
                c.execute("ALTER TABLE trips ADD COLUMN gps_ts REAL")
            scols = {r[1] for r in c.execute("PRAGMA table_info(sessions)")}
            if "created" not in scols:
                c.execute("ALTER TABLE sessions ADD COLUMN created INTEGER")
            if "ip" not in scols:
                c.execute("ALTER TABLE sessions ADD COLUMN ip TEXT DEFAULT ''")
            if "device" not in scols:
                c.execute("ALTER TABLE sessions ADD COLUMN device TEXT DEFAULT ''")
            ccols = {r[1] for r in c.execute("PRAGMA table_info(case_state)")}
            if "verified_by" not in ccols:
                c.execute(
                    "ALTER TABLE case_state ADD COLUMN verified_by TEXT REFERENCES administrators"
                )
            if "verified_at" not in ccols:
                c.execute("ALTER TABLE case_state ADD COLUMN verified_at INTEGER")
        security.cleanup_stale_data(c, now())
        require(
            not one(c, "SELECT uid FROM administrators WHERE secret IS NULL"),
            "Use a separate database for college accounts.",
        )
    if REQUEST_DB.get() is None and not db.is_postgres() and DB.exists():
        security.secure_file_mode(DB)


def network(c):
    row = one(c, "SELECT config FROM transport_network WHERE id=1")
    net = json.loads(row["config"]) if row else json.loads(json.dumps(NETWORK))
    return schedule.overlay(net)


def note(c, uid, body, kind="trip", key=None):
    created = c.execute(
        "INSERT INTO messages(uid,created,body,kind,dedup) VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING",
        (uid, now(), body, kind, key),
    )

    if created.rowcount and kind in ("alarm", "incident", "pickup"):
        push.collect(c, uid, kind, now(), body)


def audience(c, t):
    return c.execute(
        """SELECT u.id,COALESCE(x.new_stop,u.stop) AS stop,u.prefs FROM users u
        LEFT JOIN stop_changes x ON x.report=(
            SELECT MAX(sc.report) FROM stop_changes sc WHERE sc.uid=u.id
            AND sc.decision='Approved' AND ? BETWEEN sc.start_day AND sc.end_day)
        WHERE u.active=1 AND COALESCE(x.new_route,u.route) IN (SELECT route FROM claims WHERE trip=?)""",
        (t["day"], t["id"]),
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


def fresh_gps(t, stamp):
    return bool(t["phase"] not in ("complete", "ended") and t["gps"]
                and stamp - min(t["gps"], t.get("gps_ts") or t["gps"]) <= 45)


def estimates(c, t):
    POINTS = network(c)["stops"]
    path = t["path"]
    result = [None] * len(path)
    if t["phase"] == "ended":
        return result
    i = t["idx"]
    fresh = fresh_gps(t, now())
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
    estimates_by_stop = estimates(c, t)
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
        walk = pref.get("walk", 0)
        if (
            walk
            and t["direction"] == "college"
            and eta <= walk + 2
            and fresh_gps(t, now())
        ):
            note(
                c,
                r["id"],
                f"{bus} · Leave for {r['stop']} now. About {eta} min to arrival.",
                "alarm",
                key + "depart",
            )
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
            """SELECT h.stop,
        SUM(CASE WHEN u.role='student' THEN 1 ELSE 0 END),
        SUM(CASE WHEN u.role='teacher' THEN 1 ELSE 0 END)
        FROM holds h JOIN users u ON h.uid=u.id WHERE h.trip=? AND h.status='waiting' GROUP BY h.stop""",
            (t["id"],),
        )
    }


def street_tiles_enabled():
    return os.getenv("RIDE_TILES", "1") == "1"


def itinerary(routes, direction, routes_map):
    path = routes_map[routes[0]][:]
    for route in routes[1:]:
        stops = routes_map[route]
        for i, stop in enumerate(stops):
            if stop not in path:
                common = next(s for s in stops[i + 1 :] if s in path)
                path.insert(path.index(common), stop)
    return path[::-1] if direction == "home" else path


def start(c, u, p):
    n = network(c)
    ROUTES, BUSES, SLOTS = n["routes"], n["buses"], n["slots"]
    from . import campus

    plan = campus.calendar(c, n, DAY(now()))
    require(not plan["closed"], "Transport is closed today.", 409)
    SLOTS = plan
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
    for route in sorted(routes):
        db.lock_update(c, "route-start:" + route)
        require(not one(c, "SELECT trip FROM claims WHERE day=? AND direction=? AND route=?",
                        day, direction, route), "Route already covered.", 409)
    # An unscheduled manual run uses its actual departure, never an invented return time.
    slot = SLOTS.get(direction)
    if direction == "college" and not plan.get("dayOverride"):
        starts = schedule.departures(n)
        slot = min((starts[r] for r in routes if r in starts), default=slot)
    slot = slot or dt.datetime.fromtimestamp(now(), IST).strftime("%H:%M")
    path = itinerary(routes, direction, ROUTES)
    try:
        num = db.insert_id(
            c,
            """INSERT INTO trips(driver,day,direction,slot,bus,path,started,updated)
                        VALUES(?,?,?,?,?,?,?,?)""",
            (
                u["id"],
                day,
                direction,
                slot,
                bus,
                json.dumps(path),
                now(),
                now(),
            ),
        )
        for r in routes:
            c.execute(
                "INSERT INTO claims VALUES(?,?,?,?,?)",
                (day, direction, slot, r, num),
            )
            c.execute(
                "UPDATE holds SET trip=? WHERE day=? AND route=? AND direction=?",
                (num, day, r, direction),
            )
    except db.INTEGRITY_ERRORS:
        raise Problem(
            "This trip slot, driver or bus is already claimed. Refresh and choose another.",
            409,
        )
    if direction == "home":
        c.execute(
            "UPDATE holds SET stop=? WHERE trip=? AND status='waiting'", (path[0], num)
        )
    t = by_id(c, num)
    campus.record_start(c, t, plan)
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
    from . import campus

    campus.arrival(c, t)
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
        require(
            security.LIMITER.allow("gps", f"{t['driver']}:{t['id']}", 30, 60, now()),
            "Too many location updates. Please slow down.",
            429,
        )
        net = network(c)
        if os.getenv("RIDE_SHIFT_ENFORCE") == "1":
            slot_time = t["slot"]
            if slot_time and not security.within_shift_window(slot_time, now(), IST):
                security.audit(
                    c,
                    "gps_outside_shift",
                    actor=t["driver"],
                    target=f"trip:{t['id']}",
                    severity="warn",
                    details=f"slot={slot_time}",
                )
                raise Problem(
                    "Location updates are only accepted during your shift window.", 403
                )
        try:
            lat, lon, acc, fix_ts = security.validate_gps_fix(
                p, t, net.get("stops", {}), now()
            )
        except ValueError as err:
            msg = str(err)
            if (
                "jump" in msg.lower()
                or "outside" in msg.lower()
                or "replayed" in msg.lower()
            ):
                security.audit(
                    c,
                    "gps_anomaly",
                    actor=t["driver"],
                    target=f"trip:{t['id']}",
                    severity="high" if "jump" in msg.lower() else "warn",
                    details=msg,
                )
                if "jump" in msg.lower():
                    security.check_suspicious_burst(
                        c,
                        "gps_anomaly",
                        actor=t["driver"],
                        now_ts=now(),
                        revoke_sessions=False,
                    )
            raise Problem(msg, 400)
        c.execute(
            "UPDATE trips SET lat=?,lon=?,accuracy=?,gps=?,gps_ts=? WHERE id=?",
            (lat, lon, acc, now(), fix_ts, t["id"]),
        )
        dist = distance([lat, lon], net["stops"][t["path"][t["idx"]]])
        # Approximate pins must never trigger a pickup countdown automatically.
        if (acc <= 50 and phase == "moving" and dist <= 85
                and t["path"][t["idx"]] not in net["approximate"]):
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
    from . import campus

    net = network(c)
    stop = campus.boarding(net, u, direction)
    if status == "waiting":
        require(not campus.calendar(c, net, day)["closed"], "No service today.", 409)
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
        ON CONFLICT(day,direction,uid) DO UPDATE SET status=excluded.status,stamp=excluded.stamp,trip=excluded.trip,route=excluded.route,stop=excluded.stop""",
        (day, direction, u["id"], u["route"], stop, status, time.time(), t and t["id"]),
    )
    if old and status != "boarded":
        c.execute("DELETE FROM hold_checks WHERE hold=?", (old["id"],))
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
    n = network(c)
    ROUTES, BUSES, POINTS, SLOTS = n["routes"], n["buses"], n["stops"], n["slots"]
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
        slots=SLOTS,
        office=os.getenv("RIDE_OFFICE_PHONE", ""),
        tiles=street_tiles_enabled(),
        pushKey=push.public_key(),
    )
    if t:
        if t["phase"] == "complete":
            t["covered"] = one(
                c,
                "SELECT count(*) AS n FROM events WHERE trip=? AND action='arrived'",
                t["id"],
            )["n"]
        t["eta"] = estimates(c, t)
        t["fresh"] = fresh_gps(t, data["now"])
        t["fixAt"] = min(t["gps"], t.get("gps_ts") or t["gps"]) if t["gps"] else None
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
            "SELECT status,stamp,trip FROM holds WHERE day=? AND uid=? AND direction=?",
            day,
            u["id"],
            direction,
        )
        if hold:
            hold["driverNotified"] = bool(hold.pop("trip") and hold["status"] in ("waiting", "boarded"))
        if hold and hold["status"] == "waiting":
            hold["position"] = one(
                c,
                """SELECT count(*) AS n FROM holds WHERE day=? AND direction=? AND stop=? AND status='waiting'
                AND stamp<=? AND ((trip IS NULL AND route=?) OR trip=?)""",
                day,
                direction,
                ROUTES[u["route"]][-1] if direction == "home" else u["stop"],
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
            t.pop("driver", None)
            t.pop("deadline", None)
            t.pop("gps_ts", None)
            if t["phase"] == "ended":
                t["lat"] = t["lon"] = t["gps"] = None
                t["fresh"] = False
    from . import campus

    campus.enrich(c, u, t, data, n)
    if "until" in u:
        data["temporaryStop"] = dict(
            since=u["since"], until=u["until"],
            regular=u["regular_stop"], route=u["regular_route"],
        )
    data["reports"] = [
        dict(r)
        for r in c.execute(
            """SELECT r.id,r.created,r.kind,r.details,r.delivery,COALESCE(x.decision,s.status,'New') status,
                x.start_day,x.end_day FROM reports r LEFT JOIN case_state s ON s.report=r.id
                LEFT JOIN stop_changes x ON x.report=r.id WHERE r.uid=? ORDER BY r.id DESC LIMIT 12""",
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
    from . import campus, stop_changes

    if action == "stop-options":
        require(u["role"] in ("student", "teacher"), "Riders only.", 403)
        return stop_changes.options(c, u)
    if u["role"] in ("student", "teacher"):
        if action in ("pickup", "ready") or (
            action == "report" and p.get("kind") == "Stop change"
        ):
            db.lock_update(c, "assignment:" + u["id"])
        u = stop_changes.effective(c, u)
    if action == "ride-pass":
        direction = p.get("direction", "college")
        require(direction in ("college", "home"), "Choose a direction.")
        return campus.card(c, u, direction)
    if action == "subscribe":
        return push.register(c, u, p, digest(token))
    if action == "logout":
        c.execute("DELETE FROM push_devices WHERE session_hash=?", (digest(token),))
        c.execute("DELETE FROM sessions WHERE token=?", (digest(token),))
        security.audit(c, "logout", actor=u["id"], details=u["role"])
        return {}
    if action == "devices":
        current_hash = digest(token)
        items = [
            dict(
                id=r[0],
                created=r[1],
                expires=r[2],
                ip=r[3],
                device=r[4] or "Browser",
                current=(r[5] == current_hash),
            )
            for r in c.execute(
                """SELECT rowid, created, expires, ip, device, token FROM sessions
                   WHERE uid=? AND expires>? ORDER BY COALESCE(created,0) DESC, rowid DESC""",
                (u["id"], now()),
            )
        ]
        return {"devices": items}
    if action == "revoke-device":
        if p.get("all") is True:
            c.execute(
                "DELETE FROM sessions WHERE uid=? AND token!=?",
                (u["id"], digest(token)),
            )
        else:
            sid = p.get("id")
            require(type(sid) == int and sid > 0, "Invalid device reference.")
            deleted = c.execute(
                "DELETE FROM sessions WHERE rowid=? AND uid=?", (sid, u["id"])
            ).rowcount
            require(deleted > 0, "Device session not found.", 404)
        security.audit(
            c, "device_revoked", actor=u["id"], details=f"all={p.get('all') is True}"
        )
        return {"ok": True}
    if u["role"] == "admin":
        from admin_portal import admin

        return admin.operate(c, u, action, p)
    if action.startswith("admin-"):
        security.audit(
            c,
            "unauthorized_admin_access",
            actor=u["id"],
            target=action,
            severity="high",
            details=u["role"],
        )
        security.check_suspicious_burst(
            c,
            "unauthorized_admin_access",
            actor=u["id"],
            now_ts=now(),
            revoke_sessions=False,
        )
        raise Problem("Office access required.", 403)

    direction = p.get("direction", "college")
    require(direction in ("college", "home"), "Choose a direction.")
    if action == "state" and p.get("autoDirection") is True:
        stamp = now()
        plan = campus.calendar(c, network(c), DAY(stamp))
        scheduled = campus.service_direction(plan, stamp)
        period = DAY(stamp) + "/" + scheduled
        if direction != scheduled and p.get("manualWindow") != period:
            current = get_trip(c, u, direction)
            if not current or current["phase"] in ("complete", "ended"):
                direction = scheduled
    if u["role"] == "driver" and action != "state":
        db.lock_update(c, "driver:" + u["id"])
    t = get_trip(c, u, direction)
    expire(c, t)
    if action == "ready":
        campus.confirm_ready(c, u, t, direction, p)
    elif action == "read":
        last = p.get("last")
        require(type(last) == int and last >= 0, "Invalid message reference.")
        c.execute(
            "UPDATE messages SET seen=1 WHERE uid=? AND id<=?",
            (u["id"], last),
        )
    elif action == "report":
        require(
            security.LIMITER.allow("report", u["id"], 6, 300, now()),
            "Too many reports submitted. Please wait a few minutes.",
            429,
        )
        kind = p.get("kind")
        direct = False
        details = security.clean_text(p.get("details"), 1, 1200)
        if kind == "Stop change" and u["role"] in ("student", "teacher"):
            request, details, direct = stop_changes.prepare(c, u, p)
        allowed = (
            [
                "Accident",
                "Breakdown",
                "Tyre puncture",
                "Medical emergency",
                "Delay",
                "Road blocked",
                "Overcrowding",
            ]
            if u["role"] == "driver"
            else ["Stop change", "Pickup issue", "Safety", "Overcrowding", "Other"]
        )
        require(
            kind in allowed and details is not None,
            "Choose a category and add details.",
        )
        fresh = t and fresh_gps(t, now())
        rid = db.insert_id(
            c,
            "INSERT INTO reports(uid,trip,created,kind,details,lat,lon) VALUES(?,?,?,?,?,?,?)",
            (
                u["id"],
                t and t["id"],
                now(),
                "Teacher stop update" if direct else kind,
                details,
                t["lat"] if fresh else None,
                t["lon"] if fresh else None,
            ),
        )
        if kind == "Stop change":
            c.execute(
                """INSERT INTO stop_changes(report,uid,base_route,base_stop,new_route,new_stop,start_day,end_day,decision)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (rid, *request, "Approved" if direct else "Pending"),
            )
        minutes = p.get("minutes") if kind == "Delay" else None
        require(
            minutes is None or (type(minutes) == int and 1 <= minutes <= 720),
            "Enter a valid delay.",
        )
        c.execute(
            "INSERT INTO case_state(report,bus,minutes,status) VALUES(?,?,?,?)",
            (rid, t and t["bus"], minutes, "Resolved" if direct else "New"),
        )
        if t and kind == "Overcrowding":
            total = one(
                c,
                "SELECT count(DISTINCT uid) AS n FROM reports WHERE trip=? AND kind='Overcrowding'",
                t["id"],
            )["n"]
            if total >= 3:
                c.execute(
                    "UPDATE case_state SET urgent=1 WHERE report IN (SELECT id FROM reports WHERE trip=? AND kind='Overcrowding')",
                    (t["id"],),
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
        return {"id": rid, "applied": True} if direct else {"id": rid}
    elif action == "pickup":
        require(u["role"] != "driver", "Rider access required.", 403)
        if "stop" in p and p["stop"] != campus.boarding(network(c), u, direction):
            security.audit(
                c,
                "idor_stop_attempt",
                actor=u["id"],
                target=str(p.get("stop"))[:60],
                severity="high",
                details=f"assigned={u['stop']}",
            )
            security.check_suspicious_burst(
                c,
                "idor_stop_attempt",
                actor=u["id"],
                now_ts=now(),
                revoke_sessions=True,
            )
            raise Problem("Only your assigned stop is permitted.", 403)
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
        walk = r.get("walk", json.loads(u["prefs"]).get("walk", 0))
        require(
            type(walk) == int and 0 <= walk <= 90,
            "Select a walking time up to 90 minutes.",
        )
        r["walk"] = walk
        c.execute(
            "UPDATE users SET prefs=? WHERE id=?",
            (
                json.dumps(
                    {
                        k: r[k]
                        for k in [
                            "stops",
                            "minutes",
                            "enabled",
                            "vibrate",
                            "days",
                            "walk",
                        ]
                    }
                ),
                u["id"],
            ),
        )
        u["prefs"] = one(c, "SELECT prefs FROM users WHERE id=?", u["id"])["prefs"]
    elif action != "state":
        if u["role"] != "driver":
            security.audit(
                c,
                "unauthorized_driver_action",
                actor=u["id"],
                target=action,
                severity="high",
                details=u["role"],
            )
            security.check_suspicious_burst(
                c,
                "unauthorized_driver_action",
                actor=u["id"],
                now_ts=now(),
                revoke_sessions=True,
            )
            raise Problem("Driver access required.", 403)
        if action == "start":
            start(c, u, p)
        else:
            driver_action(c, t, action, p)
    return snapshot(c, u, direction)
