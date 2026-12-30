"""Opt-in session-scoped Web Push, delivered after the database write succeeds."""

import os
import json
import re
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from contextlib import contextmanager

pending = ContextVar("pending", default=None)
ENDPOINT = re.compile(
    r"https://(?:fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|(?:[a-z0-9-]+\.)?push\.apple\.com|[a-z0-9.-]+\.notify\.windows\.com)/[a-zA-Z0-9._~:/?+=&%-]{10,2048}"
)


def public_key():
    if all(
        os.getenv(k)
        for k in ("RIDE_VAPID_PRIVATE", "RIDE_VAPID_PUBLIC", "RIDE_VAPID_SUBJECT")
    ):
        return os.environ["RIDE_VAPID_PUBLIC"]


def register(c, u, p, session):
    from student_teacher_driver.ride import require, now

    c.execute(
        "DELETE FROM push_devices WHERE session_hash=? OR session_hash NOT IN (SELECT token FROM sessions WHERE expires>?)",
        (session, now()),
    )
    if p.get("disable") is True:
        return {"enabled": False}
    require(public_key(), "Push has not been configured.", 409)
    sub = p.get("subscription", {})
    endpoint = sub.get("endpoint", "")
    require(
        ENDPOINT.fullmatch(endpoint)
        and all(
            re.fullmatch("[A-Za-z0-9_-]{20,150}", sub.get("keys", {}).get(k, ""))
            for k in ("auth", "p256dh")
        ),
        "Unsupported push subscription.",
    )
    c.execute(
        """INSERT INTO push_devices(endpoint,uid,session_hash,subscription) VALUES(?,?,?,?)
        ON CONFLICT(endpoint) DO UPDATE SET uid=excluded.uid,session_hash=excluded.session_hash,subscription=excluded.subscription""",
        (endpoint, u["id"], session, json.dumps(sub)),
    )
    return {"enabled": True}


def collect(c, uid, kind, stamp, body):
    queue = pending.get()
    if queue is None or not public_key():
        return
    for row in c.execute(
        """SELECT d.endpoint,d.subscription FROM push_devices d JOIN sessions s ON
        s.token=d.session_hash AND d.uid=s.uid JOIN users u ON u.id=d.uid
        WHERE d.uid=? AND u.active=1 AND s.expires>?""",
        (uid, stamp),
    ):
        message = (
            body
            if kind == "alarm"
            else "Your ride has an update. Open SJCE Ride for details."
        )
        queue[row[0], kind] = (row[1], message)


def deliver(item):
    try:
        import requests
        from pywebpush import webpush

        class Direct(requests.Session):
            def post(self, url, **params):
                return super().post(url, allow_redirects=False, **params)

        sub = json.loads(item[0])
        if not ENDPOINT.fullmatch(sub["endpoint"]):
            return
        with Direct() as session:
            webpush(
                subscription_info=sub,
                data=item[1],
                ttl=120,
                timeout=3,
                requests_session=session,
                vapid_private_key=os.environ["RIDE_VAPID_PRIVATE"],
                vapid_claims={"sub": os.environ["RIDE_VAPID_SUBJECT"]},
            )
    except Exception as error:
        print("Push delivery failed", type(error).__name__)


@contextmanager
def after_save():
    queue = {}
    binding = pending.set(queue)
    try:
        yield
    finally:
        pending.reset(binding)
    if queue:
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(deliver, queue.values()))


def reset_attempt():
    if pending.get() is not None:
        pending.get().clear()
