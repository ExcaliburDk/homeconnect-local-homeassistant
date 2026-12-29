"""Constants, safety helpers, and REST client utilities for Home Connect Local."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)

DOMAIN = "homeconnect_local"

CONF_IP_ADDRESS = "ip_address"
CONF_PORT = "port"
CONF_UPDATE_INTERVAL = "update_interval"

DEFAULT_PORT = 5002
DEFAULT_UPDATE_INTERVAL = 60

PLATFORMS = [
    "sensor",
    "binary_sensor",
    "switch",
    "number",
    "select",
    "button",
    "light",
]

HOB_ZONE_NAMES = {
    "100": "Zone 1 (Front Left)",
    "120": "Zone 1/2 Flex (Left)",
    "200": "Zone 2 (Rear Left)",
    "300": "Zone 3 (Rear Right)",
    "340": "Zone 3/4 Flex (Right)",
    "400": "Zone 4 (Front Right)",
}


def is_hob_appliance(device: dict[str, Any] | None) -> bool:
    """Return True if the appliance is a hob/cooktop (remote heating start disabled)."""
    if not device:
        return False
    return str(device.get("type") or device.get("category") or "").strip().lower() in (
        "hob",
        "cooktop",
    )


def format_enum_label(value: Any) -> str | None:
    """Convert Home Connect PascalCase enum names into readable labels."""
    if value is None:
        return None
    text = str(value).strip()
    if not text or text in ("None", "NotSelected", "Unknown"):
        return None
    leaf = text.split(".")[-1]
    return re.sub(r"([A-Za-z])(\d)", r"\1 \2", re.sub(r"([a-z])([A-Z])", r"\1 \2", leaf)).strip()


def compute_finish_time(state: dict[str, Any], last_seen: Any) -> datetime | None:
    """Compute UTC finish timestamp when a program has remaining seconds."""
    if state.get("OperationState") not in ("Run", "Pause", "DelayedStart"):
        return None
    rem = state.get("RemainingSeconds")
    if rem is None or float(rem) <= 0:
        return None
    anchor: datetime | None = None
    if isinstance(last_seen, (int, float)):
        anchor = datetime.fromtimestamp(float(last_seen), tz=timezone.utc)
    elif isinstance(last_seen, str) and last_seen.strip():
        try:
            anchor = datetime.fromisoformat(last_seen.strip().replace("Z", "+00:00"))
            if anchor.tzinfo is None:
                anchor = anchor.replace(tzinfo=timezone.utc)
        except ValueError:
            anchor = None
    base = (anchor or datetime.now(tz=timezone.utc)).astimezone(timezone.utc)
    return (base + timedelta(seconds=int(float(rem)))).replace(microsecond=0)


async def async_send_command(
    hass: HomeAssistant,
    base_url: str,
    device_id: int,
    path: str,
    payload: dict[str, Any] | None = None,
) -> bool:
    """Send a POST control command to Home Connect Local Server."""
    url = f"{base_url}/devices/{device_id}{path}"
    session = async_get_clientsession(hass)
    try:
        async with session.post(url, json=payload) as resp:
            if resp.status == 200:
                return True
            _LOGGER.warning(
                "Home Connect Local command '%s' failed for device %s (HTTP %s): %s",
                path,
                device_id,
                resp.status,
                await resp.text(),
            )
    except Exception as err:
        _LOGGER.error("Error calling %s on Home Connect device %s: %s", path, device_id, err)
    return False
