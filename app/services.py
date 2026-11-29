"""Service facade used by routers.

Routing code calls through this module so tests can replace a provider or
air-quality dependency in one place without knowing which router uses it.
"""

from __future__ import annotations

from services.air_quality import (
    fetch_location_snapshot,
    fetch_location_snapshot_for_coordinates,
    find_question_location,
)
from services.assistant import assistant_status, generate_air_quality_answer, is_self_profile
from services.daily_routine import build_daily_routine
from services.home_assistant import get_home_assistant_air_readings
from services.indoor_air import get_indoor_air_guidance
from services.sustainable_choices import suggest_lower_emission_choices

__all__ = [
    "assistant_status",
    "build_daily_routine",
    "fetch_location_snapshot",
    "fetch_location_snapshot_for_coordinates",
    "find_question_location",
    "generate_air_quality_answer",
    "get_home_assistant_air_readings",
    "get_indoor_air_guidance",
    "is_self_profile",
    "suggest_lower_emission_choices",
]
