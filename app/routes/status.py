# app/routes/status.py
from fastapi import APIRouter, Depends, HTTPException, Query

from app import auth
from app.schemas import HourlyHealthStatus, HourlyReading
from app.services.detector_service import DetectorService, get_detector_service

router = APIRouter(tags=["detector"], dependencies=[Depends(auth.current_user)])


@router.post("/readings", response_model=HourlyHealthStatus)
def submit_hourly_reading(
    reading: HourlyReading,
    user=Depends(auth.require_roles("admin")),
    service: DetectorService = Depends(get_detector_service),
):
    """Send one hour of measurements for one astronaut, get their health status back."""
    return service.process_reading(reading)


@router.get("/status", response_model=list[HourlyHealthStatus])
def latest_status_of_everyone(
    user=Depends(auth.require_roles(*auth.STAFF_ROLES)),
    service: DetectorService = Depends(get_detector_service),
):
    """The most recent status of every astronaut seen so far."""
    return service.latest_status_of_everyone()


@router.get("/status/{crew_id}", response_model=HourlyHealthStatus)
def latest_status_of_one_astronaut(
    crew_id: str,
    user=Depends(auth.current_user),
    service: DetectorService = Depends(get_detector_service),
):
    auth.ensure_can_read_astronaut(user, crew_id)
    history = service.history_of(crew_id, limit=1)
    if not history:
        raise HTTPException(status_code=404, detail=f"No readings received yet for {crew_id}")
    return history[-1]


@router.get("/history/{crew_id}", response_model=list[HourlyHealthStatus])
def history_of_one_astronaut(
    crew_id: str,
    limit: int = Query(default=48, ge=1, le=2000),
    user=Depends(auth.current_user),
    service: DetectorService = Depends(get_detector_service),
):
    """The last `limit` hourly statuses of one astronaut."""
    auth.ensure_can_read_astronaut(user, crew_id)
    history = service.history_of(crew_id, limit)
    if history is None:
        raise HTTPException(status_code=404, detail=f"No readings received yet for {crew_id}")
    return history
