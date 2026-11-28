"""Diagnostics support."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant

from .const import CONF_POSTCODE, CONF_ZIP, KEYED_SOURCES
from .coordinator import PollinatorConfigEntry

TO_REDACT = {
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_POSTCODE,
    CONF_ZIP,
    "zip",
    "location",
    *KEYED_SOURCES.values(),
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: PollinatorConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    report = coordinator.data
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "sources": async_redact_data(coordinator.source_status(), TO_REDACT),
        "weather_timezone": coordinator.weather.timezone
        if coordinator.weather
        else None,
        "report": None
        if report is None
        else {
            "today": report.today.isoformat(),
            "sources_used": report.sources_used,
            "days": [
                {
                    "date": day.day.isoformat(),
                    "overall": day.overall.as_dict(),
                    "categories": {
                        c.value: v.as_dict() for c, v in day.categories.items()
                    },
                    "allergens": {
                        a.value: v.as_dict() for a, v in day.allergens.items()
                    },
                    "personal": day.personal.as_dict(),
                    "weather_effect": day.weather_effect,
                    "weather_reasons": day.weather_reasons,
                }
                for day in report.days
            ],
        },
    }
