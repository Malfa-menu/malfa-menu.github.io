"""Payroll for an attendance cycle (default 21st → 20th), following Malfa's rules and the Labor Law."""
import hashlib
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
    cash = db.q1("SELECT COALESCE(SUM(amount),0) s FROM advance_payments WHERE advance_id=?", (adv["id"],))["s"]
    return r2((adv["approved_amount"] or adv["amount"]) - paid - cash)


SALARY_PARTS = ("basic", "housing", "transport", "other_allowance")


def salary_for(emp, on_date):
    """Salary components in force on a date (salary history), falling back to the employee record."""
    h = db.q1("SELECT * FROM salary_history WHERE employee_id=? AND effective_date <= ? ORDER BY effective_date DESC, id DESC LIMIT 1",
              (emp["id"], str(on_date)))
    src = h or emp
    return {k: float(src[k] or 0) for k in SALARY_PARTS}


def salary_days(emp, dates):
    """{date: salary components} for the days of a cycle, so a raise counts from its own day."""
    hist = db.q("SELECT * FROM salary_history WHERE employee_id=? AND effective_date <= ? ORDER BY effective_date, id",
                (emp["id"], dates[-1] if dates else ""))
    out = {}
    for day in dates:
        src = next((h for h in reversed(hist) if h["effective_date"] <= day), emp)
        out[day] = {k: float(src[k] or 0) for k in SALARY_PARTS}
    return out


