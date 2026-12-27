"""End-to-end tests: python3 -m unittest discover -s tests -v"""
import base64
import datetime
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import http.cookiejar
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = tempfile.mkdtemp(prefix="mhr-test-")
os.environ["MALFA_DATA_DIR"] = DATA
os.environ["MALFA_NOW"] = "2026-11-25 12:00:00"   # a Wednesday
os.environ["MALFA_QUIET"] = "1"
sys.path.insert(0, ROOT)

from malfa_hr import adms, attendance, db, importers, labor, payroll, security  # noqa: E402

db.init()
db.set_setting("tracking_start", "2026-01-01")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Client:
    def __init__(self, base):
        self.base = base
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None, csrf=True, raw=False, headers=None):
        h = {"Content-Type": "application/json"}
        if csrf:
            h["X-Requested-With"] = "malfa"
        h.update(headers or {})
        data = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None)
        r = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with self.op.open(r) as resp:
                b = resp.read()
                return resp.status, (b.decode() if raw else json.loads(b or b"{}"))
        except urllib.error.HTTPError as e:
            b = e.read()
            try:
                return e.code, (b.decode() if raw else json.loads(b or b"{}"))
            except ValueError:
                return e.code, b.decode()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        cls.port, cls.adms_port = free_port(), free_port()
        env = dict(os.environ, MALFA_ADMIN_PASSWORD="TestPassword-123")
        cls.proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "run.py"), "--host", "127.0.0.1",
                                     "--port", str(cls.port), "--adms-port", str(cls.adms_port)], env=env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(50):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{cls.port}/", timeout=0.5)
                break
            except Exception:
                time.sleep(0.1)
        cls.admin = Client(f"http://127.0.0.1:{cls.port}")
        st, d = cls.admin.call("POST", "/api/admin/login", {"username": "admin", "password": "TestPassword-123"})
        assert st == 200 and d["must_change"], d
        st, d = cls.admin.call("POST", "/api/admin/password", {"current": "TestPassword-123", "new": "NewPassword-456"})
        assert st == 200, d

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(5)


def tearDownModule():
    shutil.rmtree(DATA, ignore_errors=True)


class T1Rules(unittest.TestCase):
    def test_eos(self):
        r = labor.eos_award(6000, "2020-01-01", "2026-12-31", "contract_end")
        self.assertAlmostEqual(r["years"], 7.0, places=1)
        self.assertAlmostEqual(r["award"], 6000 * 0.5 * 5 + 6000 * 2, delta=40)
        self.assertEqual(labor.eos_award(6000, "2025-01-01", "2026-06-30", "resignation")["award"], 0)
        r3 = labor.eos_award(6000, "2022-01-01", "2025-12-31", "resignation")
        self.assertAlmostEqual(r3["award"], 6000 * 0.5 * 4 / 3, delta=20)
        self.assertEqual(labor.eos_award(6000, "2015-01-01", "2026-01-01", "art80")["award"], 0)

    def test_annual_accrual(self):
        self.assertAlmostEqual(labor.annual_accrued("2025-01-01", "2025-12-31"), 21, delta=0.1)
        self.assertAlmostEqual(labor.annual_accrued("2020-01-01", "2025-12-31") - labor.annual_accrued("2020-01-01", "2024-12-31"),
                               30, delta=0.2)

    def test_sick_tiers(self):
        days = [f"2026-01-{d:02d}" for d in range(1, 32)] + [f"2026-02-{d:02d}" for d in range(1, 29)] + \
               [f"2026-03-{d:02d}" for d in range(1, 32)] + ["2026-04-01", "2027-02-01"]
        t = labor.sick_tiers(days)
        self.assertEqual(t["2026-01-30"], 1.0)
        self.assertEqual(t["2026-01-31"], 0.75)
        self.assertEqual(t["2026-03-31"], 0.75)  # day 90
        self.assertEqual(t["2026-04-01"], 0.0)   # day 91
        self.assertEqual(t["2027-02-01"], 1.0)   # a new sick-leave year

    def test_gosi(self):
        s = db.get_settings()
        emp = {"basic": 5000, "housing": 1250, "is_saudi": 1, "gosi_system": "legacy"}
        self.assertEqual(labor.gosi(emp, "2026-11-20", s)["employee"], labor.round2(6250 * 0.0975))
        emp["gosi_system"] = "new"
        self.assertEqual(labor.gosi(emp, "2026-11-20", s)["employee"], labor.round2(6250 * 0.1075))
        self.assertEqual(labor.gosi(emp, "2026-06-20", s)["employee"], labor.round2(6250 * 0.1025))
        emp.update(is_saudi=0)
        g = labor.gosi(emp, "2026-11-20", s)
        self.assertEqual((g["employee"], g["employer"]), (0.0, 125.0))

    def test_cycle(self):
        self.assertEqual(payroll.cycle_for("2026-11-25", 21), (labor.d("2026-11-21"), labor.d("2026-12-20")))
        self.assertEqual(payroll.cycle_for("2026-11-20", 21), (labor.d("2026-10-21"), labor.d("2026-11-20")))
        self.assertEqual(payroll.cycle_for("2027-01-05", 21), (labor.d("2026-12-21"), labor.d("2027-01-20")))
        self.assertEqual(payroll.pay_date_for("2026-11-20", {"pay_day": 27}), "2026-11-27")

    def test_importers(self):
        dat = b"     7\t2026-11-21 08:31:02\t1\t0\t0\t0\n     7\t2026-11-21 16:02:40\t1\t0\t0\t0\n"
        rows, bad = importers.parse_file("1_attlog.dat", dat)
        self.assertEqual([r["pin"] for r in rows], ["7", "7"])
        csv_ = "AC-No.,Name,Time\n7,Ali,21/11/2026 08:31\n7,Ali,21/11/2026 04:02 PM\n".encode()
        rows, bad = importers.parse_file("x.csv", csv_)
        self.assertEqual(rows[1]["ts"], "2026-11-21 16:02:00")
        rows, _ = importers.parse_file("x.csv", csv_.replace(b"21/11/2026", b"11/21/2026"), "mdy")
        self.assertEqual(rows[0]["ts"], "2026-11-21 08:31:00")
        self.assertEqual(len(importers.parse_file("x.xlsx", make_xlsx([["No.", "Date/Time"], ["9", "2026-11-22 08:29:00"],
                                                                       ["9", 46348.5]]))[0]), 2)


