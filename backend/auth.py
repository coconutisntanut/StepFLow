"""Accounts: sign up, log in, roles. Stored in the same SQLite database as the research data (stepflow.db)."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import time

from config import STAFF_CODE

from config import DB_PATH as DB
ITER = 200_000
MAX_FAILS, LOCK_SECONDS = 5, 300
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
        pw_hash TEXT NOT NULL, role TEXT NOT NULL, participant_id INTEGER, active INTEGER NOT NULL DEFAULT 1,
        fails INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0, created REAL NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS prefs (user_id INTEGER PRIMARY KEY, theme TEXT NOT NULL DEFAULT 'light')""")
    con.execute("""CREATE TABLE IF NOT EXISTS recordings (user_id INTEGER PRIMARY KEY, payload TEXT NOT NULL, created REAL NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS resets (email TEXT PRIMARY KEY, code_hash TEXT NOT NULL,
        expires REAL NOT NULL, tries INTEGER NOT NULL DEFAULT 0)""")
    return con


def _hash(pw: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, ITER)
    return f"{salt.hex()}${dk.hex()}"


def _check(pw: str, stored: str) -> bool:
    salt, dk = stored.split("$")
    return hmac.compare_digest(_hash(pw, bytes.fromhex(salt)).split("$")[1], dk)


def password_problem(pw: str) -> str | None:
    if len(pw) < 8:
        return "Password must be at least 8 characters."
    if not (re.search(r"[A-Za-z]", pw) and re.search(r"\d", pw)):
        return "Password must contain letters and numbers."
    return None


def create_user(username: str, email: str, password: str, confirm: str, staff_code: str = "") -> tuple[bool, str]:
    """Everyone signs up the same way. A correct staff code makes an admin account, otherwise it is a participant account."""
    username, email = username.strip(), email.strip().lower()
    if len(username) < 2:
        return False, "Please enter a username."
    if not EMAIL_RE.match(email):
        return False, "Please enter a valid email address."
    if (p := password_problem(password)):
        return False, p
    if password != confirm:
        return False, "The two passwords do not match."
    is_staff = bool(staff_code.strip())
    if is_staff and not hmac.compare_digest(staff_code.strip(), STAFF_CODE):
        return False, "That staff access code is not correct."
    with _db() as con:
        if con.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            return False, "An account with this email already exists."
        con.execute("INSERT INTO users(username,email,pw_hash,role,participant_id,created) VALUES(?,?,?,?,?,?)",
                    (username, email, _hash(password), "admin" if is_staff else "participant", None, time.time()))
    return True, "Account created. You can sign in now."


def get_user(user_id: int) -> dict | None:
    with _db() as con:
        r = con.execute("SELECT id, username, email, role, participant_id, active FROM users WHERE id=?", (user_id,)).fetchone()
    return dict(r) if r else None


def set_participant(user_id: int, participant_id: int | None, known_ids: list[int] | None = None) -> tuple[bool, str]:
    """Admin links a participant account to a screening result (or unlinks it with None)."""
    if participant_id is not None:
        if known_ids is not None and participant_id not in known_ids:
            return False, "That participant ID is not in the cohort."
        with _db() as con:
            other = con.execute("SELECT username FROM users WHERE participant_id=? AND id<>?", (participant_id, user_id)).fetchone()
        if other:
            return False, f"Participant {participant_id} is already linked to {other['username']}."
    with _db() as con:
        con.execute("UPDATE users SET participant_id=? WHERE id=? AND role='participant'", (participant_id, user_id))
    return True, "Saved."


