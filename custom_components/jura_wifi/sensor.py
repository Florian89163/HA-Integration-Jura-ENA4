"""Sensoren: Status, Wartung, Zähler und Einstellungen der Maschine."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    hub = hass.data[DOMAIN][entry.entry_id]
    d, p = hub.details, hub.profile
    banks = [b for b in (*p.counter_banks, *p.daily_counter_banks) if b != "@TR:32"]
    async_add_entities(
        [
            JuraStatus(hub),
            *(JuraMaintenance(d, "percent", n) for n in p.maintenance_percent_fields),
            *(JuraMaintenance(d, "counters", n) for n in p.maintenance_counter_fields),
            JuraProductCount(d, None),
            *(JuraProductCount(d, pr) for pr in p.products if pr.active),
            *(JuraBank(d, b) for b in banks),
            *(JuraSetting(d, s) for s in p.settings),
        ]
    )


def _device(hub) -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, hub.entry.entry_id)}, name=hub.entry.title, manufacturer="Jura")


class JuraStatus(CoordinatorEntity, SensorEntity):
    """"ok" oder die aktiven Fehler (z. B. Wasser leer)."""

    _attr_has_entity_name = True
    _attr_name = "Status"

    def __init__(self, hub) -> None:
        super().__init__(hub)
        self._attr_unique_id = f"{hub.entry.entry_id}_status"
        self._attr_device_info = _device(hub)

    @property
    def native_value(self) -> str:
        return ", ".join(self.coordinator.data.errors) or "ok"

    @property
    def extra_state_attributes(self) -> dict:
        s = self.coordinator.data
        return {"info": list(s.info), "process": list(s.process)}


class _Detail(CoordinatorEntity, SensorEntity):
    """Basis für Werte aus dem seltenen Abruf; vor dem ersten Abruf ist der Wert unbekannt."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, details, key: str, name: str) -> None:
        super().__init__(details)
        self._attr_name = name
        self._attr_unique_id = f"{details.hub.entry.entry_id}_{key}"
        self._attr_device_info = _device(details.hub)

    def _get(self, key: str):
        return (self.coordinator.data or {}).get(key)


def _label(name: str) -> str:
    return name.replace("_", " ").strip().title()


class JuraMaintenance(_Detail):
    """Reinigung/Entkalkung/Filter: Prozent (0..100) oder Zähler."""

    def __init__(self, details, kind: str, field: str) -> None:
        pct = kind == "percent"
        super().__init__(details, f"{kind}_{field}", f"{_label(field)} {'Fortschritt' if pct else 'Zähler'}")
        self._kind, self._field = kind, field
        if pct:
            self._attr_native_unit_of_measurement = PERCENTAGE
            self._attr_state_class = SensorStateClass.MEASUREMENT
        else:
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING

    @property
    def native_value(self):
        m = self._get(self._kind)
        v = m.get(self._field) if m else None
        return None if v == 255 and self._kind == "percent" else v  # 0xFF = nicht vorhanden


class JuraProductCount(_Detail):
    """Brühzähler: gesamt (product=None) oder pro Produkt."""

    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, details, product) -> None:
        key = "total" if product is None else f"count_{product.code:02x}"
        super().__init__(details, key, "Brühvorgänge gesamt" if product is None else f"Zähler {product.raw_name.strip()}")
        self._product = product

    @property
    def native_value(self):
        pc = self._get("products")
        if pc is None:
            return None
        return pc.total if self._product is None else pc.by_name.get(self._product.name)


class JuraBank(_Detail):
    """Weitere Zählerbank (Barista, Spezial, Tageszähler): Summe, Einzelwerte als Attribute."""

    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, details, bank: str) -> None:
        super().__init__(details, f"bank_{bank}", f"Zähler {bank}")
        self._bank = bank

    @property
    def _bank_data(self):
        return (self._get("banks") or {}).get(self._bank)

    @property
    def native_value(self):
        b = self._bank_data
        return b.total if b else None

    @property
    def extra_state_attributes(self):
        b = self._bank_data
        return dict(b.by_name) if b else None


class JuraSetting(_Detail):
    """Maschineneinstellung (Wasserhärte, Auto-Aus, ...); Text aus dem Katalog, sonst der Rohwert."""

    def __init__(self, details, setting) -> None:
        super().__init__(details, f"setting_{setting.name}", f"Einstellung {setting.raw_name.strip()}")
        self._setting = setting

    @property
    def native_value(self):
        snap = self._get("settings")
        r = snap.reading(self._setting.name) if snap else None
        return None if r is None else (r.item or r.raw)