def make_xlsx(rows):
    buf = io.BytesIO()
    z = zipfile.ZipFile(buf, "w")
    strings, xml_rows = [], []
    for i, r in enumerate(rows, 1):
        cells = []
        for j, v in enumerate(r):
            ref = chr(65 + j) + str(i)
            if isinstance(v, (int, float)):
                cells.append(f'<c r="{ref}"><v>{v}</v></c>')
            else:
                strings.append(v)
                cells.append(f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>')
        xml_rows.append(f'<row r="{i}">{"".join(cells)}</row>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    z.writestr("xl/sharedStrings.xml", f'<sst {ns}>' + "".join(f"<si><t>{s}</t></si>" for s in strings) + "</sst>")
    z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData>{"".join(xml_rows)}</sheetData></worksheet>')
    z.close()
    return buf.getvalue()


class T2Flow(Base):
    def emp(self, **kw):
        body = {"emp_no": kw.get("emp_no", "2001"), "device_pin": kw.get("pin", "21"), "name_ar": kw.get("name", "موظف تجربة"),
                "name_en": "Test", "hire_date": kw.get("hire", "2026-01-01"), "contract_end": "2028-12-31", "basic": kw.get("basic", 3000),
                "housing": 750, "transport": 250, "gender": kw.get("gender", "M"), "is_saudi": kw.get("saudi", 0),
                "default_week": kw.get("week", {"0": 1, "1": 1, "2": 1, "3": 1, "5": 1, "6": 1})}  # Friday (4) off
        st, d = self.admin.call("POST", "/api/admin/employees", body)
        self.assertEqual(st, 200, d)
        return d

    def test_a_adms_flow(self):
        e = self.emp()
        A = Client(f"http://127.0.0.1:{self.adms_port}")
        st, txt = A.call("GET", "/iclock/cdata?SN=TESTSN001&options=all&pushver=2.4.1", csrf=False, raw=True)
        self.assertEqual(st, 200)
        self.assertIn("GET OPTION FROM: TESTSN001", txt)
        log = "21\t2026-11-23 08:41:10\t0\t1\t0\t0\n21\t2026-11-23 16:00:30\t1\t1\t0\t0\n"
        st, txt = A.call("POST", "/iclock/cdata?SN=TESTSN001&table=ATTLOG&Stamp=100", log.encode(), csrf=False, raw=True)
        self.assertEqual(st, 200)  # answered OK but nothing stored until the owner approves the device
        self.assertIsNone(db.q1("SELECT id FROM punches WHERE pin='21'"))
        st, d = self.admin.call("GET", "/api/admin/devices")
        dev = [x for x in d["devices"] if x["sn"] == "TESTSN001"][0]
        self.assertEqual(dev["status"], "pending")
        self.admin.call("PUT", f"/api/admin/devices/{dev['id']}", {"status": "approved", "name": "Entrance"})
        st, txt = A.call("POST", "/iclock/cdata?SN=TESTSN001&table=ATTLOG&Stamp=100", log.encode(), csrf=False, raw=True)
        self.assertEqual((st, txt), (200, "OK: 2"))
        # Friday 2026-11-27 is his rest day: worked → overtime. Wednesday 2026-11-25 absent? now = 12:00 → absent? shift 08:30-16:00 → not_in_yet
        log2 = "21\t2026-11-20 16:10:00\t0\t1\n21\t2026-11-21 00:55:00\t1\t1\n"
        A.call("POST", "/iclock/cdata?SN=TESTSN001&table=ATTLOG", log2.encode(), csrf=False, raw=True)
        A.call("POST", "/iclock/cdata?SN=TESTSN001&table=OPERLOG", b"USER PIN=21\tName=Test\tPri=0\n", csrf=False, raw=True)
        # approval queued a "send everything again" command first
        st, txt = A.call("GET", "/iclock/getrequest?SN=TESTSN001", csrf=False, raw=True)
        self.assertIn(":CHECK", txt)
        cid0 = int(txt.split(":")[1])
        A.call("POST", "/iclock/devicecmd?SN=TESTSN001", f"ID={cid0}&Return=0&CMD=CHECK".encode(), csrf=False, raw=True)
        st, d = self.admin.call("POST", f"/api/admin/devices/{dev['id']}/command", {"action": "query_all"})
        self.assertEqual(st, 200)
        st, txt = A.call("GET", "/iclock/getrequest?SN=TESTSN001", csrf=False, raw=True)
        self.assertTrue(txt.startswith(f"C:{d['id']}:DATA QUERY ATTLOG"), txt)
        A.call("POST", "/iclock/devicecmd?SN=TESTSN001", f"ID={d['id']}&Return=0&CMD=DATA".encode(), csrf=False, raw=True)
        cmd = db.q1("SELECT status FROM device_commands WHERE id=?", (d["id"],))
        self.assertEqual(cmd["status"], "done")
        st, d = self.admin.call("GET", f"/api/admin/attendance?start=2026-11-21&end=2026-11-25&employee_id={e['id']}")
        days = {x["date"]: x for x in d["employees"][0]["days"]}
        self.assertEqual(days["2026-11-23"]["status"], "late")
        self.assertEqual(days["2026-11-23"]["late"], 11)
        self.assertEqual(days["2026-11-22"]["status"], "absent")
        self.assertEqual(days["2026-11-25"]["status"], "not_in_yet")
        # the 20th night punches belong to the 20th (out at 00:55 before the 05:00 day boundary)
        st, d = self.admin.call("GET", f"/api/admin/attendance?start=2026-11-20&end=2026-11-20&employee_id={e['id']}")
        r20 = d["employees"][0]["days"][0]
        self.assertEqual((r20["status"], r20["worked"], r20["ot"]), ("off_worked", 525, 525))

    def test_b_payroll_rules(self):
        e = self.emp(emp_no="3001", pin="31", basic=4000, saudi=1)
        pin = "31"
        punches = []
        # cycle 2026-10-21 → 2026-11-20. Work every scheduled day 08:30-16:00, plus two Fridays (rest days) 6h each.
        for day in labor.daterange("2026-10-21", "2026-11-20"):
            if day.weekday() == 4:
                if day.isoformat() in ("2026-10-23", "2026-10-30"):
                    punches += [{"pin": pin, "ts": f"{day} 10:00:00"}, {"pin": pin, "ts": f"{day} 16:00:00"}]
                continue
            if day.isoformat() == "2026-11-02":
                continue  # absent
            tin = "08:52:00" if day.isoformat() == "2026-11-03" else "08:29:00"  # 22 min late once
            punches += [{"pin": pin, "ts": f"{day} {tin}"}, {"pin": pin, "ts": f"{day} 16:01:00"}]
        adms.ingest_punches(punches, "import", actor="test")
        # advance without written consent: 2000 in one go → capped to 10% of 5000 = 500
        db.x("INSERT INTO advances(employee_id, amount, months, employee_consent, status, approved_amount, monthly_installment, start_cycle, created_at) "
             "VALUES (?,?,?,?,?,?,?,?,?)", (e["id"], 2000, 1, 0, "approved", 2000, 2000, "2026-11-20", db.now_s()))
        line = [x for x in payroll.preview("2026-11-20") if x["employee_id"] == e["id"]][0]
        gross = 4000 + 750 + 250
        daily, hourly = gross / 30, gross / 30 / 8
        self.assertEqual(line["absent_days"], 1)
        self.assertAlmostEqual(line["absent_deduction"], daily, delta=0.01)
        self.assertEqual(line["late_minutes"], 22)
        self.assertEqual(line["ot_minutes"], 720)
        self.assertAlmostEqual(line["ot_pay"], 12 * (hourly + 4000 / 30 / 8 * 0.5), delta=0.02)
        self.assertEqual(line["advance_deduction"], 500)
        self.assertTrue(any("المادة 92" in w for w in line["warnings"]))
        self.assertAlmostEqual(line["gosi_employee"], 4750 * 0.1075, delta=0.01)  # hired after 3 Jul 2024: new GOSI system
        expected = gross - daily - 22 * hourly / 60 + line["ot_pay"] - 500 - line["gosi_employee"]
        self.assertAlmostEqual(line["net"], expected, delta=0.05)
        # approve → the installment is recorded, reopen → removed
        rid = payroll.compute_run("2026-11-20", "test")
        payroll.approve_run(rid, "test")
        adv = db.q1("SELECT * FROM advances WHERE employee_id=?", (e["id"],))
        self.assertEqual(payroll.advance_balance(adv), 1500)
        payroll.reopen_run(rid, "test")
        self.assertEqual(payroll.advance_balance(adv), 2000)

    def test_c_portal(self):
        st, d = self.admin.call("POST", "/api/admin/employees", {"emp_no": "4001", "device_pin": "41", "name_ar": "سارة",
                                                                  "hire_date": "2024-01-01", "contract_end": "2028-12-31", "gender": "F", "basic": 4000,
                                                                  "phone": "0551234567", "default_week": {"2": 1}})
        self.assertEqual(st, 200, d)
        pin = d["pin"]
        P = Client(f"http://127.0.0.1:{self.port}")
        st, _ = P.call("POST", "/api/portal/login", {"login": "4001", "pin": "000000"})
        self.assertEqual(st, 401)
        st, d = P.call("POST", "/api/portal/login", {"login": "+966 55 123 4567", "pin": pin})
        self.assertEqual(st, 200, d)
        self.assertTrue(d["must_change_pin"])
        st, _ = P.call("GET", "/api/portal/home")
        self.assertEqual(st, 403)
        st, d = P.call("POST", "/api/portal/pin", {"current": pin, "new": "482915"})
        self.assertEqual(st, 200, d)
        st, home = P.call("GET", "/api/portal/home")
        self.assertEqual(st, 200, home)
        self.assertEqual(len(home["upcoming"]), 7)
        st, d = P.call("POST", "/api/portal/leaves", {"leave_type": "paternity", "start_date": "2026-12-01", "end_date": "2026-12-02"})
        self.assertEqual(st, 400)  # paternity is for men
        st, d = P.call("POST", "/api/portal/leaves", {"leave_type": "annual", "start_date": "2026-12-01", "end_date": "2026-12-03"})
        self.assertEqual(st, 200, d)
        st, d = P.call("POST", "/api/portal/advances", {"amount": 1000, "months": 2})
        self.assertEqual(st, 400)  # consent required
        st, d = P.call("POST", "/api/portal/advances", {"amount": 1000, "months": 2, "consent": True})
        self.assertEqual(st, 200, d)
        st, d = P.call("GET", "/api/portal/payslips")
        self.assertEqual(d["payslips"], [])
        # another employee's document is not reachable
        other = db.q1("SELECT id FROM employees WHERE emp_no<>'4001' LIMIT 1")
        png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode()
        st, d = self.admin.call("POST", "/api/admin/documents", {"employee_id": other["id"], "doc_type": "iqama",
                                                                  "expiry_date": "2026-12-10", "file": {"name": "a.png", "data": png}})
        self.assertEqual(st, 200, d)
        st, _ = P.call("GET", f"/api/portal/documents/{d['id']}/file")
        self.assertEqual(st, 404)
        st, _ = P.call("GET", "/api/admin/employees")
        self.assertEqual(st, 401)
        # no CSRF header → refused
        st, _ = P.call("POST", "/api/portal/lang", {"lang": "en"}, csrf=False)
        self.assertEqual(st, 403)

    def test_d_bridge_and_import(self):
        tok = db.get_settings()["bridge_token"]
        B = Client(f"http://127.0.0.1:{self.port}")
        st, d = B.call("POST", "/api/bridge/punches", {"punches": [{"pin": "88", "ts": "2026-11-24 08:30:00"}]}, csrf=False,
                       headers={"Authorization": "Bearer wrong"})
        self.assertEqual(st, 401)
        st, d = B.call("POST", "/api/bridge/punches", {"device": {"serial": "BR1"}, "punches": [
            {"pin": "88", "ts": "2026-11-24 08:30:00"}, {"pin": "88", "ts": "2026-11-24 08:30:00"}],
            "users": [{"pin": "88", "name": "X"}]}, csrf=False, headers={"Authorization": f"Bearer {tok}"})
        self.assertEqual((st, d["added"]), (200, 1))
        data = base64.b64encode(b"88\t2026-11-24 16:00:00\t1\t0\n88\t2026-11-24 08:30:00\t0\t0\n").decode()
        st, d = self.admin.call("POST", "/api/admin/import/punches", {"file": {"name": "attlog.dat", "data": data}, "preview": True})
        self.assertEqual((st, d["rows"], d["unknown_pins"]), (200, 2, ["88"]))
        st, d = self.admin.call("POST", "/api/admin/import/punches", {"file": {"name": "attlog.dat", "data": data}, "preview": False})
        self.assertEqual(d["added"], 1)

    def test_e_static_and_headers(self):
        r = urllib.request.urlopen(f"http://127.0.0.1:{self.port}/admin")
        self.assertIn("default-src 'self'", r.headers["Content-Security-Policy"])
        st, _ = self.admin.call("GET", "/static/../malfa_hr/db.py", raw=True)
        self.assertEqual(st, 404)


if __name__ == "__main__":
    unittest.main()


def mk_emp(no, pin, week=None, **kw):
    """Insert an employee directly. Default: morning shift (id 1) every day except Friday."""
    week = {"0": 1, "1": 1, "2": 1, "3": 1, "5": 1, "6": 1} if week is None else week
    row = dict(emp_no=no, device_pin=pin, name_ar="اختبار " + no, name_en="Test " + no, hire_date=kw.pop("hire", "2026-01-01"),
               basic=kw.pop("basic", 3000), housing=750, transport=250, default_week=json.dumps(week), is_saudi=0,
               gosi_system="legacy", status="active", created_at=db.now_s())
    row.update(kw)
    eid = db.x(f"INSERT INTO employees({','.join(row)}) VALUES ({','.join('?' * len(row))})", tuple(row.values()))
    db.x("INSERT INTO salary_history(employee_id, effective_date, basic, housing, transport, other_allowance) VALUES (?,?,?,?,?,0)",
         (eid, row["hire_date"], row["basic"], row["housing"], row["transport"]))
    return db.q1("SELECT * FROM employees WHERE id=?", (eid,))


def line_for(eid, cycle_end):
    return [x for x in payroll.preview(cycle_end) if x["employee_id"] == eid][0]


def day_for(eid, day):
    e = db.q1("SELECT * FROM employees WHERE id=?", (eid,))
    return attendance.compute([e], day, day)[eid][0]


class T3Council(unittest.TestCase):
    """Regression tests for the bugs the review council reproduced."""

    def test_empty_week_rejected_and_unscheduled_not_overtime(self):
        from malfa_hr import api_admin
        from malfa_hr.web import HTTPError
        with self.assertRaises(HTTPError):
            api_admin.read_employee({"emp_no": "x1", "name_ar": "x", "hire_date": "2026-01-01", "default_week": {}})
        e = mk_emp("5001", "501", week={})
        adms.ingest_punches([{"pin": "501", "ts": f"{d} 08:29:00"} for d in ("2026-11-01", "2026-11-02")] +
                            [{"pin": "501", "ts": f"{d} 16:01:00"} for d in ("2026-11-01", "2026-11-02")], "import")
        ln = line_for(e["id"], "2026-11-20")
        self.assertEqual(ln["ot_minutes"], 0)
        self.assertTrue(any("جدول" in w for w in ln["warnings"]))

    def test_partial_month_feb_costs_exactly_missing_days(self):
        e = mk_emp("5002", "502", end_date="2027-03-19")
        ln = line_for(e["id"], "2027-03-20")   # 28-day cycle, last day not employed
        self.assertAlmostEqual(ln["earned"], 4000 - 4000 / 30, delta=0.01)

    def test_whole_cycle_unpaid_never_negative(self):
        e = mk_emp("5003", "503", hire="2026-09-01", is_saudi=1, gosi_system="legacy")
        db.x("INSERT INTO leave_requests(employee_id, leave_type, start_date, end_date, days, status) VALUES (?,?,?,?,?,?)",
             (e["id"], "unpaid", "2026-10-21", "2026-11-20", 31, "approved"))
        db.x("INSERT INTO advances(employee_id, amount, months, employee_consent, status, approved_amount, monthly_installment, start_cycle) "
             "VALUES (?,?,?,?,?,?,?,?)", (e["id"], 300, 1, 1, "approved", 300, 300, "2026-11-20"))
        ln = line_for(e["id"], "2026-11-20")
        self.assertEqual(ln["earned"] - ln["unpaid_leave_deduction"], 0)
        self.assertEqual(ln["advance_deduction"], 0)     # deferred, not taken from a zero salary

    def test_loan_cap_is_total_and_no_double_deduction(self):
        e = mk_emp("5004", "504")
        for _ in range(2):
            db.x("INSERT INTO advances(employee_id, amount, months, employee_consent, status, approved_amount, monthly_installment, start_cycle) "
                 "VALUES (?,?,?,?,?,?,?,?)", (e["id"], 2000, 1, 0, "approved", 2000, 2000, "2026-10-20"))
        ln = line_for(e["id"], "2026-11-20")
        self.assertLessEqual(ln["advance_deduction"], 400.0 + 0.01)   # 10% of 4000 for both together
        # two cycles computed before either is approved: approving both must not over-deduct
        f = mk_emp("5005", "505")
        aid = db.x("INSERT INTO advances(employee_id, amount, months, employee_consent, status, approved_amount, monthly_installment, start_cycle) "
                   "VALUES (?,?,?,?,?,?,?,?)", (f["id"], 300, 1, 1, "approved", 300, 300, "2026-09-20"))
        r1, r2_ = payroll.compute_run("2026-09-20", "t"), payroll.compute_run("2026-10-20", "t")
        payroll.approve_run(r1, "t")
        payroll.approve_run(r2_, "t")
        paid = db.q1("SELECT SUM(amount) s FROM advance_deductions WHERE advance_id=?", (aid,))["s"]
        self.assertEqual(paid, 300)
        payroll.reopen_run(r2_, "t")
        payroll.reopen_run(r1, "t")

    def test_punch_pairing(self):
        e = mk_emp("5006", "506")
        adms.ingest_punches([{"pin": "506", "ts": "2026-11-16 16:05:00"}], "import")             # Mon: lone out punch
        adms.ingest_punches([{"pin": "506", "ts": "2026-11-17 08:29:10"}, {"pin": "506", "ts": "2026-11-17 08:31:05"}], "import")  # double tap
        adms.ingest_punches([{"pin": "506", "ts": f"2026-11-20 {t}"} for t in ("10:00:00", "12:00:00", "18:00:00", "20:00:00")], "import")  # Fri rest day
        r = day_for(e["id"], "2026-11-16")
        self.assertEqual((r["late"], r["status"], r["out"] is not None), (0, "missing_punch", True))
        r = day_for(e["id"], "2026-11-17")
        self.assertEqual((r["early"], r["status"]), (0, "missing_punch"))
        r = day_for(e["id"], "2026-11-20")
        self.assertEqual((r["status"], r["ot"]), ("off_worked", 240))

    def test_blocking_device_keeps_history(self):
        e = mk_emp("5007", "507")
        db.x("INSERT INTO devices(sn, name, status) VALUES ('BLK1','x','approved')")
        adms.ingest_punches([{"pin": "507", "ts": "2026-11-18 08:29:00"}, {"pin": "507", "ts": "2026-11-18 16:01:00"}], "adms", sn="BLK1")
        db.x("UPDATE devices SET status='blocked' WHERE sn='BLK1'")
        self.assertEqual(day_for(e["id"], "2026-11-18")["status"], "present")

    def test_salary_history_and_rounding(self):
        e = mk_emp("5008", "508", basic=3001)
        db.x("INSERT INTO salary_history(employee_id, effective_date, basic, housing, transport, other_allowance) VALUES (?,?,?,?,?,0)",
             (e["id"], "2026-12-01", 5000, 750, 250))
        ln = line_for(e["id"], "2026-11-20")
        self.assertEqual(ln["basic"], 3001)
        parts = ln["earned"] + ln["ot_pay"] + sum(a["amount"] for a in ln["additions"]) - ln["total_deductions"]
        self.assertAlmostEqual(parts, ln["net"], delta=0.001)

    def test_structural_overtime_weekly_cap(self):
        # Night shift (id 2): 16:00–01:00 (Thu/Fri to 02:00) with a 30-minute break, six nights a week.
        e = mk_emp("5009", "509", week={k: 2 for k in ("0", "1", "2", "3", "4", "6")})
        rows = []
        for day in labor.daterange("2026-11-01", "2026-11-07"):
            if day.weekday() == 5:
                continue
            end = "02:00:00" if day.weekday() in (3, 4) else "01:00:00"
            nxt = (day + attendance.timedelta(days=1)).isoformat()
            rows += [{"pin": "509", "ts": f"{day} 15:58:00"}, {"pin": "509", "ts": f"{nxt} {end}"}]
        adms.ingest_punches(rows, "import")
        days = attendance.compute([db.q1("SELECT * FROM employees WHERE id=?", (e["id"],))], "2026-10-26", "2026-11-07")[e["id"]]
        total, weeks = attendance.weekly_excess(e, days, db.get_settings(), labor.d("2026-11-01"), labor.d("2026-11-07"))
        # 4 nights × 8.5h + 2 nights × 9.5h = 53h, minus 2 × 0.5h already paid as daily excess over 9h = 52h → 4h over 48
        self.assertEqual(total, 240)

    def test_leave_balance_stops_at_end_date(self):
        from malfa_hr import api_admin
        e = mk_emp("5010", "510", hire="2025-01-01", end_date="2025-12-31")
        self.assertAlmostEqual(api_admin.leave_balance(e, "2026-11-25")["accrued"], 21, delta=0.1)

    def test_eos_resignation_one_day_short_of_two_years(self):
        self.assertEqual(labor.eos_award(6000, "2023-03-02", "2025-02-28", "resignation")["award"], 0)
        self.assertGreater(labor.eos_award(6000, "2023-03-02", "2025-03-01", "resignation")["award"], 0)


class T4Security(Base):
    """Security regressions (reuses a fresh server; the admin password was changed by T2Flow)."""

    @classmethod
    def setUpClass(cls):
        cls.port, cls.adms_port = free_port(), free_port()
        cls.proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "run.py"), "--host", "127.0.0.1",
                                     "--port", str(cls.port), "--adms-port", str(cls.adms_port)], env=dict(os.environ),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{cls.port}/", timeout=0.5)
                break
            except Exception:
                time.sleep(0.1)
        cls.admin = Client(f"http://127.0.0.1:{cls.port}")
        st, d = cls.admin.call("POST", "/api/admin/login", {"username": "admin", "password": "NewPassword-456"})
        assert st == 200, d

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(5)

    def test_pin_lockout_cannot_be_bypassed_with_prefixes(self):
        e = mk_emp("6001", "601", phone="0551112233")
        db.x("UPDATE employees SET pin_hash=?, must_change_pin=0 WHERE id=?", (security.hash_secret("482915"), e["id"]))
        P = Client(f"http://127.0.0.1:{self.port}")
        codes = [P.call("POST", "/api/portal/login", {"login": f"{c}0551112233", "pin": "000000"})[0] for c in "abcdefgh"]
        self.assertIn(429, codes)
        st, _ = P.call("POST", "/api/portal/login", {"login": "z0551112233", "pin": "482915"})
        self.assertEqual(st, 429)   # still locked even with the right PIN

    def test_adms_negative_length_and_chunked(self):
        s = socket.create_connection(("127.0.0.1", self.adms_port))
        s.sendall(b"POST /iclock/cdata?SN=X1&table=ATTLOG HTTP/1.1\r\nHost: x\r\nContent-Length: -1\r\n\r\n")
        self.assertIn(b"413", s.recv(200))
        s.close()
        db.x("INSERT OR IGNORE INTO devices(sn, name, status) VALUES ('CHUNK1','c','approved')")
        body = b"7\t2026-11-24 08:30:00\t0\t1\n"
        req = (b"POST /iclock/cdata?SN=CHUNK1&table=ATTLOG&Stamp=5 HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n"
               + hex(len(body))[2:].encode() + b"\r\n" + body + b"\r\n0\r\n\r\n")
        s = socket.create_connection(("127.0.0.1", self.adms_port))
        s.sendall(req)
        s.settimeout(3)
        data = b""
        while b"OK: " not in data:   # the status line also says OK, so wait for the body
            chunk = s.recv(400)
            if not chunk:
                break
            data += chunk
        self.assertIn(b"OK: 1", data)
        s.close()

    def test_device_command_injection_blocked(self):
        e = mk_emp("6002", "602", name_en="J\nC:999:CLEAR DATA")
        with self.assertRaises(ValueError):
            adms.queue_command("CHUNK1", "nope", e)
        cid = adms.queue_command("CHUNK1", "push_user", e)
        cmd = db.q1("SELECT command FROM device_commands WHERE id=?", (cid,))["command"]
        self.assertNotIn("\n", cmd)
        self.assertNotIn("CLEAR", cmd.replace("JC999CLEAR DATA", ""))

    def test_supervisor_cannot_see_pay(self):
        db.x("INSERT INTO admins(username, name, pass_hash, role, must_change) VALUES (?,?,?,?,0)",
             ("sup1", "مشرف", security.hash_secret("Supervisor-123"), "supervisor"))
        S = Client(f"http://127.0.0.1:{self.port}")
        self.assertEqual(S.call("POST", "/api/admin/login", {"username": "sup1", "password": "Supervisor-123"})[0], 200)
        self.assertEqual(S.call("GET", "/api/admin/payroll")[0], 403)
        st, d = S.call("GET", "/api/admin/employees")
        self.assertEqual(st, 200)
        self.assertNotIn("basic", d["employees"][0])
        self.assertEqual(S.call("GET", "/api/admin/roster")[0], 200)


