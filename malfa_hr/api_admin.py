"""HR dashboard API (/api/admin/...)."""
import base64
import json
import os
import re
import secrets
from datetime import timedelta

from . import adms, attendance, db, importers, labor, payroll, security
from .web import HTTPError, Response, choice, hhmm, iso, num, obj, route, s

EMP_FIELDS_TEXT = ["emp_no", "device_pin", "name_ar", "name_en", "nationality", "id_number", "phone", "email",
                   "job_title", "department", "iban", "bank", "notes", "end_reason"]
ALLOWED_UPLOADS = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}
MAX_UPLOAD = 6 * 1024 * 1024


def actor(req):
    return f"admin:{req.user['username']}"


def with_deciders(rows):
    """Add the name of the dashboard user who decided each request."""
    names = {f"admin:{u['username']}": u["name"] or u["username"] for u in db.q("SELECT username, name FROM admins")}
    for r in rows:
        r["decided_by_name"] = names.get(r.get("decided_by"), "") if r.get("decided_by") else None
    return rows


SENSITIVE = ("basic", "housing", "transport", "other_allowance", "iban", "bank", "id_number", "gosi_system",
             "leave_opening", "notes", "is_muslim")


def owner_only(req):
    if req.user.get("role") != "owner":
        raise HTTPError(403, "هذا الإجراء للمالك فقط")


def health_expired(eid):
    return bool(db.q1("SELECT 1 FROM documents WHERE employee_id=? AND doc_type='health_card' AND expiry_date IS NOT NULL "
                      "AND expiry_date <> '' AND expiry_date < ?", (eid, db.today().isoformat())))


def is_supervisor(req):
    return req.user and req.user.get("role") == "supervisor"


def emp_out(e, req=None):
    e = dict(e)
    e.pop("pin_hash", None)
    if req is not None and is_supervisor(req):
        for k in SENSITIVE:
            e.pop(k, None)
        e["default_week"] = attendance.week_of(e)
        e["has_pin"] = bool(db.q1("SELECT pin_hash FROM employees WHERE id=?", (e["id"],))["pin_hash"])
        return e
    e["default_week"] = attendance.week_of(e)
    e["has_pin"] = bool(db.q1("SELECT pin_hash FROM employees WHERE id=?", (e["id"],))["pin_hash"])
    e["gross"] = round(sum(float(e[k] or 0) for k in ("basic", "housing", "transport", "other_allowance")), 2)
    return e


def get_emp(eid):
    e = db.q1("SELECT * FROM employees WHERE id=?", (eid,))
    if not e:
        raise HTTPError(404, "الموظف غير موجود")
    return e


def _magic_ok(raw, ext):
    if ext == ".pdf":
        return raw[:5] == b"%PDF-"
    if ext == ".png":
        return raw[:8] == b"\x89PNG\r\n\x1a\n"
    if ext in (".jpg", ".jpeg"):
        return raw[:3] == b"\xff\xd8\xff"
    if ext == ".webp":
        return raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    return False


def save_upload(f):
    if not f:
        return None, None
    if not isinstance(f, dict):
        raise HTTPError(400, "الملف غير صالح | Invalid file")
    name = str(f.get("name") or "file")
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_UPLOADS:
        raise HTTPError(400, "نوع الملف غير مسموح. المسموح: PDF أو صورة | Only PDF or image files")
    try:
        raw = base64.b64decode(f.get("data") or "", validate=False)
    except ValueError:
        raise HTTPError(400, "الملف غير صالح | Invalid file") from None
    if len(raw) > MAX_UPLOAD:
        raise HTTPError(400, "حجم الملف أكبر من 6 ميجا | File is larger than 6 MB")
    if not _magic_ok(raw, ext):
        raise HTTPError(400, "محتوى الملف لا يطابق نوعه | The file content does not match its type")
    stored = secrets.token_hex(16) + ext
    with open(os.path.join(db.UPLOAD_DIR, stored), "wb") as fh:
        fh.write(raw)
    return stored, name[:120]


def delete_upload(stored):
    if stored and re.fullmatch(r"[0-9a-f]{32}\.[a-z]{3,4}", stored):
        try:
            os.remove(os.path.join(db.UPLOAD_DIR, stored))
        except OSError:
            pass


def file_response(stored, orig):
    if not stored or not re.fullmatch(r"[0-9a-f]{32}\.[a-z]{3,4}", stored):
        raise HTTPError(404, "لا يوجد ملف")
    path = os.path.join(db.UPLOAD_DIR, stored)
    if not os.path.exists(path):
        raise HTTPError(404, "لا يوجد ملف")
    ext = os.path.splitext(stored)[1]
    ctype = {".pdf": "application/pdf", ".png": "image/png", ".webp": "image/webp"}.get(ext, "image/jpeg")
    with open(path, "rb") as fh:
        data = fh.read()
    from urllib.parse import quote
    return Response(data, content_type=ctype,
                    headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(orig or stored)}"})


# ------------------------------------------------------------------ auth
@route("POST", "/api/admin/login")
def login(req):
    b = req.json()
    username = s(b, "username", True, 60).lower()
    key, ipkey = f"admin:{username}", f"admin-ip:{req.ip}"
    left = max(security.throttle.blocked(key), security.ip_throttle.blocked(ipkey))
    if left:
        raise HTTPError(429, f"محاولات كثيرة. حاول بعد {left // 60 + 1} دقيقة")
    a = db.q1("SELECT * FROM admins WHERE lower(username)=? AND active=1", (username,))
    if not a:
        security.burn_time(str(b.get("password") or ""))
    if not a or not security.verify_secret(str(b.get("password") or ""), a["pass_hash"]):
        security.throttle.fail(key)
        security.ip_throttle.fail(ipkey)
        raise HTTPError(401, "اسم المستخدم أو كلمة المرور غير صحيحة")
    security.throttle.ok(key)
    req.cookie("mhr_admin", security.create_session("admin", a["id"]), 12 * 3600)
    db.audit(f"admin:{a['username']}", "login", "admin", a["id"], {"ip": req.ip})
    return {"ok": True, "must_change": bool(a["must_change"])}


@route("POST", "/api/admin/logout", "admin")
def logout(req):
    security.end_session(req.cookies.get("mhr_admin"))
    req.cookie("mhr_admin", "", 0)
    return {"ok": True}


@route("GET", "/api/admin/me", "admin")
def me(req):
    u = req.user
    st = db.get_settings()
    return {"id": u["id"], "username": u["username"], "name": u["name"], "role": u["role"], "is_owner": u["role"] == "owner",
            "must_change": bool(u["must_change"]), "company": st["company_name_ar"],
            "today": business_today().isoformat()}


@route("POST", "/api/admin/password", "admin")
def change_password(req):
    b = req.json()
    if not security.verify_secret(str(b.get("current") or ""), req.user["pass_hash"]):
        raise HTTPError(400, "كلمة المرور الحالية غير صحيحة")
    new = str(b.get("new") or "")
    if len(new) < 10:
        raise HTTPError(400, "كلمة المرور الجديدة لازم تكون 10 أحرف على الأقل")
    db.x("UPDATE admins SET pass_hash=?, must_change=0 WHERE id=?", (security.hash_secret(new), req.user["id"]))
    security.end_other_sessions("admin", req.user["id"], req.cookies.get("mhr_admin"))
    db.audit(actor(req), "password.change", "admin", req.user["id"])
    return {"ok": True}


@route("GET", "/api/admin/admins", "admin")
def admins_list(req):
    return {"admins": db.q("SELECT id, username, name, role, active, created_at FROM admins ORDER BY id")}


@route("POST", "/api/admin/admins", "admin")
def admins_create(req):
    if req.user["role"] != "owner":
        raise HTTPError(403, "إضافة المستخدمين للمالك فقط")
    b = req.json()
    username = s(b, "username", True, 40).lower()
    if not re.fullmatch(r"[a-z0-9_.\-]{3,40}", username):
        raise HTTPError(400, "اسم المستخدم بالإنجليزي وأرقام فقط")
    if db.q1("SELECT id FROM admins WHERE lower(username)=?", (username,)):
        raise HTTPError(400, "اسم المستخدم مستخدم")
    pw = security.random_password()
    role = choice(b, "role", ["admin", "supervisor"], "admin")
    db.x("INSERT INTO admins(username, name, pass_hash, role, must_change, created_at) VALUES (?,?,?,?,1,?)",
         (username, s(b, "name", max_len=80), security.hash_secret(pw), role, db.now_s()))
    db.audit(actor(req), "admin.create", "admin", username)
    return {"ok": True, "password": pw}


@route("POST", "/api/admin/admins/{aid}/toggle", "admin")
def admins_toggle(req):
    if req.user["role"] != "owner":
        raise HTTPError(403, "للمالك فقط")
    aid = int(req.params["aid"])
    if aid == req.user["id"]:
        raise HTTPError(400, "ما تقدر توقف حسابك")
    if db.get_settings().get("payroll_approver") == aid and db.q1("SELECT active FROM admins WHERE id=?", (aid,))["active"]:
        raise HTTPError(400, "هذا اللي يوافق على المسير. اختر شخص ثاني للموافقة أولًا، وبعدها أوقف حسابه")
    db.x("UPDATE admins SET active = 1 - active WHERE id=?", (aid,))
    security.end_all_sessions("admin", aid)
    db.audit(actor(req), "admin.toggle", "admin", aid)
    return {"ok": True}


@route("POST", "/api/admin/admins/{aid}/reset-password", "admin")
def admins_reset_password(req):
    """A new temporary password for another dashboard user, shown once; he must change it when he signs in."""
    owner_only(req)
    aid = int(req.params["aid"])
    u = db.q1("SELECT * FROM admins WHERE id=?", (aid,))
    if not u:
        raise HTTPError(404, "المستخدم غير موجود")
    if aid == req.user["id"]:
        raise HTTPError(400, "غيّر كلمة مرورك من زر تغيير كلمة مروري")
    pw = security.random_password()
    db.x("UPDATE admins SET pass_hash=?, must_change=1 WHERE id=?", (security.hash_secret(pw), aid))
    security.end_all_sessions("admin", aid)
    db.audit(actor(req), "admin.reset_password", "admin", aid)
    return {"ok": True, "username": u["username"], "password": pw}


# ------------------------------------------------------------- dashboard
def business_today():
    st = db.get_settings()
    return (db.now() - timedelta(hours=int(st["day_boundary_hour"]))).date()


