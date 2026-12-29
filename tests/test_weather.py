"""Tests for the MeteoSwiss weather platform."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import replace
from unittest.mock import AsyncMock, patch

from meteoswiss_async import Icon, MeteoSwissConnectionError
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from homeassistant.components.weather import (
    ATTR_WEATHER_DEW_POINT,
    ATTR_WEATHER_HUMIDITY,
    ATTR_WEATHER_PRESSURE,
    ATTR_WEATHER_TEMPERATURE,
    ATTR_WEATHER_WIND_BEARING,
    ATTR_WEATHER_WIND_GUST_SPEED,
    ATTR_WEATHER_WIND_SPEED,
    DOMAIN as WEATHER_DOMAIN,
    SERVICE_GET_FORECASTS,
)
from homeassistant.const import STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import load_station_information, load_weather, setup_integration


@pytest.fixture(autouse=True)
def _override_platforms() -> Generator[None]:
    """Load only the weather platform for weather entity tests."""
    with patch("custom_components.meteoswiss.PLATFORMS", [Platform.WEATHER]):
        yield


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_weather_entity_full_with_station_enrichment_and_snapshot(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test weather entity with PLZ data + station enrichment and match snapshot."""
    await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)

    state = hass.states.get("weather.zurich")
    assert state is not None
    assert state.state == "clear-night"
    assert state.attributes[ATTR_WEATHER_TEMPERATURE] == 9.2
    assert state.attributes[ATTR_WEATHER_HUMIDITY] == 81
    assert state.attributes[ATTR_WEATHER_DEW_POINT] == 5.4
    assert state.attributes[ATTR_WEATHER_WIND_SPEED] == 18.4
    assert state.attributes[ATTR_WEATHER_WIND_GUST_SPEED] == 34.6
    assert state.attributes[ATTR_WEATHER_WIND_BEARING] == 244
    assert state.attributes[ATTR_WEATHER_PRESSURE] == 1023.9


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_weather_entity_minimal_without_station(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry_minimal: MockConfigEntry,
) -> None:
    """Test weather entity without an optional weather station configured."""
    await setup_integration(hass, mock_config_entry_minimal)

    state = hass.states.get("weather.meteoswiss_8001")
    assert state is not None
    assert state.state == "clear-night"
    assert state.attributes[ATTR_WEATHER_TEMPERATURE] == 9.2
    assert ATTR_WEATHER_HUMIDITY not in state.attributes
    assert ATTR_WEATHER_DEW_POINT not in state.attributes
    assert ATTR_WEATHER_WIND_SPEED not in state.attributes
    assert ATTR_WEATHER_WIND_GUST_SPEED not in state.attributes
    assert ATTR_WEATHER_WIND_BEARING not in state.attributes
    assert ATTR_WEATHER_PRESSURE not in state.attributes


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_weather_entity_station_failure_isolation_and_qff_fallback(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test station failure keeps weather available and QFF fallback works."""
    await setup_integration(hass, mock_config_entry)

    station_coord = mock_config_entry.runtime_data.station_coordinator
    assert station_coord is not None

    # First verify pressure falls back from pressure_sea (QNH) to pressure_standard (QFF)
    station_no_qnh = replace(load_station_information("KLO"), pressure_sea=None)
    mock_meteoswiss_client.get_station_information.return_value = station_no_qnh
    await station_coord.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get("weather.zurich")
    assert state is not None
    assert state.attributes[ATTR_WEATHER_PRESSURE] == 1023.2

    # Now fail the station coordinator: weather must stay available with enriched attrs cleared
    mock_meteoswiss_client.get_station_information.side_effect = (
        MeteoSwissConnectionError("station timeout")
    )
    await station_coord.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get("weather.zurich")
    assert state is not None
    assert state.state == "clear-night"
    assert state.attributes[ATTR_WEATHER_TEMPERATURE] == 9.2
    assert ATTR_WEATHER_HUMIDITY not in state.attributes
    assert ATTR_WEATHER_PRESSURE not in state.attributes


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_weather_entity_unknown_condition_returns_none(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry_minimal: MockConfigEntry,
) -> None:
    """Test Condition.UNKNOWN maps to None (HA STATE_UNKNOWN) instead of 'unknown'."""
    weather = load_weather()
    weather_unknown = replace(
        weather,
        current_weather=replace(
            weather.current_weather, icon=Icon.UNKNOWN, icon_v2=None
        ),
    )
    mock_meteoswiss_client.get_weather.return_value = weather_unknown

    await setup_integration(hass, mock_config_entry_minimal)

    state = hass.states.get("weather.meteoswiss_8001")
    assert state is not None
    assert state.state == STATE_UNKNOWN


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_weather_get_forecasts_daily_and_hourly_snapshots(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test weather.get_forecasts returns daily and hourly forecasts matching snapshots."""
    await setup_integration(hass, mock_config_entry)

    daily = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": "weather.zurich", "type": "daily"},
        blocking=True,
        return_response=True,
    )
    assert daily == snapshot(name="daily_forecast")

    hourly = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": "weather.zurich", "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    assert hourly == snapshot(name="hourly_forecast")
    hourly_entries = hourly["weather.zurich"]["forecast"]
    assert all(
        entry["datetime"] >= "2026-12-28T17:00:00+00:00" for entry in hourly_entries
    )


@pytest.mark.freeze_time("2026-12-29T10:00:00+00:00")
async def test_weather_daily_forecast_filters_past_days(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry_minimal: MockConfigEntry,
) -> None:
    """Test daily forecasts exclude days strictly before today."""
    await setup_integration(hass, mock_config_entry_minimal)

    daily = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": "weather.meteoswiss_8001", "type": "daily"},
        blocking=True,
        return_response=True,
    )
    assert daily is not None
    daily_entries = daily["weather.meteoswiss_8001"]["forecast"]
    assert daily_entries
    assert all(entry["datetime"] >= "2026-12-29" for entry in daily_entries)
    assert not any(
        entry["datetime"].startswith("2026-12-28") for entry in daily_entries
    )