def pay_for_days(gross, daily, cycle_days, n, div=30):
    """Pay for `n` days out of the cycle at the ÷30 rate. A missing day costs one day, and a day worked is never paid less than a day."""
    if n <= 0:
        return 0.0
    if n >= cycle_days:
        return gross
    return max(gross - daily * (cycle_days - n), daily * min(n, div))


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

    # A raise inside the cycle counts from its own day: every day keeps the salary that was in force on it.
    by_day = salary_days(emp, [r["date"] for r in employed])
    monthly = {day: sum(x.values()) for day, x in by_day.items()}
    segments = []
    for day in sorted(monthly):
        if segments and segments[-1]["gross"] == r2(monthly[day]):
            segments[-1]["days"] += 1
        else:
            segments.append({"from": day, "gross": r2(monthly[day]), "days": 1})
    split = len(segments) > 1
    if split:
        low = min(monthly.values())
        gross_due = low + sum((x["gross"] - low) * x["days"] for x in segments) / n_emp       # his average salary, for days typed by hand
    else:
        gross_due = gross

    def daily_on(day):
        return monthly.get(day, gross) / div if split else daily

    def ot_rate_on(day):
        x = by_day.get(day)
        if not split or not x:
            return ot_rate
        return sum(x.values()) / div / hours + x["basic"] / div / hours * float(settings["ot_basic_pct"]) / 100.0
    sm = attendance.summarize(employed)
    any_punch = any(r["punches"] for r in employed)
    no_pin = not emp.get("device_pin") and not attendance.mobile_allowed(emp, settings) and not any_punch
    tracked = [r for r in employed if r["status"] != "untracked"]

    absent_days = sm["absent"]
    absences = [r for r in employed if r["status"] == "absent"]
    if absent_days and (no_pin or (tracked and not any_punch)):
        # No punch at all usually means the device, not the man. Only the days the management confirmed are deducted.
        sure = [r for r in absences if "confirmed" in r["flags"]]
        why = "الموظف ما له رقم بصمة" if no_pin else "ما وصلت لهذا الموظف أي بصمة في الدورة كلها"
        if sure:
            left = len(absences) - len(sure)
            warnings.append(f"{why}. انخصمت أيام الغياب اللي أكدتها ({len(sure)})" + (f"، والباقي بدون تأكيد ({left}) ما انخصم" if left else ""))
        else:
            warnings.append(f"{why}، فما انخصم غياب. أكّد أيام غيابه من الحضور، أو تأكد إنه مسجل في جهاز البصمة")
        absences, absent_days = sure, len(sure)
    if sm["unscheduled"]:
        warnings.append(f"الموظف بدون جدول أسبوعي ({sm['unscheduled']} يوم): ما انحسب له غياب ولا أوفر تايم. حدد جدوله")
    unpaid_days = sum(1 for r in employed if r["status"] == "leave" and
                      labor.LEAVE_TYPES.get(r["leave_type"], {}).get("paid") == "none")

    # Earned pay: gross minus missing days at the ÷30 rate (one missing day always costs one day).
    earned = pay_for_days(gross_due, gross_due / div, cdays, n_emp, div)
    if split:       # everyone's days at the lowest salary, plus each part's own days of what is above it
        earned = min(max(monthly.values()), pay_for_days(low, low / div, cdays, n_emp, div)
                     + sum(min(x["days"], div) * (x["gross"] - low) / div for x in segments))
    absent_ded = sum(daily_on(r["date"]) for r in absences)
    unpaid_ded = sum(daily_on(r["date"]) for r in employed if r["status"] == "leave"
                     and labor.LEAVE_TYPES.get(r["leave_type"], {}).get("paid") == "none")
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
            sick_ded += daily_on(dd) * (1 - f)
            sick_detail["full" if f == 1 else ("three_quarters" if f == 0.75 else "unpaid")] += 1
    sick_ded = min(sick_ded, max(0.0, earned - absent_ded - unpaid_ded))

    # Late / early: wage of the minutes missed. Days with a missing punch wait until they are fixed.
    late_min = early_min = 0
    late_ded = 0.0
    if not no_pin:
        for r in employed:
            if "missing_punch" in r["flags"] or r.get("cover"):
                continue
            per_min = daily_on(r["date"]) / max(hours * 60, r.get("sched_min") or 0)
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
    for x in ot_items:
        x["rate"] = round(ot_rate_on(x["key"].replace("week:", "")), 4)
    ot_system_min = sum(x["system"] for x in ot_items)
    ot_min = ot_system_min

    def ot_money(key):
        return sum(x[key] / 60.0 * ot_rate_on(x["key"].replace("week:", "")) for x in ot_items)
    ot_pay = ot_money("system")

    adds, deds = [], []
    for a in db.q("SELECT * FROM pay_adjustments WHERE employee_id=? AND cycle_end=? AND void IS NULL ORDER BY id", (emp["id"], cend.isoformat())):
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

    earned = edit("earned", earned, lambda q: pay_for_days(gross_due, gross_due / div, cdays, q, div), n_emp)
    if edited_qty("earned") is not None:
        n_emp = _tidy(min(edited_qty("earned"), cdays))
        missing = cdays - n_emp
    absent_ded = edit("absent", absent_ded, lambda q: daily * q, absent_days)
    if edited_qty("absent") is not None:
        absent_days = _tidy(edited_qty("absent"))
    ot_system = ot_pay
    ot_edited = [x for x in ot_items if x["edited"]]
    if "ot" in ov:          # a total set by hand wins over the days
        ot_pay = edit("ot", ot_pay, lambda q: q * ot_rate, round(ot_system_min / 60.0, 4))
        if edited_qty("ot") is not None:
            ot_min = int(round(edited_qty("ot") * 60))
    elif ot_edited:
        ot_min = sum(x["minutes"] for x in ot_items)
        ot_pay = r2(ot_money("minutes"))
        last = max(ot_edited, key=lambda x: x["at"] or "")
        edits.append({"field": "ot", "label": OVERRIDABLE["ot"]["ar"], "sign": 1, "system": ot_system, "value": ot_pay, "qty": round(ot_min / 60.0, 4),
                      "system_qty": round(ot_system_min / 60.0, 4), "by_day": True, "by": last["by"], "at": last["at"],
                      "note": "، ".join(dict.fromkeys(x["note"] for x in ot_edited if x["note"])) or None})
    late_ded = edit("late", late_ded)
    unpaid_ded = edit("unpaid", unpaid_ded)
    sick_ded = edit("sick", sick_ded)
    if ot_pay < ot_system - 0.005:
        warnings.append(f"الأوفر تايم بعد تعديلك {ot_pay:,.2f} أقل من حساب النظام {ot_system:,.2f}. أجر الساعات الإضافية حق للموظف (المادة 107)")
    for e in edits:
        if e["field"] == "ot" or (e["value"] - e["system"]) * e["sign"] >= -0.005:
            continue
        cut = abs(e["value"] - e["system"])
        warnings.append(f"تعديلك على {e['label']} يخصم من الموظف {cut:,.2f}. الحسم بدون سبب نظامي أو موافقة خطية مخالف (المادتين 92 و93)")
    loose = r2(sum(x["amount"] for x in deds if x["category"] == "other"))
    if loose:
        warnings.append(f"حسم {loose:,.2f} بدون سند نظامي. يحتاج موافقة خطية من الموظف (المادة 92)")

    factor = (n_emp / cdays) if missing else 1.0
    g = labor.gosi(emp, cend.isoformat(), settings, factor, sal)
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
    room = cap93 - manual_capped - g["employee"]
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
        if adv_total + manual_capped + g["employee"] > cap93 + 0.005:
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
            warnings.append(f"تثبيت الصافي يخصم {net_ded:,.2f} من الموظف. الحسم بدون سبب نظامي أو موافقة خطية مخالف (المادتين 92 و93)")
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
        "segments": segments if split else [], "days_gross": gross_due, "daily_wage": r2(daily), "hourly_wage": round(hourly, 4), "ot_rate": round(ot_rate, 4),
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
        "missing_dates": [r["date"] for r in employed if "missing_punch" in r["flags"]],
        "absent_dates": [r["date"] for r in absences],
        "late_dates": [{"date": r["date"], "late": r["late"], "early": r["early"]} for r in employed
                       if (r["late"] or r["early"]) and "missing_punch" not in r["flags"] and not r.get("cover")] if late_ded else [],
        "edit_key": edit_key(emp["id"], cstart, cend) if manual else None,
    }


