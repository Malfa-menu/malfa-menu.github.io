"""ZKTeco ADMS / PUSH protocol (the "Cloud Server Setting" on the device).

This is the same mechanism cloud HR systems use: the device opens HTTP connections to the
server and pushes every punch as it happens. No static IP or PC is needed at the shop.

Endpoints the device calls:
  GET  /iclock/cdata?SN=..&options=all        handshake, server answers with options
  POST /iclock/cdata?SN=..&table=ATTLOG        attendance records, one per line
  POST /iclock/cdata?SN=..&table=OPERLOG       users and operations (we read user names)
  GET  /iclock/getrequest?SN=..                device polls for commands
  POST /iclock/devicecmd?SN=..                 device reports command results
"""
import json
import re
import threading
import time
from datetime import datetime, timedelta
from urllib.parse import parse_qs

from . import db

FMT = "%Y-%m-%d %H:%M:%S"
SAFE_COMMANDS = {
    "resend_all": ("CHECK", "إعادة إرسال كل السجلات من الجهاز"),
    "query_all": ("DATA QUERY ATTLOG StartTime=2000-01-01 00:00:00\tEndTime={now}", "طلب كل سجلات الحضور"),
    "query_users": ("DATA QUERY USERINFO", "طلب قائمة المستخدمين"),
    "info": ("INFO", "تحديث معلومات الجهاز"),
    "reboot": ("REBOOT", "إعادة تشغيل الجهاز"),
}


_new_sn = {}
_new_sn_lock = threading.Lock()
MAX_PENDING = 5


def _allow_new_device(ip):
    """At most 3 unknown serial numbers per IP per hour, and at most 5 pending devices overall."""
    with _new_sn_lock:
        t = time.time()
        hits = [x for x in _new_sn.get(ip, []) if t - x < 3600]
        if len(hits) >= 3:
            return False
        hits.append(t)
        _new_sn[ip] = hits
    return db.q1("SELECT COUNT(*) n FROM devices WHERE status='pending'")["n"] < MAX_PENDING


def _device(sn, ip):
    dev = db.q1("SELECT * FROM devices WHERE sn=?", (sn,))
    if not dev:
        if not _allow_new_device(ip):
            return None
        db.x("INSERT OR IGNORE INTO devices(sn, name, status, last_seen, last_ip, created_at) VALUES (?,?,?,?,?,?)",
             (sn, f"جهاز {sn[-4:]}", "pending", db.now_s(), ip, db.now_s()))
        db.audit("device", "device.new", "device", sn, {"ip": ip})
        dev = db.q1("SELECT * FROM devices WHERE sn=?", (sn,))
    else:
        db.x("UPDATE devices SET last_seen=?, last_ip=? WHERE sn=?", (db.now_s(), ip, sn))
    return dev


def _options(dev):
    s = db.get_settings()
    stamp = dev.get("attlog_stamp") or "None"
    return "\n".join([
        f"GET OPTION FROM: {dev['sn']}",
        f"ATTLOGStamp={stamp}",
        "OPERLOGStamp=9999",
        "ATTPHOTOStamp=None",
        "ErrorDelay=30",
        "Delay=10",
        "TransTimes=00:00;14:05",
        "TransInterval=1",
        "TransFlag=TransData AttLog OpLog EnrollUser ChgUser",
        f"TimeZone={int(s.get('adms_timezone', 3))}",
        "Realtime=1",
        "Encrypt=None",
        "ServerVer=2.4.1",
    ]) + "\n"


