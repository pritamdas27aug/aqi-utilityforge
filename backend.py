"""FastAPI backend for the UtilityForge web application."""

from __future__ import annotations

import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from database import (
    add_family_profile,
    add_indoor_reading,
    create_account,
    create_auth_session,
    delete_auth_session,
    add_notification,
    consume_password_reset,
    create_password_reset,
    get_account_recovery_question,
    get_family_profiles,
    get_indoor_readings,
    get_notifications,
    get_password_reset_owner,
    get_user_for_session,
    get_user_recovery_question,
    initialize_database,
    mark_all_notifications_read,
    mark_notification_read,
    remove_family_profile,
    set_user_password,
    set_user_recovery_question,
    verify_recovery_answer,
    sign_in,
    update_family_profile,
)
from services.air_quality import (
    fetch_location_snapshot,
    fetch_location_snapshot_for_coordinates,
    find_question_location,
)
from security import create_reset_token
from services.assistant import assistant_status, generate_air_quality_answer, is_self_profile
from services.daily_routine import build_daily_routine
from services.indoor_air import get_indoor_air_guidance
from services.home_assistant import get_home_assistant_air_readings
from services.sustainable_choices import suggest_lower_emission_choices

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
load_dotenv(BASE_DIR / ".env")
initialize_database()

app = FastAPI(title="UtilityForge API", version="2.2.0", docs_url="/api/docs")
app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")

SESSION_COOKIE = "utilityforge_session"
CSRF_COOKIE = "utilityforge_csrf"
SESSION_DAYS = 30
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").strip().lower() in {"1", "true", "yes"}


class RegisterInput(BaseModel):
    username: str = Field(min_length=3, max_length=48)
    display_name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=12, max_length=256)
    confirm_password: str = Field(min_length=12, max_length=256)
    age: int = Field(ge=1, le=120)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    medical_notes: str = Field(default="", max_length=1500)
    recovery_question: str = Field(min_length=5, max_length=200)
    recovery_answer: str = Field(min_length=2, max_length=200)


class LoginInput(BaseModel):
    username: str = Field(min_length=1, max_length=48)
    password: str = Field(min_length=1, max_length=256)
    remember_me: bool = True


class RecoveryQuestionInput(BaseModel):
    username: str = Field(min_length=2, max_length=48)


class ResetPasswordInput(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    answer: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=12, max_length=256)
    confirm_password: str = Field(min_length=12, max_length=256)


class RecoveryAnswerInput(BaseModel):
    question: str = Field(min_length=5, max_length=200)
    answer: str = Field(min_length=2, max_length=200)


class ProfileInput(BaseModel):
    member_name: str = Field(min_length=1, max_length=80)
    relationship: str = Field(default="Family member", max_length=40)
    age: int = Field(ge=1, le=120)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    medical_notes: str = Field(default="", max_length=1500)
    gender: Literal["Prefer not to say", "Female", "Male", "Non-binary", "Prefer to self-describe"] = "Prefer not to say"


class AirQualityInput(BaseModel):
    city: str = Field(min_length=1, max_length=100)
    # This field can contain a state/province or a country to disambiguate
    # cities globally, e.g. "California, USA" or "France".
    state: str = Field(default="", max_length=150)


class CoordinatesInput(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0, le=100000)


class ChatInput(BaseModel):
    question: str = Field(min_length=2, max_length=4000)
    profile_id: int
    city: str = Field(default="", max_length=100)
    state: str = Field(default="", max_length=150)
    share_health_details: bool = False
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0, le=100000)


class NotificationInput(BaseModel):
    profile_id: int | None = None
    city: str = Field(default="", max_length=100)
    state: str = Field(default="", max_length=150)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0, le=100000)


