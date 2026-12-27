"""Employee site API (/api/portal/...). Every endpoint returns only the signed-in employee's own data."""
import json
import math
import re
from datetime import timedelta

from . import attendance, db, labor, payroll, push, security
from .api_admin import (DOC_TYPES, business_today, file_response, get_emp, leave_balance, salary_certificate, save_upload,
                        validate_leave)
from .web import HTTPError, iso, num, route, s


def me_actor(req):
    return f"employee:{req.user['emp_no']}"


@route("POST", "/api/portal/login")
def login(req):
    b = req.json()
    ident = s(b, "login", True, 40)
    norm = re.sub(r"\D", "", ident)
    ipkey = f"emp-ip:{req.ip}"
    if security.ip_throttle.blocked(ipkey):
        raise HTTPError(429, "محاولات كثيرة. حاول بعد شوي | Too many attempts, try again later")
    e = db.q1("SELECT * FROM employees WHERE status='active' AND (emp_no=? OR (phone IS NOT NULL AND phone<>'' AND "
              "(replace(replace(phone,' ',''),'+','')=? OR (length(?) >= 9 AND substr(replace(phone,' ',''),-9)=substr(?, -9)))))",
              (ident, norm or "x", norm, norm or "x"))
    # Lock per employee (not per typed text), so prefixes or other spellings cannot get around it.
    key = f"emp:{e['id']}" if e else f"emp-unknown:{norm or ident.lower()}"
    left = security.throttle.blocked(key)
    if left:
        raise HTTPError(429, f"محاولات كثيرة. حاول بعد {left // 60 + 1} دقيقة | Too many attempts, try again in {left // 60 + 1} min")
    if not e:
        security.burn_time(str(b.get("pin") or ""))
    if not e or not security.verify_secret(str(b.get("pin") or ""), e["pin_hash"]):
        security.throttle.fail(key)
        security.ip_throttle.fail(ipkey)
        tries = security.throttle.left(key)
        if tries <= 0:
            raise HTTPError(429, "الرمز غير صحيح، وتقفل الدخول 15 دقيقة. إذا نسيته اطلب من الإدارة رمز جديد | "
                                 "Wrong PIN, and sign-in is locked for 15 minutes. If you forgot it, ask the manager for a new one")
        more = ("", "") if tries > 2 else (". باقي لك محاولة وحدة، بعدها يتقفل الدخول 15 دقيقة", ". 1 try left, then sign-in locks for 15 minutes") if tries == 1 \
            else (". باقي لك محاولتين، بعدها يتقفل الدخول 15 دقيقة", ". 2 tries left, then sign-in locks for 15 minutes")
        raise HTTPError(401, f"الرقم أو الرمز غير صحيح{more[0]} | Wrong number or PIN{more[1]}")
    security.throttle.ok(key)
    req.cookie("mhr_emp", security.create_session("employee", e["id"]), security.SESSION_HOURS["employee"] * 3600)
    db.audit(f"employee:{e['emp_no']}", "portal.login", "employee", e["id"], {"ip": req.ip})
    return {"ok": True, "must_change_pin": bool(e["must_change_pin"]), "lang": e["lang"]}


@route("POST", "/api/portal/logout", "employee")
def logout(req):
    security.end_session(req.cookies.get("mhr_emp"))
    req.cookie("mhr_emp", "", 0)
    return {"ok": True}


@route("GET", "/api/portal/me", "employee")
def me(req):
    e = req.user
    st = db.get_settings()
    return {"id": e["id"], "emp_no": e["emp_no"], "name_ar": e["name_ar"], "name_en": e["name_en"],
            "job_title": e["job_title"], "job_title_en": e.get("job_title_en"), "lang": e["lang"], "must_change_pin": bool(e["must_change_pin"]),
            "gender": e["gender"], "hire_date": e["hire_date"], "privacy_ack": bool(e.get("privacy_ack")),
            "company_ar": st["company_name_ar"], "company_en": st["company_name_en"], "push": push.available()}


@route("POST", "/api/portal/pin", "employee")
def change_pin(req):
    b = req.json()
    first = bool(req.user["must_change_pin"])       # he typed the temporary PIN a moment ago to get here
    if not first and not security.verify_secret(str(b.get("current") or ""), req.user["pin_hash"]):
        raise HTTPError(400, "الرمز الحالي غير صحيح | Current PIN is wrong")
    new = str(b.get("new") or "")
    if re.fullmatch(r"\d{6}", new) and security.verify_secret(new, req.user["pin_hash"]):
        raise HTTPError(400, "اختر رمز غير الرمز اللي عندك | Choose a PIN different from the one you were given")
    if not re.fullmatch(r"\d{6}", new):
        raise HTTPError(400, "الرمز لازم يكون 6 أرقام | PIN must be 6 digits")
    if len(set(new)) == 1 or new in ("123456", "654321"):
        raise HTTPError(400, "اختر رمز أصعب | Choose a less obvious PIN")
    db.x("UPDATE employees SET pin_hash=?, must_change_pin=0 WHERE id=?", (security.hash_secret(new), req.user["id"]))
    security.end_other_sessions("employee", req.user["id"], req.cookies.get("mhr_emp"))
    db.audit(me_actor(req), "portal.pin_change", "employee", req.user["id"])
    return {"ok": True}


