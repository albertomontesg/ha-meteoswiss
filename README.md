# MeteoSwiss for Home Assistant

[![CI](https://github.com/albertomontesg/ha-meteoswiss/actions/workflows/ci.yml/badge.svg)](https://github.com/albertomontesg/ha-meteoswiss/actions/workflows/ci.yml)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![Quality Scale: Platinum](https://img.shields.io/badge/Quality%20Scale-Platinum-e5e4e2.svg)](custom_components/meteoswiss/quality_scale.yaml)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=albertomontesg&repository=ha-meteoswiss&category=integration)

**MeteoSwiss** (`meteoswiss`) is a HACS-compatible Home Assistant custom integration providing hyper-local Swiss weather forecasts, natural-hazard warnings, live automatic weather station observations, official Open Government Data (OGD) hourly pollen measurements, and live MeteoSwiss webcam previews — powered by [`meteoswiss-async`](https://github.com/albertomontesg/meteoswiss-async).

Engineered to **Home Assistant Core Platinum Integration Quality Scale** standards, the integration isolates each upstream data source into an independent coordinator, dynamically filters station entities by hardware capability, provides full 4-language Swiss localization (`en`, `de`, `fr`, `it`), and supports seamless in-place reconfiguration with automatic stale-device cleanup.

---

## Key Highlights

- **Four MeteoSwiss Data Surfaces in One Integration:**
  1. **Postal-Code Weather & Forecasts (`plzDetail`):** Altitude-adjusted current conditions, daily and hourly forecasts (`WeatherEntity` with `FORECAST_DAILY | FORECAST_HOURLY`), 10-minute precipitation intensity, sunrise/sunset timestamps, and Swiss natural-hazard warnings (levels 1–5 across all 12 hazard categories).
  2. **Automatic Weather Stations (`messnetz-automatisch` + `stationOverview`):** Live 10-minute observations (temperature, dew point, humidity, wind speed/gust/direction, QNH/QFF/QFE barometric pressure, 10-minute precipitation, sunshine duration, global radiation, and mountain new/total snow depth) that also enrich the location `weather` entity with live humidity, dew point, wind, and pressure.
  3. **Official MeteoSwiss OGD Pollen Network (`ogd-pollen`):** Hourly pollen concentration (`No./m³`) for alder, birch, hazel, beech, ash, oak, and grasses.
  4. **Live MeteoSwiss Webcams (`webcam_overview.json`):** Native `image` entity serving JPEG webcam previews with SHA-256 content deduplication to avoid unnecessary frontend reloads.
- **Zero-Friction 2-Step Setup & Reconfiguration:** Enter any 4-digit or 6-digit Swiss postal code (PLZ); Home Assistant automatically ranks and pre-selects the nearest weather station, pollen station, and webcam with distances in kilometres — and every optional source can be swapped or disabled at any time via **Reconfigure**.
- **Failure Isolation & Self-Healing Repairs:** Four independent `DataUpdateCoordinator` instances poll each upstream feed at its natural cadence (10 min / 10 min / 60 min / 15 min). If an optional station fails transiently, your main weather forecast stays available; if a station or webcam is retired (HTTP 404), Home Assistant raises a translated Repair issue guiding you to reconfigure.
- **Actionable Services (`SupportsResponse.ONLY`):** Query full localized warning bulletins (including links and outlook flags) via `meteoswiss.get_warnings` or retrieve the complete 10-minute and hourly precipitation series via `meteoswiss.get_precipitation_forecast`.
- **Full Swiss Multilingual Support:** Native translations in **English**, **Swiss German** (`de`), **Swiss French** (`fr`), and **Swiss Italian** (`it`) using official MeteoSwiss danger-scale and botanical terminology.

---

## Documentation

| Guide | Covers |
| :--- | :--- |
| [Installation, Parameters & Removal](docs/installation.md) | Prerequisites, HACS & manual setup, configuration parameters, reconfiguration, and clean removal |
| [Supported Data Sources](docs/supported-data-sources.md) | Swiss postal codes (PLZ), automatic weather station network, OGD pollen network, and MeteoSwiss webcams |
| [Supported Functions & Entity Reference](docs/supported-functions.md) | Complete device topology, entity tables, dynamic capability gating, and disabled-by-default entities |
| [Service Actions](docs/actions.md) | `meteoswiss.get_warnings` and `meteoswiss.get_precipitation_forecast` parameters, response schemas, and YAML examples |
| [Data Updates & Polling](docs/data-update.md) | Coordinator polling intervals, failure isolation, upstream publication cadence, and webcam digest caching |
| [Examples & Use Cases](docs/examples-and-use-cases.md) | Weather/pollen/warning dashboard cards, severe hazard notifications, and 10-minute rain alert automations |
| [Troubleshooting](docs/troubleshooting.md) | Repair issues, diagnostics export, debug logging, and common error resolution |
| [Known Limitations](docs/known-limitations.md) | Unofficial App API caveats, altitude differences, seasonal pollen values, and lowland snow sensors |

---

## Quick Installation (HACS)

1. Open **HACS** → **Integrations** → `⋮` (top right) → **Custom repositories**.
2. Add repository URL `https://github.com/albertomontesg/ha-meteoswiss` with category **Integration**.
3. Download **MeteoSwiss** and restart Home Assistant.
4. Go to **Settings → Devices & Services → Add Integration → MeteoSwiss**, enter your Swiss postal code (e.g. `8001`), and confirm the suggested nearby weather station, pollen station, and webcam.

---

## Data Attribution

Meteorological and pollen observations are provided by the **Federal Office of Meteorology and Climatology MeteoSwiss** (*Source: MeteoSwiss* / *Quelle: Bundesamt für Meteorologie und Klimatologie MeteoSchweiz* / *Source : Office fédéral de météorologie et de climatologie MétéoSuisse* / *Fonte: Ufficio federale di meteorologia e climatologia MeteoSvizzera*).

- Official Open Government Data (OGD) pollen and station catalog feeds are published under the [MeteoSwiss Open Government Data Terms of Use](https://www.meteoswiss.admin.ch/services-and-publications/service/open-data.html).
- This integration is an independent community project and is not affiliated with or endorsed by MeteoSwiss.

---

## Development & Quality Gates

```bash
ruff check custom_components/meteoswiss tests/ scripts/
ruff format --check custom_components/meteoswiss tests/ scripts/
mypy --strict custom_components/meteoswiss
python3 scripts/sync_translations.py --check
pytest tests/ --cov=custom_components/meteoswiss --cov-report=term-missing --cov-fail-under=95
pytest tests/test_config_flow.py --cov=custom_components.meteoswiss.config_flow --cov-report=term-missing --cov-fail-under=100
```

## License

MIT — see [LICENSE](LICENSE).
