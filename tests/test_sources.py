"""Provider parsers against real (and documented) payloads."""

import copy
from datetime import UTC, date, datetime

import pytest

from custom_components.pollinator.engine.geo import Location, nearest_dwd_region
from custom_components.pollinator.engine.models import Allergen, Category
from custom_components.pollinator.engine.sources import (
    DwdPollenSource,
    OpenMeteoPollenSource,
    PollenComSource,
    SourceUnsupportedError,
    ambee,
    dwd,
    google,
    open_meteo,
    pollen_com,
    tomorrow,
    weather,
)

from .conftest import load_fixture

NOW = datetime(2026, 11, 28, 13, tzinfo=UTC)


def test_open_meteo_daily_peak_and_current():
    data = copy.deepcopy(load_fixture("open_meteo.json"))
    birch = data["hourly"]["birch_pollen"]
    birch[12] = 85.0  # spring-like midday peak
    data["current"]["birch_pollen"] = 40.0
    reading = open_meteo.parse(data, NOW)
    first = reading.days[0]
    assert first.day == date.fromisoformat(data["hourly"]["time"][0][:10])
    assert first.allergens[Allergen.BIRCH].raw == 85.0
    assert first.allergens[Allergen.BIRCH].level == pytest.approx(3.2, abs=0.1)
    assert reading.current.allergens[Allergen.BIRCH].raw == 40.0
    # Trailing all-null days are dropped.
    assert all(day.allergens for day in reading.days)


def test_open_meteo_outside_domain():
    data = load_fixture("open_meteo.json")
    nulls = copy.deepcopy(data)
    for key in open_meteo.VARIABLES:
        nulls["hourly"][key] = [None] * len(nulls["hourly"]["time"])
    with pytest.raises(SourceUnsupportedError):
        open_meteo.parse(nulls, NOW)
    assert not OpenMeteoPollenSource.covers(Location(40.7, -74.0))
    assert OpenMeteoPollenSource.covers(Location(48.0, 7.85))


def test_dwd_region_and_dates():
    data = load_fixture("dwd.json")
    reading = dwd.parse(data, 111, NOW)
    assert reading.meta["region_id"] == 111
    assert [d.day for d in reading.days] == [
        date(2026, 11, 28),
        date(2026, 11, 29),
        date(2026, 11, 30),
    ]
    assert set(reading.days[0].allergens) == set(dwd.SPECIES.values())


def test_dwd_region_without_partregion():
    data = copy.deepcopy(load_fixture("dwd.json"))
    for item in data["content"]:
        if item["region_id"] == 50:
            item["Pollen"]["Birke"]["today"] = "2-3"
    reading = dwd.parse(data, 50, NOW)
    assert reading.days[0].allergens[Allergen.BIRCH].level == 3.75


@pytest.mark.parametrize(
    ("lat", "lon", "region"),
    [
        (47.99, 7.85, 111),
        (52.52, 13.40, 50),
        (48.14, 11.58, 121),
        (53.55, 10.0, 12),
        (50.11, 8.68, 92),
    ],
)
def test_dwd_nearest_region(lat, lon, region):
    assert nearest_dwd_region(lat, lon) == region


def test_dwd_coverage():
    assert DwdPollenSource.covers(Location(48.0, 7.8, country_code="DE"))
    assert not DwdPollenSource.covers(Location(47.5, 7.6, country_code="CH"))


def test_pollen_com_triggers():
    reading = pollen_com.parse(load_fixture("pollen_com.json"), NOW)
    today = reading.days[0]
    assert today.day == date(2026, 11, 28)
    assert today.overall.raw == 4.9
    assert {Allergen.RAGWEED, Allergen.GRASS, Allergen.CYPRESS} <= set(today.allergens)
    assert today.allergens[Allergen.CYPRESS].quality < 1
    assert Category.TREE in today.categories
    assert len(reading.days) == 2  # yesterday dropped


def test_pollen_com_coverage():
    assert PollenComSource.covers(Location(30.27, -97.74, "US", "78701"))
    assert not PollenComSource.covers(Location(30.27, -97.74, "US", None))
    assert not PollenComSource.covers(Location(48.0, 7.8, "DE", "79098"))


def test_pollen_com_empty_zip():
    with pytest.raises(SourceUnsupportedError):
        pollen_com.parse(
            {"ForecastDate": "2026-11-28T00:00:00-05:00", "Location": {"periods": []}},
            NOW,
        )


def test_google():
    reading = google.parse(load_fixture("google.json"), NOW)
    day = reading.days[0]
    assert day.categories[Category.TREE].level == 4
    assert day.categories[Category.WEED].level == 0  # out of season
    assert day.allergens[Allergen.CYPRESS].level == 2  # max(juniper, cypress pine)
    assert day.allergens[Allergen.RAGWEED].level == 0
    assert reading.days[1].day == date(2026, 4, 21)


def test_tomorrow():
    reading = tomorrow.parse(load_fixture("tomorrow.json"), NOW)
    assert reading.days[0].categories[Category.TREE].level == 4
    assert Category.TREE not in reading.days[2].categories


def test_ambee():
    reading = ambee.parse(
        load_fixture("ambee.json"),
        datetime(2026, 4, 20, 9, tzinfo=UTC),
        "Europe/Berlin",
    )
    day = reading.days[0]
    assert day.day == date(2026, 4, 20)
    assert day.categories[Category.TREE].level == 4.0
    assert day.categories[Category.WEED].level == 0.0
    assert day.allergens[Allergen.BIRCH].raw == 120
    assert day.allergens[Allergen.POPLAR].level == 0
    assert reading.current is day


def test_weather():
    reading = weather.parse(load_fixture("weather.json"), NOW)
    assert reading.timezone == "Europe/Berlin"
    assert len(reading.days) == 5
    assert reading.now is not None
