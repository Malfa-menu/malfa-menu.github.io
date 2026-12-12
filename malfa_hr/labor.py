"""Saudi Labor Law rules used by the system (as amended, in force 19 Feb 2025).

Every number here cites its article so it can be checked and changed in one place.
"""
from datetime import date, timedelta

# paid: full | none | sick (Art. 117 tiers)
LEAVE_TYPES = {
    "annual":      {"ar": "إجازة سنوية", "en": "Annual leave", "paid": "full", "balance": True,
                    "article": "109", "note_ar": "21 يومًا في السنة، و30 يومًا بعد إكمال 5 سنوات"},
    "sick":        {"ar": "إجازة مرضية", "en": "Sick leave", "paid": "sick", "article": "117",
                    "note_ar": "أول 30 يومًا بأجر كامل، ثم 60 يومًا بثلاثة أرباع الأجر، ثم 30 يومًا بدون أجر خلال السنة", "attachment": True},
    "marriage":    {"ar": "إجازة زواج", "en": "Marriage leave", "paid": "full", "max_days": 5, "article": "113"},
    "bereavement": {"ar": "إجازة وفاة (الزوج أو الأصول أو الفروع)", "en": "Bereavement (spouse, parent or child)",
                    "paid": "full", "max_days": 5, "article": "113"},
    "bereavement_sibling": {"ar": "إجازة وفاة (الأخ أو الأخت)", "en": "Bereavement (brother or sister)",
                            "paid": "full", "max_days": 3, "article": "113"},
    "paternity":   {"ar": "إجازة مولود", "en": "Paternity leave", "paid": "full", "max_days": 3, "article": "113",
                    "note_ar": "تُستخدم خلال 7 أيام من تاريخ الولادة", "gender": "M"},
    "maternity":   {"ar": "إجازة وضع", "en": "Maternity leave", "paid": "full", "max_days": 84, "article": "151",
                    "note_ar": "12 أسبوعًا بأجر كامل، منها 6 أسابيع إلزامية بعد الولادة", "gender": "F"},
    "hajj":        {"ar": "إجازة حج", "en": "Hajj leave", "paid": "full", "max_days": 15, "article": "114",
                    "note_ar": "مرة واحدة بعد سنتين متصلتين من الخدمة، من 10 إلى 15 يومًا"},
    "iddah":       {"ar": "إجازة عدة (المسلمة)", "en": "Iddah leave (Muslim)", "paid": "full", "max_days": 130, "article": "160",
                    "note_ar": "4 أشهر و10 أيام بأجر كامل", "gender": "F"},
    "iddah_other": {"ar": "إجازة عدة (غير المسلمة)", "en": "Iddah leave (non-Muslim)", "paid": "full", "max_days": 15, "article": "160",
                    "gender": "F"},
    "exam":        {"ar": "إجازة امتحان", "en": "Exam leave", "paid": "full", "article": "115"},
    "unpaid":      {"ar": "إجازة بدون أجر", "en": "Unpaid leave", "paid": "none", "article": "116"},
    "emergency":   {"ar": "إجازة طارئة", "en": "Emergency leave", "paid": "none", "article": "116",
                    "note_ar": "تُحسب بدون أجر، والإدارة تقدر تحولها لإجازة سنوية عند الموافقة"},
}
# the order the employee sees first
COMMON_LEAVES = ["annual", "sick", "emergency", "unpaid"]

END_REASONS = {
    "contract_end": {"ar": "انتهاء مدة العقد", "article": "84"},
    "probation": {"ar": "إنهاء خلال فترة التجربة", "article": "53"},
    "employer_termination": {"ar": "إنهاء من صاحب العمل", "article": "84"},
    "resignation": {"ar": "استقالة العامل", "article": "85"},
    "art81": {"ar": "ترك العامل العمل لأحد أسباب المادة 81", "article": "81"},
    "art87": {"ar": "قوة قاهرة، أو إنهاء العاملة خلال 6 أشهر من زواجها أو 3 أشهر من الوضع", "article": "87"},
    "art80": {"ar": "فسخ العقد لأحد أسباب المادة 80", "article": "80"},
}


def d(s):
    if isinstance(s, date):
        return s
    return date.fromisoformat(str(s)[:10])


def daterange(a, b):
    a, b = d(a), d(b)
    while a <= b:
        yield a
        a += timedelta(days=1)


def add_years(day, n):
    try:
        return day.replace(year=day.year + n)
    except ValueError:  # 29 Feb
        return day.replace(year=day.year + n, day=28)


def service_years(hire, until):
    """Completed calendar years plus the fraction of the current service year."""
    hire, until = d(hire), d(until) + timedelta(days=1)
    if until <= hire:
        return 0.0
    years = 0
    while add_years(hire, years + 1) <= until:
        years += 1
    start = add_years(hire, years)
    nxt = add_years(hire, years + 1)
    return years + (until - start).days / float((nxt - start).days)