def _parse_ts(s):
    s = s.strip()
    for f in (FMT, "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(s, f).strftime(FMT)
        except ValueError:
            pass
    return None


def ingest_punches(rows, source, sn=None, actor=None, review=0, ip=None):
    """rows: iterable of dicts {pin, ts, state, verify}. Returns number of new punches.
    Punches more than a day in the future are rejected (wrong device clock or forged data)."""
    n = 0
    latest = (db.now() + timedelta(days=1)).strftime(FMT)
    with db.tx():
        for r in rows:
            pin = str(r.get("pin", "")).strip()
            ts = _parse_ts(str(r.get("ts", "")))
            if not pin or not ts or len(pin) > 24 or not re.fullmatch(r"[A-Za-z0-9_\-]+", pin) or ts > latest or ts < "2000-01-01":
                continue
            cur = db.conn().execute(
                "INSERT OR IGNORE INTO punches(pin, ts, source, sn, state, verify, created_by, created_at, review, ip) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (pin, ts, source, sn, str(r.get("state", "") or "")[:8], str(r.get("verify", "") or "")[:8], actor, db.now_s(), review, ip))
            n += cur.rowcount
    return n


def parse_attlog(body):
    rows = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            parts = re.split(r"\s{2,}", line)
        if len(parts) < 2:
            continue
        rows.append({"pin": parts[0].strip(), "ts": parts[1].strip(),
                     "state": parts[2].strip() if len(parts) > 2 else "",
                     "verify": parts[3].strip() if len(parts) > 3 else ""})
    return rows


def _kv(text):
    out = {}
    for part in text.split("\t"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def handle(method, path, query, body, ip):
    """Returns (status, text). Plain text is what ZK firmware expects."""
    qs = {k: v[0] for k, v in parse_qs(query or "").items()}
    sn = (qs.get("SN") or qs.get("sn") or "").strip()
    route = path.rstrip("/").lower()
    if route in ("/iclock/ping",):
        return 200, "OK"
    if not sn or not re.fullmatch(r"[A-Za-z0-9_\-]{3,40}", sn):
        return 400, "ERROR: SN"
    dev = _device(sn, ip)
    if dev is None:
        return 429, "ERROR"
    approved = dev["status"] == "approved"
    if dev["status"] == "blocked":
        return 403, "ERROR"
    text = body.decode("utf-8", "replace") if body else ""

    if route in ("/iclock/cdata", "/iclock/push", "/iclock/registry") and method == "GET":
        if approved and ("INFO" in qs or "pushver" in qs):
            _store_info(sn, qs)
        return 200, _options(dev)

    if route == "/iclock/registry" and method == "POST":
        if approved:
            _store_info(sn, {"registry": text[:500]})
        return 200, f"RegistryCode={sn}"

    if route == "/iclock/cdata" and method == "POST":
        table = (qs.get("table") or "").upper()
        if not approved:
            # Answer OK without storing: some firmware treat errors as "server down". When the owner approves
            # the device, a "resend everything" command is queued so nothing is lost.
            return 200, "OK"
        if table == "OPTIONS":
            _store_info(sn, {"options": text[:2000]})
            return 200, "OK"
        if table == "ATTLOG":
            rows = parse_attlog(text)
            s = db.get_settings()
            review = 0
            if s.get("adms_lock_ip", True) and dev.get("approved_ip") and ip != dev["approved_ip"]:
                # Same serial number from a different address: hold the punches until the owner confirms.
                review = 1
                db.x("UPDATE devices SET new_ip=? WHERE sn=?", (ip, sn))
            ingest_punches(rows, "adms", sn=sn, actor="device", review=review, ip=ip)
            if qs.get("Stamp") and rows:
                db.x("UPDATE devices SET attlog_stamp=? WHERE sn=?", (qs["Stamp"], sn))
            return 200, f"OK: {len(rows)}"
        if table in ("OPERLOG", "USERINFO"):
            n = 0
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("USER ") or table == "USERINFO":
                    kv = _kv(line[5:] if line.startswith("USER ") else line)
                    if kv.get("PIN"):
                        db.x("INSERT INTO device_users(sn, pin, name, updated_at) VALUES (?,?,?,?) "
                             "ON CONFLICT(sn, pin) DO UPDATE SET name=excluded.name, updated_at=excluded.updated_at",
                             (sn, kv["PIN"], kv.get("Name", ""), db.now_s()))
                n += 1
            return 200, f"OK: {n}"
        return 200, "OK"

    if route == "/iclock/getrequest":
        if "INFO" in qs:
            _store_info(sn, {"INFO": qs["INFO"]})
        if not approved:
            return 200, "OK"
        stale = (db.now() - timedelta(minutes=10)).strftime(FMT)
        db.x("UPDATE device_commands SET status=CASE WHEN attempts >= 3 THEN 'failed' ELSE 'queued' END "
             "WHERE sn=? AND status='sent' AND sent_at < ?", (sn, stale))
        cmd = db.q1("SELECT * FROM device_commands WHERE sn=? AND status='queued' ORDER BY id LIMIT 1", (sn,))
        if not cmd:
            return 200, "OK"
        db.x("UPDATE device_commands SET status='sent', sent_at=?, attempts=attempts+1 WHERE id=?", (db.now_s(), cmd["id"]))
        return 200, f"C:{cmd['id']}:{cmd['command']}\n"

    if route == "/iclock/devicecmd":
        for line in text.splitlines():
            kv = {k: v[0] for k, v in parse_qs(line.strip()).items()}
            if kv.get("ID", "").isdigit():
                try:
                    ok = int(kv.get("Return", "0") or "0") >= 0  # DATA QUERY returns a record count
                except ValueError:
                    ok = False
                db.x("UPDATE device_commands SET status=?, return_code=?, done_at=? WHERE id=? AND sn=?",
                     ("done" if ok else "failed", kv.get("Return"), db.now_s(), int(kv["ID"]), sn))
        return 200, "OK"

    return 200, "OK"


def _store_info(sn, data):
    dev = db.q1("SELECT info FROM devices WHERE sn=?", (sn,))
    try:
        info = json.loads(dev["info"] or "{}") if dev else {}
    except ValueError:
        info = {}
    info.update({k: str(v)[:2000] for k, v in data.items()})
    db.x("UPDATE devices SET info=? WHERE sn=?", (json.dumps(info, ensure_ascii=False), sn))


def queue_command(sn, action, employee=None):
    if action == "push_user":
        if not employee or not employee.get("device_pin"):
            raise ValueError("الموظف ما له رقم بصمة")
        name = re.sub(r"[^A-Za-z0-9 .'-]", "", employee.get("name_en") or "")[:24].strip() or f"EMP{employee['device_pin']}"
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,24}", str(employee["device_pin"])):
            raise ValueError("رقم البصمة غير صالح")
        cmd, label = f"DATA UPDATE USERINFO PIN={employee['device_pin']}\tName={name}\tPri=0\tPasswd=\tCard=\tGrp=1\tTZ=0000000100000000\tVerify=0", \
            f"إضافة {employee['name_ar']} إلى الجهاز"
    elif action in SAFE_COMMANDS:
        cmd, label = SAFE_COMMANDS[action]
        cmd = cmd.replace("{now}", db.now_s())
        if action == "resend_all":
            db.x("UPDATE devices SET attlog_stamp='0' WHERE sn=?", (sn,))
    else:
        raise ValueError("أمر غير معروف")
    if "\n" in cmd or "\r" in cmd:
        raise ValueError("أمر غير صالح")
    return db.x("INSERT INTO device_commands(sn, command, label, status, created_at) VALUES (?,?,?,?,?)",
                (sn, cmd, label, "queued", db.now_s()))
