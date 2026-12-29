"""Domain service actions for the MeteoSwiss integration."""

from __future__ import annotations

from datetime import timedelta

from meteoswiss_async import WarningDetail
import probatio

from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, service
from homeassistant.util.json import JsonObjectType, JsonValueType

from .const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_INCLUDE_OUTLOOK,
    CONF_POSTAL_CODE,
    DOMAIN,
    SERVICE_GET_PRECIPITATION_FORECAST,
    SERVICE_GET_WARNINGS,
    WARN_TYPE_TO_SLUG,
)
from .coordinator import MeteoSwissConfigEntry

GET_WARNINGS_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): str,
        probatio.Optional(ATTR_INCLUDE_OUTLOOK, default=True): cv.boolean,
    }
)

GET_PRECIPITATION_FORECAST_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): str,
    }
)


def _serialize_warning(warning: WarningDetail) -> JsonObjectType:
    """Serialize a MeteoSwiss WarningDetail into a JSON-compatible dictionary."""
    links: list[JsonValueType] = [
        {
            "text": link.text,
            "url": link.url,
            "alt_url": link.alt_url,
        }
        for link in warning.links
    ]
    return {
        "warn_type": WARN_TYPE_TO_SLUG.get(warning.warn_type, "unknown"),
        "warn_type_id": int(warning.warn_type),
        "warn_level": warning.warn_level,
        "valid_from": warning.valid_from.isoformat(),
        "valid_to": (
            warning.valid_to.isoformat() if warning.valid_to is not None else None
        ),
        "outlook": warning.outlook,
        "region_id": warning.region_id,
        "ordering": warning.ordering,
        "text": warning.text,
        "html_text": warning.html_text,
        "links": links,
    }


def _get_loaded_entry(hass: HomeAssistant, entry_id: str) -> MeteoSwissConfigEntry:
    """Resolve and validate a loaded MeteoSwiss config entry."""
    entry: MeteoSwissConfigEntry = service.async_get_config_entry(
        hass, DOMAIN, entry_id
    )
    return entry


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register domain-level MeteoSwiss actions."""

    async def _async_handle_get_warnings(call: ServiceCall) -> ServiceResponse:
        """Handle the meteoswiss.get_warnings service call."""
        entry = _get_loaded_entry(hass, call.data[ATTR_CONFIG_ENTRY_ID])
        weather = entry.runtime_data.weather_coordinator.data
        if weather is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="no_weather_data",
            )

        include_outlook: bool = call.data[ATTR_INCLUDE_OUTLOOK]
        warnings = [
            _serialize_warning(warning)
            for warning in weather.warnings
            if include_outlook or not warning.outlook
        ]
        return {
            "postal_code": entry.data[CONF_POSTAL_CODE],
            "warnings": warnings,
        }

    async def _async_handle_get_precipitation_forecast(
        call: ServiceCall,
    ) -> ServiceResponse:
        """Handle the meteoswiss.get_precipitation_forecast service call."""
        entry = _get_loaded_entry(hass, call.data[ATTR_CONFIG_ENTRY_ID])
        weather = entry.runtime_data.weather_coordinator.data
        if weather is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="no_weather_data",
            )

        graph = weather.graph
        points_10m: list[JsonValueType] = [
            {
                "datetime": (graph.start + timedelta(minutes=10 * idx)).isoformat(),
                "mean_mm_h": mean_val,
                "min_mm_h": (
                    graph.precipitation_min_10m[idx]
                    if idx < len(graph.precipitation_min_10m)
                    else None
                ),
                "max_mm_h": (
                    graph.precipitation_max_10m[idx]
                    if idx < len(graph.precipitation_max_10m)
                    else None
                ),
            }
            for idx, mean_val in enumerate(graph.precipitation_mean_10m)
        ]
        hourly_points: list[JsonValueType] = [
            {
                "datetime": (
                    graph.start_low_resolution + timedelta(hours=idx)
                ).isoformat(),
                "mean_mm": mean_val,
                "min_mm": (
                    graph.precipitation_min_1h[idx]
                    if idx < len(graph.precipitation_min_1h)
                    else None
                ),
                "max_mm": (
                    graph.precipitation_max_1h[idx]
                    if idx < len(graph.precipitation_max_1h)
                    else None
                ),
            }
            for idx, mean_val in enumerate(graph.precipitation_mean_1h)
        ]

        return {
            "postal_code": entry.data[CONF_POSTAL_CODE],
            "start": graph.start.isoformat(),
            "interval_minutes": 10,
            "unit": "mm/h",
            "points": points_10m,
            "start_low_resolution": graph.start_low_resolution.isoformat(),
            "hourly_unit": "mm",
            "hourly_points": hourly_points,
        }

    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_WARNINGS,
        _async_handle_get_warnings,
        schema=GET_WARNINGS_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_PRECIPITATION_FORECAST,
        _async_handle_get_precipitation_forecast,
        schema=GET_PRECIPITATION_FORECAST_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