def alerts():
    st = db.get_settings()
    t = db.today()
    out = []
    lim = (t + timedelta(days=int(st["doc_alert_days"]))).isoformat()
    for d_ in db.q("SELECT d.*, e.name_ar FROM documents d JOIN employees e ON e.id=d.employee_id "
                   "WHERE e.status='active' AND d.expiry_date IS NOT NULL AND d.expiry_date <> '' AND d.expiry_date <= ? "
                   "ORDER BY d.expiry_date", (lim,)):
        days = (labor.d(d_["expiry_date"]) - t).days
        out.append({"kind": "document", "level": "danger" if days < 0 else ("warn" if days <= 30 else "info"),
                    "employee_id": d_["employee_id"], "date": d_["expiry_date"], "days": days,
                    "text": f"{DOC_TYPES.get(d_['doc_type'], d_['doc_type'])} — {d_['name_ar']}"})
    clim = (t + timedelta(days=int(st["contract_alert_days"]))).isoformat()
    for e in db.q("SELECT * FROM employees WHERE status='active' AND contract_type='fixed' AND contract_end IS NOT NULL "
                  "AND contract_end <> '' AND contract_end <= ?", (clim,)):
        days = (labor.d(e["contract_end"]) - t).days
        out.append({"kind": "contract", "level": "danger" if days < 0 else "warn", "employee_id": e["id"],
                    "date": e["contract_end"], "days": days, "text": f"نهاية عقد {e['name_ar']}"})
    for e in db.q("SELECT * FROM employees WHERE status='active'"):
        pend = labor.d(e["hire_date"]) + timedelta(days=int(e["probation_days"] or 0))
        days = (pend - t).days
        if 0 <= days <= 14:
            out.append({"kind": "probation", "level": "info", "employee_id": e["id"], "date": pend.isoformat(),
                        "days": days, "text": f"نهاية فترة التجربة — {e['name_ar']}"})
    for dv in db.q("SELECT * FROM devices WHERE status='pending'"):
        out.append({"kind": "device", "level": "warn", "text": f"جهاز بصمة جديد ينتظر الاعتماد ({dv['sn']})", "days": 0})
    for dv in db.q("SELECT * FROM devices WHERE new_ip IS NOT NULL AND new_ip <> ''"):
        n = db.q1("SELECT COUNT(*) n FROM punches WHERE sn=? AND review=1", (dv["sn"],))["n"]
        out.append({"kind": "device", "level": "danger", "days": 0,
                    "text": f"{dv['name']} أرسل {n} بصمة من عنوان إنترنت جديد. راجعها واعتمدها من صفحة جهاز البصمة"})
    unknown = unmapped_pins(30)
    if unknown:
        out.append({"kind": "pins", "level": "warn", "days": 0,
                    "text": f"{len(unknown)} رقم بصمة غير مربوط بموظف: " + "، ".join(u["pin"] for u in unknown[:6])})
    out.sort(key=lambda a: ({"danger": 0, "warn": 1, "info": 2}[a["level"]], a.get("days", 0)))
    return out


