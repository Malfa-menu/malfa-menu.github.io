"""Turns raw fingerprint punches into daily attendance against each employee's schedule."""
import json
from datetime import datetime, timedelta

from . import db, labor

FMT = "%Y-%m-%d %H:%M:%S"
MIN_PAIR_MINUTES = 30   # two punches closer than this are treated as one (double tap)


def load_shifts(include_inactive=True):
    out = {}
    for s in db.q("SELECT * FROM shifts"):
        try:
            s["day_overrides_obj"] = json.loads(s.get("day_overrides") or "{}")
        except ValueError:
            s["day_overrides_obj"] = {}
        if include_inactive or s["active"]:
            out[s["id"]] = s
    return out


def in_ramadan(day, settings):
    rs, re_ = settings.get("ramadan_start"), settings.get("ramadan_end")
    return bool(rs and re_ and rs <= day.isoformat() <= re_)


def shift_times(shift, day, settings=None):
    """Start/end for this shift on this day: Ramadan times win, then the weekday override, then the default."""
    ovs = shift["day_overrides_obj"]
    if ovs.get("ramadan"):
        settings = settings if settings is not None else db.get_settings()
        if in_ramadan(day, settings):
            r = ovs["ramadan"]
            return r.get("start_time", shift["start_time"]), r.get("end_time", shift["end_time"])
    ov = ovs.get(str(day.weekday()), {})
    return ov.get("start_time", shift["start_time"]), ov.get("end_time", shift["end_time"])


def shift_window(shift, day, settings=None):
    st, en = shift_times(shift, day, settings)
    start = datetime.combine(day, datetime.strptime(st, "%H:%M").time())
    end = datetime.combine(day, datetime.strptime(en, "%H:%M").time())
    if end <= start:
        end += timedelta(days=1)
    return start, end


OPEN_PUNCH_HOURS = 14


def app_pin(emp):
    """Punches made on the employee site (phone) or added by hand for someone without a device number."""
    return f"app-{emp['id']}"


def punch_pins(emp):
    pins = [app_pin(emp)]
    if emp.get("device_pin"):
        pins.insert(0, str(emp["device_pin"]))
    return pins


def manual_pin(emp):
    return str(emp["device_pin"]) if emp.get("device_pin") else app_pin(emp)


def mobile_allowed(emp, settings=None):
    s = settings or db.get_settings()
    return (bool(s.get("mobile_punch")) and bool(emp.get("mobile_punch", 1)) and not emp.get("attendance_exempt")
            and emp.get("status", "active") == "active")


def week_of(emp):
    try:
        return json.loads(emp.get("default_week") or "{}")
    except ValueError:
        return {}


class Context:
    """Everything needed to compute attendance for a set of employees over a date range."""

    def __init__(self, start, end, employees=None):
        self.start, self.end = labor.d(start), labor.d(end)
        self.settings = db.get_settings()
        self.boundary = int(self.settings["day_boundary_hour"])
        self.shifts = load_shifts()
        self.employees = employees if employees is not None else db.q("SELECT * FROM employees")
        ids = [e["id"] for e in self.employees] or [0]
        marks = ",".join("?" * len(ids))
        s, e = self.start.isoformat(), self.end.isoformat()
        self.roster = {(r["employee_id"], r["date"]): r for r in db.q(
            f"SELECT * FROM roster WHERE employee_id IN ({marks}) AND date BETWEEN ? AND ?", (*ids, s, e))}
        self.any_roster = {r["employee_id"] for r in db.q(
            f"SELECT DISTINCT employee_id FROM roster WHERE employee_id IN ({marks}) AND shift_id IS NOT NULL", tuple(ids))}
        self.holidays = {r["date"]: r["name"] for r in db.q("SELECT * FROM holidays")}
        self.overrides = {(r["employee_id"], r["date"]): r for r in db.q(
            f"SELECT * FROM attendance_overrides WHERE employee_id IN ({marks}) AND date BETWEEN ? AND ?", (*ids, s, e))}
        self.leaves = {}
        for lv in db.q(f"SELECT * FROM leave_requests WHERE status='approved' AND employee_id IN ({marks}) "
                       f"AND end_date >= ? AND start_date <= ?", (*ids, s, e)):
            for day in labor.daterange(lv["start_date"], lv["end_date"]):
                self.leaves[(lv["employee_id"], day.isoformat())] = lv
        self.ot = {(r["employee_id"], r["item"]): r for r in db.q(
            f"SELECT * FROM ot_overrides WHERE employee_id IN ({marks}) AND item BETWEEN ? AND ?", (*ids, s, e))}
        pins = [p for x in self.employees for p in punch_pins(x)]
        self.punches = {}
        self.sources = {}
        if pins:
            pm = ",".join("?" * len(pins))
            lo = datetime.combine(self.start, datetime.min.time()) + timedelta(hours=self.boundary)
            hi = datetime.combine(self.end + timedelta(days=1), datetime.min.time()) + timedelta(hours=self.boundary)
            # Device approval is enforced when punches arrive; punches awaiting review (new device IP) are left out.
            for p in db.q(f"SELECT pin, ts, source FROM punches WHERE deleted=0 AND review=0 AND pin IN ({pm}) AND ts >= ? AND ts < ? "
                          f"ORDER BY ts", (*pins, lo.strftime(FMT), hi.strftime(FMT))):
                ts = datetime.strptime(p["ts"], FMT)
                bday = (ts - timedelta(hours=self.boundary)).date()
                self.punches.setdefault((p["pin"], bday.isoformat()), []).append(ts)
                self.sources[(p["pin"], p["ts"])] = p["source"]

    def stamps(self, emp, iso):
        """All punches of one working day: from the fingerprint device, the phone, and manual entries."""
        out = []
        for pin in punch_pins(emp):
            out += self.punches.get((pin, iso), [])
        return sorted(out)

    def source_of(self, emp, ts):
        key = ts.strftime(FMT)
        for pin in punch_pins(emp):
            if (pin, key) in self.sources:
                return self.sources[(pin, key)]
        return None

    def scheduled(self, emp, day):
        """Returns (shift or None, source, is_cover). source: roster | default | none (no schedule at all)."""
        r = self.roster.get((emp["id"], day.isoformat()))
        if r is not None:
            return (self.shifts.get(r["shift_id"]) if r["shift_id"] else None), "roster", bool(r.get("is_cover"))
        wk = week_of(emp)
        if not wk and emp["id"] not in self.any_roster:
            return None, "none", False
        sid = wk.get(str(day.weekday()))
        return (self.shifts.get(int(sid)) if sid else None), "default", False


