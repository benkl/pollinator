"""Multi-source fusion.

For every target (overall, each category, each allergen) and every day the
engine gathers one observation per source and combines them with an
iteratively re-weighted (Cauchy M-estimator) weighted mean:

* each observation's weight = source reliability × value quality ×
  freshness × forecast-horizon decay;
* observations far from the consensus are progressively down-weighted, so a
  single misbehaving source cannot drag the result;
* confidence = support (how much independent weight backs the value) ×
  agreement (how tightly sources agree).

A climatological seasonal prior participates with a small weight so the
integration degrades gracefully to an informed guess when no live provider
covers a location.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
import math

from .models import (
    ALLERGEN_CATEGORY,
    Allergen,
    Category,
    DayReading,
    Reading,
    SourceReading,
    WeatherReading,
    clamp_level,
    level_key,
)
from .seasonal import (
    IN_SEASON_THRESHOLD,
    prior_reading,
    season_intensity,
    weather_adjustment,
)

PRIOR_SOURCE = "seasonal_model"
PRIOR_WEIGHT = 0.15
HORIZON_DECAY = 0.9
DERIVED_CATEGORY_QUALITY = 0.8
DERIVED_OVERALL_QUALITY = 0.85
PERSISTENCE_DECAY = 0.5
PERSISTENCE_MAX_DAYS = 2
_ROBUST_SCALE = 1.25  # level units; residuals beyond this get down-weighted
_SUPPORT_SCALE = 1.2
_AGREEMENT_SCALE = 1.0


@dataclass(slots=True)
class Observation:
    """One source's normalised opinion about one target."""

    source: str
    level: float
    weight: float


@dataclass(slots=True)
class FusedValue:
    """Fused estimate for one target."""

    value: float | None
    confidence: float = 0.0
    spread: float = 0.0
    contributions: dict[str, float] = field(default_factory=dict)
    driver: str | None = None

    @property
    def level(self) -> str | None:
        """Textual level key."""
        return level_key(self.value)

    def as_dict(self) -> dict[str, object]:
        """Attribute-friendly representation."""
        return {
            "value": self.value,
            "level": self.level,
            "confidence": round(self.confidence * 100),
            "sources": self.contributions,
        }


def fuse(observations: Iterable[Observation]) -> FusedValue:
    """Robustly fuse observations into a single value with a confidence."""
    obs = [o for o in observations if o.weight > 0]
    if not obs:
        return FusedValue(None)

    total = sum(o.weight for o in obs)
    mean = sum(o.level * o.weight for o in obs) / total
    weights = [o.weight for o in obs]
    for _ in range(4):
        weights = [
            o.weight / (1 + ((o.level - mean) / _ROBUST_SCALE) ** 2) for o in obs
        ]
        wsum = sum(weights)
        mean = sum(o.level * w for o, w in zip(obs, weights, strict=True)) / wsum

    wsum = sum(weights)
    variance = (
        sum(w * (o.level - mean) ** 2 for o, w in zip(obs, weights, strict=True)) / wsum
    )
    spread = math.sqrt(variance)
    support = 1 - math.exp(-total / _SUPPORT_SCALE)
    agreement = 1 / (1 + (spread / _AGREEMENT_SCALE) ** 2)
    return FusedValue(
        value=round(clamp_level(mean), 2),
        confidence=round(support * agreement, 3),
        spread=round(spread, 2),
        contributions={o.source: round(o.level, 2) for o in obs},
    )


@dataclass(slots=True)
class FusedDay:
    """Fused picture for one day (or for 'now')."""

    day: date
    overall: FusedValue
    categories: dict[Category, FusedValue]
    allergens: dict[Allergen, FusedValue]
    personal: FusedValue
    in_season: dict[Category, bool]
    weather_effect: float = 0.0
    weather_reasons: list[str] = field(default_factory=list)

    @property
    def dominant_allergen(self) -> Allergen | None:
        """Allergen with the highest fused level (≥ very low)."""
        best: tuple[float, Allergen] | None = None
        for allergen, fused in self.allergens.items():
            if fused.value is None or fused.value < 0.5:
                continue
            if best is None or fused.value > best[0]:
                best = (fused.value, allergen)
        return best[1] if best else None

    @property
    def dominant_category(self) -> Category | None:
        """Category with the highest fused level (≥ very low)."""
        best: tuple[float, Category] | None = None
        for category, fused in self.categories.items():
            if fused.value is None or fused.value < 0.5:
                continue
            if best is None or fused.value > best[0]:
                best = (fused.value, category)
        return best[1] if best else None


