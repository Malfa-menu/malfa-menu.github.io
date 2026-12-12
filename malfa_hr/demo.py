"""Sample data to try the system. Only runs on an empty database. All names are fictional."""
import json
import random
from datetime import datetime, timedelta

from . import adms, db, payroll, security

EMPLOYEES = [
    # emp_no, pin, ar, en, gender, saudi, nationality, title, shift, off-days, basic, housing, transport, gosi, hire
    ("1001", "1", "سلطان الحربي", "Sultan Alharbi", "M", 1, "سعودي", "مشرف الباريستا", 1, [4, 5], 5200, 1300, 500, "legacy", "2023-03-01"),
    ("1002", "2", "فهد العتيبي", "Fahad Alotaibi", "M", 1, "سعودي", "باريستا", 2, [6], 4200, 1050, 400, "new", "2025-02-10"),
    ("1003", "3", "خوان ديلا كروز", "Juan Dela Cruz", "M", 0, "فلبيني", "باريستا", 2, [0], 2600, 650, 300, "legacy", "2024-06-15"),
    ("1004", "4", "أرجون ناير", "Arjun Nair", "M", 0, "هندي", "باريستا", 1, [1], 2500, 625, 300, "legacy", "2025-09-01"),
    ("1005", "5", "نورة القحطاني", "Noura Alqahtani", "F", 1, "سعودية", "كاشير", 1, [2], 4500, 1125, 400, "new", "2025-11-01"),
    ("1006", "6", "أحمد حسن", "Ahmed Hassan", "M", 0, "مصري", "باريستا", 2, [3], 2800, 700, 300, "legacy", "2022-01-10"),
]


