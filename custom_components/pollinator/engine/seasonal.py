"""Climatological pollen-season prior.

A deliberately simple phenology model: every category has one or more
Gaussian season "bumps" tuned for ~50° N, shifted by latitude (seasons start
roughly 3 days earlier per degree closer to the equator) and by six months in
the southern hemisphere. In the tropics seasons are smeared into a low,
near-constant background.

The prior has a small weight in fusion: it only matters when no live source
covers a location, and it supplies an ``in_season`` hint for every category.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import math

from .models import Category, Reading, WeatherDay, clamp_level

# (peak day-of-year at 50°N, sigma in days, relative amplitude)
_SEASONS: dict[Category, list[tuple[float, float, float]]] = {
    Category.TREE: [(55, 18, 0.6), (112, 22, 1.0)],  # hazel/alder, then birch/oak/ash
    Category.GRASS: [(165, 28, 1.0)],
    Category.WEED: [(232, 22, 1.0)],
}
_PEAK_LEVEL: dict[Category, float] = {
    Category.TREE: 3.5,
    Category.GRASS: 3.5,
    Category.WEED: 3.0,
}
_DAYS_PER_DEGREE = 3.0
_REFERENCE_LATITUDE = 50.0
_TROPICS = 23.5
IN_SEASON_THRESHOLD = 0.2


def _circular_distance(a: float, b: float) -> float:
    d = abs(a - b) % 365.25
    return min(d, 365.25 - d)


def season_intensity(category: Category, day: date, latitude: float) -> float:
    """Return 0–1 seasonal intensity for a category at a date and latitude."""
    doy = day.timetuple().tm_yday
    abs_lat = abs(latitude)
    if latitude < 0:
        doy = (doy + 182.6) % 365.25

    shift = (abs_lat - _REFERENCE_LATITUDE) * _DAYS_PER_DEGREE
    widen = 1.0 + max(0.0, _REFERENCE_LATITUDE - abs_lat) / 40.0

    intensity = 0.0
    for peak, sigma, amp in _SEASONS[category]:
        dist = _circular_distance(doy, peak + shift)
        s = sigma * widen
        intensity = max(intensity, amp * math.exp(-0.5 * (dist / s) ** 2))

    if abs_lat < _TROPICS:
        # Year-round flowering, weak seasonality.
        tropical = 1.0 - abs_lat / _TROPICS
        intensity = intensity * (1 - tropical) + 0.35 * tropical
    return max(0.0, min(1.0, intensity))


@dataclass(slots=True)
class WeatherAdjustment:
    """Additive level adjustment from weather, with the reasons."""

    delta: float
    reasons: list[str]


def weather_adjustment(weather: WeatherDay | None) -> WeatherAdjustment:
    """Estimate how weather shifts pollen load on a day.

    Rain scavenges pollen from the air; warm, dry, breezy days maximise
    release and dispersal; cold days suppress anthesis.
    """
    if weather is None:
        return WeatherAdjustment(0.0, [])
    delta = 0.0
    reasons: list[str] = []
    rain = weather.precipitation_sum or 0.0
    rain_hours = weather.precipitation_hours or 0.0
    if rain >= 10:
        delta -= 1.5
        reasons.append("heavy_rain")
    elif rain >= 4:
        delta -= 1.0
        reasons.append("rain")
    elif rain >= 1:
        delta -= 0.5
        reasons.append("light_rain")
    if rain >= 1 and rain_hours >= 10:
        delta -= 0.5
        reasons.append("persistent_rain")
    if (
        rain < 0.5
        and (weather.wind_speed_max or 0) >= 20
        and (weather.humidity_mean if weather.humidity_mean is not None else 100) < 65
    ):
        delta += 0.5
        reasons.append("dry_and_windy")
    if weather.temperature_max is not None and weather.temperature_max < 6:
        delta -= 0.75
        reasons.append("cold")
    return WeatherAdjustment(delta, reasons)


def prior_reading(
    category: Category, day: date, latitude: float, weather: WeatherDay | None
) -> Reading:
    """Seasonal prior for one category, nudged by the day's weather."""
    intensity = season_intensity(category, day, latitude)
    level = _PEAK_LEVEL[category] * intensity
    if level > 0.25:
        level += weather_adjustment(weather).delta
    return Reading(level=clamp_level(level), raw=round(intensity, 3), unit="intensity")