class T5Wsgi(unittest.TestCase):
    """The WSGI entry point (used on PythonAnywhere) serves the same app as the built-in server."""

    def test_wsgi_roundtrip(self):
        import io
        from malfa_hr import wsgi

        def call(method, path, body=b"", headers=None, scheme="https"):
            env = {"REQUEST_METHOD": method, "PATH_INFO": path.split("?")[0], "QUERY_STRING": path.partition("?")[2],
                   "wsgi.input": io.BytesIO(body), "CONTENT_LENGTH": str(len(body)), "REMOTE_ADDR": "10.0.0.5",
                   "wsgi.url_scheme": scheme, "CONTENT_TYPE": "application/json", "HTTP_HOST": "malfa.example.com"}
            for k, v in (headers or {}).items():
                env["HTTP_" + k.upper().replace("-", "_")] = v
            out = {}

            def start(status, hdrs):
                out["status"], out["headers"] = status, hdrs
            data = b"".join(wsgi.application(env, start))
            return out["status"], dict(out["headers"]), data

        st, h, _ = call("GET", "/static/admin/app.js")
        self.assertTrue(st.startswith("200"))
        self.assertIn("javascript", h["Content-Type"])
        self.assertIn("Strict-Transport-Security", h)
        st, _, _ = call("POST", "/api/admin/login", b'{"username":"x","password":"y"}')
        self.assertTrue(st.startswith("403"))   # no CSRF header
        st, _, data = call("GET", "/api/admin/dashboard")
        self.assertTrue(st.startswith("401"))
        # Plain http: pages go to https; the device endpoint and the API are left alone.
        st, h, _ = call("GET", "/", scheme="http")
        self.assertTrue(st.startswith("302"))
        self.assertEqual(h["Location"], "https://malfa.example.com/")
        st, _, _ = call("GET", "/", scheme="https")
        self.assertTrue(st.startswith("200"))
        st, _, _ = call("GET", "/iclock/cdata?SN=WSGI1", scheme="http")
        self.assertTrue(st.startswith("200"))


class T6MobilePunch(Base):
    """Punching from the phone: off by default, only inside the circle around the café, merged with device punches."""
    CAFE = (24.737500, 46.575000)
    setUpClass = classmethod(T4Security.setUpClass.__func__)
    tearDownClass = classmethod(T4Security.tearDownClass.__func__)

    def portal(self, emp_no, pin):
        c = Client(f"http://127.0.0.1:{self.port}")
        st, d = c.call("POST", "/api/portal/login", {"login": emp_no, "pin": pin})
        self.assertEqual(st, 200, d)
        st, d = c.call("POST", "/api/portal/pin", {"current": pin, "new": "246813"})
        self.assertEqual(st, 200, d)
        return c

    def test_mobile_punch(self):
        st, e = self.admin.call("POST", "/api/admin/employees", {
            "emp_no": "7701", "name_ar": "موظف جوال", "hire_date": "2026-01-01", "contract_end": "2028-12-31", "basic": 3000,
            "default_week": {"0": 1, "1": 1, "2": 1, "3": 1, "5": 1, "6": 1}})
        self.assertEqual(st, 200, e)
        c = self.portal("7701", e["pin"])
        here = {"lat": self.CAFE[0] + 0.0003, "lng": self.CAFE[1], "accuracy": 15}   # about 33 m from the café
        st, d = c.call("GET", "/api/portal/home")
        self.assertFalse(d["mobile_punch"]["enabled"])
        st, d = c.call("POST", "/api/portal/punch", here)
        self.assertEqual(st, 403, d)
        # Cannot switch it on without a location.
        st, d = self.admin.call("PUT", "/api/admin/settings", {"mobile_punch": True, "mobile_punch_lat": "", "mobile_punch_lng": ""})
        self.assertEqual(st, 400, d)
        st, d = self.admin.call("PUT", "/api/admin/settings", {"mobile_punch": True, "mobile_punch_lat": str(self.CAFE[0]),
                                                                "mobile_punch_lng": str(self.CAFE[1]), "mobile_punch_radius": "100"})
        self.assertEqual(st, 200, d)
        st, d = c.call("GET", "/api/portal/home")
        self.assertEqual(d["mobile_punch"], {"enabled": True, "next": "in", "state": "before", "radius": 100, "last": None})
        # 1.1 km away: refused, and the attempt is logged.
        st, d = c.call("POST", "/api/portal/punch", {"lat": self.CAFE[0] + 0.01, "lng": self.CAFE[1], "accuracy": 10})
        self.assertEqual(st, 400, d)
        self.assertIn("1112", d["error"])
        self.assertTrue(db.q1("SELECT id FROM audit_log WHERE action='portal.punch_refused'"))
        # Too vague a reading.
        st, d = c.call("POST", "/api/portal/punch", dict(here, accuracy=900))
        self.assertEqual(st, 400, d)
        st, d = c.call("POST", "/api/portal/punch", here)
        self.assertEqual(st, 200, d)
        self.assertEqual((d["kind"], d["ts"]), ("in", "2026-11-25 12:00:00"))
        row = db.q1("SELECT * FROM punches WHERE pin=?", (f"app-{e['id']}",))
        self.assertEqual(row["source"], "mobile")
        st, d = c.call("POST", "/api/portal/punch", here)
        self.assertEqual(st, 429, d)    # one a minute
        # A second tap before the shift ends is asked about, not recorded; confirmed, it is the punch-out.
        db.x("UPDATE punches SET ts='2026-11-25 08:30:00' WHERE pin=?", (f"app-{e['id']}",))
        st, d = c.call("POST", "/api/portal/punch", here)
        self.assertEqual((st, d.get("needs_confirm"), d.get("shift_end")), (200, True, "2026-11-25 16:00:00"))
        self.assertEqual(db.q1("SELECT COUNT(*) n FROM punches WHERE pin=?", (f"app-{e['id']}",))["n"], 1)
        st, d = c.call("POST", "/api/portal/punch", dict(here, confirm=True))
        self.assertEqual((d["ok"], d["kind"]), (True, "out"))
        db.x("DELETE FROM punches WHERE pin=? AND ts LIKE '%12:00:00'", (f"app-{e['id']}",))
        db.x("UPDATE punches SET ts='2026-11-25 12:00:00' WHERE pin=?", (f"app-{e['id']}",))
        st, d = c.call("GET", "/api/portal/home")
        self.assertEqual(d["mobile_punch"]["next"], "out")
        self.assertEqual(d["today"]["punches"], ["2026-11-25 12:00:00"])
        self.assertEqual(d["today"]["sources"], ["mobile"])
        # The dashboard sees it, and a later device number does not lose it; device punches merge in.
        self.admin.call("PUT", f"/api/admin/employees/{e['id']}", {"device_pin": "771"})
        db.x("INSERT INTO punches(pin, ts, source, created_at) VALUES ('771', '2026-11-24 08:31:00', 'adms', '2026-11-24 08:31:00')")
        db.x("INSERT INTO punches(pin, ts, source, note, created_at) VALUES (?, '2026-11-24 16:02:00', 'mobile', 'x', '2026-11-24 16:02:00')",
             (f"app-{e['id']}",))
        st, d = self.admin.call("GET", f"/api/admin/attendance?start=2026-11-24&end=2026-11-25&employee_id={e['id']}")
        days = {x["date"]: x for x in d["employees"][0]["days"]}
        self.assertEqual(days["2026-11-24"]["punches"], ["2026-11-24 08:31:00", "2026-11-24 16:02:00"])
        self.assertEqual(days["2026-11-24"]["sources"], ["adms", "mobile"])
        self.assertEqual(days["2026-11-24"]["status"], "present")
        self.assertEqual(days["2026-11-25"]["sources"], ["mobile"])
        # The admin can delete a phone punch like any other.
        st, d = self.admin.call("POST", "/api/admin/punches/delete", {"employee_id": e["id"], "ts": "2026-11-24 16:02:00", "note": "test"})
        self.assertEqual(st, 200, d)
        # Not listed as an unknown device number.
        from malfa_hr import api_admin
        self.assertFalse([u for u in api_admin.unmapped_pins(30) if u["pin"].startswith("app-")])
        # Switched off for this employee only.
        self.admin.call("PUT", f"/api/admin/employees/{e['id']}", {"mobile_punch": False})
        st, d = c.call("POST", "/api/portal/punch", here)
        self.assertEqual(st, 403, d)
        self.admin.call("PUT", f"/api/admin/employees/{e['id']}", {"mobile_punch": True})
        # Switched off for everyone.
        self.admin.call("PUT", "/api/admin/settings", {"mobile_punch": False})
        st, d = c.call("GET", "/api/portal/home")
        self.assertFalse(d["mobile_punch"]["enabled"])

    def test_https_redirect_for_pages(self):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}/", headers={"X-Forwarded-Proto": "http", "Host": "malfa.example.com"})

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        op = urllib.request.build_opener(NoRedirect)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            op.open(r)
        self.assertEqual(cm.exception.code, 302)
        self.assertEqual(cm.exception.headers["Location"], "https://malfa.example.com/")
        # No header, or https: served as usual. Device traffic is never redirected.
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("geolocation=(self)", resp.headers["Permissions-Policy"])   # the punch button needs it
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}/admin", headers={"X-Forwarded-Proto": "https"})
        with urllib.request.urlopen(r) as resp:
            self.assertEqual(resp.status, 200)