@route("POST", "/api/portal/privacy-ack", "employee")
def privacy_ack(req):
    db.x("UPDATE employees SET privacy_ack=? WHERE id=?", (db.now_s(), req.user["id"]))
    db.audit(me_actor(req), "portal.privacy_ack", "employee", req.user["id"])
    return {"ok": True}


@route("GET", "/api/portal/certificate", "employee")
def certificate(req):
    db.audit(me_actor(req), "portal.salary_certificate", "employee", req.user["id"])
    return salary_certificate(req.user)


def upload_quota(eid):
    n = db.q1("SELECT (SELECT COUNT(*) FROM leave_requests WHERE employee_id=? AND attachment IS NOT NULL AND created_at >= ?) + "
              "(SELECT COUNT(*) FROM attendance_requests WHERE employee_id=? AND attachment IS NOT NULL AND created_at >= ?) n",
              (eid, db.today().isoformat(), eid, db.today().isoformat()))["n"]
    if n >= 10:
        raise HTTPError(429, "وصلت حد المرفقات اليوم | Daily attachment limit reached")


@route("GET", "/api/portal/attendance-requests", "employee")
def my_corrections(req):
    return {"requests": db.q("SELECT id, date, kind, time, time_out, note, status, admin_note, created_at FROM attendance_requests "
                             "WHERE employee_id=? ORDER BY created_at DESC LIMIT 50", (req.user["id"],))}


@route("POST", "/api/portal/attendance-requests", "employee")
def request_correction(req):
    """The employee asks to fix a day: forgot to punch in/out, or an excuse for being absent or late."""
    b = req.json()
    e = req.user
    day = iso(b, "date", True)
    if labor.d(day) > business_today() or labor.d(day) < business_today() - timedelta(days=45):
        raise HTTPError(400, "اختر يوم من آخر 45 يوم | Pick a day within the last 45 days")
    kind = b.get("kind")
    if kind not in ("missing_in", "missing_out", "missing_both", "excuse"):
        raise HTTPError(400, "نوع الطلب غير صالح | Invalid request type")
    t, t2 = None, None
    ok = lambda v: re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v)
    if kind != "excuse":
        t = str(b.get("time") or "")
        t2 = str(b.get("time_out") or "") if kind == "missing_both" else None
        if not ok(t) or (t2 is not None and not ok(t2)):
            raise HTTPError(400, "اكتب الوقت | Enter the time")
    if db.q1("SELECT id FROM attendance_requests WHERE employee_id=? AND date=? AND kind=? AND status='pending'", (e["id"], day, kind)):
        raise HTTPError(400, "عندك طلب مشابه قيد المراجعة | You already sent this request")
    if b.get("file"):
        upload_quota(e["id"])
    stored, orig = save_upload(b.get("file"))
    rid = db.x("INSERT INTO attendance_requests(employee_id, date, kind, time, time_out, note, attachment, attachment_orig, status, created_at) "
               "VALUES (?,?,?,?,?,?,?,?,?,?)", (e["id"], day, kind, t, t2, s(b, "note", max_len=300), stored, orig, "pending", db.now_s()))
    db.audit(me_actor(req), "attendance_request.create", "attendance_request", rid, {"date": day, "kind": kind})
    return {"ok": True, "id": rid}


@route("POST", "/api/portal/attendance-requests/{rid}/cancel", "employee")
def cancel_correction(req):
    r = db.q1("SELECT * FROM attendance_requests WHERE id=? AND employee_id=? AND status='pending'", (int(req.params["rid"]), req.user["id"]))
    if not r:
        raise HTTPError(400, "الطلب غير متاح | Request not available")
    db.x("UPDATE attendance_requests SET status='cancelled' WHERE id=?", (r["id"],))
    return {"ok": True}


@route("POST", "/api/portal/lang", "employee")
def set_lang(req):
    lang = req.json().get("lang")
    if lang not in ("ar", "en"):
        raise HTTPError(400, "bad lang")
    db.x("UPDATE employees SET lang=? WHERE id=?", (lang, req.user["id"]))
    return {"ok": True}


def shift_brief(sh):
    return {"id": sh["id"], "name": sh["name"], "name_en": sh["name_en"], "color": sh["color"]} if sh else None


