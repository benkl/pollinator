"""Tomorrow.io pollen indices (tree/grass/weed, 0–5). API key required."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from ..models import Category, DayReading, Reading, SourceReading
from .base import PollenSource, SourceUnsupportedError

URL = "https://api.tomorrow.io/v4/timelines"
FIELDS: dict[str, Category] = {
    "treeIndex": Category.TREE,
    "grassIndex": Category.GRASS,
    "weedIndex": Category.WEED,
}


class TomorrowIoSource(PollenSource):
    """Tomorrow.io daily pollen index."""

    id = "tomorrow_io"
    name = "Tomorrow.io"
    attribution = "Powered by Tomorrow.io"
    reliability = 0.7
    refresh_interval = timedelta(hours=3)
    max_age = timedelta(hours=36)
    requires_api_key = True

    async def async_fetch(self) -> SourceReading:
        params = {
            "location": f"{self.location.latitude:.4f},{self.location.longitude:.4f}",
            "fields": ",".join(FIELDS),
            "timesteps": "1d",
            "startTime": "nowMinus1d",
            "endTime": "nowPlus4d",
            "apikey": self._api_key or "",
        }
        if self.location.timezone:
            params["timezone"] = self.location.timezone
        data = await self._get_json(URL, params=params)
        return parse(data, self._now())


def parse(data: dict, fetched_at: datetime) -> SourceReading:
    """Parse a v4 timelines response."""
    days: list[DayReading] = []
    for timeline in (data.get("data") or {}).get("timelines") or []:
        for interval in timeline.get("intervals") or []:
            stamp = str(interval.get("startTime", ""))[:10]
            try:
                day = DayReading(day=date.fromisoformat(stamp))
            except ValueError:
                continue
            values = interval.get("values") or {}
            for field, category in FIELDS.items():
                value = values.get(field)
                if value is None or value < 0:
                    continue
                day.categories[category] = Reading(
                    level=float(value), raw=float(value), unit="Tomorrow.io 0–5"
                )
            if not day.is_empty():
                days.append(day)
    if not days:
        raise SourceUnsupportedError("Tomorrow.io returned no pollen data here")
    return SourceReading(source=TomorrowIoSource.id, fetched_at=fetched_at, days=days)
