"""College calendar, transport passes and dispatch planning."""

import datetime as dt
import json
import math
import base64
import io
import re
import secrets
from student_teacher_driver import ride
from student_teacher_driver.ride import require, one
from shared import security


def rows(c, sql, *args):
    return [dict(r) for r in c.execute(sql, args)]


def date_key(day):
    try:
        return dt.date.fromisoformat(day).isoformat()
    except (TypeError, ValueError):
        raise ride.Problem("Select a valid date.")


def clean(value, size=60):
    item = security.clean_text(value, 1, size, allow_newlines=False)
    require(item, "Enter a valid description.")
    return item


def calendar(c, net, day):
    event = one(
        c,
        "SELECT * FROM service_days WHERE day IN (?, 'default') ORDER BY CASE WHEN day=? THEN 0 ELSE 1 END",
        day,
        day,
    )
    dayplan = dict(net["slots"], label="", closed=False, reporting=None)
    if event:
        dayplan.update({k: v for k, v in event.items() if v and k != "day"})
        dayplan["closed"] = bool(event["closed"])
    return dayplan


def boarding(net, u, direction):
    return u["stop"] if direction == "college" else net["routes"][u["route"]][-1]


def record_start(c, t, plan):
    if t["direction"] == "college" and plan.get("reporting"):
        cutoff = dt.datetime.fromisoformat(t["day"] + "T" + plan["reporting"]).replace(
            tzinfo=ride.IST
        )
        c.execute(
            "INSERT INTO late_runs(trip,expected) VALUES(?,?)",
            (t["id"], int(cutoff.timestamp())),
        )


def arrival(c, t):
    if t["direction"] == "college" and t["idx"] == len(t["path"]) - 1:
        c.execute(
            "UPDATE late_runs SET actual=? WHERE trip=? AND actual IS NULL",
            (ride.now(), t["id"]),
        )


def late(c, uid):
    return one(
        c,
        """SELECT l.trip,l.actual,l.expected,l.reason,t.bus,t.day,h.route,
             CASE WHEN l.approved IS NULL THEN 0 ELSE 1 END AS verified
             FROM late_runs l JOIN trips t ON t.id=l.trip JOIN holds h ON h.trip=t.id
             WHERE t.day=? AND h.uid=? AND h.status='boarded' AND l.actual>=l.expected+60""",
        ride.DAY(ride.now()),
        uid,
    )


def card(c, uid):
    user = one(
        c,
        """SELECT u.name,u.role,u.id,u.route,u.stop,p.department,p.batch,p.valid_until,p.photo
        FROM users u LEFT JOIN pass_profiles p ON p.uid=u.id
        WHERE u.id=? AND u.role IN ('student','teacher') AND u.active=1""",
        uid,
    )
    require(user, "Pass unavailable.", 404)
    user["eligible"] = bool(
        user["route"]
        and user["stop"]
        and (not user["valid_until"] or user["valid_until"] >= ride.DAY(ride.now()))
    )
    user["late"] = late(c, uid)
    return user


def issue(c, u):
    import qrcode

    require(u["role"] in ("student", "teacher"), "Riders only.", 403)
    require(
        security.LIMITER.allow("issue", u["id"], 12, 60, ride.now()),
        "Please wait before refreshing.",
        429,
    )
    result = card(c, u["id"])
    if result["eligible"]:
        code = secrets.token_hex(6).upper()
        expiry = ride.now() + 90
        c.execute(
            """INSERT INTO pass_checks(uid,code,expires) VALUES(?,?,?)
                ON CONFLICT(uid) DO UPDATE SET code=excluded.code,expires=excluded.expires""",
            (u["id"], ride.digest(code), expiry),
        )
        qr = qrcode.QRCode(border=4)
        qr.add_data(code)
        qr.make()
        result.update(code=code, expires=expiry, matrix=qr.get_matrix())
    return result


def check(c, u, p):
    require(
        u["role"] in ("teacher", "admin"), "Faculty or office access required.", 403
    )
    require(
        security.LIMITER.allow("verify-pass", u["id"], 15, 60, ride.now()),
        "Too many checks.",
        429,
    )
    code = str(p.get("code", "")).replace(" ", "").upper()
    row = one(
        c,
        "SELECT uid FROM pass_checks WHERE code=? AND expires>?",
        ride.digest(code),
        ride.now(),
    )
    require(row, "Pass expired or invalid. Ask for a fresh code.", 404)
    result = card(c, row["uid"])
    require(result["eligible"], "Pass no longer valid.", 403)
    security.audit(c, "pass_checked", actor=u["id"], target=row["uid"])
    return result


