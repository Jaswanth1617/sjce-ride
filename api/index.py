"""One private college database. Conditional writes serialize overlapping updates."""

import os, re, json, zlib, sqlite3, time, sys
from pathlib import Path
from urllib.parse import parse_qs, urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
from student_teacher_driver import ride


class Conflict(Exception):
    pass


def stored_request(path, body=None, etag=None):
    token = os.environ["BLOB_READ_WRITE_TOKEN"]
    store = token.split("_")[3].lower()
    if not re.fullmatch("[a-z0-9]+", store):
        raise RuntimeError("Invalid store configuration")
    headers = {"Authorization": "Bearer " + token, "x-api-version": "12"}
    if body is None:
        url = f"https://{store}.private.blob.vercel-storage.com/{path}?cache=0"
        headers["Cache-Control"] = "no-cache"
    else:
        url = "https://vercel.com/api/blob?" + urlencode({"pathname": path})
        headers.update(
            {
                "x-vercel-blob-access": "private",
                "x-content-type": "application/octet-stream",
                "x-add-random-suffix": "0",
                "x-cache-control-max-age": "0",
                "x-allow-overwrite": "1" if etag else "0",
            }
        )
        if etag:
            headers["x-if-match"] = etag
    try:
        with urlopen(
            Request(
                url, data=body, headers=headers, method="GET" if body is None else "PUT"
            ),
            timeout=6,
        ) as resp:
            return resp.read(), resp.headers.get("ETag")
    except HTTPError as ex:
        if body is None and ex.code == 404:
            return None, None
        if body is not None and ex.code in (409, 412):
            raise Conflict()
        raise


def run(action, p, env):
    ride.require(
        os.getenv("VERCEL_ENV", "production") == "production",
        "This deployment is not connected to the transport office.",
        503,
    )
    if action == "config":
        return server.api(action, p, env)
    path = "college/v1/transport.bin"
    for attempt in range(3):
        raw, etag = stored_request(path)
        if raw is not None and not etag:
            raise RuntimeError("Missing storage version")
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row
        binding = ride.REQUEST_DB.set(db)
        try:
            before = db.total_changes
            if raw is None:
                ride.require(
                    action == "setup",
                    (
                        "Check your role, ID and password."
                        if action == "login"
                        else "Sign in to continue."
                    ),
                    401,
                )
                ride.init()
            else:
                db.deserialize(zlib.decompress(raw))
                if not ride.one(
                    db, "SELECT name FROM sqlite_master WHERE name='administrators'"
                ):
                    ride.init()
            db.execute("PRAGMA foreign_keys=ON")
            error = None
            try:
                result = server.api(action, p, env)
            except ride.Problem as failure:
                # A failed OTP can still commit an attempt counter.
                if not (action == "register" and db.total_changes != before):
                    raise
                error = failure
            if db.total_changes != before:
                data = zlib.compress(db.serialize(), 3)
                try:
                    stored_request(path, data, etag)
                except Conflict:
                    time.sleep(0.08 * (attempt + 1))
                    continue
            if error:
                raise error
            return result
        finally:
            ride.REQUEST_DB.reset(binding)
            db.close()
    raise ride.Problem("Trip updated in another tab. Please retry.", 409)


def app(environ, start_response):
    from http import HTTPStatus

    code = 200
    op = parse_qs(environ.get("QUERY_STRING", "")).get(
        "op", [environ["PATH_INFO"].split("/")[-1]]
    )[0]
    try:
        if op == "health":
            result = {
                "service": "SJCE Ride",
                "storage": bool(os.getenv("BLOB_READ_WRITE_TOKEN")),
                "roles": 4,
            }
        else:
            ride.require(
                environ["REQUEST_METHOD"] == "POST"
                and environ.get("CONTENT_TYPE", "").split(";")[0] == "application/json",
                "Expected a JSON POST.",
                405,
            )
            size = int(environ.get("CONTENT_LENGTH") or 0)
            ride.require(0 <= size <= 16384, "Invalid payload.", 413)
            data = environ["wsgi.input"].read(size or 16385)
            ride.require(len(data) <= 16384, "Payload too large.", 413)
            payload = json.loads(data)
            ride.require(type(payload) == dict, "Invalid payload.")
            result = run(op, payload, environ)
    except ride.Problem as e:
        code = e.status
        result = {"error": str(e)}
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        code = 400
        result = {"error": "Invalid request fields."}
    except HTTPError as e:
        print("Blob service error", e.code, op)
        code = 503
        result = {"error": "Storage temporarily unavailable. Please retry."}
    except Exception as e:
        print("Ride API failure", op, type(e).__name__)
        code = 503
        result = {"error": "Ride service unavailable. Please retry."}
    content = json.dumps(result).encode()
    start_response(
        f"{code} {HTTPStatus(code).phrase}",
        [
            ("Content-Type", "application/json"),
            ("Cache-Control", "private, no-store"),
            ("Content-Length", str(len(content))),
        ],
    )
    return [content]
