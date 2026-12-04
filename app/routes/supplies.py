"""Authenticated inventory, usage-log and astronaut-task endpoints."""
import sqlite3
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app import auth, db
from app.services.countermeasures import InsufficientSupply, UnknownSupply
from app.services.planner_service import PlannerService, get_planner_service

router = APIRouter(prefix="/api", tags=["supplies"], dependencies=[Depends(auth.current_user)])


class UsedSupply(BaseModel):
    item: str = Field(min_length=1, max_length=100)
    qty: int = Field(gt=0)


class UseSuppliesBody(BaseModel):
    astronaut_id: str
    used: List[UsedSupply] = Field(default_factory=list)


class CompleteTaskBody(BaseModel):
    used: List[UsedSupply] = Field(default_factory=list)


def _guard(call):
    try:
        return call()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc.args[0])) from exc
    except InsufficientSupply as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (ValueError, UnknownSupply) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/inventory")
def get_inventory(service: PlannerService = Depends(get_planner_service)):
    return service.inventory.snapshot()


@router.get("/supplies/usage")
def get_usage(
    user=Depends(auth.current_user),
    service: PlannerService = Depends(get_planner_service),
    conn: sqlite3.Connection = Depends(db.get_db),
):
    names = {row["id"]: row["name"] for row in conn.execute("SELECT id, name FROM astronauts")}
    usage = service.ledger.usage
    if user["role"] == "astronaut":
        usage = [entry for entry in usage if entry["astronaut_id"] == user["astronaut_id"]]
    return [{**entry, "name": names.get(entry["astronaut_id"], entry["astronaut_id"])} for entry in usage]


@router.post("/supplies/use")
def log_use(
    body: UseSuppliesBody,
    user=Depends(auth.current_user),
    service: PlannerService = Depends(get_planner_service),
):
    auth.ensure_can_read_astronaut(user, body.astronaut_id)
    used = [entry.model_dump() for entry in body.used]
    return _guard(lambda: service.log_use(body.astronaut_id, used))


@router.get("/crew/{astronaut_id}/tasks")
def get_tasks(
    astronaut_id: str,
    user=Depends(auth.current_user),
    service: PlannerService = Depends(get_planner_service),
):
    auth.ensure_can_read_astronaut(user, astronaut_id)
    if user["role"] == "astronaut":
        service.sync_automatic_recommendations(astronaut_id)
    return service.ledger.tasks_for(astronaut_id)


@router.post("/tasks/{task_id}/complete")
def complete_task(
    task_id: str,
    body: CompleteTaskBody,
    user=Depends(auth.current_user),
    service: PlannerService = Depends(get_planner_service),
):
    task = service.ledger.tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    auth.ensure_can_read_astronaut(user, task.crew_id)
    if task.status != "open":
        raise HTTPException(status_code=409, detail="This task is already done.")
    used = [entry.model_dump() for entry in body.used]
    return _guard(lambda: service.complete(task_id, used))


@router.post("/tasks/{task_id}/not-done")
def mark_task_not_done(
    task_id: str,
    user=Depends(auth.current_user),
    service: PlannerService = Depends(get_planner_service),
):
    task = service.ledger.tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    auth.ensure_can_read_astronaut(user, task.crew_id)
    if task.status != "open":
        raise HTTPException(status_code=409, detail="This task is already closed.")
    return _guard(lambda: service.mark_not_done(task_id))
