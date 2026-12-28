"""Test helpers and fixture loaders for the MeteoSwiss integration."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from meteoswiss_async import (
    Language,
    PollenData,
    PollenMeasurement,
    PollenStation,
    Station,
    StationInformation,
    Weather,
    WebcamPreviews,
)
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant

FIXTURES_DIR = Path(__file__).parent / "fixtures"

DEFAULT_POSTAL_CODE = "800100"
DEFAULT_NAME = "Zürich"
DEFAULT_LANGUAGE = Language.EN.value
DEFAULT_LATITUDE = 47.3769
DEFAULT_LONGITUDE = 8.5417
DEFAULT_STATION_CODE = "KLO"
DEFAULT_STATION_NAME = "Zürich / Kloten"
DEFAULT_POLLEN_CODE = "PZH"
DEFAULT_POLLEN_NAME = "Zürich"
DEFAULT_WEBCAM_ID = "BIV"
DEFAULT_WEBCAM_NAME = "Bivio"


def load_weather(fixture_name: str = "plz_detail.json") -> Weather:
    """Load and parse a Weather model from a JSON fixture."""
    raw = json.loads((FIXTURES_DIR / fixture_name).read_text(encoding="utf-8"))
    return Weather.from_dict(raw)


def load_station_information(
    station_code: str = DEFAULT_STATION_CODE,
    fixture_name: str = "station_overview.json",
) -> StationInformation:
    """Load and parse a StationInformation model from a JSON fixture."""
    raw = json.loads((FIXTURES_DIR / fixture_name).read_text(encoding="utf-8"))
    return StationInformation.from_dict(raw[station_code])


def load_stations(fixture_name: str = "stations.csv") -> list[Station]:
    """Load and parse automatic weather stations from a CSV fixture."""
    with (FIXTURES_DIR / fixture_name).open(encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        return [
            Station.from_csv_row(row)
            for row in reader
            if (row.get("Link") or "").strip()
        ]


def load_pollen_stations(
    fixture_name: str = "pollen_stations.csv",
    language: Language = Language.EN,
) -> list[PollenStation]:
    """Load and parse OGD pollen stations from a CSV fixture."""
    with (FIXTURES_DIR / fixture_name).open(encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        return [
            PollenStation.from_csv_row(row, language=language)
            for row in reader
            if (row.get("station_abbr") or "").strip()
        ]


def load_pollen_data(
    station_code: str = "PBE",
    fixture_name: str = "pollen_pbe_h_now.csv",
) -> PollenData:
    """Load and parse hourly pollen observations from a CSV fixture."""
    with (FIXTURES_DIR / fixture_name).open(encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        measurements = [
            PollenMeasurement.from_csv_row(row)
            for row in reader
            if (row.get("station_abbr") or "").strip()
            and (row.get("reference_timestamp") or "").strip()
        ]
    return PollenData(station_code=station_code.upper(), measurements=measurements)


def load_webcam_previews(
    fixture_name: str = "webcam_overview.json",
) -> WebcamPreviews:
    """Load and parse WebcamPreviews from a JSON fixture."""
    raw = json.loads((FIXTURES_DIR / fixture_name).read_text(encoding="utf-8"))
    return WebcamPreviews.from_dict(raw)


async def setup_integration(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
) -> None:
    """Add the config entry to Home Assistant and set up the integration."""
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
