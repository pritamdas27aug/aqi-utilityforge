# services/indoor_air.py
"""Provide general, practical steps for reducing common indoor pollution sources."""

from __future__ import annotations

from typing import Any


def get_indoor_air_guidance(profile: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Return a beginner-friendly indoor air checklist for a household."""
    return [
        {
            "step": "Reduce pollution made inside the home",
            "what_to_do": "Keep indoor smoking, incense, candles, and unnecessary burning to a minimum. Use kitchen exhaust while cooking and avoid letting cooking fumes spread through the home.",
            "why_it_matters": "Smoke and cooking activities can add particles and gases to indoor air.",
        },
        {
            "step": "Use a suitable air cleaner when available",
            "what_to_do": "Choose a correctly sized particle filter (such as a HEPA-based cleaner) for the room, keep doors and windows positioned as the manufacturer recommends, and replace filters on schedule.",
            "why_it_matters": "A properly sized and maintained particle filter can reduce airborne particles in the room where it operates.",
        },
        {
            "step": "Clean without raising extra dust",
            "what_to_do": "Use damp dusting and wet mopping rather than dry sweeping that throws settled dust back into the air.",
            "why_it_matters": "Damp cleaning helps collect dust instead of pushing it back into the room air.",
        },
        {
            "step": "Choose ventilation times carefully",
            "what_to_do": "Ventilate when outdoor air is cleaner, and limit open-window time during local pollution peaks or nearby smoke events.",
            "why_it_matters": "Outdoor pollution can enter a home, but a home also needs a safe way to manage indoor moisture and other pollutants.",
        },
        {
            "step": "Avoid devices that intentionally make ozone",
            "what_to_do": "Do not use ozone generators as air cleaners. Do not treat houseplants as a replacement for source control or a properly maintained air cleaner.",
            "why_it_matters": "The aim is to reduce pollution, not add another gas or rely on an ineffective substitute.",
        },
    ]
