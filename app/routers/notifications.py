"""Notification routes."""

from __future__ import annotations

import re
from typing import Any

from database import (
    add_notification,
    get_family_profiles,
    get_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)
from fastapi import APIRouter, Depends, HTTPException

from app import services
from app.models import NotificationInput
from app.state import (
    _NOTIFICATION_REQUESTS,
    _check_rate_limit,
    _current_user,
    _owned_profile,
    _record_rate_limit,
    logger,
)

router = APIRouter()

NOTIFICATION_QUESTION = (
    "Give me a short hourly air-quality update for a browser notification. "
    "Using only the supplied data, say whether it is reasonable to go outdoors now, "
    "whether wearing a mask is advisable, and one practical precaution to reduce exposure at home. "
    "Mention the US AQI value and category. Keep it under 70 words in plain sentences, "
    "with no headings, bullets or machine-readable formatting."
)


def _notification_body(answer: Any, limit: int = 600) -> str:
    """Collapse an AI answer into a short, readable notification paragraph."""
    text = re.sub(r"\s+", " ", str(answer or "")).strip()
    text = re.sub(r"(?:^|\s)•\s*", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"
    return text


def _notification_title(snapshot: dict[str, Any]) -> str:
    model = (snapshot or {}).get("model") or {}
    current = model.get("current") or {}
    aqi = current.get("us_aqi")
    if aqi is None:
        return "Air-quality update"
    base = f"US AQI {aqi}"
    try:
        numeric = float(aqi)
    except (TypeError, ValueError):
        return base
    if numeric >= 201:
        return f"Avoid outdoor exertion · {base}"
    if numeric >= 151:
        return f"Mask advised outdoors · {base}"
    if numeric >= 101:
        return f"Sensitive groups take care · {base}"
    return f"Reasonable to go out · {base}"


def _notification_location_label(snapshot: dict[str, Any], profile: dict[str, Any]) -> str:
    if (snapshot or {}).get("location_mode") == "browser_geolocation":
        return "Your current location"
    city = str((snapshot or {}).get("city") or profile.get("city") or "").strip()
    state = str((snapshot or {}).get("state") or profile.get("state") or "").strip()
    return ", ".join(part for part in (city, state) if part) or "Selected location"


def _default_profile(user_id: int) -> dict[str, Any] | None:
    profiles = get_family_profiles(user_id)
    profile = next((item for item in profiles if services.is_self_profile(item)), None)
    return profile or (profiles[0] if profiles else None)


@router.get("/api/notifications")
def list_notifications(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    return {"notifications": get_notifications(user["id"])}


@router.post("/api/notifications/check")
def create_notification(
    payload: NotificationInput,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    """Build one AI-generated hourly AQI update and save it to the notification history."""
    profile = (
        _owned_profile(user["id"], payload.profile_id)
        if payload.profile_id is not None
        else _default_profile(user["id"])
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Add a household profile before enabling updates.")
    if (payload.latitude is None) != (payload.longitude is None):
        raise HTTPException(
            status_code=400, detail="Both location coordinates are required for a current-location update."
        )

    notification_key = f"user:{user['id']}"
    _check_rate_limit(
        _NOTIFICATION_REQUESTS,
        notification_key,
        limit=6,
        window_seconds=10 * 60,
        message="Too many notification checks. Try again in a few minutes.",
    )
    _record_rate_limit(_NOTIFICATION_REQUESTS, notification_key)

    try:
        if payload.latitude is not None and payload.longitude is not None:
            snapshot = services.fetch_location_snapshot_for_coordinates(
                payload.latitude, payload.longitude, payload.accuracy
            )
        elif payload.city.strip():
            snapshot = services.fetch_location_snapshot(payload.city.strip(), payload.state.strip())
        else:
            snapshot = services.fetch_location_snapshot(profile.get("city", ""), profile.get("state", ""))
        answer_result = services.generate_air_quality_answer(NOTIFICATION_QUESTION, profile, snapshot, False)
    except Exception as error:
        logger.exception("Hourly notification preparation failed")
        raise HTTPException(
            status_code=502, detail="The hourly air-quality update could not be prepared. Try again shortly."
        ) from error

    if isinstance(answer_result, str):
        answer_result = {"answer": answer_result, "provider": "unknown", "notice": ""}
    body = _notification_body(answer_result.get("answer"))
    if not body:
        raise HTTPException(status_code=502, detail="The AI service returned an empty update.")

    model = (snapshot or {}).get("model") or {}
    current = model.get("current") or {}
    aqi = current.get("us_aqi")
    notification_id = add_notification(
        user["id"],
        _notification_title(snapshot),
        body,
        float(aqi) if isinstance(aqi, (int, float)) else None,
        str(model.get("current_category") or ""),
        _notification_location_label(snapshot, profile),
        str(answer_result.get("provider") or "unknown"),
    )
    saved = next((item for item in get_notifications(user["id"], 1) if item["id"] == notification_id), None)
    return saved or {
        "id": notification_id,
        "title": _notification_title(snapshot),
        "body": body,
        "aqi": aqi,
        "category": str(model.get("current_category") or ""),
        "location_label": _notification_location_label(snapshot, profile),
        "provider": str(answer_result.get("provider") or "unknown"),
        "is_read": False,
        "created_at": "",
    }


@router.post("/api/notifications/read-all")
def read_all_notifications(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    return {"updated": mark_all_notifications_read(user["id"])}


@router.post("/api/notifications/{notification_id}/read")
def read_notification(
    notification_id: int,
    user: dict[str, Any] = Depends(_current_user),
) -> dict[str, Any]:
    if not mark_notification_read(user["id"], notification_id):
        raise HTTPException(status_code=404, detail="That notification could not be found.")
    return {"message": "Notification marked as read."}
