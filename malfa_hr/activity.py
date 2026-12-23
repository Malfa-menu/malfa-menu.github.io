"""The audit log written as sentences: who did what, to whom, in the words of the shop."""
import json

from . import db, labor
from .payroll import OVERRIDABLE

PAGE = 60
MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
FIELDS = {"name_ar": "الاسم", "name_en": "الاسم بالإنجليزي", "phone": "الجوال", "email": "البريد", "iban": "الآيبان", "bank": "البنك", "id_number": "رقم الهوية",
          "job_title": "المسمى", "job_title_en": "المسمى بالإنجليزي", "department": "القسم", "hire_date": "تاريخ المباشرة", "contract_end": "نهاية العقد",
          "contract_type": "نوع العقد", "end_date": "آخر يوم عمل", "end_reason": "سبب انتهاء الخدمة", "status": "الحالة", "device_pin": "رقم البصمة", "emp_no": "الرقم الوظيفي",
          "nationality": "الجنسية", "is_saudi": "الجنسية السعودية", "gosi_system": "نظام التأمينات", "attendance_exempt": "الإعفاء من البصمة",
          "mobile_punch": "البصمة من الجوال", "leave_opening": "رصيد الإجازة الافتتاحي", "probation_days": "مدة التجربة", "notes": "الملاحظات", "lang": "اللغة"}
SETTINGS = {"grace_late_minutes": "سماح التأخير", "grace_early_minutes": "سماح الخروج المبكر", "late_deduction": "خصم التأخير", "early_leave_deduction": "خصم الخروج المبكر",
            "ot_rest_days": "أوفر تايم أيام الراحة", "ot_after_shift": "أوفر تايم بعد الشفت", "pay_day": "يوم الصرف", "ramadan_start": "بداية رمضان", "ramadan_end": "نهاية رمضان",
            "mobile_punch": "البصمة من الجوال", "mobile_punch_lat": "موقع المقهى", "mobile_punch_lng": "موقع المقهى", "mobile_punch_radius": "مسافة البصمة",
            "payroll_approver": "اللي يوافق على المسير", "gosi": "نسب التأمينات", "daily_max_hours": "حد ساعات اليوم", "weekly_max_hours": "حد ساعات الأسبوع",
            "flexible_rest_day": "يوم الراحة المرن", "company_name_ar": "اسم المنشأة", "company_name_en": "اسم المنشأة بالإنجليزي", "tracking_start": "بداية احتساب الحضور",
            "pay_structural_ot": "أوفر تايم الساعات الزايدة", "annual_leave_basis": "حساب الإجازة السنوية", "doc_alert_days": "تنبيه الوثائق", "contract_alert_days": "تنبيه العقود"}
KIND = {"missing_in": "بصمة دخول", "missing_out": "بصمة خروج", "missing_both": "بصمتي دخول وخروج", "excuse": "عذر"}
DOCS = {"iqama": "إقامة", "national_id": "هوية", "passport": "جواز", "health_card": "شهادة صحية", "contract": "عقد", "medical_insurance": "تأمين طبي",
        "work_permit": "رخصة عمل", "other": "وثيقة"}
HIDDEN = ("portal.login", "login", "file.view", "portal.punch")       # daily noise; still in the database


def day(v):
    try:
        d = labor.d(v)
    except (ValueError, TypeError):
        return str(v or "")
    return f"{d.day} {MONTHS[d.month - 1]}" + ("" if d.year == db.today().year else f" {d.year}")


def money(v):
    return f"{float(v or 0):,.2f} ر.س"


def hours(m):
    m = int(m or 0)
    return f"{m // 60}:{m % 60:02d} ساعة"


class Names:
    def __init__(self):
        self.emp = {r["id"]: r["name_ar"] for r in db.q("SELECT id, name_ar FROM employees")}
        self.no = {r["emp_no"]: r["name_ar"] for r in db.q("SELECT emp_no, name_ar FROM employees")}
        self.admin = {r["username"]: r["name"] or r["username"] for r in db.q("SELECT username, name FROM admins")}
        self.run = {str(r["id"]): r["cycle_end"] for r in db.q("SELECT id, cycle_end FROM payroll_runs")}

    def who(self, actor):
        kind, _, key = str(actor or "").partition(":")
        return self.admin.get(key, key) if kind == "admin" else self.no.get(key, key) if kind == "employee" else "النظام"


def _run(n, row, _d):
    end = n.run.get(str(row["entity_id"]))
    return f"مسير {day(end)}" if end else "المسير"


