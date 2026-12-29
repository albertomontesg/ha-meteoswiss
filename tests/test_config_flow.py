"""Tests for the MeteoSwiss config flow and reconfigure flow."""

from __future__ import annotations

from unittest.mock import AsyncMock

from meteoswiss_async import (
    Location,
    MeteoSwissApiError,
    MeteoSwissConnectionError,
    MeteoSwissError,
    MeteoSwissInvalidResponseError,
    MeteoSwissNotFoundError,
    MeteoSwissTimeoutError,
    StationType,
    WebcamPreviews,
)
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoswiss.config_flow import MeteoSwissConfigFlow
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
    OPTION_NONE,
    ha_language_to_meteoswiss,
)
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from . import (
    DEFAULT_LATITUDE,
    DEFAULT_LONGITUDE,
    DEFAULT_NAME,
    DEFAULT_POLLEN_CODE,
    DEFAULT_POSTAL_CODE,
    DEFAULT_STATION_CODE,
    DEFAULT_WEBCAM_ID,
    load_stations,
)


@pytest.mark.parametrize(
    ("ha_lang", "expected"),
    [
        ("de", "de"),
        ("de-CH", "de"),
        ("fr", "fr"),
        ("fr_CH", "fr"),
        ("it", "it"),
        ("it-CH", "it"),
        ("en", "en"),
        ("es", "en"),
        ("", "en"),
        (None, "en"),
    ],
)
def test_ha_language_to_meteoswiss(ha_lang: str | None, expected: str) -> None:
    """Test Home Assistant language mapping to MeteoSwiss API languages."""
    assert ha_language_to_meteoswiss(ha_lang).value == expected


async def test_user_flow_full_success(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test full 2-step config flow with all optional sources selected."""
    hass.config.language = "de-CH"
    hass.config.latitude = DEFAULT_LATITUDE
    hass.config.longitude = DEFAULT_LONGITUDE

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "8001",
            CONF_NAME: DEFAULT_NAME,
            CONF_LANGUAGE: "de",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "stations"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: DEFAULT_STATION_CODE,
            CONF_POLLEN_STATION_CODE: DEFAULT_POLLEN_CODE,
            CONF_WEBCAM_STATION_ID: DEFAULT_WEBCAM_ID,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == DEFAULT_NAME
    assert result["result"].unique_id == DEFAULT_POSTAL_CODE
    data = result["data"]
    assert data[CONF_POSTAL_CODE] == DEFAULT_POSTAL_CODE
    assert data[CONF_NAME] == DEFAULT_NAME
    assert data[CONF_LANGUAGE] == "de"
    assert data[CONF_LATITUDE] == DEFAULT_LATITUDE
    assert data[CONF_LONGITUDE] == DEFAULT_LONGITUDE
    assert data[CONF_STATION_CODE] == "KLO"
    assert data[CONF_STATION_NAME] == "Zürich / Kloten"
    assert "Temperature" in data[CONF_STATION_MEASUREMENTS]
    assert data[CONF_STATION_CANTON] == "ZH"
    assert data[CONF_STATION_HEIGHT] == 426
    assert data[CONF_STATION_WIGOS_ID] == "0-20000-0-06670"
    assert "KLO" in data[CONF_STATION_LINK]
    assert data[CONF_POLLEN_STATION_CODE] == "PZH"
    assert data[CONF_POLLEN_STATION_NAME] == "Zürich"
    assert data[CONF_POLLEN_STATION_CANTON] == "ZH"
    assert data[CONF_POLLEN_STATION_HEIGHT] == 559.0
    assert data[CONF_POLLEN_STATION_WIGOS_ID] is None
    assert "PZH" in data[CONF_POLLEN_STATION_LINK]
    assert data[CONF_WEBCAM_STATION_ID] == "BIV"
    assert data[CONF_WEBCAM_STATION_NAME] == "Bivio"
    assert mock_setup_entry.call_count == 1


async def test_user_flow_minimal_plz_only(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test 2-step flow with blank name and all optional sources disabled."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "800100",
            CONF_NAME: "   ",
            CONF_LANGUAGE: "en",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "stations"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: OPTION_NONE,
            CONF_POLLEN_STATION_CODE: OPTION_NONE,
            CONF_WEBCAM_STATION_ID: OPTION_NONE,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "MeteoSwiss 8001"
    assert result["data"] == {
        CONF_POSTAL_CODE: "800100",
        CONF_NAME: "MeteoSwiss 8001",
        CONF_LANGUAGE: "en",
        CONF_LATITUDE: DEFAULT_LATITUDE,
        CONF_LONGITUDE: DEFAULT_LONGITUDE,
    }
    mock_meteoswiss_client.get_station_information.assert_not_awaited()
    mock_meteoswiss_client.get_pollen_data.assert_not_awaited()


async def test_user_flow_precipitation_station_only_default(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test station default falls back to nearest non-weather station if needed."""
    precip_only = [
        st for st in load_stations() if st.station_type != StationType.WEATHER_STATION
    ]
    assert len(precip_only) == 1
    mock_meteoswiss_client.get_stations.return_value = precip_only

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "1972",
            CONF_NAME: "Anzère",
            CONF_LANGUAGE: "fr",
            CONF_LATITUDE: 46.3,
            CONF_LONGITUDE: 7.4,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "stations"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: "VSANZ",
            CONF_POLLEN_STATION_CODE: OPTION_NONE,
            CONF_WEBCAM_STATION_ID: OPTION_NONE,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_STATION_CODE] == "VSANZ"


