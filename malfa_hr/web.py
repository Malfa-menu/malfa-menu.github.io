"""A tiny request router on top of the standard library."""
import json
import re
from datetime import date
from http.cookies import SimpleCookie
from urllib.parse import parse_qs

ROUTES = []


class HTTPError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


class Response:
    def __init__(self, body, status=200, content_type="application/json; charset=utf-8", headers=None):
        self.body = body if isinstance(body, bytes) else str(body).encode("utf-8")
        self.status, self.content_type, self.headers = status, content_type, headers or {}


class Req:
    def __init__(self, method, path, query, headers, body, ip):
        self.method, self.path, self.headers, self.body, self.ip = method, path, headers, body, ip
        self.query = {k: v[0] for k, v in parse_qs(query or "").items()}
        self.cookies = {}
        if headers.get("Cookie"):
            c = SimpleCookie()
            try:
                c.load(headers["Cookie"])
                self.cookies = {k: m.value for k, m in c.items()}
            except Exception:  # malformed cookie header
                self.cookies = {}
        self.params = {}
        self.user = None
        self.set_cookies = []
        self._json = None

    def json(self):
        if self._json is None:
            if not self.body:
                self._json = {}
            else:
                try:
                    self._json = json.loads(self.body.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    raise HTTPError(400, "البيانات المرسلة غير صالحة")
            if not isinstance(self._json, dict):
                raise HTTPError(400, "البيانات المرسلة غير صالحة")
        return self._json

    @property
    def secure(self):
        return self.headers.get("X-Forwarded-Proto", "").lower() == "https"

    def cookie(self, name, value, max_age):
        parts = [f"{name}={value}", "Path=/", "HttpOnly", "SameSite=Lax", f"Max-Age={max_age}"]
        if self.secure:
            parts.append("Secure")
        self.set_cookies.append("; ".join(parts))


def route(method, pattern, auth=None):
    rx = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", pattern) + "$")

    def deco(fn):
        ROUTES.append((method, rx, auth, fn))
        return fn
    return deco


def match(method, path):
    allowed = False
    for m, rx, auth, fn in ROUTES:
        mm = rx.match(path)
        if mm:
            if m == method:
                return fn, auth, mm.groupdict()
            allowed = True
    return None, None, allowed


# ------------------------------------------------------------- validation
def s(d, key, required=False, max_len=200, default=None):
    v = d.get(key, default)
    if v is None or (isinstance(v, str) and v.strip() == ""):
        if required:
            raise HTTPError(400, f"الحقل مطلوب: {key}")
        return default if default is not None else None
    v = str(v).strip()
    if len(v) > max_len:
        raise HTTPError(400, f"النص طويل جدًا: {key}")
    return v


def num(d, key, required=False, default=0.0, lo=None, hi=None):
    v = d.get(key)
    if v is None or v == "":
        if required:
            raise HTTPError(400, f"الحقل مطلوب: {key}")
        return default
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise HTTPError(400, f"رقم غير صالح: {key}")
    if f != f or f in (float("inf"), float("-inf")):
        raise HTTPError(400, f"رقم غير صالح: {key}")
    if (lo is not None and f < lo) or (hi is not None and f > hi):
        raise HTTPError(400, f"رقم خارج النطاق: {key}")
    return f


def iso(d, key, required=False):
    v = d.get(key) if isinstance(d, dict) else d
    if not v:
        if required:
            raise HTTPError(400, f"التاريخ مطلوب: {key}")
        return None
    try:
        return date.fromisoformat(str(v)[:10]).isoformat()
    except ValueError:
        raise HTTPError(400, f"تاريخ غير صالح: {key}")


def hhmm(v, key):
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(v or "")):
        raise HTTPError(400, f"وقت غير صالح: {key}")
    return v


def choice(d, key, options, default=None):
    v = d.get(key, default)
    if v not in options:
        raise HTTPError(400, f"قيمة غير صالحة: {key}")
    return v
