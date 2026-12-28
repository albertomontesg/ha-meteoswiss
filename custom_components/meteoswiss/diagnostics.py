"""Diagnostics support for the MeteoSwiss integration."""

from __future__ import annotations

import hashlib
from typing import Any

from meteoswiss_async import PollenData, StationInformation, Weather, WebcamPreview

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_LATITUDE, CONF_LONGITUDE, CONF_POSTAL_CODE
from .coordinator import MeteoSwissConfigEntry

TO_REDACT: frozenset[str] = frozenset(
    {
        CONF_LATITUDE,
        CONF_LONGITUDE,
        CONF_POSTAL_CODE,
        "lat",
        "lon",
    }
)


def _serialize_weather(weather: Weather | None) -> dict[str, Any] | None:
    """Serialize key weather coordinator fields for diagnostics."""
    if weather is None:
        return None
    return {
        "current_weather": {
            "time": weather.current_weather.time.isoformat(),
            "temperature": weather.current_weather.temperature,
            "icon": (
                int(weather.current_weather.icon)
                if weather.current_weather.icon is not None
                else None
            ),
            "condition": weather.current_weather.condition.value,
        },
        "warnings_count": len(weather.warnings),
        "warnings_overview": [
            {
                "warn_type": int(item.warn_type),
                "warn_level": item.warn_level,
            }
            for item in weather.warnings_overview
        ],
        "daily_forecast_count": len(weather.forecast),
        "hourly_forecast_count": len(weather.graph.hourly_forecasts),
        "precipitation_10m_points": len(weather.graph.precipitation_mean_10m),
        "sunrise_count": len(weather.graph.sunrise),
        "sunset_count": len(weather.graph.sunset),
    }


def _serialize_station(station: StationInformation | None) -> dict[str, Any] | None:
    """Serialize live station measurements for diagnostics."""
    if station is None:
        return None
    return {
        "station_id": station.station_id,
        "time": station.time.isoformat(),
        "temperature": station.temperature,
        "dew_point": station.dew_point,
        "humidity": station.humidity,
        "wind_speed": station.wind_speed,
        "wind_gust": station.wind_gust,
        "wind_direction": station.wind_direction,
        "wind_cardinal_direction": (
            station.wind_cardinal_direction.value
            if station.wind_cardinal_direction is not None
            else None
        ),
        "pressure_sea": station.pressure_sea,
        "pressure_standard": station.pressure_standard,
        "pressure_station": station.pressure_station,
        "precipitation": station.precipitation,
        "sunshine": station.sunshine,
        "global_radiation": station.global_radiation,
        "snow_new": station.snow_new,
        "snow_total": station.snow_total,
    }


def _serialize_pollen(pollen: PollenData | None) -> dict[str, Any] | None:
    """Serialize pollen measurements for diagnostics."""
    if pollen is None:
        return None
    latest = pollen.latest
    return {
        "station_code": pollen.station_code,
        "measurement_count": len(pollen.measurements),
        "latest": (
            {
                "timestamp": latest.timestamp.isoformat(),
                "alder": latest.alder,
                "birch": latest.birch,
                "hazel": latest.hazel,
                "beech": latest.beech,
                "ash": latest.ash,
                "oak": latest.oak,
                "grasses": latest.grasses,
            }
            if latest is not None
            else None
        ),
    }


def _serialize_webcam(webcam: WebcamPreview | None) -> dict[str, Any] | None:
    """Serialize webcam metadata without exposing raw base64 image payloads."""
    if webcam is None:
        return None
    raw_bytes = webcam.preview_image_bytes
    return {
        "station_id": webcam.station_id,
        "station_name": webcam.station_name,
        "preview_byte_length": len(raw_bytes),
        "preview_sha256": hashlib.sha256(raw_bytes).hexdigest(),
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: MeteoSwissConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a MeteoSwiss config entry."""
    runtime_data = entry.runtime_data
    weather_coord = runtime_data.weather_coordinator
    station_coord = runtime_data.station_coordinator
    pollen_coord = runtime_data.pollen_coordinator
    webcam_coord = runtime_data.webcam_coordinator

    diagnostics_payload: dict[str, Any] = {
        "entry": {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "data": dict(entry.data),
        },
        "weather": {
            "last_update_success": weather_coord.last_update_success,
            "last_update_success_time": (
                weather_coord.last_update_success_time.isoformat()
                if weather_coord.last_update_success_time is not None
                else None
            ),
            "data": _serialize_weather(weather_coord.data),
        },
        "station": (
            {
                "station_code": station_coord.station_code,
                "last_update_success": station_coord.last_update_success,
                "data": _serialize_station(station_coord.data),
            }
            if station_coord is not None
            else None
        ),
        "pollen": (
            {
                "station_code": pollen_coord.station_code,
                "last_update_success": pollen_coord.last_update_success,
                "data": _serialize_pollen(pollen_coord.data),
            }
            if pollen_coord is not None
            else None
        ),
        "webcam": (
            {
                "station_id": webcam_coord.station_id,
                "last_update_success": webcam_coord.last_update_success,
                "data": _serialize_webcam(webcam_coord.data),
            }
            if webcam_coord is not None
            else None
        ),
    }

    return async_redact_data(diagnostics_payload, TO_REDACT)
