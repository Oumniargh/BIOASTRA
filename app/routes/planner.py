from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app import auth
from app.services.countermeasures import InsufficientSupply, UnknownSupply
from app.services.planner_service import PlannerService, get_planner_service

router = APIRouter(tags=["clock and planner"], dependencies=[Depends(auth.current_user)])
frontend_router = APIRouter(
    prefix="/api",
    tags=["frontend planner"],
    dependencies=[Depends(auth.current_user)],
)


class SpeedRequest(BaseModel):
    factor: float


class CabinRequest(BaseModel):
    radiation_usv_h: float = Field(ge=0)
    lighting_mode: str | None = None


class SendRequest(BaseModel):
    protocol: str = Field(min_length=1, max_length=80)
    note: str = Field(default="", max_length=2000)


class UsedItem(BaseModel):
    item: str
    qty: int = Field(ge=0)


class CompleteRequest(BaseModel):
    used: list[UsedItem] | dict[str, int] | None = None     # frontend sends a list, the older tests a dict


class SupplyNeed(BaseModel):
    item: str
    needed: int = Field(ge=0)


class RecommendationRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=2000)
    supplies: list[SupplyNeed] = Field(default_factory=list)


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
def set_clock_speed(
    request: SpeedRequest,
    user=Depends(auth.require_roles("admin")),
    service: PlannerService = Depends(get_planner_service),
):
    try:
        service.clock.set_speed(request.factor)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    return service.clock.snapshot()


@router.post("/clock/pause")
def pause_clock(user=Depends(auth.require_roles("admin")), service: PlannerService = Depends(get_planner_service)):
    service.clock.pause()
    return service.clock.snapshot()


@router.post("/clock/resume")
def resume_clock(user=Depends(auth.require_roles("admin")), service: PlannerService = Depends(get_planner_service)):
    service.clock.resume()
    return service.clock.snapshot()


@router.post("/clock/reset")
def reset_clock(user=Depends(auth.require_roles("admin")), service: PlannerService = Depends(get_planner_service)):
    service.clock.reset()
    service.reset()
    return service.clock.snapshot()


# ------------------------------------------------------------------ planner (backend-native routes)
@router.get("/countermeasures")
def plan_for_everyone(
    user=Depends(auth.require_roles(*auth.STAFF_ROLES)),
    service: PlannerService = Depends(get_planner_service),
):
    return service.plan()


@router.get("/countermeasures/{crew_id}")
def plan_for_one(
    crew_id: str,
    user=Depends(auth.current_user),
    service: PlannerService = Depends(get_planner_service),
):
    auth.ensure_can_read_astronaut(user, crew_id)
    plan = service.plan_for(crew_id)
    if plan is None:
        raise HTTPException(status_code=404, detail=f"No readings received yet for {crew_id}")
    return plan


@router.post("/countermeasures/{crew_id}/send")
def send_protocol(
    crew_id: str,
    request: SendRequest,
    user=Depends(auth.require_roles(*auth.STAFF_ROLES)),
    service: PlannerService = Depends(get_planner_service),
):
    """Send a protocol to an astronaut. Reserves its supplies; stock only drops on Done."""
    task = _guard(lambda: service.send(crew_id, request.protocol, user["name"], request.note))
    return {"task_id": task["id"], "protocol": task["protocol"], "status": task["status"],
            "supplies": [[s["item"], s["needed"]] for s in task["supplies"]]}


@router.post("/tasks/{task_id}/complete")
def complete_task(
    task_id: str,
    request: CompleteRequest,
    user=Depends(auth.current_user),
    service: PlannerService = Depends(get_planner_service),
):
    """Done: stock drops by what was really used, the usage log is written."""
    task = service.ledger.tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found.")
    auth.ensure_can_read_astronaut(user, task.crew_id)
    return _guard(lambda: service.complete(task_id, _used(request.used)))


@router.post("/tasks/{task_id}/cancel")
def cancel_task(
    task_id: str,
    user=Depends(auth.require_roles(*auth.STAFF_ROLES)),
    service: PlannerService = Depends(get_planner_service),
):
    return _guard(lambda: service.cancel(task_id))


@router.get("/inventory")
def read_inventory(service: PlannerService = Depends(get_planner_service)):
    return service.inventory.snapshot()


@router.post("/cabin")
def set_cabin(
    request: CabinRequest,
    user=Depends(auth.require_roles("admin")),
    service: PlannerService = Depends(get_planner_service),
):
    """Temporary feed for the cabin reading until the clock-driven replay pushes it (also used by the injector)."""
    cabin = service.set_cabin(request.radiation_usv_h, request.lighting_mode)
    return {"radiation_usv_h": cabin.radiation_usv_h, "lighting_mode": cabin.lighting_mode}


# ------------------------------------------------------------------ frontend planner API
@frontend_router.get("/crew/{crew_id}/countermeasures")
def crew_countermeasures(
    crew_id: str,
    user=Depends(auth.current_user),
    service: PlannerService = Depends(get_planner_service),
):
    """Flat recommendation list consumed by the astronaut profile page."""
    auth.ensure_can_read_astronaut(user, crew_id)
    recommendations = service.recommendations_for(crew_id)
    if recommendations is None:
        raise HTTPException(status_code=404, detail=f"No readings received yet for {crew_id}")
    return recommendations


@frontend_router.post("/crew/{crew_id}/countermeasures/apply")
def apply_countermeasure(
    crew_id: str,
    request: SendRequest,
    user=Depends(auth.require_roles(*auth.STAFF_ROLES)),
    service: PlannerService = Depends(get_planner_service),
):
    """Creates an astronaut task; stock is subtracted only when the task is completed."""
    return _guard(lambda: service.send(crew_id, request.protocol, user["name"], request.note))


@frontend_router.post("/crew/{crew_id}/recommendations")
def write_recommendation(
    crew_id: str,
    request: RecommendationRequest,
    user=Depends(auth.require_roles(*auth.STAFF_ROLES)),
    service: PlannerService = Depends(get_planner_service),
):
    """Create a custom task using the authenticated clinician as its sender."""
    return _guard(lambda: service.send_custom(
        crew_id, request.title, request.text,
        [item.model_dump() for item in request.supplies], user["name"],
    ))


@frontend_router.get("/crew/{crew_id}/attending")
def crew_attending(
    crew_id: str,
    user=Depends(auth.current_user),
    service: PlannerService = Depends(get_planner_service),
):
    auth.ensure_can_read_astronaut(user, crew_id)
    return service.ledger.attending(crew_id)
