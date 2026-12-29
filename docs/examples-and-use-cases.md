# Examples & Use Cases

## Common Use Cases

- **Severe Weather & Natural-Hazard Alerts:** Trigger immediate mobile notifications, flash lights, or retract awnings when MeteoSwiss issues a Level 3+ storm, wind, thunderstorm, or hail warning — and pull the full localized warning bulletin via `meteoswiss.get_warnings`.
- **10-Minute Rain Protection:** Close roof windows, pause robotic lawn mowers, or send a "bring in the laundry" alert when `sensor.<location>_precipitation_next_10m` rises above a threshold.
- **Allergy & Pollen-Aware Ventilation:** Pause fresh-air HRV ventilation or remind household members to take allergy medication when birch or grass pollen counts exceed moderate thresholds.
- **Solar & Alpine Monitoring:** Track live global solar radiation (`W/m²`) for shading or PV yield estimates, monitor mountain snow depth (`cm`), and display a live MeteoSwiss alpine webcam card on your wall dashboard.

---

## Example 1: Severe Weather Warning Notification (Level 3–5)

Uses a native state trigger on the locale-independent enum sensor `highest_warning_level` and calls `meteoswiss.get_warnings` to include the official MeteoSwiss warning text in the notification:

```yaml
alias: MeteoSwiss Severe Warning Notification
mode: single
triggers:
  - trigger: state
    entity_id: sensor.zurich_highest_warning_level
    to:
      - "level_3"
      - "level_4"
      - "level_5"
    not_from:
      - "unknown"
      - "unavailable"
actions:
  - action: meteoswiss.get_warnings
    data:
      config_entry_id: "01JEXAMPLECONFIGENTRYID0000"
      include_outlook: false
    response_variable: warning_data
  - action: notify.mobile_app_phone
    data:
      title: "MeteoSwiss severe weather warning"
      message: >-
        {% for w in warning_data.warnings %}
        - Level {{ w.warn_level }} ({{ w.warn_type }}): {{ w.text }}
        {% endfor %}
```

---

## Example 2: Retract Awnings on High Wind Gusts or Wind Warning

Combines live 10-minute automatic weather station wind gusts with the location's wind warning sensor (enable `sensor.zurich_warning_wind` in the entity registry first):

```yaml
alias: Retract Awning on Strong Wind
mode: single
triggers:
  - trigger: numeric_state
    entity_id: sensor.zurich_kloten_wind_gust
    above: 45
  - trigger: state
    entity_id: sensor.zurich_warning_wind
    to:
      - "level_3"
      - "level_4"
      - "level_5"
conditions:
  - condition: state
    entity_id: cover.patio_awning
    state: "open"
actions:
  - action: cover.close_cover
    target:
      entity_id: cover.patio_awning
  - action: notify.mobile_app_phone
    data:
      title: "Awning retracted"
      message: "Strong wind detected by MeteoSwiss; patio awning has been closed."
```

---

## Example 3: Imminent Rain Alert (10-Minute Forecast)

Alerts you when MeteoSwiss forecasts measurable precipitation within the next 10 minutes:

```yaml
alias: MeteoSwiss Imminent Rain Alert
mode: single
triggers:
  - trigger: numeric_state
    entity_id: sensor.zurich_precipitation_next_10m
    above: 0.3
conditions:
  - condition: state
    entity_id: binary_sensor.roof_window
    state: "on"
actions:
  - action: notify.mobile_app_phone
    data:
      title: "Rain expected in the next 10 minutes"
      message: >-
        MeteoSwiss forecasts {{ states('sensor.zurich_precipitation_next_10m') }} mm/h
        in the next 10 minutes. Roof window is currently open.
```

---

## Example 4: High Birch or Grass Pollen Reminder

Sends a morning reminder if official MeteoSwiss OGD pollen readings exceed high thresholds:

```yaml
alias: Morning Pollen Alert
mode: single
triggers:
  - trigger: time
    at: "07:30:00"
conditions:
  - condition: or
    conditions:
      - condition: numeric_state
        entity_id: sensor.zurich_birch_pollen
        above: 70
      - condition: numeric_state
        entity_id: sensor.zurich_grass_pollen
        above: 50
actions:
  - action: notify.mobile_app_phone
    data:
      title: "High pollen count today"
      message: >-
        Birch: {{ states('sensor.zurich_birch_pollen') }} No./m³,
        Grasses: {{ states('sensor.zurich_grass_pollen') }} No./m³.
```

---

## Example 5: Dashboard Cards (Weather, Conditional Warning Banner, Pollen & Webcam)

### Weather Forecast Card (Daily & Hourly)

```yaml
type: weather-forecast
entity: weather.zurich
forecast_type: daily
show_current: true
show_forecast: true
```

### Conditional Active Warning Card

Only visible when `binary_sensor.zurich_weather_warning` is `on`:

```yaml
type: conditional
conditions:
  - condition: state
    entity: binary_sensor.zurich_weather_warning
    state: "on"
card:
  type: entities
  title: Active MeteoSwiss Warnings
  entities:
    - entity: sensor.zurich_highest_warning_level
    - entity: sensor.zurich_active_warnings
```

### Pollen Overview Card

```yaml
type: entities
title: MeteoSwiss Pollen (Zürich)
entities:
  - entity: sensor.zurich_grass_pollen
  - entity: sensor.zurich_birch_pollen
  - entity: sensor.zurich_hazel_pollen
  - entity: sensor.zurich_alder_pollen
  - entity: sensor.zurich_ash_pollen
  - entity: sensor.zurich_beech_pollen
  - entity: sensor.zurich_oak_pollen
```

### Live Webcam Preview Card

```yaml
type: picture-entity
entity: image.bivio_webcam_preview
name: Bivio Live Webcam
show_state: false
show_name: true
```
