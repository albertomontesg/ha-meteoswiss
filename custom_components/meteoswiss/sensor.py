"""Sensor platform for the MeteoSwiss integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from meteoswiss_async import (
    Graph,
    PollenData,
    StationInformation,
    StationMeasurement,
    WarningDetail,
    WarnType,
    Weather,
)

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    EntityCategory,
    UnitOfIrradiance,
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumetricFlux,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .const import (
    CARDINAL_DIRECTION_OPTIONS,
    CONF_POSTAL_CODE,
    CONF_STATION_MEASUREMENTS,
    WARN_TYPE_TO_SLUG,
    WARNING_LEVEL_OPTIONS,
    warning_level_to_state,
)
from .coordinator import (
    MeteoSwissConfigEntry,
    MeteoSwissPollenCoordinator,
    MeteoSwissStationCoordinator,
    MeteoSwissWeatherCoordinator,
)
from .entity import (
    MeteoSwissEntity,
    build_location_device_info,
    build_pollen_device_info,
    build_station_device_info,
)

PARALLEL_UPDATES = 0

POLLEN_UNIT = "No./m³"
_TEN_MINUTES_SECONDS = 600


def _active_warning_types(warnings: list[WarningDetail]) -> list[str]:
    """Return sorted unique hazard slugs for active warnings."""
    return sorted(
        {WARN_TYPE_TO_SLUG.get(warning.warn_type, "unknown") for warning in warnings}
    )


def _highest_warning_summary(warnings: list[WarningDetail]) -> str | None:
    """Return a concise summary from the highest-severity active warning."""
    if not warnings:
        return None
    ordered = sorted(
        warnings,
        key=lambda warning: (-warning.warn_level, warning.ordering or ""),
    )
    for warning in ordered:
        if warning.text:
            return warning.text
        for link in warning.links:
            if link.text:
                return link.text
    return None


def _highest_warning_attrs(weather: Weather) -> dict[str, Any]:
    """Build extra state attributes for the highest warning level sensor."""
    warnings = weather.warnings
    return {
        "active_count": len(warnings),
        "active_types": _active_warning_types(warnings),
        "summary": _highest_warning_summary(warnings),
    }


def _active_warnings_attrs(weather: Weather) -> dict[str, Any]:
    """Build extra state attributes for the active warnings count sensor."""
    return {
        "active_types": _active_warning_types(weather.warnings),
    }


def _hazard_warning_level(weather: Weather, warn_type: WarnType) -> str:
    """Return the highest warning level enum state for a specific hazard type."""
    highest = max(
        (
            warning.warn_level
            for warning in weather.warnings
            if warning.warn_type == warn_type
        ),
        default=0,
    )
    return warning_level_to_state(highest)


def _hazard_warning_attrs(
    weather: Weather,
    warn_type: WarnType,
) -> dict[str, Any] | None:
    """Build extra state attributes for a specific hazard warning sensor."""
    matching = [
        warning for warning in weather.warnings if warning.warn_type == warn_type
    ]
    if not matching:
        return None
    top = min(
        matching,
        key=lambda warning: (
            -warning.warn_level,
            warning.ordering or "",
            warning.valid_from,
        ),
    )
    return {
        "valid_from": top.valid_from.isoformat(),
        "valid_to": top.valid_to.isoformat() if top.valid_to is not None else None,
        "outlook": top.outlook,
        "text": top.text,
        "links": [
            {
                "text": link.text,
                "url": link.url,
                "alt_url": link.alt_url,
            }
            for link in top.links
        ],
    }


def _current_10m_slot_index(graph: Graph) -> int | None:
    """Determine the current 10-minute precipitation slot index relative to UTC now."""
    if not graph.precipitation_mean_10m:
        return None
    elapsed_seconds = (dt_util.utcnow() - graph.start).total_seconds()
    if elapsed_seconds < 0:
        return 0
    slot_index = int(elapsed_seconds // _TEN_MINUTES_SECONDS)
    if slot_index >= len(graph.precipitation_mean_10m):
        return None
    return slot_index


def _precipitation_next_10m_value(weather: Weather) -> float | None:
    """Return mean precipitation forecast for the current 10-minute slot."""
    slot_index = _current_10m_slot_index(weather.graph)
    if slot_index is None:
        return None
    return weather.graph.precipitation_mean_10m[slot_index]


def _precipitation_next_10m_attrs(weather: Weather) -> dict[str, Any] | None:
    """Return min/max precipitation intensity bounds (mm/h) for the current 10-minute slot."""
    slot_index = _current_10m_slot_index(weather.graph)
    if slot_index is None:
        return None
    graph = weather.graph
    return {
        "min_mm_h": (
            graph.precipitation_min_10m[slot_index]
            if slot_index < len(graph.precipitation_min_10m)
            else None
        ),
        "max_mm_h": (
            graph.precipitation_max_10m[slot_index]
            if slot_index < len(graph.precipitation_max_10m)
            else None
        ),
    }


def _next_event_time(events: list[datetime]) -> datetime | None:
    """Return the next upcoming UTC timestamp from a list of sun events."""
    now = dt_util.utcnow()
    for event in sorted(events):
        if event >= now:
            return event
    return None


@dataclass(frozen=True, kw_only=True)
class MeteoSwissLocationSensorEntityDescription(SensorEntityDescription):
    """Describes a MeteoSwiss PLZ location sensor entity."""

    value_fn: Callable[[Weather], StateType | datetime]
    attrs_fn: Callable[[Weather], dict[str, Any] | None] | None = None


@dataclass(frozen=True, kw_only=True)
class MeteoSwissStationSensorEntityDescription(SensorEntityDescription):
    """Describes a MeteoSwiss automatic weather station sensor entity."""

    value_fn: Callable[[StationInformation], StateType | datetime]
    required_measurement: StationMeasurement | None = None


@dataclass(frozen=True, kw_only=True)
class MeteoSwissPollenSensorEntityDescription(SensorEntityDescription):
    """Describes a MeteoSwiss OGD pollen station sensor entity."""

    value_fn: Callable[[PollenData], StateType | datetime]


def _make_hazard_value_fn(
    warn_type: WarnType,
) -> Callable[[Weather], StateType | datetime]:
    """Create a typed value extractor for a specific hazard warning type."""

    def _value(data: Weather) -> StateType | datetime:
        return _hazard_warning_level(data, warn_type)

    return _value


def _make_hazard_attrs_fn(
    warn_type: WarnType,
) -> Callable[[Weather], dict[str, Any] | None]:
    """Create a typed attribute extractor for a specific hazard warning type."""

    def _attrs(data: Weather) -> dict[str, Any] | None:
        return _hazard_warning_attrs(data, warn_type)

    return _attrs


def _build_hazard_sensor_descriptions() -> tuple[
    MeteoSwissLocationSensorEntityDescription, ...
]:
    """Build disabled-by-default per-hazard warning enum sensor descriptions."""
    descriptions: list[MeteoSwissLocationSensorEntityDescription] = []
    for warn_type, slug in WARN_TYPE_TO_SLUG.items():
        key = f"warning_{slug}"
        descriptions.append(
            MeteoSwissLocationSensorEntityDescription(
                key=key,
                translation_key=key,
                device_class=SensorDeviceClass.ENUM,
                options=WARNING_LEVEL_OPTIONS,
                entity_registry_enabled_default=False,
                value_fn=_make_hazard_value_fn(warn_type),
                attrs_fn=_make_hazard_attrs_fn(warn_type),
            )
        )
    return tuple(descriptions)


LOCATION_SENSOR_DESCRIPTIONS: tuple[MeteoSwissLocationSensorEntityDescription, ...] = (
    MeteoSwissLocationSensorEntityDescription(
        key="highest_warning_level",
        translation_key="highest_warning_level",
        device_class=SensorDeviceClass.ENUM,
        options=WARNING_LEVEL_OPTIONS,
        value_fn=lambda data: warning_level_to_state(
            max((warning.warn_level for warning in data.warnings), default=0)
        ),
        attrs_fn=_highest_warning_attrs,
    ),
    MeteoSwissLocationSensorEntityDescription(
        key="active_warnings",
        translation_key="active_warnings",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(data.warnings),
        attrs_fn=_active_warnings_attrs,
    ),
    *_build_hazard_sensor_descriptions(),
    MeteoSwissLocationSensorEntityDescription(
        key="precipitation_next_10m",
        translation_key="precipitation_next_10m",
        device_class=SensorDeviceClass.PRECIPITATION_INTENSITY,
        native_unit_of_measurement=UnitOfVolumetricFlux.MILLIMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_precipitation_next_10m_value,
        attrs_fn=_precipitation_next_10m_attrs,
    ),
    MeteoSwissLocationSensorEntityDescription(
        key="next_sunrise",
        translation_key="next_sunrise",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_registry_enabled_default=False,
        value_fn=lambda data: _next_event_time(data.graph.sunrise),
    ),
    MeteoSwissLocationSensorEntityDescription(
        key="next_sunset",
        translation_key="next_sunset",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_registry_enabled_default=False,
        value_fn=lambda data: _next_event_time(data.graph.sunset),
    ),
    MeteoSwissLocationSensorEntityDescription(
        key="weather_last_update",
        translation_key="weather_last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.current_weather.time,
    ),
)


STATION_SENSOR_DESCRIPTIONS: tuple[MeteoSwissStationSensorEntityDescription, ...] = (
    MeteoSwissStationSensorEntityDescription(
        key="temperature",
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        required_measurement=StationMeasurement.TEMPERATURE,
        value_fn=lambda data: data.temperature,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="dew_point",
        translation_key="dew_point",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        required_measurement=StationMeasurement.DEW_POINT,
        value_fn=lambda data: data.dew_point,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="humidity",
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        required_measurement=StationMeasurement.HUMIDITY,
        value_fn=lambda data: data.humidity,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="wind_speed",
        translation_key="wind_speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        required_measurement=StationMeasurement.WIND,
        value_fn=lambda data: data.wind_speed,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="wind_gust",
        translation_key="wind_gust",
        device_class=SensorDeviceClass.WIND_SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        required_measurement=StationMeasurement.WIND,
        value_fn=lambda data: data.wind_gust,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="wind_direction",
        translation_key="wind_direction",
        device_class=SensorDeviceClass.WIND_DIRECTION,
        native_unit_of_measurement=DEGREE,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        suggested_display_precision=0,
        required_measurement=StationMeasurement.WIND,
        value_fn=lambda data: data.wind_direction,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="wind_cardinal_direction",
        translation_key="wind_cardinal_direction",
        device_class=SensorDeviceClass.ENUM,
        options=CARDINAL_DIRECTION_OPTIONS,
        entity_registry_enabled_default=False,
        required_measurement=StationMeasurement.WIND,
        value_fn=lambda data: (
            data.wind_cardinal_direction.value.lower()
            if data.wind_cardinal_direction is not None
            else None
        ),
    ),
    MeteoSwissStationSensorEntityDescription(
        key="pressure_sea",
        translation_key="pressure_sea",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        native_unit_of_measurement=UnitOfPressure.HPA,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        required_measurement=StationMeasurement.PRESSURE,
        value_fn=lambda data: data.pressure_sea,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="pressure_standard",
        translation_key="pressure_standard",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        native_unit_of_measurement=UnitOfPressure.HPA,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        required_measurement=StationMeasurement.PRESSURE,
        value_fn=lambda data: data.pressure_standard,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="pressure_station",
        translation_key="pressure_station",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        native_unit_of_measurement=UnitOfPressure.HPA,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        required_measurement=StationMeasurement.PRESSURE,
        value_fn=lambda data: data.pressure_station,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="precipitation",
        translation_key="precipitation",
        device_class=SensorDeviceClass.PRECIPITATION,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        required_measurement=StationMeasurement.PRECIPITATION,
        value_fn=lambda data: data.precipitation,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="sunshine",
        translation_key="sunshine",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        required_measurement=StationMeasurement.SUNSHINE,
        value_fn=lambda data: data.sunshine,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="global_radiation",
        translation_key="global_radiation",
        device_class=SensorDeviceClass.IRRADIANCE,
        native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        required_measurement=StationMeasurement.GLOBAL_RADIATION,
        value_fn=lambda data: data.global_radiation,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="snow_new",
        translation_key="snow_new",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        required_measurement=StationMeasurement.SNOW,
        value_fn=lambda data: data.snow_new,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="snow_total",
        translation_key="snow_total",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        required_measurement=StationMeasurement.SNOW,
        value_fn=lambda data: data.snow_total,
    ),
    MeteoSwissStationSensorEntityDescription(
        key="station_measurement_time",
        translation_key="station_measurement_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        required_measurement=None,
        value_fn=lambda data: data.time,
    ),
)


POLLEN_SENSOR_DESCRIPTIONS: tuple[MeteoSwissPollenSensorEntityDescription, ...] = (
    MeteoSwissPollenSensorEntityDescription(
        key="pollen_alder",
        translation_key="pollen_alder",
        native_unit_of_measurement=POLLEN_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.latest.alder if data.latest is not None else None,
    ),
    MeteoSwissPollenSensorEntityDescription(
        key="pollen_birch",
        translation_key="pollen_birch",
        native_unit_of_measurement=POLLEN_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.latest.birch if data.latest is not None else None,
    ),
    MeteoSwissPollenSensorEntityDescription(
        key="pollen_hazel",
        translation_key="pollen_hazel",
        native_unit_of_measurement=POLLEN_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.latest.hazel if data.latest is not None else None,
    ),
    MeteoSwissPollenSensorEntityDescription(
        key="pollen_beech",
        translation_key="pollen_beech",
        native_unit_of_measurement=POLLEN_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.latest.beech if data.latest is not None else None,
    ),
    MeteoSwissPollenSensorEntityDescription(
        key="pollen_ash",
        translation_key="pollen_ash",
        native_unit_of_measurement=POLLEN_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.latest.ash if data.latest is not None else None,
    ),
    MeteoSwissPollenSensorEntityDescription(
        key="pollen_oak",
        translation_key="pollen_oak",
        native_unit_of_measurement=POLLEN_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.latest.oak if data.latest is not None else None,
    ),
    MeteoSwissPollenSensorEntityDescription(
        key="pollen_grasses",
        translation_key="pollen_grasses",
        native_unit_of_measurement=POLLEN_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda data: data.latest.grasses if data.latest is not None else None,
    ),
    MeteoSwissPollenSensorEntityDescription(
        key="pollen_measurement_time",
        translation_key="pollen_measurement_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda data: (
            data.latest.timestamp if data.latest is not None else None
        ),
    ),
)


def _should_add_station_sensor(
    description: MeteoSwissStationSensorEntityDescription,
    configured_measurements: set[str],
    initial_data: StationInformation | None,
) -> bool:
    """Determine whether a weather station sensor is supported by the station."""
    if description.required_measurement is None:
        return True
    if configured_measurements:
        return description.required_measurement.value in configured_measurements
    return initial_data is not None and description.value_fn(initial_data) is not None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MeteoSwissConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up MeteoSwiss sensor entities from a config entry."""
    runtime_data = entry.runtime_data
    postal_code: str = entry.data[CONF_POSTAL_CODE]
    entities: list[SensorEntity] = []

    location_device_info = build_location_device_info(entry)
    entities.extend(
        MeteoSwissLocationSensor(
            runtime_data.weather_coordinator,
            description,
            unique_id=f"{postal_code}_{description.key}",
            device_info=location_device_info,
        )
        for description in LOCATION_SENSOR_DESCRIPTIONS
    )

    if (station_coordinator := runtime_data.station_coordinator) is not None:
        station_device_info = build_station_device_info(entry)
        raw_measurements: list[str] = list(
            entry.data.get(CONF_STATION_MEASUREMENTS) or []
        )
        configured_measurements = set(raw_measurements)
        entities.extend(
            MeteoSwissStationSensor(
                station_coordinator,
                description,
                unique_id=(
                    f"{postal_code}_station_{station_coordinator.station_code}"
                    f"_{description.key}"
                ),
                device_info=station_device_info,
            )
            for description in STATION_SENSOR_DESCRIPTIONS
            if _should_add_station_sensor(
                description,
                configured_measurements,
                station_coordinator.data,
            )
        )

    if (pollen_coordinator := runtime_data.pollen_coordinator) is not None:
        pollen_device_info = build_pollen_device_info(entry)
        entities.extend(
            MeteoSwissPollenSensor(
                pollen_coordinator,
                description,
                unique_id=(
                    f"{postal_code}_pollen_{pollen_coordinator.station_code}"
                    f"_{description.key}"
                ),
                device_info=pollen_device_info,
            )
            for description in POLLEN_SENSOR_DESCRIPTIONS
        )

    async_add_entities(entities)