def confirm_ready(c, u, t, direction, p):
    require(u["role"] in ("student", "teacher"), "Riders only.", 403)
    net = ride.network(c)
    stop = boarding(net, u, direction)
    hold = one(
        c,
        "SELECT id FROM holds WHERE day=? AND uid=? AND direction=? AND status='waiting' AND stop=?",
        ride.DAY(ride.now()),
        u["id"],
        direction,
        stop,
    )
    require(hold, "Request pickup first.", 409)
    method = p.get("method")
    require(method in ("nearby", "manual"), "Choose a check-in method.")
    if method == "nearby":
        pos = [p.get("lat"), p.get("lon")]
        require(
            all(
                type(v) in (int, float) and math.isfinite(v) and abs(v) <= b
                for v, b in zip(pos, [90, 180])
            )
            and type(p.get("accuracy")) in (float, int)
            and 0 < p["accuracy"] <= 75
            and ride.distance(pos, net["stops"][stop]) <= 150,
            "Could not confirm proximity. Move closer or check in manually.",
        )
    # Store the result only. No passenger coordinates are persisted.
    c.execute(
        """INSERT INTO hold_checks(hold,method,stamp) VALUES(?,?,?)
        ON CONFLICT(hold) DO UPDATE SET method=excluded.method,stamp=excluded.stamp""",
        (hold["id"], method, ride.now()),
    )


def enrich(c, u, t, d, net):
    day = d["day"]
    plan = calendar(c, net, day)
    d["service"] = plan
    d["slots"] = {k: plan.get(k) for k in ("college", "home")}
    if t:
        d["slots"][t["direction"]] = t["slot"]
    d["calendar"] = rows(
        c,
        "SELECT * FROM service_days WHERE day>? AND day!='default' ORDER BY day LIMIT 5",
        day,
    )
    if u["role"] == "driver":
        d["plans"] = [
            v for v in rows(c, "SELECT * FROM bus_plans") if v["bus"] in d["buses"]
        ]
        if t:
            d["readyCounts"] = {
                r[0]: r[1]
                for r in c.execute(
                    """SELECT h.stop,count(*) FROM holds h
                JOIN hold_checks k ON k.hold=h.id WHERE h.trip=? AND h.status='waiting' GROUP BY h.stop""",
                    (t["id"],),
                )
            }
    else:
        d["boarding"] = boarding(net, u, d["direction"])
        d["late"] = late(c, u["id"])
        d["parking"] = one(
            c,
            (
                "SELECT * FROM bus_plans WHERE bus=?"
                if t
                else "SELECT * FROM bus_plans WHERE route=?"
            ),
            t["bus"] if t else u["route"],
        )
        if d["hold"]:
            d["checkin"] = one(
                c,
                """SELECT k.method,k.stamp FROM hold_checks k JOIN holds h ON h.id=k.hold
                 WHERE h.uid=? AND h.day=? AND h.direction=? AND h.status='waiting'""",
                u["id"],
                day,
                d["direction"],
            )
    if t:
        d["incidents"] = rows(
            c,
            """SELECT r.id,r.kind,s.status,s.replacement,s.minutes,r.created
             FROM reports r JOIN users v ON r.uid=v.id JOIN case_state s ON r.id=s.report
             WHERE v.role='driver' AND r.trip=? AND r.kind NOT IN ('Delay','Overcrowding')
             ORDER BY r.id DESC LIMIT 4""",
            t["id"],
        )
        for item in d["incidents"]:
            item["progress"] = rows(
                c,
                """SELECT created,action FROM office_log WHERE report=?
                AND action IN ('Acknowledge','Verify','Dispatch','Assistance','Transfer','Resolve') ORDER BY id""",
                item["id"],
            )


def office_view(c, d):
    d["calendar"] = rows(
        c,
        "SELECT * FROM service_days WHERE day>=? OR day='default' ORDER BY day",
        d["day"],
    )
    d["plans"] = rows(c, "SELECT * FROM bus_plans ORDER BY bus")
    d["lateRuns"] = rows(
        c,
        """SELECT t.day,t.bus,l.*, (SELECT COUNT(*) FROM holds h WHERE h.trip=l.trip
        AND h.status='boarded') AS boarded FROM late_runs l JOIN trips t ON t.id=l.trip
        WHERE l.actual>=l.expected+60 ORDER BY l.actual DESC LIMIT 40""",
    )
    d["demand"] = demand(c, d)


