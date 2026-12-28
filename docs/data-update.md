# Data Updates & Polling

The MeteoSwiss integration uses **cloud polling** (`iot_class: cloud_polling`) over Home Assistant's shared pooled `aiohttp.ClientSession` (`async_get_clientsession(hass)`).

To match each upstream MeteoSwiss publication schedule and prevent a single slow or failing endpoint from taking down unrelated entities, each configured location runs up to **four independent `DataUpdateCoordinator` instances**:

| Coordinator | Upstream Source | Polling Interval | Upstream Publication Cadence | Required |
| :--- | :--- | :---: | :--- | :---: |
| **Weather Coordinator** (`MeteoSwissWeatherCoordinator`) | MeteoSwiss App API (`plzDetail`) | **10 minutes** | Current temperature & 10-minute precipitation slots update every 10 minutes; warnings and forecasts update continuously as issued. | Yes |
| **Station Coordinator** (`MeteoSwissStationCoordinator`) | MeteoSwiss Automatic Weather Station (`stationOverview`) | **10 minutes** | SwissMetNet automatic stations publish new observations every 10 minutes (typically a few minutes past each 10-minute mark). | Optional |
| **Pollen Coordinator** (`MeteoSwissPollenCoordinator`) | MeteoSwiss OGD Pollen (`ogd-pollen` CSV) | **60 minutes** | Official MeteoSwiss OGD automatic pollen stations publish hourly aggregates (`h_now`). | Optional |
| **Webcam Coordinator** (`MeteoSwissWebcamCoordinator`) | MeteoSwiss Webcam Overview (`webcam_overview.json`) | **15 minutes** | MeteoSwiss webcam thumbnails refresh roughly every 10–15 minutes. | Optional |

---

## Failure Isolation & Availability Semantics

- **Independent Failure Domains:** Each coordinator tracks its own `last_update_success`. If the pollen feed or webcam endpoint is temporarily unreachable, only entities bound to that coordinator become `unavailable`; your main weather forecast, warnings, and weather station sensors remain available.
- **Hybrid Weather Entity Resilience:** The primary `weather` entity subscribes to the Weather Coordinator for current condition, temperature, and forecasts, and listens passively to the optional Station Coordinator for humidity, dew point, wind, and barometric pressure. If the Station Coordinator fails transiently, those enriched attributes gracefully return `None` while the `weather` entity stays **available** as long as the Weather Coordinator succeeds.
- **Clean Unavailable Logging:** All coordinators rely on Home Assistant's native `DataUpdateCoordinator` logging so transient outages log **once** on failure and **once** on recovery without flooding logs.
- **Webcam Content Deduplication:** On every 15-minute webcam poll, the `image` entity computes a SHA-256 digest of the downloaded JPEG bytes and only advances `image_last_updated` when the image bytes actually change, preventing unnecessary dashboard image reloads.

---

## Manual Refresh

If you want to force an immediate update outside the normal polling schedule, call Home Assistant's built-in `homeassistant.update_entity` action targeting any entity belonging to the coordinator you want to refresh (for example, `weather.zurich` for the Weather Coordinator or `sensor.zurich_kloten_temperature` for the Station Coordinator).
