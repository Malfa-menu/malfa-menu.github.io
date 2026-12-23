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
                    raise HTTPError(400, "البيانات المرسلة غير صالحة | Invalid data") from None
            if not isinstance(self._json, dict):
                raise HTTPError(400, "البيانات المرسلة غير صالحة | Invalid data")
        return self._json

    @property
    def secure(self):
        return self.headers.get("X-Forwarded-Proto", "").lower() == "https"

    def cookie(self, name, value, max_age):
        parts = [f"{name}={value}", "Path=/", "HttpOnly", "SameSite=Lax", f"Max-Age={max_age}"]
        if self.secure:
            parts.append("Secure")
        self.set_cookies.append("; ".join(parts))


WORDS = ("action", "ext")      # path parts that are words; every other one is a record number


def route(method, pattern, auth=None):
    rx = re.compile("^" + re.sub(r"\{(\w+)\}", lambda m: f"(?P<{m[1]}>{'[a-z]+' if m[1] in WORDS else '[0-9]{1,12}'})", pattern) + "$")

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
# Field names as people know them, for the messages they read.
FIELD_AR = {"amount": "المبلغ", "cycle_end": "الدورة", "date": "التاريخ", "days": "عدد الأيام", "emp_no": "الرقم الوظيفي", "employee_id": "الموظف",
            "start_date": "تاريخ البداية", "end_date": "تاريخ النهاية", "leave_type": "نوع الإجازة", "login": "رقم الموظف أو الجوال", "name": "الاسم",
            "name_ar": "الاسم بالعربي", "note": "السبب أو الملاحظة", "target_id": "الزميل", "title": "العنوان", "ts": "الوقت", "username": "اسم المستخدم",
            "start_time": "وقت البداية", "end_time": "وقت النهاية", "break_minutes": "دقائق الراحة", "basic": "الراتب الأساسي", "housing": "بدل السكن",
            "transport": "بدل النقل", "other_allowance": "بدلات أخرى", "hire_date": "تاريخ المباشرة", "contract_end": "نهاية العقد", "months": "عدد الأشهر",
            "approved_amount": "المبلغ المعتمد", "monthly_installment": "القسط الشهري", "kind": "النوع", "category": "التصنيف", "minutes": "الدقائق",
            "qty": "العدد", "mobile_punch_radius": "مسافة البصمة", "lat": "الموقع", "lng": "الموقع", "accuracy": "دقة الموقع", "phone": "الجوال",
            "expiry_date": "تاريخ الانتهاء", "issue_date": "تاريخ الإصدار", "doc_type": "نوع الوثيقة", "start": "البداية", "end": "النهاية"}


def bad(ar, en, key):
    """A 400 in both languages, naming the field the way people know it."""
    return HTTPError(400, f"{ar}: {FIELD_AR.get(key, key)} | {en}: {key.replace('_', ' ')}")


def s(d, key, required=False, max_len=200, default=None):
    v = d.get(key, default)
    if v is None or (isinstance(v, str) and v.strip() == ""):
        if required:
            raise bad("الحقل مطلوب", "Required", key)
        return default if default is not None else None
    v = str(v).strip()
    if len(v) > max_len:
        raise bad("النص طويل جدًا", "Text is too long", key)
    return v


def num(d, key, required=False, default=0.0, lo=None, hi=None):
    v = d.get(key)
    if v is None or v == "":
        if required:
            raise bad("الحقل مطلوب", "Required", key)
        return default
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise bad("رقم غير صالح", "Invalid number", key) from None
    if f != f or f in (float("inf"), float("-inf")):
        raise bad("رقم غير صالح", "Invalid number", key)
    if (lo is not None and f < lo) or (hi is not None and f > hi):
        raise bad("رقم خارج النطاق", "Number out of range", key)
    return f


def iso(d, key, required=False):
    v = d.get(key) if isinstance(d, dict) else d
    if not v:
        if required:
            raise bad("التاريخ مطلوب", "Date required", key)
        return None
    try:
        return date.fromisoformat(str(v)[:10]).isoformat()
    except ValueError:
        raise bad("تاريخ غير صالح", "Invalid date", key) from None


def obj(d, key):
    """A nested object, or {} when it is missing."""
    v = d.get(key)
    if v is None or v == "":
        return {}
    if not isinstance(v, dict):
        raise bad("قيمة غير صالحة", "Invalid value", key)
    return v


def hhmm(v, key):
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(v or "")):
        raise bad("وقت غير صالح", "Invalid time", key)
    return v


def choice(d, key, options, default=None):
    v = d.get(key, default)
    if v not in options:
        raise bad("قيمة غير صالحة", "Invalid value", key)
    return v
