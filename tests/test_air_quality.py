import logging
import os
from unittest.mock import Mock

import pytest
import requests

from services import air_quality, assistant

MODEL_SAMPLE = {
    "status": "available",
    "location": {
        "name": "New Delhi",
        "state": "Delhi",
        "country": "India",
        "latitude": 28.6139,
        "longitude": 77.2090,
        "timezone": "Asia/Kolkata",
        "coordinate_method": "test",
    },
    "current": {"time": "2026-11-23T15:00", "us_aqi": 142, "pm2_5": 55.2, "pm10": 91.4, "nitrogen_dioxide": 18.3},
    "current_category": "Unhealthy for sensitive groups",
    "current_tone": "warn",
    "current_units": {"pm2_5": "μg/m³", "pm10": "μg/m³"},
    "forecast": [{"time": "2026-11-23T15:00", "us_aqi": 142, "pm2_5": 55.2, "pm10": 91.4}],
    "source": "Open-Meteo / CAMS Global",
    "source_url": "https://open-meteo.com/en/docs/air-quality-api",
    "note": "Model estimate, not official national AQI.",
}


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code
        self.url = "https://example.test"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return self.payload


@pytest.fixture(autouse=True)
def _clear_geocode_cache():
    air_quality.clear_geocode_cache()
    yield
    air_quality.clear_geocode_cache()


def test_global_model_is_the_only_air_quality_source(monkeypatch):
    monkeypatch.setattr(air_quality, "find_location_coordinates", lambda city, state: MODEL_SAMPLE["location"])
    monkeypatch.setattr(air_quality, "_fetch_model_for_location", lambda location: MODEL_SAMPLE)
    snapshot = air_quality.fetch_location_snapshot("Delhi", "Delhi")
    assert snapshot["source_mode"] == "global_model_estimate"
    assert snapshot["model"]["current"]["us_aqi"] == 142
    assert "cpcb" not in snapshot


def test_geocoder_uses_city_centre_fallback_when_public_service_is_unreachable(monkeypatch):
    def fail_request(*args, **kwargs):
        raise requests.ConnectionError("network is offline")

    monkeypatch.setattr(air_quality.requests, "get", fail_request)
    location = air_quality.find_location_coordinates("Delhi", "Delhi")
    assert location["latitude"] == pytest.approx(28.6139)
    assert location["longitude"] == pytest.approx(77.2090)
    assert location["coordinate_method"] == "Approximate city-centre fallback"


def test_geocoder_matches_city_and_state(monkeypatch):
    payload = {
        "results": [
            {
                "name": "Delhi",
                "admin1": "Delhi",
                "country": "India",
                "latitude": 28.61,
                "longitude": 77.20,
                "timezone": "Asia/Kolkata",
                "population": 1000,
            },
            {
                "name": "Delhi",
                "admin1": "Uttar Pradesh",
                "country": "India",
                "latitude": 29.0,
                "longitude": 78.0,
                "timezone": "Asia/Kolkata",
                "population": 9000,
            },
        ]
    }
    monkeypatch.setattr(air_quality, "_geocode_query", lambda query: payload["results"])
    location = air_quality.find_location_coordinates("Delhi", "Delhi")
    assert location["state"] == "Delhi"
    assert location["latitude"] == pytest.approx(28.61)
    assert location["coordinate_method"] == "Open-Meteo global geocoding"


