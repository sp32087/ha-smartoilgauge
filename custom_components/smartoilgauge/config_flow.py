"""Config flow for Smart Oil Gauge."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SmartOilGaugeAuthError, SmartOilGaugeClient, SmartOilGaugeError
from .const import DOMAIN


async def _validate_input(hass: HomeAssistant, data: dict[str, Any]) -> None:
    """Validate credentials by attempting to load tanks."""
    session = async_get_clientsession(hass)
    client = SmartOilGaugeClient(session, data[CONF_USERNAME], data[CONF_PASSWORD])
    await client.async_get_tanks()


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Smart Oil Gauge."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_USERNAME].lower())
            self._abort_if_unique_id_configured()

            try:
                await _validate_input(self.hass, user_input)
            except SmartOilGaugeAuthError:
                errors["base"] = "invalid_auth"
            except SmartOilGaugeError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title=user_input[CONF_USERNAME], data=user_input
                )

        data_schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): str,
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors,
        )