class T7Exempt(Base):
    """A manager outside fingerprint attendance: no schedule needed, never absent, no punch button."""
    setUpClass = classmethod(T4Security.setUpClass.__func__)
    tearDownClass = classmethod(T4Security.tearDownClass.__func__)

    def test_exempt_manager(self):
        st, e = self.admin.call("POST", "/api/admin/employees", {
            "emp_no": "7801", "name_ar": "مدير", "hire_date": "2026-01-01", "contract_end": "2028-12-31", "basic": 5000, "attendance_exempt": True})
        self.assertEqual(st, 200, e)     # no weekly schedule required
        st, d = self.admin.call("GET", f"/api/admin/attendance?start=2026-11-20&end=2026-11-24&employee_id={e['id']}")
        days = d["employees"][0]["days"]
        self.assertTrue(all(x["status"] == "exempt" and not x["flags"] for x in days if x["date"] >= "2026-11-20"), days)
        self.assertEqual(d["employees"][0]["summary"]["absent"], 0)
        self.assertEqual(d["employees"][0]["summary"]["unscheduled"], 0)
        emp = db.q1("SELECT * FROM employees WHERE id=?", (e["id"],))
        self.assertFalse(attendance.mobile_allowed(emp, dict(db.get_settings(), mobile_punch=True)))
        # Turning it off brings the schedule back into play.
        st, _ = self.admin.call("PUT", f"/api/admin/employees/{e['id']}", {"attendance_exempt": False})
        self.assertEqual(st, 200)
        st, d = self.admin.call("GET", f"/api/admin/attendance?start=2026-11-24&end=2026-11-24&employee_id={e['id']}")
        self.assertEqual(d["employees"][0]["days"][0]["status"], "unscheduled")


class T8FlexibleRest(Base):
    """One rest day a week that can move: rest day worked + a work day missed in the same week is a swap."""
    setUpClass = classmethod(T4Security.setUpClass.__func__)
    tearDownClass = classmethod(T4Security.tearDownClass.__func__)

    def emp(self, no, pin):
        st, e = self.admin.call("POST", "/api/admin/employees", {
            "emp_no": no, "name_ar": "تبديل " + no, "hire_date": "2026-01-01", "contract_end": "2028-12-31", "basic": 3000, "device_pin": pin,
            "default_week": {"0": 1, "1": 1, "2": 1, "3": 1, "4": 1, "5": 1}})      # Sunday off
        self.assertEqual(st, 200, e)
        return e["id"]

    def punch_days(self, pin, days):
        sh = attendance.load_shifts()[1]
        for d in days:
            st, en = attendance.shift_window(sh, labor.d(d))
            for t in (st, en):
                db.x("INSERT OR IGNORE INTO punches(pin, ts, source, created_at) VALUES (?,?,?,?)",
                     (pin, t.strftime(attendance.FMT), "import", "2026-12-01 00:00:00"))

    def week(self, eid, start="2026-11-22", end="2026-11-28"):
        res = attendance.compute([db.q1("SELECT * FROM employees WHERE id=?", (eid,))], start, end,
                                 now=attendance.datetime(2026, 12, 10))
        return {r["date"]: r for r in res[eid]}

    def test_swap_and_full_week(self):
        db.set_setting("tracking_start", "2026-11-01")
        db.set_setting("flexible_rest_day", True)
        wk = ["2026-11-%02d" % d for d in range(22, 29)]          # Sun 22 .. Sat 28
        a = self.emp("8801", "881")
        self.punch_days("881", [d for d in wk if d != "2026-11-25"])  # worked Sunday, rested Wednesday
        r = self.week(a)
        self.assertEqual(r["2026-11-22"]["status"], "present")
        self.assertIn("swap", r["2026-11-22"]["flags"])
        self.assertEqual(r["2026-11-22"]["ot"], 0)
        self.assertEqual(r["2026-11-25"]["status"], "off")
        self.assertEqual(attendance.summarize(list(r.values()))["absent"], 0)
        # Asking for part of the week still settles the whole week.
        self.assertEqual(self.week(a, "2026-11-22", "2026-11-23")["2026-11-22"]["status"], "present")
        b = self.emp("8802", "882")
        self.punch_days("882", wk)                                   # all seven days
        r = self.week(b)
        self.assertEqual(r["2026-11-22"]["status"], "off_worked")
        self.assertGreater(r["2026-11-22"]["ot"], 0)
        c = self.emp("8803", "883")
        self.punch_days("883", [d for d in wk if d not in ("2026-11-24", "2026-11-26")])   # Sunday worked, two days missed
        sm = attendance.summarize(list(self.week(c).values()))
        self.assertEqual(sm["absent"], 1)
        self.assertEqual(sm["off_worked"], 0)
        # Switched off: back to rest-day overtime plus an absence.
        db.set_setting("flexible_rest_day", False)
        r = self.week(a)
        self.assertEqual((r["2026-11-22"]["status"], r["2026-11-25"]["status"]), ("off_worked", "absent"))


class T9StaySignedIn(Base):
    """Employees sign in once: the session moves forward while it is used; a PIN reset still ends it."""
    setUpClass = classmethod(T4Security.setUpClass.__func__)
    tearDownClass = classmethod(T4Security.tearDownClass.__func__)

    def test_sliding_session(self):
        st, e = self.admin.call("POST", "/api/admin/employees", {
            "emp_no": "7901", "name_ar": "دائم", "hire_date": "2026-01-01", "contract_end": "2028-12-31", "basic": 3000, "default_week": {"0": 1}})
        c = Client(f"http://127.0.0.1:{self.port}")
        st, d = c.call("POST", "/api/portal/login", {"login": "7901", "pin": e["pin"]})
        self.assertEqual(st, 200, d)
        c.call("POST", "/api/portal/pin", {"current": e["pin"], "new": "135791"})
        row = db.q1("SELECT * FROM sessions WHERE kind='employee' AND user_id=? ORDER BY rowid DESC", (e["id"],))
        self.assertGreater(row["expires_at"], "2027-11-01")        # about a year from MALFA_NOW (2026-11-25)
        db.x("UPDATE sessions SET expires_at='2026-12-01 00:00:00' WHERE token_hash=?", (row["token_hash"],))
        st, d = c.call("GET", "/api/portal/home")
        self.assertEqual(st, 200, d)
        self.assertGreater(db.q1("SELECT expires_at FROM sessions WHERE token_hash=?", (row["token_hash"],))["expires_at"], "2027-11-01")
        # Reset PIN from the dashboard: signed out everywhere.
        pin = self.admin.call("POST", f"/api/admin/employees/{e['id']}/reset-pin", {})[1]["pin"]
        st, d = c.call("GET", "/api/portal/home")
        self.assertEqual(st, 401)
        # The list of sign-ins knows he has not used the new PIN yet, and never carries the PIN itself.
        row = lambda: next(x for x in self.admin.call("GET", "/api/admin/employees")[1]["employees"] if x["id"] == e["id"])
        self.assertEqual((row()["must_change_pin"], bool(row()["pin_issued_at"]), "pin_hash" in row()), (1, True, False))
        self.assertEqual(c.call("POST", "/api/portal/login", {"login": "7901", "pin": pin})[0], 200)
        c.call("POST", "/api/portal/pin", {"current": pin, "new": "246813"})
        self.assertEqual(row()["must_change_pin"], 0)


class TAPayrollEdits(Base):
    """The system works out the pay; the owner may change any figure, and both numbers are kept."""
    setUpClass = classmethod(T4Security.setUpClass.__func__)
    tearDownClass = classmethod(T4Security.tearDownClass.__func__)
    CE = "2026-08-20"

    def put(self, eid, **body):
        return self.admin.call("PUT", f"/api/admin/payroll/runs/{self.rid}/lines/{eid}", body)

    def adds_up(self, l):
        """Every payslip adds up to the halala, whatever was edited."""
        plus = l["earned"] + l["ot_pay"] + sum(a["amount"] for a in l["additions"])
        self.assertAlmostEqual(plus - l["total_deductions"], l["net"], places=2)

    def test_edit_flow(self):
        db.set_setting("tracking_start", "2026-01-01")
        a = mk_emp("7950", "7950")   # gross 4000, daily 133.33
        c = mk_emp("7951", "7951")
        # one 6-hour rest day worked, everything else on time except one absence
        punches = []
        for day in labor.daterange("2026-07-21", self.CE):
            if day.isoformat() == "2026-08-03":
                continue
            for pin in ("7950", "7951"):
                if day.weekday() == 4:
                    if day.isoformat() == "2026-07-24" and pin == "7950":
                        punches += [{"pin": pin, "ts": f"{day} 10:00:00"}, {"pin": pin, "ts": f"{day} 16:00:00"}]
                    continue
                punches += [{"pin": pin, "ts": f"{day} 08:29:00"}, {"pin": pin, "ts": f"{day} 16:01:00"}]
        adms.ingest_punches(punches, "import", actor="test")
        st, r = self.admin.call("POST", "/api/admin/payroll/compute", {"cycle_end": self.CE})
        self.assertEqual(st, 200, r)
        self.__class__.rid = r["id"]
        get = lambda eid: next(x for x in self.admin.call("GET", f"/api/admin/payroll/runs/{self.rid}")[1]["lines"] if x["employee_id"] == eid)
        l0 = get(a["id"])
        self.assertEqual((l0["absent_days"], l0["ot_minutes"], l0["edits"]), (1, 360, []))
        self.assertEqual(l0["system_net"], l0["net"])

        # a bonus and a changed figure in one save
        st, r = self.put(a["id"], overrides={"absent": {"qty": 0}}, note="كان في مهمة",
                         items=[{"kind": "addition", "category": "bonus", "amount": 500, "note": "موظف الشهر"}])
        self.assertEqual(st, 200, r)
        l = get(a["id"])
        self.assertEqual((l["absent_days"], l["absent_deduction"]), (0, 0))
        self.assertAlmostEqual(l["net"], l0["net"] + l0["absent_deduction"] + 500, places=2)
        self.assertEqual((l["system_net"], l["edits"][0]["system"], l["edits"][0]["note"]), (l0["net"], l0["absent_deduction"], "كان في مهمة"))
        self.adds_up(l)

        # recomputing, and new attendance, keep the owner's figures
        self.admin.call("POST", "/api/admin/payroll/compute", {"cycle_end": self.CE})
        self.assertEqual(get(a["id"])["net"], l["net"])

        # overtime by hours follows the employee's rate; less than owed is allowed but flagged
        self.put(a["id"], overrides={"ot": {"qty": 2}})
        l = get(a["id"])
        self.assertEqual(l["ot_minutes"], 120)
        self.assertAlmostEqual(l["ot_pay"], round(2 * l["ot_rate"], 2), delta=0.01)
        self.assertTrue(any("107" in w for w in l["warnings"]))
        self.assertEqual([x["note"] for x in l["additions"]], ["موظف الشهر"])   # not mentioned: untouched
        self.put(a["id"], overrides={"ot": {"amount": 700}, "late": {"amount": 40.5}})
        l = get(a["id"])
        self.assertEqual((l["ot_pay"], l["late_deduction"], sorted(l["by_amount"])), (700, 40.5, ["late", "ot"]))
        self.adds_up(l)

        # a fixed net becomes a settlement line, both ways
        for target in (5000, 3000.25):
            self.put(a["id"], overrides={"net": {"amount": target}})
            l = get(a["id"])
            self.assertEqual(l["net"], target)
            self.adds_up(l)
        self.assertEqual(l["deductions"][-1]["category"], "net")

        # back to the system's figures
        st, r = self.put(a["id"], overrides={"ot": None, "late": None, "net": None, "absent": None}, items=[])
        l = get(a["id"])
        self.assertEqual((l["net"], l["edits"], l["additions"]), (l0["net"], [], []))

        # partial cycle by days
        self.put(a["id"], overrides={"earned": {"qty": 15}})
        l = get(a["id"])
        self.assertAlmostEqual(l["earned"], 4000 / 30 * 15, delta=0.01)      # 15 days worked of 31: 15 daily wages
        self.assertEqual(l["employed_days"], 15)
        self.put(a["id"], overrides={"earned": None})

        # advances: never more than what is owed, and approval records the owner's figure
        st, r = self.put(a["id"], overrides={"advance": {"amount": 100}})
        self.assertEqual(st, 400)
        aid = db.x("INSERT INTO advances(employee_id, amount, months, employee_consent, status, approved_amount, monthly_installment, start_cycle, created_at) "
                   "VALUES (?,?,?,?,?,?,?,?,?)", (a["id"], 900, 3, 1, "approved", 900, 300, self.CE, db.now_s()))
        self.admin.call("POST", "/api/admin/payroll/compute", {"cycle_end": self.CE})
        self.assertEqual(get(a["id"])["advance_deduction"], 300)
        self.assertEqual(self.put(a["id"], overrides={"advance": {"amount": 901}})[0], 400)
        self.assertEqual(self.put(a["id"], overrides={"advance": {"amount": 450}})[0], 200)
        l = get(a["id"])
        self.assertEqual((l["advance_deduction"], l["advances"][0]["balance_after"]), (450, 450))
        self.adds_up(l)

        # everyone at once
        st, r = self.admin.call("POST", "/api/admin/pay-adjustments", {"cycle_end": self.CE, "employee_id": "all", "kind": "addition",
                                                                      "category": "bonus", "amount": 200, "note": "عيدية"})
        n_lines = len(self.admin.call("GET", f"/api/admin/payroll/runs/{self.rid}")[1]["lines"])
        self.assertEqual((st, r["count"]), (200, n_lines))
        self.admin.call("POST", "/api/admin/payroll/compute", {"cycle_end": self.CE})
        self.assertEqual([x["note"] for x in get(c["id"])["additions"]], ["عيدية"])

        # bad input is refused and changes nothing
        net = get(a["id"])["net"]
        for bad in ({"overrides": {"ot": {"amount": -5}}}, {"overrides": {"basic": {"amount": 5}}}, {"overrides": {"ot": {"amount": "nan"}}},
                    {"overrides": {"absent": {"qty": 99}}}, {"items": [{"kind": "deduction", "category": "penalty", "amount": 50, "note": "تأخير"}]},
                    {"items": [{"kind": "addition", "amount": 0, "note": "صفر"}]}, {"items": [{"id": 999999, "kind": "addition", "amount": 5, "note": "x"}]}):
            st, r = self.put(a["id"], **bad)
            self.assertEqual(st, 400, (bad, r))
        self.assertEqual(get(a["id"])["net"], net)

        # both files open, carry the same net, and Excel's formulas agree with the system
        from xml.dom import minidom
        for ext, main in (("xlsx", "xl/workbook.xml"), ("docx", "word/document.xml")):
            with self.admin.op.open(f"http://127.0.0.1:{self.port}/api/admin/payroll/runs/{self.rid}/export.{ext}") as res:
                data = res.read()
                self.assertIn("attachment", res.headers["Content-Disposition"])
            z = zipfile.ZipFile(io.BytesIO(data))
            self.assertIn(main, z.namelist())
            for name in z.namelist():
                if name.endswith((".xml", ".rels")):
                    minidom.parseString(z.read(name))
            if ext == "docx":
                self.assertIn(f"{get(a['id'])['net']:,.2f}", z.read("word/document.xml").decode())

        # approved: the installment is the owner's figure, and the run is locked until reopened
        self.assertEqual(self.admin.call("POST", f"/api/admin/payroll/runs/{self.rid}/approve")[0], 200)
        self.assertEqual(payroll.advance_balance(db.q1("SELECT * FROM advances WHERE id=?", (aid,))), 450)
        self.assertEqual(self.put(a["id"], overrides={"late": {"amount": 1}})[0], 400)
        self.admin.call("POST", f"/api/admin/payroll/runs/{self.rid}/publish")
        # the employee sees the final figures, not the trail behind them
        pin = self.admin.call("POST", f"/api/admin/employees/{a['id']}/reset-pin", {})[1]["pin"]
        e = Client(f"http://127.0.0.1:{self.port}")
        e.call("POST", "/api/portal/login", {"login": "7950", "pin": pin})
        e.call("POST", "/api/portal/pin", {"current": pin, "new": "135791"})
        st, d = e.call("GET", f"/api/portal/payslips/{self.rid}")
        self.assertEqual((st, d["line"]["net"]), (200, net))
        for k in ("edits", "system_net", "warnings"):
            self.assertNotIn(k, d["line"])


