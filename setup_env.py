"""Create .env once without replacing an existing profile-encryption key."""

from __future__ import annotations

import contextlib
from pathlib import Path

from cryptography.fernet import Fernet


def main() -> None:
    project_folder = Path(__file__).resolve().parent
    env_file = project_folder / ".env"
    values: dict[str, str] = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            clean = line.strip()
            if clean and not clean.startswith("#") and "=" in clean:
                key, value = clean.split("=", 1)
                values[key.strip()] = value.strip()

    if values.get("APP_ENCRYPTION_KEY"):
        print("An APP_ENCRYPTION_KEY already exists. It was not changed.")
        print("This is important: existing family profile details need their original key.")
    else:
        values["APP_ENCRYPTION_KEY"] = Fernet.generate_key().decode("utf-8")
        print("Generated a new local encryption key.")

    values.setdefault("HOME_ASSISTANT_URL", "")
    values.setdefault("HOME_ASSISTANT_TOKEN", "")
    values.setdefault("HOME_ASSISTANT_SENSOR_MAP", "")
    values.setdefault("LLM_PROVIDER", "ollama")
    values.setdefault("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    values.setdefault("OLLAMA_MODEL", "gpt-oss:20b")
    values.setdefault("OLLAMA_API_KEY", "")
    values.setdefault("OLLAMA_TIMEOUT_SECONDS", "300")
    values.setdefault("GEMINI_API_KEY", "")
    values.setdefault("GEMINI_MODEL", "gemini-3.8-flash")
    values.setdefault("AI_API_TIMEOUT_SECONDS", "300")
    values.setdefault("HF_BASE_URL", "https://router.huggingface.co/v1")
    values.setdefault("HF_TOKEN", "")
    values.setdefault("HF_MODEL", "")
    values.setdefault("XAI_BASE_URL", "https://api.x.ai/v1")
    values.setdefault("XAI_API_KEY", "")
    values.setdefault("XAI_MODEL", "grok-3-mini")
    values.setdefault("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
    values.setdefault("GROQ_API_KEY", "")
    values.setdefault("GROQ_MODEL", "llama-3.3-70b-versatile")
    values.setdefault("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
    values.setdefault("NVIDIA_API_KEY", "")
    values.setdefault("NVIDIA_MODEL", "google/gemma-3-12b-it")
    values.setdefault("OPENAI_COMPATIBLE_BASE_URL", "")
    values.setdefault("OPENAI_COMPATIBLE_API_KEY", "")
    values.setdefault("OPENAI_COMPATIBLE_MODEL", "")
    values.setdefault("COOKIE_SECURE", "false")
    values.setdefault("ALLOWED_HOSTS", "")
    values.setdefault("ALLOWED_ORIGINS", "")
    env_file.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")
    with contextlib.suppress(OSError):
        env_file.chmod(0o600)
    print(f"Settings file: {env_file}")
    print("Open-Meteo/CAMS air-quality estimates work without an API key.")
    print("Home Assistant settings are optional and only needed for connected indoor/vehicle sensors.")
    print("LLM_PROVIDER selects the AI model (ollama locally, or a cloud provider with its API key).")
    print("If the selected AI model is unavailable, the app uses a clearly labelled local fallback.")
    print("Password recovery uses the question and answer you set in the app; no email service is needed.")
    print("Back up .env safely. Do not share it or change APP_ENCRYPTION_KEY after saving family profiles.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Setup could not finish: {error}")
        raise SystemExit(1) from error