@route("GET", "/api/portal/home", "employee")
def home(req):
    e = req.user
    bday = business_today()
    cstart, cend = payroll.cycle_for(bday)
    days = attendance.compute([e], cstart, min(cend, bday))[e["id"]]
    for d_ in days:
        staff_view(d_)
    today_rec = days[-1] if days and days[-1]["date"] == bday.isoformat() else None
    ctx = attendance.Context(bday, bday + timedelta(days=6), [e])
    upcoming = []
    for day in labor.daterange(bday, bday + timedelta(days=6)):
        sh, _, _ = ctx.scheduled(e, day)
        lv = ctx.leaves.get((e["id"], day.isoformat()))
        st = en = None
        if sh:
            st, en = attendance.shift_times(sh, day, ctx.settings)
        upcoming.append({"date": day.isoformat(), "shift": shift_brief(sh), "start": st, "end": en,
                         "leave": lv["leave_type"] if lv else None, "holiday": ctx.holidays.get(day.isoformat())})
    st = db.get_settings()
    docs = []
    for d_ in db.q("SELECT * FROM documents WHERE employee_id=? AND expiry_date IS NOT NULL AND expiry_date<>''", (e["id"],)):
        left = (labor.d(d_["expiry_date"]) - db.today()).days
        if left <= int(st["doc_alert_days"]):
            docs.append({"type": d_["doc_type"], "type_ar": DOC_TYPES.get(d_["doc_type"]), "expiry_date": d_["expiry_date"],
                         "days_left": left})
    return {"date": bday.isoformat(), "today": today_rec, "upcoming": upcoming,
            "cycle": {"start": cstart.isoformat(), "end": cend.isoformat(), "pay_date": payroll.pay_date_for(cend, st),
                      "summary": staff_summary(days, st)},
            "leave": leave_balance(e), 
            "mobile_punch": mobile_status(e, st, today_rec),
            "news": news(e, days, docs), "today_shift_id": today_rec["shift_id"] if today_rec else None}


def staff_summary(days, st):
    """The same minutes payroll deducts, so the attendance page and the payslip never disagree."""
    sm = attendance.summarize(days)
    counted = [r for r in days if "missing_punch" not in r["flags"] and not r["cover"]]
    sm["late"] = sum(r["late"] for r in counted) if st["late_deduction"] else 0
    sm["early"] = sum(r["early"] for r in counted) if st["early_leave_deduction"] else 0
    return sm


NEWS_DAYS = 14


def news(e, days=(), docs=()):
    """One list for the home page: what waits for him first, then what was decided or changed. Each item has a key; a key he
    has put away does not come back, on any of his phones."""
    eid, act, out = e["id"], [], []
    seen = (db.now() - timedelta(days=NEWS_DAYS)).strftime(attendance.FMT)
    away = {r["key"] for r in db.q("SELECT key FROM news_seen WHERE employee_id=?", (eid,))}
    today = business_today().isoformat()
    # waits for him: these stay until he does something about them
    sent = {r["date"] for r in db.q("SELECT date FROM attendance_requests WHERE employee_id=? AND status='pending'", (eid,))}
    from .api_admin import swap_shifts
    for w in db.q("SELECT w.*, a.name_ar requester_ar, a.name_en requester_en FROM swap_requests w JOIN employees a ON a.id=w.requester_id "
                  "WHERE w.target_id=? AND w.status='pending_colleague' AND w.date>=? ORDER BY w.date", (eid, today)):
        sh = swap_shifts(w)
        act.append({"kind": "swap_ask", "key": f"ask:{w['id']}", "id": w["id"], "date": w["date"], "note": w["note"], "requester_ar": w["requester_ar"],
                    "requester_en": w["requester_en"], "mine": sh["target"], "theirs": sh["requester"]})
    for r in days:
        if "missing_punch" in r["flags"] and r["date"] < today and r["date"] not in sent:
            act.append({"kind": "missing", "key": f"missing:{r['date']}", "day": r})
    # decided or changed
    for r in db.q("SELECT id, leave_type, start_date, end_date, status, admin_note, decided_at at FROM leave_requests WHERE employee_id=? AND decided_at > ? "
                  "AND decided_by LIKE 'admin:%' AND status IN ('approved','rejected','cancelled')", (eid, seen)):
        out.append({"kind": "leave", "key": f"leave:{r['id']}:{r['status']}", **r})
    for r in db.q("SELECT id, date, kind req_kind, time, time_out, status, admin_note, decided_at at FROM attendance_requests WHERE employee_id=? AND decided_at > ? "
                  "AND status IN ('approved','rejected')", (eid, seen)):
        out.append({"kind": "correction", "key": f"fix:{r['id']}:{r['status']}", **r})
    for r in db.q("SELECT id, amount, approved_amount, monthly_installment, status, admin_note, decided_at at FROM advances WHERE employee_id=? AND decided_at > ? "
                  "AND status IN ('approved','rejected','cancelled')", (eid, seen)):
        out.append({"kind": "advance", "key": f"adv:{r['id']}:{r['status']}", **r})
    for r in db.q("SELECT w.id, w.date, w.status, w.admin_note, w.decided_at at, a.name_ar requester_ar, a.name_en requester_en, b.name_ar target_ar, b.name_en target_en, "
                  "w.requester_id=? mine FROM swap_requests w JOIN employees a ON a.id=w.requester_id JOIN employees b ON b.id=w.target_id "
                  "WHERE (w.requester_id=? OR (w.target_id=? AND w.status IN ('approved','rejected'))) AND w.decided_at > ? "
                  "AND w.status IN ('approved','rejected','declined')", (eid, eid, eid, seen)):
        out.append({"kind": "swap", "key": f"swap:{r['id']}:{r['status']}", **r})
    for r in db.q("SELECT r.id, r.cycle_end, r.published_at at FROM payroll_runs r JOIN payroll_lines l ON l.run_id=r.id "
                  "WHERE r.status='published' AND l.employee_id=? AND r.published_at > ?", (eid, seen)):
        out.append({"kind": "payslip", "key": f"slip:{r['id']}", **r})
    # Schedule changes made by the management for days that have not passed yet, the latest per day.
    changed = {}
    for r in db.q("SELECT ts, details FROM audit_log WHERE action='roster.set' AND entity='employee' AND entity_id=? AND ts > ? ORDER BY id", (str(eid), seen)):
        for dd in json.loads(r["details"] or "{}").get("dates") or []:
            if dd >= today:
                changed[dd] = r["ts"]
    if changed:
        ctx = attendance.Context(min(changed), max(changed), [e])
        for dd in sorted(changed)[:7]:
            sh = ctx.scheduled(e, labor.d(dd))[0]
            st, en = attendance.shift_times(sh, labor.d(dd), ctx.settings) if sh else (None, None)
            out.append({"kind": "schedule", "key": f"shift:{dd}:{changed[dd]}", "date": dd, "shift": shift_brief(sh), "start": st, "end": en, "at": changed[dd]})
    for r in db.q("SELECT id, title, title_en, body, body_en, created_at at FROM announcements WHERE created_at > ?", (seen,)):
        out.append({"kind": "announcement", "key": f"ann:{r['id']}", **r})
    out.sort(key=lambda x: x["at"], reverse=True)
    papers = [{"kind": "document", "key": f"doc:{x['type']}:{x['expiry_date']}{':past' if x['days_left'] < 0 else ''}", **x} for x in docs]
    return act + [x for x in out[:20] + papers if x["key"] not in away]


