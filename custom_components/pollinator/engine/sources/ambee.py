"""Ambee real-time pollen (counts + risk, species level). API key required."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging

from ..models import Allergen, Category, DayReading, Reading, SourceReading
from ..scales import allergen_from_name, ambee_risk_to_level, concentration_to_level
from .base import PollenSource, SourceUnsupportedError

_LOGGER = logging.getLogger(__name__)

URL = "https://api.ambeedata.com/latest/pollen/by-lat-lng"
CATEGORIES: dict[str, Category] = {
    "tree_pollen": Category.TREE,
    "grass_pollen": Category.GRASS,
    "weed_pollen": Category.WEED,
}
UNIT = "grains/m³"


class AmbeeSource(PollenSource):
    """Ambee latest pollen conditions."""

    id = "ambee"
    name = "Ambee"
    attribution = "Pollen data by Ambee"
    reliability = 0.75
    refresh_interval = timedelta(hours=3)
    max_age = timedelta(hours=12)
    requires_api_key = True
    provides = frozenset(
        {
            Allergen.ALDER,
            Allergen.BIRCH,
            Allergen.CYPRESS,
            Allergen.ELM,
            Allergen.HAZEL,
            Allergen.OAK,
            Allergen.PINE,
            Allergen.PLANE,
            Allergen.POPLAR,
            Allergen.GRASS,
            Allergen.CHENOPOD,
            Allergen.MUGWORT,
            Allergen.NETTLE,
            Allergen.RAGWEED,
        }
    )

    async def async_fetch(self) -> SourceReading:
        data = await self._get_json(
            URL,
            params={
                "lat": f"{self.location.latitude:.4f}",
                "lng": f"{self.location.longitude:.4f}",
            },
            headers={"x-api-key": self._api_key or ""},
        )
        return parse(data, self._now(), self.location.timezone)


def parse(
    data: dict, fetched_at: datetime, timezone: str | None = None
) -> SourceReading:
    """Parse a 'latest by lat/lng' response."""
    entries = data.get("data") or []
    if not entries:
        raise SourceUnsupportedError("Ambee returned no pollen data here")
    entry = entries[0]
    counts = entry.get("Count") or {}
    risks = entry.get("Risk") or {}

    local = fetched_at
    if timezone:
        try:
            from zoneinfo import ZoneInfo

            local = fetched_at.astimezone(ZoneInfo(timezone))
        except (KeyError, ValueError):
            _LOGGER.debug("Unknown timezone %s", timezone)
    day = DayReading(day=local.date())

    for key, category in CATEGORIES.items():
        count = counts.get(key)
        level = ambee_risk_to_level(risks.get(key), count)
        if level is not None:
            day.categories[category] = Reading(
                level=level, raw=None if count is None else float(count), unit=UNIT
            )

    for group in (entry.get("Species") or {}).values():
        if not isinstance(group, dict):
            continue
        for name, count in group.items():
            allergen = allergen_from_name(name)
            if allergen is None or count is None:
                continue
            reading = Reading(
                level=concentration_to_level(allergen, float(count)),
                raw=float(count),
                unit=UNIT,
            )
            prev = day.allergens.get(allergen)
            if prev is None or reading.level > prev.level:
                day.allergens[allergen] = reading
    if day.is_empty():
        raise SourceUnsupportedError("Ambee returned no pollen data here")
    return SourceReading(
        source=AmbeeSource.id,
        fetched_at=fetched_at,
        days=[day],
        current=day,
        meta={"updated_at": entry.get("updatedAt")},
    )