def edit_key(employee_id, cstart, cend):
    """A fingerprint of everything entered by hand for this employee in this cycle. Two people on the same sheet: the second one
    to save is told, and nothing of the first one's work is lost."""
    rows = db.q("SELECT field, amount, qty, note FROM pay_overrides WHERE employee_id=? AND cycle_end=? ORDER BY field", (employee_id, str(cend)))
    rows += db.q("SELECT id, kind, amount, note, category FROM pay_adjustments WHERE employee_id=? AND cycle_end=? AND void IS NULL ORDER BY id",
                 (employee_id, str(cend)))
    rows += [r for r in db.q("SELECT item, minutes, note FROM ot_overrides WHERE employee_id=? ORDER BY item", (employee_id,))
             if str(cstart) <= r["item"].replace("week:", "") <= str(cend)]
    return hashlib.sha1(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def settled_line(line, settlement):
    """An employee whose final settlement already paid this cycle: he stays on the run, with nothing left to pay."""
    zero = {k: 0.0 for k in ("earned", "absent_deduction", "late_deduction", "unpaid_leave_deduction", "sick_deduction", "ot_pay",
                             "advance_deduction", "gosi_employee", "total_deductions", "net", "additions_total", "deductions_total", "system_net")}
    return {**line, **zero, "ot_minutes": 0, "ot_items": [], "advances": [], "additions": [], "deductions": [], "edits": [], "by_amount": [],
            "absent_days": 0, "late_minutes": 0, "early_minutes": 0, "missing_dates": [], "absent_dates": [], "late_dates": [],
            "settled": {"id": settlement["id"], "date": settlement["created_at"][:10], "end_date": settlement["end_date"]},
            "warnings": [f"انصرف راتبه في المخالصة بتاريخ {settlement['created_at'][:10]}"]}


def employees_in_cycle(cstart, cend):
    """Everyone employed for at least one day of the cycle. An inactive record needs an end date."""
    return db.q("SELECT * FROM employees WHERE hire_date <= ? AND (end_date IS NULL OR end_date = '' OR end_date >= ?) "
                "AND NOT (status='inactive' AND (end_date IS NULL OR end_date='')) ORDER BY emp_no",
                (cend.isoformat(), cstart.isoformat()))


def _lines(emps, cstart, cend, settings, run_id=None):
    att = attendance.compute(emps, cstart - timedelta(days=6), cend, settings=settings)
    settled = {r["employee_id"]: r for r in db.q("SELECT * FROM settlements WHERE cycle_end=?", (cend.isoformat(),))}
    out = []
    for e in emps:
        allr = att[e["id"]]
        line = compute_line(e, cstart, cend, allr[6:], settings, run_id=run_id, prior_days=allr[:6])
        done = settled.get(e["id"])
        out.append(settled_line(line, done) if done and json.loads(done["data"]).get("covers_cycle") else line)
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
              "gosi_employer": 0, "gosi_employee": 0, "advance": 0, "additions": 0, "system_net": 0, "edited": 0, "warnings": 0, "pending_fix": 0}
    db.conn().execute("DELETE FROM payroll_lines WHERE run_id=?", (rid,))
    for line in lines:
        db.conn().execute("INSERT INTO payroll_lines(run_id, employee_id, data, net) VALUES (?,?,?,?)",
                          (rid, line["employee_id"], json.dumps(line, ensure_ascii=False), line["net"]))
        totals["employees"] += 1
        for k_line, k_tot in (("gross", "gross"), ("earned", "earned"), ("ot_pay", "ot_pay"),
                              ("total_deductions", "deductions"), ("net", "net"),
                              ("gosi_employer", "gosi_employer"), ("gosi_employee", "gosi_employee"),
                              ("additions_total", "additions"), ("system_net", "system_net"), ("advance_deduction", "advance")):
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
        if run["status"] == "draft":
            sweep_last_closed(cend, actor)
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


