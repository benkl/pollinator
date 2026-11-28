"""IQVIA pollen.com forecast. Free, United States only (by ZIP code).

Only an overall 0–12 index plus the top "trigger" plants are published, so
triggers inherit the overall level with reduced quality.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
import re

from ..geo import Location
from ..models import (
    ALLERGEN_CATEGORY,
    Category,
    DayReading,
    Reading,
    SourceReading,
)
from ..scales import allergen_from_name, category_from_plant_type, pollen_com_to_level
from .base import PollenSource, SourceUnsupportedError

URL = "https://www.pollen.com/api/forecast/current/pollen/{zip}"
TRIGGER_QUALITY = 0.6
_OFFSETS = {"Yesterday": -1, "Today": 0, "Tomorrow": 1}
_ZIP_RE = re.compile(r"^\d{5}$")


class PollenComSource(PollenSource):
    """pollen.com (IQVIA) ZIP-level daily forecast."""

    id = "pollen_com"
    name = "Pollen.com (IQVIA)"
    attribution = "IQVIA / Pollen.com"
    reliability = 0.75
    refresh_interval = timedelta(hours=3)
    max_age = timedelta(hours=36)

    @classmethod
    def covers(cls, location: Location) -> bool | None:
        return bool(
            location.country_code
            and location.country_code.upper() == "US"
            and location.postcode
            and _ZIP_RE.match(location.postcode[:5])
        )

    async def async_fetch(self) -> SourceReading:
        zip_code = (self.options.get("zip") or self.location.postcode or "")[:5]
        if not _ZIP_RE.match(zip_code):
            raise SourceUnsupportedError("A 5-digit US ZIP code is required")
        url = URL.format(zip=zip_code)
        data = await self._get_json(
            url,
            headers={
                "Referer": url.replace("/api/forecast", "/forecast"),
                "User-Agent": "Mozilla/5.0 (Home Assistant; Pollinator)",
            },
        )
        return parse(data, self._now())


def parse(data: dict, fetched_at: datetime) -> SourceReading:
    """Parse a pollen.com 'current' forecast."""
    loc = data.get("Location") or {}
    periods = loc.get("periods") or []
    if not periods:
        raise SourceUnsupportedError("pollen.com has no forecast for this ZIP code")
    base = date.fromisoformat(str(data.get("ForecastDate", ""))[:10])
    days: list[DayReading] = []
    for period in periods:
        offset = _OFFSETS.get(period.get("Type", ""))
        if offset is None or offset < 0 or period.get("Index") is None:
            continue
        index = float(period["Index"])
        level = pollen_com_to_level(index)
        day = DayReading(
            day=base + timedelta(days=offset),
            overall=Reading(level=level, raw=index, unit="IQVIA 0–12"),
        )
        for trigger in period.get("Triggers") or []:
            allergen = allergen_from_name(
                f"{trigger.get('Name', '')} {trigger.get('Genus', '')}"
            )
            category: Category | None
            if allergen is not None:
                day.allergens[allergen] = Reading(level=level, quality=TRIGGER_QUALITY)
                category = ALLERGEN_CATEGORY[allergen]
            else:
                category = category_from_plant_type(trigger.get("PlantType"))
            if category is not None:
                day.categories[category] = Reading(level=level, quality=TRIGGER_QUALITY)
        days.append(day)
    return SourceReading(
        source=PollenComSource.id,
        fetched_at=fetched_at,
        days=days,
        meta={"location": loc.get("DisplayLocation"), "zip": loc.get("ZIP")},
    )