class MeteoSwissLocationSensor(
    MeteoSwissEntity[MeteoSwissWeatherCoordinator],
    SensorEntity,
):
    """Sensor representing MeteoSwiss PLZ warnings, precipitation, or sun times."""

    entity_description: MeteoSwissLocationSensorEntityDescription

    def __init__(
        self,
        coordinator: MeteoSwissWeatherCoordinator,
        description: MeteoSwissLocationSensorEntityDescription,
        *,
        unique_id: str,
        device_info: DeviceInfo,
    ) -> None:
        """Initialize a MeteoSwiss location sensor."""
        super().__init__(coordinator, unique_id=unique_id, device_info=device_info)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | datetime:
        """Return the current sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return optional extra state attributes for the sensor."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


class MeteoSwissStationSensor(
    MeteoSwissEntity[MeteoSwissStationCoordinator],
    SensorEntity,
):
    """Sensor representing a live 10-minute automatic weather station observation."""

    entity_description: MeteoSwissStationSensorEntityDescription

    def __init__(
        self,
        coordinator: MeteoSwissStationCoordinator,
        description: MeteoSwissStationSensorEntityDescription,
        *,
        unique_id: str,
        device_info: DeviceInfo,
    ) -> None:
        """Initialize a MeteoSwiss automatic weather station sensor."""
        super().__init__(coordinator, unique_id=unique_id, device_info=device_info)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | datetime:
        """Return the current station measurement value."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)


class MeteoSwissPollenSensor(
    MeteoSwissEntity[MeteoSwissPollenCoordinator],
    SensorEntity,
):
    """Sensor representing an hourly MeteoSwiss OGD pollen observation."""

    entity_description: MeteoSwissPollenSensorEntityDescription

    def __init__(
        self,
        coordinator: MeteoSwissPollenCoordinator,
        description: MeteoSwissPollenSensorEntityDescription,
        *,
        unique_id: str,
        device_info: DeviceInfo,
    ) -> None:
        """Initialize a MeteoSwiss pollen sensor."""
        super().__init__(coordinator, unique_id=unique_id, device_info=device_info)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | datetime:
        """Return the latest hourly pollen measurement value."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)
