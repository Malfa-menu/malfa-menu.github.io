"""The payroll run as an Excel workbook or a Word document, in Malfa's identity."""
import os

from . import labor, office
from .office import F, col
from .payroll import r2

BRAND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "shared", "brand")
CHARCOAL, ORANGE, WHITE = "282828", "F15A24", "FFFFFF"
PAPER, LINE, SOFT, MUTED = "F3F3F2", "DCDCDA", "FDE6DD", "6B6B6B"
MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
STATUS = {"draft": "مسودة غير معتمدة", "submitted": "بانتظار الموافقة", "approved": "معتمد", "published": "معتمد ومنشور"}
CATEGORY = {"bonus": "مكافأة", "allowance": "بدل", "penalty": "جزاء", "damages": "تلفيات", "consented": "حسم بموافقة الموظف",
            "court": "حكم قضائي", "retro": "تسوية سابقة", "net": "تسوية", "other": None}
MONEY = '#,##0.00;[Red]-#,##0.00;"—"'
COUNT = 'General;-General;"—"'
HOURS = '0.00;-0.00;"—"'


def _pic(name):
    with open(os.path.join(BRAND, name), "rb") as fh:
        return fh.read()


def day_ar(v, year=True):
    x = labor.d(v)
    return f"{x.day} {MONTHS[x.month - 1]}" + (f" {x.year}" if year else "")


def period_ar(run):
    a, b = labor.d(run["cycle_start"]), labor.d(run["cycle_end"])
    return f"{day_ar(a, a.year != b.year)} إلى {day_ar(b)}"


def figures(ln):
    """One employee's row. Older approved runs were stored before edits existed, so everything has a default."""
    adds = r2(sum(a["amount"] for a in ln["additions"]))
    deds = r2(sum(a["amount"] for a in ln["deductions"]))
    by_amount = ln.get("by_amount") or []
    return {"no": ln["emp_no"], "name": ln["name_ar"], "basic": ln["basic"], "housing": ln["housing"], "transport": ln["transport"],
            "other": ln["other_allowance"], "gross": ln["gross"],
            "days": None if "earned" in by_amount else ln["employed_days"], "earned": ln["earned"],
            "ot_hours": None if "ot" in by_amount else round(ln["ot_minutes"] / 60, 2), "ot": ln["ot_pay"], "adds": adds,
            "absent_days": None if "absent" in by_amount else ln["absent_days"], "absent": ln["absent_deduction"], "late": ln["late_deduction"],
            "leave": r2(ln["unpaid_leave_deduction"] + ln["sick_deduction"]), "advance": ln["advance_deduction"], "deds": deds,
            "gosi": ln["gosi_employee"], "total_ded": ln["total_deductions"], "net": ln["net"]}


# edited system figure → the columns it shows in
EDIT_COLS = {"earned": ("days", "earned"), "ot": ("ot_hours", "ot"), "absent": ("absent_days", "absent"), "late": ("late",),
             "unpaid": ("leave",), "sick": ("leave",), "advance": ("advance",), "gosi": ("gosi",)}


def changes(run):
    """Everything the management added or changed on top of the system's calculation, one row each."""
    out = []
    for ln in run["lines"]:
        for e in ln.get("edits") or []:
            if e["field"] == "net":
                continue        # shown below as the settlement line it creates
            item = e["label"]
            if e.get("qty") is not None and e.get("system_qty") is not None:
                unit = "ساعة" if e["field"] == "ot" else "يوم"
                item += f" ({round(e['qty'], 2):g} {unit} بدل {round(e['system_qty'], 2):g})"
            out.append({"name": ln["name_ar"], "item": item, "system": e["system"], "value": e["value"],
                        "effect": r2((e["value"] - e["system"]) * e["sign"]), "note": e.get("note") or ""})
        net = next((e for e in ln.get("edits") or [] if e["field"] == "net"), None)
        for kind, sign in (("additions", 1), ("deductions", -1)):
            for a in ln[kind]:
                label = CATEGORY.get(a.get("category")) or ("إضافة" if sign > 0 else "حسم")
                fixed = a.get("category") == "net" and net
                out.append({"name": ln["name_ar"], "item": f"تثبيت الصافي على {net['value']:,.2f}" if fixed else f"{label}: {a['note']}",
                            "system": net["system"] if fixed else None, "value": net["value"] if fixed else a["amount"],
                            "effect": r2(sign * a["amount"]), "note": (net.get("note") or "") if fixed else ""})
    return out