async def test_user_flow_catalog_fetch_failures_still_proceed(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test catalog fetch errors gracefully degrade to Disabled-only options."""
    mock_meteoswiss_client.get_stations.side_effect = MeteoSwissConnectionError("down")
    mock_meteoswiss_client.get_pollen_stations.side_effect = MeteoSwissTimeoutError(
        "timeout"
    )
    mock_meteoswiss_client.get_webcam_previews.side_effect = MeteoSwissApiError(
        "boom", status=503
    )

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "8001",
            CONF_NAME: "Zürich",
            CONF_LANGUAGE: "en",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "stations"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: OPTION_NONE,
            CONF_POLLEN_STATION_CODE: OPTION_NONE,
            CONF_WEBCAM_STATION_ID: OPTION_NONE,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_duplicate_postal_code_aborts(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test duplicate normalized PLZ aborts with already_configured."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "8001",
            CONF_NAME: "Zürich Duplicate",
            CONF_LANGUAGE: "en",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("postal_code", "side_effect", "expected_errors"),
    [
        ("abc", None, {CONF_POSTAL_CODE: "invalid_postal_code"}),
        (
            "9999",
            MeteoSwissNotFoundError("not found", status=404),
            {CONF_POSTAL_CODE: "invalid_postal_code"},
        ),
        (
            "8001",
            MeteoSwissConnectionError("no network"),
            {"base": "cannot_connect"},
        ),
        (
            "8001",
            MeteoSwissTimeoutError("timed out"),
            {"base": "cannot_connect"},
        ),
        (
            "8001",
            MeteoSwissApiError("server error", status=500),
            {"base": "cannot_connect"},
        ),
        (
            "8001",
            MeteoSwissInvalidResponseError("bad json"),
            {"base": "cannot_connect"},
        ),
        (
            "8001",
            RuntimeError("unexpected"),
            {"base": "unknown"},
        ),
    ],
)
async def test_user_flow_step1_errors_and_recovery(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_setup_entry: AsyncMock,
    postal_code: str,
    side_effect: Exception | None,
    expected_errors: dict[str, str],
) -> None:
    """Test error handling and recovery in Step 1 (user)."""
    if side_effect is not None:
        mock_meteoswiss_client.get_weather.side_effect = side_effect

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: postal_code,
            CONF_NAME: DEFAULT_NAME,
            CONF_LANGUAGE: "en",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == expected_errors

    # Recover by clearing side effect and submitting valid PLZ
    mock_meteoswiss_client.get_weather.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "8001",
            CONF_NAME: DEFAULT_NAME,
            CONF_LANGUAGE: "en",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "stations"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: OPTION_NONE,
            CONF_POLLEN_STATION_CODE: OPTION_NONE,
            CONF_WEBCAM_STATION_ID: OPTION_NONE,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    ("failing_method", "side_effect", "expected_errors"),
    [
        (
            "get_station_information",
            MeteoSwissNotFoundError("station gone", status=404),
            {CONF_STATION_CODE: "station_not_found"},
        ),
        (
            "get_station_information",
            MeteoSwissError("station err"),
            {"base": "cannot_connect"},
        ),
        (
            "get_station_information",
            RuntimeError("station boom"),
            {"base": "unknown"},
        ),
        (
            "get_pollen_data",
            MeteoSwissNotFoundError("pollen gone", status=404),
            {CONF_POLLEN_STATION_CODE: "pollen_station_not_found"},
        ),
        (
            "get_pollen_data",
            MeteoSwissError("pollen err"),
            {"base": "cannot_connect"},
        ),
        (
            "get_pollen_data",
            RuntimeError("pollen boom"),
            {"base": "unknown"},
        ),
        (
            "get_webcam_previews",
            MeteoSwissError("webcam err"),
            {"base": "cannot_connect"},
        ),
        (
            "get_webcam_previews",
            RuntimeError("webcam boom"),
            {"base": "unknown"},
        ),
    ],
)
async def test_user_flow_step2_errors_and_recovery(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_setup_entry: AsyncMock,
    failing_method: str,
    side_effect: Exception,
    expected_errors: dict[str, str],
) -> None:
    """Test error handling and recovery in Step 2 (stations)."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "8001",
            CONF_NAME: DEFAULT_NAME,
            CONF_LANGUAGE: "en",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
    assert result["step_id"] == "stations"

    getattr(mock_meteoswiss_client, failing_method).side_effect = side_effect
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: DEFAULT_STATION_CODE,
            CONF_POLLEN_STATION_CODE: DEFAULT_POLLEN_CODE,
            CONF_WEBCAM_STATION_ID: DEFAULT_WEBCAM_ID,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "stations"
    assert result["errors"] == expected_errors

    # Recover
    getattr(mock_meteoswiss_client, failing_method).side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: DEFAULT_STATION_CODE,
            CONF_POLLEN_STATION_CODE: DEFAULT_POLLEN_CODE,
            CONF_WEBCAM_STATION_ID: DEFAULT_WEBCAM_ID,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_step2_webcam_not_found_and_recovery(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test webcam missing on validation returns webcam_not_found and recovers."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "8001",
            CONF_NAME: DEFAULT_NAME,
            CONF_LANGUAGE: "en",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
    assert result["step_id"] == "stations"

    original_previews = mock_meteoswiss_client.get_webcam_previews.return_value
    mock_meteoswiss_client.get_webcam_previews.return_value = WebcamPreviews(
        stations=[]
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: DEFAULT_STATION_CODE,
            CONF_POLLEN_STATION_CODE: DEFAULT_POLLEN_CODE,
            CONF_WEBCAM_STATION_ID: DEFAULT_WEBCAM_ID,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "stations"
    assert result["errors"] == {CONF_WEBCAM_STATION_ID: "webcam_not_found"}

    # Recover
    mock_meteoswiss_client.get_webcam_previews.return_value = original_previews
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: DEFAULT_STATION_CODE,
            CONF_POLLEN_STATION_CODE: DEFAULT_POLLEN_CODE,
            CONF_WEBCAM_STATION_ID: DEFAULT_WEBCAM_ID,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_reconfigure_flow_success_and_disable_stations(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test full 2-step reconfigure flow updating location and disabling stations."""
    mock_config_entry.add_to_hass(hass)

    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "8001",
            CONF_NAME: "Zürich Updated",
            CONF_LANGUAGE: "fr",
            CONF_LATITUDE: 47.38,
            CONF_LONGITUDE: 8.55,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure_stations"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: "SMA",
            CONF_POLLEN_STATION_CODE: OPTION_NONE,
            CONF_WEBCAM_STATION_ID: OPTION_NONE,
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.title == "Zürich Updated"
    assert mock_config_entry.data[CONF_LANGUAGE] == "fr"
    assert mock_config_entry.data[CONF_STATION_CODE] == "SMA"
    assert mock_config_entry.data[CONF_STATION_NAME] == "Zürich / Fluntern"
    assert CONF_POLLEN_STATION_CODE not in mock_config_entry.data
    assert CONF_WEBCAM_STATION_ID not in mock_config_entry.data


async def test_reconfigure_flow_wrong_location_aborts(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test changing PLZ during reconfigure aborts with wrong_location."""
    mock_config_entry.add_to_hass(hass)

    result = await mock_config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "3000",
            CONF_NAME: "Bern",
            CONF_LANGUAGE: "de",
            CONF_LATITUDE: 46.948,
            CONF_LONGITUDE: 7.447,
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_location"


async def test_reconfigure_flow_errors_and_recovery(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    mock_setup_entry: AsyncMock,
) -> None:
    """Test error handling and recovery in both reconfigure steps."""
    mock_config_entry.add_to_hass(hass)

    result = await mock_config_entry.start_reconfigure_flow(hass)

    # Step 1 invalid postal code format
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "not-a-plz",
            CONF_NAME: DEFAULT_NAME,
            CONF_LANGUAGE: "en",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert result["errors"] == {CONF_POSTAL_CODE: "invalid_postal_code"}

    # Step 1 transient connection failure
    mock_meteoswiss_client.get_weather.side_effect = MeteoSwissConnectionError("down")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "800100",
            CONF_NAME: DEFAULT_NAME,
            CONF_LANGUAGE: "en",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert result["errors"] == {"base": "cannot_connect"}

    # Step 1 recovery
    mock_meteoswiss_client.get_weather.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POSTAL_CODE: "800100",
            CONF_NAME: DEFAULT_NAME,
            CONF_LANGUAGE: "en",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure_stations"

    # Step 2 station failure
    mock_meteoswiss_client.get_station_information.side_effect = (
        MeteoSwissNotFoundError("gone", status=404)
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: "KLO",
            CONF_POLLEN_STATION_CODE: OPTION_NONE,
            CONF_WEBCAM_STATION_ID: OPTION_NONE,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure_stations"
    assert result["errors"] == {CONF_STATION_CODE: "station_not_found"}

    # Step 2 recovery
    mock_meteoswiss_client.get_station_information.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STATION_CODE: "KLO",
            CONF_POLLEN_STATION_CODE: OPTION_NONE,
            CONF_WEBCAM_STATION_ID: OPTION_NONE,
        },
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"


def _suggested_postal_code(schema: object) -> str | None:
    """Extract the suggested value for CONF_POSTAL_CODE from a probatio schema."""
    schema_map = getattr(schema, "schema", {})
    for key in schema_map:
        if getattr(key, "schema", None) == CONF_POSTAL_CODE:
            description = getattr(key, "description", None)
            if isinstance(description, dict):
                suggested = description.get("suggested_value")
                return str(suggested) if suggested is not None else None
    return None


async def test_user_flow_prepopulates_postal_code_in_switzerland(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
) -> None:
    """Test Step 1 pre-populates postal_code when Home coordinates are in Switzerland."""
    hass.config.latitude = DEFAULT_LATITUDE
    hass.config.longitude = DEFAULT_LONGITUDE

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert _suggested_postal_code(result["data_schema"]) == "8001"
    mock_meteoswiss_client.resolve_postal_code.assert_awaited_once_with(
        latitude=DEFAULT_LATITUDE,
        longitude=DEFAULT_LONGITUDE,
    )


async def test_user_flow_skips_postal_code_lookup_outside_switzerland(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
) -> None:
    """Test Step 1 skips reverse lookup when Home coordinates are outside Switzerland."""
    hass.config.latitude = 51.5072
    hass.config.longitude = -0.1276

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert _suggested_postal_code(result["data_schema"]) is None
    mock_meteoswiss_client.resolve_postal_code.assert_not_awaited()


@pytest.mark.parametrize(
    "exc",
    [
        MeteoSwissNotFoundError("not in CH", status=404),
        MeteoSwissConnectionError("network error"),
    ],
)
async def test_user_flow_postal_code_lookup_failure_is_non_blocking(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    exc: MeteoSwissError,
) -> None:
    """Test Step 1 still renders cleanly when postal code lookup fails."""
    hass.config.latitude = DEFAULT_LATITUDE
    hass.config.longitude = DEFAULT_LONGITUDE
    mock_meteoswiss_client.resolve_postal_code.side_effect = exc

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}
    assert _suggested_postal_code(result["data_schema"]) is None


async def test_user_flow_prepopulates_6digit_plz_for_nonzero_zusziff(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
) -> None:
    """Test Step 1 preserves full 6-digit PLZ when zusziff is not '00'."""
    hass.config.latitude = 46.0037
    hass.config.longitude = 8.9511
    mock_meteoswiss_client.resolve_postal_code.return_value = Location(
        postal_code="6900",
        plz="690002",
        name="Lugano",
        latitude=46.0037,
        longitude=8.9511,
    )

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert _suggested_postal_code(result["data_schema"]) == "690002"


async def test_reconfigure_flow_prepopulates_4digit_and_6digit_postal_codes(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test reconfigure formats *00 PLZs as 4 digits and keeps non-00 6-digit PLZs."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert _suggested_postal_code(result["data_schema"]) == "8001"

    entry_6digit = MockConfigEntry(
        domain=DOMAIN,
        title="Lugano",
        unique_id="690002",
        entry_id="01TESTMETEOSWISS6DIGIT01",
        data={
            CONF_POSTAL_CODE: "690002",
            CONF_NAME: "Lugano",
            CONF_LANGUAGE: "it",
            CONF_LATITUDE: 46.0037,
            CONF_LONGITUDE: 8.9511,
        },
    )
    entry_6digit.add_to_hass(hass)
    result_6digit = await entry_6digit.start_reconfigure_flow(hass)
    assert result_6digit["type"] is FlowResultType.FORM
    assert _suggested_postal_code(result_6digit["data_schema"]) == "690002"


def test_build_entry_data_without_cached_catalog_metadata() -> None:
    """Test _build_entry_data stores codes cleanly even if catalogs are empty."""
    flow = MeteoSwissConfigFlow()
    flow._store_location_input(
        DEFAULT_POSTAL_CODE,
        {
            CONF_NAME: DEFAULT_NAME,
            CONF_LANGUAGE: "en",
            CONF_LATITUDE: DEFAULT_LATITUDE,
            CONF_LONGITUDE: DEFAULT_LONGITUDE,
        },
    )

    data = flow._build_entry_data(
        {
            CONF_STATION_CODE: DEFAULT_STATION_CODE,
            CONF_POLLEN_STATION_CODE: DEFAULT_POLLEN_CODE,
            CONF_WEBCAM_STATION_ID: DEFAULT_WEBCAM_ID,
        }
    )

    assert data[CONF_STATION_CODE] == DEFAULT_STATION_CODE
    assert CONF_STATION_NAME not in data
    assert data[CONF_POLLEN_STATION_CODE] == DEFAULT_POLLEN_CODE
    assert CONF_POLLEN_STATION_NAME not in data
    assert data[CONF_WEBCAM_STATION_ID] == DEFAULT_WEBCAM_ID
    assert CONF_WEBCAM_STATION_NAME not in data
