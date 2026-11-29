"""Air-quality check routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from app import services
from app.models import AirQualityInput, CoordinatesInput
from app.state import _current_user, logger

router = APIRouter()


@router.post("/api/air-quality")
def air_quality(
    payload: AirQualityInput,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    try:
        return services.fetch_location_snapshot(payload.city.strip(), payload.state.strip())
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        logger.exception("Air-quality location check failed")
        raise HTTPException(
            status_code=502,
            detail="The air-quality service could not complete the location check. Try again shortly.",
        ) from error


@router.post("/api/air-quality/coordinates")
def air_quality_for_coordinates(
    payload: CoordinatesInput,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    """Use browser-authorized coordinates for one check; coordinates are not saved."""
    try:
        return services.fetch_location_snapshot_for_coordinates(payload.latitude, payload.longitude, payload.accuracy)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        logger.exception("Coordinate air-quality check failed")
        raise HTTPException(
            status_code=502,
            detail="The current-location air-quality check failed. Try again shortly.",
        ) from error
