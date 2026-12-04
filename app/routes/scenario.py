"""Admin-only demo scenario controls matching the frontend simulation page."""
import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app import auth, db
from app.services import scenario_state
from app.services.dataset_service import get_active_dataset_info
from app.services.planner_service import PlannerService, get_planner_service

router = APIRouter(
    prefix="/api/scenario",
    tags=["scenario"],
    dependencies=[Depends(auth.require_roles("admin"))],
)


class ScenarioInjection(BaseModel):
    scope: Literal["single", "dataset"] = "single"
    astronaut_id: str | None = None
    pattern: Literal["hr_up_hrv_down_sleep_loss"] = "hr_up_hrv_down_sleep_loss"
    during_blackout: bool = False


class TimeScale(BaseModel):
    factor: float


def _delete_run_events(conn: sqlite3.Connection, run: dict | None) -> None:
    if not run:
        return
    alert_ids = list((run.get("alert_ids") or {}).values())
    packet_ids = list((run.get("packet_ids") or {}).values())
    if run.get("alert_id") is not None:
        alert_ids.append(run["alert_id"])
    if run.get("packet_id") is not None:
        packet_ids.append(run["packet_id"])
    for alert_id in set(alert_ids):
        conn.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
    for packet_id in set(packet_ids):
        conn.execute("DELETE FROM packets WHERE id = ?", (packet_id,))
    conn.commit()


def _advance_events(conn: sqlite3.Connection, run: dict) -> None:
    astronaut_ids = run.get("astronaut_ids", [run["astronaut_id"]])
    alert_ids = dict(run.get("alert_ids") or {})
    packet_ids = dict(run.get("packet_ids") or {})

    if run["done"] >= 2:
        for astronaut_id in astronaut_ids:
            if astronaut_id not in alert_ids:
                cursor = conn.execute(
                    "INSERT INTO alerts (astronaut_id, level, created_at) VALUES (?, 'critical', ?)",
                    (astronaut_id, db.now_iso()),
                )
                alert_ids[astronaut_id] = cursor.lastrowid
        scenario_state.set_event_ids("alert_ids", alert_ids)
        run["alert_ids"] = alert_ids
    if run["done"] >= 6:
        for index, astronaut_id in enumerate(astronaut_ids, start=1):
            if astronaut_id not in packet_ids:
                packet_id = f"{run['id']}-P{index}"
                conn.execute(
                    "INSERT INTO packets (id, priority, sender, created_at, status, attempts) VALUES (?, 'critical', ?, ?, 'queued', 0)",
                    (packet_id, astronaut_id, db.now_iso()),
                )
                packet_ids[astronaut_id] = packet_id
        scenario_state.set_event_ids("packet_ids", packet_ids)
        run["packet_ids"] = packet_ids
    if run["done"] >= 9:
        for packet_id in packet_ids.values():
            conn.execute("UPDATE packets SET status = 'acked', attempts = 1 WHERE id = ?", (packet_id,))
        for alert_id in alert_ids.values():
            conn.execute(
                "UPDATE alerts SET acked_by = 'Earth', acked_at = COALESCE(acked_at, ?) WHERE id = ?",
                (db.now_iso(), alert_id),
            )
    conn.commit()


@router.post("/time-scale")
def set_time_scale(
    body: TimeScale,
    service: PlannerService = Depends(get_planner_service),
):
    try:
        service.clock.set_speed(body.factor)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"factor": service.clock.speed}


@router.post("/inject")
def inject_scenario(
    body: ScenarioInjection,
    service: PlannerService = Depends(get_planner_service),
    conn: sqlite3.Connection = Depends(db.get_db),
):
    if body.scope == "single":
        if not body.astronaut_id:
            raise HTTPException(status_code=422, detail="Choose an astronaut for a single-astronaut simulation.")
        astronaut_ids = [body.astronaut_id]
    else:
        try:
            astronaut_ids = get_active_dataset_info().get("crew_ids", [])
        except (OSError, ValueError, KeyError) as exc:
            raise HTTPException(status_code=503, detail="The active dataset could not be read.") from exc
        if not astronaut_ids:
            raise HTTPException(status_code=422, detail="The active dataset has no crew to simulate.")

    known_ids = {row[0] for row in conn.execute("SELECT id FROM astronauts").fetchall()}
    missing_ids = [astronaut_id for astronaut_id in astronaut_ids if astronaut_id not in known_ids]
    if missing_ids:
        raise HTTPException(status_code=409, detail="The active dataset roster is not synchronized. Reload the dataset and try again.")

    previous = scenario_state.reset()
    _delete_run_events(conn, previous)
    scenario_id = scenario_state.start(
        astronaut_ids[0], body.pattern, body.during_blackout, service.clock,
        astronaut_ids=astronaut_ids, scope=body.scope,
    )
    return {"scenario_id": scenario_id, "scope": body.scope, "crew_count": len(astronaut_ids)}


@router.get("")
def get_scenario(
    service: PlannerService = Depends(get_planner_service),
    conn: sqlite3.Connection = Depends(db.get_db),
):
    run = scenario_state.active_run(service.clock)
    if run is not None:
        _advance_events(conn, run)
    return scenario_state.snapshot(service.clock)


@router.post("/reset")
def reset_scenario(
    service: PlannerService = Depends(get_planner_service),
    conn: sqlite3.Connection = Depends(db.get_db),
):
    previous = scenario_state.reset()
    _delete_run_events(conn, previous)
    service.reset()
    service.clock.reset()
    return {"ok": True}
