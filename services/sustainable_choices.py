# services/sustainable_choices.py
"""Suggest practical lower-emission alternatives for everyday journeys."""

from __future__ import annotations


def suggest_lower_emission_choices(number_of_trips: int, usual_travel_mode: str) -> list[dict[str, str]]:
    """Return realistic ways to reduce unnecessary vehicle journeys."""
    suggestions: list[dict[str, str]] = []
    if number_of_trips >= 2:
        suggestions.append(
            {
                "idea": "Combine errands into one planned journey",
                "reason": "A single organised outing can avoid repeated starts and separate vehicle trips.",
            }
        )
    if usual_travel_mode in {"Private car", "Taxi or ride-hailing", "Motorcycle or scooter"}:
        suggestions.append(
            {
                "idea": "Check public transport or a shared ride",
                "reason": "A bus, metro, or shared journey may reduce the number of individual vehicles on the road.",
            }
        )
    elif usual_travel_mode == "Public transport":
        suggestions.append(
            {
                "idea": "Keep using public transport where it is practical",
                "reason": "Sharing a vehicle can reduce the number of separate trips compared with everyone travelling alone.",
            }
        )
    if usual_travel_mode in {"Not decided", "Private car", "Taxi or ride-hailing"}:
        suggestions.append(
            {
                "idea": "Consider walking or cycling only when the route and air conditions are suitable",
                "reason": "Active travel can replace a short vehicle journey, but it should not be encouraged when outdoor pollution or traffic exposure is high.",
            }
        )
    suggestions.append(
        {
            "idea": "Ask whether one appointment or task can be handled remotely",
            "reason": "A video call, online appointment, or delivery can sometimes remove a journey altogether.",
        }
    )
    return suggestions
