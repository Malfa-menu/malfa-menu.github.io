"""Two reports: one row per employee for a cycle, and the file a labour inspector asks for."""
from . import attendance, db, labor, office, payroll
from .payroll_export import CATEGORY, CHARCOAL, LINE, MONEY, MUTED, PAPER, WHITE, _band, day_ar

STATUS = {"present": "حاضر", "late": "حاضر متأخر", "in_progress": "على الشفت", "absent": "غياب", "excused": "غياب بعذر", "leave": "إجازة", "off": "راحة",
          "off_worked": "داوم يوم راحته", "holiday": "إجازة رسمية", "holiday_worked": "داوم إجازة رسمية", "missing_punch": "بصمة ناقصة", "exempt": "معفى من البصمة",
          "untracked": "قبل بداية النظام", "unscheduled": "بدون جدول", "upcoming": "ما بدأ", "not_in_yet": "ما بصم بعد"}


def cycle(day):
    """Everyone's cycle on one page: days, lateness as payroll deducts it, overtime, leave left and advances owed."""
    from .api_admin import leave_balance
    s = db.get_settings()
    cstart, cend = payroll.cycle_for(day, s["cycle_start_day"])
    end = min(cend, db.today())
    rows, emps = [], payroll.employees_in_cycle(cstart, cend)
    att = attendance.compute(emps, cstart, end) if end >= cstart else {e["id"]: [] for e in emps}
    for e in emps:
        days = att[e["id"]]
        sm = attendance.summarize(days)
        counted = [r for r in days if "missing_punch" not in r["flags"] and not r["cover"]]
        owed = payroll.r2(sum(payroll.advance_balance(a) for a in db.q("SELECT * FROM advances WHERE employee_id=? AND status='approved'", (e["id"],))))
        rows.append({"employee_id": e["id"], "emp_no": e["emp_no"], "name": e["name_ar"], "exempt": bool(e.get("attendance_exempt")),
                     "present": sm["present"] + sm["off_worked"], "absent": sm["absent"], "leave": sm["leave"], "late_days": sm["late_days"],
                     "late_minutes": sum(r["late"] for r in counted) if s["late_deduction"] else 0,
                     "early_minutes": sum(r["early"] for r in counted) if s["early_leave_deduction"] else 0,
                     "ot_minutes": sm["ot"] + sm["excess"], "missing": sm["missing_punch"],
                     "leave_balance": leave_balance(e)["available"], "advances": owed})
    nxt = payroll.cycle_for(labor.d(cend) + labor.timedelta(days=1), s["cycle_start_day"])[1]
    return {"start": cstart.isoformat(), "end": cend.isoformat(), "rows": rows, "previous_end": (cstart - labor.timedelta(days=1)).isoformat(),
            "next_end": nxt.isoformat() if cend < db.today() else None,
            "totals": {k: payroll.r2(sum(r[k] for r in rows)) for k in ("present", "absent", "leave", "late_minutes", "early_minutes", "ot_minutes", "missing", "advances")}}


def _sheet(book, name, title, sub, cols, rows, logo_cols=1):
    """A branded table. `cols` is (heading, width, format or None)."""
    sh = book.sheet(name)
    sh.widths = {i: c[1] for i, c in enumerate(cols, 1)}
    _band(sh, len(cols), title, sub, sh.widths, logo_cols=logo_cols)
    sh.heights[6], sh.heights[7] = 12, 26
    for i, c in enumerate(cols, 1):
        sh.set(7, i, c[0], fill=CHARCOAL, color=WHITE, bold=True, size=10, wrap=True, indent=1)
    for k, row in enumerate(rows):
        r = 8 + k
        sh.heights[r] = 21
        for i, (v, c) in enumerate(zip(row, cols), 1):
            sh.set(r, i, v, bottom=f"thin:{LINE}", indent=1, **({"fmt": c[2]} if c[2] else {}), **({"bold": True} if i == 1 else {}))
    if not rows:
        sh.set(8, 1, "ما فيه سجلات في هذه المدة", color=MUTED, indent=1)
    sh.freeze, sh.title_rows = (7, 1), (7, 7)
    return sh


