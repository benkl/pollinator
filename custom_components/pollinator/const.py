"""Constants for Pollinator."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "pollinator"

CONF_COUNTRY: Final = "country_code"
CONF_POSTCODE: Final = "postcode"
CONF_LOCATION: Final = "location"
CONF_SEARCH: Final = "search"
CONF_PLACE: Final = "place"

CONF_FREE_SOURCES: Final = "free_sources"
CONF_DWD_REGION: Final = "dwd_region"
CONF_ZIP: Final = "zip"
CONF_GOOGLE_KEY: Final = "google_api_key"
CONF_TOMORROW_KEY: Final = "tomorrow_io_api_key"
CONF_AMBEE_KEY: Final = "ambee_api_key"
CONF_ALLERGENS: Final = "allergens"
CONF_ALERT_THRESHOLD: Final = "alert_threshold"

FREE_SOURCES: Final = ("open_meteo", "dwd", "pollen_com")
KEYED_SOURCES: Final = {
    "google": CONF_GOOGLE_KEY,
    "tomorrow_io": CONF_TOMORROW_KEY,
    "ambee": CONF_AMBEE_KEY,
}

DEFAULT_ALERT_THRESHOLD: Final = 3.5
UPDATE_INTERVAL: Final = timedelta(minutes=30)
WEATHER_REFRESH: Final = timedelta(hours=1)
FORECAST_DAYS: Final = 5

CARD_URL_BASE: Final = "/pollinator_static"
CARD_FILENAME: Final = "pollinator-card.js"
