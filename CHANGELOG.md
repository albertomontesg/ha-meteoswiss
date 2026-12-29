# Changelog

All notable changes to `ha-meteoswiss` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-29

First stable Platinum-grade release of **MeteoSwiss for Home Assistant**.

### Breaking Changes (Pre-1.0.0 Contract Corrections)
- **`precipitation_next_10m` sensor (`sensor.<location>_precipitation_next_10_minutes`)**: Switched `device_class` from `precipitation` (`mm`) to `precipitation_intensity` (`mm/h`) and renamed extra state attributes from `min_mm`/`max_mm` to `min_mm_h`/`max_mm_h` to accurately match MeteoSwiss's `mm/h` 10-minute precipitation intensity series. *(Home Assistant's **Tools → Statistics** page will offer a one-click unit update for existing installations.)*
- **`meteoswiss.get_precipitation_forecast` action**: Renamed 10-minute point keys from `mean_mm`/`min_mm`/`max_mm` to `mean_mm_h`/`min_mm_h`/`max_mm_h` and added explicit `"unit": "mm/h"` and `"hourly_unit": "mm"` fields.

### Fixed
- **Upcoming-only weather forecasts**: Filtered out past hours (before the current UTC hour) in `_async_forecast_hourly` and past days in `_async_forecast_daily` so Weather Forecast cards and tile features always start with current and upcoming slots instead of overnight history.
- **Parallel & non-blocking startup**: Refreshed the required Weather Coordinator concurrently with optional Station, Pollen, and Webcam coordinators using non-blocking `async_refresh()` on optional feeds — cutting startup latency well below Home Assistant's 10-second threshold and ensuring transient pollen/webcam outages never block `weather.*` startup.

### Added
- **HTTP 429 rate-limit backoff**: Explicit `MeteoSwissRateLimitError` handling passing `retry_after` into Home Assistant's `UpdateFailed(retry_after=...)` with 4-language `rate_limited` exception translations.
- **Client `User-Agent` & debug logging**: Sends `HomeAssistant-MeteoSwiss/1.0.0` via `meteoswiss-async` 1.0.0 and declares `"loggers": ["meteoswiss_async"]` in `manifest.json` so Home Assistant's UI debug logging toggle captures library logs.
- **Multi-locality Swiss PLZ precision**: Preserves non-`00` 6-digit `zusziff` codes when auto-detecting home postal codes and displays clean 4-digit codes during Reconfigure Step 1 when `zusziff == "00"`.
- **Display precision**: Explicit `suggested_display_precision` across all numeric location, station, and pollen sensors.
- **100% branch coverage & release engineering**: Enabled `branch = true` coverage enforcement at 100%, added `CHANGELOG.md`, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, GitHub issue templates, Dependabot config, and automated tag/version validation in `.github/workflows/release.yml`.

## [0.2.0] - 2026-12-29

### Added
- Automatic Swiss postal code (PLZ) pre-population during Config Flow Step 1 using `meteoswiss-async==1.0.0` (`MeteoSwissClient.resolve_postal_code()` via swisstopo polygons) with a Swiss bounding-box guard and non-blocking fallback.
- Upgraded dependency to `meteoswiss-async==1.0.0` (including the 6× hourly precipitation fix in `Graph.hourly_forecasts`).

## [0.1.1] - 2026-12-29

### Changed
- Pinned `meteoswiss-async==0.2.0` directly from PyPI in `manifest.json` and CI, completing Bronze `dependency-transparency`.

## [0.1.0] - 2026-12-28

### Added
- Initial Platinum-grade HACS / Marketplace custom integration exposing all 4 MeteoSwiss data surfaces (PLZ weather/forecasts/warnings, automatic weather stations, OGD hourly pollen, and webcam previews), 4-language Swiss translations (`en`, `de`, `fr`, `it`), 2-step Config & Reconfigure flows, `meteoswiss.get_warnings` and `meteoswiss.get_precipitation_forecast` response actions, diagnostics redaction, repair issues, stale-device cleanup, brand assets, and full documentation.
