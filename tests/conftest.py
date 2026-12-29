"""Common fixtures for the MeteoSwiss integration tests."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, PropertyMock, patch

from meteoswiss_async import Location
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoswiss.const import (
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
)

from . import (
    DEFAULT_LANGUAGE,
    DEFAULT_LATITUDE,
    DEFAULT_LONGITUDE,
    DEFAULT_NAME,
    DEFAULT_POLLEN_CODE,
    DEFAULT_POLLEN_NAME,
    DEFAULT_POSTAL_CODE,
    DEFAULT_STATION_CODE,
    DEFAULT_STATION_NAME,
    DEFAULT_WEBCAM_ID,
    DEFAULT_WEBCAM_NAME,
    load_pollen_data,
    load_pollen_stations,
    load_station_information,
    load_stations,
    load_weather,
    load_webcam_previews,
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable custom integrations in all tests."""


@pytest.fixture(autouse=True, scope="session")
def mock_bluetooth_adapters() -> None:
    """Avoid patching removed habluetooth.util.recover_adapter on habluetooth>=10."""
    return


@pytest.fixture
def entity_registry_enabled_by_default() -> Generator[None]:
    """Enable all entities in the entity registry by default for tests."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        PropertyMock(return_value=True),
    ):
        yield


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Override async_setup_entry for config flow tests."""
    with patch(
        "custom_components.meteoswiss.async_setup_entry",
        return_value=True,
    ) as mock_setup:
        yield mock_setup


@pytest.fixture
def mock_meteoswiss_client() -> Generator[AsyncMock]:
    """Mock MeteoSwissClient across core and config flow modules."""
    with (
        patch(
            "custom_components.meteoswiss.MeteoSwissClient",
            autospec=True,
        ) as mock_client_cls,
        patch(
            "custom_components.meteoswiss.config_flow.MeteoSwissClient",
            new=mock_client_cls,
        ),
    ):
        client = mock_client_cls.return_value
        client.get_weather.return_value = load_weather()
        client.get_station_information.return_value = load_station_information(
            DEFAULT_STATION_CODE
        )
        client.get_stations.return_value = load_stations()
        client.get_pollen_stations.return_value = load_pollen_stations()
        client.get_pollen_data.return_value = load_pollen_data(DEFAULT_POLLEN_CODE)
        client.get_webcam_previews.return_value = load_webcam_previews()
        client.resolve_postal_code.return_value = Location(
            postal_code="8001",
            plz=DEFAULT_POSTAL_CODE,
            name=DEFAULT_NAME,
            latitude=DEFAULT_LATITUDE,
            longitude=DEFAULT_LONGITUDE,
        )
        yield client


def build_full_entry_data(**overrides: Any) -> dict[str, Any]:
    """Build config entry data with all optional MeteoSwiss sources configured."""
    data: dict[str, Any] = {
        CONF_POSTAL_CODE: DEFAULT_POSTAL_CODE,
        CONF_NAME: DEFAULT_NAME,
        CONF_LANGUAGE: DEFAULT_LANGUAGE,
        CONF_LATITUDE: DEFAULT_LATITUDE,
        CONF_LONGITUDE: DEFAULT_LONGITUDE,
        CONF_STATION_CODE: DEFAULT_STATION_CODE,
        CONF_STATION_NAME: DEFAULT_STATION_NAME,
        CONF_STATION_MEASUREMENTS: [
            "Temperature",
            "Humidity",
            "Dew point",
            "Precipitation",
            "Pressure",
            "Wind",
            "Global radiation",
            "Sunshine",
        ],
        CONF_STATION_CANTON: "ZH",
        CONF_STATION_HEIGHT: 426,
        CONF_STATION_WIGOS_ID: "0-20000-0-06670",
        CONF_STATION_LINK: "https://www.meteoswiss.admin.ch/services-and-publications/applications/measurement-values-and-measuring-networks.html#param=messnetz-automatisch&station=KLO",
        CONF_POLLEN_STATION_CODE: DEFAULT_POLLEN_CODE,
        CONF_POLLEN_STATION_NAME: DEFAULT_POLLEN_NAME,
        CONF_POLLEN_STATION_CANTON: "ZH",
        CONF_POLLEN_STATION_HEIGHT: 559.0,
        CONF_POLLEN_STATION_WIGOS_ID: None,
        CONF_POLLEN_STATION_LINK: "https://www.meteoswiss.admin.ch/services-and-publications/applications/measurement-values-and-measuring-networks.html#param=messnetz-pollen&station=PZH",
        CONF_WEBCAM_STATION_ID: DEFAULT_WEBCAM_ID,
        CONF_WEBCAM_STATION_NAME: DEFAULT_WEBCAM_NAME,
    }
    data.update(overrides)
    return data


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Create a full MeteoSwiss MockConfigEntry with all 4 data sources."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=DEFAULT_NAME,
        unique_id=DEFAULT_POSTAL_CODE,
        entry_id="01TESTMETEOSWISSFULL000001",
        data=build_full_entry_data(),
    )


@pytest.fixture
def mock_config_entry_minimal() -> MockConfigEntry:
    """Create a minimal PLZ-only MeteoSwiss MockConfigEntry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="MeteoSwiss 8001",
        unique_id=DEFAULT_POSTAL_CODE,
        entry_id="01TESTMETEOSWISSMIN0000001",
        data={
            CONF_POSTAL_CODE: DEFAULT_POSTAL_CODE,
            CONF_NAME: "MeteoSwiss 8001",
            CONF_LANGUAGE: DEFAULT_LANGUAGE,
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
