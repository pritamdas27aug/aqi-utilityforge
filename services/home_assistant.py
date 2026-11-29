"""Optional read-only connection to air-quality entities in Home Assistant.

Configuration is supplied in the local .env file. The application only reads
sensor states; it does not control purifiers, switches, fans, or vehicle systems.
"""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import quote

import requests

REQUEST_TIMEOUT = 8


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def get_home_assistant_air_readings() -> dict[str, Any]:
    base_url = os.getenv("HOME_ASSISTANT_URL", "").strip().rstrip("/")
    token = os.getenv("HOME_ASSISTANT_TOKEN", "").strip()
    raw_map = os.getenv("HOME_ASSISTANT_SENSOR_MAP", "").strip()
    if not (base_url and token and raw_map):
        return {
            "configured": False,
            "provider": "Home Assistant",
            "message": "No Home Assistant sensor connection is configured. Manual readings remain available.",
            "readings": [],
        }

    try:
        sensor_map = json.loads(raw_map)
    except json.JSONDecodeError as error:
        raise ValueError("HOME_ASSISTANT_SENSOR_MAP must contain valid JSON.") from error
    if not isinstance(sensor_map, dict):
        raise ValueError("HOME_ASSISTANT_SENSOR_MAP must be a JSON object keyed by room or vehicle name.")

    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    results: list[dict[str, Any]] = []
    for location_name, sensors in sensor_map.items():
        if not isinstance(sensors, dict):
            continue
        reading: dict[str, Any] = {
            "location_name": str(location_name),
            "location_type": "car" if "car" in str(location_name).lower() else "room",
            "source_label": "Home Assistant",
            "observed_at": None,
            "pm25": None,
            "pm10": None,
            "device_aqi": None,
            "sensor_entities": {},
        }
        for field, entity_key in (("pm25", "pm25"), ("pm10", "pm10"), ("device_aqi", "aqi")):
            entity_id = str(sensors.get(entity_key, "")).strip()
            if not entity_id:
                continue
            response = requests.get(
                f"{base_url}/api/states/{quote(entity_id, safe='.')}",
                headers=headers,
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            payload = response.json()
            reading[field] = _number(payload.get("state"))
            reading["observed_at"] = payload.get("last_updated") or reading["observed_at"]
            reading["sensor_entities"][entity_key] = entity_id
        if any(reading[field] is not None for field in ("pm25", "pm10", "device_aqi")):
            results.append(reading)

    return {
        "configured": True,
        "provider": "Home Assistant",
        "message": "Live readings are read from the configured Home Assistant sensor entities. UtilityForge does not control the devices.",
        "readings": results,
    }