def demand(c, d):
    alerts = []
    for direction in ("college", "home"):
        active = {
            route: t
            for t in d["trips"]
            if t["direction"] == direction
            for route in t["routes"]
        }
        by_bus = {p["bus"]: p for p in d["plans"]}
        by_route = {p["route"]: p for p in d["plans"]}
        for route in d["routes"]:
            trip = active.get(route)
            routes = trip["routes"] if trip else [route]
            if trip and route != routes[0]:
                continue
            plan = by_bus.get(trip["bus"]) if trip else by_route.get(route)
            total = sum(
                h["total"]
                for h in d["holds"]
                if h["direction"] == direction
                and h["route"] in routes
                and h["status"] in ("waiting", "boarded")
            )
            if not total and not trip:
                continue
            bus = trip["bus"] if trip else plan and plan["bus"]
            cap = plan and plan["capacity"]
            advice = "Set capacity" if not cap else "Within planned capacity"
            if trip and trip["capacity"] == "Full":
                advice = "Full · review spare bus"
            elif cap and total > cap:
                advice = f"Extra capacity needed · {total-cap} riders"
            elif cap and total * 3 < cap:
                advice = "Low demand · review shared route"
            spare = None
            if (cap and total > cap) or (trip and trip["capacity"] == "Full"):
                idle = [
                    b
                    for b in d["plans"]
                    if not b["route"]
                    and b["bus"] != bus
                    and not any(t["bus"] == b["bus"] for t in d["trips"])
                    and any(
                        b["bus"] in driver["buses"].split(",")
                        for driver in d["available"]
                    )
                    and not any(
                        r["status"] == "Dispatched" and r["replacement"] == b["bus"]
                        for r in d["cases"]
                    )
                ]
                if idle:
                    spare = max(idle, key=lambda x: x["capacity"])["bus"]
            alerts.append(
                dict(
                    direction=direction,
                    route=" + ".join(routes),
                    bus=bus,
                    capacity=cap,
                    total=total,
                    advice=advice,
                    spare=spare,
                )
            )
    return alerts


def photo_data(value):
    from PIL import Image

    try:
        raw = base64.b64decode(value, validate=True)
        require(len(raw) <= 10240, "Choose a smaller image.")
        img = Image.open(io.BytesIO(raw), formats=["JPEG", "PNG"])
        require(max(img.size) <= 512, "Choose a smaller portrait.")
        img.thumbnail((144, 160))
        out = io.BytesIO()
        img.convert("RGB").save(out, "JPEG", quality=78)
        return base64.b64encode(out.getvalue()).decode()
    except (ValueError, OSError, TypeError, Image.DecompressionBombError):
        raise ride.Problem("Please select a valid photo.")


