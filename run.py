#!/usr/bin/env python3
"""Malfa HR — start the server or run admin commands.

  python3 run.py                      start (web on 8000, ZK device listener on 8081)
  python3 run.py --port 8000 --adms-port 8081
  python3 run.py create-admin NAME    add a dashboard user (prints a temporary password)
  python3 run.py reset-password NAME  set a new temporary password for a dashboard user
  python3 run.py demo                 fill an EMPTY database with sample data to try the system
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from malfa_hr import db, security  # noqa: E402


def main():
    p = argparse.ArgumentParser(description="Malfa HR")
    p.add_argument("command", nargs="?", default="serve", choices=["serve", "create-admin", "reset-password", "demo"])
    p.add_argument("name", nargs="?")
    p.add_argument("--host", default=os.environ.get("MALFA_HOST", "0.0.0.0"))
    p.add_argument("--port", type=int, default=int(os.environ.get("MALFA_PORT", "8000")))
    p.add_argument("--adms-port", type=int, default=int(os.environ.get("MALFA_ADMS_PORT", "8081")))
    p.add_argument("--adms-host", default=os.environ.get("MALFA_ADMS_HOST"), help="defaults to --host")
    a = p.parse_args()
    if a.command == "serve":
        from malfa_hr.server import serve
        serve(a.host, a.port, a.adms_port, a.adms_host)
        return
    db.init()
    if a.command in ("create-admin", "reset-password"):
        if not a.name:
            sys.exit("اكتب اسم المستخدم")
        pw = security.random_password()
        name = a.name.lower()
        if a.command == "create-admin":
            role = "owner" if not db.q1("SELECT id FROM admins LIMIT 1") else "admin"
            db.x("INSERT INTO admins(username, name, pass_hash, role, must_change, created_at) VALUES (?,?,?,?,1,?)",
                 (name, name, security.hash_secret(pw), role, db.now_s()))
        else:
            if not db.q1("SELECT id FROM admins WHERE username=?", (name,)):
                sys.exit("المستخدم غير موجود")
            db.x("UPDATE admins SET pass_hash=?, must_change=1, active=1 WHERE username=?", (security.hash_secret(pw), name))
        print(f"username: {name}\ntemporary password: {pw}")
    elif a.command == "demo":
        from malfa_hr.demo import seed
        seed()


if __name__ == "__main__":
    main()
