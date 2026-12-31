"""Private first-run enrollment and transport office provisioning."""

import json
import os
import re
import secrets

from student_teacher_driver import ride
from student_teacher_driver.ride import one, require
from admin_portal.admin import verify, log


def check_password(p):
    raw = p["password"]
    require(
        isinstance(raw, str) and 15 <= len(raw) <= 128,
        "Use a password with 15 to 128 characters.",
    )
    return ride.password(raw)


def setup(c, p):
    setting = "RIDE_PREVIEW_SETUP_KEY" if os.getenv("VERCEL_ENV") == "preview" else "RIDE_SETUP_KEY"
    key = os.getenv(setting, "")
    require(
        len(key) >= 32
        and secrets.compare_digest(key.encode(), p.get("key", "").strip().encode()),
        "Check the private setup key.",
        403,
    )
    ride.db.lock_update(c, "first-office")
    require(
        not one(c, "SELECT uid FROM administrators LIMIT 1"),
        "The transport office has already been set up.",
        409,
    )
    uid = p["id"].strip().upper()
    name = p["name"].strip()
    email = p["email"].strip().lower()
    secret = p["secret"].strip().upper()
    require(
        re.fullmatch("[A-Z0-9-]{3,32}", uid) and 2 <= len(name) <= 80,
        "Check the administrator ID and name.",
    )
    require(
        re.fullmatch(r"[a-z0-9._+-]+@[a-z0-9.-]+\.[a-z]{2,}", email),
        "Enter a valid office email.",
    )
    domain = os.getenv("RIDE_DOMAIN", "").lower()
    require(
        not domain or email.endswith("@" + domain), "Use the configured college domain."
    )
    require(re.fullmatch("[A-Z2-7]{32}", secret), "Invalid authenticator key.")
    require(
        not one(c, "SELECT id FROM users WHERE id=? OR email=?", uid, email),
        "Account already exists.",
        409,
    )
    c.execute(
        "INSERT INTO users(id,role,name,email,hash) VALUES(?,'admin',?,?,?)",
        (uid, name, email, check_password(p)),
    )
    scope = "Super Administrator"
    c.execute(
        "INSERT INTO administrators(uid,scope,secret) VALUES(?,?,?)",
        (uid, scope, secret),
    )
    admin = {"id": uid, "email": email}
    verify(c, admin, dict(scope=scope, email=email, code=p["code"]))
    log(c, admin, "Office set up", uid)
    return {"id": uid}


def activate(c, p):
    token = ride.digest(p.get("token", ""))
    ride.db.lock_update(c, "activation:" + token)
    a = one(
        c,
        """SELECT a.uid,u.role FROM activations a JOIN users u ON a.uid=u.id
            WHERE token=? AND expires>? AND u.active=2 AND u.role IN ('student','driver','teacher')""",
        token,
        ride.now(),
    )
    require(
        a,
        "This activation link has expired or was already used. Contact the transport office.",
        400,
    )
    # Direct activation links predate the registration form and only send the token.
    if "role" in p or "id" in p:
        require(
            p.get("role") == a["role"]
            and str(p.get("id", "")).strip().upper() == a["uid"].upper(),
            "Check your role, ID and activation link.",
            400,
        )
    c.execute(
        "UPDATE users SET hash=?,active=1 WHERE id=?", (check_password(p), a["uid"])
    )
    c.execute("DELETE FROM activations WHERE uid=?", (a["uid"],))
    return {"activated": True}


def save_network(c, net):
    c.execute(
        "INSERT INTO transport_network(id,config) VALUES(1,?) "
        "ON CONFLICT(id) DO UPDATE SET config=excluded.config",
        (json.dumps(ride.schedule.office_config(net)),),
    )