# ----------------------------------------------------------------- Excel
def _band(sh, ncols, title, sub, widths, logo_cols=2):
    """Charcoal band: wordmark on the right, title beside it, Salwa Palace on the left, orange rule below."""
    for r, ht in ((1, 12), (2, 32), (3, 22), (4, 12), (5, 3.75)):
        sh.heights[r] = ht
        sh.fill_row(r, 1, ncols, fill=CHARCOAL if r < 5 else ORANGE)
    sh.set(2, logo_cols + 1, title, fill=CHARCOAL, color=WHITE, bold=True, size=20)
    sh.set(3, logo_cols + 1, sub, fill=CHARCOAL, color="D9D9D9", size=11)
    px = [int(widths[c] * 7 + 5) for c in range(1, ncols + 1)]
    sh.picture(_pic("doc-wordmark.png"), 1, 1, 58, dx=14, dy=23)
    pat_h = 96
    pat_w = int(pat_h * 900 / 335)
    acc, c = 0, ncols
    while c > logo_cols + 2 and acc < pat_w + 6:
        acc += px[c - 1]
        c -= 1
    if acc >= pat_w:            # only where the sheet is wide enough to hold it beside the title
        sh.picture(_pic("doc-salwa.png"), 1, c + 1, pat_h, dx=max(0, acc - pat_w - 6), dy=8)
        last = c
    else:
        last = ncols
    sh.merge(2, logo_cols + 1, 2, last)
    sh.merge(3, logo_cols + 1, 3, last)


def split_settled(run):
    """Who left and was paid through a settlement is not paid again here: his row is left out and named in a note."""
    gone = [ln["name_ar"] for ln in run["lines"] if ln.get("settled")]
    note = f"خارج المسير: {'، '.join(gone)}. استلموا مستحقاتهم في تصفية نهاية الخدمة." if len(gone) > 1 else \
        f"خارج المسير: {gone[0]}. استلم مستحقاته في تصفية نهاية الخدمة." if gone else None
    return {**run, "lines": [ln for ln in run["lines"] if not ln.get("settled")]}, note


def status_ar(run):
    return f"تحوّل {day_ar(run['paid_at'][:10])}" if run.get("paid_at") else STATUS.get(run["status"], run["status"])


def signers(run):
    """Who signs. Once the run went through the two steps in the system, their names and dates are printed."""
    if not run.get("submitted_by_name"):
        return [f"{t} (الاسم والتوقيع والتاريخ)" for t in ("إعداد", "مراجعة", "اعتماد")]
    out = [f"أعدّه: {run['submitted_by_name']}، {day_ar(run['submitted_at'][:10])}"]
    out.append(f"وافق عليه: {run['approved_by_name']}، {day_ar(run['approved_at'][:10])}" if run.get("approved_by_name") and run.get("approved_at")
               else "الموافقة (الاسم والتوقيع والتاريخ)")
    return out