def test_cams_request_uses_global_domain_and_returns_hourly_outlook(monkeypatch, caplog):
    monkeypatch.setattr(air_quality, "find_location_coordinates", lambda city, state: MODEL_SAMPLE["location"])
    captured = {}
    payload = {
        "current": MODEL_SAMPLE["current"],
        "current_units": MODEL_SAMPLE["current_units"],
        "hourly": {
            "time": ["2026-11-23T15:00", "2026-11-23T16:00"],
            "us_aqi": [142, 151],
            "pm2_5": [55.2, 61.0],
            "pm10": [91.4, 100.0],
        },
        "hourly_units": {"us_aqi": "USAQI", "pm2_5": "μg/m³", "pm10": "μg/m³"},
    }

    def fake_get(url, params, timeout):
        captured.update(params)
        return FakeResponse(payload)

    monkeypatch.setattr(air_quality.requests, "get", fake_get)
    caplog.set_level(logging.INFO, logger=air_quality.logger.name)
    result = air_quality.fetch_cams_model_estimate("Delhi", "Delhi")
    assert any("Air-quality API data received" in record.message for record in caplog.records)
    assert captured["domains"] == "auto"
    assert "us_aqi" in captured["current"]
    assert result["current"]["us_aqi"] == 142
    assert len(result["forecast"]) == 2
    assert result["current_category"] == "Unhealthy for sensitive groups"
    assert result["model_domain"] == "Automatic: CAMS Europe where available, CAMS Global elsewhere"


def test_assistant_returns_data_grounded_fallback_without_gemini_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    result = assistant.generate_air_quality_answer(
        "Should I plan outdoor exercise?",
        {"member_name": "Test", "age": 8, "medical_notes": ""},
        {"city": "Delhi", "state": "Delhi", "model": MODEL_SAMPLE},
        False,
    )
    assert result["provider"] == "local_fallback"
    assert "US AQI 142" in result["answer"]
    assert "not an official national AQI value" in result["answer"]
    assert "health notes were shared" in result["answer"].lower() or "No age or health notes" in result["answer"]


def test_aqi_category_bands():
    assert air_quality._aqi_category(30)[0] == "Good"
    assert air_quality._aqi_category(75)[0] == "Moderate"
    assert air_quality._aqi_category(125)[0] == "Unhealthy for sensitive groups"
    assert air_quality._aqi_category(180)[0] == "Unhealthy"
    assert air_quality._aqi_category(250)[0] == "Very unhealthy"
    assert air_quality._aqi_category(350)[0] == "Hazardous"


def test_gemini_temporary_503_is_retried_then_accepted(monkeypatch):
    import sys
    import types

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setattr(assistant.time, "sleep", lambda seconds: None)

    class FakeModels:
        def __init__(self):
            self.calls = 0

        def generate_content(self, model, contents):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("503 UNAVAILABLE: model temporarily experiencing high demand")
            return type("FakeResponse", (), {"text": "Gemini test response."})()

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()
            self.closed = False

        def close(self):
            self.closed = True

    fake_client_holder = {}

    def create_client(api_key):
        fake_client_holder["client"] = FakeClient(api_key)
        return fake_client_holder["client"]

    fake_google = types.ModuleType("google")
    fake_google.genai = types.SimpleNamespace(Client=create_client)
    monkeypatch.setitem(sys.modules, "google", fake_google)

    result = assistant.generate_air_quality_answer(
        "What should I check before going outdoors?",
        {"member_name": "Test", "age": 34, "medical_notes": ""},
        {"city": "Delhi", "state": "Delhi", "model": MODEL_SAMPLE},
        False,
    )
    assert result["provider"] == "gemini"
    assert result["answer"] == "Gemini test response."
    assert fake_client_holder["client"].models.calls == 2
    assert fake_client_holder["client"].closed is True


def test_geocoder_is_global_and_selects_country_qualified_city(monkeypatch):
    payload = [
        {
            "name": "Paris",
            "admin1": "Île-de-France",
            "country": "France",
            "country_code": "FR",
            "latitude": 48.8566,
            "longitude": 2.3522,
            "timezone": "Europe/Paris",
            "population": 2100000,
        },
        {
            "name": "Paris",
            "admin1": "Texas",
            "country": "United States",
            "country_code": "US",
            "latitude": 33.6609,
            "longitude": -95.5555,
            "timezone": "America/Chicago",
            "population": 25000,
        },
    ]
    calls = []

    def fake_query(query):
        calls.append(query)
        return payload

    monkeypatch.setattr(air_quality, "_geocode_query", fake_query)
    location = air_quality.find_location_coordinates("Paris", "France")
    assert location["country"] == "France"
    assert location["country_code"] == "FR"
    assert location["latitude"] == pytest.approx(48.8566)
    assert calls[0] == "Paris, France"


