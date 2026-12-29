# Installation, Parameters & Removal

## Prerequisites

- **Home Assistant:** Version `2026.10.0` or newer.
- **No API Key Required:** All MeteoSwiss data feeds used by this integration are publicly accessible without authentication.
- **Swiss Postal Code (PLZ):** Any valid 4-digit (for example, `8001` for Zürich, `1201` for Genève, `6900` for Lugano, `3920` for Zermatt) or 6-digit (`800100`) Swiss postal code.
- **Home Coordinates (Optional):** Home Assistant's configured latitude and longitude are pre-filled automatically to rank nearby weather stations, pollen stations, and webcams by distance.

---

## Installing via HACS / Home Assistant Marketplace (Recommended)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=albertomontesg&repository=ha-meteoswiss&category=integration)

1. Click the button above — or in Home Assistant open **HACS** (or **Marketplace** on Home Assistant 2026.11+) → **Integrations**.
2. Click the menu (`⋮`) in the top-right corner and select **Custom repositories**.
3. Enter `https://github.com/albertomontesg/ha-meteoswiss`, choose category **Integration**, and click **Add**.
4. Locate **MeteoSwiss**, click **Download**, and restart Home Assistant.

### Manual Installation

1. Download the latest release archive from [github.com/albertomontesg/ha-meteoswiss](https://github.com/albertomontesg/ha-meteoswiss).
2. Copy the `custom_components/meteoswiss` directory into your Home Assistant `<config>/custom_components/` directory.
3. Restart Home Assistant.

---

## Configuration & Installation Parameters

1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **MeteoSwiss** and complete the two-step setup wizard.

### Step 1: Location Details

| Parameter | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| **Swiss postal code (PLZ)** | Yes | Auto-detected from Home coordinates (if in Switzerland) | 4-digit (e.g., `8001`) or 6-digit (`800100`) Swiss postal code. Pre-populated automatically via swisstopo when your Home Assistant coordinates are inside Switzerland, and normalized to a 6-digit PLZ as the unique entry ID to prevent duplicate entries for the same location. |
| **Name** | No | MeteoSwiss locality name | Friendly name for the location device and config entry (for example, `Home` or `Zürich`). |
| **Language** | Yes | Home Assistant UI language (`de`/`fr`/`it`/`en`, fallback `en`) | Language used by MeteoSwiss for localized warning bulletins and station metadata. |
| **Latitude** | Yes | Home Assistant home latitude | Decimal latitude used to calculate distances to nearby weather stations, pollen stations, and webcams. |
| **Longitude** | Yes | Home Assistant home longitude | Decimal longitude used to calculate distances to nearby weather stations, pollen stations, and webcams. |

Before advancing to Step 2, Home Assistant validates the postal code live against MeteoSwiss and downloads the station, pollen, and webcam catalogs in parallel.

### Step 2: Optional Stations & Webcam

Each dropdown is sorted by straight-line distance from your coordinates (displaying distance in kilometres) and pre-selects the nearest available source. Select **Disabled** for any source you do not want to monitor.

| Parameter | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| **Automatic weather station** | No | Nearest station | Enables the Weather Station device (10-minute observations) and enriches the main `weather` entity with live humidity, dew point, wind, and barometric pressure. |
| **Pollen station** | No | Nearest pollen station | Enables the Pollen Station device with official MeteoSwiss OGD hourly pollen counts for 7 allergens. |
| **Webcam** | No | Nearest webcam | Enables the Webcam device with a live JPEG preview `image` entity. |

Every selected source is verified against MeteoSwiss before the config entry is created. You can add multiple independent MeteoSwiss entries for different Swiss postal codes (for example, your home in Zürich and a holiday chalet in Zermatt).

---

## Reconfiguration

You can change your location name, MeteoSwiss API language, coordinates, or swap/disable any weather station, pollen station, or webcam at any time without deleting the integration or losing Recorder history:

1. Go to **Settings → Devices & Services → MeteoSwiss**.
2. Click `⋮` next to the location entry and select **Reconfigure**.
3. Update Step 1 (location details) and Step 2 (stations and webcam) and submit.
4. The integration reloads automatically. If you swapped or disabled a weather station, pollen station, or webcam, its previous device is automatically removed from the Device Registry so no stale devices remain.

---

## Removal Instructions

1. Go to **Settings → Devices & Services → MeteoSwiss**.
2. Click `⋮` next to the config entry you want to remove and select **Delete**.
3. Confirm deletion — Home Assistant cleanly unloads all coordinators and removes all associated devices and entities.
4. *(Optional)* To uninstall the integration files completely, remove **MeteoSwiss** from **HACS → Integrations** (or delete `<config>/custom_components/meteoswiss/`) and restart Home Assistant.