def cycle_xlsx(day):
    d = cycle(day)
    company = db.get_settings().get("company_name_ar") or "ملفى"
    sub = f"دورة {day_ar(d['start'])} إلى {day_ar(d['end'])}"
    book = office.Book(f"ملخص الدورة {d['end']}", company, db.now_s())
    n, h = '0;-0;"—"', '0.00;-0.00;"—"'
    cols = [("الموظف", 28, None), ("الرقم", 10, None), ("حضور", 9, n), ("غياب", 9, n), ("إجازة", 9, n), ("أيام التأخير", 11, n), ("تأخير وخروج مبكر (دقيقة)", 15, n),
            ("أوفر تايم (ساعة)", 13, h), ("بصمات ناقصة", 11, n), ("رصيد الإجازة (يوم)", 13, "0.00"), ("المتبقي من السلف", 15, MONEY)]
    rows = [(r["name"], r["emp_no"], r["present"], r["absent"], r["leave"], r["late_days"], r["late_minutes"] + r["early_minutes"], round(r["ot_minutes"] / 60, 2),
             r["missing"], r["leave_balance"], r["advances"]) for r in d["rows"]]
    sh = _sheet(book, "ملخص الدورة", "ملخص الدورة", sub, cols, rows)
    r = 8 + len(rows)
    t = d["totals"]
    sums = ("المجموع", None, t["present"], t["absent"], t["leave"], None, t["late_minutes"] + t["early_minutes"], round(t["ot_minutes"] / 60, 2), t["missing"], None, t["advances"])
    for i, (v, c) in enumerate(zip(sums, cols), 1):
        sh.set(r, i, v, bold=True, fill=PAPER, top="medium:F15A24", indent=1, **({"fmt": c[2]} if c[2] else {}))
    sh.heights[r] = 25
    return book.save()


def inspection_xlsx(start, end):
    """Three registers for a period: attendance and rest days, deductions and penalties with their reasons, and leave."""
    company = db.get_settings().get("company_name_ar") or "ملفى"
    sub = f"{day_ar(start)} إلى {day_ar(end)}"
    a, b = labor.d(start), min(labor.d(end), db.today())
    book = office.Book(f"ملف التفتيش {start} إلى {end}", company, db.now_s())
    emps = db.q("SELECT * FROM employees WHERE hire_date <= ? AND (end_date IS NULL OR end_date='' OR end_date >= ?) ORDER BY emp_no", (end, start))
    rows, att = [], attendance.compute(emps, a, b) if b >= a else {}
    for e in emps:
        for r in att.get(e["id"], ()):
            if r["status"] == "not_employed":
                continue
            rows.append((e["name_ar"], e["emp_no"], r["date"], r["shift_name"] or "", STATUS.get(r["status"], r["status"]), (r["in"] or "")[11:16], (r["out"] or "")[11:16],
                         round(r["worked"] / 60, 2) or None, round((r["ot"] + r["excess"]) / 60, 2) or None, r["late"] or None))
    h, n = '0.00;-0.00;"—"', '0;-0;"—"'
    _sheet(book, "الحضور والراحات", "سجل الحضور والراحة الأسبوعية", sub,
           [("الموظف", 27, None), ("الرقم", 9, None), ("التاريخ", 12, None), ("الشفت", 12, None), ("الحالة", 18, None), ("الدخول", 9, None), ("الخروج", 9, None),
            ("ساعات العمل", 11, h), ("أوفر تايم (ساعة)", 12, h), ("تأخير (دقيقة)", 11, n)], rows)
    rows = []
    for x in db.q("SELECT a.*, e.name_ar, e.emp_no FROM pay_adjustments a JOIN employees e ON e.id=a.employee_id WHERE a.kind='deduction' AND a.void IS NULL "
                  "AND a.cycle_end >= ? AND a.cycle_end <= ? ORDER BY a.cycle_end, e.emp_no", (start, payroll.cycle_for(end)[1].isoformat())):
        rows.append((x["name_ar"], x["emp_no"], x["cycle_end"], CATEGORY.get(x["category"]) or "حسم", x["amount"], x["note"], (x["created_at"] or "")[:10]))
    _sheet(book, "الحسميات والجزاءات", "سجل الحسميات والجزاءات", sub,
           [("الموظف", 27, None), ("الرقم", 9, None), ("مسير دورة", 12, None), ("النوع", 18, None), ("المبلغ", 13, MONEY), ("السبب والمرجع", 52, None), ("تاريخ التسجيل", 13, None)], rows)
    rows = []
    label = {"approved": "معتمدة", "rejected": "مرفوضة", "cancelled": "ملغاة", "pending": "معلقة"}
    for x in db.q("SELECT l.*, e.name_ar, e.emp_no FROM leave_requests l JOIN employees e ON e.id=l.employee_id WHERE l.start_date <= ? AND l.end_date >= ? "
                  "ORDER BY l.start_date", (end, start)):
        rows.append((x["name_ar"], x["emp_no"], labor.LEAVE_TYPES.get(x["leave_type"], {}).get("ar", x["leave_type"]), x["start_date"], x["end_date"], x["days"],
                     label.get(x["status"], x["status"]), x["admin_note"] or x["reason"] or "", "نعم" if x["attachment"] else ""))
    _sheet(book, "الإجازات", "سجل الإجازات", sub,
           [("الموظف", 27, None), ("الرقم", 9, None), ("النوع", 26, None), ("من", 12, None), ("إلى", 12, None), ("الأيام", 9, "0.##"), ("الحالة", 11, None),
            ("السبب أو الملاحظة", 40, None), ("مرفق", 8, None)], rows)
    return book.save()
