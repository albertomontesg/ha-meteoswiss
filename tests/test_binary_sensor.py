"""Tests for the MeteoSwiss binary sensor platform."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from homeassistant.const import STATE_OFF, STATE_ON, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import load_weather, setup_integration


@pytest.fixture(autouse=True)
def _override_platforms() -> Generator[None]:
    """Load only the binary_sensor platform for binary sensor tests."""
    with patch("custom_components.meteoswiss.PLATFORMS", [Platform.BINARY_SENSOR]):
        yield


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_binary_sensor_warnings_active_snapshot(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test warning binary sensor when warnings are active."""
    await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)

    state = hass.states.get("binary_sensor.zurich_weather_warning")
    assert state is not None
    assert state.state == STATE_ON
    assert state.attributes["active_warnings_count"] == 2
    assert state.attributes["highest_level"] == "level_3"


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_binary_sensor_no_warnings_snapshot(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test warning binary sensor when no warnings are active."""
    mock_meteoswiss_client.get_weather.return_value = load_weather(
        "plz_detail_no_warnings.json"
    )
    await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)

    state = hass.states.get("binary_sensor.zurich_weather_warning")
    assert state is not None
    assert state.state == STATE_OFF
    assert state.attributes["active_warnings_count"] == 0
    assert state.attributes["highest_level"] == "none"


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_binary_sensor_avalanche_link_only_warning_snapshot(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test warning binary sensor for link-only avalanche warning."""
    mock_meteoswiss_client.get_weather.return_value = load_weather(
        "plz_detail_avalanche_link_only.json"
    )
    await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)

    state = hass.states.get("binary_sensor.zurich_weather_warning")
    assert state is not None
    assert state.state == STATE_ON
    assert state.attributes["active_warnings_count"] == 1
    assert state.attributes["highest_level"] == "level_2"
