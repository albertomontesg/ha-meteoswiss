"""Binary sensor platform for the MeteoSwiss integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_POSTAL_CODE, warning_level_to_state
from .coordinator import MeteoSwissConfigEntry, MeteoSwissWeatherCoordinator
from .entity import MeteoSwissEntity, build_location_device_info

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MeteoSwissConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up MeteoSwiss binary sensor entities from a config entry."""
    async_add_entities(
        [
            MeteoSwissWarningBinarySensor(
                entry,
                entry.runtime_data.weather_coordinator,
            )
        ]
    )


class MeteoSwissWarningBinarySensor(
    MeteoSwissEntity[MeteoSwissWeatherCoordinator],
    BinarySensorEntity,
):
    """Binary sensor indicating whether any MeteoSwiss natural-hazard warning is active."""

    _attr_translation_key = "weather_warning"
    _attr_device_class = BinarySensorDeviceClass.SAFETY

    def __init__(
        self,
        entry: MeteoSwissConfigEntry,
        coordinator: MeteoSwissWeatherCoordinator,
    ) -> None:
        """Initialize the weather warning binary sensor."""
        postal_code: str = entry.data[CONF_POSTAL_CODE]
        super().__init__(
            coordinator,
            unique_id=f"{postal_code}_weather_warning",
            device_info=build_location_device_info(entry),
        )

    @property
    def is_on(self) -> bool:
        """Return True when one or more MeteoSwiss warnings are active."""
        return bool(self.coordinator.data.warnings)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return concise warning count and highest severity level."""
        warnings = self.coordinator.data.warnings
        highest_level = max((warning.warn_level for warning in warnings), default=0)
        return {
            "active_warnings_count": len(warnings),
            "highest_level": warning_level_to_state(highest_level),
        }