def _dedupe(stamps, seconds=90):
    out = []
    for t in sorted(stamps):
        if not out or (t - out[-1]).total_seconds() > seconds:
            out.append(t)
    return out


def _mins(a, b):
    return int(round((b - a).total_seconds() / 60.0))


def _pairs(stamps):
    """Pair punches in order (in, out, in, out...). Returns (pairs, complete)."""
    if len(stamps) == 2 and _mins(stamps[0], stamps[1]) < MIN_PAIR_MINUTES:
        return [], False
    pairs = [(stamps[i], stamps[i + 1]) for i in range(0, len(stamps) - 1, 2)]
    return pairs, len(stamps) % 2 == 0 and len(stamps) > 0


def compute_day(ctx, emp, day, now=None, force_shift=None):
    now = now or db.now()
    s = ctx.settings
    iso = day.isoformat()
    rec = {"date": iso, "weekday": day.weekday(), "status": "", "shift_id": None, "shift_name": None,
           "start": None, "end": None, "in": None, "out": None, "punches": [], "sources": [], "late": 0, "early": 0,
           "worked": 0, "ot": 0, "ot_kind": None, "sched_min": 0, "excess": 0, "on_shift": 0, "cover": False,
           "leave_type": None, "holiday": None, "flags": [], "note": None}
    if day < labor.d(emp["hire_date"]) or (emp.get("end_date") and day > labor.d(emp["end_date"])):
        rec["status"] = "not_employed"
        return rec
    if s.get("tracking_start") and iso < s["tracking_start"]:
        rec["status"] = "untracked"
        return rec
    if emp.get("attendance_exempt") and (emp["id"], iso) not in ctx.leaves:
        # Managers outside fingerprint attendance: no schedule, no absence, no lateness, no overtime.
        rec["status"] = "exempt"
        return rec
    shift, src, cover = (force_shift, "swap", False) if force_shift else ctx.scheduled(emp, day)
    stamps = _dedupe(ctx.stamps(emp, iso))
    rec["punches"] = [t.strftime(FMT) for t in stamps]
    rec["sources"] = [ctx.source_of(emp, t) for t in stamps]
    pairs, complete = _pairs(stamps)
    worked = sum(_mins(a, b) for a, b in pairs)
    rec["worked"] = worked
    if stamps and not complete:
        rec["flags"].append("missing_punch")
    # On a day without a shift (rest day, holiday cover) an open punch from the last few hours is still running.
    still_open = bool(stamps) and not complete and timedelta(0) <= now - stamps[-1] < timedelta(hours=OPEN_PUNCH_HOURS)
    if stamps:
        rec["in"] = stamps[0].strftime(FMT)
        if complete:
            rec["out"] = stamps[-1].strftime(FMT)
    if shift:
        st, en = shift_window(shift, day, s)
        net = _mins(st, en) - int(shift["break_minutes"] or 0)
        rec.update(shift_id=shift["id"], shift_name=shift["name"], start=st.strftime(FMT), end=en.strftime(FMT),
                   sched_min=max(net, 0), cover=cover)
    ov = ctx.overrides.get((emp["id"], iso))
    holiday = ctx.holidays.get(iso)
    leave = ctx.leaves.get((emp["id"], iso))
    if ov:
        rec["note"] = ov.get("note")

    if still_open and not shift and "missing_punch" in rec["flags"]:
        rec["flags"].remove("missing_punch")
    if holiday:
        rec["holiday"] = holiday
        if stamps:
            rec["status"] = "holiday_worked"
            if s["ot_rest_days"]:
                rec.update(ot=worked, ot_kind="holiday")
        else:
            rec["status"] = "holiday"
        return rec
    if leave:
        rec.update(status="leave", leave_type=leave["leave_type"])
        if stamps:
            rec["flags"].append("punched_on_leave")
        return rec
    if not shift:
        if src == "none":
            rec["status"] = "unscheduled"
            rec["flags"].append("no_schedule")
            return rec
        if stamps:
            rec["status"] = "off_worked"
            if s["ot_rest_days"]:
                rec.update(ot=worked, ot_kind="rest_day")
        else:
            rec["status"] = "off"
        return rec

    st, en = shift_window(shift, day, s)
    grace_l, grace_e = int(s["grace_late_minutes"]), int(s["grace_early_minutes"])
    if not stamps:
        if now < st + timedelta(minutes=grace_l):
            rec["status"] = "upcoming"
        elif now < en:
            rec["status"] = "not_in_yet"
        else:
            rec["status"] = "absent"
        if ov and ov["status"] == "excused":
            rec["status"] = "excused"
        if ov and ov["status"] == "confirmed":
            rec["flags"].append("confirmed")
        return rec

    # A lone punch counts as the "in" when it is nearer the shift start, otherwise as the "out".
    first_is_in = True
    if len(stamps) == 1 or (len(stamps) == 2 and not pairs):
        t = stamps[0]
        first_is_in = abs((t - st).total_seconds()) <= abs((en - t).total_seconds())
        if not first_is_in:
            rec["in"], rec["out"] = None, t.strftime(FMT)
    if first_is_in:
        late = _mins(st, stamps[0])
        if late > grace_l:
            rec["late"] = late
    if complete:
        early = _mins(stamps[-1], en)
        if early > grace_e:
            rec["early"] = early
        if s["ot_after_shift"]:
            extra = _mins(en, stamps[-1])
            if extra >= int(s["ot_after_shift_min_minutes"]):
                rec.update(ot=extra, ot_kind="after_shift")
        rec["status"] = "late" if rec["late"] else "present"
    else:
        ongoing = first_is_in and now < en + timedelta(hours=2)
        rec["status"] = "in_progress" if ongoing else "missing_punch"
        if ongoing:
            rec["flags"].remove("missing_punch")

    # Hours actually worked inside the schedule, after the break (Art. 101: breaks are not working time).
    brk = int(shift["break_minutes"] or 0) if worked > 5 * 60 else 0
    rec["on_shift"] = max(0, min(worked - brk, rec["sched_min"])) if complete else 0
    if cover:
        # Covering a shift on one's rest day: every hour is rest-day overtime, no late/early deduction.
        rec.update(ot=worked if complete else 0, ot_kind="cover", late=0, early=0, on_shift=0)
    elif complete and s.get("pay_structural_ot"):
        cap = day_cap_minutes(emp, day, s)
        rec["excess"] = max(0, rec["on_shift"] - cap)
    if ov and ov["status"] == "excused":
        rec.update(late=0, early=0)
        rec["flags"].append("excused")
        if rec["status"] == "late":
            rec["status"] = "present"
    return rec


