import os
import sqlite3
from pathlib import Path

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

os.environ.setdefault("APP_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))

import backend
import database
from security import hash_password


RECOVERY = {
    "recovery_question": "What was your first pet's name?",
    "recovery_answer": "  Luna  ",
}

SAMPLE_SNAPSHOT = {
    "city": "Delhi", "state": "Delhi",
    "model_status": "available", "model_error": None,
    "model": {
        "current": {"time": "2026-11-23T15:00", "us_aqi": 142, "pm2_5": 55.2, "pm10": 91.4},
        "current_category": "Unhealthy for sensitive groups", "current_tone": "warn",
        "forecast": [], "source": "Open-Meteo / CAMS Global",
        "source_url": "https://open-meteo.com/en/docs/air-quality-api",
    },
}


def test_end_to_end_account_session_profiles_and_app_routes(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_FILE", tmp_path / "utilityforge-test.db")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-present")
    database.initialize_database()

    monkeypatch.setattr(backend, "fetch_location_snapshot", lambda city, state: {**SAMPLE_SNAPSHOT, "city": city, "state": state})
    monkeypatch.setattr(backend, "fetch_location_snapshot_for_coordinates", lambda latitude, longitude, accuracy=None: {
        **SAMPLE_SNAPSHOT, "city": "Your current location", "location_mode": "browser_geolocation",
        "model": {**SAMPLE_SNAPSHOT["model"], "location": {"name": "Your current location", "latitude": latitude, "longitude": longitude}},
    })
    monkeypatch.setattr(backend, "generate_air_quality_answer", lambda question, profile, snapshot, share: {
        "answer": "Test assistant answer.", "provider": "local_fallback", "notice": "Test fallback"
    })

    with TestClient(backend.app) as client:
        landing = client.get("/")
        assert landing.status_code == 200
        csrf = client.cookies.get("utilityforge_csrf")
        assert csrf
        headers = {"X-CSRF-Token": csrf}

        registration = client.post("/api/auth/register", headers=headers, json={
            "username": "test-household", "display_name": "Test Household",
            "email": "household@example.com",
            "password": "A-strong-test-pass-123", "confirm_password": "A-strong-test-pass-123",
            "age": 34, "city": "Delhi", "state": "Delhi", "medical_notes": "",
            **RECOVERY,
        })
        assert registration.status_code == 200, registration.text
        assert client.cookies.get("utilityforge_session")

        # A second /api/me request represents a browser refresh using the same cookie.
        assert client.get("/api/me").status_code == 200
        profiles = client.get("/api/profiles").json()["profiles"]
        assert len(profiles) == 1
        primary_id = profiles[0]["id"]
        assert profiles[0]["is_primary"] is True
        assert profiles[0]["relationship"] == "You"

        edit_owner = client.put(f"/api/profiles/{primary_id}", headers=headers, json={
            "member_name": "Test Household", "relationship": "You", "age": 34,
            "city": "Delhi", "state": "Delhi", "medical_notes": "", "gender": "Prefer not to say",
        })
        assert edit_owner.status_code == 200, edit_owner.text
        assert edit_owner.json()["message"] == "Your profile updated."

        add_member = client.post("/api/profiles", headers=headers, json={
            "member_name": "Test Child", "relationship": "Child", "age": 8,
            "city": "Delhi", "state": "Delhi", "medical_notes": "", "gender": "Female",
        })
        assert add_member.status_code == 200, add_member.text
        child_id = add_member.json()["profile_id"]

        edit_member = client.put(f"/api/profiles/{child_id}", headers=headers, json={
            "member_name": "Test Child Updated", "relationship": "Child", "age": 9,
            "city": "Delhi", "state": "Delhi", "medical_notes": "", "gender": "Female",
        })
        assert edit_member.status_code == 200, edit_member.text
        assert edit_member.json()["message"] == "Family profile updated."
        profiles_after_edit = client.get("/api/profiles").json()["profiles"]
        assert next(item for item in profiles_after_edit if item["id"] == child_id)["gender"] == "Female"

        aq = client.post("/api/air-quality", headers=headers, json={"city": "Delhi", "state": "Delhi"})
        assert aq.status_code == 200
        assert aq.json()["model"]["current"]["us_aqi"] == 142

        gps = client.post("/api/air-quality/coordinates", headers=headers, json={"latitude": 51.5072, "longitude": -0.1276, "accuracy": 30})
        assert gps.status_code == 200, gps.text
        assert gps.json()["location_mode"] == "browser_geolocation"
        assert gps.json()["model"]["location"]["latitude"] == 51.5072

        chat = client.post("/api/chat", headers=headers, json={
            "question": "What should I consider?", "profile_id": primary_id,
            "city": "Delhi", "state": "Delhi", "share_health_details": False,
        })
        assert chat.status_code == 200
        assert chat.json()["provider"] == "local_fallback"
        assert chat.json()["answer"] == "Test assistant answer."

        chat_with_gps = client.post("/api/chat", headers=headers, json={
            "question": "What should I consider near me?", "profile_id": primary_id,
            "city": "London", "state": "United Kingdom", "share_health_details": False,
            "latitude": 51.5072, "longitude": -0.1276,
        })
        assert chat_with_gps.status_code == 200, chat_with_gps.text
        assert chat_with_gps.json()["snapshot"]["location_mode"] == "browser_geolocation"

        plan = client.post("/api/daily-plan", headers=headers, json={
            "profile_id": primary_id, "city": "Delhi", "state": "Delhi",
            "trip_count": 2, "travel_mode": "Public transport",
        })
        assert plan.status_code == 200
        assert plan.json()["snapshot"]["model"]["current"]["us_aqi"] == 142

        assert client.get("/api/indoor-guidance?room=Bedroom").status_code == 200
        recorded = client.post("/api/indoor-readings", headers=headers, json={
            "location_name": "Living room", "location_type": "room", "pm25": 8.5,
            "pm10": 17.0, "device_aqi": None, "source_label": "Test monitor", "notes": "Windows closed",
        })
        assert recorded.status_code == 200, recorded.text
        reading_history = client.get("/api/indoor-readings?location_name=Living%20room")
        assert reading_history.status_code == 200
        assert reading_history.json()["readings"][0]["pm25"] == 8.5
        status = client.get("/api/status").json()
        assert status["air_quality"]["open_meteo_cams"]["available_without_key"] is True
        assert "cpcb_station_data" not in status["air_quality"]

        removal = client.delete(f"/api/profiles/{child_id}", headers=headers)
        assert removal.status_code == 200
        signout = client.post("/api/auth/logout", headers=headers)
        assert signout.status_code == 200
        assert client.get("/api/me").status_code == 401


def test_legacy_database_gets_recovery_columns(tmp_path, monkeypatch):
    database_file = tmp_path / "legacy.db"
    connection = sqlite3.connect(database_file)
    connection.execute("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            display_name TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    salt, saved_hash = hash_password("A-strong-test-pass-123")
    connection.execute(
        "INSERT INTO users (username, display_name, password_salt, password_hash) VALUES (?, ?, ?, ?)",
        ("legacy-user", "Legacy User", salt, saved_hash),
    )
    connection.commit()
    connection.close()

    monkeypatch.setattr(database, "DATABASE_FILE", database_file)
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    database.initialize_database()

    connection = sqlite3.connect(database_file)
    columns = {row[1] for row in connection.execute("PRAGMA table_info(users)").fetchall()}
    connection.close()
    assert {"recovery_question", "recovery_answer_salt", "recovery_answer_hash"} <= columns
    assert database.sign_in("legacy-user", "A-strong-test-pass-123") is not None
    assert database.set_user_recovery_question(1, "First pet?", "Luna") == "First pet?"
    assert database.verify_recovery_answer(1, "  luna  ") is True


def test_password_reset_flow_with_recovery_question(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_FILE", tmp_path / "reset-test.db")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    database.initialize_database()

    with TestClient(backend.app) as client:
        assert client.get("/").status_code == 200
        headers = {"X-CSRF-Token": client.cookies.get("utilityforge_csrf")}
        registration = client.post("/api/auth/register", headers=headers, json={
            "username": "reset-user", "display_name": "Reset User",
            "password": "A-strong-test-pass-123", "confirm_password": "A-strong-test-pass-123",
            "age": 34, "city": "Delhi", "state": "Delhi", "medical_notes": "",
            **RECOVERY,
        })
        assert registration.status_code == 200, registration.text
        summary = client.get("/api/settings-summary").json()
        assert summary["recovery_question"] == RECOVERY["recovery_question"]

        missing = client.post("/api/auth/recovery-question", headers=headers, json={
            "username": "unknown-user",
        })
        assert missing.status_code == 404

        asked = client.post("/api/auth/recovery-question", headers=headers, json={
            "username": "RESET-USER",
        })
        assert asked.status_code == 200, asked.text
        asked_result = asked.json()
        assert asked_result["question"] == RECOVERY["recovery_question"]
        assert RECOVERY["recovery_answer"].strip() not in asked_result["question"]
        token = asked_result["reset_token"]
        assert len(token) >= 20

        wrong_answer = client.post("/api/auth/reset-password", headers=headers, json={
            "token": token, "answer": "wrong pet",
            "password": "New-strong-pass-456", "confirm_password": "New-strong-pass-456",
        })
        assert wrong_answer.status_code == 400
        assert "incorrect" in wrong_answer.json()["detail"].lower()

        mismatch = client.post("/api/auth/reset-password", headers=headers, json={
            "token": token, "answer": RECOVERY["recovery_answer"],
            "password": "New-strong-pass-456", "confirm_password": "Different-pass-456",
        })
        assert mismatch.status_code == 400

        invalid = client.post("/api/auth/reset-password", headers=headers, json={
            "token": "not-a-real-reset-token-with-enough-characters", "answer": RECOVERY["recovery_answer"],
            "password": "New-strong-pass-456", "confirm_password": "New-strong-pass-456",
        })
        assert invalid.status_code == 400

        reset = client.post("/api/auth/reset-password", headers=headers, json={
            "token": token, "answer": RECOVERY["recovery_answer"],
            "password": "New-strong-pass-456", "confirm_password": "New-strong-pass-456",
        })
        assert reset.status_code == 200, reset.text
        assert client.get("/api/me").status_code == 401
        assert client.post("/api/auth/login", headers=headers, json={
            "username": "reset-user", "password": "A-strong-test-pass-123",
        }).status_code == 401
        assert client.post("/api/auth/login", headers=headers, json={
            "username": "reset-user", "password": "New-strong-pass-456",
        }).status_code == 200

        reused = client.post("/api/auth/reset-password", headers=headers, json={
            "token": token, "answer": RECOVERY["recovery_answer"],
            "password": "Another-pass-789", "confirm_password": "Another-pass-789",
        })
        assert reused.status_code == 400

        changed = client.post("/api/account/recovery-question", headers=headers, json={
            "question": "What was your childhood nickname?", "answer": "Moonbeam",
        })
        assert changed.status_code == 200, changed.text
        assert client.get("/api/settings-summary").json()["recovery_question"] == "What was your childhood nickname?"

        second_ask = client.post("/api/auth/recovery-question", headers=headers, json={
            "username": "reset-user",
        })
        assert second_ask.status_code == 200, second_ask.text
        second_reset = client.post("/api/auth/reset-password", headers=headers, json={
            "token": second_ask.json()["reset_token"], "answer": " moonBEAM ",
            "password": "Third-strong-pass-789", "confirm_password": "Third-strong-pass-789",
        })
        assert second_reset.status_code == 200, second_reset.text


def test_chat_prefers_city_mentioned_in_question(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_FILE", tmp_path / "chat-location-test.db")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    database.initialize_database()
    captured = []
    coordinates_called = []
    monkeypatch.setattr(
        backend,
        "find_question_location",
        lambda question, excluded: {"city": "Gurugram", "state": "Haryana", "candidate": "Gurugram"},
    )
    monkeypatch.setattr(
        backend,
        "fetch_location_snapshot_for_coordinates",
        lambda *args: coordinates_called.append(args) or SAMPLE_SNAPSHOT,
    )
    monkeypatch.setattr(
        backend,
        "fetch_location_snapshot",
        lambda city, state: captured.append((city, state)) or {**SAMPLE_SNAPSHOT, "city": city, "state": state},
    )
    monkeypatch.setattr(
        backend,
        "generate_air_quality_answer",
        lambda question, profile, snapshot, share: {"answer": "Test answer.", "provider": "local_fallback", "notice": ""},
    )

    with TestClient(backend.app) as client:
        assert client.get("/").status_code == 200
        csrf = client.cookies.get("utilityforge_csrf")
        headers = {"X-CSRF-Token": csrf}
        registration = client.post("/api/auth/register", headers=headers, json={
            "username": "chat-location", "display_name": "Pritam",
            "email": "chat-location@example.com",
            "password": "A-strong-test-pass-123", "confirm_password": "A-strong-test-pass-123",
            "age": 34, "city": "Delhi", "state": "Delhi", "medical_notes": "",
            **RECOVERY,
        })
        assert registration.status_code == 200, registration.text
        profile_id = client.get("/api/profiles").json()["profiles"][0]["id"]
        response = client.post("/api/chat", headers=headers, json={
            "question": "Is it good to take a walk in Gurugram this evening?",
            "profile_id": profile_id, "city": "Delhi", "state": "Delhi",
            "share_health_details": False,
            "latitude": 28.6139, "longitude": 77.2090,
        })
        assert response.status_code == 200, response.text
    assert captured == [("Gurugram", "Haryana")]
    assert coordinates_called == []


def test_notifications_generate_ai_advice_and_store_history(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_FILE", tmp_path / "notifications-test.db")
    monkeypatch.setenv("APP_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    database.initialize_database()
    monkeypatch.setattr(
        backend,
        "fetch_location_snapshot",
        lambda city, state: {**SAMPLE_SNAPSHOT, "city": city, "state": state},
    )
    calls = []

    def fake_answer(question, profile, snapshot, share):
        calls.append((question, share))
        return {
            "answer": "• US AQI 142 is unhealthy for sensitive groups. Keep windows closed and use a mask outdoors.",
            "provider": "ollama",
            "notice": "",
        }

    monkeypatch.setattr(backend, "generate_air_quality_answer", fake_answer)

    with TestClient(backend.app) as client:
        assert client.get("/").status_code == 200
        csrf = client.cookies.get("utilityforge_csrf")
        headers = {"X-CSRF-Token": csrf}
        registration = client.post("/api/auth/register", headers=headers, json={
            "username": "notify-user", "display_name": "Pritam",
            "email": "notify-user@example.com",
            "password": "A-strong-test-pass-123", "confirm_password": "A-strong-test-pass-123",
            "age": 34, "city": "Delhi", "state": "Delhi", "medical_notes": "asthma",
            **RECOVERY,
        })
        assert registration.status_code == 200, registration.text
        assert client.get("/api/notifications").json() == {"notifications": []}

        created = client.post("/api/notifications/check", headers=headers, json={"city": "Delhi", "state": "Delhi"})
        assert created.status_code == 200, created.text
        notification = created.json()
        assert notification["title"] == "Sensitive groups take care · US AQI 142"
        assert notification["body"].startswith("US AQI 142")
        assert "•" not in notification["body"]
        assert notification["aqi"] == 142
        assert notification["category"] == "Unhealthy for sensitive groups"
        assert notification["location_label"] == "Delhi, Delhi"
        assert notification["provider"] == "ollama"
        assert notification["is_read"] is False
        assert calls and calls[0][1] is False
        assert "mask is advisable" in calls[0][0]

        history = client.get("/api/notifications").json()["notifications"]
        assert len(history) == 1
        assert history[0]["id"] == notification["id"]

        read = client.post(f"/api/notifications/{notification['id']}/read", headers=headers, json={})
        assert read.status_code == 200
        assert client.get("/api/notifications").json()["notifications"][0]["is_read"] is True

        second = client.post("/api/notifications/check", headers=headers, json={"city": "Delhi", "state": "Delhi"})
        assert second.status_code == 200
        assert client.get("/api/notifications").json()["notifications"][0]["id"] == second.json()["id"]
        read_all = client.post("/api/notifications/read-all", headers=headers, json={})
        assert read_all.json()["updated"] == 1
        assert all(item["is_read"] for item in client.get("/api/notifications").json()["notifications"])


def test_service_worker_is_served_with_root_scope(tmp_path):
    with TestClient(backend.app) as client:
        response = client.get("/sw.js")
        assert response.status_code == 200
        assert response.headers["service-worker-allowed"] == "/"
        assert "notificationclick" in response.text


def test_browser_probe_routes_do_not_return_404():
    with TestClient(backend.app) as client:
        assert client.get("/favicon.ico").status_code == 204
        assert client.get("/.well-known/appspecific/com.chrome.devtools.json").status_code == 204
        assert client.get("/static/favicon.svg").status_code == 200
