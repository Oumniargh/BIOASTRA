# app/routes/auth.py
import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app import auth, db

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginBody(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginBody, conn: sqlite3.Connection = Depends(db.get_db)):
    """Returns {token, user}. The same message is used for an unknown user, a wrong password and a deactivated account."""
    row = conn.execute("SELECT * FROM users WHERE username = ?", (body.username.strip().lower(),)).fetchone()
    if row is None:
        auth.burn_time_like_a_real_check(body.password)
    elif not (auth.verify_password(body.password, row["password_hash"]) and row["active"]):
        row = None
    if row is None:
        raise HTTPException(status_code=401, detail="Wrong username or password.")
    return {"token": auth.create_session(conn, row["id"]), "user": auth.public_user(row)}


@router.get("/me")
def me(user=Depends(auth.current_user)):
    return auth.public_user(user)


@router.post("/logout")
def logout(token: str = Depends(auth.bearer_token), user=Depends(auth.current_user),
           conn: sqlite3.Connection = Depends(db.get_db)):
    auth.end_session(conn, token)
    return {"ok": True}
