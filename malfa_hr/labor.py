"""Saudi Labor Law rules used by the system (as amended, in force 19 Feb 2025).

Every number here cites its article so it can be checked and changed in one place.
"""
from datetime import date, timedelta

# paid: full | none | sick (Art. 117 tiers)
LEAVE_TYPES = {
    "annual":      {"ar": "إجازة سنوية", "en": "Annual leave", "paid": "full", "balance": True,
                    "article": "109", "note_ar": "بأجر كامل من رصيدك: 21 يوم في السنة، و30 يوم بعد 5 سنوات", "note_en": "Full pay, from your balance: 21 days a year, 30 after 5 years."},
    "sick":        {"ar": "إجازة مرضية", "en": "Sick leave", "paid": "sick", "article": "117",
                    "note_ar": "أول 30 يوم في السنة بأجر كامل، ثم 60 يوم بـ75%، ثم 30 يوم بدون أجر", "note_en": "Per year: first 30 days full pay, next 60 days 75%, next 30 days unpaid.", "attachment": True},
    "marriage":    {"ar": "إجازة زواج", "en": "Marriage leave", "paid": "full", "max_days": 5, "article": "113", "note_ar": "5 أيام بأجر كامل", "note_en": "5 days at full pay."},
    "bereavement": {"ar": "إجازة وفاة (الزوج أو الأصول أو الفروع)", "en": "Bereavement (spouse, parent or child)",
                    "paid": "full", "max_days": 5, "article": "113", "note_ar": "5 أيام بأجر كامل", "note_en": "5 days at full pay."},
    "bereavement_sibling": {"ar": "إجازة وفاة (الأخ أو الأخت)", "en": "Bereavement (brother or sister)",
                            "paid": "full", "max_days": 3, "article": "113", "note_ar": "3 أيام بأجر كامل", "note_en": "3 days at full pay."},
    "paternity":   {"ar": "إجازة مولود", "en": "Paternity leave", "paid": "full", "max_days": 3, "article": "113",
                    "note_ar": "بأجر كامل، خلال 7 أيام من الولادة", "note_en": "Full pay, within 7 days of the birth.", "gender": "M"},
    "maternity":   {"ar": "إجازة وضع", "en": "Maternity leave", "paid": "full", "max_days": 84, "article": "151",
                    "note_ar": "12 أسبوع بأجر كامل، منها 6 إلزامية بعد الولادة", "note_en": "12 weeks at full pay, 6 of them after the birth.", "gender": "F"},
    "hajj":        {"ar": "إجازة حج", "en": "Hajj leave", "paid": "full", "max_days": 15, "article": "114",
                    "note_ar": "بأجر كامل، مرة واحدة بعد سنتين من الخدمة، من 10 إلى 15 يوم", "note_en": "Full pay, once, after 2 years of service, 10 to 15 days."},
    "iddah":       {"ar": "إجازة عدة (المسلمة)", "en": "Iddah leave (Muslim)", "paid": "full", "max_days": 130, "article": "160",
                    "note_ar": "4 أشهر و10 أيام بأجر كامل", "note_en": "4 months and 10 days at full pay.", "gender": "F"},
    "iddah_other": {"ar": "إجازة عدة (غير المسلمة)", "en": "Iddah leave (non-Muslim)", "paid": "full", "max_days": 15, "article": "160",
                    "gender": "F", "note_ar": "15 يوم بأجر كامل", "note_en": "15 days at full pay."},
    "exam":        {"ar": "إجازة امتحان", "en": "Exam leave", "paid": "full", "article": "115", "note_ar": "بأجر كامل إذا الإدارة موافقة على الدراسة، مع إثبات الامتحان", "note_en": "Full pay when the café agreed to your studies. Attach proof of the exam."},
    "unpaid":      {"ar": "إجازة بدون أجر", "en": "Unpaid leave", "paid": "none", "article": "116", "note_ar": "ينخصم أجر كل يوم من راتبك", "note_en": "Each day is taken off your salary."},
    "emergency":   {"ar": "إجازة طارئة", "en": "Emergency leave", "paid": "none", "article": "116",
                    "note_ar": "بدون أجر. الإدارة تقدر تحولها لسنوية وقت الموافقة", "note_en": "Unpaid. The manager can change it to annual leave when approving."},
}
# the order the employee sees first
COMMON_LEAVES = ["annual", "sick", "emergency", "unpaid"]

