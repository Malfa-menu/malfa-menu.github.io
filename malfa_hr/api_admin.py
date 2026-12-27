"""HR dashboard API (/api/admin/...)."""
import base64
import json
import os
import re
import secrets
from datetime import timedelta

from . import adms, attendance, db, importers, labor, payroll, push, security
from .web import HTTPError, Response, choice, hhmm, iso, num, obj, route, s

EMP_FIELDS_TEXT = ["emp_no", "device_pin", "name_ar", "name_en", "nationality", "id_number", "phone", "email",
                   "job_title", "job_title_en", "department", "iban", "bank", "notes", "end_reason"]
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


SALARY_KEYS = payroll.SALARY_PARTS


def owner_only(req):
    if req.user.get("role") != "owner":
        raise HTTPError(403, "هذا الإجراء للمالك فقط")


def health_expired(eid):
    """The newest health card decides; an old one that was renewed no longer counts."""
    last = db.q1("SELECT MAX(expiry_date) d FROM documents WHERE employee_id=? AND doc_type='health_card' AND expiry_date <> ''", (eid,))["d"]
    return bool(last and last < db.today().isoformat())


NEEDED_DOCS = {"health_card": "الشهادة الصحية", "iqama": "الإقامة", "medical_insurance": "التأمين الطبي"}


def missing_docs(e, have):
    """Documents an employee must have and does not. Residency and insurance are for non-Saudis."""
    return [ar for k, ar in NEEDED_DOCS.items() if k not in have and (k == "health_card" or not e["is_saudi"])]


def latest_documents(where="", params=()):
    """Documents with `old`: a newer one of the same type exists for the same employee."""
    rows = db.q("SELECT d.*, e.name_ar, e.emp_no, e.status emp_status, e.is_saudi FROM documents d JOIN employees e ON e.id=d.employee_id "
                + where + " ORDER BY CASE WHEN d.expiry_date IS NULL OR d.expiry_date='' THEN 1 ELSE 0 END, d.expiry_date", params)
    newest = {}
    for r in rows:
        k = (r["employee_id"], r["doc_type"])
        if r["doc_type"] != "other" and (r["expiry_date"] or "", r["id"]) > newest.get(k, ("", 0)):
            newest[k] = (r["expiry_date"] or "", r["id"])
    for r in rows:
        r["old"] = r["doc_type"] != "other" and newest[(r["employee_id"], r["doc_type"])][1] != r["id"]
    return rows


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
    e["next_week"] = attendance.next_week(e)
    e["has_pin"] = bool(db.q1("SELECT pin_hash FROM employees WHERE id=?", (e["id"],))["pin_hash"])
    # The salary in force today; a raise dated later is shown on its own line until its day comes.
    e.update(payroll.salary_for(e, db.today()))
    e["gross"] = round(sum(e[k] for k in SALARY_KEYS), 2)
    nxt = db.q1("SELECT * FROM salary_history WHERE employee_id=? AND effective_date > ? ORDER BY effective_date, id DESC LIMIT 1", (e["id"], db.today().isoformat()))
    e["next_salary"] = {"date": nxt["effective_date"], "gross": round(sum(float(nxt[k] or 0) for k in SALARY_KEYS), 2)} if nxt else None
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
            "today": business_today().isoformat(), "push": push.available()}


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


def count_ar(n, one, two, few, many=None):
    """Arabic number agreement: موظف واحد، موظفين، 3 موظفين، 11 موظف."""
    return f"{one} واحد" + ("ة" if one.endswith("ة") else "") if n == 1 else two if n == 2 else f"{n} {few if 3 <= n % 100 <= 10 else (many or one)}"


