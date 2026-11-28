"""Core data model shared by every source and the fusion engine.

Everything in ``engine`` is free of Home Assistant imports so it can be unit
tested and reasoned about in isolation.

All sources are normalised onto a single continuous 0–5 scale::

    0 none · 1 very low · 2 low · 3 moderate · 4 high · 5 very high

which deliberately matches Google's Universal Pollen Index (UPI) so that the
most widely available commercial index needs no remapping.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
import itertools


class Category(StrEnum):
    """Coarse pollen category."""

    TREE = "tree"
    GRASS = "grass"
    WEED = "weed"


class Allergen(StrEnum):
    """Individual allergenic plant (genus/family level)."""

    ALDER = "alder"
    ASH = "ash"
    BIRCH = "birch"
    CYPRESS = "cypress"  # incl. juniper, mountain cedar, Japanese cedar
    ELM = "elm"
    HAZEL = "hazel"
    MAPLE = "maple"
    OAK = "oak"
    OLIVE = "olive"
    PINE = "pine"
    PLANE = "plane"  # incl. sycamore
    POPLAR = "poplar"  # incl. cottonwood, aspen
    GRASS = "grass"
    RYE = "rye"
    CHENOPOD = "chenopod"
    MUGWORT = "mugwort"
    NETTLE = "nettle"
    RAGWEED = "ragweed"


ALLERGEN_CATEGORY: dict[Allergen, Category] = {
    Allergen.ALDER: Category.TREE,
    Allergen.ASH: Category.TREE,
    Allergen.BIRCH: Category.TREE,
    Allergen.CYPRESS: Category.TREE,
    Allergen.ELM: Category.TREE,
    Allergen.HAZEL: Category.TREE,
    Allergen.MAPLE: Category.TREE,
    Allergen.OAK: Category.TREE,
    Allergen.OLIVE: Category.TREE,
    Allergen.PINE: Category.TREE,
    Allergen.PLANE: Category.TREE,
    Allergen.POPLAR: Category.TREE,
    Allergen.GRASS: Category.GRASS,
    Allergen.RYE: Category.GRASS,
    Allergen.CHENOPOD: Category.WEED,
    Allergen.MUGWORT: Category.WEED,
    Allergen.NETTLE: Category.WEED,
    Allergen.RAGWEED: Category.WEED,
}

LEVEL_KEYS: tuple[str, ...] = (
    "none",
    "very_low",
    "low",
    "moderate",
    "high",
    "very_high",
)

MAX_LEVEL = 5.0


def clamp_level(value: float) -> float:
    """Clamp a value onto the 0–5 scale."""
    return max(0.0, min(MAX_LEVEL, float(value)))


def level_key(value: float | None) -> str | None:
    """Return the textual level key for a 0–5 value."""
    if value is None:
        return None
    return LEVEL_KEYS[min(5, max(0, int(round_half_up(value))))]


def round_half_up(value: float) -> float:
    """Round .5 upwards (Python's round() is banker's rounding)."""
    return float(int(value + 0.5)) if value >= 0 else -float(int(-value + 0.5))


def interpolate(points: list[tuple[float, float]], x: float) -> float:
    """Piecewise-linear interpolation, clamped at both ends."""
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in itertools.pairwise(points):
        if x <= x1:
            if x1 == x0:
                return y1
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


@dataclass(slots=True)
class Reading:
    """A single normalised observation from one source.

    ``quality`` is a 0–1 multiplier on the source's base weight for this
    particular value, used when a source only *indirectly* informs a target
    (e.g. pollen.com's overall index attributed to its top-trigger plants).
    """

    level: float
    quality: float = 1.0
    raw: float | None = None
    unit: str | None = None


@dataclass(slots=True)
class DayReading:
    """Everything one source says about one calendar day."""

    day: date
    allergens: dict[Allergen, Reading] = field(default_factory=dict)
    categories: dict[Category, Reading] = field(default_factory=dict)
    overall: Reading | None = None

    def is_empty(self) -> bool:
        """Return True if the day carries no information."""
        return not self.allergens and not self.categories and self.overall is None


@dataclass(slots=True)
class SourceReading:
    """A successful fetch from one source."""

    source: str
    fetched_at: datetime
    days: list[DayReading] = field(default_factory=list)
    # Hour-resolved "right now" values for sources that provide them.
    current: DayReading | None = None
    # Free-form, attribute-safe metadata (region names, issue time, ...).
    meta: dict[str, object] = field(default_factory=dict)

    def day(self, day: date) -> DayReading | None:
        """Return the reading for ``day`` if present."""
        for item in self.days:
            if item.day == day:
                return item
        return None


@dataclass(slots=True)
class WeatherDay:
    """Daily weather summary relevant to pollen."""

    day: date
    precipitation_sum: float | None = None
    precipitation_hours: float | None = None
    wind_speed_max: float | None = None
    humidity_mean: float | None = None
    temperature_max: float | None = None
    weather_code: int | None = None


@dataclass(slots=True)
class WeatherNow:
    """Current weather conditions."""

    precipitation: float | None = None
    wind_speed: float | None = None
    humidity: float | None = None
    temperature: float | None = None
    weather_code: int | None = None


@dataclass(slots=True)
class WeatherReading:
    """Weather context for the location."""

    fetched_at: datetime
    timezone: str | None
    days: list[WeatherDay] = field(default_factory=list)
    now: WeatherNow | None = None

    def day(self, day: date) -> WeatherDay | None:
        """Return the weather for ``day`` if present."""
        for item in self.days:
            if item.day == day:
                return item
        return None