def save_line(rid, employee_id, overrides, items, note, actor, ot_items=None, ot_reset=False, seen=None):
    """Apply the owner's changes to one employee, then recompute the run, all or nothing.
    `ot_items`: {date or "week:<Saturday>": minutes, or None for the system's figure}; `ot_reset` drops every overtime change.
    `overrides`: {field: None | {"amount": x} | {"qty": x}}; a field that is not mentioned stays as it is.
    `items`: None (untouched) or the full list of additions and deductions this employee should have.
    `seen`: the edit_key on the screen; someone else's changes since then stop the save instead of being lost."""
    with LOCK, db.tx():
        run = db.conn().execute("SELECT * FROM payroll_runs WHERE id=?", (rid,)).fetchone()
        if not run:
            raise PayrollError("المسير غير موجود")
        if run["status"] != "draft":
            raise PayrollError(locked(run["status"]))
        if not db.conn().execute("SELECT 1 FROM payroll_lines WHERE run_id=? AND employee_id=?", (rid, employee_id)).fetchone():
            raise PayrollError("الموظف مو موجود في هذا المسير")
        cend = run["cycle_end"]
        if seen and seen != edit_key(employee_id, run["cycle_start"], cend):
            raise PayrollError("فيه أحد عدّل على راتب هذا الموظف بعد ما فتحت الصفحة. حدّثها وعدّل من جديد عشان ما يضيع شغله")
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
            why = (o or {}).get("note") or note
            old = before.get(field)
            if o is None:
                if old:
                    db.conn().execute("DELETE FROM pay_overrides WHERE id=?", (old["id"],))
                    changes[field] = "system"
                continue
            db.conn().execute("INSERT INTO pay_overrides(employee_id, cycle_end, field, amount, qty, note, created_by, created_at) "
                              "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(employee_id, cycle_end, field) DO UPDATE SET amount=excluded.amount, "
                              "qty=excluded.qty, note=excluded.note, created_by=excluded.created_by, created_at=excluded.created_at",
                              (employee_id, cend, field, o.get("amount"), o.get("qty"), why, actor, db.now_s()))
            changes[field] = o
        if changes:
            log["changes"] = changes
            if note:
                log["note"] = note
        if items is not None:
            have = {r["id"]: dict(r) for r in db.conn().execute(
                "SELECT * FROM pay_adjustments WHERE employee_id=? AND cycle_end=? AND void IS NULL", (employee_id, cend)).fetchall()}
            keep = set()
            for it in items:
                if it.get("id"):
                    if it["id"] not in have:
                        raise PayrollError("بند من البنود انحذف من مكان ثاني. حدّث الصفحة")
                    keep.add(it["id"])
                    was = have[it["id"]]
                    rest = r2(was["amount"] - it["amount"]) if was["retro_for"] else 0
                    if rest:        # the part the owner took off counts as waived, or the next calculation brings it back
                        db.conn().execute("INSERT INTO pay_adjustments(employee_id, cycle_end, kind, amount, note, category, retro_for, void, created_by, created_at) "
                                          "VALUES (?,?,?,?,?,?,?,?,?,?)", (employee_id, cend, was["kind"], rest, was["note"], "retro", was["retro_for"], "waived", actor, db.now_s()))
                    db.conn().execute("UPDATE pay_adjustments SET kind=?, amount=?, note=?, category=? WHERE id=?",
                                      (it["kind"], it["amount"], it["note"], it["category"], it["id"]))
                else:
                    db.conn().execute("INSERT INTO pay_adjustments(employee_id, cycle_end, kind, amount, note, category, created_by, created_at) "
                                      "VALUES (?,?,?,?,?,?,?,?)", (employee_id, cend, it["kind"], it["amount"], it["note"], it["category"], actor, db.now_s()))
            for aid in sorted(set(have) - keep):
                drop_adjustment(have[aid])
            if set(have) - keep:
                log["removed"] = [{k: have[aid][k] for k in ("kind", "amount", "note")} for aid in sorted(set(have) - keep)]
            log["items"] = [{k: it.get(k) for k in ("kind", "amount", "note")} for it in items]
        lines = _compute_into(rid, labor.d(run["cycle_start"]), labor.d(cend), db.get_settings())
    db.audit(actor, "payroll.edit", "payroll_run", rid, log)
    return next(x for x in lines if x["employee_id"] == employee_id)


def drop_adjustment(a):
    """Remove an addition or deduction. A correction the system found is kept as waived, or it would come back at the next calculation."""
    if a.get("retro_for"):
        db.conn().execute("UPDATE pay_adjustments SET void='waived' WHERE id=?", (a["id"],))
    else:
        db.conn().execute("DELETE FROM pay_adjustments WHERE id=?", (a["id"],))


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


def _require_finished(run, early):
    """A cycle is closed after its last day. `early` (paying before a feast) is allowed when it is asked for by name:
    whatever happens in the days left is settled in the next payroll."""
    if db.today().isoformat() <= run["cycle_end"] and not early:
        raise PayrollError(f"الدورة تنتهي {run['cycle_end']}، وباقي منها أيام ما انحسبت. الرفع والاعتماد بعد آخر يوم فيها")


