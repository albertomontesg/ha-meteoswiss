"""Constants and shared helpers for the MeteoSwiss integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from meteoswiss_async import Language, WarnType

from homeassistant.const import Platform

DOMAIN: Final = "meteoswiss"

PLATFORMS: Final[list[Platform]] = [
    Platform.WEATHER,
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.IMAGE,
]

# Config entry data keys (strict shared contract).
CONF_POSTAL_CODE: Final = "postal_code"
CONF_NAME: Final = "name"
CONF_LANGUAGE: Final = "language"
CONF_LATITUDE: Final = "latitude"
CONF_LONGITUDE: Final = "longitude"
CONF_STATION_CODE: Final = "station_code"
CONF_STATION_NAME: Final = "station_name"
CONF_STATION_MEASUREMENTS: Final = "station_measurements"
CONF_POLLEN_STATION_CODE: Final = "pollen_station_code"
CONF_POLLEN_STATION_NAME: Final = "pollen_station_name"
CONF_WEBCAM_STATION_ID: Final = "webcam_station_id"
CONF_WEBCAM_STATION_NAME: Final = "webcam_station_name"

# Optional station metadata snapshot keys stored in config entry data.
CONF_STATION_CANTON: Final = "station_canton"
CONF_STATION_HEIGHT: Final = "station_height"
CONF_STATION_WIGOS_ID: Final = "station_wigos_id"
CONF_STATION_LINK: Final = "station_link"
CONF_POLLEN_STATION_CANTON: Final = "pollen_station_canton"
CONF_POLLEN_STATION_HEIGHT: Final = "pollen_station_height"
CONF_POLLEN_STATION_WIGOS_ID: Final = "pollen_station_wigos_id"
CONF_POLLEN_STATION_LINK: Final = "pollen_station_link"

# Sentinel value for disabling optional stations/webcams in dropdown selectors.
OPTION_NONE: Final = "none"

# Coordinator polling intervals.
WEATHER_SCAN_INTERVAL: Final = timedelta(minutes=10)
STATION_SCAN_INTERVAL: Final = timedelta(minutes=10)
POLLEN_SCAN_INTERVAL: Final = timedelta(minutes=60)
WEBCAM_SCAN_INTERVAL: Final = timedelta(minutes=15)

# Integration metadata & attribution.
INTEGRATION_VERSION: Final = "1.0.0"
USER_AGENT: Final = f"HomeAssistant-MeteoSwiss/{INTEGRATION_VERSION}"
ATTRIBUTION: Final = "Data provided by MeteoSwiss"
MANUFACTURER: Final = "MeteoSwiss"
METEOSWISS_URL: Final = "https://www.meteoswiss.admin.ch"

# Domain service names and field keys.
SERVICE_GET_WARNINGS: Final = "get_warnings"
SERVICE_GET_PRECIPITATION_FORECAST: Final = "get_precipitation_forecast"
ATTR_CONFIG_ENTRY_ID: Final = "config_entry_id"
ATTR_INCLUDE_OUTLOOK: Final = "include_outlook"

# Repair issue translation keys.
ISSUE_STATION_NOT_FOUND: Final = "station_not_found"
ISSUE_POLLEN_STATION_NOT_FOUND: Final = "pollen_station_not_found"
ISSUE_WEBCAM_NOT_FOUND: Final = "webcam_not_found"

# Supported MeteoSwiss API language codes.
SUPPORTED_LANGUAGES: Final[tuple[str, ...]] = (
    Language.DE.value,
    Language.FR.value,
    Language.IT.value,
    Language.EN.value,
)

# Approximate WGS84 bounding box for Switzerland (avoids reverse-lookup calls abroad).
SWISS_LATITUDE_MIN: Final = 45.8
SWISS_LATITUDE_MAX: Final = 47.9
SWISS_LONGITUDE_MIN: Final = 5.9
SWISS_LONGITUDE_MAX: Final = 10.6

# Sensor enum option values.
WARNING_LEVEL_OPTIONS: Final[list[str]] = [
    "none",
    "level_1",
    "level_2",
    "level_3",
    "level_4",
    "level_5",
]

WARN_TYPE_TO_SLUG: Final[dict[WarnType, str]] = {
    WarnType.WIND: "wind",
    WarnType.THUNDERSTORM: "thunderstorm",
    WarnType.RAIN: "rain",
    WarnType.SNOW: "snow",
    WarnType.SLIPPERY_ROADS: "slippery_roads",
    WarnType.FROST: "frost",
    WarnType.THAW: "thaw",
    WarnType.HEAT_WAVE: "heat_wave",
    WarnType.AVALANCHE: "avalanche",
    WarnType.EARTHQUAKE: "earthquake",
    WarnType.FOREST_FIRE: "forest_fire",
    WarnType.FLOOD: "flood",
}

CARDINAL_DIRECTION_OPTIONS: Final[list[str]] = [
    "n",
    "nne",
    "ne",
    "ene",
    "e",
    "ese",
    "se",
    "sse",
    "s",
    "ssw",
    "sw",
    "wsw",
    "w",
    "wnw",
    "nw",
    "nnw",
]


def warning_level_to_state(level: int) -> str:
    """Map a MeteoSwiss integer warning level (0..5) to its enum state string."""
    if level <= 0:
        return "none"
    clamped = min(level, 5)
    return f"level_{clamped}"


def ha_language_to_meteoswiss(language: str | None) -> Language:
    """Map a Home Assistant language code to a supported MeteoSwiss Language."""
    if not language:
        return Language.EN
    prefix = language.lower().split("-", maxsplit=1)[0].split("_", maxsplit=1)[0]
    match prefix:
        case "de":
            return Language.DE
        case "fr":
            return Language.FR
        case "it":
            return Language.IT
        case _:
            return Language.EN