class IndoorReadingInput(BaseModel):
    location_name: str = Field(min_length=1, max_length=80)
    location_type: str = Field(default="room", max_length=20)
    pm25: float | None = Field(default=None, ge=0, le=5000)
    pm10: float | None = Field(default=None, ge=0, le=5000)
    device_aqi: float | None = Field(default=None, ge=0, le=1000)
    source_label: str = Field(default="Manual reading", max_length=100)
    notes: str = Field(default="", max_length=500)


class DailyPlanInput(BaseModel):
    profile_id: int
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    trip_count: int = Field(default=2, ge=0, le=30)
    travel_mode: str = Field(default="Not decided", max_length=50)


class SessionCookieResponse(JSONResponse):
    pass


def _set_session_cookie(response: Response, token: str, remember_me: bool = True) -> None:
    options: dict[str, Any] = {
        "key": SESSION_COOKIE,
        "value": token,
        "httponly": True,
        "secure": COOKIE_SECURE,
        "samesite": "lax",
        "path": "/",
    }
    if remember_me:
        options["max_age"] = SESSION_DAYS * 24 * 60 * 60
    response.set_cookie(**options)


def _current_user(request: Request) -> dict[str, Any]:
    user = get_user_for_session(request.cookies.get(SESSION_COOKIE))
    if user is None:
        raise HTTPException(status_code=401, detail="Your sign-in has expired. Please sign in again.")
    return user


def _owned_profile(user_id: int, profile_id: int) -> dict[str, Any]:
    for profile in get_family_profiles(user_id):
        if profile["id"] == profile_id:
            return profile
    raise HTTPException(status_code=404, detail="That family profile could not be found.")


def _session_payload(user: dict[str, Any]) -> dict[str, Any]:
    return {"id": user["id"], "username": user["username"], "display_name": user["display_name"]}


@app.middleware("http")
async def protect_mutating_requests(request: Request, call_next):
    """Use a same-site double-submit token for browser requests that change data."""
    if request.url.path.startswith("/api/") and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        cookie_token = request.cookies.get(CSRF_COOKIE, "")
        header_token = request.headers.get("x-csrf-token", "")
        if not cookie_token or not header_token or not secrets.compare_digest(cookie_token, header_token):
            return JSONResponse(status_code=403, content={"detail": "This page needs to be refreshed before submitting. Please reload and try again."})
    response = await call_next(request)
    if request.url.path == "/" and not request.cookies.get(CSRF_COOKIE):
        response.set_cookie(CSRF_COOKIE, secrets.token_urlsafe(24), httponly=False, secure=COOKIE_SECURE, samesite="lax", path="/")
    return response


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def legacy_favicon() -> Response:
    """Silence the default browser favicon probe; the real icon is linked in index.html."""
    return Response(status_code=204)


@app.get("/.well-known/appspecific/com.chrome.devtools.json", include_in_schema=False)
def chrome_devtools_probe() -> Response:
    """Chrome DevTools probes this path when open; return no content instead of a 404."""
    return Response(status_code=204)


@app.get("/sw.js", include_in_schema=False)
def service_worker() -> FileResponse:
    """Serve the notification service worker with root scope permission."""
    return FileResponse(
        WEB_DIR / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "application": "UtilityForge", "version": "2.2.0"}


@app.get("/api/status")
def application_status() -> dict[str, Any]:
    """Report integration readiness without exposing secrets or requiring API keys."""
    return {
        "application": "UtilityForge",
        "air_quality": {
            "open_meteo_cams": {
                "available_without_key": True,
                "provider": "Open-Meteo / CAMS Europe where available and CAMS Global elsewhere",
                "worldwide_city_search": True,
                "browser_geolocation": True,
            },
        },
        "indoor_monitoring": {
            "manual_readings": True,
            "home_assistant_configured": bool(os.getenv("HOME_ASSISTANT_URL", "").strip() and os.getenv("HOME_ASSISTANT_TOKEN", "").strip() and os.getenv("HOME_ASSISTANT_SENSOR_MAP", "").strip()),
            "home_assistant_provider": "Home Assistant REST API",
        },
        "assistant": assistant_status(),
    }


