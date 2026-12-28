"""One origin for the original Stitch screens and JSON API. No runtime packages required."""

import json, os, sys, sqlite3, secrets, re, ssl, smtplib, threading, time, traceback, mimetypes
from email.message import EmailMessage
from contextlib import closing
from http import HTTPStatus
from socketserver import ThreadingMixIn
from wsgiref.simple_server import make_server, WSGIServer, WSGIRequestHandler
from student_teacher_driver import ride
from student_teacher_driver.ride import (
    ROOT,
    require,
    Problem,
    one,
    database,
    password,
    digest,
    now,
)

RIDE_WEB = ROOT / "student_teacher_driver/frontend"
ADMIN_WEB = ROOT / "admin_portal/frontend"
ASSETS = ROOT / "shared/assets"


def static_file(path):
    """Map the original public URLs to the two portal folders."""
    if path in ("/admin", "/admin/", "/views/admin.html"):
        root, name = ADMIN_WEB, "admin.html"
    elif path in ("/admin.js", "/admin.css"):
        root, name = ADMIN_WEB, path[1:]
    elif path.startswith("/assets/"):
        root, name = ASSETS, path.removeprefix("/assets/")
    else:
        root = RIDE_WEB
        name = "views/login.html" if path == "/" else path.lstrip("/")
    target = (root / name).resolve()
    require(target.is_relative_to(root), "Not found.", 404)
    return target


LIMIT = {}
LOCK = threading.Lock()


def throttle(ip):
    with LOCK:
        LIMIT[ip] = [t for t in LIMIT.get(ip, []) if now() - t < 60]
        require(len(LIMIT[ip]) < 16, "Try again in one minute.", 429)
        LIMIT[ip].append(now())


def mail(to, title, text):
    m = EmailMessage()
    m["From"] = os.environ["SMTP_FROM"]
    m["To"] = to
    m["Subject"] = "SJCE Ride | " + title
    m.set_content(text)
    with smtplib.SMTP_SSL(
        os.environ["SMTP_HOST"],
        int(os.getenv("SMTP_PORT", "465")),
        timeout=8,
        context=ssl.create_default_context(),
    ) as s:
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        s.send_message(m)


def deliver(num):
    with database() as c:
        r = one(
            c,
            "SELECT r.*,t.bus FROM reports r LEFT JOIN trips t ON r.trip=t.id WHERE r.id=?",
            num,
        )
    status = "Received by transport office"
    if os.getenv("RIDE_OFFICE_EMAIL") and os.getenv("SMTP_HOST"):
        try:
            mail(
                os.environ["RIDE_OFFICE_EMAIL"],
                r["kind"] + " #" + str(num),
                json.dumps(r, indent=2, ensure_ascii=False),
            )
            status = "Accepted by mail server"
        except Exception:
            status = "Received by transport office • email unavailable"
    with database() as c:
        c.execute("UPDATE reports SET delivery=? WHERE id=?", (status, num))
    return {"id": num, "delivery": status}


def auth(action, p):
    role = p.get("role")
    require(
        role in ("student", "teacher", "driver")
        or (role == "admin" and action == "login"),
        "Choose a role.",
    )
    if action == "login":
        uid = p["id"].strip().upper()
        with database() as c:
            user = one(c, "SELECT * FROM users WHERE id=? AND role=?", uid, role)
        hashed = password(p["password"], user["hash"].split(":")[0] if user else None)
        require(
            user and secrets.compare_digest(user["hash"], hashed),
            "Check your role, ID and password.",
            401,
        )
        require(user["active"] == 1, "This account is awaiting college approval.", 403)
        token = secrets.token_urlsafe(32)
        with database() as c:
            if role == "admin":
                from admin_portal import admin

                admin.verify(c, user, p)
            c.execute("DELETE FROM sessions WHERE expires<=?", (now(),))
            c.execute(
                "INSERT INTO sessions VALUES(?,?,?)",
                (digest(token), uid, now() + 43200),
            )
        return dict(token=token, role=role)
    email = p["email"].strip().lower()
    domain = os.getenv("RIDE_DOMAIN", "").lower()
    require(
        role in ("driver", "teacher")
        and re.fullmatch(r"[a-z0-9._+-]+@[a-z0-9.-]+\.[a-z]+", email)
        and domain
        and email.endswith("@" + domain),
        "Use a configured college email.",
    )
    if action == "otp":
        code = f"{secrets.randbelow(1000000):06d}"
        with database() as c:
            old = one(c, "SELECT * FROM codes WHERE email=?", email)
            require(
                not old or old["expires"] < now() + 555,
                "Wait 45 seconds before resending.",
                429,
            )
            c.execute(
                "INSERT OR REPLACE INTO codes VALUES(?,?,?,0)",
                (email, digest(code), now() + 600),
            )
        try:
            mail(
                email,
                "Verify your account",
                f"Your verification code is {code}. It expires in 10 minutes.",
            )
        except Exception:
            raise Problem("Email delivery unavailable. Check SMTP settings.", 503)
        return {"message": "Verification email submitted."}
    uid = p["id"].strip().upper()
    require(
        re.fullmatch(r"[0-9]{10}" if role == "driver" else r"[A-Z0-9-]{3,24}", uid),
        "Enter a valid phone number or teacher ID.",
    )
    require(
        15 <= len(p["password"]) <= 128 and 2 <= len(p["name"].strip()) <= 80,
        "Enter your name and a password of at least 15 characters.",
    )
    with database() as c:
        row = one(
            c,
            "SELECT * FROM codes WHERE email=? AND expires>? AND attempts<5",
            email,
            now(),
        )
        success = row and secrets.compare_digest(row["digest"], digest(p["code"]))
        if success:
            c.execute("DELETE FROM codes WHERE email=?", (email,))
        else:
            c.execute("UPDATE codes SET attempts=attempts+1 WHERE email=?", (email,))
    require(success, "Invalid or expired verification code.")
    try:
        with database() as c:
            c.execute(
                "INSERT INTO users(id,role,name,email,hash,active) VALUES(?,?,?,?,?,0)",
                (uid, role, p["name"].strip(), email, password(p["password"])),
            )
    except sqlite3.IntegrityError:
        raise Problem("This ID or email is already registered.", 409)
    return {"message": "Application saved. College approval required before sign-in."}


