"""Open-Meteo air-quality API (CAMS European pollen model). Free, no key."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from ..geo import Location, in_cams_europe
from ..models import Allergen, DayReading, Reading, SourceReading
from ..scales import concentration_to_level
from .base import PollenSource, SourceUnsupportedError

URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
VARIABLES: dict[str, Allergen] = {
    "alder_pollen": Allergen.ALDER,
    "birch_pollen": Allergen.BIRCH,
    "grass_pollen": Allergen.GRASS,
    "mugwort_pollen": Allergen.MUGWORT,
    "olive_pollen": Allergen.OLIVE,
    "ragweed_pollen": Allergen.RAGWEED,
}
UNIT = "grains/m³"


class OpenMeteoPollenSource(PollenSource):
    """CAMS ensemble pollen forecast, ~10 km grid, hourly, 4 days."""

    id = "open_meteo"
    name = "Open-Meteo (CAMS Europe)"
    attribution = "Copernicus Atmosphere Monitoring Service via Open-Meteo.com"
    reliability = 0.8
    refresh_interval = timedelta(hours=1)
    max_age = timedelta(hours=12)
    provides = frozenset(VARIABLES.values())

    @classmethod
    def covers(cls, location: Location) -> bool | None:
        return in_cams_europe(location.latitude, location.longitude)

    async def async_fetch(self) -> SourceReading:
        if not in_cams_europe(self.location.latitude, self.location.longitude):
            raise SourceUnsupportedError("Outside the CAMS European domain")
        variables = ",".join(VARIABLES)
        data = await self._get_json(
            URL,
            params={
                "latitude": f"{self.location.latitude:.4f}",
                "longitude": f"{self.location.longitude:.4f}",
                "hourly": variables,
                "current": variables,
                "forecast_days": 5,
                "timezone": "auto",
            },
        )
        return parse(data, self._now())


def _reading(allergen: Allergen, grains: float) -> Reading:
    return Reading(
        level=concentration_to_level(allergen, grains), raw=round(grains, 1), unit=UNIT
    )


def parse(data: dict, fetched_at: datetime) -> SourceReading:
    """Parse an Open-Meteo air-quality response."""
    hourly = data.get("hourly") or {}
    times: list[str] = hourly.get("time") or []
    per_day: dict[date, dict[Allergen, float]] = {}
    any_value = False
    for var, allergen in VARIABLES.items():
        values = hourly.get(var) or []
        for stamp, value in zip(times, values, strict=False):
            if value is None:
                continue
            any_value = True
            day = date.fromisoformat(stamp[:10])
            bucket = per_day.setdefault(day, {})
            # Daily peak is what drives symptoms.
            bucket[allergen] = max(bucket.get(allergen, 0.0), float(value))
    if not any_value:
        raise SourceUnsupportedError("No pollen data for this location")

    days = [
        DayReading(day=day, allergens={a: _reading(a, v) for a, v in values.items()})
        for day, values in sorted(per_day.items())
    ]

    current = None
    cur = data.get("current") or {}
    cur_values = {
        allergen: float(cur[var])
        for var, allergen in VARIABLES.items()
        if cur.get(var) is not None
    }
    if cur_values and cur.get("time"):
        current = DayReading(
            day=date.fromisoformat(cur["time"][:10]),
            allergens={a: _reading(a, v) for a, v in cur_values.items()},
        )
    return SourceReading(
        source=OpenMeteoPollenSource.id,
        fetched_at=fetched_at,
        days=days,
        current=current,
        meta={"timezone": data.get("timezone"), "model": "CAMS European ensemble"},
    )
