"""Self-enrolment from approved college records, with isolated preview codes."""
import os
import re
import secrets

from shared import db, security
from student_teacher_driver import ride
from student_teacher_driver.ride import one, require

ROLES = ("student", "teacher", "driver")
MISMATCH = "Check the role, ID and college phone number. If already registered, sign in."
EXPIRED = "This request expired. Start registration again."


def enabled():
    return (
        os.getenv("VERCEL_ENV") == "preview"
        and os.getenv("VERCEL_GIT_COMMIT_REF", "integeration") == "integeration"
        and bool(os.getenv("RIDE_INTEGERATION_DB_URL"))
        and db.is_postgres()
    )


def identity(p):
    role = p.get("role")
    uid = str(p.get("id", "")).strip().upper()
    phone = re.sub(r"[ ()-]", "", str(p.get("phone", ""))).removeprefix("+91")
    require(role in ROLES and re.fullmatch("[A-Z0-9-]{3,32}", uid), MISMATCH)
    # Never simulate proof of ownership for a real mobile number.
    require(re.fullmatch(r"0000000[0-9]{3}", phone), MISMATCH)
    require(role != "driver" or phone == uid, MISMATCH)
    return role, uid, phone


def clear(c, uid):
    c.execute(
        "UPDATE signup_roster SET challenge=NULL,code_hash=NULL,proof=NULL,expires=0 WHERE uid=?",
        (uid,),
    )


def request_code(c, row, now):
    require(now - row["sent_at"] >= 30, "Wait 30 seconds before requesting another code.", 429)
    challenge = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(1000000):06d}"
    c.execute(
        """UPDATE signup_roster SET challenge=?,code_hash=?,sent_at=?,expires=?,
           attempts=0,proof=NULL WHERE uid=?""",
        (ride.digest(challenge), ride.digest(challenge + ":" + code), now, now + 300, row["uid"]),
    )
    return dict(challenge=challenge, previewCode=code, expiresIn=300, resendIn=30)


def verify(c, row, p, now):
    challenge = p.get("challenge", "")
    require(row["challenge"] and row["expires"] > now and isinstance(challenge, str)
            and secrets.compare_digest(row["challenge"], ride.digest(challenge)), EXPIRED)
    code = str(p.get("code", "")).strip()
    if not re.fullmatch("[0-9]{6}", code) or not secrets.compare_digest(
        row["code_hash"], ride.digest(challenge + ":" + code)
    ):
        attempts = row["attempts"] + 1
        c.execute("UPDATE signup_roster SET attempts=? WHERE uid=?", (attempts, row["uid"]))
        if attempts >= 5:
            clear(c, row["uid"])
        # Commit the failed attempt before returning an error to the client.
        return ride.Problem("Request a new code." if attempts >= 5 else "Incorrect code. Try again.")
    proof = secrets.token_urlsafe(32)
    c.execute(
        """UPDATE signup_roster SET challenge=NULL,code_hash=NULL,proof=?,expires=?
           WHERE uid=?""", (ride.digest(proof), now + 300, row["uid"]),
    )
    return dict(proof=proof)


def finish(c, row, p, now, ip, agent):
    from admin_portal.office import check_password

    proof = p.get("proof", "")
    require(row["proof"] and row["expires"] > now and isinstance(proof, str)
            and secrets.compare_digest(row["proof"], ride.digest(proof)), EXPIRED)
    lang = p.get("language")
    require(lang in ("ta", "en"), "Choose Tamil or English.")
    require(p.get("password") == p.get("confirm"), "Passwords must match.")
    hashed = check_password(p)
    uid, role = row["uid"], row["role"]
    network = ride.network(c)
    if role == "driver":
        valid = row["bus"] in network["buses"]
    else:
        valid = row["stop"] in network["routes"].get(row["route"], [])[:-1]
    require(valid, "Contact the transport office to update your assignment.", 409)
    # All identity and transport data come from the office, never the form.
    c.execute(
        """INSERT INTO users(id,role,name,hash,route,stop,buses,active)
           VALUES(?,?,?,?,?,?,?,1)""",
        (uid, role, row["name"], hashed, row["route"], row["stop"], row["bus"] or ""),
    )
    clear(c, uid)
    c.execute("UPDATE signup_roster SET language=?,registered_at=? WHERE uid=?", (lang, now, uid))
    token = secrets.token_urlsafe(32)
    c.execute(
        "INSERT INTO sessions(token,uid,expires,created,ip,device) VALUES(?,?,?,?,?,?)",
        (ride.digest(token), uid, now + 43200, now, str(ip or "")[:64], security.parse_device(agent)),
    )
    security.audit(c, "signup_complete", actor=uid, ip=ip, details="role=" + role)
    return dict(token=token, role=role, language=lang)


def handle(action, p, ip, agent):
    require(enabled(), "Registration is unavailable. Contact the transport office.", 403)
    role, uid, phone = identity(p)
    with ride.database() as c:
        db.lock_update(c, "signup:" + uid)
        row = one(c, """SELECT * FROM signup_roster WHERE uid=? AND role=? AND phone=?
                         AND test_only=1 AND registered_at IS NULL""", uid, role, phone)
        require(row and not one(c, "SELECT id FROM users WHERE id=?", uid), MISMATCH)
        now = ride.now()
        if action == "signup-request":
            return request_code(c, row, now)
        if action == "signup-complete":
            return finish(c, row, p, now, ip, agent)
        require(action == "signup-verify", "Unknown registration step.")
        result = verify(c, row, p, now)
    if isinstance(result, ride.Problem):
        raise result
    return result