@app.post("/api/auth/register")
def register(payload: RegisterInput, response: Response) -> dict[str, Any]:
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="The passwords do not match.")
    try:
        user_id = create_account(
            payload.username, payload.display_name, payload.password, payload.age,
            payload.city, payload.state, payload.medical_notes,
            payload.recovery_question, payload.recovery_answer,
        )
        user = {"id": user_id, "username": payload.username.strip().lower(), "display_name": payload.display_name.strip()}
        token, _ = create_auth_session(user_id, remember_me=True)
        _set_session_cookie(response, token, True)
        return {"user": _session_payload(user), "message": "Your account has been created."}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.post("/api/auth/login")
def login(payload: LoginInput, response: Response) -> dict[str, Any]:
    user = sign_in(payload.username, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="The username or password is incorrect.")
    token, _ = create_auth_session(user["id"], remember_me=payload.remember_me)
    _set_session_cookie(response, token, payload.remember_me)
    return {"user": _session_payload(user), "message": "You are signed in."}


@app.post("/api/auth/recovery-question")
def recovery_question(payload: RecoveryQuestionInput) -> dict[str, Any]:
    """Start a password reset by returning the account's recovery question."""
    account = get_account_recovery_question(payload.username)
    if account is None:
        raise HTTPException(
            status_code=404,
            detail="No recovery question is set for that username. Sign in and add one in Settings & Privacy.",
        )
    token = create_reset_token()
    create_password_reset(account["id"], token, datetime.now(timezone.utc) + timedelta(minutes=15))
    return {
        "question": account["question"],
        "reset_token": token,
        "message": "Answer your recovery question to choose a new password.",
    }


@app.post("/api/auth/reset-password")
def reset_password(payload: ResetPasswordInput, response: Response) -> dict[str, Any]:
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="The passwords do not match.")
    user_id = get_password_reset_owner(payload.token)
    if user_id is None:
        raise HTTPException(status_code=400, detail="This reset session is invalid or has expired. Request your recovery question again.")
    if not verify_recovery_answer(user_id, payload.answer):
        raise HTTPException(status_code=400, detail="That recovery answer is incorrect. Please try again.")
    if consume_password_reset(payload.token) is None:
        raise HTTPException(status_code=400, detail="This reset session is invalid or has expired. Request your recovery question again.")
    set_user_password(user_id, payload.password)
    response.delete_cookie(SESSION_COOKIE, path="/", secure=COOKIE_SECURE, httponly=True, samesite="lax")
    return {"message": "Your password has been reset. Sign in with your new password."}


@app.post("/api/account/recovery-question")
def save_recovery_question(payload: RecoveryAnswerInput, user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    try:
        question = set_user_recovery_question(user["id"], payload.question, payload.answer)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"question": question, "message": "Your recovery question has been saved."}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict[str, str]:
    delete_auth_session(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, path="/", secure=COOKIE_SECURE, httponly=True, samesite="lax")
    return {"message": "You have signed out."}


