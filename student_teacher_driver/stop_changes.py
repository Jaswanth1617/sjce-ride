"""Date-limited rider assignments. The college enrolment stays unchanged."""

import datetime as dt
from shared import db, security
from . import ride
from .ride import one, require


def teacher_period(c, u, day):
    """A scheduled change also uses the teacher's one self-service change."""
    if u["role"] != "teacher":
        return None
    return one(
        c,
        """SELECT new_route AS route,new_stop AS stop,start_day,end_day
           FROM stop_changes WHERE uid=? AND decision='Approved' AND end_day>=?
           ORDER BY CASE WHEN start_day<=? THEN 0 ELSE 1 END,report DESC LIMIT 1""",
        u["id"], day, day,
    )


def options(c, u):
    routes = ride.network(c)["routes"]
    day = ride.DAY(ride.now())
    period = teacher_period(c, u, day)
    current = period or u
    return {
        "teacherPeriod": period,
        "places": [
            {"route": route, "stop": stop}
            for route, stops in routes.items()
            for stop in stops[:-1]
            if (route, stop) != (current["route"], current["stop"])
        ],
        "route": u["route"],
        "stop": u["stop"],
        "day": day,
    }


def effective(c, u):
    current = one(
        c,
        """SELECT new_route,new_stop,start_day,end_day FROM stop_changes
           WHERE uid=? AND decision='Approved' AND ? BETWEEN start_day AND end_day
           ORDER BY report DESC LIMIT 1""",
        u["id"],
        ride.DAY(ride.now()),
    )
    if not current:
        return u
    return dict(
        u,
        route=current["new_route"],
        stop=current["new_stop"],
        since=current["start_day"],
        until=current["end_day"],
        regular_stop=u["stop"],
        regular_route=u["route"],
    )


def prepare(c, u, p):
    route, stop = p.get("route"), p.get("stop")
    start, end = p.get("startDay"), p.get("endDay")
    try:
        first, last = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    except (TypeError, ValueError):
        raise ride.Problem("Choose a start date and an end date.")
    require(
        start == first.isoformat()
        and end == last.isoformat()
        and ride.DAY(ride.now()) <= start <= end,
        "Start today or later and select an end date on or after the start.",
    )
    base = (u.get("regular_route", u["route"]), u.get("regular_stop", u["stop"]))
    today = ride.DAY(ride.now())
    teacher = u["role"] == "teacher"
    period = teacher_period(c, u, today)
    direct = teacher and not period
    if teacher:
        # Recheck inside the assignment lock. Never submit a stale form as a
        # different action, even when two devices save at the same time.
        intent = "change" if direct else "request"
        require(p.get("intent", intent) == intent,
                "Your stop has changed. Reopen Change stop and try again.", 409)
    current = (period["route"], period["stop"]) if period else base
    require(
        isinstance(route, str)
        and stop in ride.network(c)["routes"].get(route, [])[:-1]
        and (route, stop) != current,
        "Choose a different stop from the route list.",
    )
    require(
        not one(
            c,
            """SELECT report FROM stop_changes WHERE uid=?
               AND (decision='Pending' OR (decision='Approved' AND ?=0))
               AND start_day<=? AND end_day>=?""",
            u["id"], int(bool(period)), end, start,
        ),
        "These dates overlap another pending or approved stop change.",
        409,
    )
    if direct and start == today:
        check_teacher_pickup(c, u["id"], today)
    reason = security.clean_text(p.get("details"), 1, 800)
    if not direct or "details" in p:
        require(reason, "Enter a reason of up to 800 characters.")
    summary = description(route, stop, start, end)
    if reason:
        summary += " · " + reason
    return (u["id"], *base, route, stop, start, end), summary, direct


def check_teacher_pickup(c, uid, today):
    # A live bus elsewhere on the route must not prevent a pass change.
    require(
        not one(c, "SELECT id FROM holds WHERE uid=? AND day=? AND status='waiting'",
                uid, today),
        "Cancel your open pickup before changing today's stop.", 409,
    )


def description(route, stop, start, end):
    days = (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days + 1
    return f"{stop} · Route {route} · {start} to {end} · {days} day{'s' if days != 1 else ''}"


def request_reason(row):
    # Older reports use the same summary, with no suffix if the reason was blank.
    prefix = description(row["new_route"], row["new_stop"], row["start_day"], row["end_day"])
    details = row["details"]
    return "" if details == prefix else details.removeprefix(prefix + " · ")


def approve(c, r, p, routes):
    db.lock_update(c, "assignment:" + r["uid"])
    today = ride.DAY(ride.now())
    require(
        p.get("confirmed") is True and r["decision"] == "Pending",
        "Confirm the requested stop and dates.",
    )
    require(r["end_day"] >= today, "These dates have passed. Decline the request.", 409)
    route, stop = r["new_route"], r["new_stop"]
    require(
        stop in routes.get(route, [])[:-1], "This stop is no longer available.", 409
    )
    require(
        one(
            c,
            "SELECT id FROM users WHERE id=? AND active=1 AND route=? AND stop=?",
            r["uid"],
            r["base_route"],
            r["base_stop"],
        ),
        "The registered stop has changed. Ask for a new request.",
        409,
    )
    if r["role"] == "teacher":
        # An admin-approved exception overrides only its requested dates.
        # A delayed review must never overwrite a more recent self-service change.
        require(not one(c, """SELECT report FROM stop_changes WHERE uid=?
            AND decision='Approved' AND report>? AND start_day<=? AND end_day>=?""",
            r["uid"], r["id"], r["end_day"], r["start_day"]),
            "A newer stop change covers these dates.", 409)
        if r["start_day"] <= today:
            check_teacher_pickup(c, r["uid"], today)
    else:
        require(
            not one(
                c,
                """SELECT report FROM stop_changes WHERE uid=? AND decision='Approved'
                AND start_day<=? AND end_day>=?""",
                r["uid"],
                r["end_day"],
                r["start_day"],
            ),
            "Another approved change covers these dates.",
            409,
        )
        if r["start_day"] <= today:
            require_idle(c, r["uid"], r["base_route"], route)
    c.execute("UPDATE stop_changes SET decision='Approved' WHERE report=?", (r["id"],))
    return (
        f"Approved · {stop} · Route {route} · {r['start_day']} to {r['end_day']} inclusive. "
        f"Your regular stop is {r['base_stop']}."
    )


def require_idle(c, uid, original, route):
    for key in sorted({original, route}):
        db.lock_update(c, "route-start:" + key)
    require(
        not one(
            c,
            """SELECT id FROM holds WHERE uid=? AND day=? AND status='waiting'
            UNION ALL SELECT t.id FROM trips t JOIN claims a ON a.trip=t.id
            WHERE t.ended IS NULL AND a.route IN (?,?) LIMIT 1""",
            uid,
            ride.DAY(ride.now()),
            original,
            route,
        ),
        "Wait until both routes are idle and any pending pickup has cleared.",
        409,
    )
