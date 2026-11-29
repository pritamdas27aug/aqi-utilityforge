"""Worldwide Open-Meteo/CAMS air-quality estimates for city and GPS locations.

The browser stores a user-approved last location and cached result locally.
This service does not store coordinates or provide street-level measurements.
"""

from __future__ import annotations

import logging
import math
import re
import threading
import time
from collections import OrderedDict
from typing import Any

import requests
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

OPEN_METEO_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
OPEN_METEO_AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
REQUEST_TIMEOUT = (5, 18)
GEOCODE_CACHE_TTL_SECONDS = 6 * 60 * 60
GEOCODE_CACHE_MAX_ENTRIES = 128
_geocode_cache: OrderedDict[tuple[str, str], tuple[float, dict[str, Any]]] = OrderedDict()
_geocode_cache_lock = threading.Lock()


def clear_geocode_cache() -> None:
    """Clear the in-process geocoder cache (used by tests and manual refreshes)."""
    with _geocode_cache_lock:
        _geocode_cache.clear()


def _cached_location(city: str, state: str) -> dict[str, Any] | None:
    key = (city.casefold(), state.casefold())
    now = time.monotonic()
    with _geocode_cache_lock:
        entry = _geocode_cache.get(key)
        if entry is None:
            return None
        stored_at, location = entry
        if now - stored_at > GEOCODE_CACHE_TTL_SECONDS:
            _geocode_cache.pop(key, None)
            return None
        _geocode_cache.move_to_end(key)
        return dict(location)


def _cache_location(city: str, state: str, location: dict[str, Any]) -> None:
    key = (city.casefold(), state.casefold())
    with _geocode_cache_lock:
        _geocode_cache[key] = (time.monotonic(), dict(location))
        _geocode_cache.move_to_end(key)
        while len(_geocode_cache) > GEOCODE_CACHE_MAX_ENTRIES:
            _geocode_cache.popitem(last=False)


# City-centre fallbacks are deliberately limited to known Indian cities. They
# are used only if the public geocoder is unreachable, and are labelled as such.
INDIAN_CITY_CENTRES: dict[str, tuple[str, str, float, float]] = {
    "delhi": ("New Delhi", "Delhi", 28.6139, 77.2090),
    "new delhi": ("New Delhi", "Delhi", 28.6139, 77.2090),
    "gurgaon": ("Gurugram", "Haryana", 28.4595, 77.0266),
    "gurugram": ("Gurugram", "Haryana", 28.4595, 77.0266),
    "noida": ("Noida", "Uttar Pradesh", 28.5355, 77.3910),
    "mumbai": ("Mumbai", "Maharashtra", 19.0760, 72.8777),
    "bombay": ("Mumbai", "Maharashtra", 19.0760, 72.8777),
    "bengaluru": ("Bengaluru", "Karnataka", 12.9716, 77.5946),
    "bangalore": ("Bengaluru", "Karnataka", 12.9716, 77.5946),
    "kolkata": ("Kolkata", "West Bengal", 22.5726, 88.3639),
    "calcutta": ("Kolkata", "West Bengal", 22.5726, 88.3639),
    "chennai": ("Chennai", "Tamil Nadu", 13.0827, 80.2707),
    "madras": ("Chennai", "Tamil Nadu", 13.0827, 80.2707),
    "hyderabad": ("Hyderabad", "Telangana", 17.3850, 78.4867),
    "pune": ("Pune", "Maharashtra", 18.5204, 73.8567),
    "ahmedabad": ("Ahmedabad", "Gujarat", 23.0225, 72.5714),
    "jaipur": ("Jaipur", "Rajasthan", 26.9124, 75.7873),
    "lucknow": ("Lucknow", "Uttar Pradesh", 26.8467, 80.9462),
    "chandigarh": ("Chandigarh", "Chandigarh", 30.7333, 76.7794),
}

CITY_ALIASES = {
    "delhi": ["New Delhi", "Delhi"],
    "new delhi": ["New Delhi", "Delhi"],
    "gurgaon": ["Gurugram", "Gurgaon"],
    "gurugram": ["Gurugram", "Gurgaon"],
    "bangalore": ["Bengaluru", "Bangalore"],
    "bengaluru": ["Bengaluru", "Bangalore"],
    "bombay": ["Mumbai", "Bombay"],
    "mumbai": ["Mumbai", "Bombay"],
    "calcutta": ["Kolkata", "Calcutta"],
    "kolkata": ["Kolkata", "Calcutta"],
    "madras": ["Chennai", "Madras"],
    "chennai": ["Chennai", "Madras"],
}


