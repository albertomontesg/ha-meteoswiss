"""Config flow and reconfigure flow for the MeteoSwiss integration."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
import logging
from typing import Any

from meteoswiss_async import (
    Language,
    MeteoSwissApiError,
    MeteoSwissClient,
    MeteoSwissConnectionError,
    MeteoSwissError,
    MeteoSwissInvalidResponseError,
    MeteoSwissNotFoundError,
    PollenStation,
    Station,
    StationType,
    WebcamPreview,
    haversine_distance_km,
    normalize_postal_code,
)
import probatio

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_LANGUAGE,
    CONF_LATITUDE,
    CONF_LONGITUDE,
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
    CONF_STATION_MEASUREMENTS,
    CONF_STATION_NAME,
    CONF_STATION_WIGOS_ID,
    CONF_WEBCAM_STATION_ID,
    CONF_WEBCAM_STATION_NAME,
    DOMAIN,
    OPTION_NONE,
    SUPPORTED_LANGUAGES,
    SWISS_LATITUDE_MAX,
    SWISS_LATITUDE_MIN,
    SWISS_LONGITUDE_MAX,
    SWISS_LONGITUDE_MIN,
    USER_AGENT,
    ha_language_to_meteoswiss,
)

_LOGGER = logging.getLogger(__name__)


def _is_in_switzerland(latitude: float, longitude: float) -> bool:
    """Return True if coordinates fall within the approximate Swiss bounding box."""
    return (
        SWISS_LATITUDE_MIN <= latitude <= SWISS_LATITUDE_MAX
        and SWISS_LONGITUDE_MIN <= longitude <= SWISS_LONGITUDE_MAX
    )


def _build_location_schema(
    *,
    default_language: str,
    default_latitude: float,
    default_longitude: float,
) -> probatio.Schema:
    """Build the Step 1 (location) schema."""
    return probatio.Schema(
        {
            probatio.Required(CONF_POSTAL_CODE): TextSelector(),
            probatio.Optional(CONF_NAME, default=""): TextSelector(),
            probatio.Required(CONF_LANGUAGE, default=default_language): SelectSelector(
                SelectSelectorConfig(
                    options=list(SUPPORTED_LANGUAGES),
                    mode=SelectSelectorMode.DROPDOWN,
                    translation_key="language",
                )
            ),
            probatio.Required(CONF_LATITUDE, default=default_latitude): NumberSelector(
                NumberSelectorConfig(
                    min=-90.0,
                    max=90.0,
                    step="any",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            probatio.Required(
                CONF_LONGITUDE, default=default_longitude
            ): NumberSelector(
                NumberSelectorConfig(
                    min=-180.0,
                    max=180.0,
                    step="any",
                    mode=NumberSelectorMode.BOX,
                )
            ),
        }
    )


def _format_station_options(
    stations: list[Station],
    latitude: float,
    longitude: float,
) -> tuple[list[SelectOptionDict], str]:
    """Sort weather stations by distance and build selector options and default."""
    ranked = sorted(
        (
            (haversine_distance_km(latitude, longitude, st.latitude, st.longitude), st)
            for st in stations
        ),
        key=lambda item: item[0],
    )
    options: list[SelectOptionDict] = [
        SelectOptionDict(value=OPTION_NONE, label="Disabled")
    ]
    default_code = OPTION_NONE
    for distance, station in ranked:
        options.append(
            SelectOptionDict(
                value=station.code,
                label=(
                    f"{station.name} ({station.code}, {station.station_height} m) "
                    f"— {distance:.1f} km"
                ),
            )
        )
        if (
            default_code == OPTION_NONE
            and station.station_type == StationType.WEATHER_STATION
        ):
            default_code = station.code

    if default_code == OPTION_NONE and ranked:
        default_code = ranked[0][1].code

    return options, default_code


def _format_pollen_options(
    pollen_stations: list[PollenStation],
    latitude: float,
    longitude: float,
) -> tuple[list[SelectOptionDict], str]:
    """Sort pollen stations by distance and build selector options and default."""
    ranked = sorted(
        (
            (haversine_distance_km(latitude, longitude, st.latitude, st.longitude), st)
            for st in pollen_stations
        ),
        key=lambda item: item[0],
    )
    options: list[SelectOptionDict] = [
        SelectOptionDict(value=OPTION_NONE, label="Disabled")
    ]
    for distance, station in ranked:
        options.append(
            SelectOptionDict(
                value=station.code,
                label=f"{station.name} ({station.code}) — {distance:.1f} km",
            )
        )
    default_code = ranked[0][1].code if ranked else OPTION_NONE
    return options, default_code


def _format_webcam_options(
    webcams: list[WebcamPreview],
    latitude: float,
    longitude: float,
) -> tuple[list[SelectOptionDict], str]:
    """Sort webcams by distance and build selector options and default."""
    ranked = sorted(
        (
            (haversine_distance_km(latitude, longitude, cam.lat, cam.lon), cam)
            for cam in webcams
        ),
        key=lambda item: item[0],
    )
    options: list[SelectOptionDict] = [
        SelectOptionDict(value=OPTION_NONE, label="Disabled")
    ]
    for distance, webcam in ranked:
        options.append(
            SelectOptionDict(
                value=webcam.station_id,
                label=(
                    f"{webcam.station_name} ({webcam.station_id}) — {distance:.1f} km"
                ),
            )
        )
    default_id = ranked[0][1].station_id if ranked else OPTION_NONE
    return options, default_id


class MeteoSwissConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for MeteoSwiss."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize flow state carried across steps."""
        self._postal_code: str = ""
        self._name: str = ""
        self._language: str = Language.EN.value
        self._latitude: float = 0.0
        self._longitude: float = 0.0
        self._stations: list[Station] = []
        self._pollen_stations: list[PollenStation] = []
        self._webcams: list[WebcamPreview] = []

    def _create_client(self, language: str) -> MeteoSwissClient:
        """Build a MeteoSwissClient using Home Assistant's shared websession."""
        return MeteoSwissClient(
            session=async_get_clientsession(self.hass),
            language=Language(language),
            user_agent=USER_AGENT,
        )

    async def _async_validate_location_and_load_catalogs(
        self,
        postal_code: str,
        language: str,
    ) -> dict[str, str]:
        """Validate PLZ weather access and load station, pollen, and webcam catalogs."""
        client = self._create_client(language)
        try:
            await client.get_weather(postal_code=postal_code)
        except MeteoSwissNotFoundError:
            return {CONF_POSTAL_CODE: "invalid_postal_code"}
        except (
            MeteoSwissConnectionError,
            MeteoSwissApiError,
            MeteoSwissInvalidResponseError,
        ):
            return {"base": "cannot_connect"}
        except Exception:
            _LOGGER.exception("Unexpected error validating MeteoSwiss postal code")
            return {"base": "unknown"}

        stations_res, pollen_res, webcams_res = await asyncio.gather(
            client.get_stations(),
            client.get_pollen_stations(),
            client.get_webcam_previews(),
            return_exceptions=True,
        )

        self._stations = [] if isinstance(stations_res, BaseException) else stations_res
        self._pollen_stations = (
            [] if isinstance(pollen_res, BaseException) else pollen_res
        )
        self._webcams = (
            [] if isinstance(webcams_res, BaseException) else webcams_res.stations
        )
        return {}

    async def _async_validate_station_code(
        self,
        client: MeteoSwissClient,
        station_code: str,
    ) -> dict[str, str]:
        """Validate the selected weather station."""
        if station_code == OPTION_NONE:
            return {}
        try:
            await client.get_station_information(station_code=station_code)
        except MeteoSwissNotFoundError:
            return {CONF_STATION_CODE: "station_not_found"}
        except MeteoSwissError:
            return {"base": "cannot_connect"}
        except Exception:
            _LOGGER.exception("Unexpected error validating weather station")
            return {"base": "unknown"}
        return {}

    async def _async_validate_pollen_code(
        self,
        client: MeteoSwissClient,
        pollen_code: str,
    ) -> dict[str, str]:
        """Validate the selected pollen station."""
        if pollen_code == OPTION_NONE:
            return {}
        try:
            await client.get_pollen_data(station_code=pollen_code)
        except MeteoSwissNotFoundError:
            return {CONF_POLLEN_STATION_CODE: "pollen_station_not_found"}
        except MeteoSwissError:
            return {"base": "cannot_connect"}
        except Exception:
            _LOGGER.exception("Unexpected error validating pollen station")
            return {"base": "unknown"}
        return {}

    async def _async_validate_webcam_id(
        self,
        client: MeteoSwissClient,
        webcam_id: str,
    ) -> dict[str, str]:
        """Validate the selected webcam."""
        if webcam_id == OPTION_NONE:
            return {}
        try:
            previews = await client.get_webcam_previews()
        except MeteoSwissError:
            return {"base": "cannot_connect"}
        except Exception:
            _LOGGER.exception("Unexpected error validating webcam")
            return {"base": "unknown"}
        if not any(cam.station_id == webcam_id for cam in previews.stations):
            return {CONF_WEBCAM_STATION_ID: "webcam_not_found"}
        return {}

    async def _async_validate_stations(
        self,
        user_input: Mapping[str, Any],
    ) -> dict[str, str]:
        """Validate selected optional weather station, pollen station, and webcam."""
        client = self._create_client(self._language)
        if errors := await self._async_validate_station_code(
            client, user_input[CONF_STATION_CODE]
        ):
            return errors
        if errors := await self._async_validate_pollen_code(
            client, user_input[CONF_POLLEN_STATION_CODE]
        ):
            return errors
        return await self._async_validate_webcam_id(
            client, user_input[CONF_WEBCAM_STATION_ID]
        )

    def _build_stations_schema(
        self,
        *,
        suggested: Mapping[str, Any] | None = None,
    ) -> probatio.Schema:
        """Build the Step 2 (stations/webcam) schema with distance-ranked options."""
        station_options, default_station = _format_station_options(
            self._stations, self._latitude, self._longitude
        )
        pollen_options, default_pollen = _format_pollen_options(
            self._pollen_stations, self._latitude, self._longitude
        )
        webcam_options, default_webcam = _format_webcam_options(
            self._webcams, self._latitude, self._longitude
        )

        schema = probatio.Schema(
            {
                probatio.Required(
                    CONF_STATION_CODE, default=default_station
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=station_options,
                        mode=SelectSelectorMode.DROPDOWN,
                        translation_key="optional_station",
                    )
                ),
                probatio.Required(
                    CONF_POLLEN_STATION_CODE, default=default_pollen
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=pollen_options,
                        mode=SelectSelectorMode.DROPDOWN,
                        translation_key="optional_station",
                    )
                ),
                probatio.Required(
                    CONF_WEBCAM_STATION_ID, default=default_webcam
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=webcam_options,
                        mode=SelectSelectorMode.DROPDOWN,
                        translation_key="optional_station",
                    )
                ),
            }
        )
        if suggested is not None:
            valid_stations = {opt["value"] for opt in station_options}
            valid_pollen = {opt["value"] for opt in pollen_options}
            valid_webcams = {opt["value"] for opt in webcam_options}
            cur_station = suggested.get(CONF_STATION_CODE) or OPTION_NONE
            cur_pollen = suggested.get(CONF_POLLEN_STATION_CODE) or OPTION_NONE
            cur_webcam = suggested.get(CONF_WEBCAM_STATION_ID) or OPTION_NONE
            sanitized = {
                CONF_STATION_CODE: (
                    cur_station if cur_station in valid_stations else OPTION_NONE
                ),
                CONF_POLLEN_STATION_CODE: (
                    cur_pollen if cur_pollen in valid_pollen else OPTION_NONE
                ),
                CONF_WEBCAM_STATION_ID: (
                    cur_webcam if cur_webcam in valid_webcams else OPTION_NONE
                ),
            }
            return self.add_suggested_values_to_schema(schema, sanitized)
        return schema

    def _build_entry_data(self, user_input: Mapping[str, Any]) -> dict[str, Any]:
        """Build the final config entry data dictionary from both flow steps."""
        data: dict[str, Any] = {
            CONF_POSTAL_CODE: self._postal_code,
            CONF_NAME: self._name,
            CONF_LANGUAGE: self._language,
            CONF_LATITUDE: self._latitude,
            CONF_LONGITUDE: self._longitude,
        }

        station_code: str = user_input[CONF_STATION_CODE]
        if station_code != OPTION_NONE:
            data[CONF_STATION_CODE] = station_code
            station = next(
                (st for st in self._stations if st.code == station_code), None
            )
            if station is not None:
                data[CONF_STATION_NAME] = station.name
                data[CONF_STATION_MEASUREMENTS] = [
                    measurement.value for measurement in station.measurements
                ]
                data[CONF_STATION_CANTON] = station.canton
                data[CONF_STATION_HEIGHT] = station.station_height
                data[CONF_STATION_WIGOS_ID] = station.wigos_id
                data[CONF_STATION_LINK] = station.link

        pollen_code: str = user_input[CONF_POLLEN_STATION_CODE]
        if pollen_code != OPTION_NONE:
            data[CONF_POLLEN_STATION_CODE] = pollen_code
            pollen_station = next(
                (st for st in self._pollen_stations if st.code == pollen_code), None
            )
            if pollen_station is not None:
                data[CONF_POLLEN_STATION_NAME] = pollen_station.name
                data[CONF_POLLEN_STATION_CANTON] = pollen_station.canton
                data[CONF_POLLEN_STATION_HEIGHT] = pollen_station.station_height
                data[CONF_POLLEN_STATION_WIGOS_ID] = pollen_station.wigos_id
                data[CONF_POLLEN_STATION_LINK] = pollen_station.link

        webcam_id: str = user_input[CONF_WEBCAM_STATION_ID]
        if webcam_id != OPTION_NONE:
            data[CONF_WEBCAM_STATION_ID] = webcam_id
            webcam = next(
                (cam for cam in self._webcams if cam.station_id == webcam_id), None
            )
            if webcam is not None:
                data[CONF_WEBCAM_STATION_NAME] = webcam.station_name

        return data

    def _store_location_input(
        self,
        normalized_plz: str,
        user_input: Mapping[str, Any],
    ) -> None:
        """Persist validated Step 1 location details on the flow instance."""
        raw_name = str(user_input.get(CONF_NAME, "")).strip()
        self._postal_code = normalized_plz
        self._name = raw_name or f"MeteoSwiss {normalized_plz[:4]}"
        self._language = str(user_input[CONF_LANGUAGE])
        self._latitude = float(user_input[CONF_LATITUDE])
        self._longitude = float(user_input[CONF_LONGITUDE])

    async def _async_resolve_default_postal_code(
        self,
        language: str,
        latitude: float,
        longitude: float,
    ) -> str | None:
        """Resolve a default 4-digit Swiss postal code from home coordinates."""
        if not _is_in_switzerland(latitude, longitude):
            return None
        client = self._create_client(language)
        try:
            location = await client.resolve_postal_code(
                latitude=latitude,
                longitude=longitude,
            )
        except MeteoSwissError as err:
            _LOGGER.debug(
                "Could not resolve default postal code for (%s, %s): %s",
                latitude,
                longitude,
                err,
            )
            return None
        if location.plz.endswith("00"):
            return location.postal_code
        return location.plz

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle Step 1: postal code, name, language, and coordinates."""
        errors: dict[str, str] = {}
        default_language = ha_language_to_meteoswiss(self.hass.config.language).value
        default_latitude = self.hass.config.latitude
        default_longitude = self.hass.config.longitude
        schema = _build_location_schema(
            default_language=default_language,
            default_latitude=default_latitude,
            default_longitude=default_longitude,
        )

        if user_input is not None:
            try:
                normalized_plz = normalize_postal_code(user_input[CONF_POSTAL_CODE])
            except ValueError:
                errors[CONF_POSTAL_CODE] = "invalid_postal_code"
            else:
                await self.async_set_unique_id(normalized_plz)
                self._abort_if_unique_id_configured()
                errors = await self._async_validate_location_and_load_catalogs(
                    normalized_plz,
                    str(user_input[CONF_LANGUAGE]),
                )
                if not errors:
                    self._store_location_input(normalized_plz, user_input)
                    return await self.async_step_stations()

            schema = self.add_suggested_values_to_schema(schema, user_input)
        elif (
            suggested_plz := await self._async_resolve_default_postal_code(
                default_language,
                default_latitude,
                default_longitude,
            )
        ) is not None:
            schema = self.add_suggested_values_to_schema(
                schema, {CONF_POSTAL_CODE: suggested_plz}
            )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_stations(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle Step 2: optional weather station, pollen station, and webcam."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._async_validate_stations(user_input)
            if not errors:
                entry_data = self._build_entry_data(user_input)
                return self.async_create_entry(
                    title=entry_data[CONF_NAME],
                    data=entry_data,
                )

        return self.async_show_form(
            step_id="stations",
            data_schema=self._build_stations_schema(suggested=user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle Reconfigure Step 1: update location name, language, or coordinates."""
        reconfigure_entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        schema = _build_location_schema(
            default_language=ha_language_to_meteoswiss(self.hass.config.language).value,
            default_latitude=self.hass.config.latitude,
            default_longitude=self.hass.config.longitude,
        )

        if user_input is not None:
            try:
                normalized_plz = normalize_postal_code(user_input[CONF_POSTAL_CODE])
            except ValueError:
                errors[CONF_POSTAL_CODE] = "invalid_postal_code"
            else:
                await self.async_set_unique_id(normalized_plz)
                self._abort_if_unique_id_mismatch(reason="wrong_location")
                errors = await self._async_validate_location_and_load_catalogs(
                    normalized_plz,
                    str(user_input[CONF_LANGUAGE]),
                )
                if not errors:
                    self._store_location_input(normalized_plz, user_input)
                    return await self.async_step_reconfigure_stations()

            schema = self.add_suggested_values_to_schema(schema, user_input)
        else:
            suggested = dict(reconfigure_entry.data)
            stored_plz = str(suggested.get(CONF_POSTAL_CODE, ""))
            if len(stored_plz) == 6 and stored_plz.endswith("00"):
                suggested[CONF_POSTAL_CODE] = stored_plz[:4]
            schema = self.add_suggested_values_to_schema(schema, suggested)

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_reconfigure_stations(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle Reconfigure Step 2: update optional weather station, pollen, webcam."""
        reconfigure_entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = await self._async_validate_stations(user_input)
            if not errors:
                entry_data = self._build_entry_data(user_input)
                return self.async_update_reload_and_abort(
                    reconfigure_entry,
                    title=entry_data[CONF_NAME],
                    data=entry_data,
                    reason="reconfigure_successful",
                )

        suggested = user_input if user_input is not None else reconfigure_entry.data
        return self.async_show_form(
            step_id="reconfigure_stations",
            data_schema=self._build_stations_schema(suggested=suggested),
            errors=errors,
        )
