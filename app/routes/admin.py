# app/routes/admin.py
"""Account management (admin only). Matches what the Accounts page of the frontend calls."""
import re
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from app import auth, config, db

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(auth.require_roles("admin"))])


class NewUser(BaseModel):
    username: str
    name: str = Field(min_length=1, max_length=80)
    role: Literal["medical", "admin"]
    password: str = Field(min_length=config.MIN_PASSWORD_LENGTH, max_length=128)

    @field_validator("username")
    @classmethod
    def clean_username(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.fullmatch(r"[a-z0-9._-]{3,32}", v):
            raise ValueError("must be 3 to 32 characters: letters, digits, dot, dash or underscore")
        return v


def _list_users(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT username, name, role, astronaut_id, active FROM users ORDER BY role, username").fetchall()
    return [{**dict(r), "active": bool(r["active"])} for r in rows]


@router.get("/users")
def list_users(conn: sqlite3.Connection = Depends(db.get_db)):
    return _list_users(conn)


@router.post("/users")
def create_user(body: NewUser, conn: sqlite3.Connection = Depends(db.get_db)):
    if conn.execute("SELECT 1 FROM users WHERE username = ?", (body.username,)).fetchone():
        raise HTTPException(status_code=409, detail="That username is taken.")
    conn.execute("INSERT INTO users (username, name, role, password_hash, active, created_at) VALUES (?, ?, ?, ?, 1, ?)",
                 (body.username, body.name.strip(), body.role, auth.hash_password(body.password), db.now_iso()))
    conn.commit()
    return _list_users(conn)


@router.post("/users/{username}/toggle")
def toggle_user(username: str, admin=Depends(auth.current_user), conn: sqlite3.Connection = Depends(db.get_db)):
    row = conn.execute("SELECT id, active FROM users WHERE username = ?", (username,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="No such account.")
    if username == admin["username"]:
        raise HTTPException(status_code=400, detail="You can't deactivate your own account.")
    conn.execute("UPDATE users SET active = ? WHERE id = ?", (0 if row["active"] else 1, row["id"]))
    conn.commit()
    if row["active"]:                       # just deactivated: kick them out right away
        auth.end_all_sessions_of(conn, row["id"])
    return _list_users(conn)