def checks(run):
    """What is not settled in this cycle, one row per thing with what is needed to fix it on the spot.
    `block` stops the submission; the rest is for a person to decide."""
    out, a, b = [], run["cycle_start"], run["cycle_end"]
    lines = {ln["employee_id"]: ln for ln in run["lines"] if not ln.get("settled")}
    for eid, ln in lines.items():
        if ln["net"] < 0:
            out.append({"kind": "negative", "block": True, "employee_id": eid, "name": ln["name_ar"], "net": ln["net"]})
    asked = set()
    for r in db.q("SELECT l.id, l.employee_id, e.name_ar, l.leave_type, l.start_date, l.end_date, l.days FROM leave_requests l JOIN employees e ON e.id=l.employee_id "
                  "WHERE l.status='pending' AND l.start_date <= ? AND l.end_date >= ? ORDER BY l.start_date", (b, a)):
        out.append({"kind": "request", "key": f"leave-{r['id']}", "employee_id": r["employee_id"], "name": r["name_ar"], "what": labor.LEAVE_TYPES.get(r["leave_type"], {}).get("ar", ""),
                    "date": r["start_date"], "end": r["end_date"]})
    for r in db.q("SELECT r.id, r.employee_id, e.name_ar, r.kind, r.date FROM attendance_requests r JOIN employees e ON e.id=r.employee_id "
                  "WHERE r.status='pending' AND r.date BETWEEN ? AND ? ORDER BY r.date", (a, b)):
        asked.add((r["employee_id"], r["date"]))
        out.append({"kind": "request", "key": f"fix-{r['id']}", "employee_id": r["employee_id"], "name": r["name_ar"], "what": "عذر" if r["kind"] == "excuse" else "تصحيح بصمة", "date": r["date"]})
    emps = db.q(f"SELECT * FROM employees WHERE id IN ({','.join('?' * len(lines)) or '0'}) ORDER BY emp_no", tuple(lines))
    last = min(labor.d(b), db.today())
    att = attendance.compute(emps, a, last) if last >= labor.d(a) else {}
    for e in emps:
        gone = []
        for r in att.get(e["id"], ()):
            if (e["id"], r["date"]) in asked:
                continue
            if "missing_punch" in r["flags"]:
                out.append({**r, "status_day": r["status"], "kind": "missing_out" if r["in"] else "missing_in", "employee_id": e["id"], "name": e["name_ar"]})
            elif r["status"] == "absent" and "confirmed" not in r["flags"]:
                gone.append(r["date"])
        if gone and not lines[e["id"]]["absent_deduction"]:
            out.append({"kind": "absent", "employee_id": e["id"], "name": e["name_ar"], "dates": gone})
    for key, word in (("iban", "الآيبان"), ("id_number", "رقم الهوية")):
        who = [ln for ln in lines.values() if not ln.get(key) and ln["net"] > 0]
        if who:
            out.append({"kind": "data", "field": key, "word": word, "names": [ln["name_ar"] for ln in who], "ids": [ln["employee_id"] for ln in who], "all": len(who) == len(lines)})
    return out


def submit_run(rid, actor, user, early=False, note=None):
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
        _require_finished(run, early)
        sweep_last_closed(run["cycle_end"], actor)
        _compute_into(rid, labor.d(run["cycle_start"]), labor.d(run["cycle_end"]), db.get_settings())
        _refuse_negative(rid)
        db.conn().execute("UPDATE payroll_runs SET status='submitted', submitted_by=?, submitted_by_name=?, submitted_at=?, submit_note=?, "
                          "return_note=NULL, returned_by_name=NULL, returned_at=NULL WHERE id=?", (user["id"], user_name(user), db.now_s(), note, rid))
    db.audit(actor, "payroll.submit", "payroll_run", rid, {"to": ap["username"]})


def _refuse_negative(rid):
    bad = [json.loads(r["data"])["name_ar"] for r in db.q("SELECT data FROM payroll_lines WHERE run_id=? AND net < 0", (rid,))]
    if bad:
        raise PayrollError(f"صافي {'، '.join(bad)} بالسالب. عدّله قبل ما يطلع المسير")


def _keep_version(run, status, actor, note=None):
    lines = [json.loads(r["data"]) for r in db.q("SELECT data FROM payroll_lines WHERE run_id=? ORDER BY id", (run["id"],))]
    db.conn().execute("INSERT INTO payroll_versions(run_id, status, note, totals, lines, created_by, created_at) VALUES (?,?,?,?,?,?,?)",
                      (run["id"], status, note, run["totals"], json.dumps(lines, ensure_ascii=False), actor, db.now_s()))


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
        if returning:       # what he saw is kept, so next time he is shown only what changed since
            _keep_version(run, "returned", actor, note)
    db.audit(actor, "payroll.return" if returning else "payroll.withdraw", "payroll_run", rid, {"note": note} if returning else None)


def approve_run(rid, actor, user=None, seen=None, early=False):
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
        else:
            _require_finished(run, early)
            sweep_last_closed(run["cycle_end"], actor)
        if run["status"] == "submitted":
            names = changed_since(run)
            if names or (seen and seen != run["computed_at"]):
                raise PayrollError("تغيرت أرقام المسير بعد ما ارتفع" + (f" ({'، '.join(names[:5])})" if names else "")
                                   + ". حدّث الأرقام وراجعها قبل الموافقة")
        lines = _compute_into(rid, labor.d(run["cycle_start"]), labor.d(run["cycle_end"]), s)
        _refuse_negative(rid)
        for line in lines:
            for a in line["advances"]:
                db.conn().execute("INSERT OR REPLACE INTO advance_deductions(advance_id, run_id, amount) VALUES (?,?,?)",
                                  (a["advance_id"], rid, a["amount"]))
                if a["balance_after"] <= 0:
                    db.conn().execute("UPDATE advances SET status='paid_off' WHERE id=?", (a["advance_id"],))
        cur = db.conn().execute("UPDATE payroll_runs SET status='approved', approved_at=?, approved_by_name=?, rules=?, return_note=NULL, "
                                "returned_by_name=NULL, returned_at=NULL WHERE id=? AND status=?",
                                (db.now_s(), user_name(user), json.dumps(_rules(s), ensure_ascii=False), rid, run["status"]))
        if cur.rowcount != 1:
            raise PayrollError("تغيرت حالة المسير، حدّث الصفحة")
    db.audit(actor, "payroll.approve", "payroll_run", rid)


