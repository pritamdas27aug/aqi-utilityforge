"""FastAPI backend for the UtilityForge web application."""

from __future__ import annotations

import os
import secrets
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
    get_family_profiles,
    get_indoor_readings,
    get_user_for_session,
    initialize_database,
    remove_family_profile,
    sign_in,
    update_family_profile,
)
from services.air_quality import fetch_location_snapshot, fetch_location_snapshot_for_coordinates
from services.assistant import generate_air_quality_answer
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


class LoginInput(BaseModel):
    username: str = Field(min_length=1, max_length=48)
    password: str = Field(min_length=1, max_length=256)
    remember_me: bool = True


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
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(default="", max_length=150)
    share_health_details: bool = False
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
        "assistant": {
            "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
            "model": os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip(),
            "local_fallback": True,
        },
    }


@app.post("/api/auth/register")
def register(payload: RegisterInput, response: Response) -> dict[str, Any]:
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="The passwords do not match.")
    try:
        user_id = create_account(payload.username, payload.display_name, payload.password, payload.age, payload.city, payload.state, payload.medical_notes)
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
        updated = update_family_profile(user["id"], profile_id, payload.member_name, payload.age, payload.city, payload.state, payload.medical_notes, payload.relationship, payload.gender)
        if not updated:
            raise HTTPException(status_code=404, detail="That family profile could not be found.")
        return {"message": "Family profile updated."}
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
        if payload.latitude is not None and payload.longitude is not None:
            snapshot = fetch_location_snapshot_for_coordinates(payload.latitude, payload.longitude, payload.accuracy)
        else:
            snapshot = fetch_location_snapshot(payload.city.strip(), payload.state.strip())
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
        "health_details_shared": bool(payload.share_health_details and answer_result.get("provider") == "gemini"),
        "health_details_sharing_requested": payload.share_health_details,
    }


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
        "ai": "Your chat question and public air-quality context are sent to the Gemini API. Age and health notes are included only when you enable the separate sharing option.",
        "prototype": "This is a local prototype. It is not a medical device or a production enterprise identity system. Do not expose it directly to the public internet.",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend:app", host="127.0.0.1", port=8000, reload=False)
