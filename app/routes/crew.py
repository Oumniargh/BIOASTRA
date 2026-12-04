"""Crew roster and individual astronaut profile endpoints."""
import json
import sqlite3
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app import auth, db
from app.services.crew_data import get_crew_snapshot, get_crew_profile_data

router = APIRouter(prefix="/api/crew", tags=["crew"])

class NotesUpdate(BaseModel):
    notes: str = Field(max_length=5000)

def _attending_for(conn: sqlite3.Connection, astronaut_id: str):
    row = conn.execute(
        "SELECT assigned_by, COUNT(*) AS open_actions, MIN(created_at) AS since FROM tasks "
        "WHERE astronaut_id = ? AND status = 'open' AND assigned_by != 'System' "
        "GROUP BY assigned_by ORDER BY MAX(created_at) DESC LIMIT 1", (astronaut_id,)
    ).fetchone()
    return None if row is None else {"name": row["assigned_by"], "open_actions": row["open_actions"], "since": row["since"]}

@router.get("")
def list_crew(user=Depends(auth.current_user), conn: sqlite3.Connection = Depends(db.get_db)):
    try:
        health = get_crew_snapshot()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    astronauts = conn.execute("SELECT id, name, role FROM astronauts ORDER BY id").fetchall()
    if user["role"] == "astronaut":
        astronauts = [row for row in astronauts if row["id"] == user["astronaut_id"]]
    result = []
    for astronaut in astronauts:
        current = health.get(astronaut["id"])
        if current is None:
            continue
        count = conn.execute("SELECT COUNT(*) FROM alerts WHERE astronaut_id=? AND level='critical' AND acked_at IS NULL", (astronaut["id"],)).fetchone()[0]
        result.append({"id": astronaut["id"], "name": astronaut["name"], "role": astronaut["role"], **current,
                       "unacked_critical": count, "attending": _attending_for(conn, astronaut["id"])})
    return result

@router.get("/{astronaut_id}")
def get_astronaut(astronaut_id: str, user=Depends(auth.current_user), conn: sqlite3.Connection = Depends(db.get_db)):
    auth.ensure_can_read_astronaut(user, astronaut_id)
    row = conn.execute("SELECT * FROM astronauts WHERE id=?", (astronaut_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Astronaut not found.")
    try:
        health = get_crew_profile_data(astronaut_id)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if health is None:
        raise HTTPException(status_code=404, detail="No biometric history found for this astronaut.")
    check = conn.execute("SELECT at, feeling, symptoms, note FROM checkins WHERE astronaut_id=? ORDER BY at DESC, id DESC LIMIT 1", (astronaut_id,)).fetchone()
    checkin = None
    if check:
        try: symptoms = json.loads(check["symptoms"] or "[]")
        except (TypeError, ValueError): symptoms = []
        checkin = {"at": check["at"], "feeling": check["feeling"], "symptoms": symptoms, "note": check["note"]}
    alerts = conn.execute("SELECT id, level, created_at, acked_by FROM alerts WHERE astronaut_id=? ORDER BY created_at DESC, id DESC LIMIT 100", (astronaut_id,)).fetchall()
    return {"id": row["id"], "name": row["name"], "role": row["role"], **health,
            "file": {"age": row["age"], "blood": row["blood_type"], "allergies": row["allergies"] or "Not recorded", "notes": row["notes"] or ""},
            "checkin": checkin, "alerts": [dict(a) for a in alerts]}

@router.patch("/{astronaut_id}/notes")
def update_notes(astronaut_id: str, body: NotesUpdate, user=Depends(auth.require_roles("medical", "admin")), conn: sqlite3.Connection = Depends(db.get_db)):
    row = conn.execute("SELECT id FROM astronauts WHERE id=?", (astronaut_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Astronaut not found.")
    conn.execute("UPDATE astronauts SET notes=? WHERE id=?", (body.notes, astronaut_id))
    conn.commit()
    return {"ok": True, "notes": body.notes}
