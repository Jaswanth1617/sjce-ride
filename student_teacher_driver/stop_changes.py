"""Date-limited rider assignments. The college enrolment stays unchanged."""

import datetime as dt
from shared import db, security
from . import ride
from .ride import one, require


def options(c, u):
    routes = ride.network(c)["routes"]
    return {
        "places": [
            {"route": route, "stop": stop}
            for route, stops in routes.items()
            for stop in stops[:-1]
            if (route, stop) != (u["route"], u["stop"])
        ],
        "route": u["route"],
        "stop": u["stop"],
        "day": ride.DAY(ride.now()),
    }


def effective(c, u):
    current = one(
        c,
        """SELECT new_route,new_stop,start_day,end_day FROM stop_changes
           WHERE uid=? AND decision='Approved' AND ? BETWEEN start_day AND end_day""",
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
    require(
        isinstance(route, str)
        and stop in ride.network(c)["routes"].get(route, [])[:-1]
        and (route, stop) != base,
        "Choose a different stop from the route list.",
    )
    require(
        not one(
            c,
            """SELECT report FROM stop_changes WHERE uid=?
        AND decision IN ('Pending','Approved') AND start_day<=? AND end_day>=?""",
            u["id"],
            end,
            start,
        ),
        "These dates overlap another pending or approved stop change.",
        409,
    )
    reason = security.clean_text(p.get("details"), 1, 800)
    require(reason, "Enter a reason of up to 800 characters.")
    summary = description(route, stop, start, end)
    return (u["id"], *base, route, stop, start, end), summary + " · " + reason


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
