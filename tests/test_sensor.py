"""Tests for the MeteoSwiss sensor platform."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from freezegun.api import FrozenDateTimeFactory
from meteoswiss_async import PollenData, WarningDetail, WarningLink, WarnType
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.meteoswiss.const import (
    CONF_STATION_CODE,
    CONF_STATION_HEIGHT,
    CONF_STATION_MEASUREMENTS,
    CONF_STATION_NAME,
    CONF_STATION_WIGOS_ID,
    DOMAIN,
    WARN_TYPE_TO_SLUG,
)
from homeassistant.const import STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import (
    DEFAULT_POSTAL_CODE,
    load_station_information,
    load_weather,
    setup_integration,
)
from .conftest import build_full_entry_data


@pytest.fixture(autouse=True)
def _override_platforms() -> Generator[None]:
    """Load only the sensor platform for sensor entity tests."""
    with patch("custom_components.meteoswiss.PLATFORMS", [Platform.SENSOR]):
        yield


@pytest.mark.freeze_time("2026-12-28T12:30:00+00:00")
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_sensor_full_lowland_klo_and_pollen_snapshot(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test location, lowland KLO station (no snow), and pollen sensors with snapshot."""
    await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)

    # Location warning & precipitation sensors
    highest = hass.states.get("sensor.zurich_highest_warning_level")
    assert highest is not None
    assert highest.state == "level_3"
    assert highest.attributes["active_count"] == 2
    assert highest.attributes["active_types"] == ["avalanche", "rain"]
    assert highest.attributes["summary"] == "Heavy rain expected in the Zurich region."

    rain_warn = hass.states.get("sensor.zurich_rain_warning")
    assert rain_warn is not None
    assert rain_warn.state == "level_3"
    assert rain_warn.attributes["text"] == "Heavy rain expected in the Zurich region."

    avalanche_warn = hass.states.get("sensor.zurich_avalanche_warning")
    assert avalanche_warn is not None
    assert avalanche_warn.state == "level_2"
    assert len(avalanche_warn.attributes["links"]) == 2

    wind_warn = hass.states.get("sensor.zurich_wind_warning")
    assert wind_warn is not None
    assert wind_warn.state == "none"

    precip_10m = hass.states.get("sensor.zurich_precipitation_next_10_minutes")
    assert precip_10m is not None
    assert precip_10m.state == "0.2"
    assert precip_10m.attributes["device_class"] == "precipitation_intensity"
    assert precip_10m.attributes["unit_of_measurement"] == "mm/h"
    assert precip_10m.attributes["min_mm_h"] == 0.1
    assert precip_10m.attributes["max_mm_h"] == 0.3

    # Lowland KLO without Snow capability must NOT register snow sensors
    assert hass.states.get("sensor.zurich_kloten_klo_new_snow") is None
    assert hass.states.get("sensor.zurich_kloten_klo_snow_depth") is None
    assert hass.states.get("sensor.zurich_kloten_klo_temperature") is not None
    assert (
        hass.states.get("sensor.zurich_kloten_klo_wind_cardinal_direction") is not None
    )

    # All 7 pollen sensors + timestamp
    hazel = hass.states.get("sensor.zurich_pzh_hazel_pollen")
    assert hazel is not None
    assert hazel.state == "3.0"
    assert hass.states.get("sensor.zurich_pzh_pollen_measurement_time") is not None


@pytest.mark.freeze_time("2026-12-28T12:30:00+00:00")
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_sensor_mountain_station_sma_with_snow_snapshot(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_meteoswiss_client: AsyncMock,
    snapshot: SnapshotAssertion,
) -> None:
    """Test mountain station SMA with snow capability creates snow_new and snow_total."""
    mock_meteoswiss_client.get_station_information.return_value = (
        load_station_information("SMA", "station_overview_mountain.json")
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Zürich Mountain",
        unique_id=DEFAULT_POSTAL_CODE,
        entry_id="01TESTMETEOSWISSSMA000001",
        data=build_full_entry_data(
            **{
                CONF_STATION_CODE: "SMA",
                CONF_STATION_NAME: "Zürich / Fluntern",
                CONF_STATION_HEIGHT: 604,
                CONF_STATION_WIGOS_ID: "0-20000-0-06660",
                CONF_STATION_MEASUREMENTS: [
                    "Temperature",
                    "Humidity",
                    "Dew point",
                    "Precipitation",
                    "Pressure",
                    "Wind",
                    "Global radiation",
                    "Sunshine",
                    "Snow",
                ],
            }
        ),
    )

    await setup_integration(hass, entry)
    await snapshot_platform(hass, entity_registry, snapshot, entry.entry_id)

    snow_new = hass.states.get("sensor.zurich_fluntern_sma_new_snow")
    snow_total = hass.states.get("sensor.zurich_fluntern_sma_snow_depth")
    cardinal = hass.states.get("sensor.zurich_fluntern_sma_wind_cardinal_direction")
    assert snow_new is not None
    assert snow_new.state == "14"
    assert snow_total is not None
    assert snow_total.state == "62"
    assert cardinal is not None
    assert cardinal.state == "nw"


