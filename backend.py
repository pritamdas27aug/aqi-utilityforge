"""Backward-compatible shim for the packaged FastAPI application."""

from __future__ import annotations

from typing import Any

from app import services
from app.config import APP_VERSION, BASE_DIR, WEB_DIR
from app.main import app
from app.state import (
    _AUTH_FAILURES,
    _AUTH_IP_FAILURES,
    _CHAT_REQUESTS,
    _NOTIFICATION_REQUESTS,
    _RECOVERY_IP_REQUESTS,
    _RECOVERY_REQUESTS,
    COOKIE_SECURE,
    CSRF_COOKIE,
    LOGIN_IP_MAX_FAILURES,
    LOGIN_MAX_FAILURES,
    LOGIN_WINDOW_SECONDS,
    RECOVERY_ANSWER_LIMIT,
    RECOVERY_IP_REQUEST_LIMIT,
    RECOVERY_REQUEST_LIMIT,
    RECOVERY_REQUEST_WINDOW_SECONDS,
    SECURITY_HEADERS,
    SESSION_COOKIE,
    SESSION_DAYS,
    _allowed_hosts,
    _allowed_origins,
    _check_rate_limit,
    _clear_rate_limit,
    _client_key,
    _current_user,
    _delete_session_cookie,
    _normalize_host,
    _owned_profile,
    _perform_dummy_password_check,
    _platform_host,
    _record_rate_limit,
    _request_key,
    _session_payload,
    _set_csrf_cookie,
    _set_session_cookie,
    logger,
)
from database import (
    add_family_profile,
    add_indoor_reading,
    add_notification,
    consume_password_reset,
    create_account,
    create_auth_session,
    create_password_reset,
    delete_auth_session,
    get_account_recovery_question,
    get_family_profiles,
    get_indoor_readings,
    get_notifications,
    get_password_reset_owner,
    get_user_for_session,
    get_user_recovery_question,
    initialize_database,
    invalidate_password_resets,
    mark_all_notifications_read,
    mark_notification_read,
    record_password_reset_failure,
    remove_family_profile,
    set_user_password,
    set_user_recovery_question,
    sign_in,
    update_family_profile,
    verify_recovery_answer,
    verify_user_password,
)
from security import create_reset_token, password_matches

__all__ = [
    "APP_VERSION",
    "BASE_DIR",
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
    "WEB_DIR",
    "_AUTH_FAILURES",
    "_AUTH_IP_FAILURES",
    "_CHAT_REQUESTS",
    "_NOTIFICATION_REQUESTS",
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
    "add_family_profile",
    "add_indoor_reading",
    "add_notification",
    "app",
    "assistant_status",
    "build_daily_routine",
    "consume_password_reset",
    "create_account",
    "create_auth_session",
    "create_password_reset",
    "create_reset_token",
    "delete_auth_session",
    "fetch_location_snapshot",
    "fetch_location_snapshot_for_coordinates",
    "find_question_location",
    "generate_air_quality_answer",
    "get_account_recovery_question",
    "get_family_profiles",
    "get_home_assistant_air_readings",
    "get_indoor_air_guidance",
    "get_indoor_readings",
    "get_notifications",
    "get_password_reset_owner",
    "get_user_for_session",
    "get_user_recovery_question",
    "initialize_database",
    "invalidate_password_resets",
    "is_self_profile",
    "logger",
    "mark_all_notifications_read",
    "mark_notification_read",
    "password_matches",
    "record_password_reset_failure",
    "remove_family_profile",
    "services",
    "set_user_password",
    "set_user_recovery_question",
    "sign_in",
    "suggest_lower_emission_choices",
    "update_family_profile",
    "verify_recovery_answer",
    "verify_user_password",
]


def fetch_location_snapshot(*args: Any, **kwargs: Any) -> Any:
    return services.fetch_location_snapshot(*args, **kwargs)


def fetch_location_snapshot_for_coordinates(*args: Any, **kwargs: Any) -> Any:
    return services.fetch_location_snapshot_for_coordinates(*args, **kwargs)


def find_question_location(*args: Any, **kwargs: Any) -> Any:
    return services.find_question_location(*args, **kwargs)


def generate_air_quality_answer(*args: Any, **kwargs: Any) -> Any:
    return services.generate_air_quality_answer(*args, **kwargs)


def assistant_status() -> Any:
    return services.assistant_status()


def build_daily_routine(*args: Any, **kwargs: Any) -> Any:
    return services.build_daily_routine(*args, **kwargs)


def get_home_assistant_air_readings() -> Any:
    return services.get_home_assistant_air_readings()


def get_indoor_air_guidance() -> Any:
    return services.get_indoor_air_guidance()


def is_self_profile(*args: Any, **kwargs: Any) -> Any:
    return services.is_self_profile(*args, **kwargs)


def suggest_lower_emission_choices(*args: Any, **kwargs: Any) -> Any:
    return services.suggest_lower_emission_choices(*args, **kwargs)
