"""Alert acknowledgement endpoints."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app import auth, db

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.post("/{alert_id}/ack")
def acknowledge_alert(
    alert_id: int,
    user=Depends(auth.require_roles("medical", "admin")),
    conn: sqlite3.Connection = Depends(db.get_db),
):
    row = conn.execute(
        "SELECT id, astronaut_id, level, created_at, acked_by, acked_at FROM alerts WHERE id = ?",
        (alert_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    if row["acked_at"] is None:
        conn.execute(
            "UPDATE alerts SET acked_by = ?, acked_at = ? WHERE id = ? AND acked_at IS NULL",
            (user["name"], db.now_iso(), alert_id),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, astronaut_id, level, created_at, acked_by, acked_at FROM alerts WHERE id = ?",
            (alert_id,),
        ).fetchone()
    return dict(row)
