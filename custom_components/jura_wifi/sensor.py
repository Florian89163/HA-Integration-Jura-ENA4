"""Status-Sensor: "ok" oder die aktiven Fehler (z. B. Wasser leer)."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([JuraStatus(hass.data[DOMAIN][entry.entry_id])])


class JuraStatus(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_name = "Status"

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self._attr_unique_id = f"{hub.entry.entry_id}_status"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, hub.entry.entry_id)},
            name=hub.entry.title,
            manufacturer="Jura",
        )

    @property
    def native_value(self) -> str:
        return ", ".join(self.coordinator.data.errors) or "ok"

    @property
    def extra_state_attributes(self) -> dict:
        s = self.coordinator.data
        return {"info": list(s.info), "process": list(s.process)}
