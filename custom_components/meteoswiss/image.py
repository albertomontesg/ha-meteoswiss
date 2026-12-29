"""Image platform for the MeteoSwiss integration."""

from __future__ import annotations

import hashlib

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_POSTAL_CODE
from .coordinator import MeteoSwissConfigEntry, MeteoSwissWebcamCoordinator
from .entity import MeteoSwissEntity, build_webcam_device_info

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MeteoSwissConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the MeteoSwiss webcam preview image entity from a config entry."""
    if (webcam_coordinator := entry.runtime_data.webcam_coordinator) is None:
        return
    async_add_entities(
        [
            MeteoSwissWebcamImageEntity(
                hass,
                entry,
                webcam_coordinator,
            )
        ]
    )


class MeteoSwissWebcamImageEntity(
    MeteoSwissEntity[MeteoSwissWebcamCoordinator],
    ImageEntity,
):
    """Image entity exposing the latest MeteoSwiss webcam preview JPEG."""

    _attr_translation_key = "webcam_preview"
    _attr_content_type = "image/jpeg"

    def __init__(
        self,
        hass: HomeAssistant,
        entry: MeteoSwissConfigEntry,
        coordinator: MeteoSwissWebcamCoordinator,
    ) -> None:
        """Initialize the MeteoSwiss webcam preview image entity."""
        postal_code: str = entry.data[CONF_POSTAL_CODE]
        MeteoSwissEntity.__init__(
            self,
            coordinator,
            unique_id=f"{postal_code}_webcam_{coordinator.station_id}_preview",
            device_info=build_webcam_device_info(entry),
        )
        ImageEntity.__init__(self, hass)
        self._image_digest: str | None = None
        self._image_bytes: bytes | None = None
        self._update_image_from_coordinator()

    @callback
    def _update_image_from_coordinator(self) -> None:
        """Cache preview bytes and update image_last_updated only on digest change."""
        if (preview := self.coordinator.data) is None:
            return
        raw_bytes = preview.preview_image_bytes
        digest = hashlib.sha256(raw_bytes).hexdigest()
        self._image_bytes = raw_bytes
        if digest != self._image_digest:
            self._image_digest = digest
            self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated webcam preview data from the coordinator."""
        self._update_image_from_coordinator()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        """Return the cached JPEG bytes of the webcam preview."""
        return self._image_bytes
