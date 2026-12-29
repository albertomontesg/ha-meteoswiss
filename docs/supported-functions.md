# Supported Functions & Entity Reference

The MeteoSwiss integration exposes entities across four Home Assistant platforms (`weather`, `binary_sensor`, `sensor`, and `image`) plus two domain service actions (`meteoswiss.get_warnings` and `meteoswiss.get_precipitation_forecast`). All entities use `has_entity_name = True` so entity names automatically compose cleanly with their parent device name.

---

## Device 1: Location / Forecast

Always created for every configured Swiss postal code (PLZ).

### Weather Entity (`weather`)

| Entity | Features | Native Units | Notes |
| :--- | :--- | :--- | :--- |
| Primary weather entity (device name) | `FORECAST_DAILY` \| `FORECAST_HOURLY` | `°C`, `hPa`, `km/h`, `mm` | Current condition and altitude-adjusted temperature come from the postal-code forecast (`plzDetail`). When an Automatic Weather Station is configured and healthy, `humidity`, `dew_point`, `wind_speed`, `wind_gust_speed`, `wind_bearing`, and `pressure` (QNH with fallback to QFF) are enriched live from the station. If the station fails transiently, enriched properties return `None` while the `weather` entity remains **available**. |

### Binary Sensor & Sensors (`binary_sensor`, `sensor`)

| Platform | Translation Key | Device Class | Unit / Options | State Class | Default Enabled | Category |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| `binary_sensor` | `weather_warning` | `safety` | `on` / `off` | — | Yes | — |
| `sensor` | `highest_warning_level` | `enum` | `none`, `level_1`..`level_5` | — | Yes | — |
| `sensor` | `active_warnings` | — | count (attrs: active hazards & summary) | `measurement` | Yes | — |
| `sensor` | `precipitation_next_10m` | `precipitation_intensity` | `mm/h` (attrs: `min_mm_h`, `max_mm_h`) | `measurement` | Yes | — |
| `sensor` | `next_sunrise` | `timestamp` | UTC timestamp | — | No | — |
| `sensor` | `next_sunset` | `timestamp` | UTC timestamp | — | No | — |
| `sensor` | `weather_last_update` | `timestamp` | UTC timestamp | — | No | `diagnostic` |

### Per-Hazard Warning Sensors (`sensor` × 12, Disabled by Default)

Enable any of the 12 dedicated hazard sensors in **Settings → Devices & Services → MeteoSwiss → Entities** to build hazard-specific dashboards or automations. Each sensor uses `SensorDeviceClass.ENUM` with options `none`, `level_1`, `level_2`, `level_3`, `level_4`, and `level_5`, and exposes extra state attributes (`valid_from`, `valid_to`, `outlook`, `text`, `links`) whenever that hazard is active:

| Translation Key | English Name | Swiss Hazard Category |
| :--- | :--- | :--- |
| `warning_wind` | Wind warning | Wind / Storm gusts |
| `warning_thunderstorm` | Thunderstorm warning | Thunderstorms |
| `warning_rain` | Rain warning | Heavy / persistent rain |
| `warning_snow` | Snow warning | Heavy snowfall |
| `warning_slippery_roads` | Slippery roads warning | Black ice / icy roads |
| `warning_frost` | Frost warning | Freezing temperatures |
| `warning_thaw` | Thaw warning | Rapid snowmelt / thaw |
| `warning_heat_wave` | Heat wave warning | Heat wave |
| `warning_avalanche` | Avalanche warning | Avalanche bulletin (SLF) |
| `warning_earthquake` | Earthquake warning | Seismic activity (SED) |
| `warning_forest_fire` | Forest fire warning | Wildfire risk |
| `warning_flood` | Flood warning | River / lake flooding (FOEN) |

---

## Device 2: Automatic Weather Station (Optional)

Created when an automatic weather station is selected during setup or reconfiguration. Entities are **dynamically filtered** against the station's reported capabilities (`Station.measurements`) so stations without snow or solar-radiation hardware never create permanently `unknown` entities.

