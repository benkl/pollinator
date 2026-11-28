<p align="center">
  <img src="custom_components/pollinator/brand/icon.png" width="128" height="128" alt="Pollinator logo">
</p>

<h1 align="center">Pollinator</h1>

<p align="center">
  <b>Pollen monitor for Home Assistant that combines several data sources.</b><br>
  One confidence-scored pollen forecast built from every provider that covers your location.
</p>

<p align="center">
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg?logo=homeassistantcommunitystore&logoColor=white" alt="HACS Custom"></a>
  <a href="https://github.com/benkl/pollinator/releases"><img src="https://img.shields.io/github/v/release/benkl/pollinator?display_name=tag&sort=semver" alt="Latest release"></a>
  <a href="https://github.com/benkl/pollinator/actions/workflows/validate.yml"><img src="https://github.com/benkl/pollinator/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.8%2B-41BDF5?logo=homeassistant&logoColor=white" alt="Home Assistant 2025.8+">
  <a href="https://github.com/benkl/pollinator/releases"><img src="https://img.shields.io/github/downloads/benkl/pollinator/total" alt="Downloads"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/benkl/pollinator" alt="MIT License"></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=benkl&repository=pollinator&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open your Home Assistant instance and open this repository in HACS."></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=pollinator"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Open your Home Assistant instance and start setting up Pollinator."></a>
</p>

![Pollinator dashboard showing allergy risk, a 5-day outlook and two monitored locations](docs/images/dashboard.png)

<p align="center"><sub>Real data from 28 November 2026: Austin, TX (pollen.com) and Freiburg, DE (Deutscher Wetterdienst + CAMS). The view is in <a href="docs/dashboard.yaml"><code>docs/dashboard.yaml</code></a>.</sub></p>

## Highlights

- 🌍 **Six providers, one answer.** Deutscher Wetterdienst, Open-Meteo/CAMS, pollen.com, Google Pollen, Tomorrow.io and Ambee are merged with outlier-resistant weighting.
- 🎯 **Confidence score.** Shows how much data backs today's value and how closely the providers agree.
- 🌦️ **Weather-aware.** Rain washes pollen out of the air, while dry wind spreads it. The *now* sensor reacts to rain that is falling right now.
- 🗓️ **5-day forecast** on every sensor. Past a provider's last forecast day, its final value carries forward with fading weight, then a seasonal model takes over.
- 🤧 **Personal allergy risk.** Pick your allergens and get a risk sensor and alert for *your* plants, not a generic index.
- 🧭 **Works everywhere.** A seasonal model that accounts for latitude and hemisphere gives an informed estimate even where no provider has coverage.
- 🔑 **Free by default.** Three providers need no API key. Keys only add more data.
- 🃏 **Built-in dashboard card.** One compact card shows the level, your risk, categories, top allergens and the 5-day outlook. It loads automatically, with no extra install.
- 🗣️ **Fully localized** in English, German and French: setup, options, entity names, states and attributes.
- 🔒 **Private.** No account required. API keys and coordinates are redacted from diagnostics and never appear in error messages.

## Installation

### HACS (recommended)

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=benkl&repository=pollinator&category=integration)