def _sign(sh, r, ncols, labels):
    """Places to sign, spread over the sheet's width."""
    third = max(1, ncols // len(labels))
    sh.heights[r] = 34
    for i, label in enumerate(labels):
        a = 1 + i * third
        b = max(a, a + third - 2) if third > 1 else a
        sh.fill_row(r, a, b, bottom=f"thin:{MUTED}")
        sh.set(r + 1, a, label, color=MUTED, size=9, indent=1)
        sh.merge(r + 1, a, r + 1, b)


def to_xlsx(run, settings):
    run, gone = split_settled(run)
    rows = [figures(ln) for ln in run["lines"]]
    company = settings.get("company_name_ar") or "ملفى"
    has = lambda k: any(x[k] for x in rows)
    # (key, heading, width, number format, group, shown)
    spec = [("no", "الرقم", 9, None, "", True), ("name", "الموظف", 25, None, "", True),
            ("basic", "الأساسي", 12.5, MONEY, "الراتب", True), ("housing", "السكن", 11.5, MONEY, "الراتب", has("housing")),
            ("transport", "النقل", 11.5, MONEY, "الراتب", has("transport")), ("other", "بدلات أخرى", 11.5, MONEY, "الراتب", has("other")),
            ("gross", "الإجمالي", 13, MONEY, "الراتب", True),
            ("days", "الأيام", 8, COUNT, "المستحقات", True), ("earned", "المستحق", 13, MONEY, "المستحقات", True),
            ("ot_hours", "ساعات الأوفر تايم", 10.5, HOURS, "المستحقات", True), ("ot", "أوفر تايم", 12, MONEY, "المستحقات", True),
            ("adds", "مكافآت وإضافات", 12.5, MONEY, "المستحقات", True),
            ("absent_days", "أيام الغياب", 8.5, COUNT, "الحسميات", has("absent_days") or has("absent")), ("absent", "غياب", 11.5, MONEY, "الحسميات", has("absent_days") or has("absent")),
            ("late", "تأخير وخروج مبكر", 12, MONEY, "الحسميات", True), ("leave", "إجازات", 11.5, MONEY, "الحسميات", has("leave")),
            ("advance", "سلف", 11.5, MONEY, "الحسميات", has("advance")), ("deds", "حسميات أخرى", 11.5, MONEY, "الحسميات", True),
            ("gosi", "تأمينات", 11.5, MONEY, "الحسميات", has("gosi")), ("total_ded", "المجموع", 12.5, MONEY, "الحسميات", True),
            ("net", "الصافي", 14.5, MONEY, "", True)]
    spec = [x[:5] for x in spec if x[5]]
    at = {x[0]: i for i, x in enumerate(spec, 1)}
    n = len(spec)
    widths = {i: x[2] for i, x in enumerate(spec, 1)}
    book = office.Book(f"مسير رواتب ملفى {period_ar(run)}", company, run.get("computed_at"))
    sh = book.sheet("مسير الرواتب")
    sh.widths = widths
    _band(sh, n, "مسير الرواتب", f"دورة {period_ar(run)}", widths)

    # run details, in one line under the band
    sh.heights[6], sh.heights[7], sh.heights[8], sh.heights[9] = 10, 15, 21, 12
    info = [("تاريخ الصرف", day_ar(run["pay_date"])), ("حالة المسير", status_ar(run)), ("عدد الموظفين", len(rows)),
            ("التأمينات على المنشأة", None)]
    starts = [1, 3, 3 + (n - 2) // 4 + 1, 3 + 2 * ((n - 2) // 4 + 1), 3 + 3 * ((n - 2) // 4 + 1)]
    employer = r2(sum(ln.get("gosi_employer") or 0 for ln in run["lines"]))
    vals = info[:3] + ([("التأمينات على المنشأة (خارج الصافي)", employer)] if employer else [])
    for i, (k, v) in enumerate(vals):
        a = starts[i]
        b = min(n, (starts[i + 1] - 1))
        sh.set(7, a, k, color=MUTED, size=9, indent=1)
        sh.set(8, a, v, bold=True, size=12, indent=1, **({"fmt": MONEY} if k.startswith("التأمينات") else {}))
        sh.merge(7, a, 7, b)
        sh.merge(8, a, 8, b)

    # two heading rows: group, then column
    g, hd = 10, 11
    sh.heights[g], sh.heights[hd] = 18, 33
    i = 1
    while i <= n:
        grp = spec[i - 1][4]
        j = i
        while grp and j < n and spec[j][4] == grp:
            j += 1
        for c in range(i, j + 1):
            sh.set(g, c, grp if c == i else None, fill=CHARCOAL, color=ORANGE if grp else WHITE, bold=True, size=10, h="center",
                   **({"bottom": f"thin:{ORANGE}"} if grp else {}))
        sh.merge(g, i, g, j)
        i = j + 1
    for c, x in enumerate(spec, 1):
        sh.set(hd, c, x[1], fill=CHARCOAL, color=WHITE, bold=True, size=10, wrap=True, **({"h": "center"} if x[3] in (COUNT, HOURS) else {"indent": 1}))

    first = hd + 1
    ded_keys = [k for k in ("absent", "late", "leave", "advance", "deds", "gosi") if k in at]
    any_edit = False
    for k, (x, ln) in enumerate(zip(rows, run["lines"])):
        r = first + k
        sh.heights[r] = 23
        edited = {c for e in ln.get("edits") or [] for c in EDIT_COLS.get(e["field"], ())}
        any_edit = any_edit or bool(edited)
        for c, (key, _t, _w, fmt, _g) in enumerate(spec, 1):
            st = {"bottom": f"thin:{LINE}"}
            v = x[key]
            if fmt:
                st["fmt"] = fmt
            if key == "gross":
                v = F(f"SUM({col(at['basic'])}{r}:{col(at['gross'] - 1)}{r})", v)
            elif key == "total_ded":
                v = F("+".join(f"{col(at[d])}{r}" for d in ded_keys), v)
            elif key == "net":
                v = F(f"{col(at['earned'])}{r}+{col(at['ot'])}{r}+{col(at['adds'])}{r}-{col(at['total_ded'])}{r}", v)
                st.update(bold=True, fill=PAPER, size=12)
            elif key == "name":
                st.update(bold=True)
            elif key == "no":
                st.update(color=MUTED, size=10)
            if key in edited:
                st["fill"] = SOFT
            st.update({"h": "center"} if fmt in (COUNT, HOURS) else {"indent": 1})
            sh.set(r, c, v, **st)
    last = first + len(rows) - 1
    tot = last + 1
    sh.heights[tot] = 27
    for c, (key, _t, _w, fmt, _g) in enumerate(spec, 1):
        st = {"bold": True, "top": f"medium:{ORANGE}", "bottom": f"thin:{CHARCOAL}", "fill": PAPER}
        st.update({"h": "center"} if fmt in (COUNT, HOURS) else {"indent": 1})
        if key == "no":
            sh.set(tot, c, "المجموع", **st)
        elif not fmt or key == "days" or not rows:
            sh.set(tot, c, None, **st)
        else:
            if key == "net":
                st.update(size=13)
            v = r2(sum(x[key] or 0 for x in rows))
            sh.set(tot, c, F(f"SUM({col(c)}{first}:{col(c)}{last})", v), fmt=fmt, **st)
    sh.merge(tot, 1, tot, 2)
    r = tot + 1
    if any_edit:
        sh.heights[r] = 20
        sh.set(r, 1, None, fill=SOFT)
        sh.set(r, 2, "خانات عدّلتها الإدارة بعد حساب النظام، وتفاصيلها في ورقة «التعديلات».", color=MUTED, size=9, indent=1)
        r += 1
    if gone:
        sh.heights[r] = 20
        sh.set(r, 2, gone, color=MUTED, size=9, indent=1)
        r += 1
    _sign(sh, r + 1, n, signers(run))
    sh.freeze = (hd, 2)
    sh.title_rows = (g, hd)

    ch = changes(run)
    if ch:
        s2 = book.sheet("التعديلات")
        s2.widths = {1: 26, 2: 44, 3: 16, 4: 16, 5: 18, 6: 46}
        _band(s2, 6, "المكافآت والتعديلات", f"دورة {period_ar(run)}", s2.widths, logo_cols=1)
        s2.heights[6], s2.heights[7] = 12, 24
        for c, t in enumerate(("الموظف", "البند", "حساب النظام", "المعتمد", "الأثر على الصافي", "السبب"), 1):
            s2.set(7, c, t, fill=CHARCOAL, color=WHITE, bold=True, size=10, indent=1)
        plain, signed = "#,##0.00", '+#,##0.00;-#,##0.00;0.00'
        for k, x in enumerate(ch):
            r = 8 + k
            s2.heights[r] = 23
            b = {"bottom": f"thin:{LINE}", "indent": 1}
            s2.set(r, 1, x["name"], bold=True, **b)
            s2.set(r, 2, x["item"], wrap=True, **b)
            s2.set(r, 3, x["system"], fmt=plain, color=MUTED, **b)
            s2.set(r, 4, x["value"], fmt=plain, **b)
            s2.set(r, 5, x["effect"], fmt=signed, bold=True, **b)
            s2.set(r, 6, x["note"], wrap=True, color=MUTED, **b)
        r = 8 + len(ch)
        for c in range(1, 7):
            st = {"bold": True, "top": f"medium:{ORANGE}", "bottom": f"thin:{CHARCOAL}", "fill": PAPER, "indent": 1}
            if c == 5:
                s2.set(r, c, F(f"SUM(E8:E{r - 1})", r2(sum(x["effect"] for x in ch))), fmt=signed, **st)
            else:
                s2.set(r, c, "المجموع" if c == 1 else None, **st)
        s2.heights[r] = 25
        s2.freeze, s2.title_rows = (7, 0), (7, 7)

    # the transfer sheet exists only once the run is approved, so nobody pays from a draft
    if run["status"] in ("approved", "published") and any(ln.get("iban") for ln in run["lines"]):
        s3 = book.sheet("التحويل البنكي")
        s3.widths = {1: 10, 2: 28, 3: 18, 4: 20, 5: 34, 6: 16}
        _band(s3, 6, "التحويل البنكي", f"الصرف {day_ar(run['pay_date'])}", s3.widths)
        s3.heights[6], s3.heights[7] = 12, 24
        for c, t in enumerate(("الرقم", "الموظف", "رقم الهوية أو الإقامة", "البنك", "الآيبان", "المبلغ"), 1):
            s3.set(7, c, t, fill=CHARCOAL, color=WHITE, bold=True, size=10, indent=1)
        for k, ln in enumerate(run["lines"]):
            r = 8 + k
            s3.heights[r] = 22
            b = {"bottom": f"thin:{LINE}", "indent": 1}
            for c, v in enumerate((ln["emp_no"], ln["name_ar"], ln.get("id_number"), ln.get("bank"), ln.get("iban")), 1):
                s3.set(r, c, str(v) if v else ("ناقص" if c == 5 else None), **b, **({"color": "B3261E"} if c == 5 and not v else {}))
            s3.set(r, 6, F(f"'مسير الرواتب'!{col(at['net'])}{first + k}", ln["net"]), fmt=MONEY, bold=True, **b)
        r = 8 + len(rows)
        for c in range(1, 7):
            st = {"bold": True, "top": f"medium:{ORANGE}", "bottom": f"thin:{CHARCOAL}", "fill": PAPER, "indent": 1}
            s3.set(r, c, "المجموع" if c == 1 else F(f"SUM(F8:F{r - 1})", r2(sum(x["net"] for x in rows))) if c == 6 else None,
                   **({"fmt": MONEY} if c == 6 else {}), **st)
        s3.heights[r] = 25
        s3.freeze, s3.title_rows = (7, 2), (7, 7)
    return book.save()


# ------------------------------------------------------------------ Word
def _m(v):
    return f"{v:,.2f}" if v else "—"


def to_docx(run, settings):
    R, P, C, T = office.run, office.par, office.cell, office.table
    run, gone = split_settled(run)
    rows = [figures(ln) for ln in run["lines"]]
    has = lambda k: any(x[k] for x in rows)
    company = settings.get("company_name_ar") or "ملفى"
    doc = office.Doc(f"مسير رواتب ملفى {period_ar(run)}", company, run.get("computed_at"))
    W = 16838 - 2 * 794

    logo, art = doc.picture(_pic("doc-wordmark.png"), 62), doc.picture(_pic("doc-salwa.png"), 92, "قصر سلوى")
    w = [2900, W - 2900 - 4300, 4300]
    band = office.row([C(P(logo), w[0], CHARCOAL),
                       C(P(R("مسير الرواتب", 22, True, WHITE), style="Title") + P(R(f"دورة {period_ar(run)}", 11.5, color="D9D9D9"), before=40), w[1], CHARCOAL),
                       C(P(art, "end"), w[2], CHARCOAL, valign="bottom")], 1560)
    rule = office.row([C(P(line=40), W, ORANGE, span=3)], 60, exact=True)
    doc.add(T(w, [band, rule], pad=200))

    tot = {k: r2(sum(x[k] or 0 for x in rows)) for k in ("gross", "earned", "ot", "adds", "absent", "late", "leave", "advance", "deds", "gosi", "total_ded", "net")}
    info = [("تاريخ الصرف", day_ar(run["pay_date"])), ("حالة المسير", status_ar(run)),
            ("عدد الموظفين", str(len(rows))), ("صافي التحويل", f"{tot['net']:,.2f} ريال")]
    iw = [W // 4] * 3 + [W - 3 * (W // 4)]
    doc.add(P(after=60), T(iw, [office.row([C(P(R(k, 9.5, color=MUTED)) + P(R(v, 13, True), before=20), x) for (k, v), x in zip(info, iw)])]), P(after=60))

    spec = [("name", "الموظف", 3100, True), ("gross", "إجمالي الراتب", 1300, True), ("earned", "المستحق", 1300, True), ("ot", "أوفر تايم", 1200, True),
            ("adds", "مكافآت وإضافات", 1250, True), ("absent", "غياب", 1100, has("absent")), ("late", "تأخير وخروج مبكر", 1450, has("late")),
            ("leave", "إجازات", 1100, has("leave")), ("advance", "سلف", 1100, has("advance")), ("deds", "حسميات أخرى", 1150, has("deds")),
            ("gosi", "تأمينات", 1100, has("gosi")), ("net", "الصافي", 1500, True)]
    spec = [x[:3] for x in spec if x[3]]
    scale = W / sum(x[2] for x in spec)
    cw = [int(x[2] * scale) for x in spec]
    cw[0] += W - sum(cw)
    trs = [office.row([C(P(R(t, 9.5, True, WHITE), "start" if k == "name" else "center"), cw[i], CHARCOAL, bottom=f"12:{ORANGE}")
                       for i, (k, t, _) in enumerate(spec)], 480, header=True)]
    any_edit = False
    for x, ln in zip(rows, run["lines"]):
        edited = {c for e in ln.get("edits") or [] for c in EDIT_COLS.get(e["field"], ())}
        any_edit = any_edit or bool(edited)
        tds = []
        for i, (k, _t, _w) in enumerate(spec):
            if k == "name":
                body = P(R(x["name"], 11, True) + R(f"  {x['no']}", 9, color=MUTED))
            else:
                body = P(R(_m(x[k]), 11 if k == "net" else 10.5, k == "net", rtl=False), "center", ltr=True)
            tds.append(C(body, cw[i], SOFT if k in edited else PAPER if k == "net" else None, bottom=f"4:{LINE}"))
        trs.append(office.row(tds, 440))
    trs.append(office.row([C(P(R("المجموع", 11, True)) if k == "name" else P(R(_m(tot[k]), 11.5 if k == "net" else 10.5, True, rtl=False), "center", ltr=True),
                             cw[i], PAPER, top=f"12:{ORANGE}", bottom=f"6:{CHARCOAL}") for i, (k, _t, _w) in enumerate(spec)], 500))
    doc.add(T(cw, trs, pad=70))
    if any_edit:
        doc.add(P(R("الخانات المظللة عدّلتها الإدارة بعد حساب النظام، وتفاصيلها في الجدول التالي.", 9, color=MUTED), before=80))
    employer = r2(sum(ln.get("gosi_employer") or 0 for ln in run["lines"]))
    if employer:
        doc.add(P(R(f"التأمينات على المنشأة {employer:,.2f} ريال، وهي خارج صافي التحويل.", 9, color=MUTED), before=40))

    if gone:
        doc.add(P(R(gone, 9, color=MUTED), before=40))

    ch = changes(run)
    if ch:
        doc.add(P(R("المكافآت والتعديلات", 14, True), before=320, after=100, style="Heading1", keep=True))
        ew = [3300, 4300, 1500, 1500, 1700]
        ew.append(W - sum(ew))
        heads = ("الموظف", "البند", "حساب النظام", "المعتمد", "الأثر على الصافي", "السبب")
        trs = [office.row([C(P(R(t, 9.5, True, WHITE), "center" if 2 <= i <= 4 else "start"), ew[i], CHARCOAL, bottom=f"12:{ORANGE}") for i, t in enumerate(heads)], 420, header=True)]
        for x in ch:
            eff = ("+" if x["effect"] > 0 else "-" if x["effect"] < 0 else "") + (f"{abs(x['effect']):,.2f}" if x["effect"] else "—")
            vals = [R(x["name"], 10.5, True), R(x["item"], 10.5), R("—" if x["system"] is None else f"{x['system']:,.2f}", 10.5, color=MUTED, rtl=False),
                    R(f"{x['value']:,.2f}", 10.5, rtl=False), R(eff, 10.5, True, rtl=False), R(x["note"], 10, color=MUTED)]
            trs.append(office.row([C(P(v, "center" if 2 <= i <= 4 else "start", ltr=2 <= i <= 4), ew[i], bottom=f"4:{LINE}") for i, v in enumerate(vals)], 400))
        doc.add(T(ew, trs, pad=70))

    # signatures stay together on one page
    labels, gap = signers(run), 500
    sw = (W - gap * (len(labels) - 1)) // len(labels)
    sws, texts = [], []
    for i, t in enumerate(labels):
        if i:
            sws.append(gap)
            texts.append("")
        sws.append(sw)
        texts.append(t)
    sws[-1] += W - sum(sws)
    line = office.row([C(P(before=700, keep=True), x, bottom=None if i % 2 else f"6:{MUTED}") for i, x in enumerate(sws)])
    names = office.row([C(P(R(t, 9.5, color=MUTED) if t else ""), x) for t, x in zip(texts, sws)])
    doc.add(P(before=240, keep=True), T(sws, [line, names]), P())
    return doc.save()
