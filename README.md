# UtilityForge — Urban Air Quality Assistant

> **Breathe smarter. Live healthier.**

UtilityForge is a local-first urban air quality assistant with a Python FastAPI backend and a plain HTML/CSS/JavaScript frontend. It helps a household review worldwide model-based outdoor air-quality estimates, plan lower-exposure routines, keep family profiles, and record indoor or vehicle sensor readings.

| Detail | Value |
| --- | --- |
| Product logo | `UtilityForge` |
| Product description | `Urban Air Quality Assistant` |
| Project / challenge name | `Urban Air Quality Assistant` |
| Browser tab | `UtilityForge \| Urban Air Quality Assistant` |
| AI assistant | `UtilityForge AI` |
| Dashboard heading | `Breathe smarter. Live healthier.` |

---

## Contents

- [Why UtilityForge?](#why-utilityforge)
- [Features](#features)
- [Built with](#built-with)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Air-quality data and outlook](#air-quality-data-and-outlook)
- [AI assistant and notifications](#ai-assistant-and-notifications)
- [Location, caching, and refresh](#location-caching-and-refresh)
- [Password recovery](#password-recovery)
- [Indoor and vehicle readings](#indoor-and-vehicle-readings)
- [Security and privacy](#security-and-privacy)
- [Testing](#testing)
- [Project structure](#project-structure)
- [Troubleshooting](#troubleshooting)

---

## Why UtilityForge?

Public AQI numbers are easy to find but often hard to interpret. UtilityForge keeps the model source, timestamp, pollutant values, and uncertainty visible next to practical guidance, so a household can make informed choices without mistaking a regional model estimate for a street-level measurement.

It runs on your own computer. Accounts, family profiles, indoor readings, and notification history are stored in a local SQLite database. No email server or SMTP setup is required.

---

## Features

- Username/password registration and sign-in with persistent, server-validated sessions.
- Password reset through a recovery question set at signup or in Settings.
- Encrypted family profile details, including age, gender, location, and optional health notes.
- Worldwide city search through Open-Meteo geocoding.
- One-time browser location permission from the Dashboard, Air Quality Monitor, and AI Assistant.
- Current model estimate plus an **Upcoming air-quality outlook** using the US AQI scale.
- Automatic air-quality refresh every hour, matching the CAMS model update cadence, with a live countdown in the topbar.
- Optional hourly browser notifications with AI-generated guidance.
- Clear severity styling for good, elevated, and unhealthy model estimates.
- Light and dark themes with a saved browser preference and high-contrast colours.
- `UtilityForge AI` question answering from the provider you configure, with a clearly labelled local fallback when the model is unavailable.
- Daily routine and lower-emission travel suggestions.
- Manual indoor and car readings, with local history.
- Optional read-only Home Assistant connection for compatible PM2.5, PM10, and device-AQI sensors.

---

## Built with

| Layer | Technology |
| --- | --- |
| Backend | Python, FastAPI, Uvicorn |
| Storage | SQLite with local encryption for profile details |
| Frontend | HTML, CSS, vanilla JavaScript, Material Symbols |
| Air quality | Open-Meteo Air Quality API / CAMS datasets |
| AI | Configurable Ollama or Gemini provider, plus local fallback |
| Tests | pytest, FastAPI TestClient |

---

## Quick start

### macOS / Linux

```bash
cd ~/Downloads/utilityforge_fullstack
```

Install Python 3.12 if needed:

```bash
brew install python@3.12
```

Create and activate a virtual environment:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

Install dependencies and create local settings:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python setup_env.py
```

Start the app:

```bash
python run_app.py
```

Open <http://127.0.0.1:8000> in your browser. Press `Control + C` in the terminal to stop it.

### Windows

Open Command Prompt in the project folder:

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python setup_env.py
python run_app.py
```

Then open <http://127.0.0.1:8000>.

---

## Configuration

`setup_env.py` creates `.env` once and preserves an existing `APP_ENCRYPTION_KEY`. Edit `.env` with a text editor.

| Variable | Purpose |
| --- | --- |
| `APP_ENCRYPTION_KEY` | Encrypts family profile details. Never regenerate it for an existing encrypted database. |
| `LLM_PROVIDER` | `ollama` (default, local), `gemini`, `huggingface`, `grok`, `groq`, `nvidia`, or `openai_compatible`. |
| `OLLAMA_MODEL` | Local model name, default `gpt-oss:20b`. |
| `OLLAMA_API_KEY` | Only needed for Ollama Cloud; a local Ollama server needs no key. |
| `OLLAMA_TIMEOUT_SECONDS` | Backend wait time for local model answers, default `300`. |
| `GEMINI_MODEL` | Cloud model name. |
| `GEMINI_API_KEY` | Required when `LLM_PROVIDER=gemini`. |
| `AI_API_TIMEOUT_SECONDS` | Shared cloud chat timeout, default `300` (clamped to 30–900). |
| `HF_BASE_URL` | Hugging Face chat endpoint, default `https://router.huggingface.co/v1`. |
| `HF_TOKEN` | Hugging Face token, required when `LLM_PROVIDER=huggingface`. |
| `HF_MODEL` | Full chat model ID with namespace, e.g. `openai/gpt-oss-20b`. |
| `XAI_API_KEY` | Required when `LLM_PROVIDER=grok`. |
| `XAI_MODEL` | Grok chat model, e.g. `grok-3-mini`. |
| `XAI_BASE_URL` | Grok endpoint, default `https://api.x.ai/v1`. |
| `GROQ_API_KEY` | Required when `LLM_PROVIDER=groq`. |
| `GROQ_MODEL` | Groq chat model, e.g. `llama-3.3-70b-versatile`. |
| `GROQ_BASE_URL` | Groq endpoint, default `https://api.groq.com/openai/v1`. |
| `NVIDIA_API_KEY` | Required when `LLM_PROVIDER=nvidia`. |
| `NVIDIA_MODEL` | NVIDIA chat model, e.g. `nvidia/nemotron-3.5-bolt-e4b`. |
| `NVIDIA_BASE_URL` | NVIDIA endpoint, default `https://integrate.api.nvidia.com/v1`. |
| `OPENAI_COMPATIBLE_BASE_URL` | Base URL for any OpenAI-compatible chat service. |
| `OPENAI_COMPATIBLE_API_KEY` | API key for `LLM_PROVIDER=openai_compatible`. |
| `OPENAI_COMPATIBLE_MODEL` | Model name for `LLM_PROVIDER=openai_compatible`. |
| `HOME_ASSISTANT_URL` | Optional Home Assistant base URL. |
| `HOME_ASSISTANT_TOKEN` | Optional long-lived access token. |
| `HOME_ASSISTANT_SENSOR_MAP` | Optional JSON map of room/vehicle sensor entity IDs. |
| `COOKIE_SECURE` | Set `true` only when serving over HTTPS. |
| `ALLOWED_HOSTS` | Comma-separated hosts when not using the local defaults. |
| `ALLOWED_ORIGINS` | Comma-separated origins when not using the local defaults. |

No Open-Meteo API key is required.

---

## Air-quality data and outlook

The outdoor display uses Open-Meteo's CAMS-based model data. The outlook pill reports:

> `Automatic: CAMS Europe where available, CAMS Global elsewhere`

The request uses `domains=auto`, so Open-Meteo selects the European or global CAMS domain for the queried coordinates. Typical grid resolution is approximately 11 km in CAMS Europe and 45 km in CAMS Global.

This is a **modelled US AQI estimate**. It is not an official national AQI reading, not a station measurement, and not a street-level or route-level sensor reading. Neighbourhood conditions can differ from the selected model point. When data is unavailable, UtilityForge says so instead of inventing a value.

Indoor and vehicle AQI are never inferred from outdoor AQI. They come only from a reading you enter or a compatible connected sensor.

---

## AI assistant and notifications

`UtilityForge AI` uses your already-approved current location when available; otherwise it uses the selected profile's household city. Opening chat does not trigger a new browser location prompt. Use the current-location button in chat to grant or refresh it, or mention a city directly in your question, for example:

> What should I check in Gurugram tomorrow morning?

The question and public air-quality context are sent to an AI model for monitoring and analysis. With a local Ollama provider they stay on this computer; with a configured cloud provider they are sent to that provider. A separate checkbox controls whether the selected profile's age and optional health notes are included for that question. Do not enter medical record numbers or other highly sensitive details.

For Hugging Face Inference Providers/Router:

```text
LLM_PROVIDER=huggingface
HF_TOKEN=hf_...
HF_MODEL=openai/gpt-oss-20b
```

Use the full namespaced chat model ID. Inference Providers require prepaid credits or an active PRO subscription; if the account has none, the app shows a labelled local fallback instead of a model answer.

For Grok (xAI):

```text
LLM_PROVIDER=grok
XAI_API_KEY=...
XAI_MODEL=grok-3-mini
```

For Groq:

```text
LLM_PROVIDER=groq
GROQ_API_KEY=...
GROQ_MODEL=llama-3.3-70b-versatile
```

For NVIDIA AI Endpoints / NIM:

```text
LLM_PROVIDER=nvidia
NVIDIA_API_KEY=...
NVIDIA_MODEL=nvidia/nemotron-3.5-bolt-e4b
```

For any other OpenAI-compatible chat service, including OpenAI, Together, OpenRouter, or a self-hosted gateway:

```text
LLM_PROVIDER=openai_compatible
OPENAI_COMPATIBLE_BASE_URL=https://api.openai.com/v1
OPENAI_COMPATIBLE_API_KEY=...
OPENAI_COMPATIBLE_MODEL=gpt-4o-mini
```

Keys are read only by the Python backend from `.env`; they are never sent to the browser.

Hourly browser notifications use the same configured provider to summarise the air-quality data already being fetched for the selected location. They are delivered while the tab is open after you grant notification permission. Health notes are never included in notifications.

---

## Location, caching, and refresh

- Select **Use my location** and grant browser permission. Browser location requires localhost or HTTPS.
- The selected coordinates and last successful public AQI response are stored in `localStorage` under the signed-in account's local key, not in the account database.
- On refresh, the last successful result is restored immediately and fresh data is requested for the same saved coordinates.
- If refresh fails, the saved reading stays visible and is marked as saved. Cached readings older than six hours are discarded instead of being presented as current.
- City selections follow the same restore-and-refresh behaviour.
- Use **Settings → Clear saved location** to remove browser-stored location data. This does not remove the household city saved on the profile.
- Use the same origin consistently: `http://127.0.0.1:8000` and `http://localhost:8000` have separate browser storage.
- Refreshing the public model estimate every hour is not continuous GPS tracking.

---

## Password recovery

1. On the sign-in page, select **Forgot your password?** The option stays visible after a wrong-password error.
2. Enter your username and select **Continue**. UtilityForge shows that account's recovery question.
3. Enter the answer, choose and confirm a new password, then select **Set new password**.

A recovery session is valid for 15 minutes, allows five incorrect answer attempts, and cannot be reused. Requesting the question again invalidates earlier reset sessions.

New accounts set a recovery question and answer during registration. Existing accounts can add or update theirs under **Settings & Privacy → Recovery question**. Changing it requires the current password and invalidates any reset session already in progress. Answers are stored as salted hashes, not plain text, and matching ignores case and extra spaces.

No email address or SMTP service is used.

---

## Indoor and vehicle readings

### Manual readings

1. Open **Indoor Air Quality**.
2. Choose a room or **Car**.
3. Read PM2.5, PM10, or the device AQI from your monitor or purifier display.
4. Enter at least one value and choose the reading source.
5. Select **Save reading**.

UtilityForge stores values exactly as entered. It does not convert between device AQI scales or calculate an indoor AQI from PM readings.

### Optional Home Assistant connection

For compatible sensors already exposed in Home Assistant:

```text
HOME_ASSISTANT_URL=http://homeassistant.local:8123
HOME_ASSISTANT_TOKEN=your_home_assistant_long_lived_access_token
HOME_ASSISTANT_SENSOR_MAP={"Living room":{"pm25":"sensor.living_room_pm25","pm10":"sensor.living_room_pm10"},"Car":{"pm25":"sensor.car_pm25"}}
```

Restart UtilityForge after editing `.env`. The connection is read-only; UtilityForge does not control purifiers, fans, or vehicle systems. See the [Home Assistant REST API](https://developers.home-assistant.io/docs/api/rest/) documentation for entity state access and long-lived tokens.

---

## Security and privacy

- Family profile details are encrypted locally before storage.
- Passwords are stored as salted scrypt hashes.
- Session cookies are HttpOnly with `SameSite=Lax`.
- Every mutating `/api` request requires a double-submit CSRF token.
- `Host` and `Origin` headers are validated. Defaults allow `127.0.0.1:8000`, `localhost:8000`, and `[::1]:8000`; override with `ALLOWED_HOSTS` and `ALLOWED_ORIGINS` when needed.
- Sign-in and recovery requests are throttled in memory per username and client IP.
- Security headers include `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and a restrictive `Content-Security-Policy`.
- Provider, database, and Home Assistant errors are logged locally while the browser receives a short, non-sensitive message.

This is a local prototype, not a medical device and not a production enterprise identity platform. Do not expose the development server directly to the public internet.

---

## Public deployment with Docker

The app container only speaks HTTP on an internal port. A Caddy container terminates public HTTPS, obtains a certificate automatically, and forwards requests to the app.

```text
Internet → Caddy (80/443, HTTPS) → app:8000 → /app/data on a named volume
```

### 1. Files included

| File | Purpose |
|---|---|
| `Dockerfile` | Python 3.12 image, non-root user, one Uvicorn worker, container health check |
| `.dockerignore` | Keeps `.env`, local data, virtualenvs and tests out of the image |
| `compose.yaml` | App + Caddy services, persistent volumes, HTTPS-only port mapping |
| `Caddyfile` | Automatic HTTPS using `PUBLIC_HOST` and `CADDY_EMAIL` from the environment |
| `deploy.env.example` | Safe server-side `.env` template with no real secrets |

### 2. Prepare the server

Install Docker Engine and the Compose plugin, point a DNS A/AAAA record at the server, and open ports `80` and `443`. Then:

```bash
git clone https://github.com/pritamdas27aug/utilityforge-fullstack.git
cd utilityforge-fullstack
cp deploy.env.example .env
nano .env
chmod 600 .env
```

Fill in:

- `PUBLIC_HOST` — the exact hostname without scheme or port, for example `air.example.com`.
- `PUBLIC_ORIGIN` — the same hostname with `https://`, for example `https://air.example.com`. These must match what users type. If you serve both apex and `www`, use `example.com,www.example.com` for `PUBLIC_HOST` and `https://example.com,https://www.example.com` for `PUBLIC_ORIGIN`.
- `CADDY_EMAIL` — a real address for certificate notices.
- `APP_ENCRYPTION_KEY` — generate it once and back it up permanently:

  ```bash
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```

  Losing this key makes existing encrypted family health notes unreadable.

- `LLM_PROVIDER` and one provider's key, for example `LLM_PROVIDER=groq` with `GROQ_API_KEY` and `GROQ_MODEL`. Supported hosted providers: `groq`, `grok`, `nvidia`, `gemini`, `huggingface`, `openai_compatible`. See the environment table above for the exact variable names. Do not leave `LLM_PROVIDER=ollama` in the container unless you also deploy a separate Ollama service with the model downloaded.
- `AI_API_TIMEOUT_SECONDS` — leave at `300` for slow model answers.

`compose.yaml` sets `ALLOWED_HOSTS` and `ALLOWED_ORIGINS` from those two values and forces `COOKIE_SECURE=true`, so the app only accepts requests for your HTTPS domain. `COOKIE_SECURE=true` means plain HTTP sign-in will not work; that is intentional.

### 3. Start and verify

```bash
docker compose config          # checks .env values and mounts
docker compose up -d --build
docker compose ps
docker compose logs -f app     # Ctrl+C to stop following logs
```

Check from another machine:

```bash
curl https://air.example.com/api/health
```

Expected:

```json
{"status":"ok","application":"UtilityForge","version":"2.2.0"}
```

Then open `https://air.example.com` in a browser and smoke-test: create an account, check the air quality, ask the AI Assistant, use the Destination Checker shortcut, toggle dark mode, try a password reset, and allow browser notifications.

### 4. Backups

Accounts, sessions, profiles and notifications live in the `app-data` volume at `/app/data/utilityforge.db` (SQLite with WAL files). Back up the whole directory together with `.env`:

```bash
docker compose cp app:/app/data ./backup-data
tar czf utilityforge-backup.tar.gz backup-data .env
```

Store the archive off-server and test a restore before relying on it. Keep one app worker: sign-in, chat and recovery throttles are in-memory, so scaling out would weaken them. If you later need multiple replicas, move those counters to a shared store such as Redis.

### 5. Deployment notes

- The app's `/api/health` route skips the public `Host` check so Docker's internal health check works; it returns no application data.
- Caddy has no restrictive response-header timeout here, so long AI answers are not cut off. If you replace Caddy with Nginx, add `proxy_read_timeout 360s;` to the location block.
- Browser geolocation requires HTTPS, which Caddy provides.
- Never publish port `8000`; only Caddy's `80` and `443` are mapped to the host.
- After changing `.env`, run `docker compose up -d` to recreate the containers with the new values.

---

## Short-term Fly.io deployment (7-day demo)

Fly.io gives a new account **$1 of credit with no credit card, valid for 7 days**. One 512 MB Machine plus a 1 GB persistent volume costs about **$0.90 for 7 days**, so it fits that credit for light use. Adding a card instead gives $5/month of usage; either way the volume keeps accounts and sessions across restarts and deploys.

### 1. Files included

| File | Purpose |
|---|---|
| `fly.toml` | App name, HTTPS ports, host/origin allow-lists, health check, and the volume mount at `/app/data` |
| `Dockerfile` | Same image used by Compose; Fly overrides `APP_USER` to root so the mounted volume is writable |

No secret values are stored in `fly.toml`; they are set with `fly secrets set`.

### 2. Deploy

Install and log in to the [Fly CLI](https://fly.io/docs/flyctl/install/), then run:

```bash
fly auth login
fly apps create aqi-utilityforge
fly volumes create utilityforge_data --region iad --size 1 --yes
fly secrets set APP_ENCRYPTION_KEY='<paste-a-generated-key>'
fly secrets set NVIDIA_API_KEY='<your-key>'
fly deploy --ha=false
```

Generate the encryption key once and keep it safe:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

If `aqi-utilityforge` is already taken, change `app`, `ALLOWED_HOSTS`, and `ALLOWED_ORIGINS` in `fly.toml` to your chosen name before deploying.

### 3. Verify

```bash
curl https://aqi-utilityforge.fly.dev/api/health
```

Expected:

```json
{"status":"ok","application":"UtilityForge","version":"2.2.0"}
```

Then open the URL in a browser and check sign-up, sign-in, chat, and a reload after a few minutes. Create one account and keep it logged in — that is the check that the volume is working.

### 4. Remove it after 7 days

Destroying an app does **not** delete its volume:

```bash
fly volumes list -a aqi-utilityforge
fly apps destroy aqi-utilityforge
fly volumes destroy <volume-id>
```

### 5. Deployment notes

- Use `--ha=false`: Fly creates two Machines by default, and a volume can only be attached to one.
- Do not auto-stop the Machine for this demo; `fly.toml` keeps one Machine running so the first request is fast.
- `APP_ENCRYPTION_KEY` must stay the same if you later move the database elsewhere; changing it makes encrypted profile notes unreadable.
- The Fly image runs as root only to own the mounted volume. Docker Compose continues to use the non-root `appuser`.

---

## Testing

Install development dependencies and run the Python suite:

```bash
python -m pip install -r requirements-dev.txt
ruff check .
ruff format --check .
mypy
python -m pytest -q
```

`pyproject.toml` is the single Python quality config. It keeps imports sorted, catches common bugs, enforces lightweight style rules, type-checks every source module, and requires 85% coverage across `app/`, `backend.py`, `database.py`, `security.py`, and `services/`. The Python gates and the frontend lint/format checks run in GitHub Actions on pushes and pull requests to `main`.

Frontend tooling is independent:

```bash
npm install
npm run lint
npm run format:check
```

Pre-commit hooks are configured in `.pre-commit-config.yaml`. Install them with `pre-commit install`; the hooks use the same Ruff and mypy versions declared in `requirements-dev.txt` and skip test files for mypy.

The tests use mocked provider responses. They validate request construction, auth and recovery behaviour, CSRF and Host/Origin enforcement, profile ownership, location handling, router mounting, frontend contracts, and error states. They do not prove that an external provider or a local smart-home device is reachable from your machine.

Manual browser checks are documented in [`LOCATION_AND_AQI_TESTING.md`](LOCATION_AND_AQI_TESTING.md).

---

## Project structure

```text
utilityforge_fullstack/
├── backend.py              # compatibility shim for older imports
├── database.py
├── security.py
├── run_app.py
├── setup_env.py
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml
├── .pre-commit-config.yaml
├── package.json
├── eslint.config.js
├── .prettierrc.json
├── .github/
│   └── workflows/
│       └── ci.yml
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── main.py
│   ├── models.py
│   ├── services.py
│   ├── state.py
│   └── routers/
│       ├── __init__.py
│       ├── air_quality.py
│       ├── auth.py
│       ├── chat.py
│       ├── indoor.py
│       ├── notifications.py
│       ├── planner.py
│       ├── profiles.py
│       ├── settings.py
│       └── system.py
├── services/
│   ├── air_quality.py
│   ├── assistant.py
│   ├── daily_routine.py
│   ├── home_assistant.py
│   ├── indoor_air.py
│   └── sustainable_choices.py
├── tests/
│   ├── test_air_quality.py
│   ├── test_app_structure.py
│   ├── test_assistant_providers.py
│   ├── test_backend.py
│   ├── test_deployment_contract.py
│   ├── test_frontend_contract.py
│   └── test_home_assistant.py
├── Dockerfile
├── .dockerignore
├── compose.yaml
├── Caddyfile
├── fly.toml
├── .env.example
├── deploy.env.example
├── README.md
├── UI_REDESIGN_NOTES.md
├── LOCATION_AND_AQI_TESTING.md
└── web/
    ├── index.html
    ├── sw.js
    └── static/
        ├── app.js         # classic-script entry
        ├── js/            # ES modules
        ├── styles.css
        └── favicon.svg
```

---

## Updating an earlier installation

**Back up before replacing anything.**

1. Stop the running UtilityForge process.
2. Back up the previous `.env` and `data/utilityforge.db`.
3. Extract this release into a new folder and test it independently.
4. To retain accounts and encrypted profiles, copy the old `.env` and database into the new project.
5. Preserve the original `APP_ENCRYPTION_KEY`.
6. Install requirements in a fresh virtual environment and start with `python run_app.py`.

The database initializer adds missing tables and columns without replacing existing user or family-profile records. `indoor_readings`, `notifications`, and `password_reset_tokens` are created automatically.

---

## Local logs

The app writes `INFO` logs to the terminal running `python run_app.py`. Successful air-quality fetches log the resolved location, model domain, current timestamp, US AQI, and forecast point count. Successful assistant answers log the provider, model, execution mode, answer length, and whether health details were shared. Provider failures log a short fallback reason.

Prompts, health notes, coordinates, API keys, and full model responses are not logged.

## Troubleshooting

| Problem | Check |
| --- | --- |
| `ModuleNotFoundError` | Activate `.venv` and reinstall `requirements.txt`. |
| Browser cannot open the page | Confirm `python run_app.py` is running and use `http://127.0.0.1:8000`. |
| Sign-in does not persist | Allow cookies for `127.0.0.1` and use the same address every time. |
| Existing profile cannot be decrypted | Restore the original `.env` with the same `APP_ENCRYPTION_KEY`. |
| Location disappears after refresh | Use the same origin, allow site storage, and reselect **Use my location**. |
| Browser location does not work | Use localhost or HTTPS and grant location permission. |
| No model data is returned | Check internet access and retry. The app does not invent an AQI value. |
| Indoor history is empty | Save a manual reading or configure a Home Assistant sensor map. |
| Home Assistant is not connected | Verify URL, token, and numeric sensor entity states. |
| AI answer reports a model error | The backend retries briefly, then provides a labelled local fallback. |

---

## Repository notes

This README is the GitHub landing page for the project. Additional design and manual-testing notes live in [`UI_REDESIGN_NOTES.md`](UI_REDESIGN_NOTES.md), [`LOCATION_AND_AQI_TESTING.md`](LOCATION_AND_AQI_TESTING.md), and [`design_reference/DESIGN.md`](design_reference/DESIGN.md).

No `LICENSE` file is included yet; add one before publishing if you want to define reuse terms explicitly.
