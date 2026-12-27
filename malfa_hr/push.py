"""Notifications on the phone (Web Push), for the staff site and the dashboard. No store, no paid service.

A phone that turns them on gives us an address at Apple, Google or Mozilla. A message is encrypted for that phone (RFC 8291),
signed with the site's own key (RFC 8292) and posted there. What to send is never decided where something happens: after a
change, `sweep` compares what each person should know with what was already sent to him, so nothing is sent twice or missed.
Amounts, leave types and reasons stay out of the text: anyone can read a locked screen.
"""
import base64
import json
import os
import re
import struct
import threading
import time
import traceback
import urllib.error
import urllib.request
from datetime import timedelta
from urllib.parse import urlsplit

from . import attendance, db, labor
from .web import HTTPError, route

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
except Exception:           # not installed on this computer: the site works as before, without notifications
    ec = None

# The only places a message may be posted to; an address comes from a browser, so it is never trusted.
SERVICES = re.compile(r"https://(fcm\.googleapis\.com|([\w-]+\.)*push\.apple\.com|([\w-]+\.)*push\.services\.mozilla\.com|([\w-]+\.)*notify\.windows\.com)/[!-~]+")
MAX_PHONES = 8              # per person
MAX_FAILS = 10              # a phone that refuses this many messages in a row is dropped
FRESH_H = 24                # older news is on the site, not worth a buzz
SCHEDULE_GAP_MIN = 3        # someone editing a week of shifts sends one message, not seven
BUDGET_S = 20               # the longest one round of sending may take
EVERY_S = 300               # a round also runs on an ordinary visit when none ran for this long


def available():
    return ec is not None


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64(text):
    return base64.urlsafe_b64decode(str(text) + "=" * (-len(str(text)) % 4))


# ---------------------------------------------------------------- key, encryption, posting
def _private():
    row = db.q1("SELECT value FROM app_keys WHERE name='push'")
    if not row:
        raw = ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32, "big")
        db.x("INSERT OR IGNORE INTO app_keys(name, value) VALUES ('push', ?)", (b64(raw),))
        row = db.q1("SELECT value FROM app_keys WHERE name='push'")
    return ec.derive_private_key(int.from_bytes(unb64(row["value"]), "big"), ec.SECP256R1())


def _point(private):
    return private.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def public_key():
    return b64(_point(_private()))


def encrypt(text, p256dh, auth, salt=None, private=None):
    """One aes128gcm record that only this phone can open."""
    phone = unb64(p256dh)
    private = private or ec.generate_private_key(ec.SECP256R1())
    salt = salt or os.urandom(16)
    mine = _point(private)
    shared = private.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), phone))

    def hkdf(salt_, secret, info, size):
        return HKDF(algorithm=hashes.SHA256(), length=size, salt=salt_, info=info).derive(secret)
    secret = hkdf(unb64(auth), shared, b"WebPush: info\0" + phone + mine, 32)
    key, nonce = hkdf(salt, secret, b"Content-Encoding: aes128gcm\0", 16), hkdf(salt, secret, b"Content-Encoding: nonce\0", 12)
    return salt + struct.pack("!IB", 4096, len(mine)) + mine + AESGCM(key).encrypt(nonce, text + b"\x02", None)