def _pay_edit(n, row, d):
    name, parts = n.emp.get(d.get("employee_id"), "موظف"), []
    for f, o in (d.get("changes") or {}).items():
        if f == "ot_days":
            parts += [f"أوفر تايم {day(k.replace('week:', ''))} " + ("رجع لحساب النظام" if v == "system" else f"صار {hours(v)}") for k, v in o.items()]
        elif f in OVERRIDABLE:
            label = OVERRIDABLE[f]["ar"]
            if o == "system":
                parts.append(f"{label} رجع لحساب النظام")
            elif o.get("qty") is not None:
                parts.append(f"{label} صار {o['qty']:g} " + ("يوم" if OVERRIDABLE[f].get("qty") == "days" else "ساعة"))
            else:
                parts.append(f"{label} صار {money(o.get('amount'))}")
    parts += [f"حذف {x['note']} ({money(x['amount'])})" for x in d.get("removed") or []]
    if d.get("items"):
        parts.append("الإضافات والحسميات: " + "، ".join(f"{x['note']} {money(x['amount'])}" for x in d["items"]))
    return f"عدّل راتب {name}" + (": " + "، ".join(parts) if parts else "") + (f". السبب: {d['note']}" if d.get("note") else "")


def _employee_update(n, row, d):
    name, parts = n.emp.get(int(row["entity_id"] or 0), "موظف"), []
    if d.get("salary"):
        parts.append(f"الراتب من {money(d['salary']['from'])} إلى {money(d['salary']['to'])} من {day(d['salary']['since'])}")
    if d.get("week_since"):
        parts.append(f"الجدول الأسبوعي من {day(d['week_since'])}")
    parts += list(dict.fromkeys(FIELDS[k] for k in d if k in FIELDS))
    return f"عدّل بيانات {name}" + (": " + "، ".join(parts) if parts else "")


def _roster(n, row, d):
    name, ds = n.emp.get(int(row["entity_id"] or 0), "موظف"), d.get("dates") or []
    when = day(ds[0]) if len(ds) == 1 else f"{day(ds[0])} إلى {day(ds[-1])}" if ds else ""
    what = "رجّعه لجدوله المعتاد" if d.get("mode") == "default" else "راحة" if not d.get("shift_id") else "تغطية" if d.get("cover") else "شفت ثاني"
    return f"غيّر جدول {name} ({when}): {what}"


def _emp(n, row, d):
    return n.emp.get(d.get("employee_id") or (int(row["entity_id"]) if row["entity"] == "employee" and str(row["entity_id"]).isdigit() else 0), "موظف")


def _swap(n, d):
    a, b = n.emp.get(d.get("requester")), n.emp.get(d.get("target"))
    return f" بين {a} و{b} يوم {day(d.get('date'))}" if a and b else ""


