"""Einrichtung: IP + Modell eingeben, dann auf der Maschine "OK" drücken (Kopplung)."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PIN
from jura_connect import (
    HandshakeError,
    JuraClient,
    load_profile,
    search_by_friendly_name,
)

from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv

from . import DOMAIN, selected_products


def _resolve_type(text: str) -> tuple[str | None, str]:
    """EF-Code ("EF1091") oder Modellname ("ENA 4") -> (EF-Code, Kandidaten)."""
    text = text.strip()
    try:
        load_profile(text.upper())
        return text.upper(), ""
    except KeyError:
        pass
    found = {(e.friendly_name, e.ef_code) for e in search_by_friendly_name(text)}
    codes = {code for _, code in found}
    if len(codes) == 1:
        return codes.pop(), ""
    return None, ", ".join(f"{n}={c}" for n, c in sorted(found)[:12]) or "-"


class JuraFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return JuraOptions()

    async def async_step_user(self, user_input=None):
        errors, placeholders = {}, {"candidates": ""}
        if user_input:
            code, cands = await self.hass.async_add_executor_job(
                _resolve_type, user_input["machine"]
            )
            if code is None:
                errors["machine"] = "unknown_machine"
                placeholders["candidates"] = cands
            else:
                self._data = {
                    CONF_HOST: user_input[CONF_HOST],
                    CONF_PIN: user_input.get(CONF_PIN, ""),
                    "machine_type": code,
                    "conn_id": JuraClient.random_conn_id(),
                }
                self._title = user_input.get(CONF_NAME) or "Jura"
                await self.async_set_unique_id(user_input[CONF_HOST])
                self._abort_if_unique_id_configured()
                return await self.async_step_pair()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): str,
                    vol.Required("machine", default="ENA 4"): str,
                    vol.Optional(CONF_NAME, default="Jura"): str,
                    vol.Optional(CONF_PIN): str,
                }
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_pair(self, user_input=None):
        errors = {}
        if user_input is not None:

            def _pair():
                c = JuraClient(
                    self._data[CONF_HOST],
                    conn_id=self._data["conn_id"],
                    pin=self._data[CONF_PIN],
                )
                try:
                    return c.pair()  # blockiert bis zu 60 s, bis OK an der Maschine
                finally:
                    c.close()

            try:
                res = await self.hass.async_add_executor_job(_pair)
            except (HandshakeError, OSError):
                errors["base"] = "cannot_connect"
            else:
                if res.state == "CORRECT" and res.new_hash:
                    return self.async_create_entry(
                        title=self._title, data={**self._data, "auth_hash": res.new_hash}
                    )
                errors["base"] = "pair_failed"
        return self.async_show_form(step_id="pair", errors=errors)


class JuraOptions(OptionsFlow):
    """Auswahl der Produkte, für die ein Button angelegt wird."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        hub = self.hass.data[DOMAIN][self.config_entry.entry_id]
        names = {p.name: p.raw_name for p in hub.profile.products if p.active}
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {vol.Required("products", default=selected_products(hub)): cv.multi_select(names)}
            ),
        )
