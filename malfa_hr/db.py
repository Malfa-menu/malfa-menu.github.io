"""SQLite storage for Malfa HR. One file, no external dependencies."""
import json
import os
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

DATA_DIR = os.environ.get("MALFA_DATA_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"))
DB_PATH = os.path.join(DATA_DIR, "malfa_hr.sqlite3")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")

_local = threading.local()
_write_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS admins (
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT,
  pass_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'admin',
  must_change INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, created_at TEXT);

CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY, kind TEXT NOT NULL, user_id INTEGER NOT NULL,
  expires_at TEXT NOT NULL, created_at TEXT);

CREATE TABLE IF NOT EXISTS shifts (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_en TEXT,
  start_time TEXT NOT NULL, end_time TEXT NOT NULL,
  break_minutes INTEGER NOT NULL DEFAULT 0,
  day_overrides TEXT NOT NULL DEFAULT '{}', color TEXT, active INTEGER NOT NULL DEFAULT 1);

CREATE TABLE IF NOT EXISTS employees (
  id INTEGER PRIMARY KEY, emp_no TEXT UNIQUE NOT NULL, device_pin TEXT UNIQUE,
  name_ar TEXT NOT NULL, name_en TEXT, gender TEXT NOT NULL DEFAULT 'M',
  is_saudi INTEGER NOT NULL DEFAULT 0, nationality TEXT, id_number TEXT,
  phone TEXT, email TEXT, job_title TEXT, department TEXT,
  hire_date TEXT NOT NULL, contract_type TEXT NOT NULL DEFAULT 'fixed', contract_end TEXT,
  probation_days INTEGER NOT NULL DEFAULT 90,
  basic REAL NOT NULL DEFAULT 0, housing REAL NOT NULL DEFAULT 0,
  transport REAL NOT NULL DEFAULT 0, other_allowance REAL NOT NULL DEFAULT 0,
  gosi_system TEXT NOT NULL DEFAULT 'legacy', iban TEXT, bank TEXT,
  default_week TEXT NOT NULL DEFAULT '{}',
  leave_opening REAL NOT NULL DEFAULT 0, leave_opening_date TEXT,
  status TEXT NOT NULL DEFAULT 'active', end_date TEXT, end_reason TEXT,
  pin_hash TEXT, must_change_pin INTEGER NOT NULL DEFAULT 1, lang TEXT NOT NULL DEFAULT 'ar',
  notes TEXT, created_at TEXT, updated_at TEXT);

CREATE TABLE IF NOT EXISTS roster (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, date TEXT NOT NULL,
  shift_id INTEGER, note TEXT, UNIQUE(employee_id, date));

