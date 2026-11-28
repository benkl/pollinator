"""Pollinator sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import PollinatorConfigEntry, PollinatorCoordinator
from .engine.fusion import FusedDay, FusedValue, PollenReport
from .engine.models import LEVEL_KEYS, Allergen, Category
from .entity import PollinatorEntity

PARALLEL_UPDATES = 0

NO_ALLERGEN = "none"


def _forecast(
    report: PollenReport, pick: Callable[[FusedDay], FusedValue | None]
) -> list[dict[str, Any]]:
    out = []
    for day in report.days:
        fused = pick(day)
        out.append(
            {
                "date": day.day.isoformat(),
                "value": fused.value if fused else None,
                "level": fused.level if fused else None,
                "confidence": round(fused.confidence * 100) if fused else 0,
            }
        )
    return out


def _value_attrs(fused: FusedValue | None) -> dict[str, Any]:
    if fused is None:
        return {}
    return {
        "level": fused.level,
        "confidence": round(fused.confidence * 100),
        "sources": fused.contributions,
    }


@dataclass(frozen=True, kw_only=True)
class PollinatorSensorDescription(SensorEntityDescription):
    """Describes a Pollinator sensor."""

    value_fn: Callable[[PollenReport], Any]
    attrs_fn: Callable[[PollenReport], dict[str, Any]] | None = None


def _index(**kwargs: Any) -> dict[str, Any]:
    return {
        "state_class": SensorStateClass.MEASUREMENT,
        "suggested_display_precision": 1,
        **kwargs,
    }


def _overall_attrs(report: PollenReport) -> dict[str, Any]:
    today = report.days[0]
    return {
        **_value_attrs(today.overall),
        "dominant_allergen": (a.value if (a := today.dominant_allergen) else None),
        "dominant_category": (c.value if (c := today.dominant_category) else None),
        "in_season": {c.value: v for c, v in today.in_season.items()},
        "weather_effect": today.weather_effect,
        "weather_reasons": today.weather_reasons,
        "sources_used": report.sources_used,
        "forecast": _forecast(report, lambda d: d.overall),
    }


def _category_description(category: Category) -> PollinatorSensorDescription:
    def value(report: PollenReport) -> float | None:
        fused = report.days[0].categories.get(category)
        return fused.value if fused else None

    def attrs(report: PollenReport) -> dict[str, Any]:
        today = report.days[0]
        return {
            **_value_attrs(today.categories.get(category)),
            "in_season": today.in_season.get(category),
            "forecast": _forecast(report, lambda d: d.categories.get(category)),
        }

    return PollinatorSensorDescription(
        key=f"category_{category.value}",
        translation_key=f"category_{category.value}",
        value_fn=value,
        attrs_fn=attrs,
        **_index(),
    )


def _allergen_description(allergen: Allergen) -> PollinatorSensorDescription:
    def value(report: PollenReport) -> float | None:
        fused = report.days[0].allergens.get(allergen)
        return fused.value if fused else None

    def attrs(report: PollenReport) -> dict[str, Any]:
        today = report.days[0]
        now = report.now.allergens.get(allergen)
        return {
            **_value_attrs(today.allergens.get(allergen)),
            "now": now.value if now else None,
            "forecast": _forecast(report, lambda d: d.allergens.get(allergen)),
        }

    return PollinatorSensorDescription(
        key=f"allergen_{allergen.value}",
        translation_key=f"allergen_{allergen.value}",
        value_fn=value,
        attrs_fn=attrs,
        **_index(),
    )


def _personal_attrs(report: PollenReport) -> dict[str, Any]:
    today = report.days[0]
    return {
        **_value_attrs(today.personal),
        "driver": today.personal.driver,
        "now": report.now.personal.value,
        "forecast": _forecast(report, lambda d: d.personal),
    }


BASE_SENSORS: tuple[PollinatorSensorDescription, ...] = (
    PollinatorSensorDescription(
        key="pollen_index",
        translation_key="pollen_index",
        value_fn=lambda r: r.days[0].overall.value,
        attrs_fn=_overall_attrs,
        **_index(),
    ),
    PollinatorSensorDescription(
        key="pollen_level",
        translation_key="pollen_level",
        device_class=SensorDeviceClass.ENUM,
        options=list(LEVEL_KEYS),
        value_fn=lambda r: r.days[0].overall.level,
    ),
    PollinatorSensorDescription(
        key="pollen_index_now",
        translation_key="pollen_index_now",
        value_fn=lambda r: r.now.overall.value,
        attrs_fn=lambda r: {
            **_value_attrs(r.now.overall),
            "weather_reasons": r.now.weather_reasons,
        },
        **_index(),
    ),
    PollinatorSensorDescription(
        key="pollen_index_tomorrow",
        translation_key="pollen_index_tomorrow",
        value_fn=lambda r: d.overall.value if (d := r.day(1)) else None,
        attrs_fn=lambda r: _value_attrs(d.overall) if (d := r.day(1)) else {},
        **_index(),
    ),
    PollinatorSensorDescription(
        key="allergy_risk",
        translation_key="allergy_risk",
        value_fn=lambda r: r.days[0].personal.value,
        attrs_fn=_personal_attrs,
        **_index(),
    ),
    PollinatorSensorDescription(
        key="dominant_allergen",
        translation_key="dominant_allergen",
        device_class=SensorDeviceClass.ENUM,
        options=[NO_ALLERGEN, *(a.value for a in Allergen)],
        value_fn=lambda r: (
            a.value if (a := r.days[0].dominant_allergen) else NO_ALLERGEN
        ),
    ),
    PollinatorSensorDescription(
        key="confidence",
        translation_key="confidence",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda r: round(r.days[0].overall.confidence * 100),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PollinatorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    coordinator = entry.runtime_data
    descriptions = list(BASE_SENSORS)
    descriptions += [_category_description(c) for c in Category]
    wanted = coordinator.provided_allergens | set(coordinator.selected_allergens)
    descriptions += [_allergen_description(a) for a in Allergen if a in wanted]

    entities: list[SensorEntity] = [
        PollinatorSensor(coordinator, d) for d in descriptions
    ]
    entities.append(PollinatorSourcesSensor(coordinator))
    async_add_entities(entities)


class PollinatorSensor(PollinatorEntity, SensorEntity):
    """A fused pollen sensor."""

    entity_description: PollinatorSensorDescription
    # Forecasts and per-source breakdowns change constantly; keep them out of
    # the recorder database.
    _unrecorded_attributes = frozenset({"forecast", "sources"})

    def __init__(
        self,
        coordinator: PollinatorCoordinator,
        description: PollinatorSensorDescription,
    ) -> None:
        """Initialise."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Return the state."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return attributes."""
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)


class PollinatorSourcesSensor(PollinatorEntity, SensorEntity):
    """Number of live sources feeding the fusion, with per-source status."""

    _attr_translation_key = "active_sources"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"sources"})

    def __init__(self, coordinator: PollinatorCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, "active_sources")

    @property
    def native_value(self) -> int:
        """Return the number of sources contributing data."""
        return len(self.coordinator.data.sources_used)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Per-source status."""
        return {"sources": self.coordinator.source_status()}
