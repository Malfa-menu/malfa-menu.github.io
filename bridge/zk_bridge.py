#!/usr/bin/env python3
"""Malfa HR — ZK bridge.

For fingerprint devices that do NOT have "Cloud Server Setting / ADMS". Run this on any computer
inside the cafe that is on the same network as the device. It reads punches from the device
(TCP port 4370) and sends them to the HR server over HTTPS.

Setup (once):
    pip install pyzk
    copy bridge.ini.example to bridge.ini and fill it in

Run:
    python zk_bridge.py              keep running, sync every few minutes
    python zk_bridge.py --once       one sync and exit (for Windows Task Scheduler)
    python zk_bridge.py --test       check the device and the server connection

The device is only read. The bridge never clears or changes anything on the device.
"""
import argparse
import configparser
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "bridge_state.json")


def load_config(path):
    cp = configparser.ConfigParser()
    if not cp.read(path, encoding="utf-8"):
        sys.exit(f"Config file not found: {path}\nCopy bridge.ini.example to bridge.ini and fill it in.")
    c = cp["bridge"]
    return {
        "server": c.get("server_url").rstrip("/"),
        "token": c.get("token").strip(),
        "device_ip": c.get("device_ip").strip(),
        "device_port": c.getint("device_port", 4370),
        "device_password": c.getint("device_password", 0),
        "interval": max(1, c.getint("interval_minutes", 5)),
        "force_udp": c.getboolean("force_udp", False),
        "resend_days": c.getint("resend_days", 3),
    }


def read_state():
    try:
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def write_state(st):
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    os.replace(tmp, STATE)


def read_device(cfg):
    try:
        from zk import ZK
    except ImportError:
        sys.exit("pyzk is not installed. Run:  pip install pyzk")
    zk = ZK(cfg["device_ip"], port=cfg["device_port"], timeout=15, password=cfg["device_password"],
            force_udp=cfg["force_udp"], ommit_ping=True)
    conn = zk.connect()
    try:
        serial = None
        try:
            serial = conn.get_serialnumber()
        except Exception:
            pass
        users = [{"pin": str(u.user_id), "name": u.name} for u in conn.get_users()]
        att = conn.get_attendance()
        punches = [{"pin": str(a.user_id), "ts": a.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "state": str(getattr(a, "punch", "")), "verify": str(getattr(a, "status", ""))} for a in att]
        return serial, users, punches
    finally:
        conn.disconnect()


def post(cfg, path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(cfg["server"] + path, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["token"]})
    with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context()) as r:
        return json.loads(r.read())


def sync(cfg):
    st = read_state()
    serial, users, punches = read_device(cfg)
    last = st.get("last_ts")
    if last:
        # resend a few days back each time: the server ignores duplicates, and late uploads are not lost
        floor = (datetime.strptime(last, "%Y-%m-%d %H:%M:%S") - timedelta(days=cfg["resend_days"])).strftime("%Y-%m-%d %H:%M:%S")
        punches = [p for p in punches if p["ts"] >= floor]
    sent, added = 0, 0
    for i in range(0, len(punches), 2000) or [0]:
        chunk = punches[i:i + 2000]
        res = post(cfg, "/api/bridge/punches", {"device": {"serial": serial or cfg["device_ip"], "ip": cfg["device_ip"]},
                                                "punches": chunk, "users": users if i == 0 else []})
        sent += len(chunk)
        added += res.get("added", 0)
    if punches:
        st["last_ts"] = max(p["ts"] for p in punches)
    st["last_sync"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    write_state(st)
    print(f"{st['last_sync']}  sent {sent}, new {added}", flush=True)


def main():
    ap = argparse.ArgumentParser(description="Malfa HR ZK bridge")
    ap.add_argument("--config", default=os.path.join(HERE, "bridge.ini"))
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()
    cfg = load_config(a.config)
    if a.test:
        print("Device:", end=" ", flush=True)
        serial, users, punches = read_device(cfg)
        print(f"OK — serial {serial}, {len(users)} users, {len(punches)} punches")
        print("Server:", end=" ", flush=True)
        req = urllib.request.Request(cfg["server"] + "/api/bridge/ping", headers={"Authorization": "Bearer " + cfg["token"]})
        with urllib.request.urlopen(req, timeout=20) as r:
            print("OK —", json.loads(r.read())["server_time"])
        return
    while True:
        try:
            sync(cfg)
        except urllib.error.HTTPError as e:
            print(f"Server refused ({e.code}). Check server_url and token in bridge.ini", flush=True)
        except Exception as e:  # device offline, network down: try again next round
            print(f"{datetime.now():%Y-%m-%d %H:%M:%S}  failed: {e}", flush=True)
        if a.once:
            break
        time.sleep(cfg["interval"] * 60)


if __name__ == "__main__":
    main()
