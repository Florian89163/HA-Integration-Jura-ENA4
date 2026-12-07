"""Jura WiFi Connect: Kaffeemaschine lokal per jura-connect steuern."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PIN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from jura_connect import JuraClient, load_profile

_LOGGER = logging.getLogger(__name__)
DOMAIN = "jura_wifi"
PLATFORMS = [Platform.BUTTON, Platform.SENSOR, Platform.BINARY_SENSOR]


class JuraHub(DataUpdateCoordinator):
    """Pollt den Status und führt Befehle aus. Immer nur eine Verbindung gleichzeitig."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, profile) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            # shortcut: festes Intervall, bei Bedarf als Option anbieten
            update_interval=timedelta(seconds=60),
        )
        self.entry = entry
        self.profile = profile
        self._lock = asyncio.Lock()

    def _run(self, fn):
        d = self.entry.data
        client = JuraClient(
            d[CONF_HOST],
            conn_id=d["conn_id"],
            auth_hash=d["auth_hash"],
            pin=d.get(CONF_PIN, ""),
            profile=self.profile,
        )
        try:
            result = client.connect()
            if result.state != "CORRECT":
                raise UpdateFailed(f"Handshake: {result.state}")
            return fn(client)
        finally:
            client.close()

    async def run(self, fn):
        async with self._lock:
            try:
                return await self.hass.async_add_executor_job(self._run, fn)
            except UpdateFailed:
                raise
            except Exception as err:  # Timeout, Socket, Protokollfehler
                raise UpdateFailed(str(err)) from err

    async def _async_update_data(self):
        # Gerät im Standby: Dongle ist stromlos, dann ist der Sensor "nicht verfügbar".
        return await self.run(lambda c: c.read_status())


def _read_details(c) -> dict:
    """Seltene Lesewerte in einer Verbindung. Ein nicht unterstützter Wert ergibt None."""

    def safe(read):
        try:
            return read()
        except Exception as err:  # Maschine kennt die Bank/den Wert nicht
            _LOGGER.debug("Lesewert nicht verfügbar: %s", err)
            return None

    p = c.profile
    banks = [b for b in (*p.counter_banks, *p.daily_counter_banks) if b != "@TR:32"]
    return {
        "counters": safe(c.read_maintenance_counter),
        "percent": safe(c.read_maintenance_percent),
        "products": safe(c.read_product_counters),
        "banks": {b: safe(lambda b=b: c.read_counter_bank(b)) for b in banks},
        "settings": safe(c.read_all_settings),
    }


class JuraDetails(DataUpdateCoordinator):
    """Zähler, Wartung, Einstellungen: ändern sich selten, daher nur alle 15 Minuten."""

    def __init__(self, hass: HomeAssistant, hub: JuraHub) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_details",
            config_entry=hub.entry,
            update_interval=timedelta(minutes=15),
        )
        self.hub = hub

    async def _async_update_data(self):
        return await self.hub.run(_read_details)


def machine_type(entry: ConfigEntry) -> str:
    """EF-Code der Maschine; die Optionen überstimmen die Einrichtung."""
    return entry.options.get("machine_type", entry.data["machine_type"])


def default_products(profile, code: str) -> list[str]:
    # shortcut: ENA 4 (EF1013) hat laut Nutzerbericht kein Heißwasser, das Profil kennt es trotzdem
    skip = "hotwater" if code == "EF1013" else None
    return [p.name for p in profile.products if p.active and not (skip and p.name.startswith(skip))]


def selected_products(hub) -> list[str]:
    return hub.entry.options.get("products") or default_products(hub.profile, machine_type(hub.entry))


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    # Profil-XML liegt auf der Platte: nicht im Event-Loop lesen
    profile = await hass.async_add_executor_job(load_profile, machine_type(entry))
    hub = JuraHub(hass, entry, profile)
    await hub.async_config_entry_first_refresh()
    hub.details = JuraDetails(hass, hub)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = hub
    # Im Hintergrund: die Seitenabfragen der Zähler dauern und sollen das Einrichten nicht bremsen
    entry.async_create_background_task(hass, hub.details.async_refresh(), "jura_details")
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
    return ok