def _rules(settings):
    """The settings a payroll was worked out with, kept beside it so a later change of rules never rewrites a closed month."""
    return {k: v for k, v in settings.items() if k not in ("bridge_token",)}


def mark_paid(rid, actor, user, paid=True, day=None):
    """The transfer was made (or was marked by mistake). A paid run cannot be reopened; corrections go to the next payroll."""
    with LOCK:
        run = db.q1("SELECT * FROM payroll_runs WHERE id=?", (rid,))
        if not run or run["status"] not in ("approved", "published"):
            raise PayrollError("اعتمد المسير قبل ما تسجّل التحويل")
        if paid and run["paid_at"]:
            raise PayrollError("التحويل مسجّل من قبل")
        db.x("UPDATE payroll_runs SET paid_at=?, paid_by_name=? WHERE id=?", (f"{day or db.today()} {db.now_s()[11:]}", user_name(user), rid) if paid else (None, None, rid))
    db.audit(actor, "payroll.paid" if paid else "payroll.unpaid", "payroll_run", rid)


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
        if run["paid_at"]:
            raise PayrollError("المسير انصرف وتسجّل تحويله، فما ينفتح. أي فرق ينزل تسوية في المسير الجاي")
        for x in db.q("SELECT s.id, s.cycle_end, s.data, e.name_ar FROM settlements s JOIN employees e ON e.id=s.employee_id"):
            if (x["cycle_end"] == run["cycle_end"] and not json.loads(x["data"]).get("covers_cycle")) or db.q1(
                    "SELECT 1 FROM pay_adjustments WHERE retro_for=? AND void=?", (run["cycle_end"], f"settlement:{x['id']}")):
                raise PayrollError(f"مخالصة {x['name_ar']} حسبت فروقات هذا المسير. ألغها أول، أو خل الفرق ينزل في المسير الجاي")
        # Later corrections to this cycle went to the next payroll as settlements. Reopened, this run counts them itself.
        for a in db.q("SELECT a.id, r.status FROM pay_adjustments a LEFT JOIN payroll_runs r ON r.cycle_end=a.cycle_end WHERE a.retro_for=?",
                      (run["cycle_end"],)):
            if a["status"] not in (None, "draft"):
                raise PayrollError("فيه تسوية لهذه الدورة داخل مسير بعدها مرفوع أو معتمد. افتح المسير الأحدث أولًا")
            db.conn().execute("DELETE FROM pay_adjustments WHERE id=?", (a["id"],))
        _keep_version(run, run["status"], actor)        # what was approved stays on record, with who opened it and when
        ids = [r["advance_id"] for r in db.conn().execute("SELECT advance_id FROM advance_deductions WHERE run_id=?", (rid,)).fetchall()]
        db.conn().execute("DELETE FROM advance_deductions WHERE run_id=?", (rid,))
        for aid in ids:
            db.conn().execute("UPDATE advances SET status='approved' WHERE id=? AND status='paid_off'", (aid,))
        db.conn().execute("UPDATE payroll_runs SET status='draft', approved_at=NULL, approved_by_name=NULL, published_at=NULL, "
                          "submitted_by=NULL, submitted_by_name=NULL, submitted_at=NULL WHERE id=?", (rid,))
    db.audit(actor, "payroll.reopen", "payroll_run", rid, {"net": json.loads(run["totals"] or "{}").get("net")})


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


def _core(line):
    """What attendance and salary decide. Advances, GOSI and hand-entered items do not change after the fact."""
    return line["earned"] + line["ot_pay"] - line["absent_deduction"] - line["unpaid_leave_deduction"] - line["sick_deduction"] - line["late_deduction"]


def _retro_reason(old, new):
    """What changed, in the words the employee and the approver read."""
    parts = [w for w, k in (("الراتب أو أيام الخدمة", "earned"), ("الأوفر تايم", "ot_pay"), ("الغياب", "absent_deduction"),
                            ("التأخير", "late_deduction"), ("إجازة بدون أجر", "unpaid_leave_deduction"), ("إجازة مرضية", "sick_deduction"))
             if abs(new[k] - old[k]) >= 0.005]
    return " و".join(parts) or "تعديل"