def authenticate(email: str, password: str) -> tuple[dict | None, str]:
    email = email.strip().lower()
    with _db() as con:
        u = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if u is None:
            _hash(password)
            return None, "Incorrect email or password."
        if not u["active"]:
            return None, "This account has been deactivated. Contact the research team."
        if u["locked_until"] > time.time():
            mins = int((u["locked_until"] - time.time()) // 60) + 1
            return None, f"Too many attempts. Try again in about {mins} min."
        if not _check(password, u["pw_hash"]):
            fails = u["fails"] + 1
            lock = time.time() + LOCK_SECONDS if fails >= MAX_FAILS else 0
            con.execute("UPDATE users SET fails=?, locked_until=? WHERE id=?", (0 if lock else fails, lock, u["id"]))
            return None, "Incorrect email or password."
        con.execute("UPDATE users SET fails=0, locked_until=0 WHERE id=?", (u["id"],))
    return {k: u[k] for k in ("id", "username", "email", "role", "participant_id")}, ""


def list_users() -> list[dict]:
    with _db() as con:
        return [dict(r) for r in con.execute(
            "SELECT id, username, email, role, participant_id, active, created FROM users ORDER BY id")]


def set_active(user_id: int, active: bool) -> None:
    with _db() as con:
        con.execute("UPDATE users SET active=? WHERE id=?", (int(active), user_id))


def reset_password(user_id: int) -> str:
    temp = secrets.token_urlsafe(6) + "7a"
    with _db() as con:
        con.execute("UPDATE users SET pw_hash=?, fails=0, locked_until=0 WHERE id=?", (_hash(temp), user_id))
    return temp


RESET_MINUTES, RESET_TRIES = 15, 5
RESEND_SECONDS = 60   # a new reset code can be requested once a minute


def reset_wait(email: str) -> int:
    """Seconds left before another reset code may be sent to this email (0 = allowed now)."""
    email = email.strip().lower()
    with _db() as con:
        r = con.execute("SELECT expires FROM resets WHERE email=?", (email,)).fetchone()
    if r is None:
        return 0
    sent_at = r["expires"] - RESET_MINUTES * 60
    return max(0, int(RESEND_SECONDS - (time.time() - sent_at)))

def request_reset(email: str) -> str | None:
    """Makes a 6-digit code (valid 15 minutes) if the email has an active account. Returns the code, or None."""
    email = email.strip().lower()
    with _db() as con:
        u = con.execute("SELECT active FROM users WHERE email=?", (email,)).fetchone()
        if u is None or not u["active"]:
            return None
        code = f"{secrets.randbelow(1_000_000):06d}"
        con.execute("INSERT OR REPLACE INTO resets(email, code_hash, expires, tries) VALUES(?,?,?,0)",
                    (email, _hash(code), time.time() + RESET_MINUTES * 60))
    return code


def confirm_reset(email: str, code: str, new_pw: str, confirm: str) -> tuple[bool, str]:
    email = email.strip().lower()
    if (p := password_problem(new_pw)):
        return False, p
    if new_pw != confirm:
        return False, "The two passwords do not match."
    with _db() as con:
        r = con.execute("SELECT * FROM resets WHERE email=?", (email,)).fetchone()
        if r is None or r["expires"] < time.time():
            return False, "That code has expired. Request a new one."
        if r["tries"] >= RESET_TRIES:
            con.execute("DELETE FROM resets WHERE email=?", (email,))
            return False, "Too many wrong codes. Request a new one."
        if not _check(code.strip(), r["code_hash"]):
            con.execute("UPDATE resets SET tries=tries+1 WHERE email=?", (email,))
            return False, "That code is not correct."
        con.execute("UPDATE users SET pw_hash=?, fails=0, locked_until=0 WHERE email=?", (_hash(new_pw), email))
        con.execute("DELETE FROM resets WHERE email=?", (email,))
    return True, "Password changed. You can sign in now."


def get_theme(user_id: int) -> str:
    with _db() as con:
        r = con.execute("SELECT theme FROM prefs WHERE user_id=?", (user_id,)).fetchone()
    return r["theme"] if r else "light"


def set_theme(user_id: int, theme: str) -> None:
    with _db() as con:
        con.execute("INSERT OR REPLACE INTO prefs(user_id, theme) VALUES(?,?)", (user_id, "dark" if theme == "dark" else "light"))