def manage(c, u, action, p):
    from admin_portal.admin import log

    ride.db.lock_update(c, "manage-transport")
    net = ride.network(c)
    today = ride.DAY(ride.now())
    if action == "admin-calendar":
        day = "default" if p.get("day") == "default" else date_key(p.get("day"))
        require(day == "default" or day >= today, "Choose today or a future date.")
        if day == today or day == "default":
            require(
                not one(c, "SELECT id FROM trips WHERE day=? AND ended IS NULL", today),
                "Wait until current trips end.",
                409,
            )
        if p.get("remove") is True:
            c.execute("DELETE FROM service_days WHERE day=?", (day,))
        else:
            label = clean(p.get("label"))
            closed = p.get("closed") is True
            require(not closed or day != "default", "Choose a holiday date.")
            slots = (
                [None] * 3
                if closed
                else [p.get(k, "") for k in ("college", "home", "reporting")]
            )
            if not closed:
                require(
                    all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", v) for v in slots)
                    and slots[0] < slots[2] <= slots[1],
                    "Check pickup, reporting and return times.",
                )
            c.execute(
                """INSERT INTO service_days(day,label,college,home,reporting,closed) VALUES(?,?,?,?,?,?)
              ON CONFLICT(day) DO UPDATE SET label=excluded.label,college=excluded.college,home=excluded.home,
              reporting=excluded.reporting,closed=excluded.closed""",
                (day, label, *slots, int(closed)),
            )
            if day == today and closed:
                c.execute(
                    "UPDATE holds SET status='cancelled' WHERE day=? AND status='waiting'",
                    (today,),
                )
        log(c, u, "Calendar", day)
    elif action == "admin-plan":
        bus = p["bus"]
        route = p.get("route") or None
        require(
            bus in net["buses"] and (route is None or route in net["routes"]),
            "Select an existing bus and route.",
        )
        require(
            not route
            or not one(
                c, "SELECT bus FROM bus_plans WHERE route=? AND bus<>?", route, bus
            ),
            "Clear the previous assignment for this route first.",
            409,
        )
        cap = int(p["capacity"])
        require(1 <= cap <= 250, "Check the permitted capacity.")
        bay = clean(p["bay"], 45) if p.get("bay") else ""
        lat = lon = None
        if p.get("lat") or p.get("lon"):
            lat, lon = float(p["lat"]), float(p["lon"])
            require(
                -90 <= lat <= 90 and -180 <= lon <= 180 and bay,
                "Enter a bay and valid coordinates.",
            )
        c.execute(
            """INSERT INTO bus_plans(bus,route,capacity,bay,lat,lon) VALUES(?,?,?,?,?,?)
          ON CONFLICT(bus) DO UPDATE SET route=excluded.route,capacity=excluded.capacity,
          bay=excluded.bay,lat=excluded.lat,lon=excluded.lon""",
            (bus, route, cap, bay, lat, lon),
        )
        log(c, u, "Bus plan", bus)
    elif action == "admin-pass":
        uid = clean(p["uid"], 64).upper()
        require(
            one(
                c,
                "SELECT id FROM users WHERE id=? AND active=1 AND role IN ('teacher','student')",
                uid,
            ),
            "Active rider not found.",
            404,
        )
        until = date_key(p["until"])
        pic = photo_data(p["photo"]) if p.get("photo") else None
        c.execute(
            """INSERT INTO pass_profiles(uid,department,batch,valid_until,photo) VALUES(?,?,?,?,?)
          ON CONFLICT(uid) DO UPDATE SET department=excluded.department,batch=excluded.batch,
          valid_until=excluded.valid_until,photo=COALESCE(excluded.photo,pass_profiles.photo)""",
            (uid, clean(p["department"]), clean(p["batch"]), until, pic),
        )
        c.execute("DELETE FROM pass_checks WHERE uid=?", (uid,))
        log(c, u, "Pass details", uid)
    elif action == "admin-late":
        trip = int(p["trip"])
        row = one(
            c,
            "SELECT t.day,l.* FROM late_runs l JOIN trips t ON l.trip=t.id WHERE l.trip=? AND l.actual>=l.expected+60",
            trip,
        )
        require(
            row
            and row["day"] == today
            and not row["approved"]
            and p.get("confirmed") is True,
            "Confirm today's recorded delay first.",
            409,
        )
        reason = clean(p.get("reason"), 150)
        c.execute(
            "UPDATE late_runs SET approved=?,reason=? WHERE trip=?",
            (u["id"], reason, trip),
        )
        for r in c.execute(
            "SELECT uid FROM holds WHERE trip=? AND status='boarded'", (trip,)
        ):
            ride.note(c, r[0], "Late entry verified. Open your bus pass.", "incident")
        log(c, u, "Late arrival verified", str(trip))


def analytics(c, month):
    require(
        isinstance(month, str) and re.fullmatch(r"\d{4}-\d\d", month), "Select a month."
    )
    start = dt.date.fromisoformat(date_key(month + "-01"))
    end = (start.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    a, b = [
        int(dt.datetime.combine(x, dt.time(), ride.IST).timestamp())
        for x in (start, end)
    ]
    totals = one(
        c,
        """SELECT count(*) trips,count(l.actual) measured,
        sum(CASE WHEN l.actual>=l.expected+60 THEN 1 ELSE 0 END) late
        FROM trips t LEFT JOIN late_runs l ON t.id=l.trip WHERE t.day>=? AND t.day<?""",
        str(start),
        str(end),
    )
    by_route = rows(
        c,
        """SELECT h.route,h.direction,count(*) requests,
        sum(CASE WHEN h.status='boarded' THEN 1 ELSE 0 END) boarded,
        sum(CASE WHEN h.status IN ('expired','missed') THEN 1 ELSE 0 END) missed
        FROM holds h WHERE h.day>=? AND h.day<? AND h.status IN ('boarded','expired','waiting','missed')
        GROUP BY h.route,h.direction ORDER BY h.route,h.direction""",
        str(start),
        str(end),
    )
    reports = rows(
        c,
        """SELECT r.kind,count(*) total,sum(CASE WHEN s.status='Resolved' THEN 1 ELSE 0 END) resolved
        FROM reports r LEFT JOIN case_state s ON s.report=r.id WHERE r.created>=? AND r.created<?
        GROUP BY r.kind ORDER BY total DESC""",
        a,
        b,
    )
    fleet = rows(
        c,
        """SELECT t.bus, count(DISTINCT t.id) trips,
        count(h.id) boarded,p.capacity
        FROM trips t LEFT JOIN bus_plans p ON p.bus=t.bus
        LEFT JOIN holds h ON h.trip=t.id AND h.status='boarded'
        WHERE t.day>=? AND t.day<? GROUP BY t.bus,p.capacity ORDER BY t.bus""",
        str(start),
        str(end),
    )
    return dict(
        month=month, totals=totals, routes=by_route, reports=reports, fleet=fleet
    )