@route("POST", "/api/portal/news-seen", "employee")
def news_seen(req):
    keys = req.json().get("keys")
    if not isinstance(keys, list) or len(keys) > 60:
        raise HTTPError(400, "طلب غير صالح | Invalid request")
    for k in keys:
        db.x("INSERT OR IGNORE INTO news_seen(employee_id, key, at) VALUES (?,?,?)", (req.user["id"], str(k)[:80], db.now_s()))
    db.x("DELETE FROM news_seen WHERE at < ?", ((db.now() - timedelta(days=400)).strftime(attendance.FMT),))
    return {"ok": True}


def distance_m(lat1, lng1, lat2, lng2):
    """Great-circle distance in metres."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


MAX_ACCURACY_M = 500      # a reading vaguer than this is refused: the phone does not know where it is
ACCURACY_SLACK_M = 50     # how much of the phone's own uncertainty is forgiven at the edge of the circle
MOBILE_GAP_S = 60         # one punch a minute at most


def mobile_status(e, st, today_rec):
    """What the punch button offers next. On a shift the first punch is the "in" and every later one moves the "out",
    so a second tap never turns going home into coming in."""
    if not attendance.mobile_allowed(e, st):
        return {"enabled": False}
    rec = today_rec or {}
    punches = rec.get("punches") or []
    out = {"enabled": True, "radius": int(st["mobile_punch_radius"]), "last": punches[-1] if punches else None}
    if rec.get("start"):
        out["next"] = "out" if punches else "in"
        out["state"] = "done" if rec.get("out") else "in" if punches else "before"
    else:
        open_ = bool(punches) and not rec.get("out")
        out["next"] = "out" if open_ else "in"
        out["state"] = "in" if open_ else "done" if punches else "before"
    return out


def early_out(rec, now, st):
    """The end of his shift when this punch would be a punch-out before it (beyond the grace), else None."""
    if not rec or not rec.get("start") or not rec["punches"]:
        return None
    end = attendance.datetime.strptime(rec["end"], attendance.FMT)
    return rec["end"] if now < end - timedelta(minutes=int(st["grace_early_minutes"])) else None


@route("POST", "/api/portal/punch", "employee")
def mobile_punch(req):
    """Punch in or out from the phone. Counts only inside the circle around the café; the time is the server's."""
    e = req.user
    st = db.get_settings()
    if not attendance.mobile_allowed(e, st):
        raise HTTPError(403, "البصمة من الجوال مو مفعلة لك | Phone punching isn't enabled for you")
    if st.get("mobile_punch_lat") in ("", None) or st.get("mobile_punch_lng") in ("", None):
        raise HTTPError(400, "الإدارة ما حددت موقع المقهى لسه | The café location isn't set yet")
    b = req.json()
    lat = num(b, "lat", True, lo=-90, hi=90)
    lng = num(b, "lng", True, lo=-180, hi=180)
    acc = num(b, "accuracy", default=0, lo=0, hi=1_000_000)
    if acc > MAX_ACCURACY_M:
        raise HTTPError(400, "موقعك مو دقيق. فعّل الموقع الدقيق في الجوال وحاول مرة ثانية | "
                             "Your location isn't precise. Turn on precise location and try again")
    dist = distance_m(lat, lng, float(st["mobile_punch_lat"]), float(st["mobile_punch_lng"]))
    radius = int(st["mobile_punch_radius"])
    if dist - min(acc, ACCURACY_SLACK_M) > radius:
        db.audit(me_actor(req), "portal.punch_refused", "employee", e["id"], {"distance": int(dist), "accuracy": int(acc)})
        away = int(round(dist))
        raise HTTPError(400, f"أنت بعيد عن المقهى ({away} م). البصمة تنحسب داخل {radius} م فقط | "
                             f"You're {away} m from the café. Punches only count within {radius} m")
    now = db.now()
    pins = attendance.punch_pins(e)
    since = (now - timedelta(seconds=MOBILE_GAP_S)).strftime(attendance.FMT)
    if db.q1(f"SELECT id FROM punches WHERE deleted=0 AND pin IN ({','.join('?' * len(pins))}) AND ts > ?", (*pins, since)):
        raise HTTPError(429, "سجلنا بصمتك قبل شوي | You just punched")
    bday = business_today()
    before = attendance.compute([e], bday, bday)[e["id"]][-1]
    ends = early_out(before, now, st)
    if ends and b.get("confirm") is not True:       # leaving before the shift ends is asked once, never recorded by a stray tap
        return {"ok": False, "needs_confirm": True, "shift_end": ends, "now": now.strftime(attendance.FMT)}
    ts = now.strftime(attendance.FMT)
    pid = db.x("INSERT OR IGNORE INTO punches(pin, ts, source, verify, note, created_by, created_at, ip) VALUES (?,?,?,?,?,?,?,?)",
               (attendance.app_pin(e), ts, "mobile", "phone", f"من الجوال، على بعد {int(round(dist))} م (دقة {int(round(acc))} م)",
                me_actor(req), db.now_s(), req.ip))
    db.audit(me_actor(req), "portal.punch", "punch", pid, {"distance": int(dist), "accuracy": int(acc)})
    rec = attendance.compute([e], bday, bday)[e["id"]][-1]
    # With a schedule the first punch is the "in"; on a rest day punches alternate.
    kind = ("out" if before["punches"] else "in") if rec["start"] else ("in" if len(rec["punches"]) % 2 else "out")
    return {"ok": True, "ts": ts, "kind": kind, "distance": int(round(dist))}


