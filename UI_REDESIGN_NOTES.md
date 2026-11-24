# UtilityForge UI and feature notes

This build follows the supplied Stitch UI reference and uses a custom HTML/CSS/JavaScript frontend served by FastAPI.

## Recent refinements

- AQI status uses a full-width amber or red condition banner, a tinted AQI summary card, a severity badge and a matching overview status card.
- The top bar uses a two-column layout with the location on the left and the household selector, user identity and sign-out controls aligned on the right.
- The family form includes gender choices. Gender is stored within the encrypted family profile details.
- Indoor Air Quality supports manual readings for rooms and a car, with a local history. It also includes an optional read-only Home Assistant sensor connection.
- Browser location and the last successful public AQI response are cached in the current browser after the user explicitly chooses Use my location. The last result is shown immediately after refresh while a fresh model response is requested.
- The global Open-Meteo/CAMS estimate is the single outdoor AQI data path.

## Indoor device integration boundary

A purifier does not automatically expose a PM or AQI sensor. Manual entry works with a device display. Automatic readings work only when a compatible sensor is exposed as a numeric entity through Home Assistant and the `.env` mapping is configured. This connection is read-only: no purifier or vehicle controls are implemented.

## AQI display boundary

The outdoor AQI value is modelled US AQI, not an official national AQI and not a street-level measurement. The UI shows source and timestamp and never invents a missing value.
