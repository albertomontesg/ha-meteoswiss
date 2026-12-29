"""DataUpdateCoordinators and runtime data for the MeteoSwiss integration."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from datetime import timedelta
import logging
from typing import NoReturn

from meteoswiss_async import (
    MeteoSwissApiError,
    MeteoSwissClient,
    MeteoSwissConnectionError,
    MeteoSwissError,
    MeteoSwissInvalidResponseError,
    MeteoSwissNotFoundError,
    MeteoSwissRateLimitError,
    MeteoSwissTimeoutError,
    PollenData,
    StationInformation,
    Weather,
    WebcamPreview,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    TimestampDataUpdateCoordinator,
    UpdateFailed,
)

from .const import (
    DOMAIN,
    ISSUE_POLLEN_STATION_NOT_FOUND,
    ISSUE_STATION_NOT_FOUND,
    ISSUE_WEBCAM_NOT_FOUND,
    POLLEN_SCAN_INTERVAL,
    STATION_SCAN_INTERVAL,
    WEATHER_SCAN_INTERVAL,
    WEBCAM_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type MeteoSwissConfigEntry = ConfigEntry[MeteoSwissRuntimeData]


def _raise_update_failed(err: MeteoSwissError, resource: str) -> NoReturn:
    """Translate a MeteoSwiss client error into a translated UpdateFailed."""
    if isinstance(err, MeteoSwissTimeoutError):
        raise UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="timeout",
            translation_placeholders={"error": str(err)},
        ) from err
    if isinstance(err, MeteoSwissConnectionError):
        raise UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": str(err)},
        ) from err
    if isinstance(err, MeteoSwissNotFoundError):
        raise UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="not_found",
            translation_placeholders={"resource": resource},
        ) from err
    if isinstance(err, MeteoSwissRateLimitError):
        retry_after_label = (
            str(int(err.retry_after)) if err.retry_after is not None else "60"
        )
        raise UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="rate_limited",
            translation_placeholders={"retry_after": retry_after_label},
            retry_after=err.retry_after,
        ) from err
    if isinstance(err, MeteoSwissApiError):
        raise UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="api_error",
            translation_placeholders={
                "status": str(err.status) if err.status is not None else "unknown"
            },
        ) from err
    if isinstance(err, MeteoSwissInvalidResponseError):
        raise UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="invalid_response",
            translation_placeholders={"error": str(err)},
        ) from err
    raise UpdateFailed(
        translation_domain=DOMAIN,
        translation_key="cannot_connect",
        translation_placeholders={"error": str(err)},
    ) from err


class MeteoSwissWeatherCoordinator(TimestampDataUpdateCoordinator[Weather]):
    """Coordinator polling MeteoSwiss postal-code weather, forecasts, and warnings."""

    config_entry: MeteoSwissConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: MeteoSwissConfigEntry,
        client: MeteoSwissClient,
        postal_code: str,
    ) -> None:
        """Initialize the weather coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_weather_{postal_code}",
            update_interval=WEATHER_SCAN_INTERVAL,
        )
        self.client = client
        self.postal_code = postal_code

    async def _async_update_data(self) -> Weather:
        """Fetch weather data for the configured Swiss postal code."""
        try:
            return await self.client.get_weather(postal_code=self.postal_code)
        except MeteoSwissError as err:
            _raise_update_failed(err, self.postal_code)