@pytest.mark.parametrize("city", ["New Delhi", "Delhi"])
def test_geocoder_matches_long_state_name_for_indian_capital(monkeypatch, city):
    india_result = {
        "name": city,
        "admin1": "National Capital Territory of Delhi",
        "admin2": "New Delhi",
        "country": "India",
        "country_code": "IN",
        "latitude": 28.6139,
        "longitude": 77.2090,
        "timezone": "Asia/Kolkata",
        "population": 100000,
    }
    unrelated_result = {
        "name": city,
        "admin1": "Illinois",
        "admin2": "Jersey",
        "country": "United States",
        "country_code": "US",
        "latitude": 40.1,
        "longitude": -90.1,
        "timezone": "America/Chicago",
        "population": 5000,
    }

    def fake_query(query):
        # The public geocoder returns nothing for "city, state" literal queries.
        if query.casefold() == city.casefold():
            return [unrelated_result, india_result]
        return []

    monkeypatch.setattr(air_quality, "_geocode_query", fake_query)
    location = air_quality.find_location_coordinates(city, "Delhi")
    assert location["country"] == "India"
    assert location["latitude"] == pytest.approx(28.6139)

    monkeypatch.setattr(air_quality, "_fetch_model_for_location", lambda location: MODEL_SAMPLE)
    snapshot = air_quality.fetch_location_snapshot(city, "Delhi")
    assert snapshot["model_status"] == "available"
    assert snapshot["model"]["current"]["us_aqi"] == 142


def test_geocoder_request_has_no_india_only_country_filter(monkeypatch):
    captured = {}

    def fake_get(url, params, timeout):
        captured.update(params)
        return FakeResponse({"results": []})

    monkeypatch.setattr(air_quality.requests, "get", fake_get)
    assert air_quality._geocode_query("London, United Kingdom") == []
    assert "countryCode" not in captured
    assert captured["name"] == "London, United Kingdom"


def test_coordinate_lookup_requests_global_model_with_auto_domain(monkeypatch):
    captured = {}
    payload = {
        "current": {"time": "2026-11-23T18:00", "us_aqi": 75, "pm2_5": 20.0, "pm10": 30.0},
        "hourly": {"time": ["2026-11-23T18:00"], "us_aqi": [75], "pm2_5": [20.0], "pm10": [30.0]},
    }

    def fake_get(url, params, timeout):
        captured.update(params)
        return FakeResponse(payload)

    monkeypatch.setattr(air_quality.requests, "get", fake_get)
    result = air_quality.fetch_model_estimate_for_coordinates(51.5072, -0.1276, 35)
    assert captured["latitude"] == 51.5072
    assert captured["longitude"] == -0.1276
    assert captured["timezone"] == "auto"
    assert captured["domains"] == "auto"
    assert result["location"]["name"] == "Your current location"
    assert result["location"]["accuracy_metres"] == 35
    assert result["current"]["us_aqi"] == 75


def test_coordinate_validation_rejects_invalid_values():
    with pytest.raises(ValueError):
        air_quality.fetch_model_estimate_for_coordinates(91, 0)
    with pytest.raises(ValueError):
        air_quality.fetch_model_estimate_for_coordinates(0, 181)


