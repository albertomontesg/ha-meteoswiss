"""Tests for MeteoSwiss domain service actions."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import replace
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoswiss.const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_INCLUDE_OUTLOOK,
    DOMAIN,
    SERVICE_GET_PRECIPITATION_FORECAST,
    SERVICE_GET_WARNINGS,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from . import DEFAULT_POSTAL_CODE, load_weather, setup_integration


@pytest.fixture(autouse=True)
def _override_platforms() -> Generator[None]:
    """Skip entity platform forwarding in isolated service tests."""
    with patch("custom_components.meteoswiss.PLATFORMS", []):
        yield


async def test_get_warnings_with_and_without_outlook(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test meteoswiss.get_warnings filters outlook warnings when requested."""
    weather = load_weather()
    # Mark second warning as an outlook warning to test include_outlook filtering
    outlook_warning = replace(weather.warnings[1], outlook=True, valid_to=None)
    weather_with_outlook = replace(
        weather, warnings=[weather.warnings[0], outlook_warning]
    )
    mock_meteoswiss_client.get_weather.return_value = weather_with_outlook

    await setup_integration(hass, mock_config_entry)

    # Default include_outlook=True returns both warnings
    response_all = await hass.services.async_call(
        DOMAIN,
        SERVICE_GET_WARNINGS,
        {ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id},
        blocking=True,
        return_response=True,
    )
    assert response_all is not None
    assert response_all["postal_code"] == DEFAULT_POSTAL_CODE
    warnings_all = response_all["warnings"]
    assert isinstance(warnings_all, list)
    assert len(warnings_all) == 2
    assert warnings_all[0]["warn_type"] == "rain"
    assert warnings_all[0]["warn_level"] == 3
    assert warnings_all[0]["outlook"] is False
    assert warnings_all[0]["text"] == "Heavy rain expected in the Zurich region."
    assert warnings_all[1]["warn_type"] == "avalanche"
    assert warnings_all[1]["outlook"] is True
    assert warnings_all[1]["valid_to"] is None
    assert len(warnings_all[1]["links"]) == 2
    assert warnings_all[1]["links"][0]["alt_url"] == "https://www.slf.ch/qr/wr"

    # include_outlook=False excludes the outlook warning
    response_active = await hass.services.async_call(
        DOMAIN,
        SERVICE_GET_WARNINGS,
        {
            ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
            ATTR_INCLUDE_OUTLOOK: False,
        },
        blocking=True,
        return_response=True,
    )
    assert response_active is not None
    assert len(response_active["warnings"]) == 1
    assert response_active["warnings"][0]["warn_type"] == "rain"


async def test_get_precipitation_forecast(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test meteoswiss.get_precipitation_forecast returns 10m and hourly series."""
    weather = load_weather()
    # Shorten min/max arrays by 1 to also verify None fallback for mismatched lengths
    graph_trimmed = replace(
        weather.graph,
        precipitation_min_10m=weather.graph.precipitation_min_10m[:-1],
        precipitation_max_10m=weather.graph.precipitation_max_10m[:-1],
        precipitation_min_1h=weather.graph.precipitation_min_1h[:-1],
        precipitation_max_1h=weather.graph.precipitation_max_1h[:-1],
    )
    mock_meteoswiss_client.get_weather.return_value = replace(
        weather, graph=graph_trimmed
    )

    await setup_integration(hass, mock_config_entry)

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_GET_PRECIPITATION_FORECAST,
        {ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id},
        blocking=True,
        return_response=True,
    )
    assert response is not None
    assert response["postal_code"] == DEFAULT_POSTAL_CODE
    assert response["interval_minutes"] == 10
    assert response["unit"] == "mm/h"
    assert response["hourly_unit"] == "mm"
    assert response["start"] == weather.graph.start.isoformat()
    assert (
        response["start_low_resolution"]
        == weather.graph.start_low_resolution.isoformat()
    )

    points = response["points"]
    assert isinstance(points, list)
    assert len(points) == 12
    assert points[0] == {
        "datetime": weather.graph.start.isoformat(),
        "mean_mm_h": 0.1,
        "min_mm_h": 0.0,
        "max_mm_h": 0.2,
    }
    assert points[-1]["min_mm_h"] is None
    assert points[-1]["max_mm_h"] is None

    hourly = response["hourly_points"]
    assert isinstance(hourly, list)
    assert len(hourly) == 4
    assert hourly[0]["mean_mm"] == 0.5
    assert hourly[0]["min_mm"] == 0.2
    assert hourly[0]["max_mm"] == 0.8
    assert hourly[-1]["min_mm"] is None
    assert hourly[-1]["max_mm"] is None


@pytest.mark.parametrize(
    "service_name",
    [SERVICE_GET_WARNINGS, SERVICE_GET_PRECIPITATION_FORECAST],
)
async def test_services_invalid_or_unloaded_entry_raise_validation_error(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    service_name: str,
) -> None:
    """Test calling services with invalid or unloaded entry raises ServiceValidationError."""
    await setup_integration(hass, mock_config_entry)

    # Nonexistent config entry ID
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            service_name,
            {ATTR_CONFIG_ENTRY_ID: "nonexistent_entry_id"},
            blocking=True,
            return_response=True,
        )

    # Unloaded config entry
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            service_name,
            {ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id},
            blocking=True,
            return_response=True,
        )


@pytest.mark.parametrize(
    "service_name",
    [SERVICE_GET_WARNINGS, SERVICE_GET_PRECIPITATION_FORECAST],
)
async def test_services_missing_weather_data_raises_translated_error(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    service_name: str,
) -> None:
    """Test calling services when coordinator has no weather data raises translated error."""
    await setup_integration(hass, mock_config_entry)
    mock_config_entry.runtime_data.weather_coordinator.data = None  # type: ignore[assignment]

    with pytest.raises(HomeAssistantError) as err_info:
        await hass.services.async_call(
            DOMAIN,
            service_name,
            {ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id},
            blocking=True,
            return_response=True,
        )

    assert err_info.value.translation_domain == DOMAIN
    assert err_info.value.translation_key == "no_weather_data"