def staff_view(rec):
    """What the management wrote about a day stays with the management."""
    for k in ("note", "ot_note", "ot_by", "ot_at", "ot_system", "excess_system"):
        rec.pop(k, None)
    rec["flags"] = [f for f in rec["flags"] if f != "ot_edited"]
    return rec


@route("GET", "/api/portal/attendance", "employee")
def my_attendance(req):
    e = req.user
    bday = business_today()
    ce = iso(req.query, "cycle_end")
    cstart, cend = payroll.cycle_by_end(ce) if ce else payroll.cycle_for(bday)
    end = min(cend, bday)
    days = attendance.compute([e], cstart, end)[e["id"]] if end >= cstart else []
    for d_ in days:
        staff_view(d_)
    return {"start": cstart.isoformat(), "end": cend.isoformat(), "days": days, "summary": staff_summary(days, db.get_settings()),
            "prev_end": (cstart - timedelta(days=1)).isoformat(),
            "next_end": payroll.cycle_for(cend + timedelta(days=1))[1].isoformat() if cend < bday else None}


@route("GET", "/api/portal/schedule", "employee")
def my_schedule(req):
    e = req.user
    start = labor.d(iso(req.query, "start") or business_today().isoformat())
    end = start + timedelta(days=13)
    ctx = attendance.Context(start, end, [e])
    out = []
    for day in labor.daterange(start, end):
        sh, src, cover = ctx.scheduled(e, day)
        lv = ctx.leaves.get((e["id"], day.isoformat()))
        st = en = None
        if sh:
            st, en = attendance.shift_times(sh, day, ctx.settings)
        out.append({"date": day.isoformat(), "shift": shift_brief(sh), "start": st, "end": en, "source": src,
                    "leave": lv["leave_type"] if lv else None, "holiday": ctx.holidays.get(day.isoformat())})
    return {"start": start.isoformat(), "days": out}


