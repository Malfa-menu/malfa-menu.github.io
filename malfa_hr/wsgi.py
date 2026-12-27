"""WSGI entry point, for hosts that run Python web apps behind their own web server (PythonAnywhere and the like).

The host's WSGI file only needs:
    import os, sys
    os.environ["MALFA_DATA_DIR"] = "/home/<user>/malfa-data"
    sys.path.insert(0, "/home/<user>/malfa-hr")
    from malfa_hr.wsgi import application

Requests go through the same handler code as the built-in server (routes, auth, CSRF, static files, ZK /iclock).
"""
import os
import threading
import time
from http import HTTPStatus
from urllib.parse import quote

from . import db, push, server

os.environ.setdefault("MALFA_TRUST_PROXY", "1")      # the host's proxy puts the real client in X-Forwarded-For
os.environ.setdefault("MALFA_QUIET", "1")
os.environ.setdefault("MALFA_HTTPS_REDIRECT", "1")  # pages opened over plain http go to https (phone location needs it)


class _Headers(dict):
    """Request headers from the WSGI environ, looked up case-insensitively."""

    def __init__(self, environ):
        super().__init__()
        for k, v in environ.items():
            if k.startswith("HTTP_"):
                self[k[5:].replace("_", "-").title()] = v
        if environ.get("CONTENT_TYPE"):
            self["Content-Type"] = environ["CONTENT_TYPE"]
        if environ.get("CONTENT_LENGTH"):
            self["Content-Length"] = environ["CONTENT_LENGTH"]
        if "X-Forwarded-Proto" not in self and (environ.get("wsgi.url_scheme") == "https" or environ.get("HTTPS") in ("on", "1")):
            self["X-Forwarded-Proto"] = "https"
        elif "X-Forwarded-Proto" not in self and environ.get("wsgi.url_scheme") == "http" and os.environ.get("MALFA_HTTPS_REDIRECT") == "1":
            self["X-Forwarded-Proto"] = "http"

    def get(self, key, default=None):
        return super().get(key.title(), default)

    def __getitem__(self, key):
        return super().__getitem__(key.title())

    def __contains__(self, key):
        return super().__contains__(key.title())


class _WSGIHandler(server.Handler):
    """server.Handler without a socket: input from the environ, output collected for start_response."""

    def __init__(self, environ):  # deliberately skips BaseHTTPRequestHandler.__init__
        self.environ = environ
        self.command = environ.get("REQUEST_METHOD", "GET").upper()
        raw = environ.get("REQUEST_URI") or environ.get("RAW_URI")
        if not raw:
            raw = quote(environ.get("PATH_INFO") or "/")
            if environ.get("QUERY_STRING"):
                raw += "?" + environ["QUERY_STRING"]
        self.path = raw
        self.headers = _Headers(environ)
        self.rfile = environ["wsgi.input"]
        self.client_address = (environ.get("REMOTE_ADDR") or "", 0)
        self.result = (500, [("Content-Type", "text/plain")], b"")

    def log_message(self, fmt, *args):
        pass

    def _send(self, status, body, ctype, extra=None, cookies=()):
        if isinstance(body, str):
            body = body.encode("utf-8")
        headers = [("Content-Type", ctype), ("Content-Length", str(len(body)))]
        if not self.adms_only:
            headers += list(server.SECURITY_HEADERS.items())
            if (self.headers.get("X-Forwarded-Proto") or "").lower() == "https":
                headers.append(("Strict-Transport-Security", "max-age=31536000"))
        headers += list((extra or {}).items())
        headers += [("Set-Cookie", c) for c in cookies]
        self.result = (status, headers, b"" if self.command == "HEAD" else body)


class _Answer(list):
    """The body of an answer. The host calls close() once it has gone out: such hosts have no background threads, so phones are told then."""

    def close(self):
        if push.due():
            push.run()


_init_lock = threading.Lock()
_ready = False
_last_maintenance = 0.0


def _startup():
    global _ready
    with _init_lock:
        if not _ready:
            db.init()
            server.ensure_admin()
            _ready = True


def application(environ, start_response):
    global _last_maintenance
    _startup()
    h = _WSGIHandler(environ)
    try:
        if h.command in ("GET", "HEAD", "POST", "PUT", "DELETE"):
            h.dispatch("GET" if h.command == "HEAD" else h.command)
        else:
            h._send(405, "Method not allowed", "text/plain")
        # No background threads on such hosts: the daily maintenance runs on the first request of each hour.
        if time.time() - _last_maintenance > 3600:
            _last_maintenance = time.time()
            try:
                server.daily_maintenance()
            except Exception:
                import traceback
                traceback.print_exc()
    finally:
        db.reset_connection()
    status, headers, body = h.result
    try:
        phrase = HTTPStatus(status).phrase
    except ValueError:
        phrase = ""
    start_response(f"{status} {phrase}".strip(), headers)
    return _Answer([body])
