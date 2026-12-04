"""Communications link and delay-tolerant packet queue endpoints."""
import sqlite3
from fastapi import APIRouter, Depends
from app import auth, db

router = APIRouter(prefix="/api/comms", tags=["communications"], dependencies=[Depends(auth.current_user)])


@router.get("/link")
def get_link():
    # The frontend enriches this baseline with live DSN/NOAA information.
    # Until a mission-link simulator is connected, report a delayed Mars link.
    return {
        "state": "delayed",
        "one_way_min": 22,
        "next_window_in_min": 0,
        "blackout_ends_in_min": None,
    }


@router.get("/queue")
def get_queue(conn: sqlite3.Connection = Depends(db.get_db)):
    rows = conn.execute(
        "SELECT id, priority, sender, created_at, status, attempts "
        "FROM packets ORDER BY CASE priority WHEN 'critical' THEN 0 ELSE 1 END, created_at"
    ).fetchall()
    queued = []
    delivered = []
    for row in rows:
        packet = dict(row)
        if packet["status"] == "delivered":
            delivered.append(packet)
        else:
            queued.append(packet)
    return {"queue": queued, "delivered": delivered, "dropped_duplicates": 0}