| Platform | Translation Key | Device Class | Unit / Options | State Class | Default Enabled | Category |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| `sensor` | `temperature` | `temperature` | `°C` | `measurement` | Yes | — |
| `sensor` | `dew_point` | `temperature` | `°C` | `measurement` | Yes | — |
| `sensor` | `humidity` | `humidity` | `%` | `measurement` | Yes | — |
| `sensor` | `wind_speed` | `wind_speed` | `km/h` | `measurement` | Yes | — |
| `sensor` | `wind_gust` | `wind_speed` | `km/h` | `measurement` | Yes | — |
| `sensor` | `wind_direction` | `wind_direction` | `°` | `measurement_angle` | Yes | — |
| `sensor` | `wind_cardinal_direction` | `enum` | 16 compass points (`n`..`nnw`) | — | No | — |
| `sensor` | `pressure_sea` | `atmospheric_pressure` | `hPa` (QNH) | `measurement` | Yes | — |
| `sensor` | `pressure_standard` | `atmospheric_pressure` | `hPa` (QFF) | `measurement` | No | — |
| `sensor` | `pressure_station` | `atmospheric_pressure` | `hPa` (QFE) | `measurement` | No | — |
| `sensor` | `precipitation` | `precipitation` | `mm` (10-min sum) | `measurement` | Yes | — |
| `sensor` | `sunshine` | `duration` | `min` (10-min sum) | `measurement` | Yes | — |
| `sensor` | `global_radiation` | `irradiance` | `W/m²` | `measurement` | Yes | — |
| `sensor` | `snow_new` | `distance` | `cm` (mountain stations) | `measurement` | Yes | — |
| `sensor` | `snow_total` | `distance` | `cm` (mountain stations) | `measurement` | Yes | — |
| `sensor` | `station_measurement_time` | `timestamp` | UTC timestamp | — | No | `diagnostic` |

---

## Device 3: Pollen Station (Optional)

Created when a MeteoSwiss OGD pollen station is selected during setup or reconfiguration.

| Platform | Translation Key | Device Class | Unit | State Class | Default Enabled | Category |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| `sensor` | `pollen_alder` | — | `No./m³` | `measurement` | Yes | — |
| `sensor` | `pollen_birch` | — | `No./m³` | `measurement` | Yes | — |
| `sensor` | `pollen_hazel` | — | `No./m³` | `measurement` | Yes | — |
| `sensor` | `pollen_beech` | — | `No./m³` | `measurement` | Yes | — |
| `sensor` | `pollen_ash` | — | `No./m³` | `measurement` | Yes | — |
| `sensor` | `pollen_oak` | — | `No./m³` | `measurement` | Yes | — |
| `sensor` | `pollen_grasses` | — | `No./m³` | `measurement` | Yes | — |
| `sensor` | `pollen_measurement_time` | `timestamp` | UTC timestamp | — | No | `diagnostic` |

---

## Device 4: Webcam (Optional)

Created when a MeteoSwiss webcam is selected during setup or reconfiguration.

| Platform | Translation Key | Content Type | Default Enabled | Notes |
| :--- | :--- | :--- | :---: | :--- |
| `image` | `webcam_preview` | `image/jpeg` | Yes | Updates `image_last_updated` only when the SHA-256 hash of the downloaded JPEG bytes changes. |

---

## Additional Capabilities

- **Diagnostics Download:** Available via **Settings → Devices & Services → MeteoSwiss → `⋮` → Download diagnostics**. Redacts personal coordinates (`latitude`, `longitude`) and `postal_code`, and reports webcam byte size + SHA-256 digest rather than raw binary image payloads.
- **Repair Issues:** Automatically creates a translated Repair issue if a configured weather station, pollen station, or webcam returns HTTP 404 from MeteoSwiss, and automatically clears the issue once the source recovers or is reconfigured.
- **Stale Device Cleanup:** Swapping or disabling optional stations or webcams via **Reconfigure** removes orphaned devices automatically on reload, and unused devices can also be removed manually in the UI.