def _clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _normalise(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", _clean(value).casefold())


def _result_admin_values(result: dict[str, Any]) -> set[str]:
    """Collect the normalized region/country labels used to disambiguate a city."""
    values = {
        _normalise(result.get("admin1")),
        _normalise(result.get("admin2")),
        _normalise(result.get("country")),
        _normalise(result.get("country_code")),
    }
    return {value for value in values if value}


def _qualifier_matches(wanted_qualifiers: set[str], admin_values: set[str]) -> bool:
    """Match a user region against full and abbreviated admin labels.

    Some datasets report "National Capital Territory of Delhi" while the user
    enters "Delhi", so exact equality alone wrongly rejects the correct city.
    """
    for wanted in wanted_qualifiers:
        if wanted in admin_values:
            return True
        if len(wanted) < 3:
            continue
        for admin in admin_values:
            if len(admin) >= 3 and (wanted in admin or admin in wanted):
                return True
    return False


def _number_or_none(value: Any) -> float | None:
    try:
        if value is None or str(value).strip().upper() in {"", "NA", "N/A", "NULL", "NONE", "-"}:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _aqi_category(value: Any) -> tuple[str, str]:
    """Return the standard US AQI band label and UI tone."""
    number = _number_or_none(value)
    if number is None:
        return "Not available", "neutral"
    if number <= 50:
        return "Good", "good"
    if number <= 100:
        return "Moderate", "warn"
    if number <= 150:
        return "Unhealthy for sensitive groups", "warn"
    if number <= 200:
        return "Unhealthy", "bad"
    if number <= 300:
        return "Very unhealthy", "bad"
    return "Hazardous", "bad"


def _fallback_city_location(city: str, state: str) -> dict[str, Any] | None:
    item = INDIAN_CITY_CENTRES.get(_normalise(city))
    if not item:
        return None
    name, fallback_state, latitude, longitude = item
    return {
        "name": name,
        "state": fallback_state or state,
        "country": "India",
        "latitude": latitude,
        "longitude": longitude,
        "timezone": "Asia/Kolkata",
        "coordinate_method": "Approximate city-centre fallback",
        "location_note": "The public global geocoder was unavailable. A published city-centre coordinate is being used; this is not a neighbourhood-level location.",
    }


def _geocode_query(query: str) -> list[dict[str, Any]]:
    """Search the global Open-Meteo geocoder (no India-only country filter)."""
    parameters: dict[str, str | int] = {"name": query, "count": 20, "language": "en", "format": "json"}
    response = requests.get(OPEN_METEO_GEOCODING_URL, params=parameters, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    return payload.get("results", []) or []


def find_location_coordinates(city: str, state: str = "") -> dict[str, Any]:
    """Resolve a city anywhere in the world, using region/country to disambiguate."""
    city_clean, region_clean = _clean(city), _clean(state)
    if not city_clean:
        raise ValueError("Enter a city or use the current-location button before checking air quality.")

    cached = _cached_location(city_clean, region_clean)
    if cached is not None:
        return cached

    queries: list[str] = []
    if region_clean:
        queries.append(f"{city_clean}, {region_clean}")
    queries.append(city_clean)
    queries.extend(
        f"{alias}, {region_clean}" if region_clean else alias for alias in CITY_ALIASES.get(city_clean.casefold(), [])
    )
    # Keep order but remove duplicates without losing the caller's casing.
    seen_queries: set[str] = set()
    query_texts: list[str] = []
    for query in queries:
        key = query.casefold()
        if key in seen_queries:
            continue
        seen_queries.add(key)
        query_texts.append(query)

    last_network_error: Exception | None = None
    wanted_name_values = {city_clean, *CITY_ALIASES.get(city_clean.casefold(), [])}
    wanted_names = {_normalise(item) for item in wanted_name_values}
    wanted_qualifiers = {_normalise(item) for item in re.split(r"[,/]", region_clean) if _normalise(item)}

    for query in query_texts:
        try:
            results = _geocode_query(query)
        except (requests.RequestException, ValueError) as error:
            last_network_error = error
            break
        if not results:
            continue

        def score(result: dict[str, Any]) -> tuple[int, int, int]:
            result_name = _normalise(result.get("name"))
            admin_values = _result_admin_values(result)
            exact_name = (
                4
                if result_name in wanted_names
                else (
                    2
                    if any(
                        result_name.startswith(item) or item.startswith(result_name) for item in wanted_names if item
                    )
                    else 0
                )
            )
            qualifier_match = 1 if _qualifier_matches(wanted_qualifiers, admin_values) else 0
            # A matching state, province or country is the strongest disambiguator.
            return qualifier_match, exact_name, int(result.get("population") or 0)

        ranked = sorted(results, key=score, reverse=True)
        best_match = ranked[0]
        if best_match.get("latitude") is None or best_match.get("longitude") is None:
            continue
        # Avoid selecting an unrelated city when a user supplied a region qualifier.
        if wanted_qualifiers and not _qualifier_matches(wanted_qualifiers, _result_admin_values(best_match)):
            # Some datasets omit admin1/country details. Continue to next query,
            # but allow an exact city result if there is only one unambiguous match.
            exact_matches = [item for item in results if _normalise(item.get("name")) in wanted_names]
            if len(exact_matches) != 1:
                continue
            best_match = exact_matches[0]
        location = {
            "name": best_match.get("name", city_clean),
            "state": best_match.get("admin1", region_clean),
            "country": best_match.get("country", ""),
            "country_code": best_match.get("country_code", ""),
            "latitude": float(best_match["latitude"]),
            "longitude": float(best_match["longitude"]),
            "timezone": best_match.get("timezone", "auto"),
            "coordinate_method": "Open-Meteo global geocoding",
            "location_note": "City-level coordinates are used to select an air-quality model grid cell. This is not street-level monitoring; nearby locations may differ.",
        }
        _cache_location(city_clean, region_clean, location)
        return dict(location)

    if last_network_error:
        fallback = _fallback_city_location(city_clean, region_clean)
        if fallback:
            return fallback
        raise RuntimeError(
            "The public global location service could not be reached. Check your internet connection and try again."
        ) from last_network_error
    qualifier_text = f" in {region_clean}" if region_clean else ""
    raise LookupError(
        f"Could not find {city_clean}{qualifier_text}. Try adding its state, province or country, or use the current-location button."
    )


QUESTION_LOCATION_PREPOSITIONS = {
    "in",
    "at",
    "near",
    "around",
    "for",
    "to",
    "about",
    "visiting",
    "visit",
    "from",
    "towards",
    "toward",
}
QUESTION_LOCATION_STOPWORDS = {
    "a",
    "an",
    "the",
    "this",
    "that",
    "these",
    "those",
    "my",
    "our",
    "your",
    "their",
    "his",
    "her",
    "its",
    "me",
    "you",
    "us",
    "them",
    "him",
    "it",
    "here",
    "there",
    "today",
    "tomorrow",
    "tonight",
    "yesterday",
    "morning",
    "afternoon",
    "evening",
    "night",
    "week",
    "month",
    "year",
    "day",
    "days",
    "next",
    "last",
    "what",
    "which",
    "who",
    "when",
    "where",
    "why",
    "how",
    "should",
    "would",
    "could",
    "can",
    "will",
    "do",
    "does",
    "did",
    "is",
    "are",
    "was",
    "were",
    "be",
    "been",
    "and",
    "or",
    "but",
    "if",
    "because",
    "while",
    "with",
    "without",
    "of",
    "during",
    "on",
    "by",
    "over",
    "under",
    "air",
    "quality",
    "aqi",
    "pm",
    "pm2",
    "pm25",
    "pm10",
    "levels",
    "level",
    "data",
    "reading",
    "readings",
    "source",
    "sources",
    "information",
    "details",
    "conditions",
    "condition",
    "family",
    "child",
    "children",
    "kid",
    "kids",
    "member",
    "members",
    "home",
    "house",
    "room",
    "indoor",
    "outdoor",
    "outdoors",
    "exercise",
    "activity",
    "activities",
    "commute",
    "commuting",
    "travel",
    "travelling",
    "traveling",
    "trip",
    "journey",
    "walk",
    "walking",
    "take",
    "taken",
    "pet",
    "pets",
    "dog",
    "dogs",
    "run",
    "running",
    "school",
    "work",
    "office",
    "check",
    "checking",
    "review",
    "understand",
    "know",
    "plan",
    "plans",
    "please",
    "thanks",
    "explain",
    "mean",
    "like",
    "look",
    "looking",
    "go",
    "going",
    "good",
    "bad",
    "safe",
    "better",
    "best",
}


def _question_location_candidates(question: str, excluded_names: list[str] | None = None) -> list[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z'\u2019-]*", question or "")
    excluded = {_normalise(name) for name in (excluded_names or []) if name}
    candidates: list[str] = []
    for index, token in enumerate(tokens):
        if token.casefold() not in QUESTION_LOCATION_PREPOSITIONS:
            continue
        words: list[str] = []
        for following in tokens[index + 1 : index + 6]:
            normalized = _normalise(following)
            if (
                normalized in QUESTION_LOCATION_PREPOSITIONS
                or normalized in QUESTION_LOCATION_STOPWORDS
                or normalized in excluded
                or len(normalized) < 2
            ):
                break
            words.append(following)
            candidate = " ".join(words)
            if len(candidate) >= 3:
                candidates.append(candidate)
    ordered = list(dict.fromkeys(candidates))
    return sorted(ordered, key=len, reverse=True)


def find_question_location(question: str, excluded_names: list[str] | None = None) -> dict[str, str] | None:
    """Find a city mentioned in a question, accepting it only when the geocoder resolves it."""
    # Bound outbound geocoding so a long question cannot trigger an unbounded
    # chain of slow network requests.
    for candidate in _question_location_candidates(question, excluded_names)[:3]:
        try:
            location = find_location_coordinates(candidate)
        except (LookupError, ValueError, RuntimeError):
            continue
        return {
            "city": location.get("name") or candidate,
            "state": location.get("state") or "",
            "candidate": candidate,
        }
    return None


def _fetch_model_for_location(location: dict[str, Any], forecast_days: int = 2) -> dict[str, Any]:
    parameters = {
        "latitude": location["latitude"],
        "longitude": location["longitude"],
        "current": "us_aqi,pm2_5,pm10,nitrogen_dioxide,ozone,sulphur_dioxide,carbon_monoxide,european_aqi",
        "hourly": "us_aqi,pm2_5,pm10,european_aqi",
        "forecast_days": forecast_days,
        "timezone": location.get("timezone") or "auto",
        # Open-Meteo selects CAMS Europe where available and CAMS Global elsewhere.
        "domains": "auto",
    }
    try:
        response = requests.get(OPEN_METEO_AIR_URL, params=parameters, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        response_data = response.json()
    except requests.Timeout as error:
        raise RuntimeError("The global air-quality service took too long to respond. Try again shortly.") from error
    except requests.RequestException as error:
        raise RuntimeError(
            "Could not contact the global air-quality service. Check your internet connection and try again."
        ) from error
    except ValueError as error:
        raise RuntimeError("The global air-quality service returned an unreadable response.") from error

    current = response_data.get("current", {}) or {}
    hourly = response_data.get("hourly", {}) or {}
    category, tone = _aqi_category(current.get("us_aqi"))
    times = hourly.get("time", []) or []
    aqi_values = hourly.get("us_aqi", []) or []
    pm25_values = hourly.get("pm2_5", []) or []
    pm10_values = hourly.get("pm10", []) or []
    european_values = hourly.get("european_aqi", []) or []
    forecast = []
    for index, time_value in enumerate(times[:36]):
        forecast.append(
            {
                "time": time_value,
                "us_aqi": aqi_values[index] if index < len(aqi_values) else None,
                "european_aqi": european_values[index] if index < len(european_values) else None,
                "pm2_5": pm25_values[index] if index < len(pm25_values) else None,
                "pm10": pm10_values[index] if index < len(pm10_values) else None,
            }
        )

    model_domain = "Automatic: CAMS Europe where available, CAMS Global elsewhere"
    logger.info(
        "Air-quality API data received: location=%s, country=%s, model_domain=%s, current_time=%s, us_aqi=%s, forecast_points=%s",
        location.get("name") or "unknown",
        location.get("country") or "",
        model_domain,
        current.get("time"),
        current.get("us_aqi"),
        len(forecast),
    )
    return {
        "status": "available" if current or forecast else "empty",
        "location": location,
        "current": current,
        "current_category": category,
        "current_tone": tone,
        "current_units": response_data.get("current_units", {}),
        "hourly": hourly,
        "forecast": forecast,
        "hourly_units": response_data.get("hourly_units", {}),
        "source": "Open-Meteo Air Quality API; Copernicus Atmosphere Monitoring Service (CAMS) European and Global forecast datasets",
        "source_url": "https://open-meteo.com/en/docs/air-quality-api",
        "model_domain": model_domain,
        "model_grid": "Approximately 11 km in CAMS Europe and 45 km in CAMS Global",
        "location_note": location.get("location_note"),
        "note": (
            "This is a model-based estimate, not a ground-station observation. The value shown is on the US AQI scale. "
            "CAMS Europe is used where available; CAMS Global is used elsewhere. Model grid cells are regional estimates, "
            "not street-level or route-level measurements."
        ),
    }


def fetch_cams_model_estimate(city: str, state: str = "") -> dict[str, Any]:
    """Fetch a worldwide CAMS-based estimate from a typed city and region/country."""
    location = find_location_coordinates(city, state)
    return _fetch_model_for_location(location)


def fetch_model_estimate_for_coordinates(
    latitude: float, longitude: float, accuracy: float | None = None
) -> dict[str, Any]:
    """Fetch a one-time model estimate for browser-authorized coordinates; never stores GPS."""
    latitude = float(latitude)
    longitude = float(longitude)
    if not math.isfinite(latitude) or not -90 <= latitude <= 90:
        raise ValueError("The browser returned an invalid latitude. Please allow location access again.")
    if not math.isfinite(longitude) or not -180 <= longitude <= 180:
        raise ValueError("The browser returned an invalid longitude. Please allow location access again.")
    location = {
        "name": "Your current location",
        "state": "",
        "country": "",
        "latitude": latitude,
        "longitude": longitude,
        "timezone": "auto",
        "coordinate_method": "Browser geolocation (permission granted)",
        "location_note": "The browser shared your coordinates for this one-time check. They are not saved to your account. The selected CAMS grid cell is regional and is not a street-level measurement.",
        "accuracy_metres": round(float(accuracy))
        if accuracy is not None and math.isfinite(float(accuracy)) and float(accuracy) >= 0
        else None,
    }
    return _fetch_model_for_location(location)


def fetch_location_snapshot(city: str, state: str = "") -> dict[str, Any]:
    """Fetch the worldwide Open-Meteo/CAMS model estimate for a city.

    This build intentionally uses one consistent global model source; no
    official national AQI or station observation is implied.
    """
    load_dotenv()
    city_clean, state_clean = _clean(city), _clean(state)
    snapshot: dict[str, Any] = {
        "city": city_clean,
        "state": state_clean,
        "model": None,
        "model_error": None,
        "model_status": "pending",
        "source_mode": "global_model_estimate",
    }

    try:
        location = find_location_coordinates(city_clean, state_clean)
        snapshot["resolved_location"] = location
        snapshot["city"] = location.get("name", city_clean)
        snapshot["state"] = location.get("state", state_clean)
        snapshot["model"] = _fetch_model_for_location(location)
        snapshot["model_status"] = snapshot["model"].get("status", "available")
    except Exception as error:
        snapshot["model_status"] = "error"
        snapshot["model_error"] = str(error)
        logger.warning(
            "Air-quality lookup failed: city=%s, state=%s, error=%s",
            city_clean,
            state_clean,
            error,
        )
    return snapshot


def fetch_location_snapshot_for_coordinates(
    latitude: float, longitude: float, accuracy: float | None = None
) -> dict[str, Any]:
    """Fetch global model data for a one-time browser location; no profile data is changed."""
    model = fetch_model_estimate_for_coordinates(latitude, longitude, accuracy)
    return {
        "city": "Your current location",
        "state": "",
        "resolved_location": model.get("location"),
        "source_mode": "global_model_estimate",
        "model": model,
        "model_error": None,
        "model_status": model.get("status", "available"),
        "location_mode": "browser_geolocation",
    }
