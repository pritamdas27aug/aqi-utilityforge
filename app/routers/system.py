"""Public health/status routes."""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter

from app import services
from app.state import APP_VERSION

router = APIRouter()


@router.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "application": "UtilityForge", "version": APP_VERSION}


@router.get("/api/status")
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
            "home_assistant_configured": bool(
                os.getenv("HOME_ASSISTANT_URL", "").strip()
                and os.getenv("HOME_ASSISTANT_TOKEN", "").strip()
                and os.getenv("HOME_ASSISTANT_SENSOR_MAP", "").strip()
            ),
            "home_assistant_provider": "Home Assistant REST API",
        },
        "assistant": services.assistant_status(),
    }
