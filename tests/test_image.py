"""Tests for the MeteoSwiss webcam image platform."""

from __future__ import annotations

import base64
from collections.abc import Generator
from dataclasses import replace
from datetime import timedelta
from http import HTTPStatus
from unittest.mock import AsyncMock, patch

from freezegun.api import FrozenDateTimeFactory
from meteoswiss_async import MeteoSwissConnectionError, WebcamPreviews
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    snapshot_platform,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator
from syrupy.assertion import SnapshotAssertion

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import load_webcam_previews, setup_integration


@pytest.fixture(autouse=True)
def _override_platforms() -> Generator[None]:
    """Load only the image platform with deterministic access tokens."""
    with (
        patch("custom_components.meteoswiss.PLATFORMS", [Platform.IMAGE]),
        patch(
            "homeassistant.components.image._RND.getrandbits",
            return_value=0x1234567890ABCDEF,
        ),
    ):
        yield


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_image_entity_snapshot_and_jpeg_bytes(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    hass_client: ClientSessionGenerator,
    snapshot: SnapshotAssertion,
) -> None:
    """Test webcam image entity state snapshot and JPEG HTTP bytes."""
    await setup_integration(hass, mock_config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)

    state = hass.states.get("image.bivio_biv_webcam_preview")
    assert state is not None
    assert state.state == "2026-12-28T17:15:00+00:00"

    client = await hass_client()
    resp = await client.get(state.attributes["entity_picture"])
    assert resp.status == HTTPStatus.OK
    assert resp.content_type == "image/jpeg"
    expected_bytes = load_webcam_previews().stations[0].preview_image_bytes
    assert await resp.read() == expected_bytes


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_image_entity_digest_deduplication(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    hass_client: ClientSessionGenerator,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test unchanged bytes do not bump image_last_updated while updated bytes do."""
    await setup_integration(hass, mock_config_entry)

    webcam_coord = mock_config_entry.runtime_data.webcam_coordinator
    assert webcam_coord is not None

    initial_state = hass.states.get("image.bivio_biv_webcam_preview")
    assert initial_state is not None
    initial_ts = initial_state.state
    assert initial_ts == "2026-12-28T17:15:00+00:00"

    # Advance time and refresh with IDENTICAL bytes -> timestamp must NOT change
    freezer.tick(timedelta(minutes=15))
    await webcam_coord.async_refresh()
    await hass.async_block_till_done()

    same_state = hass.states.get("image.bivio_biv_webcam_preview")
    assert same_state is not None
    assert same_state.state == initial_ts

    # Advance time and refresh with NEW bytes -> timestamp MUST change and new bytes served
    freezer.tick(timedelta(minutes=15))
    new_bytes = b"\xff\xd8\xff\xe0NEW_JPEG_FRAME\xff\xd9"
    original_cam = load_webcam_previews().stations[0]
    updated_cam = replace(
        original_cam,
        preview_base64=base64.b64encode(new_bytes).decode("ascii"),
    )
    mock_meteoswiss_client.get_webcam_previews.return_value = WebcamPreviews(
        stations=[updated_cam]
    )
    await webcam_coord.async_refresh()
    await hass.async_block_till_done()

    updated_state = hass.states.get("image.bivio_biv_webcam_preview")
    assert updated_state is not None
    assert updated_state.state == "2026-12-28T17:45:00+00:00"

    client = await hass_client()
    resp = await client.get(updated_state.attributes["entity_picture"])
    assert resp.status == HTTPStatus.OK
    assert await resp.read() == new_bytes


async def test_image_platform_skipped_when_no_webcam_configured(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry_minimal: MockConfigEntry,
) -> None:
    """Test no image entities are created when webcam is disabled."""
    await setup_integration(hass, mock_config_entry_minimal)

    entries = er.async_entries_for_config_entry(
        entity_registry, mock_config_entry_minimal.entry_id
    )
    assert entries == []


@pytest.mark.freeze_time("2026-12-28T17:15:00+00:00")
async def test_image_entity_startup_failure_and_recovery(
    hass: HomeAssistant,
    mock_meteoswiss_client: AsyncMock,
    mock_config_entry: MockConfigEntry,
    hass_client: ClientSessionGenerator,
) -> None:
    """Test webcam image entity starts unavailable when initial fetch fails and recovers."""
    mock_meteoswiss_client.get_webcam_previews.side_effect = MeteoSwissConnectionError(
        "webcam endpoint offline"
    )
    await setup_integration(hass, mock_config_entry)

    state = hass.states.get("image.bivio_biv_webcam_preview")
    assert state is not None
    assert state.state == "unavailable"

    mock_meteoswiss_client.get_webcam_previews.side_effect = None
    webcam_coord = mock_config_entry.runtime_data.webcam_coordinator
    assert webcam_coord is not None
    await webcam_coord.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get("image.bivio_biv_webcam_preview")
    assert state is not None
    assert state.state == "2026-12-28T17:15:00+00:00"
    client = await hass_client()
    resp = await client.get(state.attributes["entity_picture"])
    assert resp.status == HTTPStatus.OK
    assert await resp.read() == load_webcam_previews().stations[0].preview_image_bytes
