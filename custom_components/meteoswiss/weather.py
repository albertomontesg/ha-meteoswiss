"""Weather platform for the MeteoSwiss integration."""

from __future__ import annotations

from datetime import UTC, datetime, time

from meteoswiss_async import Condition, StationInformation

from homeassistant.components.weather import Forecast, SingleCoordinatorWeatherEntity
from homeassistant.components.weather.const import WeatherEntityFeature
from homeassistant.const import (
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_POSTAL_CODE
from .coordinator import (
    MeteoSwissConfigEntry,
    MeteoSwissStationCoordinator,
    MeteoSwissWeatherCoordinator,
)
from .entity import MeteoSwissEntity, build_location_device_info

PARALLEL_UPDATES = 0


def _condition_value(condition: Condition) -> str | None:
    """Convert a MeteoSwiss Condition enum to an HA weather condition string."""
    if condition == Condition.UNKNOWN:
        return None
    return condition.value


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MeteoSwissConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the MeteoSwiss weather entity from a config entry."""
    runtime_data = entry.runtime_data
    async_add_entities(
        [
            MeteoSwissWeatherEntity(
                entry,
                runtime_data.weather_coordinator,
                runtime_data.station_coordinator,
            )
        ]
    )


class MeteoSwissWeatherEntity(
    SingleCoordinatorWeatherEntity[MeteoSwissWeatherCoordinator],
    MeteoSwissEntity[MeteoSwissWeatherCoordinator],
):
    """Weather entity combining PLZ forecast data with optional station enrichment."""

    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY
    )

    def __init__(
        self,
        entry: MeteoSwissConfigEntry,
        weather_coordinator: MeteoSwissWeatherCoordinator,
        station_coordinator: MeteoSwissStationCoordinator | None,
    ) -> None:
        """Initialize the MeteoSwiss weather entity."""
        super().__init__(weather_coordinator)
        postal_code: str = entry.data[CONF_POSTAL_CODE]
        self._attr_unique_id = f"{postal_code}_weather"
        self._attr_device_info = build_location_device_info(entry)
        self._station_coordinator = station_coordinator

    async def async_added_to_hass(self) -> None:
        """Subscribe to optional weather station coordinator updates."""
        await super().async_added_to_hass()
        if self._station_coordinator is not None:
            self.async_on_remove(
                self._station_coordinator.async_add_listener(
                    self._handle_station_update
                )
            )

    @callback
    def _handle_station_update(self) -> None:
        """Update weather state when the optional weather station refreshes."""
        self.async_write_ha_state()

    @property
    def _station_data(self) -> StationInformation | None:
        """Return station observations only when the station coordinator is healthy."""
        if (
            self._station_coordinator is not None
            and self._station_coordinator.last_update_success
            and self._station_coordinator.data is not None
        ):
            return self._station_coordinator.data
        return None

    @property
    def condition(self) -> str | None:
        """Return the current weather condition."""
        return _condition_value(self.coordinator.data.current_weather.condition)

    @property
    def native_temperature(self) -> float | None:
        """Return the current altitude-adjusted temperature for the postal code."""
        return self.coordinator.data.current_weather.temperature

    @property
    def humidity(self) -> float | None:
        """Return relative humidity from the optional weather station."""
        if (station := self._station_data) is None:
            return None
        return station.humidity

    @property
    def native_dew_point(self) -> float | None:
        """Return dew point temperature from the optional weather station."""
        if (station := self._station_data) is None:
            return None
        return station.dew_point

    @property
    def native_wind_speed(self) -> float | None:
        """Return wind speed from the optional weather station."""
        if (station := self._station_data) is None:
            return None
        return station.wind_speed

    @property
    def native_wind_gust_speed(self) -> float | None:
        """Return wind gust speed from the optional weather station."""
        if (station := self._station_data) is None:
            return None
        return station.wind_gust

    @property
    def wind_bearing(self) -> float | str | None:
        """Return wind bearing in degrees from the optional weather station."""
        if (station := self._station_data) is None:
            return None
        return station.wind_direction

    @property
    def native_pressure(self) -> float | None:
        """Return sea-level pressure (QNH) with fallback to standard pressure (QFF)."""
        if (station := self._station_data) is None:
            return None
        if station.pressure_sea is not None:
            return station.pressure_sea
        return station.pressure_standard

    @callback
    def _async_forecast_daily(self) -> list[Forecast] | None:
        """Return the daily forecast from today onward in native units."""
        today = dt_util.now().date()
        return [
            Forecast(
                datetime=datetime.combine(
                    day.day_date,
                    time.min,
                    tzinfo=UTC,
                ).isoformat(),
                condition=_condition_value(day.condition),
                native_temperature=day.temperature_max,
                native_templow=day.temperature_min,
                native_precipitation=day.precipitation,
            )
            for day in self.coordinator.data.forecast
            if day.day_date >= today
        ]

    @callback
    def _async_forecast_hourly(self) -> list[Forecast] | None:
        """Return the hourly forecast from the current UTC hour onward in native units."""
        current_hour = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        return [
            Forecast(
                datetime=hour.datetime.astimezone(UTC).isoformat(),
                condition=_condition_value(hour.condition),
                native_temperature=hour.temperature,
                native_templow=hour.temperature_min,
                native_precipitation=hour.precipitation,
                precipitation_probability=(
                    round(hour.precipitation_probability)
                    if hour.precipitation_probability is not None
                    else None
                ),
                native_wind_speed=hour.wind_speed,
                native_wind_gust_speed=hour.wind_gust_speed,
                wind_bearing=hour.wind_direction,
            )
            for hour in self.coordinator.data.graph.hourly_forecasts
            if hour.datetime >= current_hour
        ]