def unmapped_pins(days):
    since = (db.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    return db.q("SELECT p.pin, COUNT(*) n, MAX(p.ts) last, MAX(u.name) device_name FROM punches p "
                "LEFT JOIN device_users u ON u.pin=p.pin "
                "WHERE p.deleted=0 AND p.ts >= ? AND p.pin NOT LIKE 'app-%' "
                "AND p.pin NOT IN (SELECT device_pin FROM employees WHERE device_pin IS NOT NULL) "
                "GROUP BY p.pin ORDER BY last DESC", (since,))


_TUNNEL_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


@route("GET", "/api/admin/public-link", "admin")
def public_link(req):
    """The temporary phone link when the system runs on a PC with a Cloudflare quick tunnel."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tunnel.log")
    url = None
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            found = _TUNNEL_URL.findall(fh.read()[-200000:])
        url = found[-1] if found else None
    except OSError:
        pass
    return {"url": url}


@route("GET", "/api/admin/dashboard", "admin")
def dashboard(req):
    bday = business_today()
    emps = db.q("SELECT * FROM employees WHERE status='active' ORDER BY emp_no")
    att = attendance.compute(emps, bday, bday)
    board, counts = [], {"present": 0, "late": 0, "absent": 0, "not_in_yet": 0, "off": 0, "leave": 0, "off_worked": 0}
    for e in emps:
        r = att[e["id"]][0]
        st = r["status"]
        if st in ("present", "in_progress"):
            counts["present"] += 1
        if r["late"]:
            counts["late"] += 1
        if st == "absent":
            counts["absent"] += 1
        if st in ("not_in_yet", "upcoming"):
            counts["not_in_yet"] += 1
        if st in ("off", "holiday"):
            counts["off"] += 1
        if st == "leave":
            counts["leave"] += 1
        if st in ("off_worked", "holiday_worked"):
            counts["off_worked"] += 1
        board.append({"employee_id": e["id"], "name": e["name_ar"], "job_title": e["job_title"], "phone": e.get("phone"),
                      "health_expired": health_expired(e["id"]), **r})
    cstart, cend = payroll.cycle_for(bday)
    pend = {
        "leaves": db.q1("SELECT COUNT(*) n FROM leave_requests WHERE status='pending'")["n"],
        "advances": db.q1("SELECT COUNT(*) n FROM advances WHERE status='pending'")["n"],
        "swaps": db.q1("SELECT COUNT(*) n FROM swap_requests WHERE status='pending_admin'")["n"],
        "corrections": db.q1("SELECT COUNT(*) n FROM attendance_requests WHERE status='pending'")["n"],
    }
    if not is_supervisor(req):
        ap = payroll.approver()
        if ap and ap["id"] == req.user["id"]:
            pend["payroll"] = [{"id": r["id"], "kind": "approve"} for r in db.q("SELECT id FROM payroll_runs WHERE status='submitted'")]
        else:
            pend["payroll"] = [{"id": r["id"], "kind": "returned"} for r in db.q(
                "SELECT id FROM payroll_runs WHERE status='draft' AND return_note IS NOT NULL")]
    st = db.get_settings()
    return {"date": bday.isoformat(), "now": db.now_s(), "board": board, "counts": counts, "pending": pend,
            "alerts": alerts()[:12], "cycle": {"start": cstart.isoformat(), "end": cend.isoformat(),
                                                "pay_date": payroll.pay_date_for(cend, st),
                                                "days_left": (cend - bday).days},
            "employees": len(emps), "shifts": [shift_out(x) for x in attendance.load_shifts(False).values()]}


@route("GET", "/api/admin/dashboard/cycle-estimate", "admin")
def cycle_estimate(req):
    if is_supervisor(req):
        raise HTTPError(403, "صلاحيتك لا تسمح")
    cstart, cend = payroll.cycle_for(business_today())
    lines = payroll.preview(cend)
    return {"net": payroll.r2(sum(x["net"] for x in lines)),
            "gosi_employer": payroll.r2(sum(x["gosi_employer"] for x in lines)),
            "ot_pay": payroll.r2(sum(x["ot_pay"] for x in lines)),
            "absent_days": sum(x["absent_days"] for x in lines),
            "late_minutes": sum(x["late_minutes"] for x in lines)}


# ------------------------------------------------------------- employees
@route("GET", "/api/admin/employees", "admin")
def employees(req):
    status = req.query.get("status", "active")
    rows = db.q("SELECT * FROM employees" + ("" if status == "all" else " WHERE status=?") + " ORDER BY emp_no",
                () if status == "all" else (status,))
    return {"employees": [emp_out(e, req) for e in rows]}


def read_employee(b, existing=None):
    data = {}
    for k in EMP_FIELDS_TEXT:
        if k in b or existing is None:
            data[k] = s(b, k, max_len=500 if k == "notes" else 120)
    if existing is None or "name_ar" in b:
        data["name_ar"] = s(b, "name_ar", True, 120)
    if existing is None or "emp_no" in b:
        data["emp_no"] = s(b, "emp_no", True, 20)
    if data.get("device_pin") and not re.fullmatch(r"[A-Za-z0-9_\-]{1,24}", data["device_pin"]):
        raise HTTPError(400, "رقم البصمة أرقام أو حروف إنجليزية فقط")
    if data.get("iban"):
        data["iban"] = data["iban"].replace(" ", "").upper()
        if not re.fullmatch(r"SA\d{22}", data["iban"]):
            raise HTTPError(400, "الآيبان السعودي يبدأ بـ SA ويتكون من 24 خانة")
    for k in ("basic", "housing", "transport", "other_allowance", "leave_opening"):
        if k in b or existing is None:
            data[k] = num(b, k, lo=-1000 if k == "leave_opening" else 0, hi=1_000_000)
    for k in ("hire_date", "contract_end", "end_date", "leave_opening_date"):
        if k in b or existing is None:
            data[k] = iso(b, k, required=(k == "hire_date"))
    if "probation_days" in b or existing is None:
        data["probation_days"] = int(num(b, "probation_days", default=90, lo=0, hi=365))
    if "gender" in b or existing is None:
        data["gender"] = choice(b, "gender", ["M", "F"], "M")
    if "is_saudi" in b or existing is None:
        data["is_saudi"] = 1 if b.get("is_saudi") in (True, 1, "1", "true") else 0
    if "attendance_exempt" in b or existing is None:
        data["attendance_exempt"] = 1 if b.get("attendance_exempt") in (True, 1, "1", "true") else 0
    if "mobile_punch" in b or existing is None:
        data["mobile_punch"] = 0 if b.get("mobile_punch") in (False, 0, "0", "false") else 1
    if "is_muslim" in b or existing is None:
        data["is_muslim"] = 0 if b.get("is_muslim") in (False, 0, "0", "false") else 1
    if "contract_type" in b or existing is None:
        data["contract_type"] = choice(b, "contract_type", ["fixed", "indefinite"], "fixed")
    if "gosi_system" in b or existing is None:
        default = "new" if data.get("is_saudi") and (data.get("hire_date") or "") >= "2024-07-03" else "legacy"
        data["gosi_system"] = choice(b, "gosi_system", ["legacy", "new", "none"], default) if b.get("gosi_system") else default
    if "status" in b or existing is None:
        data["status"] = choice(b, "status", ["active", "inactive"], "active")
    if "lang" in b or existing is None:
        data["lang"] = choice(b, "lang", ["ar", "en"], "ar")
    if "default_week" in b:
        wk = b.get("default_week") or {}
        shifts = attendance.load_shifts()
        clean = {}
        for k, v in wk.items():
            if str(k) in [str(i) for i in range(7)] and v not in (None, "", 0, "0"):
                if int(v) not in shifts:
                    raise HTTPError(400, "شفت غير موجود في الجدول الأسبوعي")
                clean[str(k)] = int(v)
        data["default_week"] = json.dumps(clean)
    if "end_reason" in data and data["end_reason"] and data["end_reason"] not in labor.END_REASONS:
        raise HTTPError(400, "سبب انتهاء غير معروف")
    merged = dict(existing or {}, **data)
    if existing is None and not data.get("attendance_exempt") and not json.loads(data.get("default_week") or "{}"):
        raise HTTPError(400, "حدد أيام دوام الموظف في الجدول الأسبوعي (يوم واحد على الأقل)")
    if merged.get("status") == "inactive" and not merged.get("end_date"):
        raise HTTPError(400, "حدد تاريخ آخر يوم عمل قبل إنهاء الخدمة")
    if not merged.get("is_saudi") and merged.get("contract_type") == "indefinite":
        raise HTTPError(400, "عقد غير السعودي يكون محدد المدة (المادة 37)")
    return data


SALARY_KEYS = ("basic", "housing", "transport", "other_allowance")


def record_salary(eid, data, effective, who):
    db.x("INSERT INTO salary_history(employee_id, effective_date, basic, housing, transport, other_allowance, created_by, created_at) "
         "VALUES (?,?,?,?,?,?,?,?)", (eid, effective, *(float(data[k] or 0) for k in SALARY_KEYS), who, db.now_s()))


def _unique_check(data, eid=None):
    if data.get("emp_no") and db.q1("SELECT id FROM employees WHERE emp_no=? AND id<>?", (data["emp_no"], eid or 0)):
        raise HTTPError(400, "رقم الموظف مستخدم لموظف آخر")
    if data.get("device_pin") and db.q1("SELECT id FROM employees WHERE device_pin=? AND id<>?", (data["device_pin"], eid or 0)):
        raise HTTPError(400, "رقم البصمة مربوط بموظف آخر")


@route("POST", "/api/admin/employees", "admin")
def employee_create(req):
    data = read_employee(req.json())
    _unique_check(data)
    pin = security.random_pin()
    data.update(pin_hash=security.hash_secret(pin), must_change_pin=1, created_at=db.now_s(), updated_at=db.now_s())
    data.setdefault("default_week", "{}")
    cols = ",".join(data.keys())
    eid = db.x(f"INSERT INTO employees({cols}) VALUES ({','.join('?' * len(data))})", tuple(data.values()))
    record_salary(eid, data, data["hire_date"], actor(req))
    db.audit(actor(req), "employee.create", "employee", eid, {"emp_no": data["emp_no"]})
    devices = db.q("SELECT id, name FROM devices WHERE status='approved'")
    return {"ok": True, "id": eid, "pin": pin, "devices": devices}


@route("GET", "/api/admin/employees/{eid}", "admin")
def employee_get(req):
    e = get_emp(int(req.params["eid"]))
    out = emp_out(e, req)
    out["leave"] = leave_balance(e)
    out["health_expired"] = health_expired(e["id"])
    if is_supervisor(req):
        out["documents"], out["advances"], out["leaves"], out["adjustments"] = [], [], [], []
        return out
    out["salary_history"] = db.q("SELECT effective_date, basic, housing, transport, other_allowance FROM salary_history "
                                 "WHERE employee_id=? ORDER BY effective_date DESC, id DESC LIMIT 12", (e["id"],))
    out["documents"] = db.q("SELECT * FROM documents WHERE employee_id=? ORDER BY expiry_date", (e["id"],))
    out["advances"] = advances_for(e["id"])
    out["leaves"] = db.q("SELECT * FROM leave_requests WHERE employee_id=? ORDER BY start_date DESC LIMIT 30", (e["id"],))
    out["adjustments"] = db.q("SELECT * FROM leave_adjustments WHERE employee_id=? ORDER BY id DESC", (e["id"],))
    return out


@route("PUT", "/api/admin/employees/{eid}", "admin")
def employee_update(req):
    eid = int(req.params["eid"])
    e = get_emp(eid)
    b = req.json()
    data = read_employee(b, existing=e)
    _unique_check(data, eid)
    if not data:
        return {"ok": True}
    data["updated_at"] = db.now_s()
    db.x(f"UPDATE employees SET {','.join(k + '=?' for k in data)} WHERE id=?", (*data.values(), eid))
    if any(k in data and float(data[k] or 0) != float(e[k] or 0) for k in SALARY_KEYS):
        # A raise applies from its effective date; earlier cycles keep the old salary when recomputed.
        effective = iso(b, "salary_effective") or db.today().isoformat()
        record_salary(eid, dict(e, **data), effective, actor(req))
    changed = {k: v for k, v in data.items() if k != "updated_at" and str(e.get(k)) != str(v)}
    db.audit(actor(req), "employee.update", "employee", eid, changed)
    return {"ok": True}


@route("POST", "/api/admin/employees/{eid}/reset-pin", "admin")
def employee_reset_pin(req):
    eid = int(req.params["eid"])
    get_emp(eid)
    pin = security.random_pin()
    db.x("UPDATE employees SET pin_hash=?, must_change_pin=1 WHERE id=?", (security.hash_secret(pin), eid))
    security.end_all_sessions("employee", eid)
    db.audit(actor(req), "employee.reset_pin", "employee", eid)
    return {"ok": True, "pin": pin}


@route("GET", "/api/admin/employees/{eid}/eos", "admin")
def employee_eos(req):
    e = get_emp(int(req.params["eid"]))
    st = db.get_settings()
    end = iso(req.query, "end_date") or db.today().isoformat()
    reason = req.query.get("reason") or "contract_end"
    if reason not in labor.END_REASONS:
        raise HTTPError(400, "سبب غير معروف")
    wage = sum(payroll.salary_for(e, end).values())  # last actual wage (Art. 2 and 84)
    award = labor.eos_award(wage, e["hire_date"], end, reason, unpaid_leave_days(e["id"], end))
    bal = leave_balance(e, end)
    daily = wage / float(st["day_divisor"])
    award.update(wage=round(wage, 2), leave_balance=bal["balance"], leave_compensation=round(max(bal["balance"], 0) * daily, 2),
                 notice_employee=labor.notice_days(e["contract_type"], "employee"),
                 notice_employer=labor.notice_days(e["contract_type"], "employer"), end_date=end,
                 reason=reason, reason_ar=labor.END_REASONS[reason]["ar"])
    award["total"] = round(award["award"] + award["leave_compensation"], 2)
    return award


def unpaid_leave_days(eid, until):
    total = 0
    for lv in db.q("SELECT start_date, end_date FROM leave_requests WHERE employee_id=? AND status='approved' "
                   "AND leave_type IN ('unpaid','emergency') AND start_date <= ?", (eid, str(until))):
        total += (min(labor.d(lv["end_date"]), labor.d(until)) - labor.d(lv["start_date"])).days + 1
    return total


def annual_leave_days(e, start, end):
    """Days an annual leave uses: calendar days or working days (per settings); official holidays never count."""
    holidays = {r["date"] for r in db.q("SELECT date FROM holidays")}
    if db.get_settings().get("annual_leave_basis") == "working":
        wk = attendance.week_of(e)
        return sum(1 for day in labor.daterange(start, end) if day.isoformat() not in holidays and (not wk or str(day.weekday()) in wk))
    return labor.annual_days_in_range(start, end, holidays)


def leave_balance(e, as_of=None):
    as_of = labor.d(as_of or db.today())
    if e.get("end_date") and labor.d(e["end_date"]) < as_of:
        as_of = labor.d(e["end_date"])  # no accrual after the last working day
    since = max(labor.d(e["hire_date"]), labor.d(e.get("leave_opening_date") or e["hire_date"]))
    accrued = labor.annual_accrued(e["hire_date"], as_of, e["leave_opening"] or 0, since.isoformat())
    taken = 0
    for lv in db.q("SELECT * FROM leave_requests WHERE employee_id=? AND leave_type='annual' AND status='approved' "
                   "AND end_date >= ? AND start_date <= ?", (e["id"], since.isoformat(), as_of.isoformat())):
        start = max(labor.d(lv["start_date"]), since)
        taken += annual_leave_days(e, start, min(labor.d(lv["end_date"]), as_of))
    adj = db.q1("SELECT COALESCE(SUM(days),0) s FROM leave_adjustments WHERE employee_id=?", (e["id"],))["s"]
    pending = db.q1("SELECT COALESCE(SUM(days),0) s FROM leave_requests WHERE employee_id=? AND leave_type='annual' "
                    "AND status='pending'", (e["id"],))["s"]
    upcoming = 0
    for lv in db.q("SELECT * FROM leave_requests WHERE employee_id=? AND leave_type='annual' AND status='approved' "
                   "AND end_date > ?", (e["id"], as_of.isoformat())):
        upcoming += annual_leave_days(e, max(labor.d(lv["start_date"]), as_of + timedelta(days=1)), labor.d(lv["end_date"]))
    years = labor.service_years(e["hire_date"], as_of)
    return {"accrued": round(accrued, 2), "taken": taken, "adjustments": adj, "pending": pending, "upcoming": upcoming,
            "balance": round(accrued - taken + adj, 2), "entitlement": 30 if years >= 5 else 21,
            "service_years": round(years, 2)}


# ------------------------------------------------------- final settlement
def settlement(e, end, reason, notice_pay=0.0):
    """Final settlement: salary up to the last day + end-of-service award + unused leave − the whole outstanding advance."""
    st = db.get_settings()
    end_d = labor.d(end)
    cstart, cend = payroll.cycle_for(end_d, st["cycle_start_day"])
    emp = dict(e, end_date=end_d.isoformat())
    run = db.q1("SELECT * FROM payroll_runs WHERE cycle_end=? AND status IN ('approved','published')", (cend.isoformat(),))
    att = attendance.compute([emp], cstart - timedelta(days=6), cend)[emp["id"]]
    line = payroll.compute_line(emp, cstart, cend, att[6:], st, prior_days=att[:6], final=True,
                                run_id=run["id"] if run else None)
    wage = sum(payroll.salary_for(e, end_d).values())
    award = labor.eos_award(wage, e["hire_date"], end_d, reason, unpaid_leave_days(e["id"], end_d))
    bal = leave_balance(emp, end_d)
    leave_comp = labor.round2(max(bal["balance"], 0) * wage / float(st["day_divisor"]))
    salary_part = 0.0 if run else line["net"]
    total = labor.round2(salary_part + award["award"] + leave_comp + float(notice_pay or 0))
    days = 7 if reason in ("employer_termination", "contract_end", "art81", "probation") else 14
    return {"end_date": end_d.isoformat(), "reason": reason, "reason_ar": labor.END_REASONS[reason]["ar"],
            "cycle": {"start": cstart.isoformat(), "end": cend.isoformat(), "already_paid": bool(run)},
            "salary": line, "salary_part": salary_part, "eos": award, "wage": labor.round2(wage),
            "leave_balance": bal["balance"], "leave_compensation": leave_comp, "notice_pay": labor.round2(float(notice_pay or 0)),
            "total": total, "pay_by": (end_d + timedelta(days=days)).isoformat(), "pay_by_days": days,
            "employee": {"name_ar": e["name_ar"], "name_en": e.get("name_en"), "emp_no": e["emp_no"], "id_number": e.get("id_number"),
                         "nationality": e.get("nationality"), "job_title": e.get("job_title"), "hire_date": e["hire_date"]},
            "company_ar": st["company_name_ar"], "company_en": st["company_name_en"]}


@route("GET", "/api/admin/employees/{eid}/settlement", "admin")
def employee_settlement(req):
    e = get_emp(int(req.params["eid"]))
    reason = req.query.get("reason") or e.get("end_reason") or "contract_end"
    if reason not in labor.END_REASONS:
        raise HTTPError(400, "سبب غير معروف")
    end = iso(req.query, "end_date") or e.get("end_date") or db.today().isoformat()
    return settlement(e, end, reason, num(req.query, "notice_pay", default=0, lo=0, hi=1_000_000))


def salary_certificate(e):
    st = db.get_settings()
    sal = payroll.salary_for(e, db.today())
    return {"date": db.today().isoformat(), "company_ar": st["company_name_ar"], "company_en": st["company_name_en"],
            "name_ar": e["name_ar"], "name_en": e.get("name_en"), "nationality": e.get("nationality"),
            "id_number": e.get("id_number"), "job_title": e.get("job_title"), "hire_date": e["hire_date"],
            "basic": sal["basic"], "housing": sal["housing"], "transport": sal["transport"], "other_allowance": sal["other_allowance"],
            "gross": labor.round2(sum(sal.values())), "still_employed": e["status"] == "active"}


@route("GET", "/api/admin/employees/{eid}/certificate", "admin")
def employee_certificate(req):
    return salary_certificate(get_emp(int(req.params["eid"])))


# ---------------------------------------------------------------- shifts
def shift_out(x):
    x = dict(x)
    x["day_overrides"] = x.pop("day_overrides_obj", None) or json.loads(x.get("day_overrides") or "{}")
    total, net = labor.shift_hours({**x, "day_overrides_obj": {}})
    x["hours"], x["net_hours"] = round(total, 2), round(net, 2)
    return x


@route("GET", "/api/admin/shifts", "admin")
def shifts_list(req):
    return {"shifts": [shift_out(x) for x in attendance.load_shifts().values()],
            "holidays": db.q("SELECT * FROM holidays ORDER BY date")}


def read_shift(b):
    ov = {}
    for k, v in obj(b, "day_overrides").items():
        if str(k) in [str(i) for i in range(7)] and isinstance(v, dict):
            o = {}
            if v.get("start_time"):
                o["start_time"] = hhmm(v["start_time"], "start_time")
            if v.get("end_time"):
                o["end_time"] = hhmm(v["end_time"], "end_time")
            if o:
                ov[str(k)] = o
    r = obj(b, "ramadan")
    if isinstance(r, dict) and r.get("start_time") and r.get("end_time"):
        ov["ramadan"] = {"start_time": hhmm(r["start_time"], "ramadan_start"), "end_time": hhmm(r["end_time"], "ramadan_end")}
    color = s(b, "color", max_len=9) or "#8E8E93"
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        color = "#8E8E93"
    return {"name": s(b, "name", True, 40), "name_en": s(b, "name_en", max_len=40),
            "start_time": hhmm(b.get("start_time"), "start_time"), "end_time": hhmm(b.get("end_time"), "end_time"),
            "break_minutes": int(num(b, "break_minutes", lo=0, hi=240)), "day_overrides": json.dumps(ov), "color": color,
            "active": 0 if b.get("active") in (False, 0, "0") else 1}


@route("POST", "/api/admin/shifts", "admin")
def shift_create(req):
    d_ = read_shift(req.json())
    sid = db.x(f"INSERT INTO shifts({','.join(d_)}) VALUES ({','.join('?' * len(d_))})", tuple(d_.values()))
    db.audit(actor(req), "shift.create", "shift", sid, d_)
    return {"ok": True, "id": sid}


@route("PUT", "/api/admin/shifts/{sid}", "admin")
def shift_update(req):
    sid = int(req.params["sid"])
    d_ = read_shift(req.json())
    db.x(f"UPDATE shifts SET {','.join(k + '=?' for k in d_)} WHERE id=?", (*d_.values(), sid))
    db.audit(actor(req), "shift.update", "shift", sid, d_)
    return {"ok": True}


@route("POST", "/api/admin/holidays", "admin")
def holiday_add(req):
    b = req.json()
    start = iso(b, "date", True)
    end = iso(b, "end_date") or start
    name = s(b, "name", True, 80)
    for day in labor.daterange(start, end):
        db.x("INSERT OR REPLACE INTO holidays(date, name) VALUES (?,?)", (day.isoformat(), name))
    db.audit(actor(req), "holiday.add", "holiday", start, {"end": end, "name": name})
    return {"ok": True}


@route("DELETE", "/api/admin/holidays/{hid}", "admin")
def holiday_delete(req):
    db.x("DELETE FROM holidays WHERE id=?", (int(req.params["hid"]),))
    db.audit(actor(req), "holiday.delete", "holiday", req.params["hid"])
    return {"ok": True}


# ---------------------------------------------------------------- roster
@route("GET", "/api/admin/roster", "admin")
def roster(req):
    start = labor.d(iso(req.query, "start") or business_today().isoformat())
    days = int(num(req.query, "days", default=7, lo=1, hi=31))
    end = start + timedelta(days=days - 1)
    emps = db.q("SELECT * FROM employees WHERE status='active' ORDER BY emp_no")
    ctx = attendance.Context(start, end, emps)
    grid = []
    for e in emps:
        row = {"employee_id": e["id"], "name": e["name_ar"], "cells": [], "hours": 0.0, "health_expired": health_expired(e["id"])}
        for day in labor.daterange(start, end):
            sh, src, cover = ctx.scheduled(e, day)
            lv = ctx.leaves.get((e["id"], day.isoformat()))
            cell = {"date": day.isoformat(), "shift_id": sh["id"] if sh else None, "source": src, "cover": cover,
                    "leave": lv["leave_type"] if lv else None, "holiday": ctx.holidays.get(day.isoformat())}
            if sh and not lv:
                st, en = attendance.shift_times(sh, day, ctx.settings)
                cell["start"], cell["end"] = st, en
                row["hours"] += labor.shift_hours(sh, day.weekday())[1]
            row["cells"].append(cell)
        row["hours"] = round(row["hours"], 2)
        grid.append(row)
    return {"start": start.isoformat(), "end": end.isoformat(), "rows": grid,
            "shifts": [shift_out(x) for x in attendance.load_shifts(False).values()]}


@route("POST", "/api/admin/roster", "admin")
def roster_set(req):
    b = req.json()
    eid = int(num(b, "employee_id", True))
    get_emp(eid)
    dates = b.get("dates") or [b.get("date")]
    if not isinstance(dates, list) or len(dates) > 93:
        raise HTTPError(400, "أقصى مدة 93 يوم")
    sid = b.get("shift_id")
    mode = b.get("mode", "set")  # set | default
    cover = 1 if b.get("is_cover") and sid not in (None, "", 0) else 0
    for dd in dates:
        dd = iso(dd, "date", True)
        if mode == "default":
            db.x("DELETE FROM roster WHERE employee_id=? AND date=?", (eid, dd))
        else:
            if sid not in (None, "", 0) and int(sid) not in attendance.load_shifts():
                raise HTTPError(400, "شفت غير موجود")
            db.x("INSERT INTO roster(employee_id, date, shift_id, note, is_cover) VALUES (?,?,?,?,?) "
                 "ON CONFLICT(employee_id, date) DO UPDATE SET shift_id=excluded.shift_id, note=excluded.note, is_cover=excluded.is_cover",
                 (eid, dd, int(sid) if sid not in (None, "", 0) else None, s(b, "note", max_len=120), cover))
    db.audit(actor(req), "roster.set", "employee", eid, {"dates": dates, "shift_id": sid, "mode": mode, "cover": cover})
    return {"ok": True}


# ------------------------------------------------------------ attendance
@route("GET", "/api/admin/attendance", "admin")
def attendance_range(req):
    start = iso(req.query, "start", True)
    end = iso(req.query, "end", True)
    if (labor.d(end) - labor.d(start)).days > 62:
        raise HTTPError(400, "أقصى مدة 62 يوم")
    eid = req.query.get("employee_id")
    emps = [get_emp(int(eid))] if eid else db.q("SELECT * FROM employees WHERE status='active' ORDER BY emp_no")
    att = attendance.compute(emps, start, end)
    return {"start": start, "end": end, "employees": [
        {"employee_id": e["id"], "name": e["name_ar"], "emp_no": e["emp_no"], "device_pin": e["device_pin"],
         "days": att[e["id"]], "summary": attendance.summarize(att[e["id"]])} for e in emps]}


@route("POST", "/api/admin/punches", "admin")
def punch_add(req):
    b = req.json()
    e = get_emp(int(num(b, "employee_id", True)))
    pin = attendance.manual_pin(e)
    ts = s(b, "ts", True, 19).replace("T", " ")
    if len(ts) == 16:
        ts += ":00"
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", ts):
        raise HTTPError(400, "وقت البصمة غير صالح")
    note = s(b, "note", True, 200)
    existing = db.q1("SELECT id, deleted FROM punches WHERE pin=? AND ts=?", (pin, ts))
    if existing:
        db.x("UPDATE punches SET deleted=0, note=? WHERE id=?", (note, existing["id"]))
        pid = existing["id"]
    else:
        pid = db.x("INSERT INTO punches(pin, ts, source, note, created_by, created_at) VALUES (?,?,?,?,?,?)",
                   (pin, ts, "manual", note, actor(req), db.now_s()))
    db.audit(actor(req), "punch.add", "punch", pid, {"employee_id": e["id"], "ts": ts, "note": note})
    bday = (attendance.datetime.strptime(ts, attendance.FMT) - timedelta(hours=int(db.get_settings()["day_boundary_hour"]))).date()
    return {"ok": True, "id": pid, "retro": payroll.retro_check(e["id"], bday, actor(req))}


@route("POST", "/api/admin/punches/delete", "admin")
def punch_delete(req):
    b = req.json()
    e = get_emp(int(num(b, "employee_id", True)))
    ts = s(b, "ts", True, 19)
    note = s(b, "note", True, 200)
    pins = attendance.punch_pins(e)
    p = db.q1(f"SELECT * FROM punches WHERE pin IN ({','.join('?' * len(pins))}) AND ts=? AND deleted=0", (*pins, ts))
    if not p:
        raise HTTPError(404, "البصمة غير موجودة")
    db.x("UPDATE punches SET deleted=1, note=? WHERE id=?", (note, p["id"]))
    db.audit(actor(req), "punch.delete", "punch", p["id"], {"employee_id": e["id"], "ts": ts, "note": note})
    bday = (attendance.datetime.strptime(ts, attendance.FMT) - timedelta(hours=int(db.get_settings()["day_boundary_hour"]))).date()
    return {"ok": True, "retro": payroll.retro_check(e["id"], bday, actor(req))}


@route("POST", "/api/admin/attendance/override", "admin")
def attendance_override(req):
    b = req.json()
    e = get_emp(int(num(b, "employee_id", True)))
    day = iso(b, "date", True)
    if b.get("status") in (None, "", "clear"):
        db.x("DELETE FROM attendance_overrides WHERE employee_id=? AND date=?", (e["id"], day))
    else:
        status = choice(b, "status", ["excused", "confirmed"])
        db.x("INSERT INTO attendance_overrides(employee_id, date, status, note, created_by, created_at) VALUES (?,?,?,?,?,?) "
             "ON CONFLICT(employee_id, date) DO UPDATE SET status=excluded.status, note=excluded.note",
             (e["id"], day, status, s(b, "note", status == "excused", 200), actor(req), db.now_s()))
    db.audit(actor(req), "attendance.override", "employee", e["id"], {"date": day, "status": b.get("status")})
    return {"ok": True, "retro": payroll.retro_check(e["id"], day, actor(req))}


@route("PUT", "/api/admin/attendance/overtime", "admin")
def attendance_overtime(req):
    """One day's overtime, set by hand from the attendance page. `minutes` empty goes back to the system's figure."""
    b = req.json()
    e = get_emp(int(num(b, "employee_id", True)))
    day = iso(b, "date", True)
    minutes = None if b.get("minutes") in (None, "") else int(round(num(b, "minutes", True, lo=0, hi=1440)))
    with db.tx():
        payroll.set_ot(e["id"], day, minutes, s(b, "note", max_len=200), actor(req))
    db.audit(actor(req), "attendance.overtime", "employee", e["id"], {"date": day, "minutes": minutes, "note": s(b, "note", max_len=200)})
    cend = payroll.cycle_for(day)[1].isoformat()
    return {"ok": True, "retro": payroll.retro_check(e["id"], day, actor(req)),
            "total_fixed": "ot" in payroll.overrides_for(e["id"], cend)}


@route("GET", "/api/admin/review", "admin")
def review(req):
    """What needs fixing from the last few days: missing punches and unexplained absences."""
    end = business_today() - timedelta(days=1)
    start = end - timedelta(days=int(num(req.query, "days", default=3, lo=1, hi=14)) - 1)
    emps = db.q("SELECT * FROM employees WHERE status='active' ORDER BY emp_no")
    att = attendance.compute(emps, start, end)
    items = []
    for e in emps:
        for r in att[e["id"]]:
            kind = None
            if "missing_punch" in r["flags"]:
                kind = "missing_out" if r["in"] and not r["out"] else ("missing_in" if r["out"] and not r["in"] else "missing")
            elif r["status"] == "absent" and "confirmed" not in r["flags"]:
                kind = "absent"
            if kind:
                items.append({"employee_id": e["id"], "name": e["name_ar"], "phone": e.get("phone"), "kind": kind, **r})
    pending = db.q1("SELECT COUNT(*) n FROM attendance_requests WHERE status='pending'")["n"]
    return {"start": start.isoformat(), "end": end.isoformat(), "items": items, "pending_requests": pending}


# ------------------------------------------------------- attendance corrections requested by staff
@route("GET", "/api/admin/attendance-requests", "admin")
def attendance_requests(req):
    status = req.query.get("status", "pending")
    rows = db.q("SELECT r.*, e.name_ar, e.emp_no, e.phone FROM attendance_requests r JOIN employees e ON e.id=r.employee_id "
                + ("" if status == "all" else "WHERE r.status=? ") + "ORDER BY r.created_at DESC LIMIT 200",
                () if status == "all" else (status,))
    return {"requests": with_deciders(rows)}


def correction_ts(day, hhmm_, boundary):
    """A time on a working day; times before the day boundary (e.g. 01:30) belong to the next calendar date."""
    t = attendance.datetime.strptime(hhmm_, "%H:%M").time()
    d0 = labor.d(day)
    if t.hour < boundary:
        d0 = d0 + timedelta(days=1)
    return attendance.datetime.combine(d0, t).strftime(attendance.FMT)


@route("POST", "/api/admin/attendance-requests/{rid}/decide", "admin")
def attendance_request_decide(req):
    b = req.json()
    r = db.q1("SELECT * FROM attendance_requests WHERE id=?", (int(req.params["rid"]),))
    if not r or r["status"] != "pending":
        raise HTTPError(400, "الطلب مو معلّق")
    decision = choice(b, "decision", ["approved", "rejected"])
    e = get_emp(r["employee_id"])
    if decision == "approved":
        if r["kind"] in ("missing_in", "missing_out"):
            t = s(b, "time", max_len=5) or r["time"]
            ts = correction_ts(r["date"], hhmm(t, "time"), int(db.get_settings()["day_boundary_hour"]))
            db.x("INSERT INTO punches(pin, ts, source, note, created_by, created_at) VALUES (?,?,?,?,?,?) "
                 "ON CONFLICT(pin, ts) DO UPDATE SET deleted=0", (attendance.manual_pin(e), ts, "manual",
                                                                  f"طلب تصحيح #{r['id']}: {r['note'] or ''}"[:200], actor(req), db.now_s()))
        else:
            db.x("INSERT INTO attendance_overrides(employee_id, date, status, note, created_by, created_at) VALUES (?,?,?,?,?,?) "
                 "ON CONFLICT(employee_id, date) DO UPDATE SET status=excluded.status, note=excluded.note",
                 (e["id"], r["date"], "excused", (r["note"] or "عذر مقبول")[:200], actor(req), db.now_s()))
    db.x("UPDATE attendance_requests SET status=?, admin_note=?, decided_by=?, decided_at=? WHERE id=?",
         (decision, s(b, "note", max_len=300), actor(req), db.now_s(), r["id"]))
    db.audit(actor(req), f"attendance_request.{decision}", "attendance_request", r["id"])
    retro = payroll.retro_check(e["id"], r["date"], actor(req)) if decision == "approved" else None
    return {"ok": True, "retro": retro}


@route("GET", "/api/admin/attendance-requests/{rid}/file", "admin")
def attendance_request_file(req):
    r = db.q1("SELECT * FROM attendance_requests WHERE id=?", (int(req.params["rid"]),))
    if not r:
        raise HTTPError(404, "غير موجود")
    db.audit(actor(req), "file.view", "attendance_request", r["id"])
    return file_response(r["attachment"], r["attachment_orig"])


@route("POST", "/api/admin/import/punches", "admin")
def import_punches(req):
    b = req.json()
    f = obj(b, "file")
    try:
        raw = base64.b64decode(f.get("data") or "")
    except ValueError:
        raise HTTPError(400, "الملف غير صالح") from None
    if not raw or len(raw) > 10 * 1024 * 1024:
        raise HTTPError(400, "الملف فاضي أو أكبر من 10 ميجا")
    try:
        rows, bad = importers.parse_file(f.get("name"), raw, b.get("date_order", "dmy"))
    except Exception as ex:  # malformed files
        raise HTTPError(400, f"ما قدرت أقرأ الملف: {ex.__class__.__name__}") from None
    if not rows:
        raise HTTPError(400, "ما لقيت بصمات في الملف. تأكد إنه ملف حضور من الجهاز أو من برنامج ZKTime")
    pins = sorted({r["pin"] for r in rows})
    known = {r["device_pin"] for r in db.q("SELECT device_pin FROM employees WHERE device_pin IS NOT NULL")}
    info = {"rows": len(rows), "skipped": bad, "from": min(r["ts"] for r in rows), "to": max(r["ts"] for r in rows),
            "pins": pins, "unknown_pins": [p for p in pins if p not in known], "sample": rows[:8]}
    if b.get("preview", True):
        return info
    added = adms.ingest_punches(rows, "import", actor=actor(req))
    db.audit(actor(req), "punch.import", "file", f.get("name"), {"rows": len(rows), "added": added})
    info["added"] = added
    return info


# --------------------------------------------------------------- devices
@route("GET", "/api/admin/devices", "admin")
def devices(req):
    devs = db.q("SELECT * FROM devices ORDER BY id")
    for d_ in devs:
        d_["info"] = json.loads(d_["info"] or "{}")
        d_["punches"] = db.q1("SELECT COUNT(*) n, MAX(ts) last FROM punches WHERE sn=?", (d_["sn"],))
        d_["commands"] = db.q("SELECT * FROM device_commands WHERE sn=? ORDER BY id DESC LIMIT 8", (d_["sn"],))
    st = db.get_settings()
    host = req.headers.get("X-Forwarded-Host") or req.headers.get("Host") or ""
    for d_ in devs:
        d_["review_count"] = db.q1("SELECT COUNT(*) n FROM punches WHERE sn=? AND review=1", (d_["sn"],))["n"]
    return {"devices": devs, "unmapped": unmapped_pins(60), "bridge_token": st["bridge_token"] if req.user["role"] == "owner" else None,
            "host": host.split(":")[0], "adms_port": int(os.environ.get("MALFA_ADMS_PORT", "8081")),
            "last_import": db.q1("SELECT MAX(created_at) t FROM punches WHERE source='import'")["t"],
            "last_bridge": db.q1("SELECT MAX(created_at) t FROM punches WHERE source='bridge'")["t"],
            "device_users": db.q("SELECT * FROM device_users ORDER BY CAST(pin AS INTEGER)")}


@route("PUT", "/api/admin/devices/{did}", "admin")
def device_update(req):
    b = req.json()
    did = int(req.params["did"])
    dev = db.q1("SELECT * FROM devices WHERE id=?", (did,))
    if not dev:
        raise HTTPError(404, "الجهاز غير موجود")
    status = choice(b, "status", ["pending", "approved", "blocked"], dev["status"])
    db.x("UPDATE devices SET name=?, status=? WHERE id=?", (s(b, "name", max_len=60) or dev["name"], status, did))
    if status == "approved" and dev["status"] != "approved":
        db.x("UPDATE devices SET approved_ip=? WHERE id=?", (dev["last_ip"], did))
        adms.queue_command(dev["sn"], "resend_all")  # records sent while it waited for approval come again
    db.audit(actor(req), "device.update", "device", dev["sn"], {"status": status})
    return {"ok": True}


@route("POST", "/api/admin/devices/{did}/ip", "admin")
def device_ip(req):
    """A known device sent punches from a new internet address: accept the address, or reject those punches."""
    b = req.json()
    dev = db.q1("SELECT * FROM devices WHERE id=?", (int(req.params["did"]),))
    if not dev or not dev["new_ip"]:
        raise HTTPError(400, "ما فيه عنوان جديد")
    if choice(b, "decision", ["accept", "reject"]) == "accept":
        db.x("UPDATE punches SET review=0 WHERE sn=? AND review=1", (dev["sn"],))
        db.x("UPDATE devices SET approved_ip=new_ip, new_ip=NULL WHERE id=?", (dev["id"],))
    else:
        db.x("DELETE FROM punches WHERE sn=? AND review=1", (dev["sn"],))
        db.x("UPDATE devices SET new_ip=NULL WHERE id=?", (dev["id"],))
    db.audit(actor(req), "device.ip_" + b["decision"], "device", dev["sn"], {"ip": dev["new_ip"]})
    return {"ok": True}


@route("POST", "/api/admin/devices/{did}/command", "admin")
def device_command(req):
    b = req.json()
    dev = db.q1("SELECT * FROM devices WHERE id=?", (int(req.params["did"]),))
    if not dev or dev["status"] != "approved":
        raise HTTPError(400, "اعتمد الجهاز أولًا")
    emp = get_emp(int(b["employee_id"])) if b.get("employee_id") else None
    try:
        cid = adms.queue_command(dev["sn"], b.get("action"), emp)
    except ValueError as ex:
        raise HTTPError(400, str(ex)) from None
    db.audit(actor(req), "device.command", "device", dev["sn"], {"action": b.get("action")})
    return {"ok": True, "id": cid}


@route("POST", "/api/admin/bridge-token/rotate", "admin")
def bridge_rotate(req):
    owner_only(req)
    tok = secrets.token_urlsafe(32)
    db.set_setting("bridge_token", tok)
    db.audit(actor(req), "bridge.rotate")
    return {"ok": True, "bridge_token": tok}


# ---------------------------------------------------------------- leaves
def leave_days(ltype, start, end, e=None):
    if ltype == "annual":
        if e is not None:
            return annual_leave_days(e, labor.d(start), labor.d(end))
        holidays = {r["date"] for r in db.q("SELECT date FROM holidays")}
        return labor.annual_days_in_range(start, end, holidays)
    return (labor.d(end) - labor.d(start)).days + 1


def validate_leave(e, ltype, start, end, exclude_id=None):
    if ltype not in labor.LEAVE_TYPES:
        raise HTTPError(400, "نوع الإجازة غير معروف | Unknown leave type")
    if labor.d(end) < labor.d(start):
        raise HTTPError(400, "تاريخ النهاية قبل البداية | The end date is before the start date")
    if (labor.d(end) - labor.d(start)).days > 180:
        raise HTTPError(400, "المدة طويلة جدًا | The period is too long")
    lt = labor.LEAVE_TYPES[ltype]
    days = leave_days(ltype, start, end, e)
    notes = []
    if lt.get("gender") and lt["gender"] != e["gender"]:
        raise HTTPError(400, "نوع الإجازة لا يناسب الموظف | This leave type does not apply")
    if lt.get("max_days") and days > lt["max_days"]:
        notes.append(f"المدة أطول من المقرر نظامًا ({lt['max_days']} يوم، المادة {lt['article']})")
    if ltype == "hajj" and labor.service_years(e["hire_date"], start) < 2:
        notes.append("إجازة الحج تُستحق بعد سنتين متصلتين من الخدمة (المادة 114)")
    if ltype == "annual":
        bal = leave_balance(e, end)
        if days > bal["balance"] - (bal["pending"] if exclude_id is None else 0):
            notes.append(f"رصيد الإجازة السنوية {bal['balance']} يوم فقط")
    overlap = db.q1("SELECT id FROM leave_requests WHERE employee_id=? AND status IN ('pending','approved') "
                    "AND start_date <= ? AND end_date >= ? AND id<>?", (e["id"], end, start, exclude_id or 0))
    if overlap:
        raise HTTPError(400, "فيه إجازة ثانية في نفس الفترة | You already have leave in this period")
    return days, notes


def leave_retro(lv, who):
    """Leave changes inside closed payroll cycles become adjustments in the next open payroll."""
    seen, out = set(), []
    for day in labor.daterange(lv["start_date"], lv["end_date"]):
        run = payroll.closed_run_for(day)
        if run and run["id"] not in seen:
            seen.add(run["id"])
            r = payroll.retro_check(lv["employee_id"], day, who)
            if r:
                out.append(r)
    return out


@route("GET", "/api/admin/leaves", "admin")
def leaves(req):
    status = req.query.get("status", "pending")
    rows = db.q("SELECT l.*, e.name_ar, e.emp_no FROM leave_requests l JOIN employees e ON e.id=l.employee_id "
                + ("" if status == "all" else "WHERE l.status=? ") + "ORDER BY l.created_at DESC LIMIT 300",
                () if status == "all" else (status,))
    for r in rows:
        r["type_ar"] = labor.LEAVE_TYPES.get(r["leave_type"], {}).get("ar", r["leave_type"])
        if r["leave_type"] == "annual":
            r["balance"] = leave_balance(get_emp(r["employee_id"]))["balance"]
    return {"leaves": with_deciders(rows), "types": labor.LEAVE_TYPES}


@route("POST", "/api/admin/leaves", "admin")
def leave_create(req):
    b = req.json()
    e = get_emp(int(num(b, "employee_id", True)))
    ltype, start, end = s(b, "leave_type", True, 30), iso(b, "start_date", True), iso(b, "end_date", True)
    days, notes = validate_leave(e, ltype, start, end)
    stored, orig = save_upload(b.get("file"))
    lid = db.x("INSERT INTO leave_requests(employee_id, leave_type, start_date, end_date, days, reason, attachment, "
               "attachment_orig, status, decided_by, decided_at, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (e["id"], ltype, start, end, days, s(b, "reason", max_len=500), stored, orig, "approved", actor(req),
                db.now_s(), actor(req), db.now_s()))
    db.audit(actor(req), "leave.create", "leave", lid, {"employee_id": e["id"], "type": ltype, "start": start, "end": end})
    retro = leave_retro({"employee_id": e["id"], "start_date": start, "end_date": end}, actor(req))
    return {"ok": True, "id": lid, "notes": notes, "retro": retro}


@route("POST", "/api/admin/leaves/{lid}/decide", "admin")
def leave_decide(req):
    b = req.json()
    lv = db.q1("SELECT * FROM leave_requests WHERE id=?", (int(req.params["lid"]),))
    if not lv:
        raise HTTPError(404, "الطلب غير موجود")
    decision = choice(b, "decision", ["approved", "rejected", "cancelled"])
    if decision == "approved" and lv["status"] != "pending":
        raise HTTPError(400, "الطلب مو معلّق")
    ltype = lv["leave_type"]
    if decision == "approved" and b.get("leave_type") and b["leave_type"] != ltype:
        # The owner may approve as another type, e.g. an emergency leave taken from the annual balance.
        ltype = s(b, "leave_type", True, 30)
        days, _ = validate_leave(get_emp(lv["employee_id"]), ltype, lv["start_date"], lv["end_date"], exclude_id=lv["id"])
        db.x("UPDATE leave_requests SET leave_type=?, days=? WHERE id=?", (ltype, days, lv["id"]))
    db.x("UPDATE leave_requests SET status=?, admin_note=?, decided_by=?, decided_at=? WHERE id=?",
         (decision, s(b, "note", max_len=300), actor(req), db.now_s(), lv["id"]))
    db.audit(actor(req), f"leave.{decision}", "leave", lv["id"], {"type": ltype})
    retro = leave_retro(lv, actor(req)) if decision in ("approved", "cancelled") else []
    if decision in ("rejected", "cancelled"):
        delete_upload(lv["attachment"])
    return {"ok": True, "retro": retro}


@route("GET", "/api/admin/leaves/{lid}/file", "admin")
def leave_file(req):
    lv = db.q1("SELECT * FROM leave_requests WHERE id=?", (int(req.params["lid"]),))
    if not lv:
        raise HTTPError(404, "غير موجود")
    db.audit(actor(req), "file.view", "leave", lv["id"])
    return file_response(lv["attachment"], lv["attachment_orig"])


@route("POST", "/api/admin/leave-adjustments", "admin")
def leave_adjust(req):
    b = req.json()
    e = get_emp(int(num(b, "employee_id", True)))
    days = num(b, "days", True, lo=-365, hi=365)
    db.x("INSERT INTO leave_adjustments(employee_id, days, note, created_by, created_at) VALUES (?,?,?,?,?)",
         (e["id"], days, s(b, "note", True, 200), actor(req), db.now_s()))
    db.audit(actor(req), "leave.adjust", "employee", e["id"], {"days": days})
    return {"ok": True}


# -------------------------------------------------------------- advances
def advances_for(eid):
    rows = db.q("SELECT * FROM advances WHERE employee_id=? ORDER BY id DESC", (eid,))
    for a in rows:
        a["balance"] = payroll.advance_balance(a) if a["status"] in ("approved", "paid_off") else None
    return rows


@route("GET", "/api/admin/advances", "admin")
def advances(req):
    status = req.query.get("status", "pending")
    rows = db.q("SELECT a.*, e.name_ar, e.emp_no, (e.basic+e.housing+e.transport+e.other_allowance) gross FROM advances a "
                "JOIN employees e ON e.id=a.employee_id " + ("" if status == "all" else "WHERE a.status=? ")
                + "ORDER BY a.created_at DESC LIMIT 300", () if status == "all" else (status,))
    for a in rows:
        a["balance"] = payroll.advance_balance(a) if a["status"] in ("approved", "paid_off") else None
        a["outstanding"] = labor.round2(sum(payroll.advance_balance(x) for x in db.q(
            "SELECT * FROM advances WHERE employee_id=? AND status='approved'", (a["employee_id"],))))
    cstart, cend = payroll.cycle_for(business_today())
    return {"advances": with_deciders(rows), "next_cycle_end": cend.isoformat()}


@route("POST", "/api/admin/advances", "admin")
def advance_create(req):
    b = req.json()
    e = get_emp(int(num(b, "employee_id", True)))
    amount = num(b, "amount", True, lo=1, hi=500000)
    months = int(num(b, "months", default=1, lo=1, hi=36))
    start_cycle = iso(b, "start_cycle") or payroll.cycle_for(business_today())[1].isoformat()
    start_cycle = payroll.cycle_by_end(start_cycle)[1].isoformat()
    inst = num(b, "monthly_installment", default=round(amount / months, 2), lo=1)
    consent = 1 if b.get("employee_consent") else 0
    aid = db.x("INSERT INTO advances(employee_id, amount, months, reason, employee_consent, status, approved_amount, "
               "monthly_installment, start_cycle, decided_by, decided_at, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (e["id"], amount, months, s(b, "reason", max_len=300), consent, "approved", amount, inst, start_cycle,
                actor(req), db.now_s(), actor(req), db.now_s()))
    db.audit(actor(req), "advance.create", "advance", aid, {"employee_id": e["id"], "amount": amount})
    return {"ok": True, "id": aid}


@route("POST", "/api/admin/advances/{aid}/decide", "admin")
def advance_decide(req):
    b = req.json()
    a = db.q1("SELECT * FROM advances WHERE id=?", (int(req.params["aid"]),))
    if not a or a["status"] != "pending":
        raise HTTPError(400, "الطلب مو معلّق")
    decision = choice(b, "decision", ["approved", "rejected"])
    if decision == "approved":
        amount = num(b, "approved_amount", default=a["amount"], lo=1)
        inst = num(b, "monthly_installment", default=round(amount / max(a["months"], 1), 2), lo=1)
        start_cycle = payroll.cycle_by_end(iso(b, "start_cycle") or payroll.cycle_for(business_today())[1].isoformat())[1]
        consented = a["amount"] / max(a["months"], 1)
        consent = a["employee_consent"] if inst <= consented + 0.01 else 0  # consent covered the requested terms only
        db.x("UPDATE advances SET status='approved', approved_amount=?, monthly_installment=?, start_cycle=?, admin_note=?, "
             "decided_by=?, decided_at=?, employee_consent=? WHERE id=?",
             (amount, inst, start_cycle.isoformat(), s(b, "note", max_len=300), actor(req), db.now_s(), consent, a["id"]))
    else:
        db.x("UPDATE advances SET status='rejected', admin_note=?, decided_by=?, decided_at=? WHERE id=?",
             (s(b, "note", max_len=300), actor(req), db.now_s(), a["id"]))
    db.audit(actor(req), f"advance.{decision}", "advance", a["id"])
    return {"ok": True}


# ----------------------------------------------------------------- swaps
@route("GET", "/api/admin/swaps", "admin")
def swaps(req):
    rows = db.q("SELECT w.*, a.name_ar requester, b.name_ar target FROM swap_requests w "
                "JOIN employees a ON a.id=w.requester_id JOIN employees b ON b.id=w.target_id "
                "ORDER BY w.created_at DESC LIMIT 200")
    return {"swaps": with_deciders(rows)}


def apply_swap(w, actor_name):
    a, b = get_emp(w["requester_id"]), get_emp(w["target_id"])
    day = labor.d(w["date"])
    ctx = attendance.Context(day, day, [a, b])
    sa, _, _ = ctx.scheduled(a, day)
    sb, _, _ = ctx.scheduled(b, day)
    for emp, sh, own in ((a, sb, sa), (b, sa, sb)):
        # Taking a shift on one's own rest day is a cover: all its hours are rest-day overtime.
        cover = 1 if (own is None and sh is not None) else 0
        db.x("INSERT INTO roster(employee_id, date, shift_id, note, is_cover) VALUES (?,?,?,?,?) "
             "ON CONFLICT(employee_id, date) DO UPDATE SET shift_id=excluded.shift_id, note=excluded.note, is_cover=excluded.is_cover",
             (emp["id"], w["date"], sh["id"] if sh else None, f"تبديل شفت #{w['id']}", cover))


@route("POST", "/api/admin/swaps/{wid}/decide", "admin")
def swap_decide(req):
    b = req.json()
    w = db.q1("SELECT * FROM swap_requests WHERE id=?", (int(req.params["wid"]),))
    if not w or w["status"] not in ("pending_admin", "pending_colleague"):
        raise HTTPError(400, "الطلب غير متاح")
    decision = choice(b, "decision", ["approved", "rejected"])
    if decision == "approved":
        apply_swap(w, actor(req))
    db.x("UPDATE swap_requests SET status=?, decided_at=?, decided_by=? WHERE id=?",
         (decision, db.now_s(), actor(req), w["id"]))
    db.audit(actor(req), f"swap.{decision}", "swap", w["id"])
    return {"ok": True}


# ------------------------------------------------------------- documents
DOC_TYPES = {"iqama": "الإقامة", "national_id": "الهوية الوطنية", "passport": "الجواز", "health_card": "الشهادة الصحية",
             "contract": "عقد العمل", "medical_insurance": "التأمين الطبي", "work_permit": "رخصة العمل", "other": "أخرى"}


@route("GET", "/api/admin/documents", "admin")
def documents(req):
    rows = db.q("SELECT d.*, e.name_ar, e.emp_no, e.status emp_status FROM documents d JOIN employees e ON e.id=d.employee_id "
                "ORDER BY CASE WHEN d.expiry_date IS NULL OR d.expiry_date='' THEN 1 ELSE 0 END, d.expiry_date")
    t = db.today()
    for r in rows:
        r["days_left"] = (labor.d(r["expiry_date"]) - t).days if r["expiry_date"] else None
        r["type_ar"] = DOC_TYPES.get(r["doc_type"], r["doc_type"])
    return {"documents": rows, "types": DOC_TYPES}


@route("POST", "/api/admin/documents", "admin")
def document_create(req):
    b = req.json()
    e = get_emp(int(num(b, "employee_id", True)))
    dtype = choice(b, "doc_type", list(DOC_TYPES))
    stored, orig = save_upload(b.get("file"))
    did = db.x("INSERT INTO documents(employee_id, doc_type, number, issue_date, expiry_date, file_name, file_orig, note, created_at) "
               "VALUES (?,?,?,?,?,?,?,?,?)", (e["id"], dtype, s(b, "number", max_len=60), iso(b, "issue_date"),
                                             iso(b, "expiry_date"), stored, orig, s(b, "note", max_len=300), db.now_s()))
    db.audit(actor(req), "document.create", "document", did, {"employee_id": e["id"], "type": dtype})
    return {"ok": True, "id": did}


@route("PUT", "/api/admin/documents/{did}", "admin")
def document_update(req):
    b = req.json()
    did = int(req.params["did"])
    doc = db.q1("SELECT * FROM documents WHERE id=?", (did,))
    if not doc:
        raise HTTPError(404, "غير موجود")
    stored, orig = save_upload(b.get("file")) if b.get("file") else (doc["file_name"], doc["file_orig"])
    if b.get("file") and doc["file_name"]:
        delete_upload(doc["file_name"])
    db.x("UPDATE documents SET doc_type=?, number=?, issue_date=?, expiry_date=?, file_name=?, file_orig=?, note=? WHERE id=?",
         (choice(b, "doc_type", list(DOC_TYPES), doc["doc_type"]), s(b, "number", max_len=60), iso(b, "issue_date"),
          iso(b, "expiry_date"), stored, orig, s(b, "note", max_len=300), did))
    db.audit(actor(req), "document.update", "document", did)
    return {"ok": True}


@route("DELETE", "/api/admin/documents/{did}", "admin")
def document_delete(req):
    did = int(req.params["did"])
    doc = db.q1("SELECT file_name FROM documents WHERE id=?", (did,))
    if doc:
        delete_upload(doc["file_name"])
    db.x("DELETE FROM documents WHERE id=?", (did,))
    db.audit(actor(req), "document.delete", "document", did)
    return {"ok": True}


@route("GET", "/api/admin/documents/{did}/file", "admin")
def document_file(req):
    doc = db.q1("SELECT * FROM documents WHERE id=?", (int(req.params["did"]),))
    if not doc:
        raise HTTPError(404, "غير موجود")
    db.audit(actor(req), "file.view", "document", doc["id"])
    return file_response(doc["file_name"], doc["file_orig"])


# --------------------------------------------------------------- payroll
@route("GET", "/api/admin/payroll", "admin")
def payroll_overview(req):
    cstart, cend = payroll.cycle_for(business_today())
    pstart, pend = payroll.cycle_for(cstart - timedelta(days=1))
    runs = db.q("SELECT id, cycle_start, cycle_end, pay_date, status, totals, computed_at, approved_at, published_at "
                "FROM payroll_runs ORDER BY cycle_end DESC")
    for r in runs:
        r["totals"] = json.loads(r["totals"] or "{}")
    return {"current": {"start": cstart.isoformat(), "end": cend.isoformat()},
            "previous": {"start": pstart.isoformat(), "end": pend.isoformat()}, "runs": runs}


@route("POST", "/api/admin/payroll/compute", "admin")
def payroll_compute(req):
    b = req.json()
    try:
        rid = payroll.compute_run(iso(b, "cycle_end", True), actor(req))
    except payroll.PayrollError as ex:
        raise HTTPError(400, str(ex)) from None
    return {"ok": True, "id": rid}


@route("GET", "/api/admin/payroll/runs/{rid}", "admin")
def payroll_run(req):
    run = payroll.get_run(int(req.params["rid"]))
    if not run:
        raise HTTPError(404, "المسير غير موجود")
    run["adjustments"] = db.q("SELECT a.*, e.name_ar FROM pay_adjustments a JOIN employees e ON e.id=a.employee_id "
                              "WHERE a.cycle_end=? ORDER BY a.id", (run["cycle_end"],))
    ap = payroll.approver()
    run["approver"] = {"id": ap["id"], "name": payroll.user_name(ap), "active": bool(ap["active"]), "me": ap["id"] == req.user["id"]} if ap else None
    run["changed"] = payroll.changed_since(run) if run["status"] == "submitted" else []
    return run


@route("POST", "/api/admin/payroll/runs/{rid}/{action}", "admin")
def payroll_action(req):
    rid = int(req.params["rid"])
    b, who, u = req.json(), actor(req), req.user
    fn = {"submit": lambda: payroll.submit_run(rid, who, u),
          "return": lambda: payroll.return_run(rid, who, u, s(b, "note", max_len=500)),
          "approve": lambda: payroll.approve_run(rid, who, u, s(b, "seen", max_len=30)),
          "publish": lambda: payroll.publish_run(rid, who), "reopen": lambda: payroll.reopen_run(rid, who)}.get(req.params["action"])
    if not fn:
        raise HTTPError(404, "إجراء غير معروف")
    try:
        fn()
    except payroll.PayrollError as ex:
        raise HTTPError(400, str(ex)) from None
    return {"ok": True}


@route("GET", "/api/admin/payroll/runs/{rid}/export.csv", "admin")
def payroll_export(req):
    rid = int(req.params["rid"])
    run = db.q1("SELECT cycle_end FROM payroll_runs WHERE id=?", (rid,))
    if not run:
        raise HTTPError(404, "غير موجود")
    return Response(payroll.export_csv(rid), content_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=malfa-payroll-{run['cycle_end']}.csv"})


PAY_CATEGORIES = ["bonus", "allowance", "penalty", "damages", "consented", "court", "other"]


def read_pay_item(b):
    """One addition or deduction, checked the same way wherever it is entered."""
    kind = choice(b, "kind", ["addition", "deduction"])
    category = choice(b, "category", PAY_CATEGORIES, "bonus" if kind == "addition" else "other")
    if (kind == "deduction") == (category in ("bonus", "allowance")):
        category = "other"
    ref = s(b, "reference", max_len=80)
    note = s(b, "note", True, 280)
    if category == "penalty" and not ref and "مرجع:" not in note:
        raise HTTPError(400, "الجزاء يحتاج رقم أو تاريخ محضر التحقيق والإشعار الكتابي (المادة 71)")
    return {"kind": kind, "category": category, "amount": payroll.r2(num(b, "amount", True, lo=0.01, hi=1_000_000)),
            "note": (note + (f" — مرجع: {ref}" if ref else ""))[:280]}


@route("PUT", "/api/admin/payroll/runs/{rid}/lines/{eid}", "admin")
def payroll_edit_line(req):
    """The owner's changes to one employee's pay: system figures replaced by hand, plus additions and deductions."""
    b = req.json()
    rid, eid = int(req.params["rid"]), int(req.params["eid"])
    raw = obj(b, "overrides")
    overrides = {}
    for field, o in raw.items():
        rule = payroll.OVERRIDABLE.get(field)
        if not rule:
            raise HTTPError(400, f"بند غير معروف: {field}")
        if o is None:
            overrides[field] = None
        elif not isinstance(o, dict):
            raise HTTPError(400, "البيانات المرسلة غير صالحة")
        elif o.get("qty") not in (None, "") and rule.get("qty"):
            overrides[field] = {"qty": round(num(o, "qty", True, lo=0, hi=31 if rule["qty"] == "days" else 400), 4)}
        else:
            overrides[field] = {"amount": payroll.r2(num(o, "amount", True, lo=0, hi=1_000_000))}
    items = b.get("items")
    if items is not None:
        if not isinstance(items, list) or len(items) > 40 or not all(isinstance(x, dict) for x in items):
            raise HTTPError(400, "البيانات المرسلة غير صالحة")
        out = []
        for x in items:
            old = db.q1("SELECT * FROM pay_adjustments WHERE id=? AND employee_id=?", (int(num(x, "id")), eid)) if x.get("id") else None
            if old and old["category"] == "retro":   # written by the system: the amount may change, not what it is
                out.append({"kind": old["kind"], "category": "retro", "note": old["note"],
                            "amount": payroll.r2(num(x, "amount", True, lo=0.01, hi=1_000_000)), "id": old["id"]})
            else:
                out.append({**read_pay_item(x), "id": int(num(x, "id")) if x.get("id") else None})
        items = out
    if overrides.get("advance") and overrides["advance"]["amount"] > 0:
        line = db.q1("SELECT data FROM payroll_lines WHERE run_id=? AND employee_id=?", (rid, eid))
        left = json.loads(line["data"]).get("advance_balance", 0) if line else 0
        if overrides["advance"]["amount"] > left + 0.005:
            raise HTTPError(400, f"المتبقي على الموظف من السلف {left:,.2f} فقط" if left else "ما على الموظف سلف قائمة. سجّلها أول من الطلبات")
    ot_items = {}
    if b.get("ot_items"):
        if not isinstance(b["ot_items"], dict) or len(b["ot_items"]) > 45:
            raise HTTPError(400, "البيانات المرسلة غير صالحة")
        for key, v in b["ot_items"].items():
            week = str(key).startswith("week:")
            day = iso(str(key).replace("week:", ""), "date", True)
            ot_items[("week:" if week else "") + day] = None if v is None else int(round(num({"m": v}, "m", True, lo=0, hi=3600 if week else 1440)))
    try:
        line = payroll.save_line(rid, eid, overrides, items, s(b, "note", max_len=200), actor(req), ot_items, b.get("ot_reset") is True)
    except payroll.PayrollError as ex:
        raise HTTPError(400, str(ex)) from None
    return {"ok": True, "line": line}


@route("GET", "/api/admin/payroll/runs/{rid}/export.{ext}", "admin")
def payroll_export_office(req):
    from urllib.parse import quote
    from . import payroll_export
    ext = req.params["ext"]
    kinds = {"xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", payroll_export.to_xlsx),
             "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", payroll_export.to_docx)}
    if ext not in kinds:
        raise HTTPError(404, "غير موجود")
    run = payroll.get_run(int(req.params["rid"]))
    if not run:
        raise HTTPError(404, "المسير غير موجود")
    ctype, build = kinds[ext]
    data = build(run, db.get_settings())
    db.audit(actor(req), "payroll.export", "payroll_run", run["id"], {"format": ext})
    name = f"مسير رواتب ملفى {run['cycle_end']}.{ext}"
    return Response(data, content_type=ctype, headers={
        "Content-Disposition": f"attachment; filename=malfa-payroll-{run['cycle_end']}.{ext}; filename*=UTF-8''{quote(name)}"})


@route("POST", "/api/admin/pay-adjustments", "admin")
def pay_adjust(req):
    """The same addition or deduction for one employee, or for everyone in the run (`employee_id`: "all")."""
    b = req.json()
    cend = payroll.cycle_by_end(iso(b, "cycle_end", True))[1].isoformat()
    run = db.q1("SELECT id, status FROM payroll_runs WHERE cycle_end=?", (cend,))
    if run and run["status"] != "draft":
        raise HTTPError(400, payroll.locked(run["status"]))
    if b.get("employee_id") == "all":
        ids = [r["employee_id"] for r in db.q("SELECT employee_id FROM payroll_lines WHERE run_id=?", (run["id"],))] if run else []
        if not ids:
            raise HTTPError(400, "احسب المسير أول")
    else:
        ids = [get_emp(int(num(b, "employee_id", True)))["id"]]
    it = read_pay_item(b)
    with db.tx():
        for eid in ids:
            aid = db.conn().execute("INSERT INTO pay_adjustments(employee_id, cycle_end, kind, amount, note, category, created_by, created_at) "
                                    "VALUES (?,?,?,?,?,?,?,?)", (eid, cend, it["kind"], it["amount"], it["note"], it["category"],
                                                                actor(req), db.now_s())).lastrowid
    db.audit(actor(req), "pay_adjustment.create", "pay_adjustment", aid, {"employee_ids": ids, "kind": it["kind"], "amount": it["amount"], "note": it["note"]})
    return {"ok": True, "id": aid, "count": len(ids)}


@route("DELETE", "/api/admin/pay-adjustments/{aid}", "admin")
def pay_adjust_delete(req):
    a = db.q1("SELECT * FROM pay_adjustments WHERE id=?", (int(req.params["aid"]),))
    if not a:
        raise HTTPError(404, "غير موجود")
    run = db.q1("SELECT status FROM payroll_runs WHERE cycle_end=?", (a["cycle_end"],))
    if run and run["status"] != "draft":
        raise HTTPError(400, payroll.locked(run["status"]))
    db.x("DELETE FROM pay_adjustments WHERE id=?", (a["id"],))
    db.audit(actor(req), "pay_adjustment.delete", "pay_adjustment", a["id"],
             {"employee_id": a["employee_id"], "kind": a["kind"], "amount": a["amount"], "note": a["note"]})
    return {"ok": True}


# -------------------------------------------------------------- settings
EDITABLE = {"company_name_ar": str, "company_name_en": str, "cycle_start_day": int, "pay_day": int, "day_divisor": float,
            "std_daily_hours": float, "day_boundary_hour": int, "grace_late_minutes": int, "grace_early_minutes": int,
            "late_deduction": bool, "early_leave_deduction": bool, "ot_rest_days": bool, "ot_after_shift": bool,
            "ot_after_shift_min_minutes": int, "doc_alert_days": int, "contract_alert_days": int, "adms_timezone": int,
            "ramadan_start": str, "ramadan_end": str, "tracking_start": str, "pay_structural_ot": bool, "flexible_rest_day": bool,
            "daily_max_hours": float, "weekly_max_hours": float, "ramadan_daily_hours": float, "ramadan_weekly_hours": float,
            "annual_leave_basis": str, "adms_lock_ip": bool}
LIMITS = {"cycle_start_day": (1, 28), "pay_day": (1, 31), "day_divisor": (28, 31), "std_daily_hours": (4, 12),
          "day_boundary_hour": (0, 8), "grace_late_minutes": (0, 120), "grace_early_minutes": (0, 120),
          "ot_after_shift_min_minutes": (0, 240), "doc_alert_days": (1, 365), "contract_alert_days": (1, 365),
          "adms_timezone": (-12, 14), "daily_max_hours": (6, 12), "weekly_max_hours": (30, 60),
          "ramadan_daily_hours": (4, 8), "ramadan_weekly_hours": (20, 48)}


@route("GET", "/api/admin/settings", "admin")
def settings_get(req):
    st = db.get_settings()
    st.pop("bridge_token", None)
    return {"settings": st, "leave_types": labor.LEAVE_TYPES, "end_reasons": labor.END_REASONS, "doc_types": DOC_TYPES}


@route("PUT", "/api/admin/settings", "admin")
def settings_put(req):
    owner_only(req)
    b = req.json()
    changed = {}
    if "annual_leave_basis" in b:
        choice(b, "annual_leave_basis", ["calendar", "working"])
    for k, typ in EDITABLE.items():
        if k not in b:
            continue
        v = b[k]
        if typ is bool:
            v = v in (True, 1, "1", "true")
        elif typ in (int, float):
            v = num(b, k, True)
            lo, hi = LIMITS.get(k, (None, None))
            if lo is not None and not (lo <= v <= hi):
                raise HTTPError(400, f"قيمة خارج النطاق: {k}")
            v = int(v) if typ is int else v
        else:
            v = s(b, k, max_len=120) or ""
            if k in ("ramadan_start", "ramadan_end", "tracking_start") and v:
                v = iso(v, k)
        db.set_setting(k, v)
        changed[k] = v
    if "gosi" in b and isinstance(b["gosi"], dict):
        g = db.get_settings()["gosi"]
        for k in ("legacy_pension", "saned", "hazards", "base_cap"):
            if k in b["gosi"]:
                g[k] = num(b["gosi"], k, True, lo=0, hi=1_000_000)
        if isinstance(b["gosi"].get("new_pension_schedule"), list):
            sched = []
            for row in b["gosi"]["new_pension_schedule"]:
                sched.append([iso(row[0], "since", True), num({"r": row[1]}, "r", True, lo=0, hi=30)])
            g["new_pension_schedule"] = sorted(sched)
        db.set_setting("gosi", g)
        changed["gosi"] = g
    if "payroll_approver" in b:
        aid = int(num(b, "payroll_approver", default=0)) or None
        if aid and not db.q1("SELECT 1 FROM admins WHERE id=? AND active=1 AND role IN ('owner','admin')", (aid,)):
            raise HTTPError(400, "اللي يوافق على المسير لازم يكون مدير أو مالك وحسابه شغال")
        db.set_setting("payroll_approver", aid)
        changed["payroll_approver"] = aid
    changed.update(_mobile_punch_settings(b))
    db.audit(actor(req), "settings.update", details=changed)
    return {"ok": True}


def _mobile_punch_settings(b):
    """Phone punching: on/off, the café location and the allowed distance. It cannot be on without a location."""
    keys = ("mobile_punch", "mobile_punch_lat", "mobile_punch_lng", "mobile_punch_radius")
    if not any(k in b for k in keys):
        return {}
    cur = db.get_settings()
    out = {}
    for k, lo, hi in (("mobile_punch_lat", -90, 90), ("mobile_punch_lng", -180, 180)):
        if k in b:
            out[k] = "" if b[k] in (None, "") else round(num(b, k, lo=lo, hi=hi), 6)
    if "mobile_punch_radius" in b:
        out["mobile_punch_radius"] = int(num(b, "mobile_punch_radius", True, lo=20, hi=2000))
    if "mobile_punch" in b:
        out["mobile_punch"] = b["mobile_punch"] in (True, 1, "1", "true")
    merged = dict(cur, **out)
    if merged["mobile_punch"] and (merged["mobile_punch_lat"] in ("", None) or merged["mobile_punch_lng"] in ("", None)):
        raise HTTPError(400, "حدد موقع المقهى أولًا عشان تفعّل البصمة من الجوال")
    for k, v in out.items():
        db.set_setting(k, v)
    return out


@route("GET", "/api/admin/compliance", "admin")
def compliance(req):
    return {"checks": compliance_checks()}


def hours_ar(x):
    x = round(x, 2)
    return f"{x:g} " + ("ساعات" if 3 <= x <= 10 and float(x).is_integer() else "ساعة")


def days_ar(days):
    names = [WEEKDAYS[d_] for d_ in days]
    return names[0] if len(names) == 1 else "، ".join(names[:-1]) + " و" + names[-1]


def compliance_checks():
    out = []
    st = db.get_settings()
    cap = float(st.get("daily_max_hours", 8))
    shifts = attendance.load_shifts(False)
    for sh in shifts.values():
        groups = {}
        for wd in range(7):
            groups.setdefault(labor.shift_hours(sh, wd), []).append(wd)
        for (total, net), wds in groups.items():
            where = f"شفت {sh['name']}" + ("" if len(wds) == 7 else f" ({days_ar(wds)})")
            if net > cap + 0.0001:
                paid = "وتُصرف الزيادة أوفر تايم تلقائيًا" if st.get("pay_structural_ot") else "والزيادة لازم تُصرف أوفر تايم"
                out.append({"level": "warn", "article": "98", "text": f"{where}: {hours_ar(net)} عمل فعلي، والحد {hours_ar(cap)} في اليوم، {paid}"})
            if total > 5 and int(sh["break_minutes"] or 0) < 30:
                out.append({"level": "warn", "article": "101", "text": f"{where}: {hours_ar(total)} متصلة بدون استراحة. "
                            "النظام يشترط استراحة نصف ساعة على الأقل إذا زاد الدوام عن 5 ساعات. عدّل الشفت وسجّل الاستراحة"})
    for e in db.q("SELECT * FROM employees WHERE status='active'"):
        wk = attendance.week_of(e)
        hrs = sum(labor.shift_hours(shifts[int(v)], int(k))[1] for k, v in wk.items() if int(v) in shifts)
        if len(wk) >= 7:
            out.append({"level": "warn", "article": "104", "employee_id": e["id"],
                        "text": f"{e['name_ar']}: ما له يوم راحة أسبوعي في جدوله الافتراضي"})
        if hrs > 48.0001:
            out.append({"level": "warn", "article": "98", "employee_id": e["id"],
                        "text": f"{e['name_ar']}: {hours_ar(hrs)} في الأسبوع حسب جدوله، والحد 48 ساعة"})
        if not wk:
            out.append({"level": "info", "article": "", "employee_id": e["id"],
                        "text": f"{e['name_ar']}: ما له جدول أسبوعي، فما راح يُحسب له غياب أو تأخير"})
        if not e["device_pin"] and not attendance.mobile_allowed(e, st) and not e.get("attendance_exempt"):
            out.append({"level": "info", "article": "", "employee_id": e["id"],
                        "text": f"{e['name_ar']}: ما له رقم بصمة، بصماته ما راح تنربط فيه"})
        if not e["iban"]:
            out.append({"level": "info", "article": "90", "employee_id": e["id"],
                        "text": f"{e['name_ar']}: ما له آيبان. الرواتب لازم تنصرف عن طريق البنك (حماية الأجور)"})
        if e["is_saudi"] and e["gosi_system"] == "none":
            out.append({"level": "warn", "article": "", "employee_id": e["id"],
                        "text": f"{e['name_ar']}: موظف سعودي بدون اشتراك تأمينات"})
        if int(e["probation_days"] or 0) > 180:
            out.append({"level": "warn", "article": "53", "employee_id": e["id"],
                        "text": f"{e['name_ar']}: فترة التجربة أكثر من 180 يوم"})
        if e["contract_type"] == "fixed" and not e["contract_end"]:
            out.append({"level": "info", "article": "", "employee_id": e["id"],
                        "text": f"{e['name_ar']}: عقد محدد المدة بدون تاريخ نهاية"})
        docs = {r["doc_type"] for r in db.q("SELECT doc_type FROM documents WHERE employee_id=?", (e["id"],))}
        if not e["is_saudi"] and "iqama" not in docs:
            out.append({"level": "warn", "article": "", "employee_id": e["id"], "text": f"{e['name_ar']}: ما فيه إقامة مسجلة في الوثائق"})
        if "health_card" not in docs:
            out.append({"level": "warn", "article": "", "employee_id": e["id"],
                        "text": f"{e['name_ar']}: ما فيه شهادة صحية مسجلة (مطلوبة للعاملين في الأغذية من البلدية)"})
        if "medical_insurance" not in docs and not e["is_saudi"]:
            out.append({"level": "info", "article": "", "employee_id": e["id"], "text": f"{e['name_ar']}: ما فيه تأمين طبي مسجل"})
    # Weekly rest on actual attendance (Art. 104): a rest day cannot be replaced by money.
    bday = business_today()
    emps = db.q("SELECT * FROM employees WHERE status='active'")
    if emps:
        att = attendance.compute(emps, bday - timedelta(days=7), bday - timedelta(days=1))
        for e in emps:
            worked = [r for r in att[e["id"]] if r["punches"]]
            if len(worked) >= 7:
                out.append({"level": "warn", "article": "104", "employee_id": e["id"],
                            "text": f"{e['name_ar']}: داوم 7 أيام متتالية. يحتاج يوم راحة بديل، وما يُعوّض يوم الراحة بمال فقط"})
    # Official holiday falling on an employee's rest day earns a substitute day off.
    for h in db.q("SELECT * FROM holidays WHERE date BETWEEN ? AND ?", ((bday - timedelta(days=30)).isoformat(), (bday + timedelta(days=30)).isoformat())):
        hd = labor.d(h["date"])
        for e in emps:
            wk = attendance.week_of(e)
            if wk and str(hd.weekday()) not in wk:
                out.append({"level": "info", "article": "112", "employee_id": e["id"],
                            "text": f"{e['name_ar']}: إجازة {h['name']} ({h['date']}) جت في يوم راحته، ويستحق يوم بديل"})
    if st.get("ramadan_start") and st.get("ramadan_end"):
        out.append({"level": "info", "article": "98", "text": f"رمضان من {st['ramadan_start']} إلى {st['ramadan_end']}: "
                    "ساعات العمل للمسلمين 6 ساعات في اليوم بحد أقصى. جهّز شفتات رمضان في صفحة الجدول"})
    return out


WEEKDAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


# ------------------------------------------------------- announcements & audit
@route("GET", "/api/admin/announcements", "admin")
def ann_list(req):
    return {"announcements": db.q("SELECT * FROM announcements ORDER BY id DESC LIMIT 50")}


@route("POST", "/api/admin/announcements", "admin")
def ann_create(req):
    b = req.json()
    aid = db.x("INSERT INTO announcements(title, body, created_at) VALUES (?,?,?)",
               (s(b, "title", True, 120), s(b, "body", max_len=2000), db.now_s()))
    db.audit(actor(req), "announcement.create", "announcement", aid)
    return {"ok": True, "id": aid}


@route("DELETE", "/api/admin/announcements/{aid}", "admin")
def ann_delete(req):
    db.x("DELETE FROM announcements WHERE id=?", (int(req.params["aid"]),))
    db.audit(actor(req), "announcement.delete", "announcement", req.params["aid"])
    return {"ok": True}


@route("GET", "/api/admin/audit", "admin")
def audit_list(req):
    return {"log": db.q("SELECT * FROM audit_log ORDER BY id DESC LIMIT 300")}
