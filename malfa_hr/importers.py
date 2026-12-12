"""Read attendance files exported from a ZK device (USB .dat) or from ZKTime / ZKBio Time (CSV / XLSX)."""
import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

PIN_HEADERS = ["ac-no", "ac no", "acno", "no.", "no", "user id", "userid", "user_id", "pin", "emp no", "emp no.", "employee id",
               "person id", "id", "enroll number", "enrollnumber", "badgenumber", "رقم", "رقم الموظف", "الرقم", "رقم البصمة"]
DT_HEADERS = ["date/time", "datetime", "date time", "time", "check time", "checktime", "punch time", "att_time",
              "verify time", "التاريخ والوقت", "الوقت", "وقت البصمة"]
DATE_HEADERS = ["date", "التاريخ", "att date"]
TIME_ONLY_HEADERS = ["time", "الوقت", "check time"]


def _formats(order):
    d = ["%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"] if order == "dmy" else ["%m/%d/%Y", "%m-%d-%Y"]
    base = ["%Y-%m-%d", "%Y/%m/%d"] + d
    times = [" %H:%M:%S", " %H:%M", " %I:%M:%S %p", " %I:%M %p", "T%H:%M:%S"]
    return [b + t for b in base for t in times]


def parse_dt(s, order="dmy"):
    s = str(s).strip().replace("ص", "AM").replace("م", "PM")
    s = re.sub(r"\s+", " ", s)
    for f in _formats(order):
        try:
            return datetime.strptime(s, f)
        except ValueError:
            continue
    return None


def _excel_serial(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if 20000 < f < 80000:
        return datetime(1899, 12, 30) + timedelta(days=f)
    return None


def read_xlsx(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
    sheet = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
    rows = []
    for row in ET.fromstring(z.read(sheet)).iter("{%s}row" % ns["m"]):
        vals = {}
        for c in row.findall("m:c", ns):
            ref = c.get("r", "")
            col = 0
            for ch in re.match(r"[A-Z]+", ref).group(0):
                col = col * 26 + ord(ch) - 64
            t = c.get("t")
            v = c.find("m:v", ns)
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter("{%s}t" % ns["m"]))
            else:
                val = v.text if v is not None else ""
            vals[col - 1] = val
        if vals:
            rows.append([vals.get(i, "") for i in range(max(vals) + 1)])
    return rows


def _norm(h):
    return re.sub(r"[\s._\-/]+", "", str(h).strip().lower())


def _find(headers, names):
    hs = [_norm(h) for h in headers]
    for n in names:
        if _norm(n) in hs:
            return hs.index(_norm(n))
    return None


def rows_to_punches(rows, order="dmy"):
    """rows: list of lists. Detects a header row or falls back to the ZK .dat layout (pin, datetime, ...)."""
    out, bad = [], 0
    if not rows:
        return out, bad
    header_idx, pin_i, dt_i, date_i, time_i = None, None, None, None, None
    for i, r in enumerate(rows[:10]):
        p = _find(r, PIN_HEADERS)
        dti = _find(r, DT_HEADERS)
        dai = _find(r, DATE_HEADERS)
        if p is not None and (dti is not None or dai is not None):
            header_idx, pin_i = i, p
            if dai is not None:
                ti = _find(r, TIME_ONLY_HEADERS)
                if ti is not None and ti != dai:
                    date_i, time_i = dai, ti
                else:
                    dt_i = dai
            else:
                dt_i = dti
            break
    body = rows[header_idx + 1:] if header_idx is not None else rows
    if header_idx is None:
        pin_i, dt_i = 0, 1
    for r in body:
        try:
            pin = str(r[pin_i]).strip()
            if pin.endswith(".0"):
                pin = pin[:-2]
            if date_i is not None:
                dv, tv = r[date_i], r[time_i]
                ds = _excel_serial(dv)
                ts_ = _excel_serial(tv) if tv and str(tv).replace(".", "", 1).isdigit() else None
                if ds and ts_ is not None:
                    dt = ds + (ts_ - datetime(1899, 12, 30))
                elif ds:
                    dt = parse_dt(ds.strftime("%Y-%m-%d") + " " + str(tv), order)
                else:
                    dt = parse_dt(f"{dv} {tv}", order)
            else:
                v = r[dt_i]
                dt = _excel_serial(v) or parse_dt(v, order)
        except (IndexError, TypeError, ValueError):
            dt, pin = None, ""
        if not pin or not dt or not re.fullmatch(r"[A-Za-z0-9_\-]{1,24}", pin):
            bad += 1
            continue
        out.append({"pin": pin, "ts": dt.strftime("%Y-%m-%d %H:%M:%S")})
    return out, bad


def parse_file(name, data, order="dmy"):
    name = (name or "").lower()
    if name.endswith(".xlsx"):
        return rows_to_punches(read_xlsx(data), order)
    text = data.decode("utf-8-sig", "replace")
    if name.endswith(".dat") or ("\t" in text and "," not in text.splitlines()[0] if text.strip() else False):
        rows = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split("\t") if "\t" in line else re.split(r"\s+", line)
            if len(parts) >= 3 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[1]):
                parts = [parts[0], parts[1] + " " + parts[2]] + parts[3:]
            rows.append([p.strip() for p in parts])
        return rows_to_punches(rows, order)
    dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t") if text.strip() else csv.excel
    return rows_to_punches(list(csv.reader(io.StringIO(text), dialect)), order)
