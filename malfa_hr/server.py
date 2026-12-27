"""HTTP server: web app + API on one port, ZK ADMS listener on a second plain-HTTP port."""
import functools
import gzip
import json
import mimetypes
import os
import re
import sqlite3
import sys
import threading
import time
import traceback
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

# Windows can map .js to text/plain in its registry, which nosniff would then block.
for _ext, _type in ((".js", "application/javascript"), (".css", "text/css"), (".svg", "image/svg+xml"),
                    (".json", "application/json"), (".png", "image/png"), (".html", "text/html")):
    mimetypes.add_type(_type, _ext)

from . import adms, db, security
from . import api_admin, api_portal, push  # noqa: F401  (registers routes)
from .web import HTTPError, Req, Response, match, route

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(ROOT, "static")
MAX_BODY = 16 * 1024 * 1024
OPEN_DURING_CHANGE = {"/api/admin/me", "/api/admin/password", "/api/admin/logout",
                      "/api/portal/me", "/api/portal/pin", "/api/portal/lang", "/api/portal/logout"}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(self)",  # location: phone punching only
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob: https://tile.openstreetmap.org; style-src 'self' 'unsafe-inline'; "
                               "font-src 'self'; "
                               "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
}


@route("POST", "/api/bridge/punches", "bridge")
def bridge_punches(req):
    b = req.json()
    dev = b.get("device") or {}
    sn = str(dev.get("serial") or "bridge")[:40]
    rows = b.get("punches") or []
    if not isinstance(rows, list) or len(rows) > 50000:
        raise HTTPError(400, "bad punches")
    added = adms.ingest_punches(rows, "bridge", sn=sn, actor="bridge")
    for u in (b.get("users") or [])[:5000]:
        if u.get("pin"):
            db.x("INSERT INTO device_users(sn, pin, name, updated_at) VALUES (?,?,?,?) ON CONFLICT(sn, pin) "
                 "DO UPDATE SET name=excluded.name, updated_at=excluded.updated_at",
                 (sn, str(u["pin"])[:24], str(u.get("name") or "")[:60], db.now_s()))
    return {"ok": True, "received": len(rows), "added": added, "server_time": db.now_s()}


@route("GET", "/api/bridge/ping", "bridge")
def bridge_ping(req):
    return {"ok": True, "server_time": db.now_s()}


# Supervisors run the floor (board, schedule, punches, swaps) but never see pay, IBANs, IDs or medical files.
SUPERVISOR_DENY = [
    ("*", r"/api/admin/(payroll|pay-adjustments|advances|documents|audit|bridge-token|import|admins|leave-adjustments)(/.*)?"),
    ("*", r"/api/admin/employees/\d+/(eos|settlement|certificate|reset-pin|cancel-change)"),
    ("*", r"/api/admin/(reports|settlements)(/.*)?"),
    ("*", r"/api/admin/leaves/\d+/(file|decide)"),
    ("*", r"/api/admin/attendance-requests/\d+/file"),
    ("POST", r"/api/admin/(employees|shifts|holidays|announcements|leaves|devices/.*)"),
    ("PUT", r"/api/admin/.*"),
    ("DELETE", r"/api/admin/.*"),
]


def supervisor_denied(method, path):
    import re as _re
    for m, rx in SUPERVISOR_DENY:
        if (m == "*" or m == method) and _re.fullmatch(rx, path):
            return True
    return False


