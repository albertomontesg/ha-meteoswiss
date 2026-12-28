"""Read-only live smoke test against production MeteoSwiss APIs."""

from __future__ import annotations

import asyncio
import hashlib
import pathlib
import sys
import tempfile
from typing import Any

import aiohttp
from meteoswiss_async import (
    Language,
    MeteoSwissClient,
    find_nearest_pollen_station,
    find_nearest_station,
    haversine_distance_km,
    normalize_postal_code,
)

# Allow running directly as `.venv/bin/python scripts/live_smoke_test.py`
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from custom_components.meteoswiss.const import (  # noqa: E402
    CONF_LANGUAGE,
    CONF_NAME,
    CONF_POSTAL_CODE,
    DOMAIN,
)
from custom_components.meteoswiss.coordinator import (  # noqa: E402
    MeteoSwissPollenCoordinator,
    MeteoSwissStationCoordinator,
    MeteoSwissWeatherCoordinator,
    MeteoSwissWebcamCoordinator,
)
from homeassistant.config_entries import ConfigEntry  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402

LOCATIONS: tuple[tuple[str, str, float, float], ...] = (
    ("8001", "Zürich", 47.3769, 8.5417),
    ("3920", "Zermatt", 46.0207, 7.7491),
)


def _make_config_entry(plz: str, name: str) -> ConfigEntry[Any]:
    """Build an in-memory ConfigEntry for coordinator smoke testing."""
    return ConfigEntry(
        version=1,
        minor_version=1,
        domain=DOMAIN,
        title=name,
        data={
            CONF_POSTAL_CODE: plz,
            CONF_NAME: name,
            CONF_LANGUAGE: Language.EN.value,
        },
        source="user",
        unique_id=plz,
        discovery_keys={},
        options={},
        subentries_data=None,
    )


async def _run_smoke_test() -> None:
    """Execute read-only live checks against MeteoSwiss endpoints."""
    with tempfile.TemporaryDirectory(prefix="ha_meteoswiss_smoke_") as tmpdir:
        hass = HomeAssistant(tmpdir)
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            client = MeteoSwissClient(session=session, language=Language.EN)

            # 1. Catalog endpoints
            stations, pollen_stations, webcam_previews = await asyncio.gather(
                client.get_stations(),
                client.get_pollen_stations(),
                client.get_webcam_previews(),
            )
            assert stations, "Expected non-empty automatic weather station catalog"
            assert pollen_stations, "Expected non-empty pollen station catalog"
            assert webcam_previews.stations, "Expected non-empty webcam preview catalog"
            print(
                f"[catalogs] stations={len(stations)}, "
                f"pollen_stations={len(pollen_stations)}, "
                f"webcams={len(webcam_previews.stations)}"
            )

            # 2. Weather coordinators for 8001 (Zürich) & 3920 (Zermatt)
            for raw_plz, name, lat, lon in LOCATIONS:
                plz = normalize_postal_code(raw_plz)
                entry = _make_config_entry(plz, name)

                weather_coord = MeteoSwissWeatherCoordinator(hass, entry, client, plz)
                weather = await weather_coord._async_update_data()
                assert weather.current_weather is not None
                assert weather.forecast, f"Expected daily forecasts for {plz}"
                assert weather.graph.hourly_forecasts, (
                    f"Expected hourly forecasts for {plz}"
                )
                print(
                    f"[weather {raw_plz} {name}] "
                    f"temp={weather.current_weather.temperature}°C, "
                    f"cond={weather.current_weather.condition.value}, "
                    f"daily={len(weather.forecast)}, "
                    f"hourly={len(weather.graph.hourly_forecasts)}, "
                    f"warnings={len(weather.warnings)}"
                )

                # Nearest weather station coordinator
                nearest_station = find_nearest_station(
                    stations, latitude=lat, longitude=lon
                )
                assert nearest_station is not None
                station_coord = MeteoSwissStationCoordinator(
                    hass, entry, client, nearest_station.code, nearest_station.name
                )
                station_info = await station_coord._async_update_data()
                assert station_info.station_id == nearest_station.code
                print(
                    f"[station {raw_plz} -> {nearest_station.code} ({nearest_station.name})] "
                    f"temp={station_info.temperature}°C, "
                    f"humidity={station_info.humidity}%, "
                    f"wind={station_info.wind_speed} km/h, "
                    f"qnh={station_info.pressure_sea} hPa"
                )

                # Nearest pollen station coordinator
                nearest_pollen = find_nearest_pollen_station(
                    pollen_stations, latitude=lat, longitude=lon
                )
                assert nearest_pollen is not None
                pollen_coord = MeteoSwissPollenCoordinator(
                    hass, entry, client, nearest_pollen.code, nearest_pollen.name
                )
                pollen_data = await pollen_coord._async_update_data()
                assert pollen_data.station_code == nearest_pollen.code
                latest = pollen_data.latest
                print(
                    f"[pollen {raw_plz} -> {nearest_pollen.code} ({nearest_pollen.name})] "
                    f"rows={len(pollen_data.measurements)}, "
                    f"latest_ts={latest.timestamp.isoformat() if latest else None}"
                )

                # Nearest webcam coordinator
                nearest_cam = min(
                    webcam_previews.stations,
                    key=lambda cam: haversine_distance_km(lat, lon, cam.lat, cam.lon),
                )
                webcam_coord = MeteoSwissWebcamCoordinator(
                    hass,
                    entry,
                    client,
                    nearest_cam.station_id,
                    nearest_cam.station_name,
                )
                cam_preview = await webcam_coord._async_update_data()
                raw_bytes = cam_preview.preview_image_bytes
                assert len(raw_bytes) > 0, (
                    f"Expected non-empty JPEG bytes for webcam {nearest_cam.station_id}"
                )
                sha_prefix = hashlib.sha256(raw_bytes).hexdigest()[:12]
                print(
                    f"[webcam {raw_plz} -> {cam_preview.station_id} ({cam_preview.station_name})] "
                    f"bytes={len(raw_bytes)}, sha256={sha_prefix}..."
                )

        await hass.async_stop()
    print("LIVE SMOKE TEST PASSED")


def main() -> None:
    """Entry point for the read-only MeteoSwiss live smoke test."""
    asyncio.run(_run_smoke_test())


if __name__ == "__main__":
    main()
