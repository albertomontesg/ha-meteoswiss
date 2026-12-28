"""Tests for MeteoSwiss integration setup, unload, reload, and stale device cleanup."""

from __future__ import annotations

from unittest.mock import AsyncMock

from meteoswiss_async import MeteoSwissConnectionError, MeteoSwissNotFoundError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoswiss import async_remove_config_entry_device
from custom_components.meteoswiss.const import (
    CONF_POLLEN_STATION_CODE,
    CONF_STATION_CODE,
    CONF_WEBCAM_STATION_ID,
    DOMAIN,
)
from custom_components.meteoswiss.entity import (
    location_device_identifier,
    pollen_device_identifier,
    station_device_identifier,
    webcam_device_identifier,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, issue_registry as ir

from . import (
    DEFAULT_POLLEN_CODE,
    DEFAULT_POSTAL_CODE,
    DEFAULT_STATION_CODE,
    DEFAULT_WEBCAM_ID,
    setup_integration,
)


async def test_setup_unload_reload_full_entry(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Test setting up, reloading, and unloading a full config entry."""
    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    runtime_data = mock_config_entry.runtime_data
    assert runtime_data.weather_coordinator.last_update_success is True
    assert runtime_data.station_coordinator is not None
    assert runtime_data.pollen_coordinator is not None
    assert runtime_data.webcam_coordinator is not None

    # All 4 devices must be registered
    expected_ids = {
        location_device_identifier(DEFAULT_POSTAL_CODE),
        station_device_identifier(DEFAULT_POSTAL_CODE, DEFAULT_STATION_CODE),
        pollen_device_identifier(DEFAULT_POSTAL_CODE, DEFAULT_POLLEN_CODE),
        webcam_device_identifier(DEFAULT_POSTAL_CODE, DEFAULT_WEBCAM_ID),
    }
    assert runtime_data.active_device_identifiers == expected_ids
    entries = dr.async_entries_for_config_entry(
        device_registry, mock_config_entry.entry_id
    )
    registered_ids = {ident for dev in entries for ident in dev.identifiers}
    assert expected_ids.issubset(registered_ids)

    # Create a repair issue on an optional coordinator and verify unload clears it
    mock_meteoswiss_client.get_station_information.side_effect = (
        MeteoSwissNotFoundError("gone", status=404)
    )
    await runtime_data.station_coordinator.async_refresh()
    issue_id = runtime_data.station_coordinator.not_found_issue_id
    assert issue_registry.async_get_issue(DOMAIN, issue_id) is not None

    # Unload clears the issue and unloads cleanly
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED
    assert issue_registry.async_get_issue(DOMAIN, issue_id) is None

    # Reload succeeds after clearing mock error
    mock_meteoswiss_client.get_station_information.side_effect = None
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.LOADED


async def test_setup_minimal_entry(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry_minimal: MockConfigEntry,
) -> None:
    """Test setting up and unloading a minimal PLZ-only entry."""
    await setup_integration(hass, mock_config_entry_minimal)

    assert mock_config_entry_minimal.state is ConfigEntryState.LOADED
    runtime_data = mock_config_entry_minimal.runtime_data
    assert runtime_data.station_coordinator is None
    assert runtime_data.pollen_coordinator is None
    assert runtime_data.webcam_coordinator is None
    assert runtime_data.active_device_identifiers == {
        location_device_identifier(DEFAULT_POSTAL_CODE)
    }

    assert await hass.config_entries.async_unload(mock_config_entry_minimal.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry_minimal.state is ConfigEntryState.NOT_LOADED


async def test_setup_transient_weather_failure_raises_retry(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test transient weather error during first refresh results in SETUP_RETRY."""
    mock_meteoswiss_client.get_weather.side_effect = MeteoSwissConnectionError(
        "network unreachable"
    )

    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_transient_station_failure_raises_retry(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test transient optional station error during first refresh results in SETUP_RETRY."""
    mock_meteoswiss_client.get_station_information.side_effect = (
        MeteoSwissConnectionError("station unreachable")
    )

    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_stale_device_cleanup_on_reload(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Test stale devices are removed when optional stations are disabled and reloaded."""
    await setup_integration(hass, mock_config_entry)

    # Confirm optional devices exist before reconfigure/reload
    station_ident = station_device_identifier(DEFAULT_POSTAL_CODE, DEFAULT_STATION_CODE)
    pollen_ident = pollen_device_identifier(DEFAULT_POSTAL_CODE, DEFAULT_POLLEN_CODE)
    webcam_ident = webcam_device_identifier(DEFAULT_POSTAL_CODE, DEFAULT_WEBCAM_ID)
    entry_id = mock_config_entry.entry_id
    assert (
        device_registry.async_get_device_by_identifier(station_ident, entry_id)
        is not None
    )
    assert (
        device_registry.async_get_device_by_identifier(pollen_ident, entry_id)
        is not None
    )
    assert (
        device_registry.async_get_device_by_identifier(webcam_ident, entry_id)
        is not None
    )

    # Update config entry to remove optional station, pollen, and webcam
    updated_data = {
        key: val
        for key, val in mock_config_entry.data.items()
        if key
        not in (
            CONF_STATION_CODE,
            CONF_POLLEN_STATION_CODE,
            CONF_WEBCAM_STATION_ID,
        )
    }
    hass.config_entries.async_update_entry(mock_config_entry, data=updated_data)
    await hass.config_entries.async_reload(entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED
    # Location device stays; stale optional devices are gone
    loc_ident = location_device_identifier(DEFAULT_POSTAL_CODE)
    assert (
        device_registry.async_get_device_by_identifier(loc_ident, entry_id) is not None
    )
    assert (
        device_registry.async_get_device_by_identifier(station_ident, entry_id) is None
    )
    assert (
        device_registry.async_get_device_by_identifier(pollen_ident, entry_id) is None
    )
    assert (
        device_registry.async_get_device_by_identifier(webcam_ident, entry_id) is None
    )


async def test_async_remove_config_entry_device_active_vs_stale(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Test active devices cannot be manually removed while stale devices can."""
    await setup_integration(hass, mock_config_entry)
    entry_id = mock_config_entry.entry_id

    loc_device = device_registry.async_get_device_by_identifier(
        location_device_identifier(DEFAULT_POSTAL_CODE), entry_id
    )
    assert loc_device is not None
    assert (
        await async_remove_config_entry_device(hass, mock_config_entry, loc_device)
        is False
    )

    station_device = device_registry.async_get_device_by_identifier(
        station_device_identifier(DEFAULT_POSTAL_CODE, DEFAULT_STATION_CODE), entry_id
    )
    assert station_device is not None
    assert (
        await async_remove_config_entry_device(hass, mock_config_entry, station_device)
        is False
    )

    stale_device = device_registry.async_get_or_create(
        config_entry_id=entry_id,
        identifiers={(DOMAIN, f"station_{DEFAULT_POSTAL_CODE}_OLD")},
        name="Old Station (OLD)",
    )
    assert (
        await async_remove_config_entry_device(hass, mock_config_entry, stale_device)
        is True
    )
