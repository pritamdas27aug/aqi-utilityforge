# services/daily_routine.py
"""Build a simple daily activity plan using the available air-quality context."""

from __future__ import annotations

from typing import Any


def describe_model_aqi(value: Any) -> tuple[str, str]:
    """Describe an Open-Meteo US AQI estimate without presenting it as an official national AQI."""
    try:
        aqi_value = float(value)
    except (TypeError, ValueError):
        return (
            "No model AQI value",
            "A modelled AQI value was not returned. Check a reliable local environmental monitoring source before making outdoor plans.",
        )

    if aqi_value <= 50:
        return (
            "Good (US AQI model scale)",
            "The model estimate is in the Good band on the US AQI scale. Local street-level conditions can still differ.",
        )
    if aqi_value <= 100:
        return (
            "Moderate (US AQI model scale)",
            "The model estimate is in the Moderate band on the US AQI scale. People who are unusually sensitive may prefer shorter or lighter outdoor exertion.",
        )
    if aqi_value <= 150:
        return (
            "Unhealthy for Sensitive Groups (US AQI model scale)",
            "Consider moving strenuous outdoor exercise indoors, especially for children, older adults, and people with known heart or lung conditions. Follow any personal plan provided by a clinician.",
        )
    if aqi_value <= 200:
        return (
            "Unhealthy (US AQI model scale)",
            "Prefer indoor activities and reduce prolonged outdoor exertion. Recheck local official readings before travelling.",
        )
    if aqi_value <= 300:
        return (
            "Very Unhealthy (US AQI model scale)",
            "Avoid strenuous outdoor activity and consider postponing non-essential outdoor plans. Check official local guidance.",
        )
    return (
        "Hazardous (US AQI model scale)",
        "Avoid outdoor exertion and follow official local public-health guidance. Seek medical help for urgent symptoms.",
    )


def build_daily_routine(profile: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    """Create morning, afternoon, and evening suggestions without inventing an AQI value."""
    model = snapshot.get("model") or {}
    current = model.get("current", {})
    aqi_value = current.get("us_aqi")
    category, guidance = describe_model_aqi(aqi_value)

    routine = [
        {
            "time": "Morning",
            "action": "Check the latest model timestamp and estimate before deciding on outdoor exercise or school activities.",
            "reason": "Air quality can vary during the day and between neighbourhoods.",
        },
        {
            "time": "Afternoon",
            "action": "Group errands and appointments into fewer journeys; use public transport or a shared ride when practical.",
            "reason": "Fewer separate vehicle journeys can reduce avoidable travel emissions.",
        },
        {
            "time": "Evening",
            "action": "Recheck local readings before outdoor sports, walks, or long periods outside.",
            "reason": "A morning reading should not be treated as a guarantee about evening conditions.",
        },
    ]

    if aqi_value is not None:
        try:
            numeric_aqi = float(aqi_value)
        except (TypeError, ValueError):
            numeric_aqi = None
        if numeric_aqi is not None and numeric_aqi >= 101:
            routine[0]["action"] = (
                "Choose an indoor exercise option and check the latest local air-quality information before school or work travel."
            )
            routine[2]["action"] = (
                "Prefer indoor recreation rather than strenuous outdoor sports while the model estimate remains elevated."
            )

    member_name = profile.get("member_name")
    if not member_name:
        member_name = "You" if bool(profile.get("is_primary")) else "Selected household member"
    return {
        "member": member_name,
        "location": f"{snapshot.get('city', profile.get('city', ''))}, {snapshot.get('state', profile.get('state', ''))}",
        "model_aqi": aqi_value,
        "model_category": category,
        "model_guidance": guidance,
        "routine": routine,
        "data_note": "The routine uses a modelled US AQI estimate when available. It is not an official national AQI and is not a route-level exposure measurement.",
    }
