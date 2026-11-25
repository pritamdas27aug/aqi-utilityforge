# Location, AQI and indoor-reading test guide

The automated test suite mocks network responses. Use the following manual checks on the Mac or PC running UtilityForge to verify the real browser and external service connection.

## 1. Browser location persists after refresh

1. Sign in at `http://127.0.0.1:8000`.
2. Open Dashboard and select **Use my location**.
3. Grant browser location permission.
4. Confirm the modelled US AQI, category, source and model timestamp appear.
5. Refresh the browser tab.
6. Confirm the last successful reading is visible immediately with a saved-reading note, and that UtilityForge requests a fresh model reading.
7. Navigate to Air Quality Monitor. The same saved location should still be selected.
8. Select Refresh. The existing reading should remain visible while the refresh runs.
9. Open Settings and select **Clear saved location**. The browser-stored coordinates and cached reading should be removed. The household city remains available.

Use the same web address for every check. `localhost` and `127.0.0.1` are separate browser storage origins.

## 2. Worldwide city search

Try a few city/region combinations, for example:

- Delhi / Delhi, India
- London / United Kingdom
- Toronto / Ontario, Canada
- New York / New York, USA

The app should show one global modelled US AQI estimate if the external services return a value. The estimate is not an official national AQI or station measurement.

## 3. AQI severity styling

Use locations/times with different returned US AQI estimates or inspect mocked fixtures with these values:

- 35: Good (green)
- 85: Moderate (amber)
- 145: Unhealthy for sensitive groups (amber)
- 180: Unhealthy (red)
- 260: Very unhealthy (red)

Confirm the large AQI summary, full-width condition banner and overview status card all use the matching severity treatment. These numbers are test fixtures, not real-time AQI claims.

## 4. Family gender field

1. Open Family Members.
2. Select Add family member.
3. Confirm the Gender selector is displayed.
4. Add a test profile with a selected value.
5. Reopen the profile and confirm the selected value remains saved.

## 5. Indoor room and car readings

1. Open Indoor Air Quality.
2. Choose Living room and enter a PM2.5 value, a source and optional notes.
3. Save and confirm the result appears in Recent readings.
4. Choose Car and save a test PM reading.
5. Confirm selecting Car shows the car record in its history.

UtilityForge stores the measurement as entered. It does not calculate or convert a device AQI scale.

## 6. Home Assistant sensor integration

Configure `HOME_ASSISTANT_URL`, `HOME_ASSISTANT_TOKEN` and `HOME_ASSISTANT_SENSOR_MAP` in `.env` with valid numeric sensor entities, then restart UtilityForge. Check the live smart-device readings card. The integration is read-only.

## 7. Test limitation

The automated tests mock Open-Meteo, the configured AI provider and Home Assistant responses. They do not prove that the user's internet connection, browser permission, AI provider key or smart-home devices are live and reachable. Those need to be verified on the user's own machine.
