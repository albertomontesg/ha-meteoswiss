# Service Actions

The MeteoSwiss integration registers two response-only domain service actions (`SupportsResponse.ONLY`) so automations, scripts, template sensors, and voice assistants can query detailed warning bulletins and high-resolution precipitation series on demand without bloating entity state attributes.

---

## Action `meteoswiss.get_warnings`

Returns all active MeteoSwiss natural-hazard warnings for a configured location entry, localized in that entry's configured language (`de`, `fr`, `it`, or `en`).

### Parameters

| Parameter | Required | Type | Default | Description |
| :--- | :---: | :--- | :--- | :--- |
| `config_entry_id` | Yes | `config_entry` (domain `meteoswiss`) | — | The configured MeteoSwiss location entry to query. |
| `include_outlook` | No | `boolean` | `true` | Whether to include preliminary outlook warnings (`outlook: true`) alongside active warnings. |

### Example Action Call

```yaml
action: meteoswiss.get_warnings
data:
  config_entry_id: "01JEXAMPLECONFIGENTRYID0000"
  include_outlook: false
response_variable: meteoswiss_warnings
```

### Example Response

```yaml
postal_code: "800100"
warnings:
  - warn_type: "thunderstorm"
    warn_type_id: 1
    warn_level: 3
    valid_from: "2026-07-14T16:00:00+00:00"
    valid_to: "2026-07-14T21:00:00+00:00"
    outlook: false
    region_id: "CH-ZH"
    ordering: 1
    text: "Severe thunderstorms with heavy rain and gusts up to 90 km/h expected."
    html_text: "<p>Severe thunderstorms with heavy rain and gusts up to 90 km/h expected.</p>"
    links:
      - text: "Natural Hazards Portal"
        url: "https://www.natural-hazards.ch"
        alt_url: null
```

---

## Action `meteoswiss.get_precipitation_forecast`

Returns the high-resolution 10-minute precipitation forecast series (mean, min, and max in `mm`) as well as the hourly low-resolution precipitation forecast series from the location's current MeteoSwiss forecast graph.

### Parameters

| Parameter | Required | Type | Description |
| :--- | :---: | :--- | :--- |
| `config_entry_id` | Yes | `config_entry` (domain `meteoswiss`) | The configured MeteoSwiss location entry to query. |

### Example Action Call

```yaml
action: meteoswiss.get_precipitation_forecast
data:
  config_entry_id: "01JEXAMPLECONFIGENTRYID0000"
response_variable: precipitation_forecast
```

### Example Response

```yaml
postal_code: "800100"
start: "2026-07-14T12:00:00+00:00"
interval_minutes: 10
unit: "mm/h"
points:
  - datetime: "2026-07-14T12:00:00+00:00"
    mean_mm_h: 0.0
    min_mm_h: 0.0
    max_mm_h: 0.1
  - datetime: "2026-07-14T12:10:00+00:00"
    mean_mm_h: 0.4
    min_mm_h: 0.1
    max_mm_h: 1.2
start_low_resolution: "2026-07-14T12:00:00+00:00"
hourly_unit: "mm"
hourly_points:
  - datetime: "2026-07-14T12:00:00+00:00"
    mean_mm: 1.8
    min_mm: 0.5
    max_mm: 3.4
```

---

## Error Handling

Both actions validate the target config entry using Home Assistant's config-entry resolver:

- Passing a nonexistent or unloaded `config_entry_id` raises a translated `ServiceValidationError`.
- Calling either action before weather data has been fetched raises a translated `HomeAssistantError` (`no_weather_data`).
