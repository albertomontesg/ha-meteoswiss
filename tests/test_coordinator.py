"""Tests for MeteoSwiss DataUpdateCoordinators and 404 repair issues."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import AsyncMock

from meteoswiss_async import (
    MeteoSwissApiError,
    MeteoSwissConnectionError,
    MeteoSwissError,
    MeteoSwissInvalidResponseError,
    MeteoSwissNotFoundError,
    MeteoSwissRateLimitError,
    MeteoSwissTimeoutError,
    WebcamPreviews,
)
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.meteoswiss.const import (
    DOMAIN,
    ISSUE_POLLEN_STATION_NOT_FOUND,
    ISSUE_STATION_NOT_FOUND,
    ISSUE_WEBCAM_NOT_FOUND,
)
from custom_components.meteoswiss.coordinator import (
    MeteoSwissPollenCoordinator,
    MeteoSwissStationCoordinator,
    MeteoSwissWeatherCoordinator,
    MeteoSwissWebcamCoordinator,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import UpdateFailed

from . import (
    DEFAULT_POLLEN_CODE,
    DEFAULT_POLLEN_NAME,
    DEFAULT_POSTAL_CODE,
    DEFAULT_STATION_CODE,
    DEFAULT_STATION_NAME,
    DEFAULT_WEBCAM_ID,
    DEFAULT_WEBCAM_NAME,
)


async def test_weather_coordinator_success(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_meteoswiss_client: AsyncMock,
) -> None:
    """Test weather coordinator successfully fetches Weather data."""
    mock_config_entry.add_to_hass(hass)
    coordinator = MeteoSwissWeatherCoordinator(
        hass, mock_config_entry, mock_meteoswiss_client, DEFAULT_POSTAL_CODE
    )

    await coordinator.async_refresh()

    assert coordinator.last_update_success is True
    assert coordinator.data is not None
    assert coordinator.data.current_weather.temperature == 9.2
    mock_meteoswiss_client.get_weather.assert_awaited_once_with(
        postal_code=DEFAULT_POSTAL_CODE
    )


@pytest.mark.parametrize(
    ("exc", "expected_key", "expected_placeholders", "expected_retry_after"),
    [
        (
            MeteoSwissTimeoutError("request timed out"),
            "timeout",
            {"error": "request timed out"},
            None,
        ),
        (
            MeteoSwissConnectionError("dns failure"),
            "cannot_connect",
            {"error": "dns failure"},
            None,
        ),
        (
            MeteoSwissNotFoundError("not found", status=404),
            "not_found",
            {"resource": DEFAULT_POSTAL_CODE},
            None,
        ),
        (
            MeteoSwissRateLimitError(
                "too many requests", status=429, retry_after=120.0
            ),
            "rate_limited",
            {"retry_after": "120"},
            120.0,
        ),
        (
            MeteoSwissRateLimitError("too many requests", status=429, retry_after=None),
            "rate_limited",
            {"retry_after": "60"},
            None,
        ),
        (
            MeteoSwissApiError("server error", status=502),
            "api_error",
            {"status": "502"},
            None,
        ),
        (
            MeteoSwissApiError("unknown status", status=None),
            "api_error",
            {"status": "unknown"},
            None,
        ),
        (
            MeteoSwissInvalidResponseError("malformed json"),
            "invalid_response",
            {"error": "malformed json"},
            None,
        ),
        (
            MeteoSwissError("generic meteoswiss error"),
            "cannot_connect",
            {"error": "generic meteoswiss error"},
            None,
        ),
    ],
)
async def test_weather_coordinator_translated_update_failed(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_meteoswiss_client: AsyncMock,
    exc: MeteoSwissError,
    expected_key: str,
    expected_placeholders: dict[str, str],
    expected_retry_after: float | None,
) -> None:
    """Test MeteoSwissError subtypes translate to UpdateFailed with translations."""
    mock_config_entry.add_to_hass(hass)
    mock_meteoswiss_client.get_weather.side_effect = exc
    coordinator = MeteoSwissWeatherCoordinator(
        hass, mock_config_entry, mock_meteoswiss_client, DEFAULT_POSTAL_CODE
    )

    with pytest.raises(UpdateFailed) as err_info:
        await coordinator._async_update_data()

    err = err_info.value
    assert err.translation_domain == DOMAIN
    assert err.translation_key == expected_key
    assert err.translation_placeholders == expected_placeholders
    assert err.retry_after == expected_retry_after


async def test_station_coordinator_404_creates_and_clears_repair_issue(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_meteoswiss_client: AsyncMock,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Test 404 on station coordinator creates a repair issue and clears on recovery."""
    mock_config_entry.add_to_hass(hass)
    coordinator = MeteoSwissStationCoordinator(
        hass,
        mock_config_entry,
        mock_meteoswiss_client,
        DEFAULT_STATION_CODE,
        DEFAULT_STATION_NAME,
    )

    # First transient non-404 error must NOT create a repair issue
    mock_meteoswiss_client.get_station_information.side_effect = MeteoSwissTimeoutError(
        "slow"
    )
    await coordinator.async_refresh()
    assert coordinator.last_update_success is False
    assert (
        issue_registry.async_get_issue(DOMAIN, coordinator.not_found_issue_id) is None
    )

    # Now 404 creates the repair issue
    mock_meteoswiss_client.get_station_information.side_effect = (
        MeteoSwissNotFoundError("station missing", status=404)
    )
    await coordinator.async_refresh()
    assert coordinator.last_update_success is False
    issue = issue_registry.async_get_issue(DOMAIN, coordinator.not_found_issue_id)
    assert issue is not None
    assert issue.translation_key == ISSUE_STATION_NOT_FOUND
    assert issue.translation_placeholders == {
        "name": DEFAULT_STATION_NAME,
        "code": DEFAULT_STATION_CODE,
    }
    assert issue.severity == ir.IssueSeverity.WARNING
    assert issue.is_fixable is False

    # Recovery clears the issue automatically
    mock_meteoswiss_client.get_station_information.side_effect = None
    await coordinator.async_refresh()
    assert coordinator.last_update_success is True
    assert coordinator.data is not None
    assert coordinator.data.station_id == DEFAULT_STATION_CODE
    assert (
        issue_registry.async_get_issue(DOMAIN, coordinator.not_found_issue_id) is None
    )