@dataclass(slots=True)
class PollenReport:
    """Complete fused output for a location."""

    today: date
    now: FusedDay
    days: list[FusedDay]
    sources_used: list[str]

    def day(self, offset: int) -> FusedDay | None:
        """Return the fused day at ``offset`` days from today."""
        return self.days[offset] if 0 <= offset < len(self.days) else None


def _source_view(
    reading: DayReading,
) -> tuple[dict[Allergen, Reading], dict[Category, Reading], Reading | None]:
    """Fill gaps in what a source reports using its own finer data."""
    allergens = dict(reading.allergens)
    categories = dict(reading.categories)
    for category in Category:
        if category in categories:
            continue
        members = [r for a, r in allergens.items() if ALLERGEN_CATEGORY[a] is category]
        if members:
            top = max(members, key=lambda r: r.level)
            categories[category] = Reading(
                level=top.level, quality=top.quality * DERIVED_CATEGORY_QUALITY
            )
    overall = reading.overall
    if overall is None and categories:
        top = max(categories.values(), key=lambda r: r.level)
        overall = Reading(
            level=top.level, quality=top.quality * DERIVED_OVERALL_QUALITY
        )
    return allergens, categories, overall


def _fuse_day(
    day: date,
    per_source: Mapping[str, DayReading],
    weights: Mapping[str, float],
    *,
    horizon: int,
    latitude: float,
    weather: WeatherReading | None,
    selected: Iterable[Allergen],
    nowcast_delta: float = 0.0,
    nowcast_exempt: frozenset[str] = frozenset(),
) -> FusedDay:
    decay = HORIZON_DECAY**horizon
    obs_allergen: dict[Allergen, list[Observation]] = {}
    obs_category: dict[Category, list[Observation]] = {}
    obs_overall: list[Observation] = []

    def add(bucket: list[Observation], source: str, reading: Reading) -> None:
        level = reading.level
        if nowcast_delta and source not in nowcast_exempt and level > 0:
            level = clamp_level(level + nowcast_delta)
        bucket.append(
            Observation(source, level, weights.get(source, 0) * reading.quality * decay)
        )

    for source, reading in per_source.items():
        allergens, categories, overall = _source_view(reading)
        for allergen, value in allergens.items():
            add(obs_allergen.setdefault(allergen, []), source, value)
        for category, value in categories.items():
            add(obs_category.setdefault(category, []), source, value)
        if overall is not None:
            add(obs_overall, source, overall)

    weather_day = weather.day(day) if weather else None
    adjustment = weather_adjustment(weather_day)
    in_season: dict[Category, bool] = {}
    prior_overall = 0.0
    for category in Category:
        prior = prior_reading(category, day, latitude, weather_day)
        prior_overall = max(prior_overall, prior.level)
        in_season[category] = (
            season_intensity(category, day, latitude) >= IN_SEASON_THRESHOLD
        )
        obs_category.setdefault(category, []).append(
            Observation(PRIOR_SOURCE, prior.level, PRIOR_WEIGHT * decay)
        )
    obs_overall.append(Observation(PRIOR_SOURCE, prior_overall, PRIOR_WEIGHT * decay))

    allergens_fused = {a: fuse(o) for a, o in obs_allergen.items()}
    categories_fused = {c: fuse(o) for c, o in obs_category.items()}

    # Keep the hierarchy consistent: a category is at least as high as its
    # worst allergen, the overall index at least as high as its worst category.
    for allergen, fused in allergens_fused.items():
        category = ALLERGEN_CATEGORY[allergen]
        cat = categories_fused[category]
        if fused.value is not None and (cat.value is None or fused.value > cat.value):
            cat.value = fused.value
    overall = fuse(obs_overall)
    for cat in categories_fused.values():
        if cat.value is not None and (
            overall.value is None or cat.value > overall.value
        ):
            overall.value = cat.value

    return FusedDay(
        day=day,
        overall=overall,
        categories=categories_fused,
        allergens=allergens_fused,
        personal=_personal(selected, allergens_fused, categories_fused, overall),
        in_season=in_season,
        weather_effect=adjustment.delta,
        weather_reasons=adjustment.reasons,
    )


