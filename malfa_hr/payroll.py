"""Payroll for an attendance cycle (default 21st → 20th), following Malfa's rules and the Labor Law."""
import json
import threading
from datetime import date, timedelta

from . import attendance, db, labor


class PayrollError(Exception):
    pass


def _add_month(day, n, dom):
    m = day.month - 1 + n
    y = day.year + m // 12
    m = m % 12 + 1
    last = [31, 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return date(y, m, min(dom, last))


def cycle_for(day, start_day=None):
    """The cycle containing `day`. Returns (start, end)."""
    start_day = int(start_day or db.get_settings()["cycle_start_day"])
    day = labor.d(day)
    if start_day <= 1:
        start = day.replace(day=1)
        return start, _add_month(start, 1, 1) - timedelta(days=1)
    if day.day >= start_day:
        start = day.replace(day=start_day)
    else:
        start = _add_month(day, -1, start_day)
    end = _add_month(start, 1, start_day) - timedelta(days=1)
    return start, end


def cycle_by_end(end, start_day=None):
    return cycle_for(labor.d(end), start_day)


def pay_date_for(cycle_end, settings):
    pd = int(settings["pay_day"])
    ce = labor.d(cycle_end)
    return (_add_month(ce, 0, pd) if pd > ce.day else _add_month(ce, 1, pd)).isoformat()


LOCK = threading.RLock()   # payroll state changes happen one at a time


def r2(v):
    return labor.round2(v)


def advance_balance(adv, exclude_run=None):
    paid = db.q1("SELECT COALESCE(SUM(amount),0) s FROM advance_deductions WHERE advance_id=?"
                 + (" AND run_id<>?" if exclude_run else ""),
                 (adv["id"], exclude_run) if exclude_run else (adv["id"],))["s"]
    return r2((adv["approved_amount"] or adv["amount"]) - paid)


def salary_for(emp, on_date):
    """Salary components in force on a date (salary history), falling back to the employee record."""
    h = db.q1("SELECT * FROM salary_history WHERE employee_id=? AND effective_date <= ? ORDER BY effective_date DESC, id DESC LIMIT 1",
              (emp["id"], str(on_date)))
    src = h or emp
    return {k: float(src[k] or 0) for k in ("basic", "housing", "transport", "other_allowance")}


# What the owner may change on top of the system's figures. A `qty` field can be set by quantity (days or hours),
# and the amount then follows the employee's own rate.
OVERRIDABLE = {
    "earned": {"ar": "المستحق عن أيام الدورة", "sign": 1, "qty": "days"},
    "ot": {"ar": "أوفر تايم", "sign": 1, "qty": "hours"},
    "absent": {"ar": "خصم الغياب", "sign": -1, "qty": "days"},
    "late": {"ar": "خصم التأخير والخروج المبكر", "sign": -1},
    "unpaid": {"ar": "خصم إجازة بدون أجر", "sign": -1},
    "sick": {"ar": "خصم الإجازة المرضية", "sign": -1},
    "advance": {"ar": "قسط السلفة", "sign": -1},
    "gosi": {"ar": "التأمينات على الموظف", "sign": -1},
    "net": {"ar": "الصافي", "sign": 1},
}
NET_ITEM_NOTE = "تسوية الصافي"


def overrides_for(employee_id, cycle_end):
    return {r["field"]: r for r in db.q("SELECT * FROM pay_overrides WHERE employee_id=? AND cycle_end=?",
                                        (employee_id, str(cycle_end)))}


def _tidy(q):
    return int(q) if float(q).is_integer() else q


def compute_line(emp, cstart, cend, days, settings, run_id=None, prior_days=None, final=False, manual=True):
    """One employee's pay for one cycle. `days` covers the cycle; `prior_days` the 6 days before it
    (for weekly-hours overtime). `final=True` deducts the whole outstanding advance balance (final settlement).
    The system works out every figure first; the owner's changes (pay_overrides) then replace the ones they touched,
    and `edits` keeps both numbers. `manual=False` leaves out those changes and the hand-entered items."""
    div = float(settings["day_divisor"])
    hours = float(settings["std_daily_hours"])
    sal = salary_for(emp, cend)
    basic = sal["basic"]
    gross = sum(sal.values())
    daily = gross / div
    hourly = daily / hours
    basic_hourly = basic / div / hours
    ot_rate = hourly + basic_hourly * float(settings["ot_basic_pct"]) / 100.0
    warnings = []

    cdays = (cend - cstart).days + 1
    employed = [r for r in days if r["status"] != "not_employed"]
    n_emp = len(employed)
    missing = cdays - n_emp
    sm = attendance.summarize(employed)
    any_punch = any(r["punches"] for r in employed)
    no_pin = not emp.get("device_pin") and not attendance.mobile_allowed(emp, settings) and not any_punch
    tracked = [r for r in employed if r["status"] != "untracked"]

    absent_days = sm["absent"]
    if no_pin and absent_days:
        warnings.append("الموظف ما له رقم بصمة، فما انخصم عليه غياب أو تأخير")
        absent_days = 0
    elif tracked and not any_punch and absent_days:
        warnings.append("ما وصلت لهذا الموظف أي بصمة في الدورة كلها، فما انخصم غياب. تأكد إنه مسجل في جهاز البصمة")
        absent_days = 0
    if sm["unscheduled"]:
        warnings.append(f"الموظف بدون جدول أسبوعي ({sm['unscheduled']} يوم): ما انحسب له غياب ولا أوفر تايم. حدد جدوله")
    unpaid_days = sum(1 for r in employed if r["status"] == "leave" and
                      labor.LEAVE_TYPES.get(r["leave_type"], {}).get("paid") == "none")

    # Earned pay: gross minus missing days at the ÷30 rate (one missing day always costs one day).
    earned = 0.0 if n_emp == 0 else max(0.0, gross - daily * missing)
    absent_ded = daily * absent_days
    unpaid_ded = daily * unpaid_days
    if missing + absent_days + unpaid_days >= cdays:
        # Nothing worked or paid in the whole cycle: pay nothing, never a negative or a leftover.
        absent_ded = min(absent_ded, earned)
        unpaid_ded = earned - absent_ded
    else:
        absent_ded = min(absent_ded, earned)
        unpaid_ded = min(unpaid_ded, earned - absent_ded)

    sick_in_cycle = [r["date"] for r in employed if r["status"] == "leave" and r["leave_type"] == "sick"]
    sick_ded, sick_detail = 0.0, {"full": 0, "three_quarters": 0, "unpaid": 0}
    if sick_in_cycle:
        all_sick = []
        for lv in db.q("SELECT start_date, end_date FROM leave_requests WHERE employee_id=? AND status='approved' "
                       "AND leave_type='sick' AND start_date <= ?", (emp["id"], cend.isoformat())):
            all_sick += [x.isoformat() for x in labor.daterange(lv["start_date"], lv["end_date"])]
        tiers = labor.sick_tiers(all_sick)
        for dd in sick_in_cycle:
            f = tiers.get(dd, 1.0)
            sick_ded += daily * (1 - f)
            sick_detail["full" if f == 1 else ("three_quarters" if f == 0.75 else "unpaid")] += 1
    sick_ded = min(sick_ded, max(0.0, earned - absent_ded - unpaid_ded))

    # Late / early: wage of the minutes missed. Days with a missing punch wait until they are fixed.
    late_min = early_min = 0
    late_ded = 0.0
    if not no_pin:
        for r in employed:
            if "missing_punch" in r["flags"] or r.get("cover"):
                continue
            per_min = daily / max(hours * 60, r.get("sched_min") or 0)
            if settings["late_deduction"] and r["late"]:
                late_min += r["late"]
                late_ded += r["late"] * per_min
            if settings["early_leave_deduction"] and r["early"]:
                early_min += r["early"]
                late_ded += r["early"] * per_min
    pending_fix = sum(1 for r in employed if "missing_punch" in r["flags"] and (r["late"] or r["early"]))
    if sm["missing_punch"]:
        warnings.append(f"بصمات ناقصة ({sm['missing_punch']}): ما انخصم تأخيرها لين تتصحح. راجعها قبل الاعتماد")

    # Overtime: rest days, official holidays, covers (all hours), plus scheduled hours over the legal caps.
    # Every day (and week over the cap) is one item: the system's minutes, and the management's where it changed them.
    ot_items = [{"key": r["date"], "kind": r["ot_kind"] or ("over_cap" if r["excess_system"] else "manual"), "system": r["ot_system"],
                 "minutes": r["ot"] + r["excess"] if manual else r["ot_system"], "edited": manual and "ot_edited" in r["flags"],
                 "in": r["in"], "out": r["out"], "note": r.get("ot_note"), "by": r.get("ot_by"), "at": r.get("ot_at")}
                for r in employed if r["ot_system"] or (manual and "ot_edited" in r["flags"])]
    weeks = []
    if settings.get("pay_structural_ot"):
        _, weeks = attendance.weekly_excess(emp, (prior_days or []) + days, settings, cstart, cend)
    week_ov = {r["item"]: r for r in db.q("SELECT * FROM ot_overrides WHERE employee_id=? AND item LIKE 'week:%'", (emp["id"],))} if manual else {}
    for w in weeks:
        o = week_ov.get("week:" + w["week_end"])
        ot_items.append({"key": "week:" + w["week_end"], "kind": "week", "system": w["minutes"], "minutes": int(o["minutes"]) if o else w["minutes"],
                         "edited": bool(o), "in": None, "out": None, "note": o["note"] if o else None,
                         "by": o["created_by"] if o else None, "at": o["created_at"] if o else None})
    ot_system_min = sum(x["system"] for x in ot_items)
    ot_min = ot_system_min
    ot_pay = ot_min / 60.0 * ot_rate

    adds, deds = [], []
    for a in db.q("SELECT * FROM pay_adjustments WHERE employee_id=? AND cycle_end=? ORDER BY id", (emp["id"], cend.isoformat())):
        if not manual and a.get("category") != "retro":
            continue
        item = {"id": a["id"], "amount": r2(a["amount"]), "note": a["note"], "category": a.get("category") or "other",
                "retro_for": a.get("retro_for")}
        (adds if a["kind"] == "addition" else deds).append(item)

    # Penalties and damages: at most 5 days' wage each per month (Art. 66 / 91).
    for cat, label in (("penalty", "الجزاءات (المادة 66)"), ("damages", "التلفيات (المادة 91)")):
        tot = sum(x["amount"] for x in deds if x["category"] == cat)
        if tot > daily * 5 + 0.005:
            warnings.append(f"{label} تتجاوز أجر 5 أيام في الشهر")

    # Components rounded first, so the payslip adds up to the halala.
    earned, absent_ded, unpaid_ded, sick_ded, late_ded, ot_pay = map(r2, (earned, absent_ded, unpaid_ded, sick_ded, late_ded, ot_pay))

    ov = overrides_for(emp["id"], cend) if manual else {}
    if final:       # a final settlement always takes the whole advance balance and pays what is due
        ov.pop("advance", None)
        ov.pop("net", None)
    edits, by_amount = [], []

    def edit(field, system, by_qty=None, system_qty=None):
        o = ov.get(field)
        if not o:
            return system
        if by_qty and o["qty"] is not None:
            value = r2(by_qty(o["qty"]))
        else:
            value = r2(o["amount"] or 0)
            by_amount.append(field)
        edits.append({"field": field, "label": OVERRIDABLE[field]["ar"], "sign": OVERRIDABLE[field]["sign"], "system": system,
                      "value": value, "qty": o["qty"], "system_qty": system_qty, "note": o["note"], "by": o["created_by"], "at": o["created_at"]})
        return value

    def edited_qty(field):
        return ov[field]["qty"] if field in ov and field not in by_amount else None

    earned = edit("earned", earned, lambda q: gross if q >= cdays else max(0.0, gross - daily * (cdays - q)), n_emp)
    if edited_qty("earned") is not None:
        n_emp = _tidy(min(edited_qty("earned"), cdays))
        missing = cdays - n_emp
    absent_ded = edit("absent", absent_ded, lambda q: daily * q, absent_days)
    if edited_qty("absent") is not None:
        absent_days = _tidy(edited_qty("absent"))
    ot_system = ot_pay
    by_day = [x for x in ot_items if x["edited"]]
    if "ot" in ov:          # a total set by hand wins over the days
        ot_pay = edit("ot", ot_pay, lambda q: q * ot_rate, round(ot_system_min / 60.0, 4))
        if edited_qty("ot") is not None:
            ot_min = int(round(edited_qty("ot") * 60))
    elif by_day:
        ot_min = sum(x["minutes"] for x in ot_items)
        ot_pay = r2(ot_min / 60.0 * ot_rate)
        last = max(by_day, key=lambda x: x["at"] or "")
        edits.append({"field": "ot", "label": OVERRIDABLE["ot"]["ar"], "sign": 1, "system": ot_system, "value": ot_pay, "qty": round(ot_min / 60.0, 4),
                      "system_qty": round(ot_system_min / 60.0, 4), "by_day": True, "by": last["by"], "at": last["at"],
                      "note": "، ".join(dict.fromkeys(x["note"] for x in by_day if x["note"])) or None})
    late_ded = edit("late", late_ded)
    unpaid_ded = edit("unpaid", unpaid_ded)
    sick_ded = edit("sick", sick_ded)
    if ot_pay < ot_system - 0.005:
        warnings.append(f"الأوفر تايم بعد تعديلك {ot_pay:,.2f} أقل من حساب النظام {ot_system:,.2f}. أجر الساعات الإضافية حق للموظف (المادة 107)")
    raised = [e["label"] for e in edits if e["sign"] < 0 and e["value"] > e["system"] + 0.005]
    if raised:
        warnings.append(f"رفعت {' و'.join(raised)} عن حساب النظام. خلّ عندك مستند يثبت السبب")

    factor = (n_emp / cdays) if missing else 1.0
    g = labor.gosi(emp, cend.isoformat(), settings, factor)
    g["employee"] = edit("gosi", g["employee"])
    add_total = r2(sum(x["amount"] for x in adds))
    manual_capped = r2(sum(x["amount"] for x in deds if x["category"] != "retro"))
    retro_ded = r2(sum(x["amount"] for x in deds if x["category"] == "retro"))

    # Advances: the 10% cap (no written consent) applies to all such advances together (Art. 92).
    adv_items, adv_open, adv_warn = [], [], []
    loan_cap_left = gross * float(settings["max_loan_deduction_pct"]) / 100.0
    for adv in db.q("SELECT * FROM advances WHERE employee_id=? AND status IN ('approved','paid_off') AND start_cycle <= ? "
                    "ORDER BY id", (emp["id"], cend.isoformat())):
        bal = advance_balance(adv, exclude_run=run_id)
        if bal <= 0:
            continue
        adv_open.append((adv["id"], bal, bool(adv["employee_consent"])))
        inst = bal if final else min(float(adv["monthly_installment"] or bal), bal)
        if bal - inst < 1:
            inst = bal
        if not adv["employee_consent"] and not final:
            if inst > loan_cap_left:
                adv_warn.append(f"قسط السلفة رقم {adv['id']} خُفّض لحد 10% من الأجر لعدم وجود موافقة خطية (المادة 92)")
                inst = max(0.0, loan_cap_left)
            loan_cap_left -= inst
        if inst > 0:
            adv_items.append({"advance_id": adv["id"], "amount": r2(inst), "balance_after": r2(bal - inst)})

    # Art. 93: advances + other deductions may not exceed half the wage due; defer advances first.
    due = earned - absent_ded - unpaid_ded - sick_ded - late_ded + ot_pay + add_total
    cap93 = max(0.0, due) * float(settings["max_total_deduction_pct"]) / 100.0
    room = cap93 - manual_capped
    for a in adv_items:
        if not final and a["amount"] > room:
            new = r2(max(0.0, room))
            adv_warn.append(f"تأجل جزء من قسط السلفة رقم {a['advance_id']} ({r2(a['amount'] - new)}) لأن الحسميات تتجاوز نصف الأجر (المادة 93)")
            a["balance_after"] = r2(a["balance_after"] + a["amount"] - new)
            a["amount"] = new
        room -= a["amount"]
    adv_items = [a for a in adv_items if a["amount"] > 0]
    if manual_capped > cap93 + 0.005:
        warnings.append("الحسميات اليدوية وحدها تتجاوز نصف الأجر المستحق (المادة 93)")
    adv_total = r2(sum(a["amount"] for a in adv_items))

    # Never pay a negative net: defer advances before anything else.
    def _net():
        return r2(earned + ot_pay + add_total - absent_ded - unpaid_ded - sick_ded - late_ded - adv_total
                  - manual_capped - retro_ded - g["employee"])
    net = _net()
    if net < 0 and adv_items and not final:
        for a in reversed(adv_items):
            cut = min(a["amount"], -net)
            a["amount"] = r2(a["amount"] - cut)
            a["balance_after"] = r2(a["balance_after"] + cut)
            net = r2(net + cut)
            if net >= 0:
                break
        adv_items = [a for a in adv_items if a["amount"] > 0]
        adv_total = r2(sum(a["amount"] for a in adv_items))
        adv_warn.append("تأجل جزء من السلفة لأن الصافي كان بالسالب")
        net = _net()

    if "advance" in ov:
        # The owner's figure pays the oldest advance first and never more than what is still owed.
        left = edit("advance", adv_total)
        adv_items = []
        no_consent = 0.0
        for aid, bal, consent in adv_open:
            part = r2(min(left, bal))
            if part > 0:
                no_consent += 0 if consent else part
                adv_items.append({"advance_id": aid, "amount": part, "balance_after": r2(bal - part)})
                left = r2(left - part)
        adv_total = r2(sum(a["amount"] for a in adv_items))
        edits[-1]["value"] = adv_total
        if no_consent > gross * float(settings["max_loan_deduction_pct"]) / 100.0 + 0.005:
            warnings.append("قسط السلفة يتجاوز 10% من الأجر وما فيه موافقة خطية من الموظف (المادة 92)")
        if adv_total + manual_capped > cap93 + 0.005:
            warnings.append("السلف والحسميات اليدوية تتجاوز نصف الأجر المستحق (المادة 93)")
        net = _net()
    else:
        warnings += adv_warn

    net_ded = 0.0
    if "net" in ov:
        # A fixed net: the difference becomes its own line, so the payslip still adds up.
        before = net
        net = edit("net", net)
        diff = r2(net - before)
        if diff > 0:
            adds.append({"id": None, "amount": diff, "note": NET_ITEM_NOTE, "category": "net", "retro_for": None})
            add_total = r2(add_total + diff)
        elif diff < 0:
            net_ded = -diff
            deds.append({"id": None, "amount": net_ded, "note": NET_ITEM_NOTE, "category": "net", "retro_for": None})
    if net < 0:
        warnings.append("صافي الراتب بالسالب، راجع الحسميات")

    total_ded = r2(absent_ded + unpaid_ded + sick_ded + late_ded + adv_total + manual_capped + retro_ded + net_ded + g["employee"])
    system_net = net
    if edits or any(x["category"] != "retro" for x in adds + deds):
        system_net = compute_line(emp, cstart, cend, days, settings, run_id=run_id, prior_days=prior_days, final=final, manual=False)["net"]
    return {
        "employee_id": emp["id"], "emp_no": emp["emp_no"], "name_ar": emp["name_ar"], "name_en": emp.get("name_en"),
        "iban": emp.get("iban"), "bank": emp.get("bank"), "id_number": emp.get("id_number"), "is_saudi": bool(emp.get("is_saudi")),
        "cycle_start": cstart.isoformat(), "cycle_end": cend.isoformat(),
        "basic": r2(basic), "housing": r2(sal["housing"]), "transport": r2(sal["transport"]),
        "other_allowance": r2(sal["other_allowance"]), "gross": r2(gross),
        "daily_wage": r2(daily), "hourly_wage": round(hourly, 4), "ot_rate": round(ot_rate, 4),
        "employed_days": n_emp, "cycle_days": cdays, "earned": earned,
        "attendance": sm,
        "absent_days": absent_days, "absent_deduction": absent_ded,
        "late_minutes": late_min, "early_minutes": early_min, "late_deduction": late_ded, "pending_fix": pending_fix,
        "unpaid_leave_days": unpaid_days, "unpaid_leave_deduction": unpaid_ded,
        "sick": sick_detail, "sick_deduction": sick_ded,
        "ot_minutes": ot_min, "ot_system_minutes": ot_system_min, "ot_items": ot_items,
        "ot_pay": ot_pay,
        "advances": adv_items, "advance_deduction": adv_total,
        "additions": adds, "deductions": deds,
        "gosi_employee": g["employee"], "gosi_employer": g["employer"], "gosi_base": g["base"],
        "total_deductions": total_ded, "net": net, "warnings": warnings,
        "additions_total": add_total, "deductions_total": r2(manual_capped + retro_ded + net_ded),
        "advance_balance": r2(sum(x[1] for x in adv_open)),
        "edits": edits, "by_amount": by_amount, "system_net": system_net,
    }


def employees_in_cycle(cstart, cend):
    """Everyone employed for at least one day of the cycle. An inactive record needs an end date."""
    return db.q("SELECT * FROM employees WHERE hire_date <= ? AND (end_date IS NULL OR end_date = '' OR end_date >= ?) "
                "AND NOT (status='inactive' AND (end_date IS NULL OR end_date='')) ORDER BY emp_no",
                (cend.isoformat(), cstart.isoformat()))


def _lines(emps, cstart, cend, settings, run_id=None):
    att = attendance.compute(emps, cstart - timedelta(days=6), cend)
    out = []
    for e in emps:
        allr = att[e["id"]]
        out.append(compute_line(e, cstart, cend, allr[6:], settings, run_id=run_id, prior_days=allr[:6]))
    return out


def preview(cycle_end, employee_ids=None):
    s = db.get_settings()
    cstart, cend = cycle_by_end(cycle_end, s["cycle_start_day"])
    emps = employees_in_cycle(cstart, cend)
    if employee_ids:
        emps = [e for e in emps if e["id"] in employee_ids]
    return _lines(emps, cstart, cend, s)


def _compute_into(rid, cstart, cend, settings):
    emps = employees_in_cycle(cstart, cend)
    lines = _lines(emps, cstart, cend, settings, run_id=rid)
    totals = {"employees": 0, "gross": 0, "earned": 0, "ot_pay": 0, "deductions": 0, "net": 0,
              "gosi_employer": 0, "gosi_employee": 0, "additions": 0, "system_net": 0, "edited": 0, "warnings": 0, "pending_fix": 0}
    db.conn().execute("DELETE FROM payroll_lines WHERE run_id=?", (rid,))
    for line in lines:
        db.conn().execute("INSERT INTO payroll_lines(run_id, employee_id, data, net) VALUES (?,?,?,?)",
                          (rid, line["employee_id"], json.dumps(line, ensure_ascii=False), line["net"]))
        totals["employees"] += 1
        for k_line, k_tot in (("gross", "gross"), ("earned", "earned"), ("ot_pay", "ot_pay"),
                              ("total_deductions", "deductions"), ("net", "net"),
                              ("gosi_employer", "gosi_employer"), ("gosi_employee", "gosi_employee"),
                              ("additions_total", "additions"), ("system_net", "system_net")):
            totals[k_tot] = r2(totals[k_tot] + line[k_line])
        totals["edited"] += 1 if line["edits"] or line["additions"] or line["deductions"] else 0
        totals["warnings"] += len(line["warnings"])
        totals["pending_fix"] += line["attendance"]["missing_punch"]
    db.conn().execute("UPDATE payroll_runs SET totals=?, computed_at=? WHERE id=?", (json.dumps(totals), db.now_s(), rid))
    return lines


def locked(status):
    return ("المسير مرفوع للموافقة. اسحبه أولًا عشان تعدل عليه" if status == "submitted"
            else "المسير معتمد. أعد فتحه أولًا عشان تعدل عليه")


def approver():
    """The dashboard user whose approval the payroll needs, or None when one step is enough."""
    aid = db.get_settings().get("payroll_approver")
    return db.q1("SELECT id, username, name, active, role FROM admins WHERE id=?", (aid,)) if aid else None


def user_name(u):
    return (u.get("name") or u.get("username") or "") if u else ""


def compute_run(cycle_end, actor):
    s = db.get_settings()
    cstart, cend = cycle_by_end(cycle_end, s["cycle_start_day"])
    with LOCK, db.tx():
        db.conn().execute("INSERT OR IGNORE INTO payroll_runs(cycle_start, cycle_end, pay_date, status, created_by, created_at) "
                          "VALUES (?,?,?,?,?,?)", (cstart.isoformat(), cend.isoformat(), pay_date_for(cend, s), "draft", actor, db.now_s()))
        run = dict(db.conn().execute("SELECT * FROM payroll_runs WHERE cycle_end=?", (cend.isoformat(),)).fetchone())
        if run["status"] not in ("draft", "submitted"):
            raise PayrollError(locked(run["status"]))
        _compute_into(run["id"], cstart, cend, s)
    db.audit(actor, "payroll.compute", "payroll_run", run["id"], {"cycle_end": cend.isoformat()})
    return run["id"]


def set_ot(employee_id, item, minutes, note, actor):
    """Set one day's (or week's) overtime by hand; None goes back to the system's figure. Inside a transaction."""
    if minutes is None:
        db.conn().execute("DELETE FROM ot_overrides WHERE employee_id=? AND item=?", (employee_id, item))
        return
    db.conn().execute("INSERT INTO ot_overrides(employee_id, item, minutes, note, created_by, created_at) VALUES (?,?,?,?,?,?) "
                      "ON CONFLICT(employee_id, item) DO UPDATE SET minutes=excluded.minutes, note=excluded.note, "
                      "created_by=excluded.created_by, created_at=excluded.created_at", (employee_id, item, int(minutes), note, actor, db.now_s()))


def _cycle_ot_items(employee_id, cstart, cend):
    return [r["item"] for r in db.q("SELECT item FROM ot_overrides WHERE employee_id=?", (employee_id,))
            if str(cstart) <= r["item"].replace("week:", "") <= str(cend)]


def save_line(rid, employee_id, overrides, items, note, actor, ot_items=None, ot_reset=False):
    """Apply the owner's changes to one employee, then recompute the run, all or nothing.
    `ot_items`: {date or "week:<Saturday>": minutes, or None for the system's figure}; `ot_reset` drops every overtime change.
    `overrides`: {field: None | {"amount": x} | {"qty": x}}; a field that is not mentioned stays as it is.
    `items`: None (untouched) or the full list of additions and deductions this employee should have."""
    with LOCK, db.tx():
        run = db.conn().execute("SELECT * FROM payroll_runs WHERE id=?", (rid,)).fetchone()
        if not run:
            raise PayrollError("المسير غير موجود")
        if run["status"] != "draft":
            raise PayrollError(locked(run["status"]))
        if not db.conn().execute("SELECT 1 FROM payroll_lines WHERE run_id=? AND employee_id=?", (rid, employee_id)).fetchone():
            raise PayrollError("الموظف مو موجود في هذا المسير")
        cend = run["cycle_end"]
        before = overrides_for(employee_id, cend)
        log = {"employee_id": employee_id, "cycle_end": cend}
        changes = {}
        if ot_reset:
            overrides = {**overrides, "ot": None}
            for key in _cycle_ot_items(employee_id, run["cycle_start"], cend):
                set_ot(employee_id, key, None, None, actor)
            changes["ot"] = "system"
        for key, minutes in (ot_items or {}).items():
            if not (run["cycle_start"] <= key.replace("week:", "") <= cend):
                raise PayrollError("اليوم خارج دورة هذا المسير")
            set_ot(employee_id, key, minutes, note, actor)
            changes.setdefault("ot_days", {})[key] = "system" if minutes is None else minutes
        for field, o in overrides.items():
            old = before.get(field)
            if o is None:
                if old:
                    db.conn().execute("DELETE FROM pay_overrides WHERE id=?", (old["id"],))
                    changes[field] = "system"
                continue
            db.conn().execute("INSERT INTO pay_overrides(employee_id, cycle_end, field, amount, qty, note, created_by, created_at) "
                              "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(employee_id, cycle_end, field) DO UPDATE SET amount=excluded.amount, "
                              "qty=excluded.qty, note=excluded.note, created_by=excluded.created_by, created_at=excluded.created_at",
                              (employee_id, cend, field, o.get("amount"), o.get("qty"), note, actor, db.now_s()))
            changes[field] = o
        if changes:
            log["changes"] = changes
            if note:
                log["note"] = note
        if items is not None:
            have = {r["id"]: dict(r) for r in db.conn().execute(
                "SELECT * FROM pay_adjustments WHERE employee_id=? AND cycle_end=?", (employee_id, cend)).fetchall()}
            keep = set()
            for it in items:
                if it.get("id"):
                    if it["id"] not in have:
                        raise PayrollError("بند من البنود انحذف من مكان ثاني. حدّث الصفحة")
                    keep.add(it["id"])
                    db.conn().execute("UPDATE pay_adjustments SET kind=?, amount=?, note=?, category=? WHERE id=?",
                                      (it["kind"], it["amount"], it["note"], it["category"], it["id"]))
                else:
                    db.conn().execute("INSERT INTO pay_adjustments(employee_id, cycle_end, kind, amount, note, category, created_by, created_at) "
                                      "VALUES (?,?,?,?,?,?,?,?)", (employee_id, cend, it["kind"], it["amount"], it["note"], it["category"], actor, db.now_s()))
            for aid in set(have) - keep:
                db.conn().execute("DELETE FROM pay_adjustments WHERE id=?", (aid,))
            log["items"] = [{k: it.get(k) for k in ("kind", "amount", "note")} for it in items]
        lines = _compute_into(rid, labor.d(run["cycle_start"]), labor.d(cend), db.get_settings())
    db.audit(actor, "payroll.edit", "payroll_run", rid, log)
    return next(x for x in lines if x["employee_id"] == employee_id)


def get_run(rid):
    run = db.q1("SELECT * FROM payroll_runs WHERE id=?", (rid,))
    if not run:
        return None
    run["totals"] = json.loads(run["totals"] or "{}")
    run["lines"] = [json.loads(r["data"]) for r in db.q("SELECT data FROM payroll_lines WHERE run_id=? ORDER BY id", (rid,))]
    return run


MONEY_KEYS = ("earned", "ot_pay", "absent_deduction", "late_deduction", "unpaid_leave_deduction", "sick_deduction",
              "advance_deduction", "additions_total", "deductions_total", "gosi_employee", "gosi_employer", "net")


def changed_since(run):
    """Names of the employees whose pay would come out different now (attendance, leave or salary changed since)."""
    now = {x["employee_id"]: x for x in _lines(employees_in_cycle(labor.d(run["cycle_start"]), labor.d(run["cycle_end"])),
                                              labor.d(run["cycle_start"]), labor.d(run["cycle_end"]), db.get_settings(), run_id=run["id"])}
    old = {}
    for r in db.q("SELECT data FROM payroll_lines WHERE run_id=? ORDER BY id", (run["id"],)):
        ln = json.loads(r["data"])
        old[ln["employee_id"]] = ln
    return [(now.get(i) or old[i])["name_ar"] for i in sorted(set(now) | set(old))
            if i not in now or i not in old or any(abs((now[i].get(k) or 0) - (old[i].get(k) or 0)) >= 0.005 for k in MONEY_KEYS)]


def _run_in_tx(rid):
    run = db.conn().execute("SELECT * FROM payroll_runs WHERE id=?", (rid,)).fetchone()
    if not run:
        raise PayrollError("المسير غير موجود")
    return dict(run)


def submit_run(rid, actor, user):
    """Hand the run to its approver. The figures are recomputed once more, then locked as he will see them."""
    with LOCK, db.tx():
        run = _run_in_tx(rid)
        ap = approver()
        if not ap:
            raise PayrollError("ما فيه أحد محدد للموافقة على المسير. حدده من الإعدادات، أو اعتمده مباشرة")
        if not ap["active"]:
            raise PayrollError(f"حساب {user_name(ap)} موقوف. غيّر اللي يوافق على المسير من الإعدادات")
        if ap["id"] == user["id"]:
            raise PayrollError("أنت اللي توافق على المسير، فلازم يرفعه شخص ثاني")
        if run["status"] != "draft":
            raise PayrollError("المسير مرفوع أو معتمد مسبقًا")
        _compute_into(rid, labor.d(run["cycle_start"]), labor.d(run["cycle_end"]), db.get_settings())
        db.conn().execute("UPDATE payroll_runs SET status='submitted', submitted_by=?, submitted_by_name=?, submitted_at=?, "
                          "return_note=NULL, returned_by_name=NULL, returned_at=NULL WHERE id=?", (user["id"], user_name(user), db.now_s(), rid))
    db.audit(actor, "payroll.submit", "payroll_run", rid, {"to": ap["username"]})


def return_run(rid, actor, user, note=None):
    """Back to draft: the approver returns it with a note, or whoever prepared it takes it back."""
    with LOCK, db.tx():
        run = _run_in_tx(rid)
        if run["status"] != "submitted":
            raise PayrollError("المسير مو مرفوع للموافقة")
        ap = approver()
        returning = bool(ap and ap["id"] == user["id"])
        if returning and not note:
            raise PayrollError("اكتب وش المطلوب تعديله")
        db.conn().execute("UPDATE payroll_runs SET status='draft', submitted_by=NULL, submitted_by_name=NULL, submitted_at=NULL, "
                          "return_note=?, returned_by_name=?, returned_at=? WHERE id=?",
                          (note, user_name(user), db.now_s(), rid) if returning else (None, None, None, rid))
    db.audit(actor, "payroll.return" if returning else "payroll.withdraw", "payroll_run", rid, {"note": note} if returning else None)


def approve_run(rid, actor, user=None, seen=None):
    """Locks the run and records advance installments. With an approver set, only he approves, only after it was
    submitted, and only the figures he was looking at (`seen` is the run's computed_at on his screen)."""
    s = db.get_settings()
    with LOCK, db.tx():
        run = _run_in_tx(rid)
        ap = approver()
        if run["status"] not in ("draft", "submitted"):
            raise PayrollError("المسير معتمد مسبقًا")
        if ap:
            if not user or user["id"] != ap["id"]:
                raise PayrollError(f"المسير يوافق عليه {user_name(ap)}")
            if run["status"] != "submitted":
                raise PayrollError("المسير لازم يرتفع لك أولًا")
        if run["status"] == "submitted":
            names = changed_since(run)
            if names or (seen and seen != run["computed_at"]):
                raise PayrollError("تغيرت أرقام المسير بعد ما ارتفع" + (f" ({'، '.join(names[:5])})" if names else "")
                                   + ". حدّث الأرقام وراجعها قبل الموافقة")
        lines = _compute_into(rid, labor.d(run["cycle_start"]), labor.d(run["cycle_end"]), s)
        for line in lines:
            for a in line["advances"]:
                db.conn().execute("INSERT OR REPLACE INTO advance_deductions(advance_id, run_id, amount) VALUES (?,?,?)",
                                  (a["advance_id"], rid, a["amount"]))
                if a["balance_after"] <= 0:
                    db.conn().execute("UPDATE advances SET status='paid_off' WHERE id=?", (a["advance_id"],))
        cur = db.conn().execute("UPDATE payroll_runs SET status='approved', approved_at=?, approved_by_name=?, return_note=NULL, "
                                "returned_by_name=NULL, returned_at=NULL WHERE id=? AND status=?", (db.now_s(), user_name(user), rid, run["status"]))
        if cur.rowcount != 1:
            raise PayrollError("تغيرت حالة المسير، حدّث الصفحة")
    db.audit(actor, "payroll.approve", "payroll_run", rid)


def publish_run(rid, actor):
    with LOCK:
        cur = db.conn().execute("UPDATE payroll_runs SET status='published', published_at=? WHERE id=? AND status='approved'",
                                (db.now_s(), rid))
        if cur.rowcount != 1:
            raise PayrollError("اعتمد المسير قبل نشره للموظفين")
    db.audit(actor, "payroll.publish", "payroll_run", rid)


def reopen_run(rid, actor):
    with LOCK, db.tx():
        run = _run_in_tx(rid)
        if run["status"] in ("draft", "submitted"):
            raise PayrollError("المسير مفتوح أصلًا")
        # Later corrections to this cycle went to the next payroll as settlements. Reopened, this run counts them itself.
        for a in db.q("SELECT a.id, r.status FROM pay_adjustments a LEFT JOIN payroll_runs r ON r.cycle_end=a.cycle_end WHERE a.retro_for=?",
                      (run["cycle_end"],)):
            if a["status"] not in (None, "draft"):
                raise PayrollError("فيه تسوية لهذه الدورة داخل مسير بعدها مرفوع أو معتمد. افتح المسير الأحدث أولًا")
            db.conn().execute("DELETE FROM pay_adjustments WHERE id=?", (a["id"],))
        ids = [r["advance_id"] for r in db.conn().execute("SELECT advance_id FROM advance_deductions WHERE run_id=?", (rid,)).fetchall()]
        db.conn().execute("DELETE FROM advance_deductions WHERE run_id=?", (rid,))
        for aid in ids:
            db.conn().execute("UPDATE advances SET status='approved' WHERE id=? AND status='paid_off'", (aid,))
        db.conn().execute("UPDATE payroll_runs SET status='draft', approved_at=NULL, approved_by_name=NULL, published_at=NULL, "
                          "submitted_by=NULL, submitted_by_name=NULL, submitted_at=NULL WHERE id=?", (rid,))
    db.audit(actor, "payroll.reopen", "payroll_run", rid)


def closed_run_for(day):
    """The approved/published run whose cycle contains this day, if any."""
    return db.q1("SELECT * FROM payroll_runs WHERE cycle_start <= ? AND cycle_end >= ? AND status IN ('approved','published')", (str(day), str(day)))


def open_cycle_end_after(cend):
    """The first cycle after `cend` that is still open for changes."""
    s = db.get_settings()
    nxt = cycle_for(labor.d(cend) + timedelta(days=1), s["cycle_start_day"])[1]
    for _ in range(24):
        run = db.q1("SELECT status FROM payroll_runs WHERE cycle_end=?", (nxt.isoformat(),))
        if not run or run["status"] == "draft":
            return nxt
        nxt = cycle_for(nxt + timedelta(days=1), s["cycle_start_day"])[1]
    return nxt


def retro_check(employee_id, day, actor):
    """A change inside a closed cycle (leave, excuse, punch) becomes an adjustment in the next open payroll."""
    run = closed_run_for(day)
    if not run:
        return None
    stored = db.q1("SELECT data FROM payroll_lines WHERE run_id=? AND employee_id=?", (run["id"], employee_id))
    emp = db.q1("SELECT * FROM employees WHERE id=?", (employee_id,))
    if not stored or not emp:
        return None
    s = db.get_settings()
    cstart, cend = labor.d(run["cycle_start"]), labor.d(run["cycle_end"])
    new = _lines([emp], cstart, cend, s, run_id=run["id"])[0]
    old = json.loads(stored["data"])
    already = db.q1("SELECT COALESCE(SUM(CASE WHEN kind='addition' THEN amount ELSE -amount END),0) s FROM pay_adjustments "
                    "WHERE employee_id=? AND retro_for=?", (employee_id, run["cycle_end"]))["s"]
    # Compare before advances, GOSI and manual items, which do not change retroactively.
    def core(l):
        return l["earned"] + l["ot_pay"] - l["absent_deduction"] - l["unpaid_leave_deduction"] - l["sick_deduction"] - l["late_deduction"]
    diff = r2(core(new) - core(old) - already)
    if abs(diff) < 0.01:
        return None
    target = open_cycle_end_after(cend).isoformat()
    aid = db.x("INSERT INTO pay_adjustments(employee_id, cycle_end, kind, amount, note, category, retro_for, created_by, created_at) "
               "VALUES (?,?,?,?,?,?,?,?,?)", (employee_id, target, "addition" if diff > 0 else "deduction", abs(diff),
                                             f"تسوية بأثر رجعي لدورة {run['cycle_start']} إلى {run['cycle_end']}", "retro",
                                             run["cycle_end"], actor, db.now_s()))
    db.audit(actor, "payroll.retro", "pay_adjustment", aid, {"employee_id": employee_id, "cycle": run["cycle_end"], "diff": diff})
    return {"cycle_end": target, "amount": diff}


def export_csv(rid):
    import csv
    import io
    run = get_run(rid)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["رقم الموظف", "الاسم", "رقم الهوية/الإقامة", "البنك", "الآيبان", "الأساسي", "السكن", "النقل", "بدلات أخرى", "إجمالي الراتب",
                "المستحق عن أيام الدورة", "أيام الغياب", "خصم الغياب", "دقائق التأخير والخروج المبكر", "خصم التأخير",
                "خصم إجازة بدون أجر", "خصم الإجازة المرضية", "ساعات الأوفر تايم", "مبلغ الأوفر تايم", "قسط السلف",
                "إضافات", "حسميات أخرى", "التأمينات (الموظف)", "التأمينات (المنشأة)", "إجمالي الحسميات", "الصافي"])
    def safe(v):
        v = str(v or "")
        return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v

    for ln in run["lines"]:
        w.writerow([safe(ln["emp_no"]), safe(ln["name_ar"]), safe(ln.get("id_number")), safe(ln.get("bank")), safe(ln.get("iban")), ln["basic"], ln["housing"],
                    ln["transport"], ln["other_allowance"], ln["gross"], ln["earned"], "" if "absent" in ln.get("by_amount", ()) else ln["absent_days"],
                    ln["absent_deduction"], ln["late_minutes"] + ln["early_minutes"], ln["late_deduction"],
                    ln["unpaid_leave_deduction"], ln["sick_deduction"], "" if "ot" in ln.get("by_amount", ()) else round(ln["ot_minutes"] / 60, 2), ln["ot_pay"],
                    ln["advance_deduction"], r2(sum(a["amount"] for a in ln["additions"])),
                    r2(sum(a["amount"] for a in ln["deductions"])), ln["gosi_employee"], ln["gosi_employer"],
                    ln["total_deductions"], ln["net"]])
    return "﻿" + buf.getvalue()