def authenticate(req, auth, path):
    if auth == "admin":
        uid = security.session_user("admin", req.cookies.get("mhr_admin"))
        user = db.q1("SELECT * FROM admins WHERE id=? AND active=1", (uid,)) if uid else None
        if not user:
            raise HTTPError(401, "سجّل الدخول")
        if user["must_change"] and path not in OPEN_DURING_CHANGE:
            raise HTTPError(403, "غيّر كلمة المرور أولًا")
        if user["role"] == "supervisor" and supervisor_denied(req.method, path):
            raise HTTPError(403, "صلاحيتك كمشرف ما تسمح بهذا")
        req.user = user
    elif auth == "employee":
        uid = security.session_user("employee", req.cookies.get("mhr_emp"))
        user = db.q1("SELECT * FROM employees WHERE id=? AND status='active'", (uid,)) if uid else None
        if not user:
            raise HTTPError(401, "سجّل الدخول | Please sign in")
        if user["must_change_pin"] and path not in OPEN_DURING_CHANGE:
            raise HTTPError(403, "غيّر الرمز أولًا | Change your PIN first")
        tok = req.cookies.get("mhr_emp")
        if security.renew_session("employee", tok):
            req.cookie("mhr_emp", tok, security.SESSION_HOURS["employee"] * 3600)
        req.user = user
    elif auth == "bridge":
        tok = (req.headers.get("Authorization") or "").replace("Bearer ", "").strip()
        expected = db.get_settings()["bridge_token"]
        import hmac
        if not tok or not hmac.compare_digest(tok, expected):
            raise HTTPError(401, "bad token")


def file_version(url):
    try:
        st = os.stat(os.path.join(STATIC, url.decode()[len("/static/"):]))
    except OSError:
        return b"0"
    return f"{int(st.st_mtime):x}{st.st_size:x}".encode()