def day_cap_minutes(emp, day, s):
    if emp.get("is_muslim", 1) and in_ramadan(day, s):
        return int(float(s.get("ramadan_daily_hours", 6)) * 60)
    return int(float(s.get("daily_max_hours", 8)) * 60)


def week_cap_minutes(emp, week_end, s):
    if emp.get("is_muslim", 1) and in_ramadan(week_end, s):
        return int(float(s.get("ramadan_weekly_hours", 36)) * 60)
    return int(float(s.get("weekly_max_hours", 48)) * 60)


def weekly_excess(emp, days, s, period_start, period_end):
    """Scheduled hours beyond the weekly cap (Art. 98), for Sun–Sat weeks that end inside the period.
    `days` must include the 6 days before period_start. Daily excess is already counted per day."""
    by_date = {r["date"]: r for r in days}
    total, out = 0, []
    day = labor.d(period_start)
    end = labor.d(period_end)
    while day <= end:
        if day.weekday() == 5:  # Saturday closes a Sun–Sat week
            mins = 0
            for k in range(7):
                r = by_date.get((day - timedelta(days=6 - k)).isoformat())
                if r:
                    mins += r["on_shift"] - r.get("excess_system", r["excess"])
            ex = max(0, mins - week_cap_minutes(emp, day, s))
            if ex:
                out.append({"week_end": day.isoformat(), "minutes": ex})
                total += ex
        day += timedelta(days=1)
    return total, out


