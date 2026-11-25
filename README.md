# UtilityForge — Air Quality & Family Wellness Assistant

UtilityForge is a local web application with a dedicated HTML/CSS/JavaScript frontend and a Python FastAPI backend. It helps a household review worldwide model-based outdoor air-quality estimates, plan daily routines, keep family profiles, and record indoor or vehicle sensor readings.

## Included features

- Username/password registration and sign-in with persistent server-validated sessions.
- Password reset through a recovery question set at signup or in Settings; one answer attempt session is valid for 15 minutes.
- Encrypted family profile details, including age, gender, location and optional health notes.
- Worldwide city search using Open-Meteo geocoding.
- One-time browser location permission from the Dashboard, Air Quality Monitor and AI Assistant.
- Last selected location and last successful public AQI response cached in the browser for page refreshes. Fresh data is requested after the saved reading is restored.
- Global model-based current air-quality estimate and hourly outlook, using the US AQI scale.
- Automatic air-quality refresh every 5 minutes with a live countdown in the topbar.
- Optional hourly browser notifications with AI-generated guidance on going outdoors, masks and home precautions.
- Clear severity styling for good, elevated and unhealthy model estimates.
- AI question answering from the provider you configure, with a labelled local fallback when the model is unavailable.
- Daily routine and lower-emission travel suggestions.
- Indoor and car readings entered from the user's own monitor or purifier display, with a local history.
- Optional read-only Home Assistant connection for supported PM2.5, PM10 and device-AQI sensor entities.
- Room-by-room general indoor-air guidance.

## Important data distinction

The outdoor air-quality display uses Open-Meteo's model-based CAMS data and labels it as a **modelled US AQI estimate**. It is not an official national AQI reading, not a station measurement, and not a street-level sensor reading. CAMS model grid resolution varies by domain, and neighbourhood conditions can differ from the selected model point.

Indoor or vehicle air quality is not inferred from outdoor AQI. UtilityForge can only display indoor values when the user enters readings from a device or a compatible sensor is connected through Home Assistant. It does not pretend to measure a room or car when no sensor is connected.

## Requirements

- Python 3.12 or 3.13 recommended
- macOS, Windows, or Linux
- Internet access for Open-Meteo and, if you choose a cloud AI provider, that provider's service. Local models need no external AI service.

## macOS setup

Open Terminal and move into the extracted project folder. Example if it is in Downloads:

```bash
cd ~/Downloads/utilityforge_fullstack
```

Install Python 3.12 if it is not already installed:

```bash
brew install python@3.12
```

Create and activate a virtual environment:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

Install the required packages:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Create local settings (this creates an encryption key only if one does not already exist):

```bash
python setup_env.py
```

Open `.env` in a text editor and choose your AI provider with `LLM_PROVIDER` (`ollama` by default, or `gemini` for a cloud model). A cloud provider needs its API key (`GEMINI_API_KEY` for Gemini, `OLLAMA_API_KEY` for Ollama Cloud); a local Ollama server needs no key. No Open-Meteo API key is required for the air-quality model lookup. Home Assistant settings are optional and only needed when you have compatible indoor or vehicle sensors exposed through Home Assistant. Password recovery uses a question and answer saved with the account; no email address or SMTP service is required.

Start the application:

```bash
python run_app.py
```

Open this address in your browser:

```text
http://127.0.0.1:8000
```

To stop the application, return to Terminal and press `Control + C`.

Run the automated checks with:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The tests use mocked provider responses. They validate request construction and application behaviour but do not prove that an external provider or a local smart-home device is reachable from your laptop.

## Windows setup

Open Command Prompt in the extracted project folder:

```bat
py -3.12 -m venv .venv
.venv\\Scripts\\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python setup_env.py
python run_app.py
```

Then open `http://127.0.0.1:8000` in your browser.

## Updating an earlier UtilityForge installation

**Back up before replacing anything.**

1. Stop the running UtilityForge process.
2. Back up the previous `.env` file and `data/utilityforge.db` file.
3. Extract this project into a new folder and test it independently.
4. To retain previous accounts and encrypted family profiles, copy the previous `data/utilityforge.db` and `.env` into the new project's matching locations.
5. Preserve the original `APP_ENCRYPTION_KEY`. Do not generate a new key for an existing encrypted database.
6. Install this project's requirements in its own virtual environment and start with `python run_app.py`.

The database initializer adds any missing tables and columns without replacing existing user or family-profile records. The `indoor_readings`, `notifications`, and `password_reset_tokens` tables and the account `email` column are created automatically.

## Location selection and refresh behaviour

- Select **Use my location** and grant browser permission. Browser location requires localhost or HTTPS and explicit user permission.
- The selected coordinates and the last successful public air-quality response are stored in `localStorage` in that browser, under the signed-in account's local key. They are not stored in the account database.
- On refresh, UtilityForge restores the last successful result immediately, then requests fresh data for the same saved coordinates. If the refresh fails or returns no current model AQI, the last successful reading remains visible and is marked as saved.
- Selecting a city stores that city selection in the same browser storage and follows the same restore-and-refresh behaviour.
- Use **Settings → Clear saved location** to remove the location and its cached reading from that browser. This does not remove the saved household city.
- Use the same browser origin consistently (for example, always `http://127.0.0.1:8000`). Browsers treat `localhost` and `127.0.0.1` as different storage origins.
- This is a user-selected saved location, not continuous tracking. The app refreshes the public model estimate every 5 minutes using that saved location; it does not poll GPS in the background.