class Handler(BaseHTTPRequestHandler):
    server_version = "MalfaHR/1.0"
    sys_version = ""
    adms_only = False
    protocol_version = "HTTP/1.1"
    timeout = 30  # seconds a client may stay idle (slow clients cannot pin threads forever)

    def finish(self):
        try:
            super().finish()
        finally:
            db.reset_connection()  # one SQLite handle per connection thread, closed when it ends

    def log_message(self, fmt, *args):
        if os.environ.get("MALFA_QUIET"):
            return
        sys.stderr.write("%s %s %s\n" % (db.now_s(), self.client_ip(), fmt % args))

    def client_ip(self):
        fwd = self.headers.get("X-Forwarded-For") if self.headers and not self.adms_only else None
        if fwd and (self.client_address[0] in ("127.0.0.1", "::1") or os.environ.get("MALFA_TRUST_PROXY")):
            return fwd.split(",")[0].strip()
        return self.client_address[0]

    def _body(self):
        limit = 4 * 1024 * 1024 if self.adms_only else MAX_BODY
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            return self._chunked(limit)
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise HTTPError(400, "Content-Length") from None
        if n < 0 or n > limit:
            raise HTTPError(413, "الطلب كبير جدًا | The request is too large")
        return self.rfile.read(n) if n else b""

    def _chunked(self, limit):
        out = bytearray()
        while True:
            line = self.rfile.readline(64)
            try:
                size = int(line.split(b";")[0].strip() or b"0", 16)
            except ValueError:
                raise HTTPError(400, "bad chunk") from None
            if size == 0:
                while self.rfile.readline(1024) not in (b"\r\n", b"\n", b""):
                    pass
                return bytes(out)
            if len(out) + size > limit:
                raise HTTPError(413, "الطلب كبير جدًا | The request is too large")
            out += self.rfile.read(size)
            self.rfile.readline(8)

    def _send(self, status, body, ctype, extra=None, cookies=()):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if not self.adms_only:
            for k, v in SECURITY_HEADERS.items():
                self.send_header(k, v)
            if (self.headers.get("X-Forwarded-Proto") or "").lower() == "https":
                self.send_header("Strict-Transport-Security", "max-age=31536000")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        for c in cookies:
            self.send_header("Set-Cookie", c)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_and_notify(self, method):
        self.dispatch(method)
        if not self.adms_only and push.due():       # the answer is already with him; phones are told in the background
            threading.Thread(target=push.run, daemon=True).start()

    def do_GET(self):
        self.handle_and_notify("GET")

    do_HEAD = do_GET

    def do_POST(self):
        self.handle_and_notify("POST")

    def do_PUT(self):
        self.handle_and_notify("PUT")

    def do_DELETE(self):
        self.handle_and_notify("DELETE")

    def dispatch(self, method):
        parts = urlsplit(self.path)
        path = unquote(parts.path)
        try:
            if path.lower().startswith("/iclock/"):
                body = self._body()
                status, text = adms.handle(method, path, parts.query, body, self.client_ip())
                return self._send(status, text, "text/plain")
            if self.adms_only:
                return self._send(404, "Not found", "text/plain")
            if path.startswith("/api/"):
                return self.api(method, path, parts.query)
            return self.static(path, versioned=parts.query.startswith("v=") or path.startswith("/static/shared/fonts/"))
        except HTTPError as e:
            self._send(e.status, json.dumps({"error": e.message}, ensure_ascii=False), "application/json; charset=utf-8")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            traceback.print_exc()
            try:
                self._send(500, json.dumps({"error": "خطأ في الخادم | Server error"}, ensure_ascii=False), "application/json; charset=utf-8")
            except Exception:
                pass

    def api(self, method, path, query):
        fn, auth, params = match(method, path)
        if fn is None:
            raise HTTPError(405 if params else 404, "غير موجود | Not found")
        body = self._body() if method in ("POST", "PUT", "DELETE") else b""
        req = Req(method, path, query, self.headers, body, self.client_ip())
        req.params = params
        if method != "GET" and auth != "bridge" and self.headers.get("X-Requested-With") != "malfa":
            raise HTTPError(403, "طلب مرفوض | Request refused")
        authenticate(req, auth, path)
        try:
            res = fn(req)
            if auth == "admin" and isinstance(res, dict) and res.get("retro") and req.user["role"] == "supervisor":
                res["retro"] = []       # what one day is worth tells him the salary
        except (ValueError, KeyError, TypeError) as ex:
            if isinstance(ex, HTTPError):
                raise
            traceback.print_exc()
            raise HTTPError(400, "طلب غير صالح | Invalid request") from None
        if isinstance(res, Response):
            extra = dict(res.headers)
            extra["Cache-Control"] = "no-store"
            return self._send(res.status, res.body, res.content_type, extra, req.set_cookies)
        if method != "GET":
            push.wake()
        self._send(200, json.dumps(res, ensure_ascii=False, default=str), "application/json; charset=utf-8",
                   {"Cache-Control": "no-store"}, req.set_cookies)

    def static(self, path, versioned=False):
        if path in ("/", "/index.html", "/admin", "/admin/"):
            # Phone location (punching from the employee site) only works on https. When the host's proxy says the page
            # came over plain http, send the browser to the https address. Device traffic (/iclock) is never redirected.
            host = self.headers.get("Host") or ""
            if (self.headers.get("X-Forwarded-Proto") or "").lower() == "http" and re.fullmatch(r"[A-Za-z0-9.\-]+(:\d+)?", host) \
                    and host.split(":")[0] not in ("localhost", "127.0.0.1"):
                return self._send(302, "", "text/plain", {"Location": f"https://{host.split(':')[0]}{path}", "Cache-Control": "no-store"})
        if path in ("/", "/index.html"):
            rel = "portal/index.html"
        elif path in ("/admin", "/admin/"):
            rel = "admin/index.html"
        elif path == "/sw.js":          # it has to live at the top of the site to serve both pages
            rel = "shared/sw.js"
        elif path.startswith("/static/"):
            rel = path[len("/static/"):]
        else:
            raise HTTPError(404, "غير موجود")
        full = os.path.normpath(os.path.join(STATIC, rel))
        if not full.startswith(STATIC + os.sep) or not os.path.isfile(full):
            raise HTTPError(404, "غير موجود")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as fh:
            data = fh.read()
        cache = "public, max-age=31536000, immutable" if versioned else "public, max-age=300"
        if path == "/sw.js":
            cache = "no-cache"
        if full.endswith(".html"):
            # Each file's address carries its version, so after an update a phone never mixes old and new files.
            cache = "no-cache"
            data = re.sub(rb'"(/static/[^"?]+\.(?:js|css))"', lambda m: b'"' + m[1] + b"?v=" + file_version(m[1]) + b'"', data)
        extra = {"Cache-Control": cache}
        if "charset" in ctype and len(data) > 1400 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            data = gzipped(data)
            extra.update({"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
        self._send(200, data, ctype, extra)


@functools.lru_cache(maxsize=24)
def gzipped(data):
    """The scripts are a quarter of a megabyte as written and a quarter of that on the wire: a phone on 4G opens the site at once."""
    return gzip.compress(data, 6, mtime=0)


class AdmsHandler(Handler):
    adms_only = True
    timeout = 20


class BoundedServer(ThreadingHTTPServer):
    """Caps concurrent connections so a flood cannot exhaust threads or file handles."""
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, addr, handler, max_conn=96):
        super().__init__(addr, handler)
        self._slots = threading.BoundedSemaphore(max_conn)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            try:
                request.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            request.close()
            return
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


def ensure_admin():
    if db.q1("SELECT id FROM admins LIMIT 1"):
        return
    user = os.environ.get("MALFA_ADMIN_USER", "admin").lower()
    pw = os.environ.get("MALFA_ADMIN_PASSWORD") or security.random_password()
    db.x("INSERT INTO admins(username, name, pass_hash, role, must_change, created_at) VALUES (?,?,?,?,?,?)",
         (user, "المدير", security.hash_secret(pw), "owner", 1, db.now_s()))
    note = os.path.join(db.DATA_DIR, "FIRST_LOGIN.txt")
    with open(os.open(note, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
        fh.write(f"Malfa HR first login\nusername: {user}\npassword: {pw}\n"
                 "You will be asked to change the password on first login. Delete this file afterwards.\n")
    print(f"\n  First admin created. username: {user}  password: {pw}\n  (also saved in {note})\n", flush=True)


def daily_maintenance():
    """Daily backup (database + uploads), session clean-up, and ending employees whose last day has passed."""
    folder = os.path.join(db.DATA_DIR, "backups")
    os.makedirs(folder, exist_ok=True)
    name = os.path.join(folder, f"malfa_hr-{db.now().strftime('%Y%m%d')}.sqlite3")
    if not os.path.exists(name):
        src = sqlite3.connect(db.DB_PATH)
        dst = sqlite3.connect(name)
        src.backup(dst)
        dst.close()
        src.close()
        files = sorted(f for f in os.listdir(folder) if f.endswith(".sqlite3"))
        for old in files[:-21]:
            os.remove(os.path.join(folder, old))
    uploads_zip = os.path.join(folder, f"uploads-{db.now().strftime('%Y%m%d')}.zip")
    if os.path.isdir(db.UPLOAD_DIR) and not os.path.exists(uploads_zip) and os.listdir(db.UPLOAD_DIR):
        import shutil
        shutil.make_archive(uploads_zip[:-4], "zip", db.UPLOAD_DIR)
        zips = sorted(f for f in os.listdir(folder) if f.startswith("uploads-"))
        for old in zips[:-7]:
            os.remove(os.path.join(folder, old))
    security.purge_sessions()
    # Employees whose last working day has passed leave the board and the employee site.
    db.x("UPDATE employees SET status='inactive' WHERE status='active' AND end_date IS NOT NULL AND end_date <> '' AND end_date < ?",
         (db.today().isoformat(),))


def backup_loop():
    while True:
        try:
            daily_maintenance()
        except Exception:
            traceback.print_exc()
        time.sleep(3600)


def serve(host="0.0.0.0", port=8000, adms_port=8081, adms_host=None):
    db.init()
    ensure_admin()
    threading.Thread(target=backup_loop, daemon=True).start()
    servers = [BoundedServer((host, port), Handler, 128)]
    if adms_port:
        servers.append(BoundedServer((adms_host or host, adms_port), AdmsHandler, 32))
    for srv in servers[1:]:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"Malfa HR running: web http://{host}:{port}  |  ZK ADMS http://{adms_host or host}:{adms_port}", flush=True)
    try:
        servers[0].serve_forever()
    except KeyboardInterrupt:
        pass
