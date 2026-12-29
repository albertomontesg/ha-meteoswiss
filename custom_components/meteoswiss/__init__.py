"""The MeteoSwiss integration."""

from __future__ import annotations

import asyncio
from typing import Any

from meteoswiss_async import Language, MeteoSwissClient

from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_LANGUAGE,
    CONF_NAME,
    CONF_POLLEN_STATION_CODE,
    CONF_POLLEN_STATION_NAME,
    CONF_POSTAL_CODE,
    CONF_STATION_CODE,
    CONF_STATION_NAME,
    CONF_WEBCAM_STATION_ID,
    CONF_WEBCAM_STATION_NAME,
    DOMAIN,
    MANUFACTURER,
    METEOSWISS_URL,
    PLATFORMS,
    USER_AGENT,
)
from .coordinator import (
    MeteoSwissConfigEntry,
    MeteoSwissOptionalResourceCoordinator,
    MeteoSwissPollenCoordinator,
    MeteoSwissRuntimeData,
    MeteoSwissStationCoordinator,
    MeteoSwissWeatherCoordinator,
    MeteoSwissWebcamCoordinator,
)
from .entity import (
    location_device_identifier,
    pollen_device_identifier,
    station_device_identifier,
    webcam_device_identifier,
)
from .services import async_setup_services

__all__ = [
    "CONFIG_SCHEMA",
    "MeteoSwissConfigEntry",
    "MeteoSwissRuntimeData",
    "async_remove_config_entry_device",
    "async_setup",
    "async_setup_entry",
    "async_unload_entry",
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


def _async_cleanup_stale_devices(
    hass: HomeAssistant,
    entry: MeteoSwissConfigEntry,
    active_identifiers: frozenset[tuple[str, str]],
) -> None:
    """Remove devices linked to this config entry that are no longer configured."""
    device_registry = dr.async_get(hass)
    for device_entry in dr.async_entries_for_config_entry(
        device_registry, entry.entry_id
    ):
        if not (device_entry.identifiers & active_identifiers):
            device_registry.async_update_device(
                device_id=device_entry.id,
                remove_config_entry_id=entry.entry_id,
            )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the MeteoSwiss integration domain and register services."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MeteoSwissConfigEntry) -> bool:
    """Set up MeteoSwiss from a config entry."""
    postal_code: str = entry.data[CONF_POSTAL_CODE]
    language = Language(entry.data.get(CONF_LANGUAGE, Language.EN.value))

    client = MeteoSwissClient(
        session=async_get_clientsession(hass),
        language=language,
        user_agent=USER_AGENT,
    )

    weather_coordinator = MeteoSwissWeatherCoordinator(hass, entry, client, postal_code)

    active_identifiers: set[tuple[str, str]] = {location_device_identifier(postal_code)}
    optional_coordinators: list[MeteoSwissOptionalResourceCoordinator[Any]] = []

    station_coordinator: MeteoSwissStationCoordinator | None = None
    if station_code := entry.data.get(CONF_STATION_CODE):
        station_name: str = entry.data.get(CONF_STATION_NAME) or station_code
        station_coordinator = MeteoSwissStationCoordinator(
            hass, entry, client, station_code, station_name
        )
        optional_coordinators.append(station_coordinator)
        active_identifiers.add(station_device_identifier(postal_code, station_code))

    pollen_coordinator: MeteoSwissPollenCoordinator | None = None
    if pollen_code := entry.data.get(CONF_POLLEN_STATION_CODE):
        pollen_name: str = entry.data.get(CONF_POLLEN_STATION_NAME) or pollen_code
        pollen_coordinator = MeteoSwissPollenCoordinator(
            hass, entry, client, pollen_code, pollen_name
        )
        optional_coordinators.append(pollen_coordinator)
        active_identifiers.add(pollen_device_identifier(postal_code, pollen_code))

    webcam_coordinator: MeteoSwissWebcamCoordinator | None = None
    if webcam_id := entry.data.get(CONF_WEBCAM_STATION_ID):
        webcam_name: str = entry.data.get(CONF_WEBCAM_STATION_NAME) or webcam_id
        webcam_coordinator = MeteoSwissWebcamCoordinator(
            hass, entry, client, webcam_id, webcam_name
        )
        optional_coordinators.append(webcam_coordinator)
        active_identifiers.add(webcam_device_identifier(postal_code, webcam_id))

    # Run core weather first-refresh (strict: raises ConfigEntryNotReady on failure)
    # concurrently with optional resource refreshes (non-blocking: degrade gracefully).
    await asyncio.gather(
        weather_coordinator.async_config_entry_first_refresh(),
        *(coordinator.async_refresh() for coordinator in optional_coordinators),
    )

    device_registry = dr.async_get(hass)
    location_device = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={location_device_identifier(postal_code)},
        entry_type=dr.DeviceEntryType.SERVICE,
        manufacturer=MANUFACTURER,
        name=entry.data.get(CONF_NAME) or entry.title,
        model=f"PLZ {postal_code[:4]}",
        configuration_url=METEOSWISS_URL,
    )

    frozen_identifiers = frozenset(active_identifiers)
    entry.runtime_data = MeteoSwissRuntimeData(
        client=client,
        weather_coordinator=weather_coordinator,
        station_coordinator=station_coordinator,
        pollen_coordinator=pollen_coordinator,
        webcam_coordinator=webcam_coordinator,
        active_device_identifiers=frozen_identifiers,
        location_device_id=location_device.id,
    )

    _async_cleanup_stale_devices(hass, entry, frozen_identifiers)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MeteoSwissConfigEntry) -> bool:
    """Unload a MeteoSwiss config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        runtime_data = entry.runtime_data
        for coordinator in (
            runtime_data.station_coordinator,
            runtime_data.pollen_coordinator,
            runtime_data.webcam_coordinator,
        ):
            if coordinator is not None:
                coordinator.clear_issues()
    return unload_ok


async def async_remove_config_entry_device(
    hass: HomeAssistant,
    config_entry: MeteoSwissConfigEntry,
    device_entry: dr.DeviceEntry,
) -> bool:
    """Allow removing a device only when it is no longer active for this entry."""
    return not bool(
        device_entry.identifiers & config_entry.runtime_data.active_device_identifiers
    )
