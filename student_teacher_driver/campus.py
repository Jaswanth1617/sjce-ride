"""College calendar, transport passes and dispatch planning."""

import datetime as dt
import json
import math
import statistics
import base64
import io
import re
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
        dayplan["dayOverride"] = event["day"] == day
    return dayplan


def service_direction(plan, stamp):
    # Switch halfway between scheduled departures, including exam-day overrides.
    def minutes(slot):
        h, m = map(int, slot.split(":")[:2])
        return 60 * h + m

    local = dt.datetime.fromtimestamp(stamp, ride.IST)
    morning, evening = minutes(plan.get("college") or "07:00"), minutes(plan.get("home") or "17:00")
    switch = (morning + evening) / 2 if evening > morning else 720
    return "home" if local.hour * 60 + local.minute >= switch else "college"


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


def pass_details(c, u, day):
    details = one(
        c,
        """SELECT p.department,p.batch,p.valid_until,s.uid AS suspended
        FROM users u LEFT JOIN pass_profiles p ON p.uid=u.id
        LEFT JOIN pass_suspensions s ON s.uid=u.id WHERE u.id=?""",
        u["id"],
    )
    if details.pop("suspended"):
        status = "Suspended"
    elif details["valid_until"] and details["valid_until"] < day:
        status = "Expired"
    elif not u["route"] or not u["stop"]:
        status = "Unassigned"
    else:
        status = "Active"
    return dict(details, status=status, eligible=status == "Active")


def card(c, u, direction):
    require(u["role"] in ("student", "teacher"), "Riders only.", 403)
    trip = ride.get_trip(c, u, direction)
    plan = one(c, "SELECT bus FROM bus_plans WHERE route=?", u["route"])
    portrait = one(c, "SELECT photo FROM pass_profiles WHERE uid=?", u["id"])
    now = ride.now()
    return dict(
        **{k: u[k] for k in ("name", "role", "id", "route", "stop")},
        **pass_details(c, u, ride.DAY(now)),
        bus=trip["bus"] if trip else plan and plan["bus"],
        photo=portrait and portrait["photo"],
        stopFrom=u.get("since"),
        stopUntil=u.get("until"),
        late=late(c, u["id"]),
        now=now,
    )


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
    d["suggestedDirection"] = service_direction(plan, d["now"])
    d["slots"] = {k: plan.get(k) for k in ("college", "home")}
    if not plan.get("dayOverride"):
        if u["role"] == "driver":
            d["starts"] = ride.schedule.departures(net)
        elif u["route"] in net["published"]:
            d["slots"]["college"] = ride.schedule.departures(net)[u["route"]]
            if d["direction"] == "college":
                d["timetable"] = ride.schedule.times(net, u["route"])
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
        d["pass"] = pass_details(c, u, day)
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
    d["demand"] = [] if calendar(c, ride.network(c), d["day"])["closed"] else demand(c, d)


