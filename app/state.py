"""Shared application state and cross-cutting helpers."""

from __future__ import annotations

import logging
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from typing import Any

from database import get_family_profiles, get_user_for_session
from fastapi import HTTPException, Request, Response
from security import password_matches

from app.config import get_settings

settings = get_settings()

APP_VERSION = settings.app_version
SESSION_COOKIE = settings.session_cookie
CSRF_COOKIE = settings.csrf_cookie
SESSION_DAYS = settings.session_days
COOKIE_SECURE = settings.cookie_secure
LOGIN_WINDOW_SECONDS = settings.login_window_seconds
LOGIN_MAX_FAILURES = settings.login_max_failures
LOGIN_IP_MAX_FAILURES = settings.login_ip_max_failures
RECOVERY_REQUEST_WINDOW_SECONDS = settings.recovery_request_window_seconds
RECOVERY_REQUEST_LIMIT = settings.recovery_request_limit
RECOVERY_IP_REQUEST_LIMIT = settings.recovery_ip_request_limit
RECOVERY_ANSWER_LIMIT = settings.recovery_answer_limit
SECURITY_HEADERS = settings.security_headers

logger = logging.getLogger("utilityforge")

_AUTH_FAILURES: dict[str, deque[float]] = defaultdict(deque)
_AUTH_IP_FAILURES: dict[str, deque[float]] = defaultdict(deque)
_RECOVERY_REQUESTS: dict[str, deque[float]] = defaultdict(deque)
_RECOVERY_IP_REQUESTS: dict[str, deque[float]] = defaultdict(deque)
_CHAT_REQUESTS: dict[str, deque[float]] = defaultdict(deque)
_NOTIFICATION_REQUESTS: dict[str, deque[float]] = defaultdict(deque)
_RATE_LIMIT_LOCK = threading.Lock()
_DUMMY_SALT = "00" * 16
_DUMMY_HASH = "00" * 64


def _normalize_host(value: str) -> str:
    host = value.strip().casefold().rstrip(".")
    for port in (":443", ":80"):
        if host.endswith(port):
            return host[: -len(port)]
    return host


def _platform_host() -> str:
    return _normalize_host(os.getenv("RENDER_EXTERNAL_HOSTNAME", ""))


def _allowed_hosts() -> set[str]:
    configured = {_normalize_host(value) for value in os.getenv("ALLOWED_HOSTS", "").split(",") if value.strip()}
    platform_host = _platform_host()
    if platform_host:
        configured.add(platform_host)
    if configured:
        return configured
    allowed = {"127.0.0.1:8000", "localhost:8000", "[::1]:8000"}
    if os.getenv("PYTEST_CURRENT_TEST"):
        allowed.add("testserver")
    return allowed


def _allowed_origins() -> set[str]:
    configured = {
        value.strip().rstrip("/").casefold() for value in os.getenv("ALLOWED_ORIGINS", "").split(",") if value.strip()
    }
    platform_host = _platform_host()
    if platform_host:
        configured.add(f"https://{platform_host}")
    if configured:
        return configured
    allowed = {
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://[::1]:8000",
    }
    if os.getenv("PYTEST_CURRENT_TEST"):
        allowed.add("http://testserver")
    return allowed


def _request_key(request: Request, username: str) -> str:
    host = request.client.host if request.client else "local"
    return f"{host}:{str(username).strip().casefold()}"


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "local"


def _check_rate_limit(
    bucket: dict[str, deque[float]],
    key: str,
    *,
    limit: int,
    window_seconds: int,
    message: str,
) -> None:
    now = time.monotonic()
    with _RATE_LIMIT_LOCK:
        entries = bucket[key]
        while entries and now - entries[0] > window_seconds:
            entries.popleft()
        if len(entries) >= limit:
            raise HTTPException(status_code=429, detail=message)


def _record_rate_limit(bucket: dict[str, deque[float]], key: str) -> None:
    with _RATE_LIMIT_LOCK:
        bucket[key].append(time.monotonic())


def _clear_rate_limit(bucket: dict[str, deque[float]], key: str) -> None:
    with _RATE_LIMIT_LOCK:
        bucket.pop(key, None)


def _perform_dummy_password_check(password: str) -> None:
    """Spend the same scrypt work for unknown usernames to reduce timing leaks."""
    password_matches(password, _DUMMY_SALT, _DUMMY_HASH)


def _set_csrf_cookie(response: Response) -> None:
    response.set_cookie(
        CSRF_COOKIE,
        secrets.token_urlsafe(24),
        httponly=False,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
        max_age=SESSION_DAYS * 24 * 60 * 60,
    )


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


def _delete_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/", secure=COOKIE_SECURE, httponly=True, samesite="lax")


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


__all__ = [
    "APP_VERSION",
    "COOKIE_SECURE",
    "CSRF_COOKIE",
    "LOGIN_IP_MAX_FAILURES",
    "LOGIN_MAX_FAILURES",
    "LOGIN_WINDOW_SECONDS",
    "RECOVERY_ANSWER_LIMIT",
    "RECOVERY_IP_REQUEST_LIMIT",
    "RECOVERY_REQUEST_LIMIT",
    "RECOVERY_REQUEST_WINDOW_SECONDS",
    "SECURITY_HEADERS",
    "SESSION_COOKIE",
    "SESSION_DAYS",
    "_AUTH_FAILURES",
    "_AUTH_IP_FAILURES",
    "_CHAT_REQUESTS",
    "_NOTIFICATION_REQUESTS",
    "_RATE_LIMIT_LOCK",
    "_RECOVERY_IP_REQUESTS",
    "_RECOVERY_REQUESTS",
    "_allowed_hosts",
    "_allowed_origins",
    "_check_rate_limit",
    "_clear_rate_limit",
    "_client_key",
    "_current_user",
    "_delete_session_cookie",
    "_normalize_host",
    "_owned_profile",
    "_perform_dummy_password_check",
    "_platform_host",
    "_record_rate_limit",
    "_request_key",
    "_session_payload",
    "_set_csrf_cookie",
    "_set_session_cookie",
    "logger",
]
