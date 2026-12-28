# Known Limitations

## Unofficial MeteoSwiss App API Endpoints

While the pollen network (`ogd-pollen`) and automatic weather station catalogs are published via official **MeteoSwiss Open Government Data (OGD)**, the postal-code forecast, natural-hazard warning (`plzDetail`), station overview (`stationOverview`), and webcam preview (`webcam_overview.json`) endpoints originate from the public MeteoSwiss mobile application backend (`app-prod-ws.meteoswiss-app.ch`).

- These App API endpoints are publicly accessible without authentication, but MeteoSwiss does not publish a formal stability SLA for them.
- Upstream schema changes may require updating the underlying [`meteoswiss-async`](https://github.com/albertomontesg/meteoswiss-async) client library.

## Temperature Differences Between Weather Entity and Weather Station

- The primary `weather` entity reports the **altitude-adjusted temperature for your exact Swiss postal code** from `plzDetail`, matching the official MeteoSwiss app.
- The **Automatic Weather Station** device reports the **raw measured temperature** at the physical weather station, which may sit at a different elevation or microclimate several kilometres away. A difference of 1–3 °C (or more in alpine valleys) between the two is normal and expected.

## Seasonal & Off-Season Pollen Measurements

- Outside the active pollination season (typically autumn and winter), MeteoSwiss OGD pollen sensors report `0` (`No./m³`) or `unknown` if a station is undergoing seasonal maintenance or calibration.
- Official OGD pollen measurements are published hourly (`h_now`), so rapid short-term changes within the hour are not reflected until the next hourly release.

## Lowland Stations & Snow Sensors

- Most lowland SwissMetNet stations do not measure snow depth. The integration hides `snow_new` and `snow_total` automatically on stations that do not advertise snow measurement capabilities, preventing permanently `unknown` entities.
- Even on alpine stations that support snow measurements, `snow_new` may report `0` or `unknown` outside winter snowfall events.

## Avalanche & Partner Warnings (Link-Only Bulletins)

- Some natural-hazard warnings forwarded through MeteoSwiss — particularly **SLF avalanche bulletins** and **SED earthquake notices** — may include links to external federal portals (`links`) with minimal or empty `text` bodies. Both `text` and `links` are exposed in the per-hazard sensor attributes and in the `meteoswiss.get_warnings` action response.

## Webcam Preview Resolution & Cadence

- The webcam `image` entity displays the preview thumbnail provided by MeteoSwiss's `webcam_overview.json` feed (refreshed every 15 minutes) rather than a live video stream.

## Switzerland-Only Coverage

- Postal-code weather forecasts and warnings only cover **Swiss postal codes** (plus border enclaves supported by MeteoSwiss). Non-Swiss locations are not supported.