async def test_pollen_coordinator_404_creates_and_clears_repair_issue(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_meteoswiss_client: AsyncMock,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Test 404 on pollen coordinator creates a repair issue and clears on recovery."""
    mock_config_entry.add_to_hass(hass)
    coordinator = MeteoSwissPollenCoordinator(
        hass,
        mock_config_entry,
        mock_meteoswiss_client,
        DEFAULT_POLLEN_CODE,
        DEFAULT_POLLEN_NAME,
    )

    mock_meteoswiss_client.get_pollen_data.side_effect = MeteoSwissNotFoundError(
        "pollen missing", status=404
    )
    await coordinator.async_refresh()
    assert coordinator.last_update_success is False
    issue = issue_registry.async_get_issue(DOMAIN, coordinator.not_found_issue_id)
    assert issue is not None
    assert issue.translation_key == ISSUE_POLLEN_STATION_NOT_FOUND
    assert issue.translation_placeholders == {
        "name": DEFAULT_POLLEN_NAME,
        "code": DEFAULT_POLLEN_CODE,
    }

    mock_meteoswiss_client.get_pollen_data.side_effect = None
    await coordinator.async_refresh()
    assert coordinator.last_update_success is True
    assert coordinator.data is not None
    assert (
        issue_registry.async_get_issue(DOMAIN, coordinator.not_found_issue_id) is None
    )


async def test_webcam_coordinator_missing_station_creates_and_clears_repair_issue(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_meteoswiss_client: AsyncMock,
    issue_registry: ir.IssueRegistry,
) -> None:
    """Test missing webcam in overview creates a repair issue and clears on recovery."""
    mock_config_entry.add_to_hass(hass)
    coordinator = MeteoSwissWebcamCoordinator(
        hass,
        mock_config_entry,
        mock_meteoswiss_client,
        DEFAULT_WEBCAM_ID,
        DEFAULT_WEBCAM_NAME,
    )

    original_previews = mock_meteoswiss_client.get_webcam_previews.return_value
    mock_meteoswiss_client.get_webcam_previews.return_value = WebcamPreviews(
        stations=[]
    )
    await coordinator.async_refresh()
    assert coordinator.last_update_success is False
    issue = issue_registry.async_get_issue(DOMAIN, coordinator.not_found_issue_id)
    assert issue is not None
    assert issue.translation_key == ISSUE_WEBCAM_NOT_FOUND
    assert issue.translation_placeholders == {
        "name": DEFAULT_WEBCAM_NAME,
        "code": DEFAULT_WEBCAM_ID,
    }

    other_webcam = replace(original_previews.stations[0], station_id="OTHER")
    mock_meteoswiss_client.get_webcam_previews.return_value = WebcamPreviews(
        stations=[other_webcam, *original_previews.stations]
    )
    await coordinator.async_refresh()
    assert coordinator.last_update_success is True
    assert coordinator.data is not None
    assert coordinator.data.station_id == DEFAULT_WEBCAM_ID
    assert (
        issue_registry.async_get_issue(DOMAIN, coordinator.not_found_issue_id) is None
    )