SENTENCES = {
    "payroll.compute": lambda n, r, d: f"حسب {_run(n, r, d)}",
    "payroll.edit": _pay_edit,
    "payroll.submit": lambda n, r, d: f"رفع {_run(n, r, d)} للموافقة",
    "payroll.withdraw": lambda n, r, d: f"سحب {_run(n, r, d)} من الموافقة",
    "payroll.return": lambda n, r, d: f"رجّع {_run(n, r, d)}: {d.get('note') or ''}",
    "payroll.approve": lambda n, r, d: f"اعتمد {_run(n, r, d)}",
    "payroll.publish": lambda n, r, d: f"نشر قسائم {_run(n, r, d)} للموظفين",
    "payroll.paid": lambda n, r, d: f"سجّل تحويل {_run(n, r, d)}",
    "payroll.unpaid": lambda n, r, d: f"لغى تسجيل تحويل {_run(n, r, d)}",
    "payroll.reopen": lambda n, r, d: f"فتح {_run(n, r, d)} بعد اعتماده" + (f" (كان صافيه {money(d['net'])})" if d.get("net") else ""),
    "payroll.export": lambda n, r, d: f"حمّل {_run(n, r, d)} ({ {'xlsx': 'إكسل', 'docx': 'وورد', 'csv': 'ملف التحويل'}.get(d.get('format'), '')})",
    "payroll.retro": lambda n, r, d: f"تسوية على دورة {day(d.get('cycle'))} لـ{_emp(n, r, d)}: {money(d.get('diff'))}",
    "pay_adjustment.create": lambda n, r, d: ("أضاف " if d.get("kind") == "addition" else "حسم ") + f"{money(d.get('amount'))} ({d.get('note')}) "
        + ("على كل الموظفين" if len(d.get("employee_ids") or []) > 3 else "لـ" + "، ".join(n.emp.get(i, "موظف") for i in d.get("employee_ids") or [])),
    "pay_adjustment.delete": lambda n, r, d: f"حذف {d.get('note')} ({money(d.get('amount'))}) من راتب {_emp(n, r, d)}",
    "settlement.approve": lambda n, r, d: f"اعتمد مخالصة {_emp(n, r, d)}، آخر يوم {day(d.get('end_date'))}، {money(d.get('total'))}",
    "settlement.cancel": lambda n, r, d: f"لغى مخالصة {_emp(n, r, d)}",
    "settlement.paid": lambda n, r, d: f"سجّل صرف مخالصة {_emp(n, r, d)}، {money(d.get('total'))}",
    "employee.create": lambda n, r, d: f"أضاف الموظف {_emp(n, r, d)}",
    "employee.update": _employee_update,
    "employee.cancel_change": lambda n, r, d: ("لغى الزيادة القادمة" if d.get("kind") == "salary" else "لغى الجدول القادم") + f" لـ{_emp(n, r, d)}",
    "employee.reset_pin": lambda n, r, d: f"أصدر رمز دخول جديد لـ{_emp(n, r, d)}",
    "roster.set": _roster,
    "shift.create": lambda n, r, d: f"أضاف شفت {d.get('name')}",
    "shift.update": lambda n, r, d: f"عدّل شفت {d.get('name')}" + (f"، الوقت الجديد من {day(d['since'])}" if d.get("since") else ""),
    "holiday.add": lambda n, r, d: f"أضاف إجازة رسمية: {d.get('name')} ({day(r['entity_id'])})",
    "holiday.delete": lambda n, r, d: f"حذف إجازة رسمية: {d.get('name') or ''} ({day(d.get('date'))})",
    "punch.add": lambda n, r, d: f"أضاف بصمة لـ{_emp(n, r, d)}: {day((d.get('ts') or '')[:10])} الساعة {(d.get('ts') or '')[11:16]}" + (f" ({d['note']})" if d.get("note") else ""),
    "punch.delete": lambda n, r, d: f"حذف بصمة {_emp(n, r, d)}: {day((d.get('ts') or '')[:10])} الساعة {(d.get('ts') or '')[11:16]}" + (f" ({d['note']})" if d.get("note") else ""),
    "punch.import": lambda n, r, d: f"استورد ملف بصمات: {d.get('added')} بصمة جديدة من {d.get('rows')}",
    "attendance.override": lambda n, r, d: f"{ {'excused': 'سجّل عذر', 'confirmed': 'أكّد غياب'}.get(d.get('status'), 'شال العذر أو التأكيد عن')} {_emp(n, r, d)} يوم {day(d.get('date'))}",
    "attendance.overtime": lambda n, r, d: f"أوفر تايم {_emp(n, r, d)} يوم {day(d.get('date'))} " + ("رجع لحساب النظام" if d.get("minutes") is None else f"صار {hours(d['minutes'])}"),
    "attendance_request.create": lambda n, r, d: f"طلب تصحيح يوم {day(d.get('date'))}: {KIND.get(d.get('kind'), '')}",
    "attendance_request.approved": lambda n, r, d: f"قبل طلب التصحيح ({KIND.get(d.get('kind'), '')}) من {_emp(n, r, d)} ليوم {day(d.get('date'))}",
    "attendance_request.rejected": lambda n, r, d: f"رفض طلب التصحيح من {_emp(n, r, d)} ليوم {day(d.get('date'))}",
    "leave.adjust": lambda n, r, d: f"عدّل رصيد إجازة {_emp(n, r, d)} بـ{d.get('days'):g} يوم",
    "leave.cancel": lambda n, r, d: "لغى طلب إجازته",
    "leave.create": lambda n, r, d: f"سجّل {_leave(d)} لـ{_emp(n, r, d)} ({day(d.get('start'))} إلى {day(d.get('end'))})",
    "leave.request": lambda n, r, d: f"طلب {_leave(d)} ({day(d.get('start'))} إلى {day(d.get('end'))})",
    "leave.approved": lambda n, r, d: f"قبل {_leave(d)} لـ{_emp(n, r, d)}" + _span(d),
    "leave.rejected": lambda n, r, d: f"رفض {_leave(d)} لـ{_emp(n, r, d)}" + _span(d),
    "leave.cancelled": lambda n, r, d: f"لغى {_leave(d)} لـ{_emp(n, r, d)}" + _span(d),
    "advance.create": lambda n, r, d: f"سجّل سلفة {money(d.get('amount'))} على {_emp(n, r, d)}",
    "advance.request": lambda n, r, d: f"طلب سلفة {money(d.get('amount'))} على {d.get('months')} شهر",
    "advance.approved": lambda n, r, d: f"قبل سلفة {_emp(n, r, d)}" + (f" ({money(d['amount'])})" if d.get("amount") else ""),
    "advance.rejected": lambda n, r, d: f"رفض سلفة {_emp(n, r, d)}",
    "advance.edit": lambda n, r, d: {"installment": f"غيّر قسط سلفة {_emp(n, r, d)} إلى {money(d.get('installment'))}",
                                     "cash": f"سجّل سداد نقدي {money(d.get('amount'))} من سلفة {_emp(n, r, d)}"}.get(d.get("do"), f"لغى سلفة {_emp(n, r, d)}"),
    "swap.request": lambda n, r, d: f"طلب تبديل شفت مع {n.emp.get(d.get('target'), 'زميله')} يوم {day(d.get('date'))}",
    "swap.accept": lambda n, r, d: "وافق على طلب تبديل", "swap.decline": lambda n, r, d: "اعتذر عن طلب تبديل",
    "swap.approved": lambda n, r, d: "قبل تبديل الشفت" + _swap(n, d), "swap.rejected": lambda n, r, d: "رفض تبديل الشفت" + _swap(n, d),
    "document.create": lambda n, r, d: f"أضاف {DOCS.get(d.get('type'), 'وثيقة')} لـ{_emp(n, r, d)}",
    "document.update": lambda n, r, d: f"عدّل {DOCS.get(d.get('type'), 'وثيقة')} {_emp(n, r, d) if d.get('employee_id') else ''}",
    "document.delete": lambda n, r, d: f"حذف {DOCS.get(d.get('type'), 'وثيقة')} {_emp(n, r, d) if d.get('employee_id') else ''}",
    "announcement.create": lambda n, r, d: "نشر إعلان للموظفين", "announcement.delete": lambda n, r, d: "حذف إعلان",
    "settings.update": lambda n, r, d: "غيّر الإعدادات: " + ("، ".join(dict.fromkeys(SETTINGS.get(k, "إعداد") for k in d)) or "بدون تغيير"),
    "admin.create": lambda n, r, d: f"أضاف المستخدم {n.admin.get(r['entity_id'], r['entity_id'])}", "admin.toggle": lambda n, r, d: "أوقف أو شغّل حساب مستخدم",
    "admin.reset_password": lambda n, r, d: "أصدر كلمة مرور جديدة لمستخدم", "password.change": lambda n, r, d: "غيّر كلمة مروره",
    "device.new": lambda n, r, d: "جهاز بصمة جديد اتصل", "device.update": lambda n, r, d: "عدّل جهاز البصمة", "device.command": lambda n, r, d: "أرسل أمر لجهاز البصمة",
    "device.ip_approve": lambda n, r, d: "اعتمد عنوان الإنترنت الجديد لجهاز البصمة", "device.ip_reject": lambda n, r, d: "رفض عنوان الإنترنت الجديد لجهاز البصمة",
    "bridge.rotate": lambda n, r, d: "غيّر مفتاح برنامج الربط", "report.export": lambda n, r, d: "حمّل " + ("ملف التفتيش" if r["entity_id"] == "inspection" else "ملخص الدورة"),
    "portal.pin_change": lambda n, r, d: "غيّر رمز دخوله", "portal.privacy_ack": lambda n, r, d: "وافق على إشعار الخصوصية",
    "portal.punch_refused": lambda n, r, d: f"حاول يبصم من الجوال وهو بعيد عن المقهى ({d.get('distance')} م)", "portal.salary_certificate": lambda n, r, d: "فتح تعريف الراتب",
}


