"""Environment-backed application configuration.

The settings object is intentionally plain Python: an empty environment value
must never prevent the application from starting.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"
APP_VERSION = "2.2.0"


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name, "").strip()
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default


class Settings:
    """Runtime constants and security policy values."""

    def __init__(self) -> None:
        self.app_version = APP_VERSION
        self.session_cookie = "utilityforge_session"
        self.csrf_cookie = "utilityforge_csrf"
        self.session_days = _env_int("SESSION_DAYS", 30)
        self.cookie_secure = _env_bool("COOKIE_SECURE")
        self.login_window_seconds = 15 * 60
        self.login_max_failures = 5
        self.login_ip_max_failures = 20
        self.recovery_request_window_seconds = 15 * 60
        self.recovery_request_limit = 5
        self.recovery_ip_request_limit = 20
        self.recovery_answer_limit = 5
        self.security_headers: dict[str, str] = {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "geolocation=(self), camera=(), microphone=()",
            "Content-Security-Policy": (
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' "
                "https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; "
                "img-src 'self' data:; connect-src 'self'; worker-src 'self'; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
            ),
        }

    def as_dict(self) -> dict[str, Any]:
        """Return a copy suitable for diagnostics; no secret values are included."""
        return {
            "app_version": self.app_version,
            "session_days": self.session_days,
            "cookie_secure": self.cookie_secure,
            "login_window_seconds": self.login_window_seconds,
            "login_max_failures": self.login_max_failures,
            "recovery_request_limit": self.recovery_request_limit,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