def test_question_location_ignores_everyday_words_and_accepts_real_cities(monkeypatch):
    evening = "Is it good to take a walk with my pet in the evening?"
    travel = "I'm planning to travel to Gurugram tomorrow morning. What should I check?"
    assert air_quality._question_location_candidates(evening) == []
    assert "Gurugram" in air_quality._question_location_candidates(travel)

    seen = []

    def fake_lookup(city, state=""):
        seen.append(city)
        return {"name": city, "state": "Haryana"}

    monkeypatch.setattr(air_quality, "find_location_coordinates", fake_lookup)
    found = air_quality.find_question_location(travel, ["Pritam"])
    assert found == {"city": "Gurugram", "state": "Haryana", "candidate": "Gurugram"}
    assert seen == ["Gurugram"]
    assert air_quality.find_question_location(evening) is None


def test_worldwide_location_uses_global_model_only(monkeypatch):
    location = {
        "name": "Paris",
        "state": "Île-de-France",
        "country": "France",
        "latitude": 48.8566,
        "longitude": 2.3522,
        "timezone": "Europe/Paris",
    }
    monkeypatch.setattr(air_quality, "find_location_coordinates", lambda city, state: location)
    monkeypatch.setattr(air_quality, "_fetch_model_for_location", lambda resolved: MODEL_SAMPLE)
    result = air_quality.fetch_location_snapshot("Paris", "France")
    assert result["model_status"] == "available"
    assert result["source_mode"] == "global_model_estimate"
    assert "cpcb" not in result


def test_assistant_normalizes_how_to_check_from_xml_and_json():
    xml_answer = (
        "<response><how_to_check>"
        "<item>Check the current US AQI.</item>"
        "<item>Recheck before exercise.</item>"
        "</how_to_check></response>"
    )
    assert assistant._normalize_model_output(xml_answer) == (
        "How to check\n• Check the current US AQI.\n• Recheck before exercise."
    )
    json_answer = '{"how_to_check":"Check the current US AQI and recheck before exercise."}'
    assert assistant._normalize_model_output(json_answer) == (
        "How to check\nCheck the current US AQI and recheck before exercise."
    )


def test_assistant_html_list_stays_in_one_bullet_group():
    result = assistant._normalize_model_output("<ul><li>Check the AQI.</li><li>Recheck later.</li></ul>")
    assert result == "• Check the AQI.\n• Recheck later."


def test_assistant_flattens_markdown_tables_and_horizontal_rules():
    raw = (
        "Practical steps to check before you travel\n\n"
        "| What to do | Why it matters |\n"
        "|------------|----------------|\n"
        "| Re-check the model estimate close to departure. | The model is updated regularly. |\n"
        "| Check local station data. | Station readings are more local. |\n\n"
        "---\n\n"
        "Remember\n"
        "• Recheck before leaving."
    )
    result = assistant._normalize_model_output(raw)
    assert "|" not in result
    assert "---" not in result
    assert "Practical steps to check before you travel" in result
    assert (
        "• What to do: Re-check the model estimate close to departure. Why it matters: The model is updated regularly."
        in result
    )
    assert "• What to do: Check local station data. Why it matters: Station readings are more local." in result
    assert result.endswith("Remember\n• Recheck before leaving.")


def test_assistant_prompt_marks_account_owner_as_you():
    prompt = assistant._build_prompt(
        "Should I go outside?",
        {"member_name": "Pritam", "age": 30, "medical_notes": "", "is_primary": True},
        {"city": "Delhi", "state": "Delhi", "model": MODEL_SAMPLE},
        False,
    )
    assert '"selected_person"' in prompt
    assert '"is_you": true' in prompt
    assert "never call them a family member" in prompt
    assert "Do not use Markdown tables" in prompt
    assert "selected_household_member" not in prompt


def test_local_fallback_uses_you_for_account_owner(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "unsupported-provider")
    result = assistant.generate_air_quality_answer(
        "Should I go outside?",
        {"member_name": "Pritam", "age": 30, "medical_notes": "asthma", "is_primary": True},
        {"city": "Delhi", "state": "Delhi", "model": MODEL_SAMPLE},
        True,
    )
    assert "your age and health notes" in result["answer"].lower()
    assert "this profile's" not in result["answer"].lower()