def retro_diffs(run, emps):
    """[(employee, difference, reason)] for a closed run: what it would come to today, less what was paid and already settled.
    It is worked out with the rules the run was closed under."""
    cstart, cend = labor.d(run["cycle_start"]), labor.d(run["cycle_end"])
    settings = {**db.get_settings(), **json.loads(run.get("rules") or "{}")}
    stored = {r["employee_id"]: json.loads(r["data"]) for r in db.q("SELECT employee_id, data FROM payroll_lines WHERE run_id=?", (run["id"],))}
    emps = [e for e in emps if e["id"] in stored and not stored[e["id"]].get("settled")]
    if not emps:
        return []
    done = {r["employee_id"]: r["s"] for r in db.q(
        "SELECT employee_id, SUM(CASE WHEN kind='addition' THEN amount ELSE -amount END) s FROM pay_adjustments WHERE retro_for=? GROUP BY employee_id",
        (run["cycle_end"],))}
    out = []
    for e, new in zip(emps, _lines(emps, cstart, cend, settings, run_id=run["id"])):
        old = stored[e["id"]]
        diff = r2(_core(new) - _core(old) - (done.get(e["id"]) or 0))
        if abs(diff) >= 0.01:
            out.append((e, diff, _retro_reason(old, new)))
    return out


def _add_retro(run, employee_id, diff, reason, actor):
    target = open_cycle_end_after(run["cycle_end"]).isoformat()
    aid = db.x("INSERT INTO pay_adjustments(employee_id, cycle_end, kind, amount, note, category, retro_for, created_by, created_at) "
               "VALUES (?,?,?,?,?,?,?,?,?)", (employee_id, target, "addition" if diff > 0 else "deduction", abs(diff),
                                             f"تسوية دورة {run['cycle_start']} إلى {run['cycle_end']}: {reason}", "retro",
                                             run["cycle_end"], actor, db.now_s()))
    db.audit(actor, "payroll.retro", "pay_adjustment", aid, {"employee_id": employee_id, "cycle": run["cycle_end"], "diff": diff})
    return {"cycle_end": target, "amount": diff}


def retro_check(employee_id, day, actor):
    """A change inside a closed cycle (leave, excuse, punch) becomes an adjustment in the next open payroll."""
    run = closed_run_for(day)
    if not run:
        return None
    # A final settlement already closed this employee's account.
    if db.q1("SELECT 1 FROM settlements WHERE employee_id=?", (employee_id,)):
        return None
    for e, diff, reason in retro_diffs(run, db.q("SELECT * FROM employees WHERE id=?", (employee_id,))):
        return _add_retro(run, e["id"], diff, reason, actor)
    return None


def retro_since(since, actor, employee_ids=None):
    """A change that reaches back in time (schedule, shift times, salary, holiday, imported punches): settle every closed cycle it touches.
    Returns what was added, one row per employee and cycle."""
    out = []
    for run in db.q("SELECT * FROM payroll_runs WHERE cycle_end >= ? AND status IN ('approved','published') ORDER BY cycle_end", (str(since),)):
        emps = [e for e in db.q("SELECT * FROM employees WHERE id NOT IN (SELECT employee_id FROM settlements)")
                if employee_ids is None or e["id"] in employee_ids]
        for e, diff, reason in retro_diffs(run, emps):
            out.append({**_add_retro(run, e["id"], diff, reason, actor), "employee_id": e["id"], "name": e["name_ar"]})
    return out


def sweep_last_closed(before, actor):
    """Before a payroll is worked out, look once more at the cycle that closed just before it: a rest day swapped across the 20th,
    a backdated raise, a holiday added late or punches imported later all change it without anyone touching it."""
    run = db.q1("SELECT * FROM payroll_runs WHERE cycle_end < ? AND status IN ('approved','published') ORDER BY cycle_end DESC LIMIT 1", (str(before),))
    if not run or open_cycle_end_after(run["cycle_end"]).isoformat() != str(before):
        return []
    emps = db.q("SELECT * FROM employees WHERE id NOT IN (SELECT employee_id FROM settlements)")
    return [_add_retro(run, e["id"], diff, reason, actor) for e, diff, reason in retro_diffs(run, emps)]


# ---------------------------------------------------------------- final settlement
def settlement_extras(emp, run):
    """What a settlement still owes, or is owed, when the last cycle was already paid: later corrections, the ones waiting in the next
    payroll, and the whole advance balance. `emp` carries the last working day."""
    items = [{"label": reason, "amount": diff} for _, diff, reason in retro_diffs(run, [emp])]
    waiting = db.q("SELECT * FROM pay_adjustments WHERE employee_id=? AND void IS NULL AND cycle_end > ? AND cycle_end NOT IN "
                   "(SELECT cycle_end FROM payroll_runs WHERE status IN ('approved','published')) ORDER BY id", (emp["id"], run["cycle_end"]))
    items += [{"label": a["note"], "amount": a["amount"] if a["kind"] == "addition" else -a["amount"], "id": a["id"]} for a in waiting]
    owed = r2(sum(advance_balance(a) for a in db.q("SELECT * FROM advances WHERE employee_id=? AND status='approved'", (emp["id"],))))
    if owed > 0:
        items.append({"label": "المتبقي من السلف", "amount": -owed, "advance": True})
    return items


