"""Diagnostics support for Home Connect Local."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN

SENSITIVE_KEYS = {"psk64", "iv64", "key", "iv", "api_key", "mqtt_password", "host"}


def _sanitize(obj: Any) -> Any:
    if isinstance(obj, dict):
        result: dict[str, Any] = {}
        for k, v in obj.items():
            if k in SENSITIVE_KEYS:
                result[k] = "**redacted**"
            else:
                result[k] = _sanitize(v)
        return result
    if isinstance(obj, list):
        return [_sanitize(item) for item in obj]
    return obj


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return sanitized diagnostics for a Home Connect Local config entry."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    return {
        "entry": _sanitize(dict(entry.data)),
        "options": _sanitize(dict(entry.options)),
        "data": _sanitize(coordinator.data),
    }
