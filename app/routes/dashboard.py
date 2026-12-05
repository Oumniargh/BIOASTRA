"""Mission day and cabin readings for the staff Crew page."""
from fastapi import APIRouter, Depends, HTTPException

from app import auth
from app.services import cabin_service

router = APIRouter(prefix="/api", tags=["dashboard"], dependencies=[Depends(auth.current_user)])


def _read(call):
    try:
        return call()
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.get("/mission")
def get_mission():
    return _read(cabin_service.mission_day)


@router.get("/cabin")
def get_cabin():
    return _read(cabin_service.cabin_overview)
