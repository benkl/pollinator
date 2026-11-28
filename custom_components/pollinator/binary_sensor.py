"""Pollinator alert binary sensor."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_ALERT_THRESHOLD, DEFAULT_ALERT_THRESHOLD
from .coordinator import PollinatorConfigEntry, PollinatorCoordinator
from .entity import PollinatorEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PollinatorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the alert sensor."""
    async_add_entities([PollinatorAlert(entry.runtime_data)])


class PollinatorAlert(PollinatorEntity, BinarySensorEntity):
    """On when today's personal allergy risk reaches the alert threshold."""

    _attr_translation_key = "pollen_alert"

    def __init__(self, coordinator: PollinatorCoordinator) -> None:
        """Initialise."""
        super().__init__(coordinator, "pollen_alert")
        self._threshold = float(
            coordinator.config_entry.options.get(
                CONF_ALERT_THRESHOLD, DEFAULT_ALERT_THRESHOLD
            )
        )

    def _exceeds(self, value: float | None) -> bool:
        return value is not None and value >= self._threshold

    @property
    def is_on(self) -> bool:
        """Return whether the alert is active."""
        return self._exceeds(self.coordinator.data.days[0].personal.value)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return attributes."""
        report = self.coordinator.data
        tomorrow = report.day(1)
        return {
            "threshold": self._threshold,
            "now": self._exceeds(report.now.personal.value),
            "tomorrow": self._exceeds(tomorrow.personal.value if tomorrow else None),
            "driver": report.days[0].personal.driver,
        }