AR_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def _day_name(iso):
    d = labor.d(iso)
    return f"{AR_DAYS[d.weekday()]} {d.day}/{d.month}"


def _swap_rest_days(ctx, emp, days, now):
    """Flexible rest day: in a Sun–Sat week, working the rest day and missing a working day is a swap agreed
    in the shop, not rest-day overtime plus an absence. Only a full week worked earns rest-day overtime."""
    weeks = {}
    for i, r in enumerate(days):
        d = labor.d(r["date"])
        weeks.setdefault(d - timedelta(days=(d.weekday() + 1) % 7), []).append(i)
    for idx in weeks.values():
        worked_rest = [i for i in idx if days[i]["status"] == "off_worked" and not days[i]["cover"]]
        missed = [i for i in idx if days[i]["status"] == "absent" and "confirmed" not in days[i]["flags"]]
        for wi, mi in zip(worked_rest, missed):
            gone = days[mi]
            shift = ctx.shifts.get(gone["shift_id"])
            if not shift:
                continue
            came = compute_day(ctx, emp, labor.d(days[wi]["date"]), now, force_shift=shift)
            came["flags"].append("swap")
            came["swap_with"] = gone["date"]
            came["note"] = "بدل راحته يوم " + _day_name(gone["date"])
            days[wi] = came
            days[mi] = dict(gone, status="off", late=0, early=0, flags=["swapped_rest"], swap_with=came["date"],
                            note="راحته انتقلت لهذا اليوم بدل " + _day_name(came["date"]))
    return days


def _apply_ot(ctx, emp, r):
    """The management may set a day's overtime by hand. The system's own figure stays in `ot_system`."""
    r["ot_system"], r["excess_system"] = r["ot"] + r["excess"], r["excess"]
    o = ctx.ot.get((emp["id"], r["date"]))
    if o and r["status"] != "not_employed":
        r.update(ot=int(o["minutes"]), excess=0, ot_note=o["note"], ot_by=o["created_by"], ot_at=o["created_at"])
        r["flags"].append("ot_edited")
    return r


def compute(employees, start, end, now=None):
    start, end = labor.d(start), labor.d(end)
    flex = bool(db.get_settings().get("flexible_rest_day"))
    lo, hi = start, end
    if flex:
        # Swaps are settled per Sun–Sat week, so look at whole weeks and trim afterwards.
        lo = start - timedelta(days=(start.weekday() + 1) % 7)
        hi = end + timedelta(days=(5 - end.weekday()) % 7)
    ctx = Context(lo, hi, employees)
    out = {}
    a, b = start.isoformat(), end.isoformat()
    for emp in ctx.employees:
        days = [compute_day(ctx, emp, day, now) for day in labor.daterange(ctx.start, ctx.end)]
        if flex and not emp.get("attendance_exempt"):
            days = _swap_rest_days(ctx, emp, days, now)
        out[emp["id"]] = [_apply_ot(ctx, emp, r) for r in days if a <= r["date"] <= b]
    return out


def summarize(days):
    sm = {"present": 0, "absent": 0, "late_days": 0, "late": 0, "early": 0, "ot": 0, "worked": 0, "excess": 0,
          "leave": 0, "off": 0, "off_worked": 0, "missing_punch": 0, "excused": 0, "unscheduled": 0}
    for r in days:
        st = r["status"]
        if st in ("present", "late", "in_progress", "untracked", "exempt"):
            sm["present"] += 1
        if st == "absent":
            sm["absent"] += 1
        if st == "excused":
            sm["excused"] += 1
        if st == "unscheduled":
            sm["unscheduled"] += 1
        if r["late"]:
            sm["late_days"] += 1
        if st == "leave":
            sm["leave"] += 1
        if st in ("off", "holiday"):
            sm["off"] += 1
        if st in ("off_worked", "holiday_worked"):
            sm["off_worked"] += 1
        if "missing_punch" in r["flags"]:
            sm["missing_punch"] += 1
        sm["late"] += r["late"]
        sm["early"] += r["early"]
        sm["ot"] += r["ot"]
        sm["worked"] += r["worked"]
        sm["excess"] += r.get("excess", 0)
    return sm
