"""Create .env once without replacing an existing profile-encryption key."""

from __future__ import annotations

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
    values.setdefault("GEMINI_API_KEY", "")
    values.setdefault("GEMINI_MODEL", "gemini-3.8-flash")
    values.setdefault("COOKIE_SECURE", "false")
    env_file.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")
    try:
        env_file.chmod(0o600)
    except OSError:
        pass
    print(f"Settings file: {env_file}")
    print("Open-Meteo/CAMS air-quality estimates work without an API key.")
    print("Home Assistant settings are optional and only needed for connected indoor/vehicle sensors.")
    print("GEMINI_API_KEY enables Gemini chat; without it, the app uses a clearly labelled local fallback.")
    print("Back up .env safely. Do not share it or change APP_ENCRYPTION_KEY after saving family profiles.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Setup could not finish: {error}")
        raise SystemExit(1)
