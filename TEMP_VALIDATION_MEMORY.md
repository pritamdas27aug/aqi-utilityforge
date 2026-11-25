# TEMPORARY VALIDATION MEMORY — UtilityForge

Generated 2026-11-24 after a full read of the codebase and a local baseline test run.
Purpose: scratchpad / ground truth to validate future changes against. Safe to delete when done.
No secrets are recorded here; only configuration key names and observable behaviour.

---

## 1. Product boundaries (must not regress)

- Local FastAPI web app, version **2.2.0**, title "UtilityForge — Air Quality & Family Wellness Assistant".
- Outdoor AQI is **only** Open-Meteo / CAMS model data on the **US AQI scale**. It is never presented as official national AQI, a station reading, or street-level measurement. Missing data must stay missing ("No model reading returned"), never invented.
- Indoor/vehicle values come **only** from manual entry or read-only Home Assistant sensors. The app never infers indoor air from outdoor AQI.
- Prototype disclaimer everywhere: not a medical device, not for emergency decisions, do not expose to public internet.

## 2. Code map

| Path | Responsibility |
|---|---|
| `run_app.py` | Entry point; uvicorn on `127.0.0.1:8000`, no reload; prints startup instructions. |
| `backend.py` | FastAPI app, Pydantic request models, all `/api` routes, CSRF middleware, static mount `/static`, SPA at `/`. Calls `initialize_database()` at import. |
| `database.py` | SQLite at `data/utilityforge.db`; WAL + foreign keys; accounts, encrypted family profiles, sessions, indoor readings. |
| `security.py` | scrypt password hashing, Fernet profile encryption/decryption, session token create/hash. |
| `setup_env.py` | Creates `.env` with `APP_ENCRYPTION_KEY` once; never overwrites existing key; chmod 600. |
| `services/air_quality.py` | Global geocoding (Open-Meteo), Indian city-centre fallback only when geocoder unreachable, CAMS model fetch, AQI bands, snapshot builders for city and GPS. |
| `services/assistant.py` | Provider switch (`ollama` default, `gemini`), prompt building, output normalisation (XML/JSON/markdown/control-token stripping), labelled local fallback. |
| `services/daily_routine.py` | Deterministic morning/afternoon/evening advice from model AQI. |
| `services/sustainable_choices.py` | Deterministic lower-emission travel suggestions. |
| `services/indoor_air.py` | Static indoor-air checklist. |
| `services/home_assistant.py` | Read-only `GET /api/states/<entity>` for configured numeric PM2.5/PM10/AQI entities. |
| `web/index.html` | Auth screen, app shell, sidebar/topbar, family dialog. |
| `web/static/app.js` | All client state, hash routing, API calls, localStorage location cache, rendering. |
| `web/static/styles.css` | Severity styling (`.aqi-condition-banner.good/.warn/.bad`), sticky two-column topbar. |
| `tests/` | 4 test modules; frontend contract tests assert literal strings in JS/CSS/HTML. |

## 3. Security and session contracts

- CSRF: middleware in `backend.py` sets `utilityforge_csrf` cookie on `GET /`; every `POST/PUT/PATCH/DELETE` under `/api/` must send the same value in `X-CSRF-Token` (double-submit, `secrets.compare_digest`). Frontend `api()` helper adds the header automatically.
- Session: `utilityforge_session` HttpOnly cookie, SameSite=Lax; Secure only when `COOKIE_SECURE=true`. Raw token is random (`token_urlsafe(48)`); only SHA-256 hash is stored in `auth_sessions`. 30 days with `remember_me`, otherwise 1 day.
- Passwords: salted scrypt (`n=2**14, r=8, p=1, dklen=64`), constant-time verify. Plaintext never stored.
- Family profile details encrypted as Fernet JSON using `APP_ENCRYPTION_KEY`. Losing/changing that key makes existing profiles undecryptable (500 on profile endpoints).
- Ownership checks: `_current_user` -> 401; `_owned_profile` -> 404 on chat and daily-plan; profiles/readings queries filter by `owner_user_id`.
- Never log or persist secrets; `.env` holds `APP_ENCRYPTION_KEY`, `GEMINI_API_KEY`, `HOME_ASSISTANT_TOKEN`, `OLLAMA_API_KEY`.

## 4. API surface (`backend.py`)

Public: `GET /`, `GET /api/health`, `GET /api/status`.
Auth: `POST /api/auth/register`, `/api/auth/login`, `/api/auth/logout`, `/api/auth/recovery-question`, `/api/auth/reset-password`; `POST /api/account/recovery-question`; `GET /api/me`.
Profiles: `GET/POST /api/profiles`, `PUT/DELETE /api/profiles/{id}`.
Air: `POST /api/air-quality`, `POST /api/air-quality/coordinates` (GPS used once, not stored server-side).
Assistant/planning: `POST /api/chat`, `POST /api/daily-plan`.
Indoor: `GET /api/indoor-guidance`, `GET/POST /api/indoor-readings`, `GET /api/indoor-device/readings`.
Notifications: `GET /api/notifications`, `POST /api/notifications/check`, `/api/notifications/read-all`, `/api/notifications/{id}/read`; `GET /sw.js`.
Info: `GET /api/settings-summary`.

## 5. Data model (`database.py`)

