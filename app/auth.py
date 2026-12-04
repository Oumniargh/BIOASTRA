# app/auth.py
"""Passwords, login sessions and the role checks used by every protected endpoint.

- Passwords: PBKDF2-HMAC-SHA256 with a random salt (standard library only, nothing to install).
- Sessions: a random token is sent to the browser; the database only keeps its SHA-256 hash,
  so a leaked database file cannot be used to log in.
- The frontend sends the token as   Authorization: Bearer <token>.
"""
import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import config, db

STAFF_ROLES = ("medical", "admin")


# ---------- passwords ----------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    iterations = config.PASSWORD_HASH_ITERATIONS
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


_dummy_hash: str | None = None


def burn_time_like_a_real_check(password: str) -> None:
    """Called when the username does not exist, so "unknown user" and "wrong password" take the same time."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("not-a-real-password")
    verify_password(password, _dummy_hash)


# ---------- sessions ----------

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (_iso(now),))   # tidy up old ones
    conn.execute("INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                 (_hash_token(token), user_id, _iso(now), _iso(now + timedelta(hours=config.SESSION_HOURS))))
    conn.commit()
    return token


def end_session(conn: sqlite3.Connection, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))
    conn.commit()


def end_all_sessions_of(conn: sqlite3.Connection, user_id: int) -> None:
    conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    conn.commit()


def public_user(row) -> dict:
    """The user object the frontend gets. Never contains the password hash."""
    return {"username": row["username"], "name": row["name"], "role": row["role"],
            "astronaut_id": row["astronaut_id"]}


# ---------- FastAPI dependencies ----------

_bearer = HTTPBearer(auto_error=False)


def bearer_token(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Sign in required.")
    return credentials.credentials


def current_user(token: str = Depends(bearer_token), conn: sqlite3.Connection = Depends(db.get_db)):
    """The signed-in user, or a 401. Deactivated users and expired sessions are rejected here."""
    row = conn.execute(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash = ? AND s.expires_at > ? AND u.active = 1",
        (_hash_token(token), db.now_iso())).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Your session has expired. Sign in again.")
    return row


def require_roles(*roles: str):
    """Use as   user = Depends(require_roles("admin"))   to protect an endpoint by role."""
    def check(user=Depends(current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Your role can't do this.")
        return user
    return check


def ensure_can_read_astronaut(user, astronaut_id: str) -> None:
    """Staff may read any astronaut; an astronaut may only read their own data."""
    if user["role"] in STAFF_ROLES:
        return
    if user["role"] == "astronaut" and user["astronaut_id"] == astronaut_id:
        return
    raise HTTPException(status_code=403, detail="You can only see your own health data.")
