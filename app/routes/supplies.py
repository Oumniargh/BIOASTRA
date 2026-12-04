"""Ship inventory, usage log and astronaut task endpoints."""
import json
import sqlite3
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app import auth, db

router = APIRouter(tags=["supplies"])


class UsedSupply(BaseModel):
    item: str = Field(min_length=1, max_length=100)
    qty: int = Field(gt=0)


class UseSuppliesBody(BaseModel):
    astronaut_id: str
    used: List[UsedSupply] = []


class CompleteTaskBody(BaseModel):
    used: List[UsedSupply] = []


def _can_act_for(user, astronaut_id: str):
    auth.ensure_can_read_astronaut(user, astronaut_id)


def _record_usage(conn, astronaut_id, used, protocol=None, task_id=None):
    # Validate the whole request before changing any stock.
    checked = []
    for entry in used:
        item, qty = entry.item, entry.qty
        row = conn.execute("SELECT remaining FROM inventory WHERE item = ?", (item,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"Unknown supply: {item}.")
        if qty > row["remaining"]:
            raise HTTPException(status_code=400, detail=f"Only {row['remaining']} {item.replace('_', ' ')} left. You entered {qty}.")
        checked.append((item, qty))

    for item, qty in checked:
        conn.execute("UPDATE inventory SET remaining = remaining - ? WHERE item = ?", (qty, item))
        conn.execute(
            "INSERT INTO usage_log (at, astronaut_id, item, qty, protocol, task_id) VALUES (?, ?, ?, ?, ?, ?)",
            (db.now_iso(), astronaut_id, item, qty, protocol, task_id),
        )
    conn.commit()
    return {"ok": True, "removed": [{"item": item, "qty": qty} for item, qty in checked]}


@router.get("/api/inventory")
def get_inventory(user=Depends(auth.current_user), conn: sqlite3.Connection = Depends(db.get_db)):
    rows = conn.execute("SELECT item, remaining, total, linked FROM inventory ORDER BY item").fetchall()
    return [{**dict(row), "linked": bool(row["linked"])} for row in rows]


@router.get("/api/supplies/usage")
def get_usage(user=Depends(auth.current_user), conn: sqlite3.Connection = Depends(db.get_db)):
    rows = conn.execute(
        "SELECT l.id, l.at, l.astronaut_id, a.name, l.item, l.qty, l.protocol, l.task_id "
        "FROM usage_log l JOIN astronauts a ON a.id = l.astronaut_id ORDER BY l.id DESC LIMIT 200"
    ).fetchall()
    return [{"id": row["id"], "at": row["at"], "astronaut_id": row["astronaut_id"],
             "name": row["name"], "item": row["item"], "qty": row["qty"],
             "protocol": row["protocol"], "task_id": row["task_id"]} for row in rows]


@router.post("/api/supplies/use")
def log_use(body: UseSuppliesBody, user=Depends(auth.current_user), conn: sqlite3.Connection = Depends(db.get_db)):
    _can_act_for(user, body.astronaut_id)
    return _record_usage(conn, body.astronaut_id, body.used)


@router.get("/api/crew/{astronaut_id}/tasks")
def get_tasks(astronaut_id: str, user=Depends(auth.current_user), conn: sqlite3.Connection = Depends(db.get_db)):
    _can_act_for(user, astronaut_id)
    rows = conn.execute(
        "SELECT id, astronaut_id, protocol, label, how, why, status, assigned_by, note, created_at, done_at "
        "FROM tasks WHERE astronaut_id = ? ORDER BY CASE status WHEN 'open' THEN 0 ELSE 1 END, created_at DESC",
        (astronaut_id,),
    ).fetchall()
    result = []
    for row in rows:
        supplies = conn.execute("SELECT item, needed FROM task_supplies WHERE task_id = ? ORDER BY item", (row["id"],)).fetchall()
        result.append({**dict(row), "supplies": [dict(s) for s in supplies]})
    return result


@router.post("/api/tasks/{task_id}/complete")
def complete_task(task_id: int, body: CompleteTaskBody, user=Depends(auth.current_user), conn: sqlite3.Connection = Depends(db.get_db)):
    task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    _can_act_for(user, task["astronaut_id"])
    if task["status"] == "done":
        raise HTTPException(status_code=409, detail="This task is already done.")
    result = _record_usage(conn, task["astronaut_id"], body.used, task["protocol"], task_id)
    conn.execute("UPDATE tasks SET status = 'done', done_at = ? WHERE id = ?", (db.now_iso(), task_id))
    conn.commit()
    return {**result, "task_id": task_id, "status": "done"}