END_REASONS = {
    "resignation": {"ar": "استقالة الموظف", "en": "Resignation", "article": "85"},
    "contract_end": {"ar": "انتهاء مدة العقد", "en": "End of contract term", "article": "84"},
    "employer_termination": {"ar": "إنهاء من صاحب العمل", "en": "Termination by the employer", "article": "84"},
    "probation": {"ar": "إنهاء خلال فترة التجربة", "en": "Termination during probation", "article": "53"},
    "art81": {"ar": "ترك العمل لأحد أسباب المادة 81", "en": "Worker left under Article 81", "article": "81"},
    "art87": {"ar": "قوة قاهرة، أو استقالة العاملة خلال 6 أشهر من زواجها أو 3 أشهر من الوضع", "en": "Article 87 (force majeure, marriage or childbirth)", "article": "87"},
    "art80": {"ar": "فسخ العقد لأحد أسباب المادة 80", "en": "Dismissal under Article 80", "article": "80"},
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


def annual_accrued(hire, until, opening=0.0, opening_date=None, suspended=0):
    """Annual leave earned day by day: 21 days a year, 30 after 5 full years (Art. 109).
    Nothing accrues while the contract is suspended by a long unpaid leave (Art. 116)."""
    hire, until = d(hire), d(until)
    start = d(opening_date) if opening_date else hire
    if until < start:
        return float(opening or 0)
    five = add_years(hire, 5)
    days_before = max(0, (min(until, five - timedelta(days=1)) - start).days + 1) if start < five else 0
    days_after = max(0, (until - max(start, five)).days + 1)
    cut = min(suspended, days_before + days_after)
    cut_after = min(cut, days_after)
    return float(opening or 0) + (days_before - (cut - cut_after)) * 21 / 365.0 + (days_after - cut_after) * 30 / 365.0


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


def suspended_days(leaves, until=None):
    """Days that do not count as service: the part of each unpaid leave beyond 20 days (Art. 116).
    `leaves` is a list of (start, end); leaves that touch each other are one leave."""
    spans = []
    for a, b in sorted((d(x), d(y)) for x, y in leaves):
        if until:
            b = min(b, d(until))
        if b < a:
            continue
        if spans and a <= spans[-1][1] + timedelta(days=1):
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])
    return sum(max(0, (b - a).days + 1 - 20) for a, b in spans)


def eos_award(wage, hire, end, reason, suspended=0):
    """End-of-service award (Art. 84, 85, 87, 80). `suspended` days are left out of the service (Art. 116)."""
    hire = d(hire) + timedelta(days=max(0, int(suspended)))
    years = service_years(hire, end)
    full = wage * 0.5 * min(years, 5) + wage * max(years - 5, 0)
    factor, rule = 1.0, "المادة 84: نصف أجر شهر عن كل سنة من السنوات الخمس الأولى، وأجر شهر عن كل سنة بعدها"
    if reason == "resignation":
        if years < 2:
            factor, rule = 0.0, "المادة 85: لا مكافأة للاستقالة قبل إكمال سنتين"
        elif years <= 5:
            factor, rule = 1 / 3, "المادة 85: ثلث المكافأة لخدمة من سنتين إلى 5 سنوات"
        elif years < 10:
            factor, rule = 2 / 3, "المادة 85: ثلثا المكافأة لخدمة أكثر من 5 سنوات وأقل من 10"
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


def gosi(emp, cycle_end, settings, factor=1.0, salary=None):
    """Monthly GOSI contributions. Base = basic + housing, capped; prorated by `factor` for partial months.
    `salary` is the one in force in the cycle; the employee's record may already hold a later raise."""
    g = settings["gosi"]
    sal = salary or emp
    base = min(float(sal["basic"] or 0) + float(sal["housing"] or 0), float(g["base_cap"])) * factor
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