def _signature(endpoint, site):
    private, u = _private(), urlsplit(endpoint)
    head = b64(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
    claims = b64(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": site}).encode())
    r, s = decode_dss_signature(private.sign(f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={head}.{claims}.{b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={b64(_point(private))}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _opener():
    proxies = urllib.request.getproxies()
    if "https" not in proxies and os.environ.get("PYTHONANYWHERE_DOMAIN"):      # free accounts reach the outside only through it
        proxies["https"] = "http://proxy.server:3128"
    return urllib.request.build_opener(urllib.request.ProxyHandler(proxies), _NoRedirect)


def post(sub, message, timeout=6):
    """Send one message to one phone. True when the service took it. A phone that is gone is forgotten."""
    req = urllib.request.Request(sub["endpoint"], method="POST", data=encrypt(json.dumps(message, ensure_ascii=False).encode(), sub["p256dh"], sub["auth"]), headers={
        "TTL": "86400", "Urgency": "high", "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "Authorization": _signature(sub["endpoint"], sub["site"])})
    try:
        with _opener().open(req, timeout=timeout):
            pass
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            db.x("DELETE FROM push_subs WHERE endpoint=?", (sub["endpoint"],))
        else:
            _failed(sub, f"HTTP {e.code} {e.read(200)!r}")
        return False
    except Exception as e:      # no network, a timeout, keys that are not keys
        _failed(sub, repr(e))
        return False
    db.x("UPDATE push_subs SET fails=0, last_ok=? WHERE id=?", (db.now_s(), sub["id"]))
    return True


def _failed(sub, why):
    print(f"push: {urlsplit(sub['endpoint']).netloc}: {why}"[:300], flush=True)
    db.x("UPDATE push_subs SET fails=fails+1 WHERE id=?", (sub["id"],))
    db.x("DELETE FROM push_subs WHERE id=? AND fails>=?", (sub["id"], MAX_FAILS))


# ---------------------------------------------------------------- words
DAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def short(name):
    p = (name or "").split()
    return " ".join(p[:2]) if p and p[0] in ("عبد", "أبو", "ابو", "بن", "آل") else (p[0] if p else "")


def day(v, en=False, week=True):
    from .payroll_export import MONTHS
    x = labor.d(v)
    return (f"{x:%A} " if week else "") + f"{x.day} {x:%B}" if en else (f"{DAYS_AR[x.weekday()]} " if week else "") + f"{x.day} {MONTHS[x.month - 1]}"


def span(a, b, en=False):
    if a == b:
        return day(a, en)
    return f"{day(a, en, False)} to {day(b, en, False)}" if en else f"من {day(a, week=False)} إلى {day(b, week=False)}"


def month(v, en=False):
    from .payroll_export import MONTHS
    x = labor.d(v)
    return f"{x:%B} {x.year}" if en else f"{MONTHS[x.month - 1]} {x.year}"


def clock(ts, en=False):
    h, m = int(ts[11:13]), ts[14:16]
    return f"{h % 12 or 12}:{m} " + (("AM" if h < 12 else "PM") if en else ("ص" if h < 12 else "م"))


def _msg(keys, title, body, url, tag, at=None):
    return {"keys": keys, "title": title, "body": body, "url": url, "tag": tag, "at": at}


def staff_messages(e):
    """What this employee should hear about, from the same list his home page shows."""
    from .api_portal import news
    en, out, moved = e["lang"] == "en", [], []
    L = lambda ar, english: english if en else ar       # noqa: E731
    who = lambda x, side: short(x[f"{side}_en"] or x[f"{side}_ar"]) if en else short(x[f"{side}_ar"])       # noqa: E731
    for x in news(e):
        k, yes = x["kind"], x.get("status") == "approved"
        if k == "swap_ask":
            out.append(_msg([x["key"]], L(f"{who(x, 'requester')} يبي يبدّل معك", f"{who(x, 'requester')} wants to swap with you"), day(x["date"], en), "/#/requests", x["key"]))
        elif k == "leave":
            title = L("انقبلت إجازتك", "Your leave is approved") if yes else L("انلغت إجازتك", "Your leave was cancelled") if x["status"] == "cancelled" else L("ما انقبلت إجازتك", "Your leave was not approved")
            out.append(_msg([x["key"]], title, span(x["start_date"], x["end_date"], en), "/#/requests", x["key"], x["at"]))
        elif k == "correction":
            out.append(_msg([x["key"]], L("انقبل تصحيح بصمتك", "Your punch fix is approved") if yes else L("ما انقبل تصحيح بصمتك", "Your punch fix was not approved"), day(x["date"], en), "/#/attendance", x["key"], x["at"]))
        elif k == "advance":
            title = L("انقبل طلب السلفة", "Your advance is approved") if yes else L("انلغت السلفة", "Your advance was cancelled") if x["status"] == "cancelled" else L("ما انقبل طلب السلفة", "Your advance was not approved")
            out.append(_msg([x["key"]], title, L("افتح الموقع وشف التفاصيل", "Open the site for the details"), "/#/requests", x["key"], x["at"]))
        elif k == "swap":
            other = who(x, "target" if x["mine"] else "requester")
            title = L("انقبل تبديل الشفت", "Your shift swap is approved") if yes else L(f"{other} اعتذر عن التبديل", f"{other} declined the swap") if x["status"] == "declined" else L("ما انقبل تبديل الشفت", "Your shift swap was not approved")
            out.append(_msg([x["key"]], title, L(f"مع {other}، {day(x['date'])}", f"With {other}, {day(x['date'], True)}"), "/#/schedule" if yes else "/#/requests", x["key"], x["at"]))
        elif k == "payslip":
            out.append(_msg([x["key"]], L("نزلت قسيمة راتبك", "Your payslip is ready"), month(x["cycle_end"], en), f"/#/payslips/{x['id']}", x["key"], x["at"]))
        elif k == "announcement":
            title, body = (x["title_en"] or x["title"], x["body_en"] or x["body"]) if en else (x["title"], x["body"])
            out.append(_msg([x["key"]], title, (body or "")[:160], "/#/", x["key"], x["at"]))
        elif k == "schedule":
            moved.append(x)
    for w in db.q("SELECT id, effective_date, created_at FROM week_history WHERE employee_id=? AND created_by LIKE 'admin:%' AND effective_date<>? ORDER BY id DESC LIMIT 1", (e["id"], attendance.FIRST_DAY)):
        out.append(_msg([f"week:{w['id']}"], L("تغيّر جدولك الأسبوعي", "Your weekly schedule changed"), L(f"يبدأ {day(w['effective_date'])}", f"Starts {day(w['effective_date'], True)}"), "/#/schedule", "schedule", w["created_at"]))
    return out, moved


def _schedule_message(moved, en):
    x = moved[0]
    if len(moved) == 1:
        sh = x["shift"]
        text = ((sh["name_en"] or sh["name"]) if en else sh["name"]) + f" {clock(x['start'], en)} " + ("to" if en else "إلى") + f" {clock(x['end'], en)}" if sh else ("Day off" if en else "راحة")
        body = f"{day(x['date'], en)}: {text}"
    else:
        body = f"{len(moved)} days changed. Open your schedule" if en else f"{'يومين تغيّرت' if len(moved) == 2 else f'{len(moved)} أيام تغيّرت'}. شف جدولك"
    return _msg([m["key"] for m in moved], "Your schedule changed" if en else "تغيّر جدولك", body, "/#/schedule", "schedule", x["at"])


def office_messages(u):
    """What waits for this dashboard user. A supervisor hears only about what he can decide."""
    from . import payroll
    out, boss = [], u["role"] != "supervisor"
    since = _ago(FRESH_H * 60)
    J = "SELECT r.*, e.name_ar FROM {} r JOIN employees e ON e.id=r.employee_id WHERE r.status='pending' AND r.created_at > ? ORDER BY r.id"
    if boss:
        for r in db.q(J.format("leave_requests"), (since,)):
            out.append(_msg([f"leave:{r['id']}"], "طلب إجازة جديد", f"{short(r['name_ar'])}، {span(r['start_date'], r['end_date'])}", "/admin#/requests", f"leave:{r['id']}", r["created_at"]))
        for r in db.q(J.format("advances"), (since,)):
            out.append(_msg([f"adv:{r['id']}"], "طلب سلفة جديد", short(r["name_ar"]), "/admin#/requests", f"adv:{r['id']}", r["created_at"]))
    for r in db.q(J.format("attendance_requests"), (since,)):
        out.append(_msg([f"fix:{r['id']}"], "طلب تصحيح بصمة", f"{short(r['name_ar'])}، {day(r['date'])}", "/admin#/requests", f"fix:{r['id']}", r["created_at"]))
    for w in db.q("SELECT w.id, w.date, a.name_ar a, b.name_ar b FROM swap_requests w JOIN employees a ON a.id=w.requester_id JOIN employees b ON b.id=w.target_id "
                  "WHERE w.status='pending_admin' AND w.date >= ?", (db.today().isoformat(),)):
        out.append(_msg([f"swap:{w['id']}"], "تبديل شفت ينتظر موافقتك", f"{short(w['a'])} مع {short(w['b'])}، {day(w['date'])}", "/admin#/requests", f"swap:{w['id']}"))
    if not boss:
        return out
    ap = payroll.approver()
    for r in db.q("SELECT * FROM payroll_runs WHERE status='submitted' OR returned_at > ? OR approved_at > ?", (since, since)):
        url, name = f"/admin#/payroll/{r['id']}", month(r["cycle_end"])
        if r["status"] == "submitted" and ap and ap["id"] == u["id"]:
            out.append(_msg([f"run:{r['id']}:up:{r['submitted_at']}"], "المسير ينتظر موافقتك", f"{name}، رفعه {short(r['submitted_by_name'])}", url, f"run:{r['id']}", r["submitted_at"]))
        elif r["status"] == "draft" and r["returned_at"] and r["returned_at"] > since:
            last = db.q1("SELECT actor FROM audit_log WHERE action='payroll.submit' AND entity_id=? ORDER BY id DESC LIMIT 1", (str(r["id"]),))
            if last and last["actor"] == f"admin:{u['username']}":
                out.append(_msg([f"run:{r['id']}:back:{r['returned_at']}"], "رجع لك المسير للتعديل", f"{name}، افتحه وشف ملاحظة {short(r['returned_by_name'])}", url, f"run:{r['id']}", r["returned_at"]))
        elif r["status"] in ("approved", "published") and r["approved_at"] and r["approved_at"] > since and r["submitted_by"] == u["id"] and r["approved_by_name"] != payroll.user_name(u):
            out.append(_msg([f"run:{r['id']}:ok:{r['approved_at']}"], "انقبل المسير", f"{name}، وافق عليه {short(r['approved_by_name'])}", url, f"run:{r['id']}", r["approved_at"]))
    return out


# ---------------------------------------------------------------- who gets what
def _ago(minutes):
    return (db.now() - timedelta(minutes=minutes)).strftime(attendance.FMT)


def _person(kind, uid):
    return db.q1("SELECT * FROM employees WHERE id=? AND status='active'" if kind == "employee" else "SELECT * FROM admins WHERE id=? AND active=1", (uid,))


def _messages(kind, user):
    if kind == "admin":
        return office_messages(user), []
    return staff_messages(user)


def _claim(kind, uid, keys):
    """Mark keys as sent and return those that were not. Two servers sweeping at once cannot both get the same one."""
    out = []
    for k in keys:
        with db._write_lock:
            if db.conn().execute("INSERT OR IGNORE INTO push_sent(kind, user_id, key, at) VALUES (?,?,?,?)", (kind, uid, k, db.now_s())).rowcount:
                out.append(k)
    return out


def _known(kind, uid):
    return {r["key"] for r in db.q("SELECT key FROM push_sent WHERE kind=? AND user_id=?", (kind, uid))}


def sweep():
    """Send everyone with a phone what he has not been sent. Returns the number of messages."""
    start, sent = time.monotonic(), 0
    for p in db.q("SELECT DISTINCT kind, user_id FROM push_subs"):
        kind, uid = p["kind"], p["user_id"]
        user = _person(kind, uid)
        if not user:                    # left, or his account was stopped
            db.x("DELETE FROM push_subs WHERE kind=? AND user_id=?", (kind, uid))
            continue
        messages, moved = _messages(kind, user)
        known = _known(kind, uid)
        moved = [m for m in moved if m["key"] not in known and m["at"] > _ago(FRESH_H * 60)]
        if moved and not db.q1("SELECT 1 FROM push_sent WHERE kind=? AND user_id=? AND key LIKE 'shift:%' AND at > ?", (kind, uid, _ago(SCHEDULE_GAP_MIN))):
            messages.append(_schedule_message(sorted(moved, key=lambda m: m["date"]), user["lang"] == "en"))
        for m in messages:
            if time.monotonic() - start > BUDGET_S:
                return sent
            if all(k in known for k in m["keys"]) or (m["at"] and m["at"] <= _ago(FRESH_H * 60)):
                continue
            mine = _claim(kind, uid, m["keys"])
            if not mine:
                continue
            if deliver(kind, uid, m):
                sent += 1
            else:                       # nobody got it: free it for the next round
                db.conn().executemany("DELETE FROM push_sent WHERE kind=? AND user_id=? AND key=?", [(kind, uid, k) for k in mine])
    return sent


def deliver(kind, uid, m):
    message = {k: m[k] for k in ("title", "body", "url", "tag")}
    return any([post(s, message) for s in db.q("SELECT * FROM push_subs WHERE kind=? AND user_id=?", (kind, uid))])


_lock, _state = threading.Lock(), {"wake": False, "last": 0.0}


def wake():
    """Something changed: look for messages once this answer has gone out."""
    _state["wake"] = True


def due():
    return available() and (_state["wake"] or time.monotonic() - _state["last"] > EVERY_S)


def run():
    """One round, after the answer to the request that caused it. Never raises, never two at a time."""
    if not _lock.acquire(blocking=False):
        return
    try:
        while _state["wake"] or time.monotonic() - _state["last"] > EVERY_S:
            _state.update(wake=False, last=time.monotonic())
            sweep()
    except Exception:
        traceback.print_exc()
    finally:
        _lock.release()
        db.reset_connection()


# ---------------------------------------------------------------- turning it on and off
def _allowed(endpoint):
    extra = os.environ.get("MALFA_PUSH_TEST")       # the tests' own service
    return bool(len(endpoint) <= 1000 and (SERVICES.fullmatch(endpoint) or (extra and endpoint.startswith(extra))))


def _status(req):
    return {"key": public_key() if available() else None}


def _turn_on(kind, req):
    if not available():
        raise HTTPError(400, "الإشعارات مو متاحة على هذا السيرفر | Notifications aren't available on this server")
    b, uid = req.json(), req.user["id"]
    endpoint, p256dh, auth = (str(b.get(k) or "") for k in ("endpoint", "p256dh", "auth"))
    try:
        good = _allowed(endpoint) and len(unb64(auth)) == 16 and ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64(p256dh))
    except Exception:
        good = False
    if not good:
        raise HTTPError(400, "هذا المتصفح ما يدعم الإشعارات | This browser doesn't support notifications")
    host = re.sub(r"[^\w.:-]", "", req.headers.get("X-Forwarded-Host") or req.headers.get("Host") or "")
    first = not db.q1("SELECT 1 FROM push_subs WHERE kind=? AND user_id=?", (kind, uid))
    db.x("INSERT INTO push_subs(kind, user_id, endpoint, p256dh, auth, site, created_at) VALUES (?,?,?,?,?,?,?) "
         "ON CONFLICT(kind, endpoint) DO UPDATE SET user_id=excluded.user_id, p256dh=excluded.p256dh, auth=excluded.auth, site=excluded.site, fails=0",
         (kind, uid, endpoint, p256dh, auth, f"https://{host.split(':')[0]}", db.now_s()))
    db.x("DELETE FROM push_subs WHERE kind=? AND user_id=? AND id NOT IN (SELECT id FROM push_subs WHERE kind=? AND user_id=? ORDER BY id DESC LIMIT ?)", (kind, uid, kind, uid, MAX_PHONES))
    if first:                   # what is on his page already is not news
        messages, moved = _messages(kind, _person(kind, uid))
        _claim(kind, uid, [k for m in messages for k in m["keys"]] + [m["key"] for m in moved])
        db.x("DELETE FROM push_sent WHERE at < ?", (_ago(60 * 24 * 60),))
    if not b.get("hello"):
        return {"ok": True}
    en = kind == "employee" and req.user["lang"] == "en"
    sub = db.q1("SELECT * FROM push_subs WHERE kind=? AND endpoint=?", (kind, endpoint))
    sent = post(sub, {"title": "Notifications are on" if en else "الإشعارات اشتغلت", "url": "/admin" if kind == "admin" else "/", "tag": "hello",
                      "body": "You'll hear from Malfa here" if en else "توصلك الطلبات والموافقات هنا" if kind == "admin" else "أي خبر يخصك يوصلك هنا"})
    return {"ok": True, "sent": sent}


def _turn_off(kind, req):
    db.x("DELETE FROM push_subs WHERE kind=? AND user_id=? AND endpoint=?", (kind, req.user["id"], str(req.json().get("endpoint") or "")))
    return {"ok": True}


for _kind, _base in (("employee", "/api/portal/push"), ("admin", "/api/admin/push")):
    route("GET", _base, _kind)(_status)
    route("POST", _base, _kind)(lambda req, k=_kind: _turn_on(k, req))
    route("POST", _base + "/remove", _kind)(lambda req, k=_kind: _turn_off(k, req))
