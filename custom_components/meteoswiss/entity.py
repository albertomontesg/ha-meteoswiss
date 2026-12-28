"""Base entity and DeviceInfo builders for the MeteoSwiss integration."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .const import (
    ATTRIBUTION,
    CONF_NAME,
    CONF_POLLEN_STATION_CANTON,
    CONF_POLLEN_STATION_CODE,
    CONF_POLLEN_STATION_HEIGHT,
    CONF_POLLEN_STATION_LINK,
    CONF_POLLEN_STATION_NAME,
    CONF_POLLEN_STATION_WIGOS_ID,
    CONF_POSTAL_CODE,
    CONF_STATION_CANTON,
    CONF_STATION_CODE,
    CONF_STATION_HEIGHT,
    CONF_STATION_LINK,
    CONF_STATION_NAME,
    CONF_STATION_WIGOS_ID,
    CONF_WEBCAM_STATION_ID,
    CONF_WEBCAM_STATION_NAME,
    DOMAIN,
    MANUFACTURER,
    METEOSWISS_URL,
)
from .coordinator import MeteoSwissConfigEntry


def location_device_identifier(postal_code: str) -> tuple[str, str]:
    """Return the device registry identifier for a MeteoSwiss PLZ location."""
    return (DOMAIN, f"location_{postal_code}")


def station_device_identifier(postal_code: str, station_code: str) -> tuple[str, str]:
    """Return the device registry identifier for a linked weather station."""
    return (DOMAIN, f"station_{postal_code}_{station_code}")


def pollen_device_identifier(postal_code: str, station_code: str) -> tuple[str, str]:
    """Return the device registry identifier for a linked pollen station."""
    return (DOMAIN, f"pollen_{postal_code}_{station_code}")


def webcam_device_identifier(postal_code: str, station_id: str) -> tuple[str, str]:
    """Return the device registry identifier for a linked webcam."""
    return (DOMAIN, f"webcam_{postal_code}_{station_id}")


def build_location_device_info(entry: MeteoSwissConfigEntry) -> DeviceInfo:
    """Build DeviceInfo for the primary MeteoSwiss PLZ location device."""
    postal_code: str = entry.data[CONF_POSTAL_CODE]
    name: str = entry.data.get(CONF_NAME) or entry.title
    return DeviceInfo(
        identifiers={location_device_identifier(postal_code)},
        entry_type=DeviceEntryType.SERVICE,
        manufacturer=MANUFACTURER,
        name=name,
        model=f"PLZ {postal_code[:4]}",
        configuration_url=METEOSWISS_URL,
    )


def build_station_device_info(entry: MeteoSwissConfigEntry) -> DeviceInfo:
    """Build DeviceInfo for the optional MeteoSwiss automatic weather station."""
    postal_code: str = entry.data[CONF_POSTAL_CODE]
    station_code: str = entry.data[CONF_STATION_CODE]
    station_name: str = entry.data.get(CONF_STATION_NAME) or station_code
    canton: str | None = entry.data.get(CONF_STATION_CANTON)
    height: int | float | None = entry.data.get(CONF_STATION_HEIGHT)
    wigos_id: str | None = entry.data.get(CONF_STATION_WIGOS_ID)
    link: str = entry.data.get(CONF_STATION_LINK) or METEOSWISS_URL

    model_parts = ["Weather Station"]
    if canton:
        model_parts.append(canton)
    if height is not None:
        model_parts.append(f"{int(height)} m")

    return DeviceInfo(
        identifiers={station_device_identifier(postal_code, station_code)},
        via_device_id=entry.runtime_data.location_device_id,
        entry_type=DeviceEntryType.SERVICE,
        manufacturer=MANUFACTURER,
        name=f"{station_name} ({station_code})",
        model=" · ".join(model_parts),
        model_id=station_code,
        serial_number=wigos_id,
        configuration_url=link,
    )


def build_pollen_device_info(entry: MeteoSwissConfigEntry) -> DeviceInfo:
    """Build DeviceInfo for the optional MeteoSwiss OGD pollen station."""
    postal_code: str = entry.data[CONF_POSTAL_CODE]
    station_code: str = entry.data[CONF_POLLEN_STATION_CODE]
    station_name: str = entry.data.get(CONF_POLLEN_STATION_NAME) or station_code
    canton: str | None = entry.data.get(CONF_POLLEN_STATION_CANTON)
    height: int | float | None = entry.data.get(CONF_POLLEN_STATION_HEIGHT)
    wigos_id: str | None = entry.data.get(CONF_POLLEN_STATION_WIGOS_ID)
    link: str = entry.data.get(CONF_POLLEN_STATION_LINK) or METEOSWISS_URL

    model_parts = ["Pollen Station"]
    if canton:
        model_parts.append(canton)
    if height is not None:
        model_parts.append(f"{int(height)} m")

    return DeviceInfo(
        identifiers={pollen_device_identifier(postal_code, station_code)},
        via_device_id=entry.runtime_data.location_device_id,
        entry_type=DeviceEntryType.SERVICE,
        manufacturer=MANUFACTURER,
        name=f"{station_name} ({station_code})",
        model=" · ".join(model_parts),
        model_id=station_code,
        serial_number=wigos_id,
        configuration_url=link,
    )


def build_webcam_device_info(entry: MeteoSwissConfigEntry) -> DeviceInfo:
    """Build DeviceInfo for the optional MeteoSwiss webcam device."""
    postal_code: str = entry.data[CONF_POSTAL_CODE]
    station_id: str = entry.data[CONF_WEBCAM_STATION_ID]
    station_name: str = entry.data.get(CONF_WEBCAM_STATION_NAME) or station_id
    return DeviceInfo(
        identifiers={webcam_device_identifier(postal_code, station_id)},
        via_device_id=entry.runtime_data.location_device_id,
        entry_type=DeviceEntryType.SERVICE,
        manufacturer=MANUFACTURER,
        name=f"{station_name} ({station_id})",
        model="Webcam",
        model_id=station_id,
        configuration_url=METEOSWISS_URL,
    )


class MeteoSwissEntity[CoordinatorT: DataUpdateCoordinator[Any]](
    CoordinatorEntity[CoordinatorT]
):
    """Base class for all MeteoSwiss entities."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(
        self,
        coordinator: CoordinatorT,
        context: Any = None,
        *,
        unique_id: str | None = None,
        device_info: DeviceInfo | None = None,
    ) -> None:
        """Initialize a MeteoSwiss entity."""
        super().__init__(coordinator, context)
        if unique_id is not None:
            self._attr_unique_id = unique_id
        if device_info is not None:
            self._attr_device_info = device_info
