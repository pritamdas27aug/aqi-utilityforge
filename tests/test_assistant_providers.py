import requests

from services import assistant


SNAPSHOT = {
    "city": "Delhi",
    "state": "Delhi",
    "model": {
        "current": {"time": "2026-11-28T10:00", "us_aqi": 142},
        "current_category": "Unhealthy for sensitive groups",
        "current_tone": "warn",
        "forecast": [],
    },
}

PROFILE = {"member_name": "Owner", "age": 34, "medical_notes": "", "is_primary": True}

PROVIDER_ENV_KEYS = (
    "LLM_PROVIDER",
    "AI_API_TIMEOUT_SECONDS",
    "HF_BASE_URL",
    "HF_TOKEN",
    "HF_MODEL",
    "OPENAI_COMPATIBLE_BASE_URL",
    "OPENAI_COMPATIBLE_API_KEY",
    "OPENAI_COMPATIBLE_MODEL",
)


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code
        self.url = "https://example.test/chat/completions"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return self.payload


def _chat_payload(text):
    return {"choices": [{"message": {"content": text}}]}


def test_openai_compatible_provider_uses_bearer_key_and_marks_cloud(monkeypatch):
    for key in PROVIDER_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("OPENAI_COMPATIBLE_BASE_URL", "https://llm.example.test/v1/")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test-key")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "test-model")
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured.update(url=url, headers=headers, json=json, timeout=timeout)
        return FakeResponse(_chat_payload("**Assessment:** Use a mask outdoors."))

    monkeypatch.setattr(assistant.requests, "post", fake_post)

    result = assistant.generate_air_quality_answer("Should I go out?", PROFILE, SNAPSHOT, True)

    assert result["provider"] == "openai_compatible"
    assert result["execution_mode"] == "cloud"
    assert result["model"] == "test-model"
    assert "Use a mask outdoors." in result["answer"]
    assert "Your details were shared with the configured cloud AI model" in result["notice"]
    assert captured["url"] == "https://llm.example.test/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer sk-test-key"
    assert captured["json"]["model"] == "test-model"
    assert captured["json"]["messages"][0]["content"]
    assert captured["timeout"] == (8, 300)

    status = assistant.assistant_status()
    assert status["provider"] == "openai_compatible"
    assert status["configured"] is True
    assert status["model"] == "test-model"


def test_huggingface_provider_uses_router_defaults(monkeypatch):
    for key in PROVIDER_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "huggingface")
    monkeypatch.setenv("HF_TOKEN", "hf-test-token")
    monkeypatch.setenv("HF_MODEL", "meta-llama/Llama-3.1-8B-Instruct")
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured.update(url=url, headers=headers, json=json, timeout=timeout)
        return FakeResponse(_chat_payload("Check the latest model estimate before travelling."))

    monkeypatch.setattr(assistant.requests, "post", fake_post)

    result = assistant.generate_air_quality_answer("Travel plans?", PROFILE, SNAPSHOT, False)

    assert result["provider"] == "huggingface"
    assert result["execution_mode"] == "cloud"
    assert result["model"] == "meta-llama/Llama-3.1-8B-Instruct"
    assert result["notice"] == "No health notes were shared for this answer."
    assert captured["url"] == "https://router.huggingface.co/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer hf-test-token"

    status = assistant.assistant_status()
    assert status["configured"] is True


def test_missing_cloud_key_falls_back_without_leaking_credentials(monkeypatch):
    for key in PROVIDER_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "huggingface")
    monkeypatch.setenv("HF_MODEL", "meta-llama/Llama-3.1-8B-Instruct")

    def fail_if_called(*args, **kwargs):
        raise AssertionError("No request should be sent when the API key is missing.")

    monkeypatch.setattr(assistant.requests, "post", fail_if_called)

    result = assistant.generate_air_quality_answer("Should I go out?", PROFILE, SNAPSHOT, True)

    assert result["provider"] == "local_fallback"
    assert result["selected_provider"] == "huggingface"
    assert "AI provider credentials" in result["notice"]
    assert "hf-test-token" not in result["notice"]
    assert "sk-test-key" not in result["notice"]


def test_cloud_rate_limit_uses_provider_neutral_message(monkeypatch):
    for key in PROVIDER_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("OPENAI_COMPATIBLE_BASE_URL", "https://llm.example.test/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "sk-test-key")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "test-model")

    monkeypatch.setattr(
        assistant.requests,
        "post",
        lambda *args, **kwargs: FakeResponse({"error": "rate limit"}, status_code=429),
    )

    result = assistant.generate_air_quality_answer("Should I go out?", PROFILE, SNAPSHOT, False)

    assert result["provider"] == "local_fallback"
    assert "rate-limited or its quota has been reached" in result["notice"]