- `users(id, username UNIQUE, display_name, password_salt, password_hash, recovery_question, recovery_answer_salt, recovery_answer_hash, created_at)`
- `family_profiles(id, owner_user_id FK, member_name, encrypted_details, is_primary, created_at)`
- `auth_sessions(id, owner_user_id FK, token_hash UNIQUE, expires_at, created_at)`
- `indoor_readings(id, owner_user_id FK, location_name, location_type, pm25, pm10, device_aqi, source_label, notes, recorded_at)`
- `notifications(id, owner_user_id FK, title, body, aqi, category, location_label, provider, is_read, created_at)`
- `password_reset_tokens(id, owner_user_id FK, token_hash UNIQUE, expires_at, used_at, created_at)`
- Indices on session hash/expiry, indoor owner/time, notification owner/time, and reset token/expiry. Account creation also inserts the primary profile.

## 6. Key service behaviour

- Geocoder queries `"city, region"` then city, plus aliases; ranks by qualifier match, exact name, population. No India-only `countryCode` filter. Fallback coordinates exist only for known Indian cities and are labelled "Approximate city-centre fallback".
- Model request uses `domains=auto`, `current=us_aqi,...`, `hourly=us_aqi,...`, `forecast_days=2`, up to 36 hourly points in `forecast`.
- AQI bands: <=50 Good, <=100 Moderate, <=150 Unhealthy for sensitive groups, <=200 Unhealthy, <=300 Very unhealthy, else Hazardous.
- `fetch_location_snapshot()` swallows upstream exceptions into `model_error` / `model_status="error"` and returns HTTP 200 with a degraded snapshot; it does not raise 502.
- Assistant: `LLM_PROVIDER` (`ollama` default in code) selects provider. Health notes enter the prompt only when `share_health_details=True`. Provider failure returns `provider="local_fallback"` with a `notice`. Gemini retries transient 503/429/500/502/"high demand" up to 3 attempts.
- Frontend caches selected place + last successful snapshot in `localStorage` key `utilityforge:last-location:v1:${user.id}` (modes `city` / `coordinates`); restores cached result first, then refreshes; `preserveCachedOnEmpty` keeps the old AQI when refresh has no value; Settings → Clear saved location removes it.

## 7. Baseline validation run (2026-11-24)

Setup performed: `pip install -q -r requirements-dev.txt` into `.venv` (pytest 9.2.0, httpx installed — this was the only environment change).

Command: `.venv/bin/python -m pytest -q` from repo root.

Result: **18 passed, 2 failed in ~59 s.**

Failures, both in `tests/test_air_quality.py`:
1. `test_assistant_returns_data_grounded_fallback_without_gemini_key`: expected `provider == "local_fallback"`, got `"ollama"`.
2. `test_gemini_temporary_503_is_retried_then_accepted`: expected `provider == "gemini"`, got `"ollama"`.

Cause: local `.env` sets `LLM_PROVIDER=ollama` and a real Ollama server is running at `127.0.0.1:11434` with `gpt-oss:20b`. Both tests only manipulate `GEMINI_API_KEY` and never set `LLM_PROVIDER`, so they exercise Ollama. The ~59 s runtime is real local model inference, not a hang. These are environment/provider mismatch failures, not crashes in application code.

## 8. Discrepancies worth validating before any "fix"

1. **Provider mismatch (highest priority).** README, UI copy ("Gemini-powered", "sent to Google Gemini"), `/api/status`, `setup_env.py`, and the two failing tests assume Gemini; local `.env` selects Ollama and `assistant.py` defaults to Ollama. `LLM_PROVIDER`/`OLLAMA_*` keys exist in local `.env` but are **absent** from `.env.example`, `setup_env.py`, and README. Decide the intended provider first; then align docs, UI, status endpoint, tests, and defaults.
2. Tests are environment-dependent: they do not isolate `LLM_PROVIDER`, `OLLAMA_BASE_URL`, or `OLLAMA_API_KEY`, so results change with local `.env` and whether Ollama is running.
3. `/api/status` always reports `assistant.gemini_configured` and the Gemini model regardless of the active provider; the chat privacy notice claims Gemini even when Ollama (local or cloud) is used. Privacy/UX wording may be inaccurate.
4. `backend.py::chat` monkeypatched in `test_backend.py`, so the end-to-end test does not exercise the real assistant path.
5. `app.js::sendChatMessage` sets `state.snapshotLocation` from chat city/region even when coordinates were used; minor stale-label risk after a GPS chat.
6. No git repository in this folder — no diff history; make a manual backup before edits.

## 9. Validation checklist for future changes

- Re-run `.venv/bin/python -m pytest -q`; baseline is 18 pass / 2 fail until the provider mismatch is resolved. Treat any *new* failure as a regression.
- All mutating API calls must carry the CSRF header; `GET /` must set the cookie.
- No GPS coordinates stored server-side; localStorage stays per user id and only in the browser.
- AQI wording keeps "modelled US AQI estimate", source, and timestamp; no invented values, no "official AQI" claims.
- Profile encryption key handling unchanged; no secrets in logs, tests, or this memory.
- Home Assistant integration remains read-only; no device control.
- Literal strings asserted by `tests/test_frontend_contract.py` are contracts — update tests deliberately when changing UI copy/CSS.
