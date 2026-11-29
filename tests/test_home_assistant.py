from services import home_assistant


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_home_assistant_not_configured_keeps_manual_entry_available(monkeypatch):
    monkeypatch.delenv("HOME_ASSISTANT_URL", raising=False)
    monkeypatch.delenv("HOME_ASSISTANT_TOKEN", raising=False)
    monkeypatch.delenv("HOME_ASSISTANT_SENSOR_MAP", raising=False)
    result = home_assistant.get_home_assistant_air_readings()
    assert result["configured"] is False
    assert result["readings"] == []
    assert "Manual readings" in result["message"]


def test_home_assistant_reads_numeric_sensor_entities(monkeypatch):
    monkeypatch.setenv("HOME_ASSISTANT_URL", "http://ha.local:8123")
    monkeypatch.setenv("HOME_ASSISTANT_TOKEN", "test-token")
    monkeypatch.setenv(
        "HOME_ASSISTANT_SENSOR_MAP",
        '{"Living room":{"pm25":"sensor.living_pm25","pm10":"sensor.living_pm10"},"Car":{"aqi":"sensor.car_aqi"}}',
    )
    calls = []

    def fake_get(url, headers, timeout):
        calls.append((url, headers, timeout))
        if url.endswith("sensor.living_pm25"):
            return FakeResponse({"state": "8.7", "last_updated": "2026-11-23T10:00:00+00:00"})
        if url.endswith("sensor.living_pm10"):
            return FakeResponse({"state": "19.2", "last_updated": "2026-11-23T10:01:00+00:00"})
        return FakeResponse({"state": "24", "last_updated": "2026-11-23T10:02:00+00:00"})

    monkeypatch.setattr(home_assistant.requests, "get", fake_get)
    result = home_assistant.get_home_assistant_air_readings()
    assert result["configured"] is True
    assert len(result["readings"]) == 2
    assert result["readings"][0]["pm25"] == 8.7
    assert result["readings"][0]["pm10"] == 19.2
    assert result["readings"][1]["device_aqi"] == 24
    assert calls[0][1]["Authorization"] == "Bearer test-token"


def test_home_assistant_rejects_bad_sensor_map(monkeypatch):
    monkeypatch.setenv("HOME_ASSISTANT_URL", "http://ha.local:8123")
    monkeypatch.setenv("HOME_ASSISTANT_TOKEN", "test-token")
    monkeypatch.setenv("HOME_ASSISTANT_SENSOR_MAP", "not-json")
    try:
        home_assistant.get_home_assistant_air_readings()
    except ValueError as error:
        assert "valid JSON" in str(error)
    else:
        raise AssertionError("Invalid sensor map should be rejected")