def alerts():
    st = db.get_settings()
    t = db.today()
    out = []
    lim = (t + timedelta(days=int(st["doc_alert_days"]))).isoformat()
    docs = latest_documents("WHERE e.status='active'")
    for d_ in docs:
        if d_["old"] or not d_["expiry_date"] or d_["expiry_date"] > lim:
            continue
        days = (labor.d(d_["expiry_date"]) - t).days
        out.append({"kind": "document", "level": "danger" if days < 0 else ("warn" if days <= 30 else "info"), "id": d_["id"],
                    "employee_id": d_["employee_id"], "name": d_["name_ar"], "doc_type": d_["doc_type"], "date": d_["expiry_date"], "days": days,
                    "text": f"{DOC_TYPES.get(d_['doc_type'], d_['doc_type'])}، {d_['name_ar']}"})
    have = {}
    for d_ in docs:
        have.setdefault(d_["employee_id"], set()).add(d_["doc_type"])
    lacking = [e for e in db.q("SELECT id, name_ar, is_saudi FROM employees WHERE status='active' ORDER BY emp_no") if missing_docs(e, have.get(e["id"], ()))]
    if lacking:
        out.append({"kind": "missing_docs", "level": "warn", "days": 999, "count": len(lacking),
                    "text": (f"{lacking[0]['name_ar']} ناقصه: " + "، ".join(missing_docs(lacking[0], have.get(lacking[0]["id"], ())))) if len(lacking) == 1
                    else f"وثائق ناقصة عند {count_ar(len(lacking), 'موظف', 'موظفين', 'موظفين')}"})
    for x in db.q("SELECT s.*, e.name_ar FROM settlements s JOIN employees e ON e.id=s.employee_id WHERE s.paid_at IS NULL"):
        pay_by = json.loads(x["data"])["pay_by"]
        days = (labor.d(pay_by) - t).days
        out.append({"kind": "settlement", "level": "danger" if days <= 3 else "warn", "employee_id": x["employee_id"], "name": x["name_ar"], "date": pay_by, "days": days,
                    "text": f"مخالصة {x['name_ar']}، {x['total']:,.2f} ر.س"})
    clim = (t + timedelta(days=int(st["contract_alert_days"]))).isoformat()
    for e in db.q("SELECT * FROM employees WHERE status='active' AND contract_type='fixed' AND contract_end IS NOT NULL "
                  "AND contract_end <> '' AND contract_end <= ?", (clim,)):
        days = (labor.d(e["contract_end"]) - t).days
        out.append({"kind": "contract", "level": "danger" if days < 0 else "warn", "employee_id": e["id"], "name": e["name_ar"],
                    "date": e["contract_end"], "days": days, "text": f"نهاية عقد {e['name_ar']}"})
    for e in db.q("SELECT * FROM employees WHERE status='active'"):
        pend = labor.d(e["hire_date"]) + timedelta(days=int(e["probation_days"] or 0))
        days = (pend - t).days
        if 0 <= days <= 14:
            out.append({"kind": "probation", "level": "info", "employee_id": e["id"], "name": e["name_ar"], "date": pend.isoformat(),
                        "days": days, "text": f"نهاية تجربة {e['name_ar']}"})
    for dv in db.q("SELECT * FROM devices WHERE status='pending'"):
        out.append({"kind": "device", "level": "warn", "text": f"جهاز بصمة جديد ينتظر الاعتماد ({dv['sn']})", "days": 0})
    for dv in db.q("SELECT * FROM devices WHERE new_ip IS NOT NULL AND new_ip <> ''"):
        n = db.q1("SELECT COUNT(*) n FROM punches WHERE sn=? AND review=1", (dv["sn"],))["n"]
        out.append({"kind": "device", "level": "danger", "days": 0,
                    "text": f"{dv['name']} أرسل {count_ar(n, 'بصمة', 'بصمتين', 'بصمات')} من عنوان إنترنت جديد. راجعها واعتمدها من صفحة جهاز البصمة"})
    unknown = unmapped_pins(30)
    if unknown:
        out.append({"kind": "pins", "level": "warn", "days": 0,
                    "text": ("رقم بصمة" if len(unknown) == 1 else count_ar(len(unknown), "رقم بصمة", "رقمين بصمة", "أرقام بصمة")) + " بدون موظف: " + "، ".join(u["pin"] for u in unknown[:6])})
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
    board, counts = [], {"present": 0, "left": 0, "late": 0, "absent": 0, "not_in_yet": 0, "upcoming": 0, "off": 0, "leave": 0, "off_worked": 0}
    for e in emps:
        r = att[e["id"]][0]
        st = r["status"]
        # "Here" means in the café now: whoever punched out has left.
        here = bool(r["punches"]) and not r["out"] and "missing_punch" not in r["flags"]
        r["here"] = here
        if here:
            counts["present"] += 1
        elif r["out"]:
            counts["left"] += 1
        if r["late"]:
            counts["late"] += 1
        if st == "absent":
            counts["absent"] += 1
        if st in ("not_in_yet", "upcoming"):
            counts[st] += 1
        if st in ("off", "holiday"):
            counts["off"] += 1
        if st == "leave":
            counts["leave"] += 1
        if st in ("off_worked", "holiday_worked"):
            counts["off_worked"] += 1
        board.append({"employee_id": e["id"], "name": e["name_ar"], "job_title": e["job_title"], "phone": e.get("phone"), "lang": e["lang"],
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
            "alerts": [a for a in alerts() if not is_supervisor(req) or a["kind"] in ("pins", "device")][:12], "cycle": {"start": cstart.isoformat(), "end": cend.isoformat(),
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
    if existing is None and data.get("contract_type") == "fixed" and not data.get("contract_end"):
        raise HTTPError(400, "حدد تاريخ نهاية العقد المحدد المدة")
    if existing is None and not data.get("attendance_exempt") and not sum(data[k] for k in SALARY_KEYS):
        raise HTTPError(400, "اكتب راتب الموظف")
    if merged.get("status") == "inactive" and not merged.get("end_date"):
        raise HTTPError(400, "حدد تاريخ آخر يوم عمل قبل إنهاء الخدمة")
    if not merged.get("is_saudi") and merged.get("contract_type") == "indefinite":
        raise HTTPError(400, "عقد غير السعودي يكون محدد المدة (المادة 37)")
    return data


def record_salary(eid, data, effective, who):
    db.x("INSERT INTO salary_history(employee_id, effective_date, basic, housing, transport, other_allowance, created_by, created_at) "
         "VALUES (?,?,?,?,?,?,?,?)", (eid, effective, *(float(data[k] or 0) for k in SALARY_KEYS), who, db.now_s()))


def _unique_check(data, eid=None):
    if data.get("emp_no") and db.q1("SELECT id FROM employees WHERE emp_no=? AND id<>?", (data["emp_no"], eid or 0)):
        raise HTTPError(400, "رقم الموظف مستخدم لموظف آخر")
    if data.get("device_pin") and db.q1("SELECT id FROM employees WHERE device_pin=? AND id<>?", (data["device_pin"], eid or 0)):
        raise HTTPError(400, "رقم البصمة مربوط بموظف آخر")
    tail = re.sub(r"\D", "", data.get("phone") or "")[-9:]
    if len(tail) == 9:      # the mobile number is also a sign-in name
        for r in db.q("SELECT id, name_ar, phone FROM employees WHERE status='active' AND phone IS NOT NULL AND id<>?", (eid or 0,)):
            if re.sub(r"\D", "", r["phone"])[-9:] == tail:
                raise HTTPError(400, f"رقم الجوال مسجل لموظف ثاني ({r['name_ar']})")


@route("POST", "/api/admin/employees", "admin")
def employee_create(req):
    data = read_employee(req.json())
    _unique_check(data)
    pin = security.random_pin()
    data.update(pin_hash=security.hash_secret(pin), must_change_pin=1, pin_issued_at=db.now_s(), created_at=db.now_s(), updated_at=db.now_s())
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
    out["documents"] = latest_documents("WHERE d.employee_id=?", (e["id"],))
    out["missing_docs"] = missing_docs(e, {r["doc_type"] for r in out["documents"]}) if e["status"] == "active" else []
    st = db.q1("SELECT id, end_date, total, created_by_name, created_at, paid_at, data FROM settlements WHERE employee_id=?", (e["id"],))
    out["settlement"] = {**{k: st[k] for k in ("id", "end_date", "total", "created_by_name", "created_at", "paid_at")},
                         "pay_by": json.loads(st["data"])["pay_by"]} if st else None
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
    who, log, retro, since = actor(req), {}, [], None
    now = payroll.salary_for(e, db.today())
    pay = {k: data.pop(k) for k in SALARY_KEYS if k in data}
    if any(abs(float(v or 0) - now[k]) >= 0.005 for k, v in pay.items()):
        # A raise applies from its own day; the days before it keep the old salary, wherever they are paid.
        new, since = {**now, **pay}, iso(b, "salary_effective") or db.today().isoformat()
        plan = db.q1("SELECT effective_date FROM salary_history WHERE employee_id=? AND effective_date > ? AND effective_date > ?", (eid, since, db.today().isoformat()))
        if plan:
            from .payroll_export import day_ar
            raise HTTPError(400, f"فيه راتب جديد مجدول من {day_ar(plan['effective_date'])}. ألغه من صفحته أول، ثم عدّل الراتب")
        # His first salary stays as history, unless this one starts before it (the start date was corrected to an earlier day).
        first = e["hire_date"] if since >= e["hire_date"] else ""
        db.x("DELETE FROM salary_history WHERE employee_id=? AND effective_date >= ? AND effective_date > ?", (eid, since, first))
        record_salary(eid, new, since, who)
        data.update(new)
        log["salary"] = {"from": payroll.r2(sum(now.values())), "to": payroll.r2(sum(new.values())), "since": since}
    week = data.pop("default_week", None)
    if week is not None and json.loads(week) != {k: int(v) for k, v in attendance.week_of(e).items()}:
        start = iso(b, "week_effective") or (db.today() + timedelta(days=1)).isoformat()
        attendance.set_week(e, week, start, who)
        data["default_week"] = week
        log["week_since"] = start
        since = min(since or start, start)
    if data:
        data["updated_at"] = db.now_s()
        db.x(f"UPDATE employees SET {','.join(k + '=?' for k in data)} WHERE id=?", (*data.values(), eid))
    if since:
        retro = payroll.retro_since(since, who, [eid])
    changed = {k: v for k, v in data.items() if k not in ("updated_at", "default_week", *SALARY_KEYS) and str(e.get(k) or "") != str(v or "")}
    if changed or log:
        db.audit(who, "employee.update", "employee", eid, {**changed, **log})
    return {"ok": True, "retro": retro}


@route("POST", "/api/admin/employees/{eid}/cancel-change", "admin")
def employee_cancel_change(req):
    """Drop a raise or a weekly schedule that is set to start later."""
    e = get_emp(int(req.params["eid"]))
    kind, today = choice(req.json(), "kind", ["salary", "week"]), db.today().isoformat()
    if kind == "salary":
        db.x("DELETE FROM salary_history WHERE employee_id=? AND effective_date > ?", (e["id"], today))
        sal = payroll.salary_for(e, today)
        db.x(f"UPDATE employees SET {','.join(k + '=?' for k in sal)} WHERE id=?", (*sal.values(), e["id"]))
    else:
        db.x("DELETE FROM week_history WHERE employee_id=? AND effective_date > ?", (e["id"], today))
        db.x("UPDATE employees SET default_week=? WHERE id=?", (json.dumps(attendance.week_of(e)), e["id"]))
    db.audit(actor(req), "employee.cancel_change", "employee", e["id"], {"kind": kind})
    return {"ok": True}


@route("POST", "/api/admin/employees/{eid}/reset-pin", "admin")
def employee_reset_pin(req):
    eid = int(req.params["eid"])
    e = get_emp(eid)
    pin = security.random_pin()
    db.x("UPDATE employees SET pin_hash=?, must_change_pin=1, pin_issued_at=? WHERE id=?", (security.hash_secret(pin), db.now_s(), eid))
    security.end_all_sessions("employee", eid)
    db.audit(actor(req), "employee.reset_pin", "employee", eid, {"name": e["name_ar"]})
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
    award = labor.eos_award(wage, e["hire_date"], end, reason, suspended_days(e["id"], end))
    bal = leave_balance(e, end)
    daily = wage / float(st["day_divisor"])
    award.update(wage=round(wage, 2), leave_balance=bal["balance"], leave_compensation=round(max(bal["balance"], 0) * daily, 2),
                 notice_employee=labor.notice_days(e["contract_type"], "employee"),
                 notice_employer=labor.notice_days(e["contract_type"], "employer"), end_date=end,
                 reason=reason, reason_ar=labor.END_REASONS[reason]["ar"])
    award["total"] = round(award["award"] + award["leave_compensation"], 2)
    return award


def suspended_days(eid, until):
    """Days of long unpaid leave that count neither as service nor towards annual leave (Art. 116)."""
    return labor.suspended_days([(r["start_date"], r["end_date"]) for r in db.q(
        "SELECT start_date, end_date FROM leave_requests WHERE employee_id=? AND status='approved' AND leave_type IN ('unpaid','emergency') "
        "AND start_date <= ?", (eid, str(until)))], until)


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
    accrued = labor.annual_accrued(e["hire_date"], as_of, e["leave_opening"] or 0, since.isoformat(), suspended_days(e["id"], as_of))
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
            "balance": round(accrued - taken + adj, 2), "available": round(accrued - taken + adj - upcoming, 2), "entitlement": 30 if years >= 5 else 21,
            "service_years": round(years, 2)}


# ------------------------------------------------------- final settlement
def remaining_contract(e, end_d):
    """Art. 77: a fixed contract ended early without a valid reason may cost the wage of what is left of it, never under two months."""
    if e["contract_type"] != "fixed" or not e.get("contract_end") or labor.d(e["contract_end"]) <= end_d:
        return None
    left = (labor.d(e["contract_end"]) - end_d).days
    return {"until": e["contract_end"], "days": left, "months": round(left / 30.4, 1)}


def settlement(e, end, reason, notice_pay=0.0, art77=0.0):
    """Final settlement: salary up to the last day + end-of-service award + unused leave − the whole outstanding advance.
    When the last cycle was already paid, only what changed in it and what is still owed is settled here."""
    st = db.get_settings()
    end_d = labor.d(end)
    cstart, cend = payroll.cycle_for(end_d, st["cycle_start_day"])
    emp = dict(e, end_date=end_d.isoformat())
    run = db.q1("SELECT * FROM payroll_runs WHERE cycle_end=? AND status IN ('approved','published')", (cend.isoformat(),))
    att = attendance.compute([emp], cstart - timedelta(days=6), cend)[emp["id"]]
    line = payroll.compute_line(emp, cstart, cend, att[6:], st, prior_days=att[:6], final=True)
    wage = sum(payroll.salary_for(e, end_d).values())
    award = labor.eos_award(wage, e["hire_date"], end_d, reason, suspended_days(e["id"], end_d))
    bal = leave_balance(emp, end_d)
    leave_comp = labor.round2(max(bal["balance"], 0) * wage / float(st["day_divisor"]))
    r2 = payroll.r2
    from .payroll_export import day_ar
    if run:
        pay_rows = payroll.settlement_extras(emp, run)
    else:
        days = line["employed_days"]
        since = max(cstart, labor.d(e["hire_date"]))
        same = since.month == end_d.month
        pay_rows = [{"label": f"راتب {count_ar(days, 'يوم', 'يومين', 'أيام')}، {f'{since.day} – {day_ar(end_d, False)}' if same else f'{day_ar(since, False)} – {day_ar(end_d, False)}'}",
                     "label_en": f"Salary, {days} days, {since.day if same else str(since.day) + ' ' + since.strftime('%B')} – {end_d.day} {end_d.strftime('%B')}", "amount": line["earned"]}]
        for key, ar, en, sign in (("ot_pay", "أوفر تايم", "Overtime", 1), ("absent_deduction", "خصم الغياب", "Absence", -1),
                                  ("late_deduction", "خصم التأخير والخروج المبكر", "Late / early leave", -1),
                                  ("unpaid_leave_deduction", "خصم إجازة بدون أجر", "Unpaid leave", -1), ("sick_deduction", "خصم الإجازة المرضية", "Sick leave", -1),
                                  ("gosi_employee", "التأمينات على الموظف", "GOSI (employee)", -1), ("advance_deduction", "المتبقي من السلف", "Advance balance", -1)):
            if line[key]:
                pay_rows.append({"label": ar, "label_en": en, "amount": r2(sign * line[key])})
        from .api_portal import CATEGORY_EN, NOTE_EN
        pay_rows += [{"label": a["note"], "amount": sign * a["amount"], "label_en": None if a["category"] == "retro" else NOTE_EN.get(a["note"]) or CATEGORY_EN.get(a["category"]) or "Other"}
                     for sign, items in ((1, line["additions"]), (-1, line["deductions"])) for a in items]
    salary_part = r2(sum(x["amount"] for x in pay_rows))
    notice, comp = r2(notice_pay or 0), r2(art77 or 0)
    days = 7 if reason in ("employer_termination", "contract_end", "art81", "probation") else 14
    left = remaining_contract(e, end_d)
    out = {"end_date": end_d.isoformat(), "reason": reason, "reason_ar": labor.END_REASONS[reason]["ar"], "reason_en": labor.END_REASONS[reason]["en"],
           "cycle": {"start": cstart.isoformat(), "end": cend.isoformat(), "already_paid": bool(run)}, "covers_cycle": not run,
           "salary": line, "salary_rows": pay_rows, "salary_part": salary_part, "eos": award, "wage": r2(wage),
           "leave_balance": bal["balance"], "leave_compensation": leave_comp, "notice_pay": notice, "art77": comp,
           "contract_left": left, "contract_type": e["contract_type"],
           "art77_estimate": r2(max(wage * 2, wage / 30.0 * left["days"])) if left and reason == "employer_termination" else None,
           "total": r2(salary_part + award["award"] + leave_comp + notice + comp),
           "pay_by": (end_d + timedelta(days=days)).isoformat(), "pay_by_days": days,
           "employee": {"name_ar": e["name_ar"], "name_en": e.get("name_en"), "emp_no": e["emp_no"], "id_number": e.get("id_number"),
                        "nationality": e.get("nationality"), "job_title": e.get("job_title"), "job_title_en": e.get("job_title_en"), "hire_date": e["hire_date"]},
           "company_ar": st["company_name_ar"], "company_en": st["company_name_en"]}
    # An earlier cycle that is still open would be paid beside the settlement: close it first.
    prev = db.q1("SELECT cycle_start, cycle_end FROM payroll_runs WHERE cycle_end < ? AND cycle_end >= ? AND status IN ('draft','submitted') ORDER BY cycle_end DESC LIMIT 1",
                 (cstart.isoformat(), e["hire_date"]))
    if not prev:        # the same when nobody has worked that cycle out yet
        ps, pe = (x.isoformat() for x in payroll.cycle_for(cstart - timedelta(days=1)))
        if e["hire_date"] <= pe and db.q1("SELECT 1 FROM payroll_runs WHERE cycle_end < ?", (pe,)) and not db.q1("SELECT 1 FROM payroll_runs WHERE cycle_end=?", (pe,)):
            prev = {"cycle_start": ps, "cycle_end": pe}
    out["blocked"] = f"اعتمد أول مسير الدورة اللي تنتهي {day_ar(prev['cycle_end'], False)}، عشان ما يضيع راتبه فيها" if prev else None
    return out


def read_settlement(src, e):
    reason = src.get("reason")
    if reason not in labor.END_REASONS:
        raise HTTPError(400, "اختر سبب انتهاء الخدمة")
    end = iso(src, "end_date") or e.get("end_date") or db.today().isoformat()
    if labor.d(end) < labor.d(e["hire_date"]):
        raise HTTPError(400, "آخر يوم عمل قبل تاريخ المباشرة")
    return settlement(e, end, reason, num(src, "notice_pay", default=0, lo=0, hi=1_000_000), num(src, "art77", default=0, lo=0, hi=1_000_000))


@route("GET", "/api/admin/employees/{eid}/settlement", "admin")
def employee_settlement(req):
    """The approved settlement as it was stored, or a calculation for the chosen day and reason."""
    e = get_emp(int(req.params["eid"]))
    st = db.q1("SELECT * FROM settlements WHERE employee_id=?", (e["id"],))
    if st:
        return {**json.loads(st["data"]), "approved": {k: st[k] for k in ("id", "created_by_name", "created_at", "paid_at")}}
    return read_settlement(req.query, e)


@route("POST", "/api/admin/employees/{eid}/settlement", "admin")
def employee_settlement_approve(req):
    e = get_emp(int(req.params["eid"]))
    b = req.json()
    data = read_settlement(b, e)
    if data["blocked"]:
        raise HTTPError(400, data["blocked"])
    if b.get("total") is not None and abs(num(b, "total") - data["total"]) >= 0.01:
        raise HTTPError(400, "تغيرت أرقام المخالصة بعد ما فتحتها. راجعها من جديد")
    try:
        sid = payroll.approve_settlement(e, data, actor(req), req.user)
    except payroll.PayrollError as ex:
        raise HTTPError(400, str(ex)) from None
    return {"ok": True, "id": sid}


@route("POST", "/api/admin/settlements/{sid}/{action}", "admin")
def settlement_action(req):
    st = db.q1("SELECT * FROM settlements WHERE id=?", (int(req.params["sid"]),))
    if not st:
        raise HTTPError(404, "المخالصة غير موجودة")
    if req.params["action"] == "paid":
        db.x("UPDATE settlements SET paid_at=? WHERE id=?", (db.now_s(), st["id"]))
        db.audit(actor(req), "settlement.paid", "employee", st["employee_id"], {"total": st["total"]})
    elif req.params["action"] == "cancel":
        try:
            payroll.cancel_settlement(st, actor(req))
        except payroll.PayrollError as ex:
            raise HTTPError(400, str(ex)) from None
    else:
        raise HTTPError(404, "إجراء غير معروف")
    return {"ok": True}


def salary_certificate(e):
    st = db.get_settings()
    sal = payroll.salary_for(e, db.today())
    return {"date": db.today().isoformat(), "company_ar": st["company_name_ar"], "company_en": st["company_name_en"],
            "name_ar": e["name_ar"], "name_en": e.get("name_en"), "nationality": e.get("nationality"),
            "id_number": e.get("id_number"), "job_title": e.get("job_title"), "job_title_en": e.get("job_title_en"), "hire_date": e["hire_date"],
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
    """New times start on `effective` (tomorrow unless said otherwise); days already worked keep the times they were worked under."""
    sid, b = int(req.params["sid"]), req.json()
    d_ = read_shift(b)
    old = db.q1("SELECT * FROM shifts WHERE id=?", (sid,))
    if not old:
        raise HTTPError(404, "الشفت غير موجود")
    retro, since = [], None
    same = all(old[k] == d_[k] for k in ("start_time", "end_time", "break_minutes")) and json.loads(old["day_overrides"] or "{}") == json.loads(d_["day_overrides"])
    if not same:
        since = iso(b, "effective") or (db.today() + timedelta(days=1)).isoformat()
        attendance.set_shift_times(old, d_, since, actor(req))
    db.x(f"UPDATE shifts SET {','.join(k + '=?' for k in d_)} WHERE id=?", (*d_.values(), sid))
    if since and since <= db.today().isoformat():
        retro = payroll.retro_since(since, actor(req))
    db.audit(actor(req), "shift.update", "shift", sid, {**d_, "since": since})
    return {"ok": True, "retro": retro}


@route("POST", "/api/admin/holidays", "admin")
def holiday_add(req):
    b = req.json()
    start = iso(b, "date", True)
    end = iso(b, "end_date") or start
    name = s(b, "name", True, 80)
    for day in labor.daterange(start, end):
        db.x("INSERT OR REPLACE INTO holidays(date, name) VALUES (?,?)", (day.isoformat(), name))
    db.audit(actor(req), "holiday.add", "holiday", start, {"end": end, "name": name})
    return {"ok": True, "retro": payroll.retro_since(start, actor(req))}


@route("DELETE", "/api/admin/holidays/{hid}", "admin")
def holiday_delete(req):
    h = db.q1("SELECT * FROM holidays WHERE id=?", (int(req.params["hid"]),))
    if not h:
        raise HTTPError(404, "الإجازة غير موجودة")
    db.x("DELETE FROM holidays WHERE id=?", (h["id"],))
    db.audit(actor(req), "holiday.delete", "holiday", h["id"], {"date": h["date"], "name": h["name"]})
    return {"ok": True, "retro": payroll.retro_since(h["date"], actor(req))}


# ---------------------------------------------------------------- roster
@route("GET", "/api/admin/roster", "admin")
def roster(req):
    start = labor.d(iso(req.query, "start") or business_today().isoformat())
    days = int(num(req.query, "days", default=7, lo=1, hi=31))
    end = start + timedelta(days=days - 1)
    emps = db.q("SELECT * FROM employees WHERE status='active' AND attendance_exempt=0 ORDER BY emp_no")
    ctx = attendance.Context(start, end, emps)
    grid, cover_count = [], {day.isoformat(): {} for day in labor.daterange(start, end)}
    for e in emps:
        row = {"employee_id": e["id"], "name": e["name_ar"], "phone": e.get("phone"), "lang": e["lang"], "cells": [], "hours": 0.0,
               "cap": round(attendance.week_cap_minutes(e, end, ctx.settings) / 60, 2) if days == 7 else None, "health_expired": health_expired(e["id"])}
        for day in labor.daterange(start, end):
            sh, src, cover = ctx.scheduled(e, day)
            lv = ctx.leaves.get((e["id"], day.isoformat()))
            usual = ctx.usual(e, day)
            cell = {"date": day.isoformat(), "shift_id": sh["id"] if sh else None, "source": src, "cover": cover,
                    "note": (ctx.roster.get((e["id"], day.isoformat())) or {}).get("note"), "usual_id": usual["id"] if usual else None,
                    "leave": lv["leave_type"] if lv else None, "holiday": ctx.holidays.get(day.isoformat())}
            if sh and not lv:
                st, en = attendance.shift_times(sh, day, ctx.settings)
                cell["start"], cell["end"] = st, en
                a, b = attendance.shift_window(sh, day, ctx.settings)
                row["hours"] += ((b - a).total_seconds() / 60 - int(sh["break_minutes"] or 0)) / 60
                cover_count[day.isoformat()][sh["id"]] = cover_count[day.isoformat()].get(sh["id"], 0) + 1
            row["cells"].append(cell)
        row["hours"] = round(row["hours"], 2)
        grid.append(row)
    return {"start": start.isoformat(), "end": end.isoformat(), "rows": grid, "today": business_today().isoformat(), "coverage": cover_count,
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
    dates = sorted(iso(dd, "date", True) for dd in dates)
    if b.get("preview"):        # what a long change would touch, before it is saved
        ctx = attendance.Context(dates[0], dates[-1], [get_emp(eid)])
        now = [ctx.scheduled(ctx.employees[0], labor.d(dd))[0] for dd in dates]
        want = int(sid) if sid not in (None, "", 0) else None
        usual = [ctx.usual(ctx.employees[0], labor.d(dd)) for dd in dates]
        changed = [(dd, x) for dd, x, u in zip(dates, now, usual) if (x["id"] if x else None) != ((u["id"] if u else None) if mode == "default" else want)]
        return {"changed": len(changed), "rest_days": sum(1 for _, x in changed if x is None), "past": sum(1 for dd, _ in changed if dd < business_today().isoformat())}
    for dd in dates:
        if mode == "default":
            db.x("DELETE FROM roster WHERE employee_id=? AND date=?", (eid, dd))
        else:
            if sid not in (None, "", 0) and int(sid) not in attendance.load_shifts():
                raise HTTPError(400, "شفت غير موجود")
            db.x("INSERT INTO roster(employee_id, date, shift_id, note, is_cover) VALUES (?,?,?,?,?) "
                 "ON CONFLICT(employee_id, date) DO UPDATE SET shift_id=excluded.shift_id, note=excluded.note, is_cover=excluded.is_cover",
                 (eid, dd, int(sid) if sid not in (None, "", 0) else None, s(b, "note", max_len=120), cover))
    db.audit(actor(req), "roster.set", "employee", eid, {"dates": dates, "shift_id": sid, "mode": mode, "cover": cover})
    return {"ok": True, "retro": payroll.retro_since(dates[0], actor(req), [eid]) if dates[0] < business_today().isoformat() else []}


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
    rec = attendance.compute([e], bday, bday)[e["id"]][0]
    if "missing_punch" not in rec["flags"]:     # the day is complete, so a request about its punches is answered
        db.x("UPDATE attendance_requests SET status='approved', decided_by=?, decided_at=? WHERE employee_id=? AND date=? AND status='pending' "
             "AND kind IN ('missing_in','missing_out','missing_both')", (actor(req), db.now_s(), e["id"], bday.isoformat()))
    return {"ok": True, "id": pid, "incomplete": "missing_punch" in rec["flags"], "retro": payroll.retro_check(e["id"], bday, actor(req))}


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
    """What still needs fixing: missing punches and unexplained absences since the open payroll began."""
    end = business_today() - timedelta(days=1)
    start = payroll.cycle_for(business_today())[0]
    prev = payroll.cycle_for(start - timedelta(days=1))
    run = db.q1("SELECT status FROM payroll_runs WHERE cycle_end=?", (prev[1].isoformat(),))
    if run and run["status"] == "draft":        # last month's pay is not settled yet, so its open days still matter
        start = prev[0]
    if req.query.get("days"):
        start = max(start, end - timedelta(days=int(num(req.query, "days", lo=1, hi=62)) - 1))
    emps = db.q("SELECT * FROM employees WHERE status='active' ORDER BY emp_no")
    asked = {(r["employee_id"], r["date"]): r for r in db.q("SELECT * FROM attendance_requests WHERE status='pending'")}
    items = []
    if end >= start:
        att = attendance.compute(emps, start, end)
        for e in emps:
            for r in att[e["id"]]:
                kind = None
                if "missing_punch" in r["flags"]:
                    kind = "missing_out" if r["in"] and not r["out"] else ("missing_in" if r["out"] and not r["in"] else "missing")
                elif r["status"] == "absent" and "confirmed" not in r["flags"]:
                    kind = "absent"
                if kind:
                    q = asked.get((e["id"], r["date"]))
                    items.append({"employee_id": e["id"], "name": e["name_ar"], "phone": e.get("phone"), "lang": e["lang"], "kind": kind,
                                  "request": {k: q[k] for k in ("id", "kind", "time", "time_out", "note")} if q else None, **r})
    return {"start": start.isoformat(), "end": end.isoformat(), "items": items, "pending_requests": len(asked)}


# ------------------------------------------------------- attendance corrections requested by staff
@route("GET", "/api/admin/attendance-requests", "admin")
def attendance_requests(req):
    status = req.query.get("status", "pending")
    rows = db.q("SELECT r.*, e.name_ar, e.emp_no, e.phone, e.lang FROM attendance_requests r JOIN employees e ON e.id=r.employee_id "
                + ("" if status == "all" else "WHERE r.status=? ") + "ORDER BY r.created_at DESC LIMIT 200",
                () if status == "all" else (status,))
    for r in rows:
        if r["status"] == "pending":
            r["day"] = day_facts(get_emp(r["employee_id"]), r)
    return {"requests": with_deciders(rows)}


def day_facts(e, r):
    """What the schedule and the punches say about the day an employee asks to correct."""
    day = labor.d(r["date"])
    before, rec = attendance.compute([e], day - timedelta(days=1), day)[e["id"]]
    out = {k: rec[k] for k in ("status", "shift_name", "start", "end", "in", "out", "punches", "late", "early")}
    # After midnight people name the wrong day: 01:05 on a rest day usually means the night before.
    t = r.get("time") or ""
    if r["kind"] == "missing_out" and t and t < "05:00" and not rec["start"] and before["start"]:
        out["maybe"] = {"date": before["date"], "shift_name": before["shift_name"], "in": before["in"], "out": before["out"]}
    return out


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
    if decision == "rejected":
        s(b, "note", True, 300)
    day = iso(b, "date") or r["date"]           # the night before, when he named the day after it
    if labor.d(day) not in (labor.d(r["date"]), labor.d(r["date"]) - timedelta(days=1)):
        raise HTTPError(400, "اليوم بعيد عن يوم الطلب")
    if decision == "approved":
        if r["kind"] != "excuse":
            times = [s(b, "time", max_len=5) or r["time"]]
            if r["kind"] == "missing_both":
                times.append(s(b, "time_out", max_len=5) or r["time_out"])
            for t in times:
                ts = correction_ts(day, hhmm(t, "time"), int(db.get_settings()["day_boundary_hour"]))
                db.x("INSERT INTO punches(pin, ts, source, note, created_by, created_at) VALUES (?,?,?,?,?,?) "
                     "ON CONFLICT(pin, ts) DO UPDATE SET deleted=0", (attendance.manual_pin(e), ts, "manual",
                                                                      f"طلب تصحيح #{r['id']}: {r['note'] or ''}"[:200], actor(req), db.now_s()))
        else:
            db.x("INSERT INTO attendance_overrides(employee_id, date, status, note, created_by, created_at) VALUES (?,?,?,?,?,?) "
                 "ON CONFLICT(employee_id, date) DO UPDATE SET status=excluded.status, note=excluded.note",
                 (e["id"], r["date"], "excused", (r["note"] or "عذر مقبول")[:200], actor(req), db.now_s()))
    db.x("UPDATE attendance_requests SET status=?, admin_note=?, decided_by=?, decided_at=? WHERE id=?",
         (decision, s(b, "note", max_len=300), actor(req), db.now_s(), r["id"]))
    db.audit(actor(req), f"attendance_request.{decision}", "attendance_request", r["id"], {"employee_id": e["id"], "date": day, "kind": r["kind"]})
    retro = payroll.retro_check(e["id"], day, actor(req)) if decision == "approved" else None
    rec = attendance.compute([e], day, day)[e["id"]][0]
    return {"ok": True, "retro": retro, "incomplete": decision == "approved" and r["kind"] != "excuse" and "missing_punch" in rec["flags"], "date": day}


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
    info["retro"] = payroll.retro_since(info["from"][:10], actor(req)) if added else []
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


def leave_effect(e, ltype, start, end, days):
    """What a leave does to pay and balance, in one sentence for the person deciding."""
    paid = labor.LEAVE_TYPES[ltype]["paid"]
    if paid == "none":
        daily = sum(payroll.salary_for(e, start).values()) / float(db.get_settings()["day_divisor"])
        return {"kind": "unpaid", "amount": payroll.r2(daily * days)}
    if ltype == "annual":
        bal = leave_balance(e, start)
        return {"kind": "balance", "after": round(bal["available"] - days, 2), "available": bal["available"]}
    return {"kind": "sick" if paid == "sick" else "paid"}


def leave_coverage(e, start, end):
    """Who is left on this employee's shift each day of a leave (first two weeks)."""
    a = max(labor.d(start), business_today())
    b = min(labor.d(end), a + timedelta(days=13))
    if b < a:
        return []
    ctx = attendance.Context(a, b, db.q("SELECT * FROM employees WHERE status='active' AND attendance_exempt=0"))
    out = []
    for day in labor.daterange(a, b):
        mine = ctx.scheduled(e, day)[0]
        if not mine:
            continue
        left = [x["name_ar"] for x in ctx.employees if x["id"] != e["id"] and (ctx.scheduled(x, day)[0] or {}).get("id") == mine["id"]
                and (x["id"], day.isoformat()) not in ctx.leaves]
        out.append({"date": day.isoformat(), "shift": mine["name"], "left": left})
    return out


@route("GET", "/api/admin/inbox", "admin")
def inbox(req):
    """Every kind of request in one answer, with the facts a decision depends on."""
    out = {**leaves(req), **attendance_requests(req), **swaps(req)}
    if not is_supervisor(req):
        out.update(advances(req))
    out.pop("types", None)
    return out


@route("GET", "/api/admin/leaves", "admin")
def leaves(req):
    status = req.query.get("status", "pending")
    rows = db.q("SELECT l.*, e.name_ar, e.emp_no, e.phone, e.lang FROM leave_requests l JOIN employees e ON e.id=l.employee_id "
                + ("" if status == "all" else "WHERE l.status=? ") + "ORDER BY l.created_at DESC LIMIT 300",
                () if status == "all" else (status,))
    for r in rows:
        r["type_ar"] = labor.LEAVE_TYPES.get(r["leave_type"], {}).get("ar", r["leave_type"])
        if r["status"] == "pending":
            e = get_emp(r["employee_id"])
            r["coverage"] = leave_coverage(e, r["start_date"], r["end_date"])
            if not is_supervisor(req):
                r["balance"] = leave_balance(e)["available"]
                r["effect"] = leave_effect(e, r["leave_type"], r["start_date"], r["end_date"], r["days"])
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


@route("GET", "/api/admin/leaves/effect", "admin")
def leave_effect_view(req):
    """The same sentence for a leave being typed or changed to another type."""
    e = get_emp(int(num(req.query, "employee_id", True)))
    ltype, start, end = s(req.query, "leave_type", True, 30), iso(req.query, "start_date", True), iso(req.query, "end_date", True)
    if ltype not in labor.LEAVE_TYPES or labor.d(end) < labor.d(start) or (labor.d(end) - labor.d(start)).days > 180:
        raise HTTPError(400, "راجع النوع والتواريخ")
    days = leave_days(ltype, start, end, e)
    return {"days": days, "coverage": leave_coverage(e, start, end), "effect": None if is_supervisor(req) else leave_effect(e, ltype, start, end, days)}


@route("POST", "/api/admin/leaves/{lid}/decide", "admin")
def leave_decide(req):
    b = req.json()
    lv = db.q1("SELECT * FROM leave_requests WHERE id=?", (int(req.params["lid"]),))
    if not lv:
        raise HTTPError(404, "الطلب غير موجود")
    decision = choice(b, "decision", ["approved", "rejected", "cancelled"])
    if decision == "approved" and lv["status"] != "pending":
        raise HTTPError(400, "الطلب مو معلّق")
    if decision != "approved":
        s(b, "note", True, 300)     # refusing or cancelling needs a reason, and the employee reads it
    ltype = lv["leave_type"]
    if decision == "approved" and b.get("leave_type") and b["leave_type"] != ltype:
        # The owner may approve as another type, e.g. an emergency leave taken from the annual balance.
        ltype = s(b, "leave_type", True, 30)
        days, _ = validate_leave(get_emp(lv["employee_id"]), ltype, lv["start_date"], lv["end_date"], exclude_id=lv["id"])
        db.x("UPDATE leave_requests SET leave_type=?, days=? WHERE id=?", (ltype, days, lv["id"]))
    db.x("UPDATE leave_requests SET status=?, admin_note=?, decided_by=?, decided_at=? WHERE id=?",
         (decision, s(b, "note", max_len=300), actor(req), db.now_s(), lv["id"]))
    db.audit(actor(req), f"leave.{decision}", "leave", lv["id"], {"type": ltype, "employee_id": lv["employee_id"], "start": lv["start_date"], "end": lv["end_date"]})
    retro = leave_retro(lv, actor(req)) if decision in ("approved", "cancelled") else []
    if decision == "rejected":      # a cancelled leave keeps its report: it may be asked for in an inspection
        delete_upload(lv["attachment"])
        db.x("UPDATE leave_requests SET attachment=NULL, attachment_orig=NULL WHERE id=?", (lv["id"],))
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
        a["payments"] = db.q("SELECT id, amount, date, note FROM advance_payments WHERE advance_id=? ORDER BY date, id", (a["id"],))
    return rows


@route("GET", "/api/admin/advances", "admin")
def advances(req):
    status = req.query.get("status", "pending")
    rows = db.q("SELECT a.*, e.name_ar, e.emp_no, e.phone, e.lang FROM advances a "
                "JOIN employees e ON e.id=a.employee_id " + ("" if status == "all" else "WHERE a.status=? ")
                + "ORDER BY a.created_at DESC LIMIT 300", () if status == "all" else (status,))
    for a in rows:
        a["gross"] = labor.round2(sum(payroll.salary_for(get_emp(a["employee_id"]), db.today()).values()))
        a["balance"] = payroll.advance_balance(a) if a["status"] in ("approved", "paid_off") else None
        a["taken"] = db.q1("SELECT COUNT(*) n FROM advance_deductions WHERE advance_id=?", (a["id"],))["n"]
        a["outstanding"] = labor.round2(sum(payroll.advance_balance(x) for x in db.q(
            "SELECT * FROM advances WHERE employee_id=? AND status='approved'", (a["employee_id"],))))
    cstart, cend = payroll.cycle_for(business_today())
    cycles = [cend]
    while len(cycles) < 6:
        cycles.append(payroll.cycle_for(cycles[-1] + timedelta(days=1))[1])
    st = db.get_settings()
    return {"advances": with_deciders(rows), "next_cycle_end": cend.isoformat(), "max_no_consent_pct": st["max_loan_deduction_pct"],
            "max_total_pct": st["max_total_deduction_pct"],
            "cycles": [{"end": c.isoformat(), "pay_date": payroll.pay_date_for(c, st)} for c in cycles]}


def check_installment(e, inst):
    """Half the wage is the most that may be taken from one salary (Art. 93)."""
    gross = sum(payroll.salary_for(e, db.today()).values())
    if inst > gross * float(db.get_settings()["max_total_deduction_pct"]) / 100 + 0.005:
        raise HTTPError(400, f"القسط {inst:,.2f} أكثر من نصف راتبه ({gross:,.2f}). قسّمه على أشهر أكثر (المادة 93)")


@route("POST", "/api/admin/advances", "admin")
def advance_create(req):
    b = req.json()
    e = get_emp(int(num(b, "employee_id", True)))
    amount = num(b, "amount", True, lo=1, hi=500000)
    months = int(num(b, "months", default=1, lo=1, hi=36))
    start_cycle = iso(b, "start_cycle") or payroll.cycle_for(business_today())[1].isoformat()
    start_cycle = payroll.cycle_by_end(start_cycle)[1].isoformat()
    inst = num(b, "monthly_installment", default=round(amount / months, 2), lo=1)
    check_installment(e, inst)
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
        check_installment(get_emp(a["employee_id"]), inst)
        start_cycle = payroll.cycle_by_end(iso(b, "start_cycle") or payroll.cycle_for(business_today())[1].isoformat())[1]
        consented = a["amount"] / max(a["months"], 1)
        consent = a["employee_consent"] if inst <= consented + 0.01 else 0  # consent covered the requested terms only
        db.x("UPDATE advances SET status='approved', approved_amount=?, monthly_installment=?, start_cycle=?, admin_note=?, "
             "decided_by=?, decided_at=?, employee_consent=? WHERE id=?",
             (amount, inst, start_cycle.isoformat(), s(b, "note", max_len=300), actor(req), db.now_s(), consent, a["id"]))
    else:
        db.x("UPDATE advances SET status='rejected', admin_note=?, decided_by=?, decided_at=? WHERE id=?",
             (s(b, "note", True, 300), actor(req), db.now_s(), a["id"]))
    db.audit(actor(req), f"advance.{decision}", "advance", a["id"], {"employee_id": a["employee_id"], "amount": a["amount"]})
    return {"ok": True}


@route("PUT", "/api/admin/advances/{aid}", "admin")
def advance_edit(req):
    """Change the instalment or the first payroll of an approved advance, record a cash repayment, or cancel one nothing was taken from."""
    b = req.json()
    a = db.q1("SELECT * FROM advances WHERE id=?", (int(req.params["aid"]),))
    if not a or a["status"] not in ("approved", "paid_off"):
        raise HTTPError(400, "السلفة مو معتمدة")
    what = choice(b, "do", ["installment", "cash", "cancel"])
    bal = payroll.advance_balance(a)
    log = {"employee_id": a["employee_id"], "do": what}
    if what == "installment":
        inst = num(b, "monthly_installment", True, lo=1, hi=500_000)
        check_installment(get_emp(a["employee_id"]), inst)
        consent = a["employee_consent"] if inst <= float(a["monthly_installment"] or 0) + 0.01 else (1 if b.get("consent") else 0)
        start = payroll.cycle_by_end(iso(b, "start_cycle") or a["start_cycle"])[1].isoformat()
        db.x("UPDATE advances SET monthly_installment=?, start_cycle=?, employee_consent=? WHERE id=?", (inst, start, consent, a["id"]))
        log["installment"] = inst
    elif what == "cash":
        amount = num(b, "amount", True, lo=1, hi=500_000)
        if amount > bal + 0.005:
            raise HTTPError(400, f"المتبقي {bal:,.2f} فقط")
        db.x("INSERT INTO advance_payments(advance_id, amount, date, note, created_by, created_at) VALUES (?,?,?,?,?,?)",
             (a["id"], payroll.r2(amount), iso(b, "date") or db.today().isoformat(), s(b, "note", max_len=200), actor(req), db.now_s()))
        if bal - amount < 0.005:
            db.x("UPDATE advances SET status='paid_off' WHERE id=?", (a["id"],))
        log["amount"] = amount
    else:
        if db.q1("SELECT 1 FROM advance_deductions WHERE advance_id=? UNION SELECT 1 FROM advance_payments WHERE advance_id=?", (a["id"], a["id"])):
            raise HTTPError(400, "انسدد جزء من السلفة، فما تنلغي. سدد الباقي نقدًا أو عدّل القسط")
        db.x("UPDATE advances SET status='cancelled', admin_note=? WHERE id=?", (s(b, "note", True, 300), a["id"]))
    db.audit(actor(req), "advance.edit", "advance", a["id"], log)
    return {"ok": True}


# ----------------------------------------------------------------- swaps
@route("GET", "/api/admin/swaps", "admin")
def swaps(req):
    rows = db.q("SELECT w.*, a.name_ar requester, b.name_ar target, a.phone, a.lang, b.phone target_phone, b.lang target_lang FROM swap_requests w "
                "JOIN employees a ON a.id=w.requester_id JOIN employees b ON b.id=w.target_id "
                "ORDER BY w.created_at DESC LIMIT 200")
    for w in rows:
        if w["status"].startswith("pending"):
            w["shifts"] = swap_shifts(w)
    return {"swaps": with_deciders(rows)}


def swap_shifts(w):
    """The shift each of the two has on that day: approving gives each one the other's."""
    day = labor.d(w["date"])
    a, b = get_emp(w["requester_id"]), get_emp(w["target_id"])
    ctx = attendance.Context(day, day, [a, b])
    out = {}
    for key, e in (("requester", a), ("target", b)):
        sh = ctx.scheduled(e, day)[0]
        st, en = attendance.shift_times(sh, day, ctx.settings) if sh else (None, None)
        out[key] = {"id": sh["id"], "name": sh["name"], "name_en": sh["name_en"], "start": st, "end": en} if sh else None
    return out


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
    note = s(b, "note", decision == "rejected", 300)
    if decision == "approved":
        apply_swap(w, actor(req))
    db.x("UPDATE swap_requests SET status=?, admin_note=?, decided_at=?, decided_by=? WHERE id=?",
         (decision, note, db.now_s(), actor(req), w["id"]))
    db.audit(actor(req), f"swap.{decision}", "swap", w["id"], {"requester": w["requester_id"], "target": w["target_id"], "date": w["date"]})
    past = decision == "approved" and w["date"] < business_today().isoformat()
    return {"ok": True, "retro": payroll.retro_since(w["date"], actor(req), [w["requester_id"], w["target_id"]]) if past else []}


# ------------------------------------------------------------- documents
DOC_TYPES = {"iqama": "الإقامة", "national_id": "الهوية الوطنية", "passport": "الجواز", "health_card": "الشهادة الصحية",
             "contract": "عقد العمل", "medical_insurance": "التأمين الطبي", "work_permit": "رخصة العمل", "other": "أخرى"}


@route("GET", "/api/admin/documents", "admin")
def documents(req):
    rows = latest_documents()
    t = db.today()
    for r in rows:
        r["days_left"] = (labor.d(r["expiry_date"]) - t).days if r["expiry_date"] else None
        r["type_ar"] = DOC_TYPES.get(r["doc_type"], r["doc_type"])
    have = {}
    for r in rows:
        have.setdefault(r["employee_id"], set()).add(r["doc_type"])
    lacking = [{"employee_id": e["id"], "name_ar": e["name_ar"], "missing": missing_docs(e, have.get(e["id"], ()))}
               for e in db.q("SELECT id, name_ar, is_saudi FROM employees WHERE status='active' ORDER BY emp_no")]
    return {"documents": rows, "types": DOC_TYPES, "missing": [x for x in lacking if x["missing"]]}


def check_document(dtype, b, has_file):
    issue, expiry = iso(b, "issue_date"), iso(b, "expiry_date")
    if dtype in NEEDED_DOCS and not expiry:
        raise HTTPError(400, f"اكتب تاريخ انتهاء {NEEDED_DOCS[dtype]} عشان ننبهك قبله")
    if issue and expiry and expiry < issue:
        raise HTTPError(400, "تاريخ الانتهاء قبل تاريخ الإصدار")
    if not (has_file or expiry or s(b, "number", max_len=60)):
        raise HTTPError(400, "اكتب رقم الوثيقة أو تاريخ انتهائها، أو أرفق صورتها")


@route("POST", "/api/admin/documents", "admin")
def document_create(req):
    b = req.json()
    e = get_emp(int(num(b, "employee_id", True)))
    dtype = choice(b, "doc_type", list(DOC_TYPES))
    check_document(dtype, b, b.get("file"))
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
    check_document(choice(b, "doc_type", list(DOC_TYPES), doc["doc_type"]), b, b.get("file") or doc["file_name"])
    stored, orig = save_upload(b.get("file")) if b.get("file") else (doc["file_name"], doc["file_orig"])
    if b.get("file") and doc["file_name"]:
        delete_upload(doc["file_name"])
    db.x("UPDATE documents SET doc_type=?, number=?, issue_date=?, expiry_date=?, file_name=?, file_orig=?, note=? WHERE id=?",
         (choice(b, "doc_type", list(DOC_TYPES), doc["doc_type"]), s(b, "number", max_len=60), iso(b, "issue_date"),
          iso(b, "expiry_date"), stored, orig, s(b, "note", max_len=300), did))
    db.audit(actor(req), "document.update", "document", did, {"employee_id": doc["employee_id"], "type": doc["doc_type"]})
    return {"ok": True}


@route("DELETE", "/api/admin/documents/{did}", "admin")
def document_delete(req):
    did = int(req.params["did"])
    doc = db.q1("SELECT * FROM documents WHERE id=?", (did,))
    if not doc:
        raise HTTPError(404, "غير موجود")
    delete_upload(doc["file_name"])
    db.x("DELETE FROM documents WHERE id=?", (did,))
    db.audit(actor(req), "document.delete", "document", did, {"employee_id": doc["employee_id"], "type": doc["doc_type"]})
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
    runs = db.q("SELECT id, cycle_start, cycle_end, pay_date, status, totals, computed_at, approved_at, published_at, paid_at "
                "FROM payroll_runs ORDER BY cycle_end DESC")
    for r in runs:
        t = r["totals"] = json.loads(r["totals"] or "{}")
        # What the month costs the café: the transfer, what was held back for GOSI and advances, and its own GOSI share.
        t["cost"] = payroll.r2((t.get("net") or 0) + (t.get("gosi_employee") or 0) + (t.get("gosi_employer") or 0) + (t.get("advance") or 0))
    return {"current": {"start": cstart.isoformat(), "end": cend.isoformat()},
            "previous": {"start": pstart.isoformat(), "end": pend.isoformat()}, "runs": runs,
            "approver_id": (payroll.approver() or {}).get("id")}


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
                              "WHERE a.cycle_end=? AND a.void IS NULL ORDER BY a.id", (run["cycle_end"],))
    run["waived"] = db.q("SELECT a.*, e.name_ar FROM pay_adjustments a JOIN employees e ON e.id=a.employee_id "
                         "WHERE a.cycle_end=? AND a.void='waived' ORDER BY a.id", (run["cycle_end"],))
    run["checks"] = payroll.checks(run) if run["status"] in ("draft", "submitted") else []
    run["names"] = {f"admin:{u['username']}": u["name"] or u["username"] for u in db.q("SELECT username, name FROM admins")}
    back = db.q1("SELECT created_at, note, lines FROM payroll_versions WHERE run_id=? AND status='returned' ORDER BY id DESC LIMIT 1", (run["id"],))
    run["returned"] = {"at": back["created_at"], "note": back["note"], "net": {x["employee_id"]: x["net"] for x in json.loads(back["lines"])}} if back else None
    run["finished"] = db.today().isoformat() > run["cycle_end"]
    prev = db.q1("SELECT id, pay_date, totals FROM payroll_runs WHERE cycle_end < ? AND status IN ('approved','published') ORDER BY cycle_end DESC LIMIT 1", (run["cycle_end"],))
    run["previous"] = {"pay_date": prev["pay_date"], "net": json.loads(prev["totals"])["net"], "lines": {
        r["employee_id"]: r["net"] for r in db.q("SELECT employee_id, net FROM payroll_lines WHERE run_id=?", (prev["id"],))}} if prev else None
    run["versions"] = [{**v, "totals": json.loads(v["totals"] or "{}")} for v in db.q(
        "SELECT id, status, totals, created_at, created_by FROM payroll_versions WHERE run_id=? AND status<>'returned' ORDER BY id DESC", (run["id"],))]
    run.pop("rules", None)
    ap = payroll.approver()
    run["approver"] = {"id": ap["id"], "name": payroll.user_name(ap), "active": bool(ap["active"]), "me": ap["id"] == req.user["id"]} if ap else None
    run["changed"] = payroll.changed_since(run) if run["status"] == "submitted" else []
    return run


@route("POST", "/api/admin/payroll/runs/{rid}/{action}", "admin")
def payroll_action(req):
    rid = int(req.params["rid"])
    b, who, u = req.json(), actor(req), req.user
    early = b.get("early") is True
    fn = {"submit": lambda: payroll.submit_run(rid, who, u, early, s(b, "note", max_len=300)),
          "return": lambda: payroll.return_run(rid, who, u, s(b, "note", max_len=500)),
          "approve": lambda: payroll.approve_run(rid, who, u, s(b, "seen", max_len=30), early),
          "paid": lambda: payroll.mark_paid(rid, who, u, day=iso(b, "date")), "unpaid": lambda: payroll.mark_paid(rid, who, u, False),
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
    run = db.q1("SELECT cycle_end, status FROM payroll_runs WHERE id=?", (rid,))
    if not run:
        raise HTTPError(404, "غير موجود")
    if run["status"] not in ("approved", "published"):
        raise HTTPError(400, "ملف التحويل يطلع بعد اعتماد المسير")
    db.audit(actor(req), "payroll.export", "payroll_run", rid, {"format": "csv"})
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
        if overrides[field]:
            overrides[field]["note"] = s(o, "note", max_len=200)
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
        line = payroll.save_line(rid, eid, overrides, items, s(b, "note", max_len=200), actor(req), ot_items, b.get("ot_reset") is True,
                                 s(b, "seen", max_len=20))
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
    # A net that was fixed by hand does not move with a bonus: say whose.
    fixed = [r["name_ar"] for r in db.q("SELECT o.employee_id, e.name_ar FROM pay_overrides o JOIN employees e ON e.id=o.employee_id "
                                        "WHERE o.cycle_end=? AND o.field='net'", (cend,)) if r["employee_id"] in ids]
    with db.tx():
        for eid in ids:
            aid = db.conn().execute("INSERT INTO pay_adjustments(employee_id, cycle_end, kind, amount, note, category, created_by, created_at) "
                                    "VALUES (?,?,?,?,?,?,?,?)", (eid, cend, it["kind"], it["amount"], it["note"], it["category"],
                                                                actor(req), db.now_s())).lastrowid
    db.audit(actor(req), "pay_adjustment.create", "pay_adjustment", aid, {"employee_ids": ids, "kind": it["kind"], "amount": it["amount"], "note": it["note"]})
    return {"ok": True, "id": aid, "count": len(ids), "fixed_net": fixed}


@route("DELETE", "/api/admin/pay-adjustments/{aid}", "admin")
def pay_adjust_delete(req):
    a = db.q1("SELECT * FROM pay_adjustments WHERE id=?", (int(req.params["aid"]),))
    if not a:
        raise HTTPError(404, "غير موجود")
    run = db.q1("SELECT status FROM payroll_runs WHERE cycle_end=?", (a["cycle_end"],))
    if run and run["status"] != "draft":
        raise HTTPError(400, payroll.locked(run["status"]))
    with db.tx():
        payroll.drop_adjustment(a)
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
            "annual_leave_basis": str, "adms_lock_ip": bool, "max_advance_salaries": float}
LIMITS = {"cycle_start_day": (1, 28), "pay_day": (1, 31), "day_divisor": (28, 31), "std_daily_hours": (4, 12),
          "day_boundary_hour": (0, 8), "grace_late_minutes": (0, 120), "grace_early_minutes": (0, 120),
          "ot_after_shift_min_minutes": (0, 240), "doc_alert_days": (1, 365), "contract_alert_days": (1, 365),
          "adms_timezone": (-12, 14), "daily_max_hours": (6, 12), "weekly_max_hours": (30, 60),
          "ramadan_daily_hours": (4, 8), "ramadan_weekly_hours": (20, 48), "max_advance_salaries": (0.1, 3)}


@route("GET", "/api/admin/settings", "admin")
def settings_get(req):
    st = db.get_settings()
    st.pop("bridge_token", None)
    return {"settings": st, "leave_types": labor.LEAVE_TYPES, "end_reasons": labor.END_REASONS, "doc_types": DOC_TYPES}


@route("PUT", "/api/admin/settings", "admin")
def settings_put(req):
    owner_only(req)
    b = req.json()
    changed, cur = {}, db.get_settings()
    # These decide how days fall into cycles and what a day is worth. Once a payroll exists they would rewrite it.
    if db.q1("SELECT 1 FROM payroll_runs LIMIT 1"):
        for k, ar in (("cycle_start_day", "يوم بداية الدورة"), ("day_divisor", "قسمة الراتب على الأيام"),
                      ("std_daily_hours", "ساعات اليوم المعتمدة"), ("day_boundary_hour", "بداية يوم العمل")):
            if k in b and abs(num(b, k, True) - float(cur[k])) > 1e-9:
                raise HTTPError(400, f"«{ar}» ما يتغير بعد ما انحسب أول مسير، لأنه يغيّر رواتب محسوبة")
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
        if v != cur.get(k):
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
        if g != cur["gosi"]:
            db.set_setting("gosi", g)
            changed["gosi"] = g
    if "payroll_approver" in b:
        aid = int(num(b, "payroll_approver", default=0)) or None
        if aid and not db.q1("SELECT 1 FROM admins WHERE id=? AND active=1 AND role IN ('owner','admin')", (aid,)):
            raise HTTPError(400, "اللي يوافق على المسير لازم يكون مدير أو مالك وحسابه شغال")
        if aid != cur.get("payroll_approver"):
            db.set_setting("payroll_approver", aid)
            changed["payroll_approver"] = aid
    changed.update(_mobile_punch_settings(b))
    if changed:
        db.audit(actor(req), "settings.update", details=changed)
    return {"ok": True, "changed": list(changed)}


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
    aid = db.x("INSERT INTO announcements(title, body, title_en, body_en, created_at) VALUES (?,?,?,?,?)",
               (s(b, "title", True, 120), s(b, "body", max_len=2000), s(b, "title_en", max_len=120), s(b, "body_en", max_len=2000), db.now_s()))
    db.audit(actor(req), "announcement.create", "announcement", aid)
    return {"ok": True, "id": aid}


@route("DELETE", "/api/admin/announcements/{aid}", "admin")
def ann_delete(req):
    db.x("DELETE FROM announcements WHERE id=?", (int(req.params["aid"]),))
    db.audit(actor(req), "announcement.delete", "announcement", req.params["aid"])
    return {"ok": True}


@route("GET", "/api/admin/audit", "admin")
def audit_list(req):
    """The activity log as sentences, newest first; `employee_id` narrows it to one person, `before` pages back."""
    from . import activity
    eid = int(num(req.query, "employee_id", default=0)) or None
    before = int(num(req.query, "before", default=0)) or None
    return activity.page(eid, before)


# ------------------------------------------------------- reports
@route("GET", "/api/admin/reports/cycle", "admin")
def report_cycle(req):
    from . import reports
    return reports.cycle(iso(req.query, "cycle_end") or business_today().isoformat())


@route("GET", "/api/admin/reports/cycle.{ext}", "admin")
def report_cycle_file(req):
    from . import reports
    if req.params["ext"] != "xlsx":
        raise HTTPError(404, "غير موجود")
    end = iso(req.query, "cycle_end") or business_today().isoformat()
    db.audit(actor(req), "report.export", "report", "cycle", {"end": end})
    return xlsx_file(reports.cycle_xlsx(end), f"ملخص دورة ملفى {end}", "malfa-cycle")


@route("GET", "/api/admin/reports/inspection.{ext}", "admin")
def report_inspection(req):
    """Attendance, deductions and leave for a period: what a labour inspector asks to see."""
    from . import reports
    if req.params["ext"] != "xlsx":
        raise HTTPError(404, "غير موجود")
    start, end = iso(req.query, "start", True), iso(req.query, "end", True)
    if not 0 <= (labor.d(end) - labor.d(start)).days <= 366:
        raise HTTPError(400, "المدة من يوم إلى سنة")
    db.audit(actor(req), "report.export", "report", "inspection", {"start": start, "end": end})
    return xlsx_file(reports.inspection_xlsx(start, end), f"ملف التفتيش ملفى {start} إلى {end}", "malfa-inspection")


def xlsx_file(data, name, ascii_name):
    from urllib.parse import quote
    return Response(data, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={
        "Content-Disposition": f"attachment; filename={ascii_name}.xlsx; filename*=UTF-8''{quote(name)}.xlsx"})
