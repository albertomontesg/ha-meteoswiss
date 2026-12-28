# Supported Data Sources

The MeteoSwiss integration connects to four official MeteoSwiss public data surfaces via [`meteoswiss-async`](https://github.com/albertomontesg/meteoswiss-async). No account or API key is required.

## 1. Swiss Postal-Code Weather & Warnings (`plzDetail`)

- **Coverage:** All valid Swiss postal codes (4-digit PLZ such as `8001` or 6-digit PLZ such as `800100`, automatically normalized).
- **Data Provided:**
  - Altitude-adjusted current temperature and weather condition symbol matching the official MeteoSwiss mobile app.
  - Multi-day daily forecasts (min/max temperature, precipitation, weather condition).
  - High-resolution hourly forecasts (temperature, min temperature, precipitation, precipitation probability, wind speed, wind gusts, wind direction, weather condition).
  - 10-minute precipitation intensity forecast (mean, min, and max in `mm`).
  - Upcoming sunrise and sunset timestamps.
  - Official Swiss natural-hazard warnings across all **12 hazard types** (wind, thunderstorm, rain, snow, slippery roads, frost, thaw, heat wave, avalanche, earthquake, forest fire, and flood) using the 5-level Swiss danger scale (`Level 1` to `Level 5`), localized in `de`, `fr`, `it`, or `en`.

## 2. Automatic Weather Stations (`messnetz-automatisch` + `stationOverview`)

- **Coverage:** Over 150 SwissMetNet and partner automatic meteorological stations across Switzerland (lowland, valley, lake, and high-alpine stations such as Zürich / Kloten `KLO`, Bern / Zollikofen `BER`, Genève / Cointrin `GVE`, Lugano `LUG`, Jungfraujoch `JUN`, Säntis `SAE`, and Zermatt `ZER`).
- **Capability-Aware Metadata:** Each station's measurement capabilities (`temperature`, `dew_point`, `humidity`, `wind`, `pressure`, `precipitation`, `sunshine`, `global_radiation`, `snow`) are retrieved from the official MeteoSwiss station catalog so the integration only creates sensors supported by that physical station.
- **Data Provided:** Live 10-minute observations plus enrichment of the location `weather` entity (`humidity`, `dew_point`, `wind_speed`, `wind_gust_speed`, `wind_bearing`, and `pressure`).

## 3. Official MeteoSwiss OGD Pollen Network (`ogd-pollen`)

- **Coverage:** Official MeteoSwiss automatic and manual pollen monitoring stations across Switzerland (including Zürich `PZH`, Bern `PBE`, Basel `PBS`, Genève `PGE`, Lausanne `PLS`, Lugano `PLU`, Locarno `PLO`, Lucerne `PLZ`, Buchs `PBU`, Münsterlingen `PMU`, Neuchâtel `PNE`, Visp `PVI`, and others published in the OGD station inventory).
- **Data Provided:** Official hourly pollen concentration (`No./m³`, grains per cubic metre) for the 7 primary Swiss allergens:
  - Alder (*Erle / Aulne / Ontano*)
  - Birch (*Birke / Bouleau / Betulla*)
  - Hazel (*Hasel / Noisetier / Nocciolo*)
  - Beech (*Buche / Hêtre / Faggio*)
  - Ash (*Esche / Frêne / Frassino*)
  - Oak (*Eiche / Chêne / Quercia*)
  - Grasses (*Gräser / Graminées / Graminacee*)
- **Source & Attribution:** Published via MeteoSwiss Open Government Data (*Source: Federal Office of Meteorology and Climatology MeteoSwiss*).

## 4. MeteoSwiss Webcams (`webcam_overview.json`)

- **Coverage:** Public MeteoSwiss meteorological webcams across Switzerland (alpine passes, peaks, valleys, and stations such as Bivio, Jungfraujoch, Säntis, Weissfluhjoch, Cimetta, and others listed in the MeteoSwiss webcam overview).
- **Data Provided:** Live JPEG preview thumbnails exposed as a native Home Assistant `image` entity.

---

## Device Hierarchy

Each configured Swiss location creates up to **four Home Assistant service devices** (`DeviceEntryType.SERVICE`), with optional station and webcam devices linked back to the primary location device via `via_device`:

| Device | Required | Device Identifier | Linked Via |
| :--- | :---: | :--- | :--- |
| **Location / Forecast** (e.g., `MeteoSwiss 8001 Zürich`) | Yes | `location_<plz>` | — |
| **Automatic Weather Station** (e.g., `Zürich / Kloten (KLO)`) | Optional | `station_<plz>_<code>` | Location device |
| **Pollen Station** (e.g., `Zürich (PZH)`) | Optional | `pollen_<plz>_<code>` | Location device |
| **Webcam** (e.g., `Bivio (BIV)`) | Optional | `webcam_<plz>_<station_id>` | Location device |