@route("GET", "/api/portal/colleagues", "employee")
def colleagues(req):
    day = labor.d(iso(req.query, "date", True))
    emps = db.q("SELECT * FROM employees WHERE status='active' AND attendance_exempt=0 AND id<>? ORDER BY name_ar", (req.user["id"],))
    ctx = attendance.Context(day, day, [*emps, req.user])

    def on(e):
        sh = ctx.scheduled(e, day)[0]
        st, en = attendance.shift_times(sh, day, ctx.settings) if sh else (None, None)
        return {**shift_brief(sh), "start": st, "end": en} if sh else None
    mine = on(req.user)
    out = []
    for c in emps:      # only people a swap would change something with
        sh = on(c)
        if (sh or {}).get("id") != (mine or {}).get("id") and (c["id"], day.isoformat()) not in ctx.leaves:
            out.append({"id": c["id"], "name_ar": c["name_ar"], "name_en": c["name_en"], "shift": sh})
    return {"colleagues": out, "mine": mine}


@route("GET", "/api/portal/leave-types", "employee")
def leave_types(req):
    g = req.user["gender"]
    ok = {k: v for k, v in labor.LEAVE_TYPES.items() if not v.get("gender") or v["gender"] == g}
    order = [k for k in labor.COMMON_LEAVES if k in ok] + [k for k in ok if k not in labor.COMMON_LEAVES]
    st = db.get_settings()
    gross = sum(payroll.salary_for(req.user, db.today()).values())
    return {"types": {k: ok[k] for k in order}, "common": labor.COMMON_LEAVES, "leave": leave_balance(req.user), "max_advance": payroll.r2(gross * float(st["max_advance_salaries"])),
            "max_installment": payroll.r2(gross * float(st["max_total_deduction_pct"]) / 100)}


@route("GET", "/api/portal/requests", "employee")
def my_requests(req):
    eid = req.user["id"]
    leaves = db.q("SELECT id, leave_type, start_date, end_date, days, reason, status, admin_note, created_at "
                  "FROM leave_requests WHERE employee_id=? ORDER BY created_at DESC LIMIT 50", (eid,))
    advs = db.q("SELECT id, amount, months, reason, status, approved_amount, monthly_installment, start_cycle, admin_note, created_at "
                "FROM advances WHERE employee_id=? ORDER BY created_at DESC LIMIT 50", (eid,))
    for a in advs:
        if a["status"] in ("approved", "paid_off"):
            a["balance"] = payroll.advance_balance(db.q1("SELECT * FROM advances WHERE id=?", (a["id"],)))
    swaps = db.q("SELECT w.*, a.name_ar requester_ar, a.name_en requester_en, b.name_ar target_ar, b.name_en target_en "
                 "FROM swap_requests w JOIN employees a ON a.id=w.requester_id JOIN employees b ON b.id=w.target_id "
                 "WHERE w.requester_id=? OR w.target_id=? ORDER BY w.created_at DESC LIMIT 50", (eid, eid))
    from .api_admin import swap_shifts
    for w in swaps:
        w["incoming"] = w["target_id"] == eid
        if w["status"].startswith("pending"):
            sh = swap_shifts(w)
            w["mine"], w["theirs"] = (sh["target"], sh["requester"]) if w["incoming"] else (sh["requester"], sh["target"])
    return {"leaves": leaves, "advances": advs, "swaps": swaps}


