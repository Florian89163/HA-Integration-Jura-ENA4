"""Ein Button pro Produkt der Maschine (Espresso, Kaffee, ...)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.device_registry import DeviceInfo

from . import DOMAIN, selected_products


async def async_setup_entry(hass, entry, async_add_entities):
    hub = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        JuraBrewButton(hub, p)
        for p in hub.profile.products
        if p.active and p.name in selected_products(hub)
    )


class JuraBrewButton(ButtonEntity):
    _attr_has_entity_name = True

    def __init__(self, hub, product) -> None:
        self._hub = hub
        self._product = product
        self._attr_name = product.raw_name.strip()
        self._attr_unique_id = f"{hub.entry.entry_id}_{product.code:02x}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, hub.entry.entry_id)},
            name=hub.entry.title,
            manufacturer="Jura",
        )

    async def async_press(self) -> None:
        # Standardrezept aus dem Profil; ml/Stärke später über Service ergänzbar.
        # retry=True: Maschine im Energiesparmodus wacht beim ersten Befehl nur auf.
        await self._hub.run(lambda c: c.brew(self._product.name, retry=True))
