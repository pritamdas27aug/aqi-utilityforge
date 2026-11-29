"""Indoor air-quality routes."""

from __future__ import annotations

from typing import Any

from database import add_indoor_reading, get_indoor_readings
from fastapi import APIRouter, Depends, HTTPException

from app import services
from app.models import IndoorReadingInput
from app.state import _current_user, logger

router = APIRouter()


@router.get("/api/indoor-guidance")
def indoor_guidance(
    room: str = "Home",
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    allowed_rooms = {
        "Home",
        "Living room",
        "Bedroom",
        "Children's room",
        "Kitchen",
        "Home office",
        "Car",
        "Other",
    }
    selected_room = room if room in allowed_rooms else "Home"
    return {"room": selected_room, "guidance": services.get_indoor_air_guidance()}


@router.get("/api/indoor-readings")
def indoor_reading_history(
    location_name: str | None = None,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    return {"readings": get_indoor_readings(user["id"], location_name=location_name, limit=50)}


@router.post("/api/indoor-readings")
def record_indoor_reading(
    payload: IndoorReadingInput,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    allowed_types = {"room", "car", "other"}
    if payload.location_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Choose room, car, or other as the reading location type.",
        )
    try:
        reading_id = add_indoor_reading(
            user["id"],
            payload.location_name,
            payload.location_type,
            payload.pm25,
            payload.pm10,
            payload.device_aqi,
            payload.source_label,
            payload.notes,
        )
        return {"reading_id": reading_id, "message": "Indoor reading saved."}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.get("/api/indoor-device/readings")
def indoor_device_readings(
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    """Read configured indoor/vehicle sensor entities from a local Home Assistant instance."""
    try:
        return services.get_home_assistant_air_readings()
    except Exception as error:
        logger.exception("Home Assistant readings failed")
        raise HTTPException(
            status_code=502,
            detail="Could not read the configured smart-home sensors. Check the server log and sensor settings.",
        ) from error