def _leave(d):
    return labor.LEAVE_TYPES.get(d.get("type"), {}).get("ar", "إجازة")


def _span(d):
    return f" ({day(d['start'])} إلى {day(d['end'])})" if d.get("start") else ""


def sentence(names, row):
    try:
        details = json.loads(row["details"] or "{}")
    except ValueError:
        details = {}
    fn = SENTENCES.get(row["action"])
    try:
        return fn(names, row, details if isinstance(details, dict) else {}) if fn else row["action"]
    except (KeyError, TypeError, ValueError, AttributeError):     # an old row that lacks a detail still shows
        return row["action"]


def page(employee_id=None, before=None):
    names, where, args = Names(), [f"action NOT IN ({','.join('?' * len(HIDDEN))})"], [*HIDDEN]
    if before:
        where.append("id < ?")
        args.append(before)
    if employee_id:
        no = next((k for k, v in names.no.items() if v == names.emp.get(employee_id)), "")
        where.append("((entity='employee' AND entity_id=?) OR details LIKE ? OR details LIKE ? OR actor=?)")
        args += [str(employee_id), f'%"employee_id": {employee_id},%', f'%"employee_id": {employee_id}}}%', f"employee:{no}"]
    rows = db.q(f"SELECT * FROM audit_log WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?", (*args, PAGE + 1))
    return {"log": [{"id": r["id"], "ts": r["ts"], "who": names.who(r["actor"]), "text": sentence(names, r)} for r in rows[:PAGE]],
            "more": len(rows) > PAGE}
