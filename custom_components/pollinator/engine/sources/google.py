"""Google Maps Platform Pollen API. API key required, ~65 countries.

Uses the Universal Pollen Index (0–5), which is our native scale.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from ..models import Allergen, Category, DayReading, Reading, SourceReading
from .base import PollenSource, SourceUnsupportedError

URL = "https://pollen.googleapis.com/v1/forecast:lookup"
TYPES: dict[str, Category] = {
    "TREE": Category.TREE,
    "GRASS": Category.GRASS,
    "WEED": Category.WEED,
}
PLANTS: dict[str, Allergen] = {
    "ALDER": Allergen.ALDER,
    "ASH": Allergen.ASH,
    "BIRCH": Allergen.BIRCH,
    "COTTONWOOD": Allergen.POPLAR,
    "ELM": Allergen.ELM,
    "MAPLE": Allergen.MAPLE,
    "OLIVE": Allergen.OLIVE,
    "JUNIPER": Allergen.CYPRESS,
    "OAK": Allergen.OAK,
    "PINE": Allergen.PINE,
    "CYPRESS_PINE": Allergen.CYPRESS,
    "HAZEL": Allergen.HAZEL,
    "GRAMINALES": Allergen.GRASS,
    "RAGWEED": Allergen.RAGWEED,
    "MUGWORT": Allergen.MUGWORT,
    "JAPANESE_CEDAR": Allergen.CYPRESS,
    "JAPANESE_CYPRESS": Allergen.CYPRESS,
}


class GooglePollenSource(PollenSource):
    """Google Pollen API daily forecast (5 days, 1 km resolution)."""

    id = "google"
    name = "Google Pollen API"
    attribution = "Google Maps Platform Pollen API"
    reliability = 0.9
    # The free monthly allowance is limited; pollen forecasts change slowly.
    refresh_interval = timedelta(hours=6)
    max_age = timedelta(hours=36)
    requires_api_key = True
    provides = frozenset(PLANTS.values())

    async def async_fetch(self) -> SourceReading:
        data = await self._get_json(
            URL,
            params={
                "key": self._api_key or "",
                "location.latitude": f"{self.location.latitude:.4f}",
                "location.longitude": f"{self.location.longitude:.4f}",
                "days": 5,
                "plantsDescription": "false",
            },
        )
        return parse(data, self._now())

    def _raise_for_body(self, status: int, body: str) -> None:
        lowered = body.lower()
        if status in (400, 404) and (
            "unavailable" in lowered or "not supported" in lowered
        ):
            raise SourceUnsupportedError("Google Pollen does not cover this location")


def _index(info: dict) -> float | None:
    index = info.get("indexInfo")
    if index is not None and index.get("value") is not None:
        return float(index["value"])
    if info.get("inSeason") is False:
        return 0.0
    return None


def parse(data: dict, fetched_at: datetime) -> SourceReading:
    """Parse a forecast:lookup response."""
    days: list[DayReading] = []
    for item in data.get("dailyInfo") or []:
        d = item.get("date") or {}
        try:
            day = DayReading(day=date(int(d["year"]), int(d["month"]), int(d["day"])))
        except (KeyError, TypeError, ValueError):
            continue
        for info in item.get("pollenTypeInfo") or []:
            category = TYPES.get(info.get("code", ""))
            value = _index(info)
            if category is not None and value is not None:
                day.categories[category] = Reading(level=value, raw=value, unit="UPI")
        for info in item.get("plantInfo") or []:
            allergen = PLANTS.get(info.get("code", ""))
            value = _index(info)
            if allergen is None or value is None:
                continue
            prev = day.allergens.get(allergen)
            if prev is None or value > prev.level:
                day.allergens[allergen] = Reading(level=value, raw=value, unit="UPI")
        if not day.is_empty():
            days.append(day)
    if not days:
        raise SourceUnsupportedError("Google Pollen returned no data")
    return SourceReading(
        source=GooglePollenSource.id,
        fetched_at=fetched_at,
        days=days,
        meta={"region_code": data.get("regionCode")},
    )
