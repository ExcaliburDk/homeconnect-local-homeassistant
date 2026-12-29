"""Config flow for the Home Connect Local integration."""

from __future__ import annotations

import asyncio
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_IP_ADDRESS,
    CONF_PORT,
    CONF_UPDATE_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
)


class WrongServiceError(Exception):
    """Raised when the target host is not a Home Connect Local Server."""


async def validate_input(hass, data: dict[str, Any]) -> dict[str, Any]:
    """Validate user input by calling GET /api on Home Connect Local Server."""
    ip = data[CONF_IP_ADDRESS].strip()
    port = int(data[CONF_PORT])
    url = f"http://{ip}:{port}/api"

    session = async_get_clientsession(hass)
    async with asyncio.timeout(5):
        async with session.get(url) as response:
            if response.status != 200:
                raise ConnectionError(f"HTTP {response.status}")
            payload = await response.json()
            if payload.get("service") != "Home Connect Local":
                raise WrongServiceError
            return payload


class HomeConnectLocalConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle config flow for Home Connect Local."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        """Return the options flow handler."""
        return HomeConnectLocalOptionsFlowHandler()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Handle manual configuration step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                await validate_input(self.hass, user_input)
            except WrongServiceError:
                errors["base"] = "not_homeconnect_local"
            except Exception:
                errors["base"] = "cannot_connect"
            else:
                ip = user_input[CONF_IP_ADDRESS].strip()
                port = int(user_input[CONF_PORT])
                await self.async_set_unique_id(f"homeconnect_local_{ip}_{port}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Home Connect Local ({ip})",
                    data={
                        CONF_IP_ADDRESS: ip,
                        CONF_PORT: port,
                        CONF_UPDATE_INTERVAL: int(
                            user_input.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)
                        ),
                    },
                )

        data_schema = vol.Schema(
            {
                vol.Required(CONF_IP_ADDRESS, default="10.0.0.181"): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
                vol.Required(CONF_UPDATE_INTERVAL, default=DEFAULT_UPDATE_INTERVAL): int,
            }
        )
        return self.async_show_form(step_id="user", data_schema=data_schema, errors=errors)


class HomeConnectLocalOptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options flow for Home Connect Local."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        """Handle options update."""
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}

        if user_input is not None:
            try:
                await validate_input(self.hass, user_input)
            except WrongServiceError:
                errors["base"] = "not_homeconnect_local"
            except Exception:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_IP_ADDRESS: user_input[CONF_IP_ADDRESS].strip(),
                        CONF_PORT: int(user_input[CONF_PORT]),
                        CONF_UPDATE_INTERVAL: int(
                            user_input.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)
                        ),
                    },
                )

        data_schema = vol.Schema(
            {
                vol.Required(CONF_IP_ADDRESS, default=current.get(CONF_IP_ADDRESS, "10.0.0.181")): str,
                vol.Required(CONF_PORT, default=current.get(CONF_PORT, DEFAULT_PORT)): int,
                vol.Required(
                    CONF_UPDATE_INTERVAL,
                    default=current.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL),
                ): int,
            }
        )
        return self.async_show_form(step_id="init", data_schema=data_schema, errors=errors)