@app.get("/api/me")
def current_account(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    return {"user": _session_payload(user)}


@app.get("/api/profiles")
def list_profiles(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    try:
        return {"profiles": get_family_profiles(user["id"])}
    except RuntimeError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.post("/api/profiles")
def create_profile(payload: ProfileInput, user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    try:
        profile_id = add_family_profile(user["id"], payload.member_name, payload.age, payload.city, payload.state, payload.medical_notes, payload.relationship, payload.gender)
        return {"profile_id": profile_id, "message": f"{payload.member_name.strip()} has been added to your family."}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.put("/api/profiles/{profile_id}")
def edit_profile(profile_id: int, payload: ProfileInput, user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    try:
        existing = next((item for item in get_family_profiles(user["id"]) if item["id"] == profile_id), None)
        updated = update_family_profile(user["id"], profile_id, payload.member_name, payload.age, payload.city, payload.state, payload.medical_notes, payload.relationship, payload.gender)
        if not updated:
            raise HTTPException(status_code=404, detail="That family profile could not be found.")
        self_profile = bool(existing and (existing.get("is_primary") or str(existing.get("relationship", "")).strip().casefold() == "you"))
        return {"message": "Your profile updated." if self_profile else "Family profile updated."}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.delete("/api/profiles/{profile_id}")
def delete_profile(profile_id: int, user: dict[str, Any] = Depends(_current_user)) -> dict[str, str]:
    if not remove_family_profile(user["id"], profile_id):
        raise HTTPException(status_code=400, detail="The primary profile cannot be removed, or the selected profile was not found.")
    return {"message": "Family profile removed."}


@app.post("/api/air-quality")
def air_quality(payload: AirQualityInput, user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    # Global model estimates are used for all supported locations in this build.
    try:
        return fetch_location_snapshot(payload.city.strip(), payload.state.strip())
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"The air-quality service could not complete the location check: {error}") from error


@app.post("/api/air-quality/coordinates")
def air_quality_for_coordinates(payload: CoordinatesInput, user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    """Use browser-authorized coordinates for one check; coordinates are not saved."""
    try:
        return fetch_location_snapshot_for_coordinates(payload.latitude, payload.longitude, payload.accuracy)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"The current-location air-quality check failed: {error}") from error


@app.post("/api/chat")
def chat(payload: ChatInput, user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    profile = _owned_profile(user["id"], payload.profile_id)
    if (payload.latitude is None) != (payload.longitude is None):
        raise HTTPException(status_code=400, detail="Both location coordinates are required for a current-location chat check.")
    try:
        # A city in the question is an explicit instruction, so it overrides the
        # saved/current location. Otherwise use GPS, then any supplied city,
        # then the profile's household city as the default.
        question_location = find_question_location(
            payload.question,
            [profile.get("member_name", "")],
        )
        if question_location:
            snapshot = fetch_location_snapshot(question_location["city"], question_location["state"])
        elif payload.latitude is not None and payload.longitude is not None:
            snapshot = fetch_location_snapshot_for_coordinates(payload.latitude, payload.longitude, payload.accuracy)
        elif payload.city.strip():
            snapshot = fetch_location_snapshot(payload.city.strip(), payload.state.strip())
        else:
            snapshot = fetch_location_snapshot(profile.get("city", ""), profile.get("state", ""))
        answer_result = generate_air_quality_answer(payload.question, profile, snapshot, payload.share_health_details)
    except Exception as error:
        message = str(error).strip() or "The AI service could not complete the request."
        raise HTTPException(status_code=502, detail=f"The AI assistant could not complete this request: {message}") from error
    if isinstance(answer_result, str):
        # Backwards compatibility if a custom/local assistant returns plain text.
        answer_result = {"answer": answer_result, "provider": "unknown", "notice": ""}
    return {
        "answer": answer_result.get("answer", ""),
        "provider": answer_result.get("provider", "unknown"),
        "notice": answer_result.get("notice", ""),
        "snapshot": snapshot,
        "health_details_shared": bool(payload.share_health_details and answer_result.get("execution_mode") == "cloud"),
        "health_details_sharing_requested": payload.share_health_details,
    }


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


@app.get("/api/notifications")
def list_notifications(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    return {"notifications": get_notifications(user["id"])}


@app.post("/api/notifications/check")
def create_notification(payload: NotificationInput, user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    """Build one AI-generated hourly AQI update and save it to the notification history."""
    if payload.profile_id is not None:
        profile = _owned_profile(user["id"], payload.profile_id)
    else:
        profiles = get_family_profiles(user["id"])
        profile = next((item for item in profiles if is_self_profile(item)), profiles[0] if profiles else None)
    if profile is None:
        raise HTTPException(status_code=404, detail="Add a household profile before enabling updates.")
    if (payload.latitude is None) != (payload.longitude is None):
        raise HTTPException(status_code=400, detail="Both location coordinates are required for a current-location update.")

    try:
        if payload.latitude is not None and payload.longitude is not None:
            snapshot = fetch_location_snapshot_for_coordinates(payload.latitude, payload.longitude, payload.accuracy)
        elif payload.city.strip():
            snapshot = fetch_location_snapshot(payload.city.strip(), payload.state.strip())
        else:
            snapshot = fetch_location_snapshot(profile.get("city", ""), profile.get("state", ""))
        answer_result = generate_air_quality_answer(NOTIFICATION_QUESTION, profile, snapshot, False)
    except Exception as error:
        message = str(error).strip() or "The AI service could not complete the request."
        raise HTTPException(status_code=502, detail=f"The hourly air-quality update could not be prepared: {message}") from error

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


@app.post("/api/notifications/read-all")
def read_all_notifications(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    return {"updated": mark_all_notifications_read(user["id"])}


@app.post("/api/notifications/{notification_id}/read")
def read_notification(notification_id: int, user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    if not mark_notification_read(user["id"], notification_id):
        raise HTTPException(status_code=404, detail="That notification could not be found.")
    return {"message": "Notification marked as read."}


@app.post("/api/daily-plan")
def daily_plan(payload: DailyPlanInput, user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    profile = _owned_profile(user["id"], payload.profile_id)
    snapshot = fetch_location_snapshot(payload.city.strip(), payload.state.strip())
    plan = build_daily_routine(profile, snapshot)
    alternatives = suggest_lower_emission_choices(payload.trip_count, payload.travel_mode)
    return {"plan": plan, "alternatives": alternatives, "snapshot": snapshot}


@app.get("/api/indoor-guidance")
def indoor_guidance(room: str = "Home", user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    allowed_rooms = {"Home", "Living room", "Bedroom", "Children's room", "Kitchen", "Home office", "Car", "Other"}
    selected_room = room if room in allowed_rooms else "Home"
    return {"room": selected_room, "guidance": get_indoor_air_guidance()}


@app.get("/api/indoor-readings")
def indoor_reading_history(location_name: str | None = None, user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    return {"readings": get_indoor_readings(user["id"], location_name=location_name, limit=50)}


@app.post("/api/indoor-readings")
def record_indoor_reading(payload: IndoorReadingInput, user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    allowed_types = {"room", "car", "other"}
    if payload.location_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Choose room, car, or other as the reading location type.")
    try:
        reading_id = add_indoor_reading(
            user["id"], payload.location_name, payload.location_type,
            payload.pm25, payload.pm10, payload.device_aqi, payload.source_label, payload.notes,
        )
        return {"reading_id": reading_id, "message": "Indoor reading saved."}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/indoor-device/readings")
def indoor_device_readings(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    """Read configured indoor/vehicle sensor entities from a local Home Assistant instance."""
    try:
        return get_home_assistant_air_readings()
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"Could not read the configured smart-home sensors: {error}") from error


@app.get("/api/settings-summary")
def settings_summary(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    return {
        "storage": "Accounts and household profiles are stored in a local SQLite database. Family profile details are encrypted before being saved.",
        "passwords": "Passwords are stored as salted scrypt hashes. The original password is not stored.",
        "sessions": "Sign-in uses a random, server-validated session cookie. The default remember-device period is 30 days.",
        "recovery_question": get_user_recovery_question(user["id"]),
        "ai": "Your chat question and public air-quality context are sent to an AI model for monitoring and analysis. Age and health notes are included only when you enable the separate sharing option.",
        "prototype": "This is a local prototype. It is not a medical device or a production enterprise identity system. Do not expose it directly to the public internet.",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend:app", host="127.0.0.1", port=8000, reload=False)
