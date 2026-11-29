"""Daily routine planning route."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from app import services
from app.models import DailyPlanInput
from app.state import _current_user, _owned_profile, logger

router = APIRouter()


@router.post("/api/daily-plan")
def daily_plan(
    payload: DailyPlanInput,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    profile = _owned_profile(user["id"], payload.profile_id)
    try:
        snapshot = services.fetch_location_snapshot(payload.city.strip(), payload.state.strip())
    except Exception as error:
        logger.exception("Daily plan air-quality check failed")
        raise HTTPException(
            status_code=502, detail="The air-quality service could not prepare this daily plan. Try again shortly."
        ) from error
    plan = services.build_daily_routine(profile, snapshot)
    alternatives = services.suggest_lower_emission_choices(payload.trip_count, payload.travel_mode)
    return {"plan": plan, "alternatives": alternatives, "snapshot": snapshot}