class MeteoSwissOptionalResourceCoordinator[DataT](DataUpdateCoordinator[DataT]):
    """Base coordinator for optional MeteoSwiss resources with 404 repair issues."""

    config_entry: MeteoSwissConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: MeteoSwissConfigEntry,
        client: MeteoSwissClient,
        *,
        name: str,
        update_interval: timedelta,
        resource_code: str,
        resource_name: str,
        not_found_issue_key: str,
    ) -> None:
        """Initialize the optional resource coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=name,
            update_interval=update_interval,
        )
        self.client = client
        self.resource_code = resource_code
        self.resource_name = resource_name
        self._not_found_issue_key = not_found_issue_key
        self.not_found_issue_id = (
            f"{not_found_issue_key}_{config_entry.entry_id}_{resource_code}"
        )

    @callback
    def clear_issues(self) -> None:
        """Delete any active not-found repair issue for this resource."""
        ir.async_delete_issue(self.hass, DOMAIN, self.not_found_issue_id)

    @callback
    def _create_not_found_issue(self) -> None:
        """Create a repair issue alerting the user that the resource returned 404."""
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self.not_found_issue_id,
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=self._not_found_issue_key,
            translation_placeholders={
                "name": self.resource_name,
                "code": self.resource_code,
            },
        )

    @abstractmethod
    async def _async_fetch_data(self) -> DataT:
        """Fetch the latest payload for this optional MeteoSwiss resource."""

    async def _async_update_data(self) -> DataT:
        """Fetch resource data, managing 404 repair issues and translated errors."""
        try:
            data = await self._async_fetch_data()
        except MeteoSwissNotFoundError as err:
            self._create_not_found_issue()
            _raise_update_failed(err, self.resource_code)
        except MeteoSwissError as err:
            _raise_update_failed(err, self.resource_code)
        self.clear_issues()
        return data


class MeteoSwissStationCoordinator(
    MeteoSwissOptionalResourceCoordinator[StationInformation | None]
):
    """Coordinator polling live 10-minute observations from an automatic station."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: MeteoSwissConfigEntry,
        client: MeteoSwissClient,
        station_code: str,
        station_name: str,
    ) -> None:
        """Initialize the weather station coordinator."""
        super().__init__(
            hass,
            config_entry,
            client,
            name=f"{DOMAIN}_station_{station_code}",
            update_interval=STATION_SCAN_INTERVAL,
            resource_code=station_code,
            resource_name=station_name,
            not_found_issue_key=ISSUE_STATION_NOT_FOUND,
        )
        self.station_code = station_code
        self.station_name = station_name

    async def _async_fetch_data(self) -> StationInformation:
        """Fetch the latest measurement snapshot for the configured station."""
        return await self.client.get_station_information(station_code=self.station_code)


class MeteoSwissPollenCoordinator(
    MeteoSwissOptionalResourceCoordinator[PollenData | None]
):
    """Coordinator polling hourly MeteoSwiss OGD pollen observations."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: MeteoSwissConfigEntry,
        client: MeteoSwissClient,
        station_code: str,
        station_name: str,
    ) -> None:
        """Initialize the pollen station coordinator."""
        super().__init__(
            hass,
            config_entry,
            client,
            name=f"{DOMAIN}_pollen_{station_code}",
            update_interval=POLLEN_SCAN_INTERVAL,
            resource_code=station_code,
            resource_name=station_name,
            not_found_issue_key=ISSUE_POLLEN_STATION_NOT_FOUND,
        )
        self.station_code = station_code
        self.station_name = station_name

    async def _async_fetch_data(self) -> PollenData:
        """Fetch hourly pollen measurements for the configured pollen station."""
        return await self.client.get_pollen_data(station_code=self.station_code)


class MeteoSwissWebcamCoordinator(
    MeteoSwissOptionalResourceCoordinator[WebcamPreview | None]
):
    """Coordinator polling MeteoSwiss webcam preview thumbnails."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: MeteoSwissConfigEntry,
        client: MeteoSwissClient,
        station_id: str,
        station_name: str,
    ) -> None:
        """Initialize the webcam preview coordinator."""
        super().__init__(
            hass,
            config_entry,
            client,
            name=f"{DOMAIN}_webcam_{station_id}",
            update_interval=WEBCAM_SCAN_INTERVAL,
            resource_code=station_id,
            resource_name=station_name,
            not_found_issue_key=ISSUE_WEBCAM_NOT_FOUND,
        )
        self.station_id = station_id
        self.station_name = station_name

    async def _async_fetch_data(self) -> WebcamPreview:
        """Fetch the webcam catalog and return the configured webcam preview."""
        previews = await self.client.get_webcam_previews()
        for preview in previews.stations:
            if preview.station_id == self.station_id:
                return preview
        raise MeteoSwissNotFoundError(
            f"Webcam {self.station_id!r} not found",
            status=404,
        )


@dataclass
class MeteoSwissRuntimeData:
    """Runtime data stored on a loaded MeteoSwiss config entry."""

    client: MeteoSwissClient
    weather_coordinator: MeteoSwissWeatherCoordinator
    station_coordinator: MeteoSwissStationCoordinator | None
    pollen_coordinator: MeteoSwissPollenCoordinator | None
    webcam_coordinator: MeteoSwissWebcamCoordinator | None
    active_device_identifiers: frozenset[tuple[str, str]]
    location_device_id: str
