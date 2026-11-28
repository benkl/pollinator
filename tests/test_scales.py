"""Scale conversions."""

import pytest

from custom_components.pollinator.engine.models import Allergen, level_key
from custom_components.pollinator.engine.scales import (
    allergen_from_name,
    ambee_risk_to_level,
    concentration_to_level,
    dwd_to_level,
    pollen_com_to_level,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0", 0.0),
        ("0-1", 0.75),
        ("1", 1.5),
        ("2", 3.0),
        ("2-3", 3.75),
        ("3", 4.5),
        ("-1", None),
        ("", None),
    ],
)
def test_dwd(value, expected):
    assert dwd_to_level(value) == expected


@pytest.mark.parametrize(
    ("index", "level"),
    [
        (0.1, "none"),
        (1.2, "very_low"),
        (3.6, "low"),
        (6.0, "moderate"),
        (8.4, "high"),
        (11.0, "very_high"),
    ],
)
def test_pollen_com(index, level):
    assert level_key(pollen_com_to_level(index)) == level


def test_concentration_is_taxon_specific():
    # 25 grains/m³ is "low" for birch but already "moderate" for ragweed.
    assert level_key(concentration_to_level(Allergen.BIRCH, 25)) == "low"
    assert level_key(concentration_to_level(Allergen.RAGWEED, 25)) == "moderate"
    assert concentration_to_level(Allergen.GRASS, 0) == 0
    assert concentration_to_level(Allergen.GRASS, 10_000) == 5


def test_concentration_monotonic():
    values = [concentration_to_level(Allergen.BIRCH, g) for g in range(0, 1000, 5)]
    assert values == sorted(values)


def test_ambee():
    assert ambee_risk_to_level("High", 140) == 4.0
    assert ambee_risk_to_level("Low", 0) == 0.0
    assert ambee_risk_to_level(None, None) is None


@pytest.mark.parametrize(
    ("name", "allergen"),
    [
        ("Juniper Juniperus", Allergen.CYPRESS),
        ("Grasses", Allergen.GRASS),
        ("Ragweed Ambrosia", Allergen.RAGWEED),
        ("Poplar / Cottonwood", Allergen.POPLAR),
        ("Box Elder", Allergen.MAPLE),
        ("Beifuss", Allergen.MUGWORT),
        ("Palm Phoenix", None),
    ],
)
def test_names(name, allergen):
    assert allergen_from_name(name) is allergen
