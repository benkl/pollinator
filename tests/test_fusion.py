"""Fusion engine behaviour."""

from datetime import UTC, date, datetime

from custom_components.pollinator.engine.fusion import (
    PRIOR_SOURCE,
    Observation,
    build_report,
    fuse,
)
from custom_components.pollinator.engine.models import (
    Allergen,
    Category,
    DayReading,
    Reading,
    SourceReading,
    WeatherDay,
    WeatherNow,
    WeatherReading,
)
from custom_components.pollinator.engine.seasonal import season_intensity

APRIL = date(2026, 4, 20)
DECEMBER = date(2026, 12, 15)
NOW = datetime(2026, 4, 20, 12, tzinfo=UTC)


def _src(
    name, day=APRIL, *, allergens=None, categories=None, overall=None, current=None
):
    return SourceReading(
        source=name,
        fetched_at=NOW,
        days=[
            DayReading(
                day=day,
                allergens={a: Reading(v) for a, v in (allergens or {}).items()},
                categories={c: Reading(v) for c, v in (categories or {}).items()},
                overall=None if overall is None else Reading(overall),
            )
        ],
        current=current,
    )


def test_agreement_raises_confidence():
    one = fuse([Observation("a", 3.0, 1.0)])
    two = fuse([Observation("a", 3.0, 1.0), Observation("b", 3.2, 1.0)])
    split = fuse([Observation("a", 1.0, 1.0), Observation("b", 4.5, 1.0)])
    assert two.confidence > one.confidence > 0
    assert split.confidence < two.confidence
    assert 2.9 < two.value < 3.3


def test_outlier_is_down_weighted():
    fused = fuse(
        [
            Observation("a", 3.0, 1.0),
            Observation("b", 3.2, 0.9),
            Observation("c", 3.1, 0.8),
            Observation("broken", 0.0, 0.9),
        ]
    )
    plain_mean = (3.0 + 3.2 * 0.9 + 3.1 * 0.8) / 3.6
    assert fused.value > plain_mean
    assert fused.value > 2.6


def test_empty():
    assert fuse([]).value is None


def test_seasonal_prior_only():
    report = build_report({}, {}, today=APRIL, latitude=50.0)
    today = report.days[0]
    assert today.in_season[Category.TREE]
    assert not today.in_season[Category.WEED]
    assert today.categories[Category.TREE].value > today.categories[Category.WEED].value
    assert today.overall.confidence < 0.2
    assert report.sources_used == []

    winter = build_report({}, {}, today=DECEMBER, latitude=50.0).days[0]
    assert winter.overall.value < 0.5


def test_southern_hemisphere_is_flipped():
    assert season_intensity(Category.GRASS, date(2026, 12, 10), -35) > 0.5
    assert season_intensity(Category.GRASS, date(2026, 12, 10), 50) < 0.05


def test_hierarchy_is_consistent():
    readings = {
        "dwd": _src("dwd", allergens={Allergen.BIRCH: 4.5}),
        "tomorrow_io": _src("tomorrow_io", categories={Category.TREE: 2.0}),
    }
    report = build_report(
        readings, {"dwd": 1.0, "tomorrow_io": 0.7}, today=APRIL, latitude=50
    )
    today = report.days[0]
    birch = today.allergens[Allergen.BIRCH].value
    assert today.categories[Category.TREE].value >= birch
    assert today.overall.value >= today.categories[Category.TREE].value
    assert today.dominant_allergen is Allergen.BIRCH
    assert set(today.overall.contributions) >= {"dwd", "tomorrow_io", PRIOR_SOURCE}


def test_personal_risk_and_category_fallback():
    readings = {
        "dwd": _src("dwd", allergens={Allergen.BIRCH: 4.5, Allergen.GRASS: 1.0}),
        "google": _src("google", categories={Category.WEED: 2.0}),
    }
    weights = {"dwd": 1.0, "google": 0.9}
    grass_user = build_report(
        readings, weights, today=APRIL, latitude=50, selected=[Allergen.GRASS]
    ).days[0]
    assert grass_user.personal.value < 2
    assert grass_user.personal.driver == "grass"

    # Nobody resolves ragweed individually → fall back to the weed category.
    ragweed_user = build_report(
        readings, weights, today=APRIL, latitude=50, selected=[Allergen.RAGWEED]
    ).days[0]
    assert ragweed_user.personal.driver == "weed (category)"
    assert ragweed_user.personal.value == ragweed_user.categories[Category.WEED].value


def test_stale_source_has_no_influence():
    readings = {
        "a": _src("a", overall=4.0),
        "b": _src("b", overall=1.0),
    }
    report = build_report(readings, {"a": 1.0, "b": 0.0}, today=APRIL, latitude=50)
    assert report.days[0].overall.value >= 3.8
    assert report.sources_used == ["a"]


def test_rain_now_reduces_daily_sources_only():
    current = DayReading(day=APRIL, allergens={Allergen.GRASS: Reading(3.0)})
    readings = {
        "daily": _src("daily", allergens={Allergen.BIRCH: 4.0}),
        "hourly": _src("hourly", allergens={Allergen.GRASS: 3.0}, current=current),
    }
    weather = WeatherReading(
        fetched_at=NOW, timezone="Europe/Berlin", now=WeatherNow(precipitation=2.0)
    )
    report = build_report(
        readings,
        {"daily": 1.0, "hourly": 0.8},
        today=APRIL,
        latitude=50,
        weather=weather,
    )
    assert report.now.allergens[Allergen.BIRCH].value == 2.5
    assert report.now.allergens[Allergen.GRASS].value == 3.0
    assert report.days[0].allergens[Allergen.BIRCH].value == 4.0
    assert "raining_now" in report.now.weather_reasons


def test_weather_nudges_prior():
    rainy = WeatherReading(
        fetched_at=NOW,
        timezone=None,
        days=[WeatherDay(day=APRIL, precipitation_sum=15, precipitation_hours=12)],
    )
    dry = build_report({}, {}, today=APRIL, latitude=50).days[0]
    wet = build_report({}, {}, today=APRIL, latitude=50, weather=rainy).days[0]
    assert wet.categories[Category.TREE].value < dry.categories[Category.TREE].value
    assert "heavy_rain" in wet.weather_reasons


def test_forecast_horizon_decays_confidence():
    days = [
        DayReading(day=date(2026, 4, 20 + i), overall=Reading(3.0)) for i in range(3)
    ]
    reading = SourceReading(source="a", fetched_at=NOW, days=days)
    report = build_report({"a": reading}, {"a": 1.0}, today=APRIL, latitude=50)
    conf = [d.overall.confidence for d in report.days[:3]]
    assert conf == sorted(conf, reverse=True)


def test_persistence_beyond_source_horizon():
    reading = SourceReading(
        source="a",
        fetched_at=NOW,
        days=[DayReading(day=APRIL, overall=Reading(4.0))],
    )
    report = build_report({"a": reading}, {"a": 1.0}, today=APRIL, latitude=50)
    d0, d1, d2, d3 = (report.days[i].overall for i in range(4))
    assert "a" in d1.contributions and "a" in d2.contributions
    assert "a" not in d3.contributions
    assert d0.confidence > d1.confidence > d2.confidence
