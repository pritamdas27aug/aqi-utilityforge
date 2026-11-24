import os
from pathlib import Path

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

os.environ.setdefault("APP_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))

import backend
import database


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
            "password": "A-strong-test-pass-123", "confirm_password": "A-strong-test-pass-123",
            "age": 34, "city": "Delhi", "state": "Delhi", "medical_notes": "",
        })
        assert registration.status_code == 200, registration.text
        assert client.cookies.get("utilityforge_session")

        # A second /api/me request represents a browser refresh using the same cookie.
        assert client.get("/api/me").status_code == 200
        profiles = client.get("/api/profiles").json()["profiles"]
        assert len(profiles) == 1
        primary_id = profiles[0]["id"]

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
