<img src="assets/icon.svg" width="64" height="64" alt="">

# Pollinator

**Multi-source pollen monitoring for Home Assistant.** Pollinator queries
every pollen provider that covers your location, normalises them onto one
scale, and combines them into a single estimate with a confidence score. It
also adjusts for weather and falls back to a seasonal model when no provider
covers you.

## Why fuse sources?

Every pollen provider is wrong in its own way. Regional expert forecasts (DWD)
are coarse in space, atmospheric models (CAMS) miss local vegetation,
commercial APIs differ wildly in which plants they track, and US indices
publish only a single number. Pollinator combines them:

| Step | What happens |
| --- | --- |
| **Normalise** | Each provider's native scale becomes a continuous 0–5 index (0 none · 1 very low · 2 low · 3 moderate · 4 high · 5 very high). Concentrations use *taxon-specific* clinical thresholds, so 25 grains/m³ of ragweed rates higher than 25 grains/m³ of birch. |
| **Weight** | Each observation's weight = provider reliability × data quality × freshness × forecast-horizon decay. |
| **Fuse robustly** | An iteratively re-weighted mean (Cauchy M-estimator) down-weights outliers, so one bad provider can't drag the result. |
| **Score confidence** | Confidence = support (how much weight backs the value) × agreement (how closely providers agree). |
| **Keep it consistent** | A category is never lower than its worst plant, and the overall index never lower than its worst category. |
| **Fill gaps** | Past a provider's forecast horizon, its last day carries forward with fading weight. A latitude- and hemisphere-aware phenology model is always present as a low-weight prior. |
| **Weather** | Open-Meteo weather adjusts the seasonal prior: rain lowers it, dry wind raises it, cold suppresses it. When it is raining right now, the *Pollen index now* sensor lowers daily forecasts. |

## Data sources

| Source | Coverage | Key | Data | Weight |
| --- | --- | --- | --- | --- |
| [Deutscher Wetterdienst](https://www.dwd.de/pollenflug) | Germany (27 regions) | – | 8 plants, 3 days, expert forecast | 1.0 |
| [Google Pollen API](https://developers.google.com/maps/documentation/pollen) | ~65 countries | ✓ | tree/grass/weed + ~15 plants, 5 days | 0.9 |
| [Open-Meteo / CAMS](https://open-meteo.com/en/docs/air-quality-api) | Europe | – | 6 plants, hourly concentrations, 4 days | 0.8 |
| [Pollen.com (IQVIA)](https://www.pollen.com) | USA (ZIP) | – | overall index + top triggers, 2 days | 0.75 |
| [Ambee](https://www.getambee.com) | global | ✓ | near real-time counts per plant | 0.75 |
| [Tomorrow.io](https://www.tomorrow.io) | varies by plan | ✓ | tree/grass/weed index, 5 days | 0.7 |
| Seasonal model | everywhere | – | climatological prior | 0.15 |
| [Open-Meteo weather](https://open-meteo.com) | everywhere | – | rain, wind, humidity, temperature | – |

Free sources are pre-selected based on your location. API keys are optional
and checked when you enter them. Each provider is polled on its own schedule
(DWD and pollen.com every 3 h, Google every 6 h to stay inside the free tier).
A failing provider is backed off and its last good data is used until it
expires.

## Installation

1. HACS → ⋮ → *Custom repositories* → add `https://github.com/benkl/pollinator`
   (category *Integration*), then install **Pollinator**.
2. Restart Home Assistant.
3. *Settings → Devices & services → Add integration → Pollinator*.

Manual install: copy `custom_components/pollinator` into your
`config/custom_components` folder.

### Setup

1. **Location** – drop a pin on the map (defaults to your home) or search
   for a town or postcode. Add the integration again to monitor more
   locations.
2. **Sources** – review the detected coverage (country, CAMS domain, DWD
   region, US ZIP) and add any API keys.
3. **Your allergies** – choose the plants you react to and an alert
   threshold.

Everything except the location can be changed later under *Configure*.

## Entities

| Entity | Description |
| --- | --- |
| `sensor.<name>_pollen_index` | Overall index today (0–5). Attributes: level, confidence, per-source values, dominant allergen, in-season flags, weather effect, 5-day `forecast`. |
| `sensor.<name>_pollen_level` | The same value as an enum (`none` … `very_high`) for automations. |
| `sensor.<name>_pollen_index_now` | Current conditions: hourly CAMS values plus current rain. |
| `sensor.<name>_pollen_index_tomorrow` | Tomorrow's overall index. |
| `sensor.<name>_allergy_risk` | **Your** risk: the worst of your selected allergens, falling back to the plant's category if no provider tracks that plant. |
| `sensor.<name>_tree/grass/weed_pollen` | Category indices with forecast. |
| `sensor.<name>_<plant>_pollen` | One sensor for each plant a provider tracks or you selected (birch, grass, ragweed, …). |
| `sensor.<name>_dominant_allergen` | The plant with the highest level today. |
| `binary_sensor.<name>_pollen_alert` | On when today's allergy risk is at or above your threshold. The `tomorrow` attribute gives an advance warning. |
| `sensor.<name>_forecast_confidence` | Diagnostic: fused confidence in %. |
| `sensor.<name>_active_sources` | Diagnostic: providers contributing, with per-source status, errors and attribution. |

### Example: close the windows before a bad day

```yaml
automation:
  - alias: Pollen alert for tomorrow
    trigger:
      - platform: time
        at: "20:00:00"
    condition:
      - condition: template
        value_template: "{{ state_attr('binary_sensor.home_pollen_alert', 'tomorrow') }}"
    action:
      - service: notify.mobile_app_phone
        data:
          message: >
            High pollen tomorrow
            ({{ state_attr('sensor.home_allergy_risk', 'forecast')[1].level }},
            mostly {{ states('sensor.home_dominant_allergen') }}). Keep windows shut.
```

## Privacy

During setup, coordinates are sent once to Open-Meteo's geocoder (if you
search) or to OpenStreetMap Nominatim (to look up country and postcode).
During polling, coordinates go only to the providers you enabled. API keys
and coordinates are redacted from diagnostics, and API keys never appear in
error messages.

## Development

```bash
uv venv --python 3.14 && uv pip install pytest-homeassistant-custom-component
.venv/bin/python -m pytest
```

The fusion engine (`custom_components/pollinator/engine`) has no Home
Assistant dependencies. To add a provider, subclass `PollenSource`, return
`SourceReading`s on the 0–5 scale, and register it in `engine/sources/__init__.py`.

## License

[MIT](LICENSE)
