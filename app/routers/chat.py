"""AI assistant chat route."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from app import services
from app.models import ChatInput
from app.state import (
    _CHAT_REQUESTS,
    _check_rate_limit,
    _current_user,
    _owned_profile,
    _record_rate_limit,
    logger,
)

router = APIRouter()


@router.post("/api/chat")
def chat(
    payload: ChatInput,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    profile = _owned_profile(user["id"], payload.profile_id)
    chat_key = f"user:{user['id']}"
    _check_rate_limit(
        _CHAT_REQUESTS,
        chat_key,
        limit=20,
        window_seconds=5 * 60,
        message="Too many assistant requests. Wait a few minutes before trying again.",
    )
    _record_rate_limit(_CHAT_REQUESTS, chat_key)
    if (payload.latitude is None) != (payload.longitude is None):
        raise HTTPException(
            status_code=400,
            detail="Both location coordinates are required for a current-location chat check.",
        )
    try:
        # A city in the question is an explicit instruction, so it overrides the
        # saved/current location. Otherwise use GPS, then any supplied city,
        # then the profile's household city as the default.
        question_location = services.find_question_location(
            payload.question,
            [profile.get("member_name", "")],
        )
        if question_location:
            snapshot = services.fetch_location_snapshot(question_location["city"], question_location["state"])
        elif payload.latitude is not None and payload.longitude is not None:
            snapshot = services.fetch_location_snapshot_for_coordinates(
                payload.latitude, payload.longitude, payload.accuracy
            )
        elif payload.city.strip():
            snapshot = services.fetch_location_snapshot(payload.city.strip(), payload.state.strip())
        else:
            snapshot = services.fetch_location_snapshot(profile.get("city", ""), profile.get("state", ""))
        answer_result = services.generate_air_quality_answer(
            payload.question, profile, snapshot, payload.share_health_details
        )
    except Exception as error:
        logger.exception("Assistant request failed")
        raise HTTPException(
            status_code=502,
            detail="The AI assistant could not complete this request. Try again shortly.",
        ) from error
    if isinstance(answer_result, str):
        answer_result = {"answer": answer_result, "provider": "unknown", "notice": ""}
    return {
        "answer": answer_result.get("answer", ""),
        "provider": answer_result.get("provider", "unknown"),
        "notice": answer_result.get("notice", ""),
        "snapshot": snapshot,
        "health_details_shared": bool(
            payload.share_health_details and answer_result.get("execution_mode") in {"local", "cloud"}
        ),
        "health_details_sharing_requested": payload.share_health_details,
    }
