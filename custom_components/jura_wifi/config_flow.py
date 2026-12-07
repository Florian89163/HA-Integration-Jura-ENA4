"""Einrichtung: IP + Modell wählen, dann auf der Maschine "OK" drücken (Kopplung)."""

from __future__ import annotations

import re

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PIN
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from jura_connect import HandshakeError, JuraClient, known_machine_names, load_profile

from . import DOMAIN, default_products, machine_type, selected_products

# Modellreihen, für die es WiFi Connect gibt (Händlerangabe, nicht von Jura bestätigt)
_WIFI = re.compile(r"^(ENA 4|ENA 8|E4|E6|E8|S8|J8(?: twin)?|Z10|GIGA 10)\b", re.I)


def _machine_options() -> list[SelectOptionDict]:
    """Ein Eintrag pro EF-Code, beschriftet mit den Modellreihen, die ihn nutzen."""
    families: dict[str, set[str]] = {}
    for name, code in known_machine_names():
        if (m := _WIFI.match(name)) and "coffeeonly" not in code:
            families.setdefault(code, set()).add(m.group(1))
    options = [
        SelectOptionDict(value=code, label=f"{', '.join(sorted(f))} ({code})")
        for code, f in families.items()
    ]
    return sorted(options, key=lambda o: o["label"])


def _machine_selector(options) -> SelectSelector:
    return SelectSelector(SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN))


class JuraFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return JuraOptions()

    async def async_step_user(self, user_input=None):
        if user_input:
            self._data = {
                CONF_HOST: user_input[CONF_HOST],
                CONF_PIN: user_input.get(CONF_PIN, ""),
                "machine_type": user_input["machine"],
                "conn_id": JuraClient.random_conn_id(),
            }
            self._title = user_input.get(CONF_NAME) or "Jura"
            await self.async_set_unique_id(user_input[CONF_HOST])
            self._abort_if_unique_id_configured()
            return await self.async_step_pair()
        options = await self.hass.async_add_executor_job(_machine_options)
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): str,
                    vol.Required("machine"): _machine_selector(options),
                    vol.Optional(CONF_NAME, default="Jura"): str,
                    vol.Optional(CONF_PIN): str,
                }
            ),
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
    """Maschine wählen, danach die Produkte, für die ein Button angelegt wird."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            self._machine = user_input["machine"]
            return await self.async_step_products()
        options = await self.hass.async_add_executor_job(_machine_options)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        "machine", default=machine_type(self.config_entry)
                    ): _machine_selector(options)
                }
            ),
        )

    async def async_step_products(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data={"machine_type": self._machine, **user_input})
        profile = await self.hass.async_add_executor_job(load_profile, self._machine)
        names = {p.name: p.raw_name.strip() for p in profile.products if p.active}
        if self._machine == machine_type(self.config_entry):
            default = selected_products(self.hass.data[DOMAIN][self.config_entry.entry_id])
        else:  # andere Maschine: alte Auswahl passt nicht mehr
            default = default_products(profile, self._machine)
        return self.async_show_form(
            step_id="products",
            data_schema=vol.Schema(
                {vol.Required("products", default=default): cv.multi_select(names)}
            ),
        )