def _personal(
    selected: Iterable[Allergen],
    allergens: Mapping[Allergen, FusedValue],
    categories: Mapping[Category, FusedValue],
    overall: FusedValue,
) -> FusedValue:
    """Risk for the user's own allergens (falls back to the category value)."""
    selected = list(selected)
    if not selected:
        return FusedValue(overall.value, overall.confidence, overall.spread, {})
    best: FusedValue | None = None
    best_name = ""
    for allergen in selected:
        fused = allergens.get(allergen)
        name = allergen.value
        if fused is None or fused.value is None:
            # No source resolves this plant; its category bounds it from above.
            cat = categories.get(ALLERGEN_CATEGORY[allergen])
            if cat is None or cat.value is None:
                continue
            fused = FusedValue(cat.value, cat.confidence * 0.6, cat.spread, {})
            name = f"{ALLERGEN_CATEGORY[allergen].value} (category)"
        if best is None or (fused.value or 0) > (best.value or 0):
            best, best_name = fused, name
    if best is None:
        return FusedValue(None)
    return FusedValue(
        best.value, best.confidence, best.spread, dict(best.contributions), best_name
    )


def _day_or_persisted(reading: SourceReading, day: date) -> DayReading | None:
    """A source's reading for ``day``, or its last day carried forward.

    Pollen load is strongly autocorrelated, so beyond a provider's horizon
    its final forecast day is a useful (quickly fading) persistence forecast
    that blends into climatology instead of dropping to it abruptly.
    """
    exact = reading.day(day)
    if exact is not None:
        return None if exact.is_empty() else exact
    earlier = [d for d in reading.days if d.day < day and not d.is_empty()]
    if not earlier:
        return None
    last = max(earlier, key=lambda d: d.day)
    gap = (day - last.day).days
    if gap > PERSISTENCE_MAX_DAYS:
        return None
    factor = PERSISTENCE_DECAY**gap

    def fade(r: Reading) -> Reading:
        return Reading(
            level=r.level, quality=r.quality * factor, raw=r.raw, unit=r.unit
        )

    return DayReading(
        day=day,
        allergens={a: fade(r) for a, r in last.allergens.items()},
        categories={c: fade(r) for c, r in last.categories.items()},
        overall=fade(last.overall) if last.overall else None,
    )


def build_report(
    readings: Mapping[str, SourceReading],
    weights: Mapping[str, float],
    *,
    today: date,
    latitude: float,
    weather: WeatherReading | None = None,
    selected: Iterable[Allergen] = (),
    horizon_days: int = 5,
) -> PollenReport:
    """Fuse all source readings into a report."""
    selected = tuple(selected)
    days: list[FusedDay] = []
    for offset in range(horizon_days):
        day = today + timedelta(days=offset)
        per_source = {
            name: dr
            for name, reading in readings.items()
            if (dr := _day_or_persisted(reading, day)) is not None
        }
        days.append(
            _fuse_day(
                day,
                per_source,
                weights,
                horizon=offset,
                latitude=latitude,
                weather=weather,
                selected=selected,
            )
        )

    # "Now": prefer hour-resolved values; nudge daily forecasts by current rain.
    now_sources: dict[str, DayReading] = {}
    hourly: set[str] = set()
    for name, reading in readings.items():
        if reading.current is not None and not reading.current.is_empty():
            now_sources[name] = reading.current
            hourly.add(name)
        elif (dr := reading.day(today)) is not None and not dr.is_empty():
            now_sources[name] = dr
    nowcast = 0.0
    if weather and weather.now and weather.now.precipitation is not None:
        if weather.now.precipitation >= 1.0:
            nowcast = -1.5
        elif weather.now.precipitation >= 0.2:
            nowcast = -1.0
    now = _fuse_day(
        today,
        now_sources,
        weights,
        horizon=0,
        latitude=latitude,
        weather=weather,
        selected=selected,
        nowcast_delta=nowcast,
        nowcast_exempt=frozenset(hourly),
    )
    if nowcast:
        now.weather_reasons = [*now.weather_reasons, "raining_now"]

    used = sorted(
        {
            name
            for name, reading in readings.items()
            if weights.get(name, 0) > 0 and any(not d.is_empty() for d in reading.days)
        }
    )
    return PollenReport(today=today, now=now, days=days, sources_used=used)
