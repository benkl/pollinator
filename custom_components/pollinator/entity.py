"""Base entity."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PollinatorCoordinator


class PollinatorEntity(CoordinatorEntity[PollinatorCoordinator]):
    """Common entity plumbing."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PollinatorCoordinator, key: str) -> None:
        """Initialise."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Pollinator",
            model="Multi-source pollen fusion",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def attribution(self) -> str:
        """Credit every provider currently feeding data."""
        report = self.coordinator.data
        used = set(report.sources_used) if report else set()
        names = [
            s.source.attribution
            for sid, s in self.coordinator.states.items()
            if sid in used
        ]
        if self.coordinator.weather is not None:
            names.append("Weather by Open-Meteo.com")
        return "; ".join(names) or "Seasonal pollen model"