class TBApprovals(Base):
    """One prepares the payroll, another approves it; any manager decides the other requests."""
    setUpClass = classmethod(T4Security.setUpClass.__func__)
    tearDownClass = classmethod(T4Security.tearDownClass.__func__)
    CE = "2026-07-20"

    def test_two_steps(self):
        db.set_setting("tracking_start", "2026-01-01")
        O = self.admin
        base = f"http://127.0.0.1:{self.port}"
        # the second user signs in with a password the owner issued from the dashboard
        st, d = O.call("POST", "/api/admin/admins", {"username": "ops.lead", "name": "مدير التشغيل", "role": "admin"})
        self.assertEqual(st, 200, d)
        m_id = db.q1("SELECT id FROM admins WHERE username='ops.lead'")["id"]
        st, d = O.call("POST", f"/api/admin/admins/{m_id}/reset-password")
        M = Client(base)
        self.assertEqual(M.call("POST", "/api/admin/login", {"username": "ops.lead", "password": d["password"]})[0], 200)
        self.assertEqual(M.call("POST", "/api/admin/password", {"current": d["password"], "new": "New-Pass-12345"})[0], 200)
        self.assertEqual(M.call("POST", f"/api/admin/admins/{m_id}/reset-password")[0], 403)
        self.assertEqual(M.call("PUT", "/api/admin/settings", {"payroll_approver": 0})[0], 403)

        e = mk_emp("7960", "7960")
        punches = []
        for day in labor.daterange("2026-06-21", self.CE):
            if day.weekday() != 4:
                punches += [{"pin": "7960", "ts": f"{day} 08:29:00"}, {"pin": "7960", "ts": f"{day} 16:01:00"}]
        adms.ingest_punches(punches, "import", actor="test")
        rid = O.call("POST", "/api/admin/payroll/compute", {"cycle_end": self.CE})[1]["id"]
        act = lambda c, a, **b: c.call("POST", f"/api/admin/payroll/runs/{rid}/{a}", b)
        run = lambda c=O: c.call("GET", f"/api/admin/payroll/runs/{rid}")[1]

        self.assertEqual(act(O, "submit")[0], 400)                      # nobody chosen yet
        self.assertEqual(O.call("PUT", "/api/admin/settings", {"payroll_approver": 99999})[0], 400)
        self.assertEqual(O.call("PUT", "/api/admin/settings", {"payroll_approver": m_id})[0], 200)
        self.assertEqual(O.call("POST", f"/api/admin/admins/{m_id}/toggle")[0], 400)   # the approver cannot be switched off
        self.assertEqual(act(O, "approve")[0], 400)                     # not his to approve
        self.assertEqual(act(M, "approve")[0], 400)                     # not submitted yet
        self.assertEqual(act(M, "submit")[0], 400)                      # the approver does not submit
        self.assertEqual(M.call("GET", "/api/admin/dashboard")[1]["pending"]["payroll"], [])

        self.assertEqual(act(O, "submit")[0], 200)
        r = run(M)
        self.assertEqual((r["status"], r["approver"]["me"], run()["approver"]["me"], r["changed"]), ("submitted", True, False, []))
        self.assertEqual(M.call("GET", "/api/admin/dashboard")[1]["pending"]["payroll"], [{"id": rid, "kind": "approve"}])
        # locked for both while it waits
        for c in (O, M):
            self.assertEqual(c.call("PUT", f"/api/admin/payroll/runs/{rid}/lines/{e['id']}", {"overrides": {"late": {"amount": 5}}})[0], 400)
        self.assertEqual(O.call("POST", "/api/admin/pay-adjustments", {"cycle_end": self.CE, "employee_id": e["id"], "kind": "addition", "amount": 5, "note": "x"})[0], 400)

        # returned with a note, fixed, submitted again
        self.assertEqual(act(M, "return")[0], 400)
        self.assertEqual(act(M, "return", note="أضف مكافأة موظف الشهر")[0], 200)
        self.assertEqual((run()["status"], run()["return_note"], run()["returned_by_name"]), ("draft", "أضف مكافأة موظف الشهر", "مدير التشغيل"))
        self.assertEqual(O.call("GET", "/api/admin/dashboard")[1]["pending"]["payroll"], [{"id": rid, "kind": "returned"}])
        O.call("PUT", f"/api/admin/payroll/runs/{rid}/lines/{e['id']}", {"items": [{"kind": "addition", "amount": 300, "note": "موظف الشهر"}]})
        self.assertEqual(act(O, "submit")[0], 200)
        self.assertIsNone(run()["return_note"])
        # taken back by whoever prepared it, no note needed
        self.assertEqual(act(O, "return")[0], 200)
        self.assertEqual(act(O, "submit")[0], 200)

        # attendance changed while it waited: never approved on figures he did not see
        seen = run(M)["computed_at"]
        db.x("UPDATE punches SET deleted=1 WHERE pin='7960' AND ts LIKE '2026-07-08%'")
        self.assertEqual(run(M)["changed"], [e["name_ar"]])
        st, d = act(M, "approve", seen=seen)
        self.assertEqual(st, 400)
        self.assertIn(e["name_ar"], d["error"])
        self.assertEqual(run()["status"], "submitted")
        self.assertEqual(M.call("POST", "/api/admin/payroll/compute", {"cycle_end": self.CE})[0], 200)
        self.assertEqual(act(M, "approve", seen="2020-01-01 00:00:00")[0], 400)
        r = run(M)
        self.assertEqual((r["changed"], r["status"]), ([], "submitted"))
        self.assertEqual(act(M, "approve", seen=r["computed_at"])[0], 200)
        r = run()
        self.assertEqual((r["status"], r["submitted_by_name"] != "", r["approved_by_name"]), ("approved", True, "مدير التشغيل"))
        with O.op.open(f"{base}/api/admin/payroll/runs/{rid}/export.docx") as res:
            self.assertIn("وافق عليه: مدير التشغيل", zipfile.ZipFile(io.BytesIO(res.read())).read("word/document.xml").decode())

        # a correction after approval goes to the next payroll; reopening takes it back into this one, never both
        db.x("UPDATE punches SET deleted=0 WHERE pin='7960' AND ts LIKE '2026-07-08%'")
        payroll.retro_check(e["id"], "2026-07-08", "t")
        self.assertEqual(db.q1("SELECT COUNT(*) n FROM pay_adjustments WHERE employee_id=? AND retro_for=?", (e["id"], self.CE))["n"], 1)
        self.assertEqual(act(O, "reopen")[0], 200)
        self.assertEqual(db.q1("SELECT COUNT(*) n FROM pay_adjustments WHERE employee_id=? AND retro_for=?", (e["id"], self.CE))["n"], 0)
        self.assertEqual((run()["status"], run()["submitted_at"]), ("draft", None))
        self.assertEqual(act(M, "approve")[0], 400)                     # needs to go through both steps again

        # leave requests: any manager decides, and his name shows
        lid = db.x("INSERT INTO leave_requests(employee_id, leave_type, start_date, end_date, days, status, created_at) VALUES (?,?,?,?,?,?,?)",
                   (e["id"], "unpaid", "2026-12-01", "2026-12-02", 2, "pending", db.now_s()))
        self.assertEqual(M.call("POST", f"/api/admin/leaves/{lid}/decide", {"decision": "approved"})[0], 200)
        lv = next(x for x in O.call("GET", "/api/admin/leaves?status=all")[1]["leaves"] if x["id"] == lid)
        self.assertEqual(lv["decided_by_name"], "مدير التشغيل")

        # no approver: one step, as before
        O.call("PUT", "/api/admin/settings", {"payroll_approver": 0})
        O.call("POST", "/api/admin/payroll/compute", {"cycle_end": self.CE})
        self.assertEqual(act(O, "approve")[0], 200)


