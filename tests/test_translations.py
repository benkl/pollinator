"""Every language must be complete and consistent with the code."""

import json
from pathlib import Path
import re

import pytest

from custom_components.pollinator import sensor
from custom_components.pollinator.const import FREE_SOURCES
from custom_components.pollinator.engine.models import LEVEL_KEYS, Allergen, Category

ROOT = Path(__file__).parents[1] / "custom_components" / "pollinator"
STRINGS = json.loads((ROOT / "strings.json").read_text(encoding="utf-8"))
LANGUAGES = sorted(p.stem for p in (ROOT / "translations").glob("*.json"))
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _load(lang: str) -> dict:
    return json.loads(
        (ROOT / "translations" / f"{lang}.json").read_text(encoding="utf-8")
    )


def _flatten(data: dict, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in data.items():
        if isinstance(value, dict):
            out |= _flatten(value, f"{prefix}{key}.")
        else:
            out[f"{prefix}{key}"] = value
    return out


def test_languages_present():
    assert {"en", "de", "fr"} <= set(LANGUAGES)


def test_english_matches_strings():
    assert _load("en") == STRINGS


@pytest.mark.parametrize("lang", LANGUAGES)
def test_same_keys_and_placeholders(lang):
    reference = _flatten(STRINGS)
    translated = _flatten(_load(lang))
    assert set(translated) == set(reference)
    for key, text in reference.items():
        assert set(PLACEHOLDER.findall(translated[key])) == set(
            PLACEHOLDER.findall(text)
        ), key
        assert translated[key].strip(), key


@pytest.mark.parametrize("lang", [lang for lang in LANGUAGES if lang != "en"])
def test_actually_translated(lang):
    """Guard against copy-pasted English (names of brands may stay equal)."""
    reference = _flatten(STRINGS)
    translated = _flatten(_load(lang))
    same = [k for k, v in reference.items() if translated[k] == v and len(v) > 12]
    assert len(same) <= 5, same


def test_code_keys_are_translated():
    entity = STRINGS["entity"]["sensor"]
    keys = {d.translation_key for d in sensor.BASE_SENSORS} | {"active_sources"}
    keys |= {f"category_{c.value}" for c in Category}
    keys |= {f"allergen_{a.value}" for a in Allergen}
    assert keys <= set(entity)
    for description in sensor.BASE_SENSORS:
        if description.options:
            assert set(description.options) == set(
                entity[description.translation_key]["state"]
            )
    assert set(LEVEL_KEYS) == set(
        entity["pollen_index"]["state_attributes"]["level"]["state"]
    )
    driver = entity["allergy_risk"]["state_attributes"]["driver"]["state"]
    assert {a.value for a in Allergen} | {
        f"{c.value}_category" for c in Category
    } == set(driver)
    assert set(STRINGS["selector"]["allergen"]["options"]) == {
        a.value for a in Allergen
    }
    assert set(STRINGS["selector"]["free_source"]["options"]) == set(FREE_SOURCES)
    assert "pollen_alert" in STRINGS["entity"]["binary_sensor"]
