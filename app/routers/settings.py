"""Settings routes."""

from __future__ import annotations

from typing import Any

from database import get_user_recovery_question
from fastapi import APIRouter, Depends

from app.state import _current_user

router = APIRouter()


@router.get("/api/settings-summary")
def settings_summary(user: dict[str, Any] = Depends(_current_user)) -> dict[str, Any]:
    return {
        "storage": (
            "Accounts and household profiles are stored in a local SQLite database. "
            "Family profile details are encrypted before being saved."
        ),
        "passwords": ("Passwords are stored as salted scrypt hashes. The original password is not stored."),
        "sessions": (
            "Sign-in uses a random, server-validated session cookie. The default remember-device period is 30 days."
        ),
        "recovery_question": get_user_recovery_question(user["id"]),
        "ai": (
            "Your chat question and public air-quality context are sent to an AI model "
            "for monitoring and analysis. Age and health notes are included only when "
            "you enable the separate sharing option."
        ),
        "prototype": (
            "This is a local prototype. It is not a medical device or a production "
            "enterprise identity system. Do not expose it directly to the public internet."
        ),
    }


settings_router = router
