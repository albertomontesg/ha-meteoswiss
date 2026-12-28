"""Tests for MeteoSwiss diagnostics."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import replace
import hashlib
from unittest.mock import AsyncMock, patch

from freezegun.api import FrozenDateTimeFactory
from meteoswiss_async import PollenData
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from syrupy.assertion import SnapshotAssertion

from custom_components.meteoswiss.const import (
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_POSTAL_CODE,
)
from custom_components.meteoswiss.diagnostics import async_get_config_entry_diagnostics
from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant

from . import load_webcam_previews, setup_integration


@pytest.fixture(autouse=True)
def _override_platforms() -> Generator[None]:
    """Skip entity platform forwarding in isolated diagnostics tests."""
    with patch("custom_components.meteoswiss.PLATFORMS", []):
        yield


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_diagnostics_full_entry_redaction_and_snapshot(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test diagnostics redacts PII, excludes raw webcam base64, and matches snapshot."""
    await setup_integration(hass, mock_config_entry)

    diag = await async_get_config_entry_diagnostics(hass, mock_config_entry)

    # PII redaction checks
    assert diag["entry"]["data"][CONF_POSTAL_CODE] == REDACTED
    assert diag["entry"]["data"][CONF_LATITUDE] == REDACTED
    assert diag["entry"]["data"][CONF_LONGITUDE] == REDACTED

    # Raw base64 webcam bytes must not appear; length + sha256 must be present
    raw_webcam = load_webcam_previews().stations[0]
    raw_bytes = raw_webcam.preview_image_bytes
    expected_sha = hashlib.sha256(raw_bytes).hexdigest()
    assert raw_webcam.preview_base64 not in str(diag)
    assert diag["webcam"]["data"]["preview_byte_length"] == len(raw_bytes)
    assert diag["webcam"]["data"]["preview_sha256"] == expected_sha
    assert "lat" not in diag["webcam"]["data"]
    assert "lon" not in diag["webcam"]["data"]

    assert diag == snapshot


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_diagnostics_minimal_entry(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry_minimal: MockConfigEntry,
) -> None:
    """Test diagnostics for a minimal PLZ-only config entry."""
    await setup_integration(hass, mock_config_entry_minimal)

    diag = await async_get_config_entry_diagnostics(hass, mock_config_entry_minimal)

    assert diag["entry"]["data"][CONF_POSTAL_CODE] == REDACTED
    assert diag["weather"]["last_update_success"] is True
    assert diag["station"] is None
    assert diag["pollen"] is None
    assert diag["webcam"] is None


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_diagnostics_empty_and_none_coordinator_data(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test diagnostics gracefully serializes None coordinator data and empty pollen."""
    await setup_integration(hass, mock_config_entry)

    runtime_data = mock_config_entry.runtime_data
    runtime_data.weather_coordinator.data = None  # type: ignore[assignment]
    runtime_data.weather_coordinator.last_update_success_time = None
    assert runtime_data.station_coordinator is not None
    runtime_data.station_coordinator.data = None  # type: ignore[assignment]
    assert runtime_data.pollen_coordinator is not None
    runtime_data.pollen_coordinator.data = None  # type: ignore[assignment]
    assert runtime_data.webcam_coordinator is not None
    runtime_data.webcam_coordinator.data = None  # type: ignore[assignment]

    diag = await async_get_config_entry_diagnostics(hass, mock_config_entry)
    assert diag["weather"]["data"] is None
    assert diag["weather"]["last_update_success_time"] is None
    assert diag["station"]["data"] is None
    assert diag["pollen"]["data"] is None
    assert diag["webcam"]["data"] is None

    # Also cover empty pollen measurements (latest is None) and None icon/wind_direction
    runtime_data.pollen_coordinator.data = PollenData(
        station_code="PZH", measurements=[]
    )
    weather = mock_meteoswiss_client.get_weather.return_value
    runtime_data.weather_coordinator.data = replace(
        weather,
        current_weather=replace(weather.current_weather, icon=None),
    )
    station = mock_meteoswiss_client.get_station_information.return_value
    runtime_data.station_coordinator.data = replace(station, wind_direction=None)

    diag_partial = await async_get_config_entry_diagnostics(hass, mock_config_entry)
    assert diag_partial["pollen"]["data"]["latest"] is None
    assert diag_partial["weather"]["data"]["current_weather"]["icon"] is None
    assert diag_partial["station"]["data"]["wind_cardinal_direction"] is None
