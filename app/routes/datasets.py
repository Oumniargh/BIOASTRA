"""Admin-only upload and selection of the biometrics dataset used by crew replay."""
from collections import defaultdict
import sqlite3

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app import auth, db
from app.services import scenario_state
from app.services.crew_data import clear_crew_snapshot_cache, get_replayed_status_history
from app.services.dataset_service import (
    MAX_DATASET_BYTES,
    get_active_dataset_info,
    import_biometrics_csv,
    restore_bundled_dataset,
)
from app.services.monitor import FleetMonitor
from app.services.planner_service import PlannerService, get_planner_service
from app.services.state_store import save_fleet_state

router = APIRouter(
    prefix="/api/datasets",
    tags=["datasets"],
    dependencies=[Depends(auth.require_roles("admin"))],
)


def _refresh_dataset_state(service: PlannerService, conn: sqlite3.Connection) -> None:
    """Drop the old demo run and replay the newly selected file into the shared detector."""
    run = scenario_state.reset()
    if run:
        if run.get("alert_id") is not None:
            conn.execute("DELETE FROM alerts WHERE id = ?", (run["alert_id"],))
        if run.get("packet_id") is not None:
            conn.execute("DELETE FROM packets WHERE id = ?", (run["packet_id"],))
        conn.commit()
    service.clock.reset()

    detector = service.detector
    if not all(hasattr(detector, key) for key in ("fleet", "history", "state_file")):
        return
    clear_crew_snapshot_cache()
    detector.fleet = FleetMonitor()
    detector.history = defaultdict(list, get_replayed_status_history())
    save_fleet_state(detector.fleet, detector.state_file)


def _sync_roster(conn: sqlite3.Connection, metadata: dict) -> None:
    conn.executemany(
        "INSERT INTO astronauts (id, name, role) VALUES (?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET name = excluded.name, role = excluded.role",
        [(member["id"], member["name"], member["role"]) for member in metadata["crew_members"]],
    )
    conn.commit()


@router.get("/active")
def active_dataset():
    try:
        return get_active_dataset_info()
    except (OSError, ValueError, KeyError) as exc:
        raise HTTPException(status_code=503, detail="The active biometrics dataset could not be read.") from exc


@router.post("/import")
async def upload_dataset(
    file: UploadFile = File(...),
    conn: sqlite3.Connection = Depends(db.get_db),
    service: PlannerService = Depends(get_planner_service),
):
    content = await file.read(MAX_DATASET_BYTES + 1)
    if len(content) > MAX_DATASET_BYTES:
        raise HTTPException(status_code=413, detail="The CSV exceeds the 50 MB upload limit.")
    try:
        metadata = import_biometrics_csv(content, file.filename or "")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    _sync_roster(conn, metadata)
    clear_crew_snapshot_cache()
    _refresh_dataset_state(service, conn)
    return metadata


@router.post("/restore")
def restore_dataset(
    conn: sqlite3.Connection = Depends(db.get_db),
    service: PlannerService = Depends(get_planner_service),
):
    metadata = restore_bundled_dataset()
    _sync_roster(conn, metadata)
    clear_crew_snapshot_cache()
    _refresh_dataset_state(service, conn)
    return metadata