def seed():
    db.init()
    if db.q1("SELECT id FROM employees LIMIT 1"):
        print("قاعدة البيانات فيها موظفين، ما راح أضيف بيانات تجريبية.")
        return
    rnd = random.Random(27)
    if not db.q1("SELECT id FROM admins LIMIT 1"):
        db.x("INSERT INTO admins(username, name, pass_hash, role, must_change, created_at) VALUES (?,?,?,?,0,?)",
             ("admin", "المدير", security.hash_secret("malfa-demo-2026"), "owner", db.now_s()))
    pin_hash = security.hash_secret("135790")
    ids = {}
    for (no, pin, ar, en, g, sa, nat, title, shift, offs, basic, housing, tr, gs, hire) in EMPLOYEES:
        week = {str(d): shift for d in range(7) if d not in offs}
        ids[no] = db.x(
            "INSERT INTO employees(emp_no, device_pin, name_ar, name_en, gender, is_saudi, nationality, phone, job_title, "
            "department, hire_date, contract_type, contract_end, basic, housing, transport, gosi_system, iban, bank, "
            "default_week, pin_hash, must_change_pin, lang, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (no, pin, ar, en, g, sa, nat, f"05{rnd.randint(10000000, 99999999)}", title, "التشغيل", hire, "fixed",
             None, basic, housing, tr, gs, "SA" + "".join(str(rnd.randint(0, 9)) for _ in range(22)), "الراجحي",
             json.dumps(week), pin_hash, 0, "ar" if sa else "en", db.now_s(), db.now_s()))
    t = db.today()
    for i, no in enumerate(ids):
        db.x("UPDATE employees SET leave_opening=?, leave_opening_date=? WHERE emp_no=?", ([9, 4, 14, 2, 0, 18][i], "2026-01-01", no))
    db.x("UPDATE employees SET contract_end=? WHERE emp_no='1002'", ((t + timedelta(days=45)).isoformat(),))
    db.x("UPDATE employees SET contract_end=? WHERE emp_no<>'1002'", ((t + timedelta(days=400)).isoformat(),))
    db.x("INSERT INTO devices(sn, name, status, last_seen, last_ip, created_at) VALUES (?,?,?,?,?,?)",
         ("CKPJ221360123", "جهاز المدخل", "approved", db.now_s(), "188.50.12.7", db.now_s()))

    s = db.get_settings()
    shifts = {r["id"]: r for r in db.q("SELECT * FROM shifts")}
    start = payroll.cycle_for(t)[0] - timedelta(days=31)
    db.set_setting("tracking_start", start.isoformat())
    bnow = db.now() - timedelta(hours=5)
    rows = []
    leave_days = {("1003", (start + timedelta(days=d)).isoformat()) for d in range(20, 24)}
    leave_days |= {("1005", (start + timedelta(days=d)).isoformat()) for d in range(33, 35)}
    for (no, pin, *_rest) in EMPLOYEES:
        shift_id, offs = _rest[6], _rest[7]
        sh = shifts[shift_id]
        ov = json.loads(sh["day_overrides"])
        day = start
        while day <= bnow.date():
            work = day.weekday() not in offs
            if no == "1006" and day.weekday() in offs and day.day % 3 != 0:
                work = True  # Ahmed comes in on his rest day: rest-day overtime
            if (no, day.isoformat()) in leave_days:
                work = False
            if work and rnd.random() < 0.035:
                work = False  # absence
            if work:
                st = ov.get(str(day.weekday()), {}).get("start_time", sh["start_time"])
                en = ov.get(str(day.weekday()), {}).get("end_time", sh["end_time"])
                s_dt = datetime.combine(day, datetime.strptime(st, "%H:%M").time())
                e_dt = datetime.combine(day, datetime.strptime(en, "%H:%M").time())
                if e_dt <= s_dt:
                    e_dt += timedelta(days=1)
                late = rnd.choice([-14, -10, -8, -6, -5, -3, -2, 0, 1, 3, 4, 6, 8, 9, 13, 21]) if rnd.random() < 0.96 else rnd.randint(35, 60)
                tin = s_dt + timedelta(minutes=late, seconds=rnd.randint(0, 59))
                tout = e_dt + timedelta(minutes=rnd.choice([-25, -3, 0, 2, 4, 6, 9, 12, 15, 20]), seconds=rnd.randint(0, 59))
                if tin <= db.now():
                    rows.append({"pin": pin, "ts": tin.strftime("%Y-%m-%d %H:%M:%S"), "state": "0", "verify": "1"})
                if tout <= db.now() and rnd.random() > 0.02:
                    rows.append({"pin": pin, "ts": tout.strftime("%Y-%m-%d %H:%M:%S"), "state": "1", "verify": "1"})
            day += timedelta(days=1)
    adms.ingest_punches(rows, "adms", sn="CKPJ221360123", actor="device")
    # an unknown fingerprint id, to show the mapping alert
    adms.ingest_punches([{"pin": "17", "ts": (db.now() - timedelta(days=2)).strftime("%Y-%m-%d 09:02:11")}], "adms",
                        sn="CKPJ221360123", actor="device")

    def leave(no, ltype, a, b, status="approved", reason=None):
        db.x("INSERT INTO leave_requests(employee_id, leave_type, start_date, end_date, days, reason, status, created_by, created_at, decided_at) "
             "VALUES (?,?,?,?,?,?,?,?,?,?)", (ids[no], ltype, a, b, (datetime.fromisoformat(b) - datetime.fromisoformat(a)).days + 1,
                                             reason, status, "demo", db.now_s(), db.now_s() if status != "pending" else None))
    leave("1003", "annual", (start + timedelta(days=20)).isoformat(), (start + timedelta(days=23)).isoformat())
    leave("1005", "sick", (start + timedelta(days=33)).isoformat(), (start + timedelta(days=34)).isoformat())
    leave("1004", "annual", (t + timedelta(days=12)).isoformat(), (t + timedelta(days=18)).isoformat(), "pending", "سفر للأهل")
    leave("1002", "marriage", (t + timedelta(days=30)).isoformat(), (t + timedelta(days=34)).isoformat(), "pending", "زواجي")

    prev_end = payroll.cycle_for(t)[0] - timedelta(days=1)
    db.x("INSERT INTO advances(employee_id, amount, months, reason, employee_consent, status, approved_amount, monthly_installment, "
         "start_cycle, created_by, created_at, decided_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
         (ids["1006"], 2000, 4, "ظرف عائلي", 1, "approved", 2000, 500, prev_end.isoformat(), "demo", db.now_s(), db.now_s()))
    db.x("INSERT INTO advances(employee_id, amount, months, reason, employee_consent, status, created_by, created_at) "
         "VALUES (?,?,?,?,?,?,?,?)", (ids["1003"], 1500, 3, "رسوم مدرسة", 1, "pending", "demo", db.now_s()))

    def doc(no, typ, days, number):
        db.x("INSERT INTO documents(employee_id, doc_type, number, expiry_date, created_at) VALUES (?,?,?,?,?)",
             (ids[no], typ, number, (t + timedelta(days=days)).isoformat(), db.now_s()))
    doc("1003", "iqama", 20, "2456781230")
    doc("1004", "health_card", -5, "HC-55120")
    doc("1006", "iqama", 75, "2398812001")
    doc("1001", "health_card", 210, "HC-40112")
    doc("1003", "health_card", 140, "HC-49921")

    db.x("INSERT INTO swap_requests(requester_id, target_id, date, note, status, created_at) VALUES (?,?,?,?,?,?)",
         (ids["1002"], ids["1004"], (t + timedelta(days=4)).isoformat(), "عندي موعد بالليل", "pending_admin", db.now_s()))
    db.x("INSERT INTO pay_adjustments(employee_id, cycle_end, kind, amount, note, created_by, created_at) VALUES (?,?,?,?,?,?,?)",
         (ids["1001"], prev_end.isoformat(), "addition", 300, "مكافأة تقييم الزبائن", "demo", db.now_s()))
    db.x("INSERT INTO announcements(title, body, created_at) VALUES (?,?,?)",
         ("موعد صرف الرواتب", "الرواتب تنزل يوم 27 من كل شهر. تقدر تشوف قسيمة راتبك من صفحة الرواتب.", db.now_s()))

    rid = payroll.compute_run(prev_end.isoformat(), "demo")
    payroll.approve_run(rid, "demo")
    payroll.publish_run(rid, "demo")
    print("تمت إضافة البيانات التجريبية.\n  الداشبورد: /admin  — admin / malfa-demo-2026\n"
          "  موقع الموظفين: /  — رقم الموظف 1001 إلى 1006، الرمز 135790")