## Password reset

1. On the sign-in page, select **Forgot your password?** The option stays visible even after a wrong-password error.
2. Enter your username and select **Continue**. UtilityForge shows that account's recovery question.
3. Enter the answer, choose and confirm a new password, then select **Set new password**.
4. The recovery session expires after 15 minutes and cannot be reused. All existing sign-in sessions for that account are ended when the password changes.

New accounts set a recovery question and answer during registration. Existing accounts can add or update theirs under **Settings & Privacy → Recovery question**. The answer is stored as a salted hash, not plain text, and matching ignores case and extra spaces. If an older account has no recovery question, sign in with the current password and add one before you need it.

## Indoor and vehicle readings

### Manual readings

1. Open **Indoor Air Quality**.
2. Choose a room or **Car**.
3. Read PM2.5, PM10 or the device AQI from the monitor/purifier display.
4. Enter at least one value and choose the reading source.
5. Select **Save reading**. The data is stored in the local SQLite database and appears in the selected location's history.

UtilityForge stores the values as reported. It does not convert an AQI value between device scales or calculate an indoor AQI from PM readings. A purifier does not necessarily contain an air-quality sensor; check the device specification.

### Optional live sensor connection through Home Assistant

For compatible sensors already exposed in Home Assistant, add these settings to the project's `.env` file:

```text
HOME_ASSISTANT_URL=http://homeassistant.local:8123
HOME_ASSISTANT_TOKEN=your_home_assistant_long_lived_access_token
HOME_ASSISTANT_SENSOR_MAP={"Living room":{"pm25":"sensor.living_room_pm25","pm10":"sensor.living_room_pm10"},"Car":{"pm25":"sensor.car_pm25"}}
```

Replace the example entity IDs with the actual sensor entity IDs from your Home Assistant instance. Restart UtilityForge after editing `.env`.

The connection is read-only. UtilityForge requests the entity state from Home Assistant's REST API using a bearer token. Home Assistant documents the state endpoint as `GET /api/states/<entity_id>` and long-lived access tokens in the user's profile security settings. See [Home Assistant REST API](https://developers.home-assistant.io/docs/api/rest/) and [Authentication](https://developers.home-assistant.io/docs/auth_api/).

This does not directly connect to every purifier brand. Device compatibility depends on whether Home Assistant or another supported bridge can expose sensor values. UtilityForge does not switch purifier modes, operate fans or control car systems. To assess a direct manufacturer integration, the exact device make and model are required.

## AI assistant and privacy

The AI Assistant uses your current browser location by default when you open the chat. If location permission is not available, it falls back to the selected profile's household city. To ask about another place, mention the city in the question itself (for example, "What should I check in Gurugram tomorrow morning?"), and the assistant will look up that city for the answer.

The question and public air-quality context are sent to an AI model for monitoring and analysis when a cloud AI provider is configured; with local Ollama they stay on this computer. The selected profile's age and optional health notes are included only when the user ticks the separate sharing checkbox for that question. Do not enter medical record numbers or other highly sensitive information.

Hourly notifications use the same AI provider to summarise the air-quality data already being fetched for the selected location. They are delivered by the browser while the UtilityForge tab is open, after you grant notification permission. Health notes are never included in notifications. Closing the tab stops them; this local prototype does not use a background push service.

Family profile details are encrypted locally before storage. Passwords are stored as salted scrypt hashes. The application is a local prototype, not a medical device or a production enterprise identity platform. It does not provide medical diagnosis or treatment. Do not expose the development server directly to the public internet.

## Troubleshooting

- `ModuleNotFoundError`: activate `.venv` and install `requirements.txt` again.
- Browser cannot open the page: confirm `python run_app.py` is still running and use `http://127.0.0.1:8000`.
- Sign-in does not persist: allow cookies for `127.0.0.1` and use the same address every time.
- Existing profile cannot be decrypted: restore the original `.env` containing the same `APP_ENCRYPTION_KEY`.
- Location disappears after refresh: use the same origin (`127.0.0.1` versus `localhost` have separate browser storage), allow site storage, and reselect **Use my location** once. The new version also retains the last successful public result in browser storage.
- Browser location does not work: use localhost or HTTPS and grant browser location permission.
- No model data is returned: check internet access and retry. The app does not invent an AQI value.
- Indoor history is empty: a manual reading must be entered and saved, or a Home Assistant sensor map must be configured.
- Home Assistant is not connected: confirm its URL is reachable from the computer running UtilityForge, the long-lived token is correct, and each mapped entity ID exists and has a numeric state.
- The AI model returns a temporary availability error: the backend retries briefly and then provides a clearly labelled local fallback answer.

## Project structure

```text
utilityforge_fullstack/
├── backend.py
├── database.py
├── security.py
├── run_app.py
├── setup_env.py
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── README.md
├── UI_REDESIGN_NOTES.md
├── LOCATION_AND_AQI_TESTING.md
├── design_reference/
│   └── DESIGN.md
├── services/
│   ├── air_quality.py
│   ├── assistant.py
│   ├── daily_routine.py
│   ├── indoor_air.py
│   ├── home_assistant.py
│   └── sustainable_choices.py
├── tests/
└── web/
    ├── index.html
    └── static/
        ├── styles.css
        └── app.js
```