def api(action, p, env):
    registration = all(
        os.getenv(k)
        for k in ("RIDE_DOMAIN", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM")
    )
    if action == "config":
        return dict(registration=registration)
    if action in ("setup", "activate"):
        from admin_portal import office

        throttle(env.get("REMOTE_ADDR"))
        with database() as c:
            return office.setup(c, p) if action == "setup" else office.activate(c, p)
    if action in ("otp", "register"):
        require(
            registration, "Contact the transport office for account activation.", 403
        )
    if action in ("login", "otp", "register"):
        throttle(env.get("REMOTE_ADDR"))
        return auth(action, p)
    token = env.get("HTTP_AUTHORIZATION", "").removeprefix("Bearer ")
    with database() as c:
        result = ride.operate(c, token, action, p)
    if action == "report":
        return deliver(result["id"])
    return result


MAX_JSON_BYTES = 16 * 1024


def read_json(env, *, bounded_stream=False):
    require(env["REQUEST_METHOD"] == "POST", "Expected a POST request.", 405)
    media_type = env.get("CONTENT_TYPE", "").partition(";")[0].strip().lower()
    require(media_type == "application/json", "Expected application/json.", 415)
    length = env.get("CONTENT_LENGTH")
    if length in (None, ""):
        # WSGI servers may expose a raw socket that cannot safely be read to EOF.
        require(bounded_stream or env.get("wsgi.input_terminated"), "Length required.", 411)
        body = env["wsgi.input"].read(MAX_JSON_BYTES + 1)
        require(len(body) <= MAX_JSON_BYTES, "Payload too large.", 413)
    else:
        require(length.isascii() and length.isdecimal(), "Invalid content length.")
        size = int(length)
        require(size <= MAX_JSON_BYTES, "Payload too large.", 413)
        body = env["wsgi.input"].read(size)
        require(len(body) == size, "Incomplete request body.")
    payload = json.loads(body)
    require(isinstance(payload, dict), "Expected a JSON object.")
    return payload


def local_health():
    uri = ride.DB.resolve().as_uri() + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            connection.execute("SELECT 1 FROM users LIMIT 1").fetchone()
    except sqlite3.Error:
        raise Problem("Local database unavailable.", 503)
    return {"service": "SJCE Ride", "storage": True, "roles": 4}


def app(env, start):
    status = 200
    mime = "application/json; charset=utf-8"
    path = env["PATH_INFO"]
    try:
        if path == "/api/health" and env["REQUEST_METHOD"] in ("GET", "POST"):
            data = json.dumps(local_health()).encode()
        elif path.startswith("/api/"):
            payload = read_json(env)
            data = json.dumps(api(path[5:], payload, env), allow_nan=False).encode()
        else:
            f = static_file(path)
            require(f.is_file(), "Not found.", 404)
            data = f.read_bytes()
            mime = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if f.suffix == ".js":
                mime = "text/javascript"
    except Problem as e:
        status = e.status
        data = json.dumps({"error": str(e)}).encode()
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        status = 400
        data = b'{"error":"Invalid request fields."}'
    except Exception:
        traceback.print_exc()
        status = 500
        data = b'{"error":"Server error. Please retry."}'
    start(
        str(status) + " " + HTTPStatus(status).phrase,
        [
            ("Content-Type", mime),
            ("Content-Length", str(len(data))),
            (
                "Cache-Control",
                "public, max-age=86400" if path.startswith("/assets/") else "no-store",
            ),
            ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "strict-origin-when-cross-origin"),
            (
                "Content-Security-Policy",
                "default-src 'self'; connect-src 'self' https://tiles.openfreemap.org; img-src 'self' data: https://tiles.openfreemap.org https://server.arcgisonline.com https://*.basemaps.cartocdn.com blob:; worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            ),
        ],
    )
    return [data]


class Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class Quiet(WSGIRequestHandler):
    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ride.init()
    port = int(os.getenv("PORT", "8765"))
    with make_server(
        "127.0.0.1", port, app, server_class=Server, handler_class=Quiet
    ) as server:
        url = f"http://127.0.0.1:{port}/"
        print("SJCE Ride", url, "| Ctrl+C to stop", flush=True)
        if "--open" in sys.argv:
            import webbrowser

            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