CREATE TABLE IF NOT EXISTS holidays (id INTEGER PRIMARY KEY, date TEXT UNIQUE NOT NULL, name TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS devices (
  id INTEGER PRIMARY KEY, sn TEXT UNIQUE NOT NULL, name TEXT,
  status TEXT NOT NULL DEFAULT 'pending', last_seen TEXT, last_ip TEXT,
  info TEXT, attlog_stamp TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS device_commands (
  id INTEGER PRIMARY KEY, sn TEXT NOT NULL, command TEXT NOT NULL, label TEXT,
  status TEXT NOT NULL DEFAULT 'queued', return_code TEXT,
  created_at TEXT, sent_at TEXT, done_at TEXT);

CREATE TABLE IF NOT EXISTS device_users (
  sn TEXT NOT NULL, pin TEXT NOT NULL, name TEXT, updated_at TEXT, PRIMARY KEY (sn, pin));

CREATE TABLE IF NOT EXISTS punches (
  id INTEGER PRIMARY KEY, pin TEXT NOT NULL, ts TEXT NOT NULL, source TEXT NOT NULL,
  sn TEXT, state TEXT, verify TEXT, note TEXT, created_by TEXT, created_at TEXT,
  deleted INTEGER NOT NULL DEFAULT 0, UNIQUE(pin, ts));
CREATE INDEX IF NOT EXISTS idx_punches_pin_ts ON punches(pin, ts);

CREATE TABLE IF NOT EXISTS attendance_overrides (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, date TEXT NOT NULL,
  status TEXT NOT NULL, note TEXT, created_by TEXT, created_at TEXT, UNIQUE(employee_id, date));

CREATE TABLE IF NOT EXISTS leave_requests (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, leave_type TEXT NOT NULL,
  start_date TEXT NOT NULL, end_date TEXT NOT NULL, days REAL NOT NULL,
  reason TEXT, attachment TEXT, attachment_orig TEXT,
  status TEXT NOT NULL DEFAULT 'pending', admin_note TEXT,
  decided_by TEXT, decided_at TEXT, created_by TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS leave_adjustments (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, days REAL NOT NULL,
  note TEXT, created_by TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS advances (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, amount REAL NOT NULL,
  months INTEGER NOT NULL DEFAULT 1, reason TEXT, employee_consent INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'pending', approved_amount REAL, monthly_installment REAL,
  start_cycle TEXT, admin_note TEXT, decided_by TEXT, decided_at TEXT, created_by TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS payroll_runs (
  id INTEGER PRIMARY KEY, cycle_start TEXT NOT NULL, cycle_end TEXT UNIQUE NOT NULL,
  pay_date TEXT, status TEXT NOT NULL DEFAULT 'draft', totals TEXT,
  created_by TEXT, created_at TEXT, computed_at TEXT, approved_at TEXT, published_at TEXT);

CREATE TABLE IF NOT EXISTS payroll_lines (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, employee_id INTEGER NOT NULL,
  data TEXT NOT NULL, net REAL NOT NULL, UNIQUE(run_id, employee_id));

CREATE TABLE IF NOT EXISTS advance_deductions (
  id INTEGER PRIMARY KEY, advance_id INTEGER NOT NULL, run_id INTEGER NOT NULL,
  amount REAL NOT NULL, UNIQUE(advance_id, run_id));

CREATE TABLE IF NOT EXISTS pay_adjustments (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, cycle_end TEXT NOT NULL,
  kind TEXT NOT NULL, amount REAL NOT NULL, note TEXT, created_by TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS pay_overrides (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, cycle_end TEXT NOT NULL, field TEXT NOT NULL,
  amount REAL, qty REAL, note TEXT, created_by TEXT, created_at TEXT, UNIQUE(employee_id, cycle_end, field));

CREATE TABLE IF NOT EXISTS ot_overrides (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, item TEXT NOT NULL, minutes INTEGER NOT NULL,
  note TEXT, created_by TEXT, created_at TEXT, UNIQUE(employee_id, item));

CREATE TABLE IF NOT EXISTS week_history (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, effective_date TEXT NOT NULL, default_week TEXT NOT NULL,
  created_by TEXT, created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_week_hist ON week_history(employee_id, effective_date);

CREATE TABLE IF NOT EXISTS news_seen (             -- what an employee has put away from "new for you"
  employee_id INTEGER NOT NULL, key TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (employee_id, key));
CREATE TABLE IF NOT EXISTS app_keys (name TEXT PRIMARY KEY, value TEXT NOT NULL);     -- the site's own signing key for notifications
CREATE TABLE IF NOT EXISTS push_subs (             -- phones that asked for notifications
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, user_id INTEGER NOT NULL, endpoint TEXT NOT NULL, p256dh TEXT NOT NULL, auth TEXT NOT NULL,
  site TEXT, created_at TEXT, last_ok TEXT, fails INTEGER NOT NULL DEFAULT 0, UNIQUE(kind, endpoint));
CREATE TABLE IF NOT EXISTS push_sent (             -- what each person was already told
  kind TEXT NOT NULL, user_id INTEGER NOT NULL, key TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (kind, user_id, key));
CREATE TABLE IF NOT EXISTS shift_history (
  id INTEGER PRIMARY KEY, shift_id INTEGER NOT NULL, effective_date TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL,
  break_minutes INTEGER NOT NULL DEFAULT 0, day_overrides TEXT NOT NULL DEFAULT '{}', created_by TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS advance_payments (
  id INTEGER PRIMARY KEY, advance_id INTEGER NOT NULL, amount REAL NOT NULL, date TEXT NOT NULL, note TEXT,
  created_by TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS settlements (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, end_date TEXT NOT NULL, reason TEXT NOT NULL,
  cycle_end TEXT NOT NULL, data TEXT NOT NULL, total REAL NOT NULL,
  created_by TEXT, created_by_name TEXT, created_at TEXT, paid_at TEXT, UNIQUE(employee_id));

CREATE TABLE IF NOT EXISTS payroll_versions (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, status TEXT, totals TEXT, lines TEXT NOT NULL,
  created_by TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, doc_type TEXT NOT NULL,
  number TEXT, issue_date TEXT, expiry_date TEXT, file_name TEXT, file_orig TEXT,
  note TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS swap_requests (
  id INTEGER PRIMARY KEY, requester_id INTEGER NOT NULL, target_id INTEGER NOT NULL,
  date TEXT NOT NULL, note TEXT, status TEXT NOT NULL DEFAULT 'pending_colleague',
  created_at TEXT, decided_at TEXT, decided_by TEXT);

CREATE TABLE IF NOT EXISTS announcements (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS salary_history (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, effective_date TEXT NOT NULL,
  basic REAL NOT NULL, housing REAL NOT NULL, transport REAL NOT NULL, other_allowance REAL NOT NULL,
  created_by TEXT, created_at TEXT);
CREATE INDEX IF NOT EXISTS idx_salary_hist ON salary_history(employee_id, effective_date);

CREATE TABLE IF NOT EXISTS attendance_requests (
  id INTEGER PRIMARY KEY, employee_id INTEGER NOT NULL, date TEXT NOT NULL, kind TEXT NOT NULL,
  time TEXT, note TEXT, attachment TEXT, attachment_orig TEXT, status TEXT NOT NULL DEFAULT 'pending',
  admin_note TEXT, decided_by TEXT, decided_at TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, actor TEXT, action TEXT NOT NULL,
  entity TEXT, entity_id TEXT, details TEXT);
"""


def tz():
    hours = float(os.environ.get("MALFA_TZ_HOURS", "3"))
    return timezone(timedelta(hours=hours))


def now():
    """Local wall-clock time (Riyadh, UTC+3, no daylight saving). MALFA_NOW pins the clock for tests."""
    fixed = os.environ.get("MALFA_NOW")
    if fixed:
        return datetime.strptime(fixed, "%Y-%m-%d %H:%M:%S")
    return datetime.now(tz()).replace(tzinfo=None, microsecond=0)


def now_s():
    return now().strftime("%Y-%m-%d %H:%M:%S")


def today():
    return now().date()


def conn():
    c = getattr(_local, "conn", None)
    if c is None:
        os.makedirs(DATA_DIR, exist_ok=True)
        c = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        # WAL needs shared memory, which network file systems (some hosts) do not offer: MALFA_SQLITE_JOURNAL=DELETE there.
        c.execute("PRAGMA journal_mode=%s" % ("DELETE" if os.environ.get("MALFA_SQLITE_JOURNAL", "").upper() == "DELETE" else "WAL"))
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=30000")
        _local.conn = c
    return c


def reset_connection():
    c = getattr(_local, "conn", None)
    if c is not None:
        c.close()
    _local.conn = None


def q(sql, params=()):
    return [dict(r) for r in conn().execute(sql, params).fetchall()]


def q1(sql, params=()):
    r = conn().execute(sql, params).fetchone()
    return dict(r) if r else None


def x(sql, params=()):
    with _write_lock:
        cur = conn().execute(sql, params)
        return cur.lastrowid


class tx:
    """Write transaction: with tx(): ..."""

    def __enter__(self):
        _write_lock.acquire()
        conn().execute("BEGIN IMMEDIATE")
        return self

    def __exit__(self, et, ev, tb):
        try:
            if et is None:
                conn().execute("COMMIT")
            else:
                conn().execute("ROLLBACK")
        finally:
            _write_lock.release()
        return False


def audit(actor, action, entity=None, entity_id=None, details=None):
    x("INSERT INTO audit_log(ts, actor, action, entity, entity_id, details) VALUES (?,?,?,?,?,?)",
      (now_s(), actor, action, entity, None if entity_id is None else str(entity_id),
       json.dumps(details, ensure_ascii=False) if details is not None else None))


# ---------------------------------------------------------------- settings
DEFAULT_SETTINGS = {
    "payroll_approver": None,       # dashboard user whose approval the payroll needs; None = one-step approval
    "company_name_ar": "شركة ملفى الضيافة للقهوة المختصة",
    "company_name_en": "Malfa Coffee House",
    "cycle_start_day": 21,          # attendance cycle: 21st of previous month to the 20th
    "pay_day": 27,
    "day_divisor": 30,              # daily wage = monthly wage / 30
    "std_daily_hours": 8,           # Art. 98: 8 hours a day
    "day_boundary_hour": 5,         # punches before 05:00 belong to the previous working day
    "grace_late_minutes": 10,
    "grace_early_minutes": 10,
    "late_deduction": True,
    "early_leave_deduction": True,
    "ot_rest_days": True,           # Art. 107 (2025): all hours on rest days & holidays are overtime
    "ot_after_shift": False,        # Malfa rule: hours after the shift are not overtime
    "ot_after_shift_min_minutes": 35,
    "ot_basic_pct": 50,             # Art. 107: hourly wage + 50% of basic hourly wage
    "max_loan_deduction_pct": 10,   # Art. 92(1)
    "max_total_deduction_pct": 50,  # Art. 93
    "gosi": {
        "legacy_pension": 9.0,
        "new_pension_schedule": [["2024-07-03", 9.0], ["2025-07-01", 9.5], ["2026-07-01", 10.0],
                                 ["2027-07-01", 10.5], ["2028-07-01", 11.0]],
        "saned": 0.75,
        "hazards": 2.0,
        "base_cap": 45000,
    },
    "eos_components": ["basic", "housing", "transport", "other_allowance"],
    "doc_alert_days": 60,
    "contract_alert_days": 60,
    "adms_timezone": 3,
    "bridge_token": "",
    "tracking_start": "",           # attendance before this date is not tracked (no absence or late deductions)
    "pay_structural_ot": True,      # Art. 98/107: scheduled hours above the daily/weekly cap are overtime
    "daily_max_hours": 9,           # cafés and restaurants: 9 h/day (Ministerial Decision 2836/1427); general rule 8
    "weekly_max_hours": 48,
    "ramadan_daily_hours": 6,       # Muslim employees during Ramadan
    "ramadan_weekly_hours": 36,
    "annual_leave_basis": "calendar",  # calendar | working (match the Qiwa contract)
    "adms_lock_ip": True,           # quarantine device punches that arrive from a new IP until approved
    "ramadan_start": "",
    "ramadan_end": "",
    "flexible_rest_day": False,     # a rest day worked + a work day missed in the same week is a swap (Malfa turns it on)
    "mobile_punch": False,          # employees may punch from their phone on the employee site
    "mobile_punch_lat": "",         # café location; a phone punch counts only within the radius below
    "mobile_punch_lng": "",
    "mobile_punch_radius": 100,     # metres
    "max_advance_salaries": 1,      # the most an employee can ask for, in monthly wages
}


def get_settings():
    s = dict(DEFAULT_SETTINGS)
    for r in q("SELECT key, value FROM settings"):
        try:
            s[r["key"]] = json.loads(r["value"])
        except ValueError:
            s[r["key"]] = r["value"]
    return s


def set_setting(key, value):
    x("INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
      (key, json.dumps(value, ensure_ascii=False)))


MIGRATIONS = [
    ("employees", "is_muslim", "INTEGER NOT NULL DEFAULT 1"),
    ("employees", "privacy_ack", "TEXT"),
    ("roster", "is_cover", "INTEGER NOT NULL DEFAULT 0"),
    ("pay_adjustments", "category", "TEXT"),
    ("pay_adjustments", "retro_for", "TEXT"),
    ("devices", "approved_ip", "TEXT"),
    ("devices", "new_ip", "TEXT"),
    ("punches", "review", "INTEGER NOT NULL DEFAULT 0"),
    ("punches", "ip", "TEXT"),
    ("device_commands", "attempts", "INTEGER NOT NULL DEFAULT 0"),
    ("employees", "mobile_punch", "INTEGER NOT NULL DEFAULT 1"),
    ("employees", "attendance_exempt", "INTEGER NOT NULL DEFAULT 0"),
    ("payroll_runs", "submitted_by", "INTEGER"),
    ("payroll_runs", "submitted_by_name", "TEXT"),
    ("payroll_runs", "submitted_at", "TEXT"),
    ("payroll_runs", "approved_by_name", "TEXT"),
    ("payroll_runs", "return_note", "TEXT"),
    ("payroll_runs", "returned_by_name", "TEXT"),
    ("payroll_runs", "returned_at", "TEXT"),
    ("swap_requests", "admin_note", "TEXT"),
    ("attendance_requests", "time_out", "TEXT"),    # "I worked but did not punch" carries both times
    ("employees", "job_title_en", "TEXT"),
    ("employees", "pin_issued_at", "TEXT"),       # when the last temporary PIN was made for him
    ("announcements", "title_en", "TEXT"),
    ("announcements", "body_en", "TEXT"),
    ("payroll_runs", "submit_note", "TEXT"),        # what the preparer writes to the approver
    ("payroll_versions", "note", "TEXT"),
    ("payroll_runs", "paid_at", "TEXT"),            # the day the transfer was made
    ("payroll_runs", "paid_by_name", "TEXT"),
    ("payroll_runs", "rules", "TEXT"),              # the settings it was closed under
    ("pay_adjustments", "void", "TEXT"),            # 'waived' by the management, or 'settlement:<id>' paid in a final settlement
]


def _migrate():
    for table, col, decl in MIGRATIONS:
        cols = {r["name"] for r in q(f"PRAGMA table_info({table})")}
        if col not in cols:
            conn().execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


def init():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    try:
        os.chmod(DATA_DIR, 0o700)
    except OSError:
        pass
    conn().executescript(SCHEMA)
    _migrate()
    if not q1("SELECT id FROM salary_history LIMIT 1"):
        for e in q("SELECT * FROM employees"):
            x("INSERT INTO salary_history(employee_id, effective_date, basic, housing, transport, other_allowance, created_by, created_at) "
              "VALUES (?,?,?,?,?,?,?,?)", (e["id"], e["hire_date"], e["basic"], e["housing"], e["transport"], e["other_allowance"], "migration", now_s()))
    s = get_settings()
    if not s.get("tracking_start"):
        set_setting("tracking_start", today().isoformat())
    if not s.get("bridge_token"):
        import secrets
        set_setting("bridge_token", secrets.token_urlsafe(32))
    if not q1("SELECT id FROM shifts LIMIT 1"):
        # Malfa's current shifts. Thursday (3) and Friday (4) nights run to 02:00.
        x("INSERT INTO shifts(name, name_en, start_time, end_time, break_minutes, day_overrides, color) VALUES (?,?,?,?,?,?,?)",
          ("الصباحي", "Morning", "08:30", "16:00", 30, "{}", "#FF9500"))
        x("INSERT INTO shifts(name, name_en, start_time, end_time, break_minutes, day_overrides, color) VALUES (?,?,?,?,?,?,?)",
          ("الليلي", "Night", "16:00", "01:00", 30, json.dumps({"3": {"end_time": "02:00"}, "4": {"end_time": "02:00"}}), "#5856D6"))