1. Click the button above, or go to **HACS → ⋮ → Custom repositories**, add `https://github.com/benkl/pollinator` and choose type **Integration**.
2. Install **Pollinator** and restart Home Assistant.
3. Add the integration:

   [![Open your Home Assistant instance and start setting up Pollinator.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=pollinator)

### Manual

Download `pollinator.zip` from the [latest release](https://github.com/benkl/pollinator/releases/latest),
extract it into `config/custom_components/pollinator/`, and restart Home Assistant.

## Setup

![Setup: pick a location, review detected sources, choose your allergens](docs/images/setup.png)

1. **Location.** Drop a pin (your home is the default) or search for a town or postcode. Add the integration again for each additional location you want to monitor.
2. **Data sources.** Pollinator detects which providers cover the location (country, CAMS domain, DWD region, US ZIP) and pre-selects the free ones. Optionally add API keys, which are tested on entry.
3. **Your allergies.** Choose the plants you react to and the level at which the alert switches on.

Change sources, keys, allergens or the threshold at any time with **Configure**.

## Pollinator card

![Pollinator card in light and dark theme](docs/images/card.png)

The integration includes a dashboard card that shows the most important indicators for a
location at a glance:

- **Pollen index ring** with the level, dominant allergen, forecast confidence and number of live sources
- **My risk / Now / Tomorrow**, each colour-coded by level
- **Trees, grasses and weeds** as bars, with a green dot for categories in season
- **Active allergens**: the highest-rated plants as chips
- **5-day outlook**: bars coloured by level and faded by confidence. A tick marks the other metric (overall pollen or your personal risk) wherever it differs.
- An **alert badge** when your personal threshold is reached

Every element opens the matching entity's details when clicked. The card follows your
light or dark theme and the Home Assistant language (English, German, French).

**Adding it:** edit a dashboard → **Add card** → search for **Pollinator**. Nothing else to
install: the integration serves the card and loads it for you.

![Visual card editor](docs/images/card_editor.png)

```yaml
type: custom:pollinator-card
device: 1155d0288bd5398a722999b890319a6e  # pick it in the visual editor
forecast_metric: personal
```

| Option | Default | Description |
| --- | --- | --- |
| `device` | first Pollinator location | The location (device) to show. |
| `title` | device name | Custom header text. |
| `show_categories` | `true` | Tree / grass / weed bars. |
| `show_allergens` | `true` | Chips for the highest-rated active allergens. |
| `max_allergens` | `4` | How many allergen chips to show (0 hides them). |
| `show_forecast` | `true` | The 5-day outlook. |
| `forecast_metric` | `overall` | `overall` pollen index or `personal` allergy risk for the forecast bars. |

![Compact and quiet variants](docs/images/card_variants.png)

<sub>Left: compact (`show_categories: false`, `show_allergens: false`). Right: a location in winter with two live sources.</sub>

## Data sources

| Provider | Coverage | API key | What it adds | Weight |
| --- | --- | :---: | --- | :---: |
| [Deutscher Wetterdienst](https://www.dwd.de/pollenflug) | 🇩🇪 Germany, 27 regions | – | Expert forecast from the national measurement network, 8 plants, 3 days | 1.0 |
| [Google Pollen API](https://developers.google.com/maps/documentation/pollen) | ~65 countries | [Get key](https://console.cloud.google.com/apis/library/pollen.googleapis.com) | Tree/grass/weed and ~15 plants, 5 days, 1 km | 0.9 |
| [Open-Meteo / CAMS](https://open-meteo.com/en/docs/air-quality-api) | 🇪🇺 Europe | – | Hourly concentrations for 6 plants, 4 days | 0.8 |
| [Pollen.com (IQVIA)](https://www.pollen.com) | 🇺🇸 USA, by ZIP | – | Overall index and top trigger plants, 2 days | 0.75 |
| [Ambee](https://www.getambee.com) | Global | [Get key](https://api-dashboard.getambee.com) | Near-real-time counts per plant | 0.75 |
| [Tomorrow.io](https://www.tomorrow.io/weather-api/) | Varies by plan | [Get key](https://app.tomorrow.io/development/keys) | Tree/grass/weed index, 5 days | 0.7 |
| Seasonal model | Everywhere | – | Climatological prior (low weight) | 0.15 |
| [Open-Meteo weather](https://open-meteo.com) | Everywhere | – | Rain, wind, humidity and temperature adjustments | – |

Each provider is polled on its own schedule: CAMS hourly, DWD and pollen.com every 3 h, Google
every 6 h (well within its free allowance). A failing provider is backed off, and its last good
data keeps contributing until it expires.

## How the fusion works

<details>
<summary><b>From six provider scales to one number</b></summary>

| Step | What happens |
| --- | --- |
| **Normalise** | Every native scale is mapped to a continuous 0–5 index (0 none · 1 very low · 2 low · 3 moderate · 4 high · 5 very high). Raw concentrations are converted with thresholds specific to each plant, so 25 grains/m³ of ragweed rates higher than 25 grains/m³ of birch. |
| **Weight** | Each observation's weight = provider reliability × data quality × freshness × forecast-horizon decay. |
| **Fuse robustly** | An iteratively re-weighted mean (Cauchy M-estimator) down-weights outliers, so one provider that is off can't skew the result. |
| **Score confidence** | Support (how much weight backs the value) × agreement (how closely providers agree). |
| **Stay consistent** | A category is never lower than its worst plant, and the overall index never lower than its worst category. |
| **Fill gaps** | Past a provider's forecast horizon, its last value carries forward with fading weight. The seasonal prior handles locations without coverage. |
| **Adjust for weather** | Heavy or persistent rain, cold days, and dry windy days shift the prior. Rain falling right now lowers the *now* value from daily-resolution providers. |

The engine (`custom_components/pollinator/engine/`) has no Home Assistant dependencies and is covered by unit tests.
</details>

## Entities

![Pollinator device page with all sensors](docs/images/device.png)

| Entity | Description |
| --- | --- |
| **Pollen index** | Overall index for today (0–5). Attributes: `level`, `confidence`, per-source `sources`, `dominant_allergen`, `in_season`, `weather_effect`, 5-day `forecast`. |
| **Pollen level** | The same value as an enum (`none` … `very_high`), convenient for automations. |
| **Pollen index now** | Current conditions using hourly CAMS data and current rain. |
| **Pollen index tomorrow** | Tomorrow's overall index. |
| **Allergy risk** | Your risk: the highest of your selected allergens. If no provider tracks a plant individually, its category value is used instead. |
| **Tree / Grass / Weed pollen** | Category indices with forecast and in-season flag. |
| **〈Plant〉 pollen** | One sensor for each plant a provider tracks or you selected: birch, hazel, alder, ash, grasses, rye, ragweed, mugwort, olive, cypress and more. |
| **Dominant allergen** | The plant with the highest level today. |
| **Pollen alert** *(binary)* | On when today's allergy risk reaches your threshold. The `tomorrow` attribute gives advance warning. |
| **Forecast confidence** *(diagnostic)* | Confidence of today's overall value, in %. |
| **Active sources** *(diagnostic)* | Providers currently contributing, with per-source status, errors, data region and attribution. |

All entities are grouped under one service device per location.

![Pollinator integration page listing two locations](docs/images/integration.png)

## Examples

<details>
<summary><b>Notify me the evening before a bad pollen day</b></summary>

```yaml
automation:
  - alias: Pollen warning for tomorrow
    triggers:
      - trigger: time
        at: "20:00:00"
    conditions:
      - condition: template
        value_template: "{{ state_attr('binary_sensor.home_pollen_alert', 'tomorrow') }}"
    actions:
      - action: notify.mobile_app_phone
        data:
          title: "🤧 High pollen tomorrow"
          message: >
            {{ state_attr('sensor.home_allergy_risk', 'forecast')[1].level | replace('_', ' ') }}
            risk, mostly {{ states('sensor.home_dominant_allergen') }}. Keep the windows shut.
```
</details>

<details>
<summary><b>Run the air purifier while pollen is high</b></summary>

```yaml
automation:
  - alias: Purifier on high pollen
    triggers:
      - trigger: numeric_state
        entity_id: sensor.home_pollen_index_now
        above: 3.5
    actions:
      - action: fan.turn_on
        target:
          entity_id: fan.bedroom_purifier
```
</details>

<details>
<summary><b>Dashboard from the screenshot</b></summary>

Copy [`docs/dashboard.yaml`](docs/dashboard.yaml) into a dashboard's raw configuration editor
and replace `home` with your location's name. It uses only built-in cards.
</details>

## Languages

| Language | Setup & options | Entity names | States | Attribute names & values |
| --- | :---: | :---: | :---: | :---: |
| 🇬🇧 English | ✅ | ✅ | ✅ | ✅ |
| 🇩🇪 Deutsch | ✅ | ✅ | ✅ | ✅ |
| 🇫🇷 Français | ✅ | ✅ | ✅ | ✅ |

Home Assistant generates entity IDs from the entity names in your **system language**, so in
German or French the IDs differ from the English examples in this README (for example
`sensor.home_birkenpollen` or `sensor.home_pollen_de_bouleau` instead of
`sensor.home_birch_pollen`). Look them up on the device page. Plant names, levels, the dominant
allergen and the alert's main trigger are all translated. Provider names and DWD's official region
names stay in their original language.

Want another language? Copy `custom_components/pollinator/translations/en.json` to `<lang>.json`,
translate the values (keep keys and `{placeholders}`), and open a PR. `tests/test_translations.py`
checks that the file is complete.

## Privacy

Coordinates are sent once during setup to Open-Meteo's geocoder (if you search) and to
OpenStreetMap Nominatim (to determine country and postcode). After that, they go only to the
providers you enabled. Diagnostics redact API keys, coordinates and postcodes.

## Troubleshooting

- **A source shows `unsupported`.** The provider doesn't cover the location. It is retried once a day.
- **A source shows `auth_failed`.** The API key was rejected. Update it under **Configure**.
- **Wrong DWD region near a border.** Pick the correct region under **Configure**.
- **The card says "Custom element doesn't exist" after an update.** Reload the browser tab or app (the card URL includes the version, so a reload picks up the new file).
- **Debug logging:**
  ```yaml
  logger:
    logs:
      custom_components.pollinator: debug
  ```
- When filing an [issue](https://github.com/benkl/pollinator/issues/new/choose), attach the diagnostics from the device page.

## Development

```bash
uv venv --python 3.14 && uv pip install pytest-homeassistant-custom-component
.venv/bin/python -m pytest
uvx ruff check custom_components tests
```

To add a provider, subclass `PollenSource` in `engine/sources/`, return `SourceReading`s on the
0–5 scale, and register it in `engine/sources/__init__.py`. Releases are built by
[`release.yml`](.github/workflows/release.yml): publishing a GitHub release stamps the version
into `manifest.json` and attaches `pollinator.zip` for HACS.

## Part of the benkl cards

Four Home Assistant cards that share one [design language](https://github.com/benkl/benkl-design): the same 4 px grid,
seven type sizes and Nordic data colours, so they sit together on a dashboard.

| Card | |
| --- | --- |
| [Skyscape](https://github.com/benkl/skyscape-weather-card) | Animated, illustrated weather with an hourly and daily information panel |
| **Pollinator** | Pollen forecast fused from up to six sources, with allergy risk |
| [Hygrometer](https://github.com/benkl/hygrometer-card) | Temperature and humidity sparklines, one quiet row per room |
| [Parcels](https://github.com/benkl/ha-parcels-17track) | 17TRACK parcels with status, notifications and an add form |

[![The four benkl cards side by side](https://raw.githubusercontent.com/benkl/benkl-design/main/docs/images/gallery-light.png)](https://benkl.github.io/benkl-design/)

## License

[MIT](LICENSE) © Benjamin Kleinert. Pollen data © the respective providers (see each
sensor's attribution). Weather data by [Open-Meteo.com](https://open-meteo.com) (CC BY 4.0).
