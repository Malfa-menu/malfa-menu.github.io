"""Password hashing, sessions and login throttling."""
import hashlib
import hmac
import secrets
import threading
import time
from datetime import timedelta

from . import db

ITERATIONS = 240_000
SESSION_HOURS = {"admin": 12, "employee": 24 * 365}
# An employee signs in once on a phone: every visit pushes the year forward (at most once a day).
# Deactivating the employee or resetting their PIN still signs every device out.
RENEW_EVERY = {"employee": timedelta(days=1)}


def hash_secret(secret: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2${ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_secret(secret: str, stored: str) -> bool:
    if not stored or not secret:
        return False
    try:
        _, it, salt, dk = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(calc.hex(), dk)
    except (ValueError, TypeError):
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(kind: str, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    exp = db.now() + timedelta(hours=SESSION_HOURS[kind])
    db.x("INSERT INTO sessions(token_hash, kind, user_id, expires_at, created_at) VALUES (?,?,?,?,?)",
         (_token_hash(token), kind, user_id, exp.strftime("%Y-%m-%d %H:%M:%S"), db.now_s()))
    return token


def session_user(kind: str, token: str):
    if not token:
        return None
    r = db.q1("SELECT user_id, expires_at FROM sessions WHERE token_hash=? AND kind=?", (_token_hash(token), kind))
    if not r or r["expires_at"] < db.now_s():
        return None
    return r["user_id"]


def renew_session(kind: str, token: str) -> bool:
    """Push a used session's expiry forward. True when it moved, so the caller refreshes the cookie too."""
    if kind not in RENEW_EVERY or not token:
        return False
    r = db.q1("SELECT expires_at FROM sessions WHERE token_hash=? AND kind=?", (_token_hash(token), kind))
    new = db.now() + timedelta(hours=SESSION_HOURS[kind])
    if not r or new.strftime("%Y-%m-%d %H:%M:%S") < r["expires_at"]:
        return False
    from datetime import datetime
    if new - datetime.strptime(r["expires_at"], "%Y-%m-%d %H:%M:%S") < RENEW_EVERY[kind]:
        return False
    db.x("UPDATE sessions SET expires_at=? WHERE token_hash=?", (new.strftime("%Y-%m-%d %H:%M:%S"), _token_hash(token)))
    return True


def end_session(token: str):
    if token:
        db.x("DELETE FROM sessions WHERE token_hash=?", (_token_hash(token),))


def end_all_sessions(kind: str, user_id: int):
    db.x("DELETE FROM sessions WHERE kind=? AND user_id=?", (kind, user_id))
    db.x("DELETE FROM push_subs WHERE kind=? AND user_id=?", (kind, user_id))       # a signed-out phone gets no notifications either


def end_other_sessions(kind: str, user_id: int, keep_token: str):
    """After a password/PIN change: sign out every other device, keep this one."""
    db.x("DELETE FROM sessions WHERE kind=? AND user_id=? AND token_hash<>?", (kind, user_id, _token_hash(keep_token or "")))
    db.x("DELETE FROM push_subs WHERE kind=? AND user_id=?", (kind, user_id))       # this phone signs up again by itself right after


_DUMMY = None


def burn_time(secret: str):
    """Spend the same time as a real check, so response time does not reveal whether an account exists."""
    global _DUMMY
    if _DUMMY is None:
        _DUMMY = hash_secret("dummy-password")
    verify_secret(secret or "x", _DUMMY)


def purge_sessions():
    db.x("DELETE FROM sessions WHERE expires_at < ?", (db.now_s(),))


class Throttle:
    """`limit` failures within `window` seconds lock the key for `lock` seconds."""

    def __init__(self, limit=5, window=600, lock=900):
        self.limit, self.window, self.lock = limit, window, lock
        self.fails = {}
        self.locked = {}
        self.mu = threading.Lock()

    def blocked(self, key) -> int:
        with self.mu:
            until = self.locked.get(key, 0)
            left = int(until - time.time())
            return left if left > 0 else 0

    def fail(self, key):
        with self.mu:
            t = time.time()
            if len(self.fails) > 5000:  # forget stale entries
                self.fails = {k: v for k, v in self.fails.items() if v and t - v[-1] < self.window}
                self.locked = {k: v for k, v in self.locked.items() if v > t}
            arr = [x for x in self.fails.get(key, []) if t - x < self.window]
            arr.append(t)
            self.fails[key] = arr
            if len(arr) >= self.limit:
                self.locked[key] = t + self.lock
                self.fails[key] = []

    def left(self, key):
        """How many tries remain before the lock."""
        with self.mu:
            if self.locked.get(key, 0) > time.time():
                return 0
            return self.limit - len([x for x in self.fails.get(key, []) if time.time() - x < self.window])

    def ok(self, key):
        with self.mu:
            self.fails.pop(key, None)
            self.locked.pop(key, None)


throttle = Throttle()                         # per account: 5 failures / 10 min → 15 min lock
ip_throttle = Throttle(limit=20, window=600, lock=1800)  # per IP across all accounts


def random_pin(n=6) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(n))


def random_password() -> str:
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(14))
