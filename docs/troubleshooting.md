# Troubleshooting

## Common Issues & Resolutions

### "Invalid Swiss postal code" during setup

- Enter a valid **4-digit** (for example, `8001`) or **6-digit** (`800100`) Swiss postal code (PLZ).
- Special non-geographic post-office-box postal codes that have no weather forecast point in the MeteoSwiss App API will return `invalid_postal_code`. Use the standard residential postal code for that municipality instead.

### Repair Issue: "Weather station / Pollen station / Webcam not found"

If MeteoSwiss retires, renames, or temporarily removes a station code or webcam ID from its public feeds (HTTP 404), Home Assistant raises a Repair issue under **Settings → System → Repairs**:

1. Click **Settings → Devices & Services → MeteoSwiss → `⋮` → Reconfigure**.
2. Advance to Step 2 (**Select optional stations and webcam**).
3. Choose another nearby station/webcam from the refreshed catalog, or select **Disabled** to turn that source off.
4. Submit — the integration reloads, clears the Repair issue automatically, and cleans up the old device.

If the 404 was a temporary upstream glitch at MeteoSwiss, the Repair issue also clears automatically on the next successful poll.

### Entities are `unavailable`

- Check whether only one device is `unavailable` (for example, the Pollen Station) while the Location `weather` entity remains available. Each data source polls independently so a localized upstream outage does not disrupt other devices.
- Verify internet connectivity from your Home Assistant host to `app-prod-ws.meteoswiss-app.ch` and `data.geo.admin.ch`.
- Home Assistant logs a single warning when a coordinator begins failing and a single recovery message once it reconnects.

### Missing Snow or Global Radiation Sensors on a Weather Station

Not every SwissMetNet automatic weather station has snow-depth or solar-radiation hardware. During setup, the integration reads the station's official capability list (`Station.measurements`) and only creates sensors physically supported by that station. If you need snow depth, reconfigure Step 2 to select a nearby mountain station that reports snow measurements.

### Per-Hazard Warning Sensors or Timestamps Do Not Appear

The 12 per-hazard warning sensors (`warning_wind`, `warning_thunderstorm`, etc.), `next_sunrise`, `next_sunset`, `wind_cardinal_direction`, `pressure_standard` (QFF), `pressure_station` (QFE), and diagnostic measurement timestamps are **disabled by default** to keep the entity list concise. To enable any of them:

1. Go to **Settings → Devices & Services → MeteoSwiss**.
2. Click the relevant device or **Entities**.
3. Select the disabled entity and toggle **Enabled**.

---

## Downloading Diagnostics

When reporting a bug, attach the redacted diagnostics file:

1. Go to **Settings → Devices & Services → MeteoSwiss**.
2. Click `⋮` next to your location entry and select **Download diagnostics**.

Personal `latitude`, `longitude`, and `postal_code` values are automatically redacted before export, and raw webcam image bytes are replaced by their byte length and SHA-256 digest.

---

## Enabling Debug Logging

To capture detailed request and coordinator logs without restarting Home Assistant:

1. Go to **Settings → Devices & Services → MeteoSwiss**.
2. Click **Enable debug logging**.
3. Wait for one polling cycle (or call `homeassistant.update_entity` on one of the entities) to reproduce the issue.
4. Click **Disable debug logging** — Home Assistant downloads the relevant log excerpt automatically.

Alternatively, add the following to `configuration.yaml` and restart:

```yaml
logger:
  default: info
  logs:
    custom_components.meteoswiss: debug
    meteoswiss_async: debug
```