@pytest.mark.freeze_time("2026-12-28T12:30:00+00:00")
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_sensor_station_capability_fallback_without_metadata(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
) -> None:
    """Test station sensors fall back to initial payload when measurements metadata is absent."""
    data = build_full_entry_data()
    data.pop(CONF_STATION_MEASUREMENTS)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Zürich Fallback",
        unique_id=DEFAULT_POSTAL_CODE,
        entry_id="01TESTMETEOSWISSFALLBACK1",
        data=data,
    )

    await setup_integration(hass, entry)

    # KLO has temperature (non-None) but snow_new/snow_total are None (32767 sentinel)
    assert hass.states.get("sensor.zurich_kloten_klo_temperature") is not None
    assert hass.states.get("sensor.zurich_kloten_klo_new_snow") is None
    assert hass.states.get("sensor.zurich_kloten_klo_snow_depth") is None


@pytest.mark.freeze_time("2026-12-28T12:30:00+00:00")
async def test_sensor_disabled_by_default_registry_flags(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Verify diagnostic, per-hazard, and secondary sensors are disabled by default."""
    await setup_integration(hass, mock_config_entry)

    entries = {
        entry.unique_id: entry
        for entry in er.async_entries_for_config_entry(
            entity_registry, mock_config_entry.entry_id
        )
    }

    expected_disabled_suffixes = {
        *(f"warning_{slug}" for slug in WARN_TYPE_TO_SLUG.values()),
        "next_sunrise",
        "next_sunset",
        "weather_last_update",
        "station_KLO_wind_cardinal_direction",
        "station_KLO_pressure_standard",
        "station_KLO_pressure_station",
        "station_KLO_station_measurement_time",
        "pollen_PZH_pollen_measurement_time",
    }
    for suffix in expected_disabled_suffixes:
        uid = f"{DEFAULT_POSTAL_CODE}_{suffix}"
        assert uid in entries, f"Missing expected entity {uid}"
        assert entries[uid].disabled_by == er.RegistryEntryDisabler.INTEGRATION

    # Primary sensors must be enabled by default
    for suffix in (
        "highest_warning_level",
        "active_warnings",
        "precipitation_next_10m",
        "station_KLO_temperature",
        "pollen_PZH_pollen_hazel",
    ):
        uid = f"{DEFAULT_POSTAL_CODE}_{suffix}"
        assert entries[uid].disabled_by is None


@pytest.mark.freeze_time("2026-12-28T12:30:00+00:00")
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_sensor_warning_summary_and_empty_warning_edge_cases(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry_minimal: MockConfigEntry,
) -> None:
    """Test warning summary fallback for no warnings, link-only warnings, and blank warnings."""
    mock_meteoswiss_client.get_weather.return_value = load_weather(
        "plz_detail_no_warnings.json"
    )
    await setup_integration(hass, mock_config_entry_minimal)

    highest = hass.states.get("sensor.meteoswiss_8001_highest_warning_level")
    assert highest is not None
    assert highest.state == "none"
    assert highest.attributes["summary"] is None

    weather_coord = mock_config_entry_minimal.runtime_data.weather_coordinator

    # Link-only avalanche warning falls back to link.text
    mock_meteoswiss_client.get_weather.return_value = load_weather(
        "plz_detail_avalanche_link_only.json"
    )
    await weather_coord.async_refresh()
    await hass.async_block_till_done()

    highest = hass.states.get("sensor.meteoswiss_8001_highest_warning_level")
    assert highest is not None
    assert highest.state == "level_2"
    assert (
        highest.attributes["summary"]
        == "Avalanche bulletin © WSL Institute for Snow and Avalanche Research SLF"
    )

    # Warning with neither text nor links yields summary=None
    base_weather = load_weather("plz_detail_avalanche_link_only.json")
    blank_warning = WarningDetail(
        warn_type=WarnType.WIND,
        warn_level=1,
        valid_from=base_weather.warnings[0].valid_from,
        valid_to=None,
        outlook=False,
        text=None,
        html_text=None,
        links=[],
    )
    mock_meteoswiss_client.get_weather.return_value = replace(
        base_weather, warnings=[blank_warning]
    )
    await weather_coord.async_refresh()
    await hass.async_block_till_done()

    highest = hass.states.get("sensor.meteoswiss_8001_highest_warning_level")
    assert highest is not None
    assert highest.state == "level_1"
    assert highest.attributes["summary"] is None


@pytest.mark.freeze_time("2026-12-28T11:30:00+00:00")
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_sensor_precipitation_slot_sun_times_and_empty_pollen_edge_cases(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test 10m precipitation slot boundaries, past sun events, and empty pollen data."""
    mock_meteoswiss_client.get_pollen_data.return_value = PollenData(
        station_code="PZH", measurements=[]
    )
    await setup_integration(hass, mock_config_entry)

    # Before graph.start (12:00 UTC) -> clamps to slot 0 (0.1 mm)
    precip = hass.states.get("sensor.zurich_precipitation_next_10_minutes")
    assert precip is not None
    assert precip.state == "0.1"

    # Empty pollen measurements -> STATE_UNKNOWN
    hazel = hass.states.get("sensor.zurich_pzh_hazel_pollen")
    assert hazel is not None
    assert hazel.state == STATE_UNKNOWN

    # Advance past all 10m precipitation slots and all sunrise/sunset events
    weather_coord = mock_config_entry.runtime_data.weather_coordinator
    freezer.tick(timedelta(days=5))
    await weather_coord.async_refresh()
    await hass.async_block_till_done()

    precip = hass.states.get("sensor.zurich_precipitation_next_10_minutes")
    sunrise = hass.states.get("sensor.zurich_next_sunrise")
    sunset = hass.states.get("sensor.zurich_next_sunset")
    assert precip is not None
    assert precip.state == STATE_UNKNOWN
    assert sunrise is not None
    assert sunrise.state == STATE_UNKNOWN
    assert sunset is not None
    assert sunset.state == STATE_UNKNOWN

    # Empty precipitation_mean_10m list -> STATE_UNKNOWN
    weather = load_weather()
    mock_meteoswiss_client.get_weather.return_value = replace(
        weather,
        graph=replace(weather.graph, precipitation_mean_10m=[]),
    )
    await weather_coord.async_refresh()
    await hass.async_block_till_done()
    precip = hass.states.get("sensor.zurich_precipitation_next_10_minutes")
    assert precip is not None
    assert precip.state == STATE_UNKNOWN


@pytest.mark.freeze_time("2026-12-28T12:30:00+00:00")
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_sensor_empty_link_text_and_none_coordinator_data(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test empty link text skipping and None coordinator data guards."""
    base_weather = load_weather("plz_detail_avalanche_link_only.json")
    warning_with_blank_link = replace(
        base_weather.warnings[0],
        text=None,
        links=[
            WarningLink(text="", url="https://example.invalid/empty"),
            WarningLink(text="Fallback Bulletin", url="https://example.invalid/ok"),
        ],
    )
    mock_meteoswiss_client.get_weather.return_value = replace(
        base_weather, warnings=[warning_with_blank_link]
    )

    await setup_integration(hass, mock_config_entry)

    highest = hass.states.get("sensor.zurich_highest_warning_level")
    assert highest is not None
    assert highest.attributes["summary"] == "Fallback Bulletin"

    # Simulate coordinator data cleared while last_update_success remains True
    station_coord = mock_config_entry.runtime_data.station_coordinator
    pollen_coord = mock_config_entry.runtime_data.pollen_coordinator
    assert station_coord is not None
    assert pollen_coord is not None
    station_coord.async_set_updated_data(None)  # type: ignore[arg-type]
    pollen_coord.async_set_updated_data(None)  # type: ignore[arg-type]
    await hass.async_block_till_done()

    station_temp = hass.states.get("sensor.zurich_kloten_klo_temperature")
    assert station_temp is not None
    assert station_temp.state == STATE_UNKNOWN
    pollen_hazel = hass.states.get("sensor.zurich_pzh_hazel_pollen")
    assert pollen_hazel is not None
    assert pollen_hazel.state == STATE_UNKNOWN
