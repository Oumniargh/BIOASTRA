from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.services.countermeasures import InsufficientSupply, UnknownSupply
from app.services.planner_service import PlannerService, get_planner_service

router = APIRouter(tags=["clock and planner"])


class SpeedRequest(BaseModel):
    factor: float


class CabinRequest(BaseModel):
    radiation_usv_h: float = Field(ge=0)
    lighting_mode: str | None = None


class SendRequest(BaseModel):
    protocol: str
    assigned_by: str = "Medical team"      # until login is wired in, the caller says who is sending
    note: str = ""


class UsedItem(BaseModel):
    item: str
    qty: int = Field(ge=0)


class CompleteRequest(BaseModel):
    used: list[UsedItem] | dict[str, int] | None = None     # frontend sends a list, the older tests a dict


class UseRequest(BaseModel):
    astronaut_id: str
    used: list[UsedItem] | dict[str, int]


class SupplyNeed(BaseModel):
    item: str
    needed: int = Field(ge=0)


class RecommendationRequest(BaseModel):
    title: str
    text: str
    supplies: list[SupplyNeed] = []
    assigned_by: str = "Medical team"


def _used(used):
    """Turn the request body into what the ledger takes: None, {item: qty} or a list of dicts."""
    if used is None or isinstance(used, dict):
        return used
    return [u.model_dump() for u in used]


def _guard(call):
    """Run a service call and turn its errors into HTTP statuses: 404 not found, 409 conflict, 422 bad input."""
    try:
        return call()
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error.args[0]))
    except InsufficientSupply as error:
        raise HTTPException(status_code=409, detail=str(error))
    except (ValueError, UnknownSupply) as error:
        conflict = isinstance(error, ValueError) and ("already" in str(error) or "does not fit" in str(error))
        raise HTTPException(status_code=409 if conflict else 422, detail=str(error))


# ------------------------------------------------------------------ clock
@router.get("/clock")
def read_clock(service: PlannerService = Depends(get_planner_service)):
    return service.clock.snapshot()


@router.post("/clock/speed")
def set_clock_speed(request: SpeedRequest, service: PlannerService = Depends(get_planner_service)):
    try:
        service.clock.set_speed(request.factor)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    return service.clock.snapshot()


@router.post("/clock/pause")
def pause_clock(service: PlannerService = Depends(get_planner_service)):
    service.clock.pause()
    return service.clock.snapshot()


@router.post("/clock/resume")
def resume_clock(service: PlannerService = Depends(get_planner_service)):
    service.clock.resume()
    return service.clock.snapshot()


@router.post("/clock/reset")
def reset_clock(service: PlannerService = Depends(get_planner_service)):
    service.clock.reset()
    service.reset()
    return service.clock.snapshot()


# ------------------------------------------------------------------ planner (backend-native routes)
@router.get("/countermeasures")
def plan_for_everyone(service: PlannerService = Depends(get_planner_service)):
    return service.plan()


@router.get("/countermeasures/{crew_id}")
def plan_for_one(crew_id: str, service: PlannerService = Depends(get_planner_service)):
    plan = service.plan_for(crew_id)
    if plan is None:
        raise HTTPException(status_code=404, detail=f"No readings received yet for {crew_id}")
    return plan


@router.post("/countermeasures/{crew_id}/send")
def send_protocol(crew_id: str, request: SendRequest, service: PlannerService = Depends(get_planner_service)):
    """Send a protocol to an astronaut. Reserves its supplies; stock only drops on Done."""
    task = _guard(lambda: service.send(crew_id, request.protocol, request.assigned_by, request.note))
    return {"task_id": task["id"], "protocol": task["protocol"], "status": task["status"],
            "supplies": [[s["item"], s["needed"]] for s in task["supplies"]]}


@router.post("/tasks/{task_id}/complete")
def complete_task(task_id: str, request: CompleteRequest, service: PlannerService = Depends(get_planner_service)):
    """Done: stock drops by what was really used, the usage log is written. Rejects quantities above stock."""
    return _guard(lambda: service.complete(task_id, _used(request.used)))


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: str, service: PlannerService = Depends(get_planner_service)):
    return _guard(lambda: service.cancel(task_id))


@router.get("/inventory")
def read_inventory(service: PlannerService = Depends(get_planner_service)):
    return service.inventory.snapshot()


@router.post("/cabin")
def set_cabin(request: CabinRequest, service: PlannerService = Depends(get_planner_service)):
    """Temporary feed for the cabin reading until the clock-driven replay pushes it (also used by the injector)."""
    cabin = service.set_cabin(request.radiation_usv_h, request.lighting_mode)
    return {"radiation_usv_h": cabin.radiation_usv_h, "lighting_mode": cabin.lighting_mode}


# ------------------------------------------------------------------ planner (the routes the frontend calls, see its README)
@router.get("/crew/{crew_id}/countermeasures")
def crew_countermeasures(crew_id: str, service: PlannerService = Depends(get_planner_service)):
    """Flat list of recommendations: protocol, label, fits_reason, supplies, available, blocked_reason, alternative."""
    recommendations = service.recommendations_for(crew_id)
    if recommendations is None:
        raise HTTPException(status_code=404, detail=f"No readings received yet for {crew_id}")
    return recommendations


@router.post("/crew/{crew_id}/countermeasures/apply")
def apply_countermeasure(crew_id: str, request: SendRequest, service: PlannerService = Depends(get_planner_service)):
    """Same as send: creates a task for the astronaut. Stock is NOT subtracted here."""
    return _guard(lambda: service.send(crew_id, request.protocol, request.assigned_by, request.note))


@router.post("/crew/{crew_id}/recommendations")
def write_recommendation(crew_id: str, request: RecommendationRequest, service: PlannerService = Depends(get_planner_service)):
    """A recommendation written by the surgeon: a task with protocol "custom". Rejects `needed` above free stock."""
    return _guard(lambda: service.send_custom(crew_id, request.title, request.text,
                                              [s.model_dump() for s in request.supplies], request.assigned_by))


@router.get("/crew/{crew_id}/tasks")
def crew_tasks(crew_id: str, service: PlannerService = Depends(get_planner_service)):
    return service.ledger.tasks_for(crew_id)


@router.get("/crew/{crew_id}/attending")
def crew_attending(crew_id: str, service: PlannerService = Depends(get_planner_service)):
    """{name, open_actions, since} or null. The /crew roster owner can merge this into each crew row as `attending`."""
    return service.ledger.attending(crew_id)


@router.post("/supplies/use")
def use_supplies(request: UseRequest, service: PlannerService = Depends(get_planner_service)):
    """Supplies used with no task behind them."""
    return _guard(lambda: service.log_use(request.astronaut_id, _used(request.used)))


@router.get("/supplies/usage")
def supplies_usage(service: PlannerService = Depends(get_planner_service)):
    return service.ledger.usage