def demand(c, d):
    # Compare the same weekday in the previous four weeks. Omit non-service days.
    day = dt.date.fromisoformat(d["day"])
    dates = [str(day - dt.timedelta(weeks=i)) for i in range(1, 5)]
    history = {}
    for r in rows(c, """SELECT a.route,a.direction,a.day,count(h.id) riders
          FROM claims a JOIN trips t ON t.id=a.trip
          LEFT JOIN holds h ON h.trip=t.id AND h.route=a.route AND h.status='boarded'
          WHERE a.day IN (?,?,?,?) AND t.phase='ended'
          GROUP BY a.route,a.direction,a.day""", *dates):
        history.setdefault((r["route"], r["direction"]), []).append(r["riders"])
    completed = {(x["route"], x["direction"]) for x in rows(c,
        """SELECT a.route,a.direction FROM claims a JOIN trips t ON a.trip=t.id
           WHERE a.day=? AND t.ended IS NOT NULL""", d["day"])}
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
            if (route, direction) in completed:
                continue
            samples = [history.get((r, direction), []) for r in routes]
            forecast = sum(math.ceil(statistics.median(v)) for v in samples if len(v) >= 2)
            if not total and not trip and not forecast:
                continue
            bus = trip["bus"] if trip else plan and plan["bus"]
            cap = plan and plan["capacity"]
            expected = total if trip else max(total, forecast)
            risk = "unknown" if not cap else "normal"
            advice = "Set capacity" if not cap else "Within planned capacity"
            if trip and trip["capacity"] == "Full":
                risk = "full"
                advice = "Full · review spare bus"
            elif cap and expected > cap:
                risk = "over"
                advice = f"Extra capacity needed · {expected-cap} riders"
            elif cap and expected * 10 >= cap * 9:
                risk = "near"
                advice = "Nearly full · monitor requests" if expected < cap else "At capacity · review spare bus"
            elif cap and expected * 3 < cap:
                advice = "Low demand · review shared route"
            spare = None
            if (cap and expected >= cap) or risk == "full":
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
                    expected=expected,
                    historical=bool(not trip and forecast > total),
                    risk=risk,
                    advice=advice,
                    spare=spare,
                )
            )
    priority = ["over", "full", "near", "unknown", "normal"]
    return sorted(alerts, key=lambda x: priority.index(x["risk"]))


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
    elif action in ("admin-pass", "admin-pass-status"):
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
        if action == "admin-pass-status":
            suspend = p.get("suspend")
            require(type(suspend) is bool, "Choose a pass action.")
            if suspend:
                c.execute(
                    "INSERT INTO pass_suspensions(uid) VALUES(?) ON CONFLICT(uid) DO NOTHING",
                    (uid,),
                )
            else:
                c.execute("DELETE FROM pass_suspensions WHERE uid=?", (uid,))
            log(c, u, "Suspend pass" if suspend else "Lift pass suspension", uid)
            return
        until = date_key(p["until"])
        pic = photo_data(p["photo"]) if p.get("photo") else None
        c.execute(
            """INSERT INTO pass_profiles(uid,department,batch,valid_until,photo) VALUES(?,?,?,?,?)
          ON CONFLICT(uid) DO UPDATE SET department=excluded.department,batch=excluded.batch,
          valid_until=excluded.valid_until,photo=COALESCE(excluded.photo,pass_profiles.photo)""",
            (uid, clean(p["department"]), clean(p["batch"]), until, pic),
        )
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
    daily = rows(c, """SELECT t.day,count(*) trips,
            sum(COALESCE(h.n,0)) boarded,sum(p.capacity) planned,
            sum(CASE WHEN p.capacity IS NOT NULL THEN COALESCE(h.n,0) ELSE 0 END) tracked
        FROM trips t LEFT JOIN bus_plans p ON p.bus=t.bus
        LEFT JOIN (SELECT trip,count(*) n FROM holds WHERE status='boarded' AND day>=? AND day<? GROUP BY trip) h
        ON h.trip=t.id WHERE t.day>=? AND t.day<? GROUP BY t.day ORDER BY t.day DESC""",
        str(start), str(end), str(start), str(end))
    for row in daily:
        row["boarded"] = int(row["boarded"])
        tracked = int(row.pop("tracked"))
        row["utilisation"] = round(100 * tracked / row["planned"]) if row["planned"] else None
    delays = rows(c, """SELECT a.route,count(DISTINCT a.trip) trips,
            count(DISTINCT CASE WHEN l.actual>=l.expected+60 OR r.id IS NOT NULL THEN a.trip END) delayed
        FROM claims a LEFT JOIN late_runs l ON l.trip=a.trip
        LEFT JOIN reports r ON r.trip=a.trip AND r.kind='Delay'
        WHERE a.day>=? AND a.day<? GROUP BY a.route ORDER BY delayed DESC,a.route""",
        str(start), str(end))
    incidents = rows(c, """SELECT r.id,r.created,min(o.created) responded
        FROM reports r JOIN users u ON u.id=r.uid LEFT JOIN office_log o ON o.report=r.id
        AND o.action IN ('Acknowledge','Verify','Assistance','Dispatch','Resolve')
        WHERE u.role='driver' AND r.kind NOT IN ('Delay','Overcrowding')
        AND r.created>=? AND r.created<? GROUP BY r.id,r.created""", a, b)
    seconds = [max(0, x["responded"] - x["created"]) for x in incidents if x["responded"] is not None]
    performance = dict(
        onTimePct=round(100 * (totals["measured"]-totals["late"]) / totals["measured"]) if totals["measured"] else None,
        missed=sum(x["missed"] for x in by_route),
        crowding=sum(x["total"] for x in reports if x["kind"] == "Overcrowding"),
        responseSeconds=round(statistics.mean(seconds)) if seconds else None,
        responded=len(seconds), incidents=len(incidents),
    )
    return dict(
        daily=daily, delays=delays, performance=performance,
        month=month, totals=totals, routes=by_route, reports=reports, fleet=fleet
    )