def approve_settlement(emp, data, actor, user):
    """Store the settlement as it was agreed, close the advances and end the service. From here the monthly payroll pays him nothing for that cycle."""
    with LOCK, db.tx():
        if db.q1("SELECT 1 FROM settlements WHERE employee_id=?", (emp["id"],)):
            raise PayrollError("فيه مخالصة معتمدة لهذا الموظف. ألغها أول إذا تبي تعيدها")
        sub = db.q1("SELECT status FROM payroll_runs WHERE cycle_end=? AND status='submitted'", (data["cycle"]["end"],))
        if sub:
            raise PayrollError(locked("submitted"))
        cur = db.conn().execute("INSERT INTO settlements(employee_id, end_date, reason, cycle_end, data, total, created_by, created_by_name, created_at) "
                                "VALUES (?,?,?,?,?,?,?,?,?)", (emp["id"], data["end_date"], data["reason"], data["cycle"]["end"],
                                                               json.dumps(data, ensure_ascii=False), data["total"], actor, user_name(user), db.now_s()))
        sid = cur.lastrowid
        for adv in db.q("SELECT * FROM advances WHERE employee_id=? AND status='approved'", (emp["id"],)):
            bal = advance_balance(adv)
            if bal > 0:         # a settlement is written under its own negative number, so it never meets a payroll run's
                db.conn().execute("INSERT OR REPLACE INTO advance_deductions(advance_id, run_id, amount) VALUES (?,?,?)", (adv["id"], -sid, bal))
            db.conn().execute("UPDATE advances SET status='paid_off' WHERE id=?", (adv["id"],))
        db.conn().execute("UPDATE pay_adjustments SET void=? WHERE employee_id=? AND void IS NULL AND cycle_end >= ? AND cycle_end NOT IN "
                          "(SELECT cycle_end FROM payroll_runs WHERE status IN ('approved','published'))",
                          (f"settlement:{sid}", emp["id"], data["cycle"]["end"]))
        ended = data["end_date"] < db.today().isoformat()
        db.conn().execute("UPDATE employees SET end_date=?, end_reason=?, status=?, updated_at=? WHERE id=?",
                          (data["end_date"], data["reason"], "inactive" if ended else emp["status"], db.now_s(), emp["id"]))
        run = db.q1("SELECT * FROM payroll_runs WHERE cycle_end=? AND status='draft'", (data["cycle"]["end"],))
        if run:
            _compute_into(run["id"], labor.d(run["cycle_start"]), labor.d(run["cycle_end"]), db.get_settings())
    db.audit(actor, "settlement.approve", "employee", emp["id"], {"end_date": data["end_date"], "reason": data["reason"], "total": data["total"]})
    return sid


def cancel_settlement(st, actor):
    """Undo a settlement that was approved by mistake: the advances and the waiting corrections come back."""
    with LOCK, db.tx():
        busy = db.q1("SELECT 1 FROM payroll_runs WHERE cycle_end=? AND status<>'draft'", (st["cycle_end"],))
        if st["paid_at"] or (busy and json.loads(st["data"]).get("covers_cycle")):
            raise PayrollError("المخالصة انصرفت أو دخلت في مسير معتمد، فما تنلغي")
        ids = [r["advance_id"] for r in db.q("SELECT advance_id FROM advance_deductions WHERE run_id=?", (-st["id"],))]
        db.conn().execute("DELETE FROM advance_deductions WHERE run_id=?", (-st["id"],))
        for aid in ids:
            db.conn().execute("UPDATE advances SET status='approved' WHERE id=?", (aid,))
        db.conn().execute("UPDATE pay_adjustments SET void=NULL WHERE void=?", (f"settlement:{st['id']}",))
        db.conn().execute("DELETE FROM settlements WHERE id=?", (st["id"],))
        run = db.q1("SELECT * FROM payroll_runs WHERE cycle_end=? AND status='draft'", (st["cycle_end"],))
        if run:
            _compute_into(run["id"], labor.d(run["cycle_start"]), labor.d(run["cycle_end"]), db.get_settings())
    db.audit(actor, "settlement.cancel", "employee", st["employee_id"], {"end_date": st["end_date"], "total": st["total"]})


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
        if ln.get("settled"):       # paid through his settlement
            continue
        w.writerow([safe(ln["emp_no"]), safe(ln["name_ar"]), safe(ln.get("id_number")), safe(ln.get("bank")), safe(ln.get("iban")), ln["basic"], ln["housing"],
                    ln["transport"], ln["other_allowance"], ln["gross"], ln["earned"], "" if "absent" in ln.get("by_amount", ()) else ln["absent_days"],
                    ln["absent_deduction"], ln["late_minutes"] + ln["early_minutes"], ln["late_deduction"],
                    ln["unpaid_leave_deduction"], ln["sick_deduction"], "" if "ot" in ln.get("by_amount", ()) else round(ln["ot_minutes"] / 60, 2), ln["ot_pay"],
                    ln["advance_deduction"], r2(sum(a["amount"] for a in ln["additions"])),
                    r2(sum(a["amount"] for a in ln["deductions"])), ln["gosi_employee"], ln["gosi_employer"],
                    ln["total_deductions"], ln["net"]])
    return "﻿" + buf.getvalue()
