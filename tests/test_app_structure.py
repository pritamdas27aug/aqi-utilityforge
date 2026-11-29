"""Tests for the packaged app assembly and shared modules."""

from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path

import backend
from app import services
from app.config import APP_VERSION, WEB_DIR, get_settings
from app.main import app
from app.state import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    _allowed_hosts,
    _allowed_origins,
    _check_rate_limit,
    _clear_rate_limit,
    _client_key,
    _normalize_host,
    _record_rate_limit,
    _session_payload,
    _set_csrf_cookie,
    _set_session_cookie,
)
from fastapi import HTTPException, Response

PROJECT = Path(__file__).resolve().parent.parent


def test_backend_is_a_compatibility_shim() -> None:
    assert backend.app is app
    assert backend.APP_VERSION == APP_VERSION
    assert backend.SESSION_COOKIE == SESSION_COOKIE


def test_all_expected_api_routes_are_mounted_exactly_once() -> None:
    paths = app.openapi()["paths"]
    assert paths, "no API routes are mounted"

    expected = {
        "/api/health",
        "/api/status",
        "/api/me",
        "/api/auth/register",
        "/api/auth/login",
        "/api/auth/logout",
        "/api/auth/recovery-question",
        "/api/auth/reset-password",
        "/api/account/recovery-question",
        "/api/profiles",
        "/api/air-quality",
        "/api/air-quality/coordinates",
        "/api/chat",
        "/api/notifications",
        "/api/notifications/check",
        "/api/notifications/read-all",
        "/api/daily-plan",
        "/api/indoor-guidance",
        "/api/indoor-readings",
        "/api/indoor-device/readings",
        "/api/settings-summary",
    }
    assert expected <= set(paths)
    assert (WEB_DIR / "index.html").is_file()


def test_settings_are_plain_python_and_contain_no_secrets() -> None:
    source = (PROJECT / "app" / "config.py").read_text(encoding="utf-8")
    assert "pydantic_settings" not in source
    settings = get_settings()
    assert settings.app_version == APP_VERSION
    assert set(settings.as_dict()) == {
        "app_version",
        "session_days",
        "cookie_secure",
        "login_window_seconds",
        "login_max_failures",
        "recovery_request_limit",
    }
    assert "key" not in settings.as_dict()


def test_service_facade_is_the_single_router_dependency() -> None:
    for name in services.__all__:
        assert hasattr(services, name)
    router_sources = "".join(path.read_text(encoding="utf-8") for path in (PROJECT / "app" / "routers").glob("*.py"))
    assert "services." in router_sources


def test_host_and_origin_helpers(monkeypatch) -> None:
    assert _normalize_host(" Example.COM:443. ") == "example.com"
    monkeypatch.setenv("ALLOWED_HOSTS", "one.example, two.example:80")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://one.example/, https://two.example")
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "")
    assert _allowed_hosts() == {"one.example", "two.example"}
    assert _allowed_origins() == {"https://one.example", "https://two.example"}


def test_rate_limit_helpers() -> None:
    bucket: dict[str, deque[float]] = defaultdict(deque)
    key = "test-key"
    _record_rate_limit(bucket, key)
    assert key in bucket
    _clear_rate_limit(bucket, key)
    assert key not in bucket

    try:
        _check_rate_limit(
            bucket,
            key,
            limit=0,
            window_seconds=60,
            message="limited",
        )
    except HTTPException as error:
        assert error.status_code == 429
    else:
        raise AssertionError("rate limit was not enforced")


def test_cookie_and_session_helpers() -> None:
    response = Response()
    _set_csrf_cookie(response)
    _set_session_cookie(response, "token", False)
    cookies = response.headers.getlist("set-cookie")
    assert any(CSRF_COOKIE in value for value in cookies)
    assert any(SESSION_COOKIE in value for value in cookies)
    assert _session_payload({"id": 1, "username": "user", "display_name": "User"}) == {
        "id": 1,
        "username": "user",
        "display_name": "User",
    }


def test_client_key_helper() -> None:
    from fastapi import Request

    request = Request({"type": "http", "client": ("127.0.0.1", 1234), "headers": []})
    assert _client_key(request) == "127.0.0.1"


def test_backend_service_wrappers_delegate(monkeypatch) -> None:
    monkeypatch.setattr(backend.services, "fetch_location_snapshot", lambda *args: ("snapshot", args))
    monkeypatch.setattr(backend.services, "fetch_location_snapshot_for_coordinates", lambda *args: ("coords", args))
    monkeypatch.setattr(backend.services, "find_question_location", lambda *args: ("question", args))
    monkeypatch.setattr(backend.services, "generate_air_quality_answer", lambda *args: ("answer", args))
    monkeypatch.setattr(backend.services, "assistant_status", lambda: "ready")
    monkeypatch.setattr(backend.services, "build_daily_routine", lambda *args: ("plan", args))
    monkeypatch.setattr(backend.services, "get_home_assistant_air_readings", lambda: "readings")
    monkeypatch.setattr(backend.services, "get_indoor_air_guidance", lambda: "guidance")
    monkeypatch.setattr(backend.services, "is_self_profile", lambda *args: ("self", args))
    monkeypatch.setattr(backend.services, "suggest_lower_emission_choices", lambda *args: ("choices", args))

    assert backend.fetch_location_snapshot(" Delhi ", "") == ("snapshot", (" Delhi ", ""))
    assert backend.fetch_location_snapshot_for_coordinates(1, 2, 3) == ("coords", (1, 2, 3))
    assert backend.find_question_location("question", []) == ("question", ("question", []))
    assert backend.generate_air_quality_answer("q", {}, {}, False) == ("answer", ("q", {}, {}, False))
    assert backend.assistant_status() == "ready"
    assert backend.build_daily_routine({}, {}) == ("plan", ({}, {}))
    assert backend.get_home_assistant_air_readings() == "readings"
    assert backend.get_indoor_air_guidance() == "guidance"
    assert backend.is_self_profile({}) == ("self", ({},))
    assert backend.suggest_lower_emission_choices(2, "walk") == ("choices", (2, "walk"))
