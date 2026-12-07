"""Warnungen der Maschine als Einzelsensoren (Fehler und Wartungsaufforderungen)."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    hub = hass.data[DOMAIN][entry.entry_id]
    # Hinweise (info) bleiben als Attribut am Status-Sensor, sonst sind es zu viele Entitäten
    async_add_entities(JuraAlert(hub, a) for a in hub.profile.alerts if a.severity in ("error", "process"))


class JuraAlert(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, hub, alert) -> None:
        super().__init__(hub)
        self._alert = alert
        self._attr_name = alert.raw_name.strip()
        self._attr_unique_id = f"{hub.entry.entry_id}_alert_{alert.bit}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, hub.entry.entry_id)}, name=hub.entry.title, manufacturer="Jura"
        )

    @property
    def is_on(self) -> bool:
        return self._alert.name in self.coordinator.data.active_alerts
