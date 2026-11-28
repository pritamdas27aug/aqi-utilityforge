import logging

import pytest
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
    "XAI_BASE_URL",
    "XAI_API_KEY",
    "XAI_MODEL",
    "GROQ_BASE_URL",
    "GROQ_API_KEY",
    "GROQ_MODEL",
    "NVIDIA_BASE_URL",
    "NVIDIA_API_KEY",
    "NVIDIA_MODEL",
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


def test_openai_compatible_provider_uses_bearer_key_and_marks_cloud(monkeypatch, caplog):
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
    caplog.set_level(logging.INFO, logger=assistant.logger.name)

    result = assistant.generate_air_quality_answer("Should I go out?", PROFILE, SNAPSHOT, True)

    assert any("AI assistant response ready" in record.message for record in caplog.records)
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


def test_blank_ollama_settings_use_defaults(monkeypatch):
    for key in ("LLM_PROVIDER", "OLLAMA_BASE_URL", "OLLAMA_MODEL", "OLLAMA_TIMEOUT_SECONDS", "OLLAMA_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_BASE_URL", "")
    monkeypatch.setenv("OLLAMA_MODEL", "")
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "")
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured.update(url=url, model=json["model"], timeout=timeout)
        return FakeResponse({"message": {"content": "Local model answer."}})

    monkeypatch.setattr(assistant.requests, "post", fake_post)

    result = assistant.generate_air_quality_answer("Should I go out?", PROFILE, SNAPSHOT, False)

    assert result["provider"] == "ollama"
    assert result["execution_mode"] == "local"
    assert captured["url"] == "http://127.0.0.1:11434/api/chat"
    assert captured["model"] == "gpt-oss:20b"
    assert captured["timeout"] == (8, 300)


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


@pytest.mark.parametrize(
    "provider,key_var,key_value,model_var,model,expected_url",
    [
        ("grok", "XAI_API_KEY", "xai-test-key", "XAI_MODEL", "grok-3-mini", "https://api.x.ai/v1/chat/completions"),
        (
            "groq",
            "GROQ_API_KEY",
            "groq-test-key",
            "GROQ_MODEL",
            "llama-3.3-70b-versatile",
            "https://api.groq.com/openai/v1/chat/completions",
        ),
        (
            "nvidia",
            "NVIDIA_API_KEY",
            "nv-test-key",
            "NVIDIA_MODEL",
            "nvidia/nemotron-3.5-bolt-e4b",
            "https://integrate.api.nvidia.com/v1/chat/completions",
        ),
    ],
)
def test_cloud_provider_defaults(monkeypatch, provider, key_var, key_value, model_var, model, expected_url):
    for key in PROVIDER_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv(key_var, key_value)
    monkeypatch.setenv(model_var, model)
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured.update(url=url, headers=headers, json=json)
        return FakeResponse(_chat_payload("Live data confirmed."))

    monkeypatch.setattr(assistant.requests, "post", fake_post)

    result = assistant.generate_air_quality_answer("Should I go out?", PROFILE, SNAPSHOT, True)

    assert result["provider"] == provider
    assert result["execution_mode"] == "cloud"
    assert result["model"] == model
    assert captured["url"] == expected_url
    assert captured["headers"]["Authorization"] == f"Bearer {key_value}"
    assert captured["json"]["messages"][0]["content"]

    status = assistant.assistant_status()
    assert status["configured"] is True
    assert status["model"] == model


@pytest.mark.parametrize(
    "configured_base_url",
    [
        "https://integrate.api.nvidia.com",
        "https://integrate.api.nvidia.com/",
        "https://integrate.api.nvidia.com/v1/",
        "https://integrate.api.nvidia.com/v1/chat/completions",
    ],
)
def test_nvidia_base_url_variants_call_the_v1_chat_endpoint(monkeypatch, configured_base_url):
    for key in PROVIDER_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "nvidia")
    monkeypatch.setenv("NVIDIA_BASE_URL", configured_base_url)
    monkeypatch.setenv("NVIDIA_API_KEY", "nv-test-key")
    monkeypatch.setenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-bolt-e4b")
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        return FakeResponse(_chat_payload("Live data confirmed."))

    monkeypatch.setattr(assistant.requests, "post", fake_post)

    result = assistant.generate_air_quality_answer("Should I go out?", PROFILE, SNAPSHOT, False)

    assert result["execution_mode"] == "cloud"
    assert captured["url"] == "https://integrate.api.nvidia.com/v1/chat/completions"