def add_route(net, p):
    number = p["route"].strip().upper()
    require(
        re.fullmatch("[A-Z0-9-]{1,12}", number) and number not in net["routes"],
        "Enter a unique route number.",
    )
    if not net["slots"]:
        slots = {k: p[k] for k in ("college", "home")}
        require(
            all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v) for v in slots.values()),
            "Enter both departure times.",
        )
        net["slots"] = slots
    stops = []
    for line in p["stops"].splitlines():
        if not line.strip():
            continue
        fields = [part.strip() for part in line.split("|")]
        require(
            len(fields) == 3,
            "Each line needs a stop name, latitude and longitude separated by |.",
        )
        label = fields[0]
        require(
            1 <= len(label) <= 80
            and label not in stops
            and label not in ("__proto__", "constructor", "prototype")
            and not re.search(r"[<>\x00-\x1f]", label),
            "Check for invalid or duplicate stop names.",
        )
        try:
            lat, lon = map(float, fields[1:])
        except ValueError:
            raise ride.Problem("Enter decimal latitude and longitude for " + label)
        require(
            -90 <= lat <= 90 and -180 <= lon <= 180, "Check coordinates for " + label
        )
        existing = net["stops"].get(label)
        require(
            not existing or existing == [lat, lon],
            "Use the saved coordinates for " + label,
        )
        net["stops"][label] = [lat, lon]
        stops.append(label)
    require(2 <= len(stops) <= 90, "Enter pickup stops followed by the campus.")
    for path in net["routes"].values():
        require(path[-1] == stops[-1], "End every route at " + path[-1])
        require(
            [x for x in path if x in stops] == [x for x in stops if x in path],
            "Keep shared stops in the same order.",
        )
    net["routes"][number] = stops
    return number


def invite(c, uid):
    token = secrets.token_urlsafe(32)
    c.execute(
        "INSERT INTO activations(token,uid,expires) VALUES(?,?,?) "
        "ON CONFLICT(uid) DO UPDATE SET token=excluded.token,expires=excluded.expires",
        (ride.digest(token), uid, ride.now() + 86400),
    )
    return token


def manage(c, u, action, p):
    ride.db.lock_update(c, "manage-transport")
    net = ride.network(c)
    if action == "admin-route":
        number = add_route(net, p)
        save_network(c, net)
        log(c, u, "Added route", number)
        return
    if action == "admin-bus":
        number = p["bus"].strip().upper()
        plate = p["plate"].strip().upper()
        require(
            re.fullmatch("[A-Z0-9-]{1,12}", number) and number not in net["buses"],
            "Enter a unique bus number.",
        )
        require(
            re.fullmatch("[A-Z0-9 -]{4,22}", plate)
            and plate not in net["buses"].values(),
            "Check the registration plate.",
        )
        net["buses"][number] = plate
        save_network(c, net)
        log(c, u, "Added bus", number)
        return
    uid = p["uid"].strip().upper()
    account = one(c, "SELECT id,role,active FROM users WHERE id=?", uid)
    if action == "admin-disable":
        require(
            account and account["role"] != "admin" and account["active"] in (1, 2),
            "No active transport account found.",
        )
        require(
            not one(c, "SELECT id FROM trips WHERE driver=? AND ended IS NULL", uid)
            and not one(
                c,
                "SELECT report FROM case_state WHERE backup=? AND status='Dispatched'",
                uid,
            ),
            "Transfer or end the active assignment first.",
        )
        c.execute("DELETE FROM sessions WHERE uid=?", (uid,))
        c.execute("DELETE FROM activations WHERE uid=?", (uid,))
        c.execute("UPDATE users SET active=-1 WHERE id=?", (uid,))
        c.execute(
            "UPDATE holds SET status='cancelled' WHERE uid=? AND status='waiting'",
            (uid,),
        )
        log(c, u, "Disabled account", uid)
        return
    if action == "admin-reissue":
        require(
            account and account["role"] != "admin" and account["active"] == 2,
            "Only pending activations can be reissued.",
        )
        log(c, u, "Reissued activation", uid)
        return invite(c, uid)
    require(not account, "Account already exists.", 409)
    role = p["role"]
    name = p["name"].strip()
    require(
        role in ("student", "teacher", "driver") and 2 <= len(name) <= 80,
        "Check role and full name.",
    )
    require(
        re.fullmatch("[0-9]{10}" if role == "driver" else "[A-Z0-9-]{3,32}", uid),
        "Use a ten-digit driver phone number or a valid college ID.",
    )
    route = stop = None
    bus = ""
    if role == "driver":
        bus = p["bus"]
        require(
            net["routes"] and bus in net["buses"],
            "Add a route and select an authorised bus.",
        )
    else:
        route, stop = p["route"], p["stop"]
        require(
            route in net["routes"] and stop in net["routes"][route][:-1],
            "Choose an assigned pickup stop.",
        )
    c.execute(
        "INSERT INTO users(id,role,name,route,stop,buses,hash,active) VALUES(?,?,?,?,?,?,?,2)",
        (uid, role, name, route, stop, bus, ride.password(secrets.token_urlsafe(36))),
    )
    log(c, u, "Invited " + role, uid)
    return invite(c, uid)
