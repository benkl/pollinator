"""Conversion of each provider's native scale onto the common 0–5 scale."""

from __future__ import annotations

import re

from .models import ALLERGEN_CATEGORY, Allergen, Category, clamp_level, interpolate

# Concentration (grains/m³, daily peak) at which each level *begins*:
#   very low, low, moderate, high, very high
# Derived from published clinical thresholds (EAN/ECARF, UK Met Office,
# NAB) — allergenicity differs a lot between taxa, so a single table would
# badly over- or under-state risk. Values are intentionally conservative.
_CONCENTRATION_BANDS: dict[Allergen, tuple[float, float, float, float, float]] = {
    Allergen.ALDER: (1, 10, 30, 100, 300),
    Allergen.HAZEL: (1, 10, 30, 100, 300),
    Allergen.BIRCH: (1, 10, 30, 100, 300),
    Allergen.ASH: (1, 15, 50, 150, 400),
    Allergen.OAK: (1, 15, 50, 150, 400),
    Allergen.OLIVE: (1, 20, 60, 200, 500),
    Allergen.CYPRESS: (1, 20, 60, 200, 500),
    Allergen.PINE: (5, 50, 150, 500, 1500),  # pine is weakly allergenic
    Allergen.GRASS: (1, 5, 20, 50, 150),
    Allergen.RYE: (1, 5, 20, 50, 150),
    Allergen.MUGWORT: (1, 5, 15, 40, 100),
    Allergen.RAGWEED: (1, 3, 10, 30, 80),
    Allergen.NETTLE: (2, 20, 60, 200, 500),
    Allergen.CHENOPOD: (1, 5, 20, 50, 150),
}
_DEFAULT_TREE_BANDS = (1, 15, 50, 150, 400)
_DEFAULT_WEED_BANDS = (1, 5, 20, 50, 150)


def _bands_for(allergen: Allergen) -> tuple[float, float, float, float, float]:
    if allergen in _CONCENTRATION_BANDS:
        return _CONCENTRATION_BANDS[allergen]
    if ALLERGEN_CATEGORY[allergen] is Category.TREE:
        return _DEFAULT_TREE_BANDS
    return _DEFAULT_WEED_BANDS


def concentration_to_level(allergen: Allergen, grains: float) -> float:
    """Map a pollen concentration to the continuous 0–5 scale.

    The start of band *k* maps to *k − 0.5*, so values round to the right
    level while staying continuous for graphs and fusion.
    """
    t1, t2, t3, t4, t5 = _bands_for(allergen)
    points = [
        (0.0, 0.0),
        (t1, 0.5),
        (t2, 1.5),
        (t3, 2.5),
        (t4, 3.5),
        (t5, 4.5),
        (t5 * 2, 5.0),
    ]
    return clamp_level(interpolate(points, max(0.0, grains)))


def dwd_to_level(value: str) -> float | None:
    """DWD's 0–3 index with half steps ('0', '0-1', ..., '3').

    DWD's top band 'hoch' is reached on genuinely bad days, so it maps to
    4.5 (high/very-high boundary); the scale is otherwise linear.
    """
    value = value.strip()
    if not value or value == "-1":
        return None
    if "-" in value:
        low, high = value.split("-", 1)
        try:
            numeric = (float(low) + float(high)) / 2
        except ValueError:
            return None
    else:
        try:
            numeric = float(value)
        except ValueError:
            return None
    if numeric < 0:
        return None
    return clamp_level(numeric * 1.5)


_POLLEN_COM_POINTS = [
    (0.0, 0.0),
    (1.2, 1.0),  # centre of "Low" (0–2.4)
    (3.6, 2.0),  # centre of "Low-Medium" (2.5–4.8)
    (6.0, 3.0),  # centre of "Medium" (4.9–7.2)
    (8.4, 4.0),  # centre of "Medium-High" (7.3–9.6)
    (10.8, 5.0),  # centre of "High" (9.7–12)
]


def pollen_com_to_level(index: float) -> float:
    """IQVIA/pollen.com 0–12 index, band centres mapped to levels."""
    return clamp_level(interpolate(_POLLEN_COM_POINTS, max(0.0, index)))


_AMBEE_RISK = {"low": 1.5, "moderate": 3.0, "high": 4.0, "very high": 5.0}


def ambee_risk_to_level(risk: str | None, count: float | None) -> float | None:
    """Ambee's textual risk, refined to 0 when the count is zero."""
    if count is not None and count <= 0:
        return 0.0
    if risk is None:
        return None
    return _AMBEE_RISK.get(risk.strip().lower())


# --- Plant-name normalisation -------------------------------------------------

_NAME_PATTERNS: list[tuple[re.Pattern[str], Allergen]] = [
    (re.compile(p, re.IGNORECASE), a)
    for p, a in [
        (r"alder|alnus|erle", Allergen.ALDER),
        (r"\bash\b|fraxinus|esche", Allergen.ASH),
        (r"birch|betula|birke", Allergen.BIRCH),
        (
            r"juniper|cedar|cypress|cupress|juniperus|thuja|zypresse|wacholder",
            Allergen.CYPRESS,
        ),
        (r"\belm\b|ulmus|ulme", Allergen.ELM),
        (r"hazel|corylus|hasel", Allergen.HAZEL),
        (r"maple|box ?elder|acer\b|ahorn", Allergen.MAPLE),
        (r"\boak\b|quercus|eiche", Allergen.OAK),
        (r"olive|olea\b|oliven?", Allergen.OLIVE),
        (r"\bpine\b|pinus|kiefer", Allergen.PINE),
        (r"plane|platanus|sycamore|platane", Allergen.PLANE),
        (r"poplar|populus|cottonwood|aspen|pappel", Allergen.POPLAR),
        (r"\brye\b|secale|roggen", Allergen.RYE),
        (r"grass|poaceae|gramin|gräser|graeser", Allergen.GRASS),
        (r"ragweed|ambrosia", Allergen.RAGWEED),
        (r"mugwort|artemisia|sagebrush|beifu(ss|ß)", Allergen.MUGWORT),
        (r"nettle|urtica|parietaria|brennnessel", Allergen.NETTLE),
        (
            r"chenopod|amaranth|goosefoot|pigweed|lamb'?s.?quarter|saltbush|"
            r"russian thistle|kochia|gänsefuß",
            Allergen.CHENOPOD,
        ),
    ]
]


def allergen_from_name(name: str) -> Allergen | None:
    """Map a free-text plant name (any provider, en/de/latin) to an allergen."""
    for pattern, allergen in _NAME_PATTERNS:
        if pattern.search(name):
            return allergen
    return None


def category_from_plant_type(plant_type: str | None) -> Category | None:
    """Map a provider's plant-type string to a category."""
    if not plant_type:
        return None
    lowered = plant_type.lower()
    if "tree" in lowered:
        return Category.TREE
    if "grass" in lowered:
        return Category.GRASS
    if "weed" in lowered or "ragweed" in lowered:
        return Category.WEED
    return None