@route("POST", "/api/portal/leaves", "employee")
def request_leave(req):
    b = req.json()
    e = req.user
    ltype, start, end = s(b, "leave_type", True, 30), iso(b, "start_date", True), iso(b, "end_date", True)
    days, notes = validate_leave(e, ltype, start, end)
    if ltype == "annual" and any("رصيد" in n for n in notes):
        raise HTTPError(400, "رصيدك ما يكفي. اختر إجازة طارئة أو بدون أجر | Not enough balance. Choose emergency or unpaid leave")
    if b.get("file"):
        upload_quota(e["id"])
    stored, orig = save_upload(b.get("file"))
    lid = db.x("INSERT INTO leave_requests(employee_id, leave_type, start_date, end_date, days, reason, attachment, "
               "attachment_orig, status, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               (e["id"], ltype, start, end, days, s(b, "reason", max_len=500), stored, orig, "pending", me_actor(req), db.now_s()))
    db.audit(me_actor(req), "leave.request", "leave", lid, {"type": ltype, "start": start, "end": end})
    return {"ok": True, "id": lid, "days": days}


@route("POST", "/api/portal/leaves/{lid}/cancel", "employee")
def cancel_leave(req):
    lv = db.q1("SELECT * FROM leave_requests WHERE id=? AND employee_id=?", (int(req.params["lid"]), req.user["id"]))
    if not lv or lv["status"] != "pending":
        raise HTTPError(400, "ما تقدر تلغي هذا الطلب | This request can't be cancelled")
    db.x("UPDATE leave_requests SET status='cancelled', decided_at=? WHERE id=?", (db.now_s(), lv["id"]))
    from .api_admin import delete_upload
    delete_upload(lv["attachment"])
    db.audit(me_actor(req), "leave.cancel", "leave", lv["id"])
    return {"ok": True}


@route("POST", "/api/portal/advances", "employee")
def request_advance(req):
    b = req.json()
    e = req.user
    amount = num(b, "amount", True, lo=50, hi=100000)
    months = int(num(b, "months", default=1, lo=1, hi=12))
    if db.q1("SELECT id FROM advances WHERE employee_id=? AND status='pending'", (e["id"],)) or \
            db.q1("SELECT id FROM advances WHERE employee_id=? AND created_at >= ?", (e["id"], (db.now() - timedelta(seconds=10)).strftime("%Y-%m-%d %H:%M:%S"))):
        raise HTTPError(400, "عندك طلب سلفة قيد المراجعة | You already have a pending advance request")
    st = db.get_settings()
    gross = sum(payroll.salary_for(e, db.today()).values())
    top = labor.round2(gross * float(st["max_advance_salaries"]))
    if amount > top + 0.005:
        raise HTTPError(400, f"أكبر سلفة تقدر تطلبها {top:,.0f} ريال | The largest advance you can ask for is SAR {top:,.0f}")
    if amount / months > gross * float(st["max_total_deduction_pct"]) / 100 + 0.005:
        raise HTTPError(400, "القسط أكثر من نصف راتبك. زد عدد الأشهر | The instalment is more than half your salary. Add more months")
    consent = 1 if b.get("consent") else 0
    if not consent:
        raise HTTPError(400, "لازم توافق على حسم الأقساط من راتبك | Please agree to the salary deduction")
    aid = db.x("INSERT INTO advances(employee_id, amount, months, reason, employee_consent, status, created_by, created_at) "
               "VALUES (?,?,?,?,?,?,?,?)", (e["id"], amount, months, s(b, "reason", max_len=300), consent, "pending",
                                            me_actor(req), db.now_s()))
    db.audit(me_actor(req), "advance.request", "advance", aid, {"amount": amount, "months": months, "consent": consent})
    return {"ok": True, "id": aid}


@route("POST", "/api/portal/advances/{aid}/cancel", "employee")
def cancel_advance(req):
    a = db.q1("SELECT id FROM advances WHERE id=? AND employee_id=? AND status='pending'", (int(req.params["aid"]), req.user["id"]))
    if not a:
        raise HTTPError(400, "الطلب غير متاح | Request not available")
    db.x("UPDATE advances SET status='cancelled' WHERE id=?", (a["id"],))
    return {"ok": True}


@route("GET", "/api/portal/leave-cost", "employee")
def leave_cost(req):
    """What an unpaid leave takes off his salary, shown before he sends it."""
    start, end = iso(req.query, "start_date", True), iso(req.query, "end_date", True)
    n = (labor.d(end) - labor.d(start)).days + 1
    if not 0 < n <= 181:
        raise HTTPError(400, "راجع التواريخ | Check the dates")
    daily = sum(payroll.salary_for(req.user, start).values()) / float(db.get_settings()["day_divisor"])
    return {"days": n, "amount": payroll.r2(daily * n)}


@route("POST", "/api/portal/swaps", "employee")
def request_swap(req):
    b = req.json()
    e = req.user
    day = iso(b, "date", True)
    if labor.d(day) < business_today():
        raise HTTPError(400, "اختر تاريخ قادم | Pick an upcoming date")
    target = get_emp(int(num(b, "target_id", True)))
    if target["id"] == e["id"] or target["status"] != "active":
        raise HTTPError(400, "زميل غير صالح | Invalid colleague")
    if db.q1("SELECT 1 FROM swap_requests WHERE requester_id=? AND target_id=? AND date=? AND status IN ('pending_colleague','pending_admin')", (e["id"], target["id"], day)):
        raise HTTPError(400, "أرسلت هذا الطلب من قبل | You already sent this request")
    ctx = attendance.Context(labor.d(day), labor.d(day), [e, target])
    sa, _, _ = ctx.scheduled(e, labor.d(day))
    sb, _, _ = ctx.scheduled(target, labor.d(day))
    if (sa["id"] if sa else None) == (sb["id"] if sb else None):
        raise HTTPError(400, "نفس الشفت، ما فيه شي يتبدل | Same shift, nothing to swap")
    wid = db.x("INSERT INTO swap_requests(requester_id, target_id, date, note, status, created_at) VALUES (?,?,?,?,?,?)",
               (e["id"], target["id"], day, s(b, "note", max_len=200), "pending_colleague", db.now_s()))
    db.audit(me_actor(req), "swap.request", "swap", wid, {"target": target["id"], "date": day})
    return {"ok": True, "id": wid}


@route("POST", "/api/portal/swaps/{wid}/respond", "employee")
def respond_swap(req):
    w = db.q1("SELECT * FROM swap_requests WHERE id=? AND target_id=? AND status='pending_colleague'",
              (int(req.params["wid"]), req.user["id"]))
    if not w:
        raise HTTPError(400, "الطلب غير متاح | Request not available")
    accept = bool(req.json().get("accept"))
    db.x("UPDATE swap_requests SET status=?, decided_at=? WHERE id=?", ("pending_admin" if accept else "declined", None if accept else db.now_s(), w["id"]))
    db.audit(me_actor(req), "swap.accept" if accept else "swap.decline", "swap", w["id"])
    return {"ok": True}


@route("POST", "/api/portal/swaps/{wid}/cancel", "employee")
def cancel_swap(req):
    w = db.q1("SELECT * FROM swap_requests WHERE id=? AND requester_id=? AND status IN ('pending_colleague','pending_admin')",
              (int(req.params["wid"]), req.user["id"]))
    if not w:
        raise HTTPError(400, "الطلب غير متاح | Request not available")
    db.x("UPDATE swap_requests SET status='cancelled' WHERE id=?", (w["id"],))
    return {"ok": True}


# The bonus names the dashboard offers, as English readers see them on the payslip.
NOTE_EN = {"موظف الشهر": "Employee of the month", "مكافأة أداء": "Performance bonus", "عيدية": "Eid bonus", "بدل مواصلات": "Transport allowance",
           "بدل مناوبة": "Shift allowance", "مكافأة": "Bonus", "تسوية الصافي": "Net adjustment"}
CATEGORY_EN = {"bonus": "Bonus", "allowance": "Allowance", "penalty": "Penalty (Art. 66)", "damages": "Damages (Art. 91)", "consented": "Deduction you agreed to",
               "court": "Court order", "retro": "Correction for an earlier cycle", "net": "Net adjustment", "other": None}


@route("GET", "/api/portal/payslips", "employee")
def payslips(req):
    rows = db.q("SELECT r.id, r.cycle_start, r.cycle_end, r.pay_date, l.net FROM payroll_runs r "
                "JOIN payroll_lines l ON l.run_id=r.id WHERE r.status='published' AND l.employee_id=? "
                "ORDER BY r.cycle_end DESC", (req.user["id"],))
    return {"payslips": rows}


@route("GET", "/api/portal/payslips/{rid}", "employee")
def payslip(req):
    r = db.q1("SELECT r.*, l.data FROM payroll_runs r JOIN payroll_lines l ON l.run_id=r.id "
              "WHERE r.id=? AND r.status='published' AND l.employee_id=?", (int(req.params["rid"]), req.user["id"]))
    if not r:
        raise HTTPError(404, "غير موجود | Not found")
    st = db.get_settings()
    line = json.loads(r["data"])
    # A figure the management lowered carries its reason; the rest of what they wrote stays with them.
    line["reasons"] = {x["field"]: x["note"] for x in line.get("edits") or [] if x.get("note") and (x["value"] - x["system"]) * x["sign"] < -0.005}
    line["ot_days"] = [{"key": x["key"], "minutes": x["minutes"]} for x in line.get("ot_items") or [] if x["minutes"]] if "ot" not in (line.get("by_amount") or []) else []
    for k in ("iban", "edits", "system_net", "warnings", "ot_items", "ot_system_minutes", "edit_key"):   # internal to the management
        line.pop(k, None)
    for x in line["additions"] + line["deductions"]:
        x["note_en"] = NOTE_EN.get(x["note"]) or CATEGORY_EN.get(x.get("category"))
    prev = db.q1("SELECT r.cycle_end, l.net FROM payroll_runs r JOIN payroll_lines l ON l.run_id=r.id WHERE r.status='published' AND l.employee_id=? "
                 "AND r.cycle_end < ? ORDER BY r.cycle_end DESC LIMIT 1", (req.user["id"], r["cycle_end"]))
    return {"run": {"id": r["id"], "cycle_start": r["cycle_start"], "cycle_end": r["cycle_end"], "pay_date": r["pay_date"], "paid_at": r["paid_at"]},
            "line": line, "previous": prev, "company_ar": st["company_name_ar"], "company_en": st["company_name_en"]}


@route("GET", "/api/portal/documents", "employee")
def my_documents(req):
    rows = db.q("SELECT id, doc_type, number, issue_date, expiry_date, file_name IS NOT NULL has_file FROM documents "
                "WHERE employee_id=? ORDER BY expiry_date", (req.user["id"],))
    for r in rows:
        r["type_ar"] = DOC_TYPES.get(r["doc_type"], r["doc_type"])
        r["days_left"] = (labor.d(r["expiry_date"]) - db.today()).days if r["expiry_date"] else None
    return {"documents": rows}


@route("GET", "/api/portal/documents/{did}/file", "employee")
def my_document_file(req):
    d_ = db.q1("SELECT * FROM documents WHERE id=? AND employee_id=?", (int(req.params["did"]), req.user["id"]))
    if not d_:
        raise HTTPError(404, "غير موجود | Not found")
    db.audit(me_actor(req), "file.view", "document", d_["id"])
    return file_response(d_["file_name"], d_["file_orig"])