def annual_accrued(hire, until, opening=0.0, opening_date=None):
    """Annual leave earned day by day: 21 days a year, 30 after 5 full years (Art. 109)."""
    hire, until = d(hire), d(until)
    start = d(opening_date) if opening_date else hire
    if until < start:
        return float(opening or 0)
    five = add_years(hire, 5)
    days_before = max(0, (min(until, five - timedelta(days=1)) - start).days + 1) if start < five else 0
    days_after = max(0, (until - max(start, five)).days + 1)
    return float(opening or 0) + days_before * 21 / 365.0 + days_after * 30 / 365.0


def annual_days_in_range(start, end, holidays):
    """Annual leave days: calendar days, official holidays inside the leave are not counted."""
    return sum(1 for day in daterange(start, end) if day.isoformat() not in holidays)


def sick_tiers(sick_days):
    """Map every approved sick day to its pay tier (Art. 117).

    The sick-leave year starts at the first sick day and runs 365 days.
    Returns {iso_date: pay_fraction} where 1 = full pay, 0.75, or 0 = unpaid.
    """
    out = {}
    year_start, count = None, 0
    for day in sorted(set(d(x) for x in sick_days)):
        if year_start is None or day >= year_start + timedelta(days=365):
            year_start, count = day, 0
        count += 1
        out[day.isoformat()] = 1.0 if count <= 30 else (0.75 if count <= 90 else 0.0)
    return out


def eos_award(wage, hire, end, reason, unpaid_days=0):
    """End-of-service award (Art. 84, 85, 87, 80). Unpaid leave beyond 20 days is not service (Art. 116)."""
    hire = d(hire) + timedelta(days=max(0, int(unpaid_days) - 20))
    years = service_years(hire, end)
    full = wage * 0.5 * min(years, 5) + wage * max(years - 5, 0)
    factor, rule = 1.0, "المادة 84: نصف أجر شهر عن كل سنة من السنوات الخمس الأولى، وأجر شهر عن كل سنة بعدها"
    if reason == "resignation":
        if years < 2:
            factor, rule = 0.0, "المادة 85: لا مكافأة للاستقالة قبل إكمال سنتين"
        elif years < 5:
            factor, rule = 1 / 3, "المادة 85: ثلث المكافأة لخدمة من سنتين إلى أقل من 5 سنوات"
        elif years < 10:
            factor, rule = 2 / 3, "المادة 85: ثلثا المكافأة لخدمة من 5 إلى أقل من 10 سنوات"
        else:
            factor, rule = 1.0, "المادة 85: المكافأة كاملة بعد 10 سنوات"
    elif reason == "art80":
        factor, rule = 0.0, "المادة 80: لا يستحق مكافأة"
    elif reason == "probation":
        factor, rule = 0.0, "الإنهاء خلال فترة التجربة: لا يستحق مكافأة"
    elif reason in ("art81", "art87"):
        factor, rule = 1.0, f"المادة {END_REASONS[reason]['article']}: المكافأة كاملة"
    return {"years": round(years, 3), "full_award": round(full, 2), "factor": round(factor, 4),
            "award": round(full * factor, 2), "rule": rule}


def gosi(emp, cycle_end, settings, factor=1.0):
    """Monthly GOSI contributions. Base = basic + housing, capped; prorated by `factor` for partial months."""
    g = settings["gosi"]
    base = min(float(emp["basic"] or 0) + float(emp["housing"] or 0), float(g["base_cap"])) * factor
    system = emp.get("gosi_system") or "legacy"
    if system == "none":
        return {"base": 0, "employee": 0.0, "employer": 0.0, "pension_rate": 0}
    if not emp.get("is_saudi"):
        return {"base": round2(base), "employee": 0.0, "employer": round2(base * g["hazards"] / 100), "pension_rate": 0}
    rate = float(g["legacy_pension"])
    if system == "new":
        for since, r in g["new_pension_schedule"]:
            if str(cycle_end) >= since:
                rate = float(r)
    emp_pct = rate + g["saned"]
    er_pct = rate + g["saned"] + g["hazards"]
    return {"base": round2(base), "employee": round2(base * emp_pct / 100),
            "employer": round2(base * er_pct / 100), "pension_rate": rate}


def round2(v):
    """Half-up rounding to the halala (float round() is banker's/binary and drifts)."""
    from decimal import Decimal, ROUND_HALF_UP
    return float(Decimal(repr(float(v))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def notice_days(contract_type, by):
    """Art. 75 (2025): indefinite contracts — 30 days if the worker ends it, 60 if the employer does."""
    if contract_type != "indefinite":
        return None
    return 30 if by == "employee" else 60


def shift_hours(shift, weekday=None):
    st, en = shift["start_time"], shift["end_time"]
    ov = (shift.get("day_overrides_obj") or {}).get(str(weekday)) if weekday is not None else None
    if ov:
        st, en = ov.get("start_time", st), ov.get("end_time", en)
    sh, sm = map(int, st.split(":"))
    eh, em = map(int, en.split(":"))
    mins = (eh * 60 + em) - (sh * 60 + sm)
    if mins <= 0:
        mins += 24 * 60
    return mins / 60.0, (mins - int(shift.get("break_minutes") or 0)) / 60.0
