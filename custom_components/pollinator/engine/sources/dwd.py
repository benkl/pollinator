"""Deutscher Wetterdienst Pollenflug-Gefahrenindex. Free, Germany only.

DWD's medical-meteorology forecasters issue a daily regional index based on
the national measurement network, so this is the most trusted source inside
Germany.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
import re

from ..geo import DWD_REGIONS, Location, in_germany_bbox, nearest_dwd_region
from ..models import Allergen, DayReading, Reading, SourceReading
from ..scales import dwd_to_level
from .base import PollenSource, SourceError

URL = "https://opendata.dwd.de/climate_environment/health/alerts/s31fg.json"
SPECIES: dict[str, Allergen] = {
    "Hasel": Allergen.HAZEL,
    "Erle": Allergen.ALDER,
    "Esche": Allergen.ASH,
    "Birke": Allergen.BIRCH,
    "Graeser": Allergen.GRASS,
    "Roggen": Allergen.RYE,
    "Beifuss": Allergen.MUGWORT,
    "Ambrosia": Allergen.RAGWEED,
}
_DAY_KEYS = (("today", 0), ("tomorrow", 1), ("dayafter_to", 2))
_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")


class DwdPollenSource(PollenSource):
    """DWD regional pollen-flight hazard index."""

    id = "dwd"
    name = "Deutscher Wetterdienst"
    attribution = "Deutscher Wetterdienst (DWD), Pollenflug-Gefahrenindex"
    reliability = 1.0
    refresh_interval = timedelta(hours=3)
    max_age = timedelta(hours=48)
    provides = frozenset(SPECIES.values())

    @classmethod
    def covers(cls, location: Location) -> bool | None:
        if location.country_code:
            return location.country_code.upper() == "DE"
        return in_germany_bbox(location.latitude, location.longitude)

    @property
    def region_id(self) -> int:
        """Configured or nearest region."""
        region = self.options.get("region")
        if region:
            return int(region)
        return nearest_dwd_region(self.location.latitude, self.location.longitude)

    async def async_fetch(self) -> SourceReading:
        data = await self._get_json(URL)
        return parse(data, self.region_id, self._now())


def _issue_date(data: dict) -> date | None:
    match = _DATE_RE.search(str(data.get("last_update", "")))
    return date.fromisoformat(match.group(1)) if match else None


def parse(data: dict, region_id: int, fetched_at: datetime) -> SourceReading:
    """Parse the DWD s31fg.json document for one (part-)region."""
    issued = _issue_date(data)
    if issued is None:
        raise SourceError("DWD document without issue date")
    entry = None
    for item in data.get("content") or []:
        part = item.get("partregion_id")
        if part == region_id or (
            part in (-1, None) and item.get("region_id") == region_id
        ):
            entry = item
            break
    if entry is None:
        raise SourceError(f"DWD region {region_id} not found")

    days: dict[int, DayReading] = {
        offset: DayReading(day=issued + timedelta(days=offset))
        for _, offset in _DAY_KEYS
    }
    for name, values in (entry.get("Pollen") or {}).items():
        allergen = SPECIES.get(name)
        if allergen is None:
            continue
        for key, offset in _DAY_KEYS:
            raw = values.get(key)
            if raw is None:
                continue
            level = dwd_to_level(str(raw))
            if level is not None:
                days[offset].allergens[allergen] = Reading(
                    level=level, raw=None, unit=f"DWD {raw}"
                )
    return SourceReading(
        source=DwdPollenSource.id,
        fetched_at=fetched_at,
        days=[d for d in days.values() if not d.is_empty()],
        meta={
            "region_id": region_id,
            "region": DWD_REGIONS.get(region_id, entry.get("region_name")),
            "issued": data.get("last_update"),
            "next_update": data.get("next_update"),
        },
    )