def test_http_404_without_provider_detail_mentions_the_api_prefix():
    response = FakeResponse({}, status_code=404)

    message = assistant._cloud_http_error(response)

    assert "404" in message
    assert "/v1" in message


def test_http_404_detail_explains_missing_account_access():
    response = FakeResponse(
        {"status": 404, "title": "Not Found", "detail": "Function 'abc': Not found for account 'xyz'"},
        status_code=404,
    )

    message = assistant._cloud_http_error(response)

    assert "not available for this account" in message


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


def test_prompt_contains_live_backend_snapshot(monkeypatch):
    for key in PROVIDER_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "huggingface")
    monkeypatch.setenv("HF_TOKEN", "hf-test-token")
    monkeypatch.setenv("HF_MODEL", "openai/gpt-oss-20b")
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured["prompt"] = json["messages"][0]["content"]
        return FakeResponse(_chat_payload("Live data is included."))

    monkeypatch.setattr(assistant.requests, "post", fake_post)

    result = assistant.generate_air_quality_answer("Should I go out?", PROFILE, SNAPSHOT, False)

    assert result["provider"] == "huggingface"
    assert "142" in captured["prompt"]
    assert "2026-11-28T10:00" in captured["prompt"]
    assert "Delhi" in captured["prompt"]


def test_cloud_model_not_found_gives_actionable_fallback(monkeypatch):
    for key in PROVIDER_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "huggingface")
    monkeypatch.setenv("HF_TOKEN", "hf-test-token")
    monkeypatch.setenv("HF_MODEL", "gpt-oss-20b")
    monkeypatch.setattr(
        assistant.requests,
        "post",
        lambda *args, **kwargs: FakeResponse(
            {
                "error": {
                    "message": "The requested model 'gpt-oss-20b' does not exist.",
                    "code": "model_not_found",
                }
            },
            status_code=400,
        ),
    )

    result = assistant.generate_air_quality_answer("Should I go out?", PROFILE, SNAPSHOT, False)

    assert result["provider"] == "local_fallback"
    assert "model name was not found" in result["notice"]
    assert "hf-test-token" not in result["notice"]


def test_cloud_invalid_key_gives_actionable_fallback(monkeypatch):
    for key in PROVIDER_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "grok")
    monkeypatch.setenv("XAI_API_KEY", "bad-key")
    monkeypatch.setenv("XAI_MODEL", "grok-3-mini")
    monkeypatch.setattr(
        assistant.requests,
        "post",
        lambda *args, **kwargs: FakeResponse(
            {"code": "invalid-argument", "error": "Incorrect API key provided."},
            status_code=400,
        ),
    )

    result = assistant.generate_air_quality_answer("Should I go out?", PROFILE, SNAPSHOT, False)

    assert result["provider"] == "local_fallback"
    assert "AI provider credentials" in result["notice"]
    assert "bad-key" not in result["notice"]


def test_cloud_credits_required_gives_actionable_fallback(monkeypatch):
    for key in PROVIDER_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "huggingface")
    monkeypatch.setenv("HF_TOKEN", "hf-test-token")
    monkeypatch.setenv("HF_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setattr(
        assistant.requests,
        "post",
        lambda *args, **kwargs: FakeResponse(
            {"error": "Purchase pre-paid credits to continue using Inference Providers."},
            status_code=402,
        ),
    )

    result = assistant.generate_air_quality_answer("Should I go out?", PROFILE, SNAPSHOT, False)

    assert result["provider"] == "local_fallback"
    assert "requires credits or an active subscription" in result["notice"]
    assert "hf-test-token" not in result["notice"]