class TCOvertimeDays(Base):
    """The system counts overtime day by day; the owner may change, drop or add any day."""
    setUpClass = classmethod(T4Security.setUpClass.__func__)
    tearDownClass = classmethod(T4Security.tearDownClass.__func__)
    CE = "2026-06-20"

    def test_days(self):
        db.set_setting("tracking_start", "2026-01-01")
        db.set_setting("payroll_approver", None)
        O = self.admin
        e = mk_emp("7970", "7970")
        punches = []
        for day in labor.daterange("2026-05-21", self.CE):
            if day.weekday() != 4:
                punches += [{"pin": "7970", "ts": f"{day} 08:29:00"}, {"pin": "7970", "ts": f"{day} 16:01:00"}]
        for day, a, b in (("2026-05-22", "10:00:00", "16:00:00"), ("2026-06-05", "09:00:00", "13:00:00")):   # two rest days: 6 h and 4 h
            punches += [{"pin": "7970", "ts": f"{day} {a}"}, {"pin": "7970", "ts": f"{day} {b}"}]
        adms.ingest_punches(punches, "import", actor="test")
        rid = O.call("POST", "/api/admin/payroll/compute", {"cycle_end": self.CE})[1]["id"]
        get = lambda: next(x for x in O.call("GET", f"/api/admin/payroll/runs/{rid}")[1]["lines"] if x["employee_id"] == e["id"])
        put = lambda **b: O.call("PUT", f"/api/admin/payroll/runs/{rid}/lines/{e['id']}", b)
        l0 = get()
        self.assertEqual([(x["key"], x["system"], x["kind"]) for x in l0["ot_items"]], [("2026-05-22", 360, "rest_day"), ("2026-06-05", 240, "rest_day")])
        self.assertEqual((l0["ot_minutes"], l0["edits"]), (600, []))

        # less on one day, none on another, and a day the system did not count
        self.assertEqual(put(ot_items={"2026-05-22": 270, "2026-06-05": 0, "2026-06-10": 90}, note="اتفقنا")[0], 200)
        l = get()
        self.assertEqual((l["ot_minutes"], l["ot_system_minutes"]), (360, 600))
        self.assertAlmostEqual(l["ot_pay"], 6 * l["ot_rate"], delta=0.01)
        self.assertEqual((l["edits"][0]["by_day"], l["edits"][0]["system"], l["edits"][0]["note"]), (True, l0["ot_pay"], "اتفقنا"))
        self.assertEqual((l["system_net"], [x["minutes"] for x in l["ot_items"]]), (l0["net"], [270, 0, 90]))
        self.assertAlmostEqual(l["net"], l0["net"] - l0["ot_pay"] + l["ot_pay"], delta=0.01)
        # recomputing keeps them; the attendance page shows the same hours
        O.call("POST", "/api/admin/payroll/compute", {"cycle_end": self.CE})
        self.assertEqual(get()["ot_minutes"], 360)
        att = O.call("GET", f"/api/admin/attendance?start=2026-05-21&end={self.CE}&employee_id={e['id']}")[1]["employees"][0]
        self.assertEqual(att["summary"]["ot"], 360)
        # a total typed by hand wins over the days, and dropping it brings the days back
        put(overrides={"ot": {"qty": 8}})
        self.assertEqual(get()["ot_minutes"], 480)
        put(overrides={"ot": None})
        self.assertEqual(get()["ot_minutes"], 360)
        # one day back to the system, then everything
        put(ot_items={"2026-05-22": None})
        self.assertEqual(get()["ot_minutes"], 450)
        put(ot_reset=True)
        l = get()
        self.assertEqual((l["ot_minutes"], l["edits"], l["net"]), (600, [], l0["net"]))

        # from the attendance page
        st, d = O.call("PUT", "/api/admin/attendance/overtime", {"employee_id": e["id"], "date": "2026-06-05", "minutes": 120, "note": "ساعتين بس"})
        self.assertEqual((st, d["total_fixed"], d["retro"]), (200, False, None))
        O.call("POST", "/api/admin/payroll/compute", {"cycle_end": self.CE})
        self.assertEqual(get()["ot_minutes"], 480)
        # outside the cycle, or nonsense, is refused
        for bad in ({"2026-07-01": 60}, {"2026-06-05": -5}, {"2026-06-05": 5000}, {"x": 5}):
            self.assertEqual(put(ot_items=bad)[0], 400, bad)
        # after approval a day's change becomes a settlement in the next payroll
        self.assertEqual(O.call("POST", f"/api/admin/payroll/runs/{rid}/approve")[0], 200)
        st, d = O.call("PUT", "/api/admin/attendance/overtime", {"employee_id": e["id"], "date": "2026-06-05", "minutes": 180})
        self.assertAlmostEqual(d["retro"]["amount"], round(l0["ot_rate"], 2), delta=0.02)
        # the employee sees the approved hours without the notes behind them
        pin = O.call("POST", f"/api/admin/employees/{e['id']}/reset-pin", {})[1]["pin"]
        c = Client(f"http://127.0.0.1:{self.port}")
        c.call("POST", "/api/portal/login", {"login": "7970", "pin": pin})
        c.call("POST", "/api/portal/pin", {"current": pin, "new": "135791"})
        d = c.call("GET", f"/api/portal/attendance?cycle_end={self.CE}")[1]
        self.assertEqual(d["summary"]["ot"], 540)
        self.assertNotIn("ot_note", json.dumps(d))
        self.assertNotIn("ot_edited", json.dumps(d))


class TDPages(Base):
    """What a phone loads after an update, and requests with odd values."""
    setUpClass = classmethod(T4Security.setUpClass.__func__)
    tearDownClass = classmethod(T4Security.tearDownClass.__func__)

    def test_pages(self):
        base = f"http://127.0.0.1:{self.port}"
        for page in ("/", "/admin"):
            with urllib.request.urlopen(base + page) as r:
                html = r.read().decode()
                self.assertEqual(r.headers["Cache-Control"], "no-cache")
            links = re.findall(r'"(/static/[^"]+\.(?:js|css)(?:\?[^"]*)?)"', html)
            self.assertEqual(len(links), 5)
            for link in links:      # every file is asked for by version, so old and new files never mix
                self.assertRegex(link, r"\?v=[0-9a-f]+$")
                with urllib.request.urlopen(base + link) as r:
                    self.assertIn("immutable", r.headers["Cache-Control"])
        # Safari gives a flex child with a 0% basis no height inside a max-height sheet: the form would vanish on iPhone.
        with open(os.path.join(ROOT, "static", "shared", "ui.css"), encoding="utf-8") as fh:
            rule = re.search(r"\.dlg-body \{([^}]*)\}", fh.read()).group(1)
        self.assertIn("flex: 1 1 auto", rule)

    def test_odd_values(self):
        call = self.admin.call
        self.assertEqual(call("GET", "/api/admin/employees/abc")[0], 404)
        self.assertEqual(call("GET", "/api/admin/payroll/runs/1.5")[0], 404)
        for method, path, body in (("POST", "/api/admin/shifts", {"name": "x", "day_overrides": "x"}), ("POST", "/api/admin/import/punches", {"file": 5}),
                                   ("POST", "/api/admin/roster", {"employee_id": 1, "dates": True})):
            self.assertIn(call(method, path, body)[0], (400, 404), path)


class TFNotices(Base):
    """Notifications: the encryption against the RFC's own example, then who is told what, through a stand-in for Apple and Google."""
    tearDownClass = classmethod(T4Security.tearDownClass.__func__)

    @classmethod
    def setUpClass(cls):
        import http.server
        import threading
        cls.box, cls.answer = [], {}

        class Service(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                cls.box.append((self.path.split("/")[-1], dict(self.headers), body))
                self.send_response(cls.answer.get(self.path.split("/")[-1], 201))
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass
        cls.service = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Service)
        threading.Thread(target=cls.service.serve_forever, daemon=True).start()
        os.environ["MALFA_PUSH_TEST"] = f"http://127.0.0.1:{cls.service.server_port}/"
        T4Security.setUpClass.__func__(cls)
        cls.phones = {}

    def phone(self, client, side, name, **more):
        from cryptography.hazmat.primitives.asymmetric import ec
        from malfa_hr import push
        key = ec.generate_private_key(ec.SECP256R1())
        auth = os.urandom(16)
        self.phones[name] = (key, auth)
        return client.call("POST", f"/api/{side}/push", {"endpoint": os.environ["MALFA_PUSH_TEST"] + name, "p256dh": push.b64(push._point(key)), "auth": push.b64(auth), **more})

    def read(self, name, wait=1, quiet=False):
        """The messages this phone got since the last look, opened with its own key."""
        import struct
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        from malfa_hr import push
        end = time.time() + (0.6 if quiet else 5)
        while time.time() < end and (quiet or sum(b[0] == name for b in self.box) < wait):
            time.sleep(0.05)
        mine = [b for b in self.box if b[0] == name]
        self.box[:] = [b for b in self.box if b[0] != name]
        key, auth = self.phones[name]
        out = []
        for _, _, body in mine:
            salt, size, n = body[:16], *struct.unpack("!IB", body[16:21])
            theirs, data = body[21:21 + n], body[21 + n:]
            shared = key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs))
            hk = lambda s_, i, info, ln: HKDF(algorithm=hashes.SHA256(), length=ln, salt=s_, info=info).derive(i)
            ikm = hk(auth, shared, b"WebPush: info\0" + push._point(key) + theirs, 32)
            text = AESGCM(hk(salt, ikm, b"Content-Encoding: aes128gcm\0", 16)).decrypt(hk(salt, ikm, b"Content-Encoding: nonce\0", 12), data, None)
            self.assertEqual(text[-1:], b"\x02")
            out.append(json.loads(text[:-1]))
        return out

    def staff(self, no, **kw):
        e = mk_emp(no, no, **kw)
        db.x("UPDATE employees SET pin_hash=?, must_change_pin=0, privacy_ack='x' WHERE id=?", (security.hash_secret("246813"), e["id"]))
        c = Client(f"http://127.0.0.1:{self.port}")
        self.assertEqual(c.call("POST", "/api/portal/login", {"login": no, "pin": "246813"})[0], 200)
        return db.q1("SELECT * FROM employees WHERE id=?", (e["id"],)), c

    def test_a_the_rfc_example(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        from malfa_hr import push
        mine = ec.derive_private_key(int.from_bytes(push.unb64("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"), ec.SECP256R1())
        got = push.encrypt(b"When I grow up, I want to be a watermelon", "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
                           "BTBZMqHH6r4Tts7J_aSIgg", push.unb64("DGv6ra1nlYgDCS1FRnbzlw"), mine)
        self.assertEqual(push.b64(got), "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")
        self.assertTrue(push.SERVICES.fullmatch("https://web.push.apple.com/QOabc-_") and push.SERVICES.fullmatch("https://fcm.googleapis.com/fcm/send/x:y"))
        for bad in ("http://fcm.googleapis.com/x", "https://fcm.googleapis.com.evil.com/x", "https://169.254.169.254/latest", "https://evilpush.apple.com.x/y", "https://a@web.push.apple.com/x", "https://xpush.apple.com/1"):
            self.assertFalse(push.SERVICES.fullmatch(bad), bad)

    def test_b_staff_and_office(self):
        O = self.admin
        db.set_setting("payroll_approver", None)
        a, ca = self.staff("7941", name_ar="سالم أحمد")
        b, cb = self.staff("7942", lang="en", name_en="Bilal Khan")
        O.call("POST", "/api/admin/announcements", {"title": "قديم", "body": "قبل ما يفعّل"})
        self.assertEqual(ca.call("GET", "/api/portal/me")[1]["push"], True)
        self.assertEqual(len(ca.call("GET", "/api/portal/push")[1]["key"]), 87)
        self.assertEqual(ca.call("POST", "/api/portal/push", {"endpoint": "https://example.com/x", "p256dh": "x", "auth": "y"})[0], 400)
        self.assertEqual(self.phone(ca, "portal", "salem", hello=True), (200, {"ok": True, "sent": True}))
        self.assertEqual(self.phone(cb, "portal", "bilal")[0], 200)
        self.assertEqual(self.phone(O, "admin", "boss")[0], 200)
        self.assertEqual([m["title"] for m in self.read("salem")], ["الإشعارات اشتغلت"])
        self.assertEqual(self.read("salem", quiet=True), [])                    # the older announcement is not news

        # signed with the site's own key, for this service, in the way the services ask
        O.call("POST", "/api/admin/announcements", {"title": "اجتماع", "body": "الأحد 5", "title_en": "Meeting", "body_en": "Sunday 5"})
        time.sleep(0.5)
        head = next(h for n, h, _ in self.box if n == "salem")
        self.assertEqual((head["Content-Encoding"], head["Ttl"] if "Ttl" in head else head["TTL"]), ("aes128gcm", "86400"))
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec, utils
        from malfa_hr import push
        t, k = re.fullmatch(r"vapid t=(\S+), k=(\S+)", head["Authorization"]).groups()
        h_, c_, s_ = t.split(".")
        raw = push.unb64(s_)
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), push.unb64(k)).verify(
            utils.encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")), f"{h_}.{c_}".encode(), ec.ECDSA(hashes.SHA256()))
        self.assertEqual(json.loads(push.unb64(c_))["aud"], os.environ["MALFA_PUSH_TEST"][:-1])
        self.assertEqual([(m["title"], m["body"]) for m in self.read("salem")], [("اجتماع", "الأحد 5")])
        self.assertEqual([(m["title"], m["body"]) for m in self.read("bilal")], [("Meeting", "Sunday 5")])

        # a leave: the office is told, then he is told, with no type and no reason in the text
        st, d = ca.call("POST", "/api/portal/leaves", {"leave_type": "sick", "start_date": "2026-11-30", "end_date": "2026-12-01", "reason": "تعبان"})
        self.assertEqual(st, 200, d)
        m = self.read("boss")
        self.assertEqual([(x["title"], x["body"], x["url"]) for x in m], [("طلب إجازة جديد", "سالم، من 30 نوفمبر إلى 1 ديسمبر", "/admin#/requests")])
        self.assertEqual(O.call("POST", f"/api/admin/leaves/{d['id']}/decide", {"decision": "approved"})[0], 200)
        m = self.read("salem")
        self.assertEqual([(x["title"], x["body"]) for x in m], [("انقبلت إجازتك", "من 30 نوفمبر إلى 1 ديسمبر")])
        # an advance: no amounts anywhere
        st, d = cb.call("POST", "/api/portal/advances", {"amount": 777, "months": 2, "consent": True})
        self.assertEqual(st, 200, d)
        self.assertEqual([(x["title"], x["body"]) for x in self.read("boss")], [("طلب سلفة جديد", "اختبار")])
        O.call("POST", f"/api/admin/advances/{d['id']}/decide", {"decision": "rejected", "note": "777"})
        m = self.read("bilal")
        self.assertEqual([x["title"] for x in m], ["Your advance was not approved"])
        self.assertNotIn("777", json.dumps(m))
        # shifts: one message for what one save changed
        self.assertEqual(O.call("POST", "/api/admin/roster", {"employee_id": a["id"], "dates": ["2026-12-02", "2026-12-03"], "shift_id": 2})[0], 200)
        m = self.read("salem")
        self.assertEqual([(x["title"], x["body"], x["url"]) for x in m], [("تغيّر جدولك", "يومين تغيّرت. شف جدولك", "/#/schedule")])
        # a swap goes round: colleague, office, both
        st, d = ca.call("POST", "/api/portal/swaps", {"date": "2026-12-02", "target_id": b["id"]})
        self.assertEqual(st, 200, d)
        self.assertEqual([(x["title"], x["body"]) for x in self.read("bilal")], [("اختبار wants to swap with you" if not a["name_en"] else "Test wants to swap with you", "Wednesday 2 December")])
        self.assertEqual(cb.call("POST", f"/api/portal/swaps/{d['id']}/respond", {"accept": True})[0], 200)
        self.assertEqual([x["title"] for x in self.read("boss")], ["تبديل شفت ينتظر موافقتك"])
        self.assertEqual(O.call("POST", f"/api/admin/swaps/{d['id']}/decide", {"decision": "approved"})[0], 200)
        self.assertEqual([x["title"] for x in self.read("salem")], ["انقبل تبديل الشفت"])
        self.assertEqual([x["title"] for x in self.read("bilal")], ["Your shift swap is approved"])
        self.assertEqual([self.read(n, quiet=True) for n in ("salem", "bilal", "boss")], [[], [], []])      # nothing twice

        # a phone that is gone is forgotten; one that fails gets it later
        self.answer.update(salem=503)
        O.call("POST", "/api/admin/announcements", {"title": "مرة ثانية"})
        self.assertEqual(len(self.read("salem")), 1)
        self.answer.pop("salem")
        self.answer.update(bilal=410)
        O.call("POST", "/api/admin/announcements", {"title": "آخر واحد"})
        self.assertEqual({x["title"] for x in self.read("salem", 2)}, {"مرة ثانية", "آخر واحد"})
        time.sleep(0.4)
        self.assertIsNone(db.q1("SELECT 1 FROM push_subs WHERE user_id=? AND kind='employee'", (b["id"],)))
        # a new PIN signs his phone out, and signing out of the site turns it off
        O.call("POST", f"/api/admin/employees/{a['id']}/reset-pin", {})
        self.assertIsNone(db.q1("SELECT 1 FROM push_subs WHERE user_id=? AND kind='employee'", (a["id"],)))
        self.assertEqual(O.call("POST", "/api/admin/push/remove", {"endpoint": os.environ["MALFA_PUSH_TEST"] + "boss"})[0], 200)
        self.assertIsNone(db.q1("SELECT 1 FROM push_subs"))
        for e in (a, b):
            db.x("UPDATE employees SET status='inactive' WHERE id=?", (e["id"],))
        db.x("DELETE FROM announcements")

    def test_c_payroll_and_supervisor(self):
        from malfa_hr import push
        db.x("INSERT INTO admins(username, name, pass_hash, role, active, created_at) VALUES ('boss2','سليمان العصيمي','x','admin',1,?), ('floor','مشرف','x','supervisor',1,?)", (db.now_s(), db.now_s()))
        boss, floor, me = (db.q1("SELECT * FROM admins WHERE username=?", (u,)) for u in ("boss2", "floor", "admin"))
        db.set_setting("payroll_approver", boss["id"])
        rid = db.x("INSERT INTO payroll_runs(cycle_start, cycle_end, status, submitted_by, submitted_by_name, submitted_at) VALUES ('2031-01-21','2031-02-20','submitted',?,?,?)", (me["id"], "محمد ذيب", db.now_s()))
        db.audit("admin:admin", "payroll.submit", "payroll_run", rid, {})
        t = lambda u: [(m["title"], m["body"]) for m in push.office_messages(u) if m["keys"][0].startswith("run:")]
        self.assertEqual((t(boss), t(me), t(floor)), ([("المسير ينتظر موافقتك", "فبراير 2031، رفعه محمد")], [], []))
        db.x("UPDATE payroll_runs SET status='draft', submitted_by=NULL, returned_at=?, returned_by_name='سليمان العصيمي', return_note='9999' WHERE id=?", (db.now_s(), rid))
        self.assertEqual((t(boss), t(me)), ([], [("رجع لك المسير للتعديل", "فبراير 2031، افتحه وشف ملاحظة سليمان")]))
        db.x("UPDATE payroll_runs SET status='approved', submitted_by=?, returned_at=NULL, approved_at=?, approved_by_name='سليمان العصيمي' WHERE id=?", (me["id"], db.now_s(), rid))
        self.assertEqual((t(boss), t(me)), ([], [("انقبل المسير", "فبراير 2031، وافق عليه سليمان")]))
        e = mk_emp("7945", "7945")
        db.x("INSERT INTO leave_requests(employee_id, leave_type, start_date, end_date, days, status, created_at) VALUES (?,?,?,?,1,'pending',?)", (e["id"], "sick", "2026-11-29", "2026-11-29", db.now_s()))
        db.x("INSERT INTO attendance_requests(employee_id, date, kind, status, created_at) VALUES (?,?,'missing_in','pending',?)", (e["id"], "2026-11-24", db.now_s()))
        kinds = lambda u: {m["keys"][0].split(":")[0] for m in push.office_messages(u)}
        self.assertIn("leave", kinds(boss))
        self.assertEqual(kinds(floor), {"fix"})
        db.x("DELETE FROM leave_requests WHERE employee_id=?", (e["id"],))
        db.x("DELETE FROM attendance_requests WHERE employee_id=?", (e["id"],))
        db.x("DELETE FROM payroll_runs WHERE id=?", (rid,))
        db.x("DELETE FROM admins WHERE username IN ('boss2','floor')")
        db.x("UPDATE employees SET status='inactive' WHERE id=?", (e["id"],))
        db.set_setting("payroll_approver", None)


class TECouncil(Base):
    """What the December 2026 council reproduced: money that went wrong around the calculation."""
    setUpClass = classmethod(T4Security.setUpClass.__func__)
    tearDownClass = classmethod(T4Security.tearDownClass.__func__)
    A, B = "2026-02-20", "2026-03-20"        # two cycles no other test uses

    @classmethod
    def ready(cls):
        db.set_setting("tracking_start", "2026-01-01")
        db.set_setting("payroll_approver", None)
        db.set_setting("flexible_rest_day", True)

    def come(self, pin, start, end, skip=(), extra=()):
        """Morning shift on time every day except Fridays (off) and `skip`; `extra` adds whole mornings."""
        rows = []
        for day in labor.daterange(start, end):
            if (day.weekday() != 4 and day.isoformat() not in skip) or day.isoformat() in extra:
                rows += [{"pin": pin, "ts": f"{day} 08:30:00"}, {"pin": pin, "ts": f"{day} 16:00:00"}]
        adms.ingest_punches(rows, "import", actor="test")

    def close(self, cend):
        rid = payroll.compute_run(cend, "test")
        payroll.approve_run(rid, "test")
        return rid

    def drop(self, *emps):
        """Leave nothing behind for the other tests."""
        for e in emps:
            db.x("UPDATE employees SET hire_date='2030-01-01' WHERE id=?", (e["id"],))

    def test_a_schedule_is_dated(self):
        self.ready()
        e = mk_emp("7980", "7980")
        self.come("7980", "2026-01-21", self.A)
        before = line_for(e["id"], self.A)
        # nights from the 10th: the first part of the cycle stays on mornings
        attendance.set_week(e, json.dumps({str(d): 2 for d in (0, 1, 2, 3, 5, 6)}), "2026-02-21", "test")
        db.x("UPDATE employees SET default_week=? WHERE id=?", (json.dumps({"0": 2}), e["id"]))
        self.assertEqual(line_for(e["id"], self.A)["net"], before["net"])
        # new shift times leave worked days alone
        old = db.q1("SELECT * FROM shifts WHERE id=1")
        attendance.set_shift_times(old, dict(old, start_time="07:00"), "2026-02-21", "test")
        self.assertEqual(line_for(e["id"], self.A)["net"], before["net"])
        self.assertEqual(attendance.Context("2026-02-22", "2026-02-22", [e]).shift_on(1, labor.d("2026-02-22"))["start_time"], "07:00")
        db.x("DELETE FROM shift_history")
        self.drop(e)

    def test_b_raise_counts_from_its_day(self):
        self.ready()
        e = mk_emp("7981", "7981")                        # 4,000 a month
        self.come("7981", "2026-02-21", self.B)           # 28-day cycle
        base = line_for(e["id"], self.B)
        self.assertEqual((base["earned"], base["segments"]), (4000, []))
        db.x("INSERT INTO salary_history(employee_id, effective_date, basic, housing, transport, other_allowance) VALUES (?,?,3300,750,250,0)", (e["id"], "2026-03-11"))
        l = line_for(e["id"], self.B)
        self.assertEqual([(x["days"], x["gross"]) for x in l["segments"]], [(18, 4000), (10, 4300)])
        self.assertAlmostEqual(l["earned"], 4000 + 10 * 300 / 30, places=2)
        # a raise that has not started does not touch GOSI
        s = db.q1("SELECT * FROM employees WHERE id=?", (e["id"],))
        db.x("UPDATE employees SET is_saudi=1, basic=9000 WHERE id=?", (e["id"],))
        self.assertAlmostEqual(line_for(e["id"], self.B)["gosi_employee"], (3300 + 750) * .0975, delta=.01)
        db.x("UPDATE employees SET is_saudi=0, basic=? WHERE id=?", (s["basic"], e["id"]))
        self.drop(e)

    def test_c_days_worked_are_paid(self):
        for days, want in ((31, 3000), (30, 3000), (15, 1500), (2, 200), (1, 100), (0, 0)):
            self.assertAlmostEqual(payroll.pay_for_days(3000, 100, 31, days), want, places=2)
        self.assertAlmostEqual(payroll.pay_for_days(3000, 100, 28, 27), 2900, places=2)     # a missing day still costs one day

    def test_d_swap_on_another_shift(self):
        self.ready()
        e = mk_emp("7982", "7982")
        # missed Wednesday morning, worked Friday (his day off) on the night shift instead
        self.come("7982", "2026-01-21", self.A, skip=("2026-02-04",))
        adms.ingest_punches([{"pin": "7982", "ts": "2026-02-06 15:58:00"}, {"pin": "7982", "ts": "2026-02-07 02:01:00"}], "import", actor="test")
        r = day_for(e["id"], "2026-02-06")
        self.assertEqual((r["status"], r["late"], r["shift_id"]), ("present", 0, 2))
        self.assertIn("swap", r["flags"])
        self.drop(e)

    def test_e_second_tap_and_both_punches(self):
        self.ready()
        e = mk_emp("7983", "7983")
        for t in ("08:30:00", "08:34:00", "16:01:00"):
            db.x("INSERT INTO punches(pin, ts, source, created_at) VALUES ('7983', ?, 'mobile', '')", (f"2026-02-10 {t}",))
        r = day_for(e["id"], "2026-02-10")
        self.assertEqual((r["status"], r["in"][11:16], r["out"][11:16], r["flags"]), ("present", "08:30", "16:01", []))
        self.drop(e)

    def test_f_arranged_swap_is_not_overtime(self):
        """Two people exchange rest days inside one week through the site: six days each, no overtime."""
        self.ready()
        from malfa_hr import api_admin
        a = mk_emp("7984", "7984", week={str(d): 1 for d in range(7) if d != 6})        # Sunday off
        b = mk_emp("7985", "7985", week={str(d): 1 for d in range(7) if d != 1})        # Tuesday off
        for day in ("2026-02-08", "2026-02-10"):
            api_admin.apply_swap({"id": 1, "requester_id": a["id"], "target_id": b["id"], "date": day}, "test")
        rows = []
        for day in labor.daterange("2026-02-08", "2026-02-14"):
            for pin, off in (("7984", "2026-02-10"), ("7985", "2026-02-08")):
                if day.isoformat() != off:
                    rows += [{"pin": pin, "ts": f"{day} 08:30:00"}, {"pin": pin, "ts": f"{day} 16:00:00"}]
        adms.ingest_punches(rows, "import", actor="test")
        for e in (a, b):
            days = attendance.compute([e], "2026-02-08", "2026-02-14")[e["id"]]
            self.assertEqual((sum(x["ot"] for x in days), sum(x["status"] == "present" for x in days), sum(x["status"] == "off" for x in days)), (0, 6, 1))
        db.x("DELETE FROM roster WHERE employee_id IN (?,?)", (a["id"], b["id"]))
        self.drop(a, b)

    def test_g_closed_cycles_settle_themselves(self):
        """A rest day swapped across the 20th, a backdated raise and a late holiday all reach the next payroll, once."""
        self.ready()
        e = mk_emp("7986", "7986")
        self.come("7986", "2026-01-21", self.A, skip=("2026-02-19",))       # absent on Thursday 19 Feb, inside the cycle
        rid = self.close(self.A)
        self.assertEqual([x for x in payroll.get_run(rid)["lines"] if x["employee_id"] == e["id"]][0]["absent_days"], 1)
        # he came on Friday the 20th instead? no: the punch file for the 19th simply arrived late
        adms.ingest_punches([{"pin": "7986", "ts": "2026-02-19 08:30:00"}, {"pin": "7986", "ts": "2026-02-19 16:00:00"}], "import", actor="test")
        self.come("7986", "2026-02-21", self.B)
        nxt = payroll.compute_run(self.B, "test")
        line = [x for x in payroll.get_run(nxt)["lines"] if x["employee_id"] == e["id"]][0]
        self.assertEqual([(a["category"], a["amount"]) for a in line["additions"]], [("retro", 133.33)])
        # calculating again adds nothing; waived by hand it does not come back
        payroll.compute_run(self.B, "test")
        got = db.q("SELECT * FROM pay_adjustments WHERE employee_id=? AND retro_for=?", (e["id"], self.A))
        self.assertEqual(len(got), 1)
        with db.tx():
            payroll.drop_adjustment(got[0])
        payroll.compute_run(self.B, "test")
        self.assertEqual([x for x in payroll.get_run(nxt)["lines"] if x["employee_id"] == e["id"]][0]["additions"], [])
        # stricter rules later do not fine a closed month
        db.set_setting("grace_late_minutes", 0)
        self.assertEqual(payroll.retro_since("2026-01-21", "test", [e["id"]]), [])
        db.set_setting("grace_late_minutes", 10)
        db.x("DELETE FROM payroll_runs WHERE id IN (?,?)", (rid, nxt))
        self.drop(e)

    def test_h_settlement_pays_once(self):
        self.ready()
        e = mk_emp("7987", "7987", hire="2023-01-01", contract_type="fixed", contract_end="2027-01-27")
        db.x("INSERT INTO advances(employee_id, amount, months, employee_consent, status, approved_amount, monthly_installment, start_cycle, created_at) "
             "VALUES (?,2000,4,1,'approved',2000,500,?,?)", (e["id"], self.A, db.now_s()))
        self.come("7987", "2026-01-21", "2026-02-10")
        url = f"/api/admin/employees/{e['id']}/settlement"
        self.assertEqual(self.admin.call("GET", url)[0], 400)                       # a reason must be chosen
        st, d = self.admin.call("GET", url + "?end_date=2026-02-10&reason=employer_termination")
        self.assertEqual(st, 200, d)
        self.assertGreater(d["art77_estimate"], 40000)                              # 11.5 months left on a fixed contract
        self.assertAlmostEqual(sum(x["amount"] for x in d["salary_rows"]), d["salary_part"], places=2)
        self.assertAlmostEqual(d["salary_part"] + d["eos"]["award"] + d["leave_compensation"], d["total"], places=2)
        self.assertIn(-2000, [x["amount"] for x in d["salary_rows"]])
        st, r = self.admin.call("POST", url, {"end_date": "2026-02-10", "reason": "employer_termination", "total": d["total"]})
        self.assertEqual(st, 200, r)
        rid = payroll.compute_run(self.A, "test")
        l = [x for x in payroll.get_run(rid)["lines"] if x["employee_id"] == e["id"]][0]
        self.assertEqual((l["net"], l["advance_deduction"], l["settled"]["id"]), (0, 0, r["id"]))
        self.assertEqual(db.q1("SELECT status FROM advances WHERE employee_id=?", (e["id"],))["status"], "paid_off")
        self.assertEqual(self.admin.call("GET", url)[1]["total"], d["total"])       # printed from the stored copy
        # the file for the bank and the printed run leave him out, and say why
        from malfa_hr import payroll_export
        run = payroll.get_run(rid)
        run["lines"].append(dict(run["lines"][0], settled=None, name_ar="باقي في الدوام", emp_no="1", iban="SA0000000000000000000000"))
        for build, part in ((payroll_export.to_xlsx, "xl/worksheets/sheet1.xml"), (payroll_export.to_docx, "word/document.xml")):
            z = zipfile.ZipFile(io.BytesIO(build(run, db.get_settings())))
            text = z.read(part).decode() + (z.read("xl/sharedStrings.xml").decode() if "xl/sharedStrings.xml" in z.namelist() else "")
            self.assertIn("خارج المسير", text)
            self.assertIn("باقي في الدوام", text)
        book = lambda st: zipfile.ZipFile(io.BytesIO(payroll_export.to_xlsx(dict(run, status=st), db.get_settings()))).read("xl/workbook.xml").decode()
        self.assertNotIn("التحويل البنكي", book("draft"))                            # nobody pays from a draft
        self.assertIn("التحويل البنكي", book("approved"))
        # a mistake can be undone until it is paid
        st, x = self.admin.call("POST", f"/api/admin/settlements/{r['id']}/cancel", {})
        self.assertEqual(st, 200, x)
        self.assertEqual(payroll.advance_balance(db.q1("SELECT * FROM advances WHERE employee_id=?", (e["id"],))), 2000)
        db.x("DELETE FROM payroll_runs WHERE id=?", (rid,))
        self.drop(e)

    def test_i_paid_runs_stay_closed(self):
        self.ready()
        e = mk_emp("7988", "7988")
        self.come("7988", "2026-01-21", self.A)
        rid = self.close(self.A)
        payroll.mark_paid(rid, "test", {"name": "محمد"})
        with self.assertRaises(payroll.PayrollError):
            payroll.reopen_run(rid, "test")
        payroll.mark_paid(rid, "test", {"name": "محمد"}, False)
        net = payroll.get_run(rid)["totals"]["net"]
        payroll.reopen_run(rid, "test")
        kept = db.q1("SELECT * FROM payroll_versions WHERE run_id=?", (rid,))
        self.assertEqual(json.loads(kept["totals"])["net"], net)                    # what was approved stays on record
        db.x("DELETE FROM payroll_runs WHERE id=?", (rid,))
        # a cycle that is still running cannot be closed by accident
        cur = payroll.compute_run("2026-12-20", "test")
        with self.assertRaises(payroll.PayrollError):
            payroll.approve_run(cur, "test")
        db.x("DELETE FROM payroll_runs WHERE id=?", (cur,))
        self.drop(e)

    def test_j_two_people_one_sheet(self):
        self.ready()
        e = mk_emp("7989", "7989")
        self.come("7989", "2026-01-21", self.A)
        rid = payroll.compute_run(self.A, "test")
        seen = [x for x in payroll.get_run(rid)["lines"] if x["employee_id"] == e["id"]][0]["edit_key"]
        bonus = lambda n, a: {"kind": "addition", "category": "bonus", "amount": a, "note": n, "id": None}
        payroll.save_line(rid, e["id"], {}, [bonus("مناوبة", 200)], None, "one", seen=seen)
        with self.assertRaises(payroll.PayrollError):
            payroll.save_line(rid, e["id"], {}, [bonus("أداء", 100)], None, "two", seen=seen)
        self.assertEqual([a["amount"] for a in payroll.preview(self.A, [e["id"]])[0]["additions"]], [200])
        db.x("DELETE FROM payroll_runs WHERE id=?", (rid,))
        self.drop(e)

    def test_k_confirmed_absence_and_ramadan_week(self):
        self.ready()
        e = mk_emp("7990", None)                                                    # no device number, never punched
        for day in ("2026-02-02", "2026-02-03"):
            db.x("INSERT INTO attendance_overrides(employee_id, date, status) VALUES (?,?,'confirmed')", (e["id"], day))
        l = line_for(e["id"], self.A)
        self.assertEqual((l["absent_days"], l["absent_dates"]), (2, ["2026-02-02", "2026-02-03"]))
        s = dict(db.get_settings(), ramadan_start="2026-02-18", ramadan_end="2026-03-19", weekly_max_hours=48, ramadan_weekly_hours=36)
        caps = {d: attendance.week_cap_minutes({"is_muslim": 1}, labor.d(d), s) / 60 for d in ("2026-02-14", "2026-02-21", "2026-02-28")}
        self.assertEqual(caps, {"2026-02-14": 48, "2026-02-21": 42, "2026-02-28": 36})   # Wed 18 Feb: four Ramadan days in that week
        # unpaid leave: only the part of one leave beyond 20 days stops the service
        self.assertEqual(labor.suspended_days([("2026-01-01", "2026-01-10"), ("2026-05-01", "2026-05-10"), ("2026-06-01", "2026-06-30")]), 10)
        self.assertEqual(labor.eos_award(4000, "2021-01-01", "2025-12-31", "resignation")["factor"], round(1 / 3, 4))
        self.drop(e)


    def test_start_date_corrected_to_an_earlier_day(self):
        """A contract that starts before the date first entered: its salary replaces the first one from its own first day."""
        e = mk_emp("7961", "7961", hire="2026-02-12", basic=3500, housing=1500, transport=0, other_allowance=0)
        st, d = self.admin.call("PUT", f"/api/admin/employees/{e['id']}", {"hire_date": "2026-02-01", "basic": 3000, "housing": 1000, "transport": 500, "salary_effective": "2026-02-01"})
        self.assertEqual(st, 200, d)
        rows = db.q("SELECT effective_date, basic FROM salary_history WHERE employee_id=? ORDER BY effective_date", (e["id"],))
        self.assertEqual([(r["effective_date"], r["basic"]) for r in rows], [("2026-02-01", 3000)])
        self.drop(e)

    def test_n_final_check(self):
        """What the last review reproduced: money counted twice or lost at the edges."""
        self.ready()
        # a raise in the same cycle as joining: 7 days, 3 of them at the new salary
        e = mk_emp("7993", "7993", hire="2026-02-14", basic=3000, housing=0, transport=0, other_allowance=0)
        self.admin.call("PUT", f"/api/admin/employees/{e['id']}", {"basic": 3600, "salary_effective": "2026-02-18"})
        self.come("7993", "2026-02-14", "2026-02-20", extra=("2026-02-20",))
        l = [x for x in payroll.preview(self.A) if x["employee_id"] == e["id"]][0]
        self.assertAlmostEqual(l["earned"], 7 * 100 + 3 * 20, places=2)
        # an edited correction stays edited
        rid = self.close(self.A)
        db.x("INSERT INTO pay_adjustments(employee_id, cycle_end, kind, amount, note, category, retro_for, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
             (e["id"], self.B, "deduction", 100, "تسوية", "retro", self.A, "test", db.now_s()))
        b = payroll.compute_run(self.B, "test")
        items = [dict(a, amount=40) for a in db.q("SELECT id, kind, amount, note, category FROM pay_adjustments WHERE employee_id=? AND cycle_end=? AND void IS NULL", (e["id"], self.B)) if a["amount"] == 100]
        if items:
            payroll.save_line(b, e["id"], {}, items, None, "test")
            waived = db.q1("SELECT amount FROM pay_adjustments WHERE employee_id=? AND void='waived' AND retro_for=?", (e["id"], self.A))
            self.assertAlmostEqual(waived["amount"], 60, places=2)
        # a planned raise is not dropped by another edit
        ahead = (labor.d(db.today()) + datetime.timedelta(days=60)).isoformat()
        self.assertEqual(self.admin.call("PUT", f"/api/admin/employees/{e['id']}", {"basic": 4000, "salary_effective": ahead})[0], 200)
        self.assertEqual(self.admin.call("PUT", f"/api/admin/employees/{e['id']}", {"transport": 50})[0], 400)
        db.x("DELETE FROM payroll_runs WHERE id IN (?,?)", (rid, b))
        db.x("DELETE FROM pay_adjustments WHERE employee_id=?", (e["id"],))
        self.drop(e)

    def test_m_news_put_away_stays_away(self):
        self.ready()
        e = mk_emp("7992", "7992")
        db.x("UPDATE employees SET must_change_pin=0, pin_hash=? WHERE id=?", (security.hash_secret("864209"), e["id"]))
        me = Client(f"http://127.0.0.1:{self.port}")
        self.assertEqual(me.call("POST", "/api/portal/login", {"login": "7992", "pin": "864209"})[0], 200)
        day = labor.d(db.today()) + datetime.timedelta(days=40)
        lid = me.call("POST", "/api/portal/leaves", {"leave_type": "unpaid", "start_date": str(day), "end_date": str(day)})[1]["id"]
        self.assertEqual(self.admin.call("POST", f"/api/admin/leaves/{lid}/decide", {"decision": "rejected", "note": "الشفت ناقص"})[0], 200)
        self.assertEqual(self.admin.call("POST", "/api/admin/announcements", {"title": "اجتماع", "title_en": "Meeting", "body": "الأحد"})[0], 200)
        news = me.call("GET", "/api/portal/home")[1]["news"]
        by = {x["kind"]: x for x in news}
        self.assertEqual((by["leave"]["status"], by["leave"]["admin_note"], by["announcement"]["title_en"]), ("rejected", "الشفت ناقص", "Meeting"))
        self.assertEqual(me.call("POST", "/api/portal/news-seen", {"keys": [by["leave"]["key"]]})[0], 200)
        left = [x["kind"] for x in me.call("GET", "/api/portal/home")[1]["news"]]
        self.assertNotIn("leave", left)
        self.assertIn("announcement", left)
        self.assertEqual(me.call("POST", "/api/portal/news-seen", {"keys": "x"})[0], 400)
        self.drop(e)

    def test_l_supervisor_and_reports(self):
        db.x("INSERT INTO admins(username, name, pass_hash, role, must_change, created_at) VALUES ('sup9','مشرف',?,'supervisor',0,?)",
             (security.hash_secret("Super-2026-x"), db.now_s()))
        c = Client(f"http://127.0.0.1:{self.port}")
        self.assertEqual(c.call("POST", "/api/admin/login", {"username": "sup9", "password": "Super-2026-x"})[0], 200)
        e = mk_emp("7991", "7991")
        self.assertEqual(c.call("POST", f"/api/admin/employees/{e['id']}/reset-pin", {})[0], 403)
        self.assertEqual(c.call("GET", "/api/admin/reports/cycle")[0], 403)
        st, d = self.admin.call("GET", "/api/admin/reports/cycle?cycle_end=2026-02-20")
        self.assertEqual((st, d["start"], d["end"]), (200, "2026-01-21", "2026-02-20"))
        for path in ("/api/admin/reports/cycle.xlsx?cycle_end=2026-02-20", "/api/admin/reports/inspection.xlsx?start=2026-02-01&end=2026-02-28"):
            with self.admin.op.open(self.admin.base + path) as r:
                self.assertIn("xl/workbook.xml", zipfile.ZipFile(io.BytesIO(r.read())).namelist())
        st, d = self.admin.call("GET", "/api/admin/audit")
        self.assertEqual(st, 200)
        raw = [x["text"] for x in d["log"] if re.fullmatch(r"[a-z_.]+", x["text"])]
        self.assertEqual(raw, [])                                                   # every action reads as a sentence
        self.drop(e)
