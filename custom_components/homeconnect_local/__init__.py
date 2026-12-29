"""The Home Connect Local integration."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import json
import logging
from typing import Any, Callable

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_IP_ADDRESS,
    CONF_PORT,
    CONF_UPDATE_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    PLATFORMS,
    async_send_command,
)

_LOGGER = logging.getLogger(__name__)

SERVICE_SET_FEATURE = "set_feature"
SERVICE_SELECT_PROGRAM = "select_program"


def apply_sse_event(
    current_data: dict[str, Any] | None, event: dict[str, Any]
) -> tuple[dict[str, Any] | None, bool]:
    """Merge an SSE device_update payload when full state is included, else request refresh."""
    if not current_data or event.get("type") != "device_update":
        return current_data, False

    devices = [dict(dev) for dev in current_data.get("devices", [])]
    status_info = dict(current_data.get("status") or {})
    statistics = dict(current_data.get("statistics") or {})
    device_id = event.get("device_id")
    full_device = event.get("device")
    new_state = event.get("state")

    if isinstance(full_device, dict) and full_device.get("device_id") is not None:
        did = full_device["device_id"]
        for idx, existing in enumerate(devices):
            if existing.get("device_id") == did:
                devices[idx] = dict(full_device)
                return {"devices": devices, "status": status_info, "statistics": statistics}, False
        devices.append(dict(full_device))
        return {"devices": devices, "status": status_info, "statistics": statistics}, True

    if device_id is not None and isinstance(new_state, dict):
        for idx, existing in enumerate(devices):
            if existing.get("device_id") == device_id:
                updated = dict(existing)
                updated["state"] = new_state
                updated["last_error"] = None
                devices[idx] = updated
                return {"devices": devices, "status": status_info, "statistics": statistics}, False

    # Lightweight notification ({"type": "device_update", "device_id": N}) -> signal caller to refresh
    return current_data, device_id is not None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Home Connect Local from a config entry."""
    config = {**entry.data, **entry.options}
    ip = config[CONF_IP_ADDRESS]
    port = int(config.get(CONF_PORT, DEFAULT_PORT))
    interval = int(config.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL))

    base_url = f"http://{ip}:{port}"
    session = async_get_clientsession(hass)
    cached_statistics: dict[int, dict[str, Any]] = {}

    async def async_get_data() -> dict[str, Any]:
        """Fetch /devices, /status, and per-device /statistics from Home Connect Local Server."""
        try:
            async with asyncio.timeout(15):
                async with session.get(f"{base_url}/devices") as resp_devices:
                    if resp_devices.status != 200:
                        raise UpdateFailed(f"Devices API returned HTTP {resp_devices.status}")
                    devices_json = await resp_devices.json()

                async with session.get(f"{base_url}/status") as resp_status:
                    if resp_status.status != 200:
                        raise UpdateFailed(f"Status API returned HTTP {resp_status.status}")
                    status_info = await resp_status.json()

                devices_list = list((devices_json.get("devices") if isinstance(devices_json, dict) else devices_json) or [])

                for dev in devices_list:
                    did = dev.get("device_id")
                    if did is None:
                        continue
                    try:
                        async with session.get(f"{base_url}/devices/{did}/statistics?days=0") as resp_stats:
                            if resp_stats.status == 200:
                                stats_json = await resp_stats.json()
                                if isinstance(stats_json, dict):
                                    cached_statistics[did] = stats_json
                    except Exception:
                        pass

                return {
                    "devices": devices_list,
                    "status": dict(status_info or {}),
                    "statistics": dict(cached_statistics),
                }
        except UpdateFailed:
            raise
        except Exception as err:
            raise UpdateFailed(f"Error connecting to Home Connect Local Server: {err}") from err

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name=f"{DOMAIN}_{entry.entry_id}",
        update_method=async_get_data,
        update_interval=timedelta(seconds=interval),
    )

    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "coordinator": coordinator,
        "base_url": base_url,
        "entry_id": entry.entry_id,
    }

    _register_services(hass)

    entry.async_create_background_task(
        hass,
        sse_listener(coordinator, base_url),
        f"homeconnect_local_sse_{entry.entry_id}",
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Home Connect Local config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok


async def update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload integration when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)


async def sse_listener(coordinator: DataUpdateCoordinator, base_url: str) -> None:
    """Listen to Home Connect Local /events SSE stream for instant push updates."""
    session = async_get_clientsession(coordinator.hass)
    url = f"{base_url}/events"
    sock_timeout = aiohttp.ClientTimeout(total=None, sock_read=90)

    while True:
        try:
            async with session.get(url, timeout=sock_timeout) as response:
                if response.status != 200:
                    _LOGGER.warning("Home Connect Local SSE returned HTTP %s, retrying in 10s", response.status)
                else:
                    async for raw_line in response.content:
                        line = raw_line.decode("utf-8", errors="replace").strip()
                        if not line.startswith("data:"):
                            continue
                        try:
                            event = json.loads(line[5:].strip())
                        except json.JSONDecodeError:
                            continue

                        if event.get("type") == "device_update":
                            merged, needs_refresh = apply_sse_event(coordinator.data, event)
                            if merged is not None and merged is not coordinator.data:
                                coordinator.async_set_updated_data(merged)
                            if needs_refresh:
                                await coordinator.async_request_refresh()
        except asyncio.CancelledError:
            break
        except Exception as err:
            _LOGGER.debug("Home Connect Local SSE disconnected (%s), reconnecting in 10s", err)
        await asyncio.sleep(10)


def _register_services(hass: HomeAssistant) -> None:
    """Register domain services once across all config entries."""
    if hass.services.has_service(DOMAIN, SERVICE_SET_FEATURE):
        return

    async def handle_set_feature(call: ServiceCall) -> None:
        did = int(call.data["device_id"])
        feature = str(call.data["feature"])
        value = call.data["value"]
        for entry_data in hass.data.get(DOMAIN, {}).values():
            ok = await async_send_command(
                hass, entry_data["base_url"], did, "/set", {"feature": feature, "value": value}
            )
            if ok:
                await entry_data["coordinator"].async_request_refresh()
                return

    async def handle_select_program(call: ServiceCall) -> None:
        did = int(call.data["device_id"])
        program = str(call.data["program"])
        for entry_data in hass.data.get(DOMAIN, {}).values():
            ok = await async_send_command(
                hass, entry_data["base_url"], did, "/select-program", {"program": program}
            )
            if ok:
                await entry_data["coordinator"].async_request_refresh()
                return

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_FEATURE,
        handle_set_feature,
        schema=vol.Schema(
            {
                vol.Required("device_id"): cv.positive_int,
                vol.Required("feature"): cv.string,
                vol.Required("value"): object,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SELECT_PROGRAM,
        handle_select_program,
        schema=vol.Schema(
            {
                vol.Required("device_id"): cv.positive_int,
                vol.Required("program"): cv.string,
            }
        ),
    )


def register_dynamic_device_entities(
    entry: ConfigEntry,
    coordinator: DataUpdateCoordinator,
    async_add_entities: Any,
    build_for_device: Callable[[dict[str, Any]], list[Any]],
) -> None:
    """Create entities for current appliances and any added later at runtime."""
    known_ids: set[int] = set()

    def _check_devices() -> None:
        devices = (coordinator.data or {}).get("devices", [])
        new_entities: list[Any] = []
        for dev in devices:
            did = dev.get("device_id")
            if did is None or did in known_ids:
                continue
            known_ids.add(did)
            new_entities.extend(build_for_device(dev))
        if new_entities:
            async_add_entities(new_entities)

    _check_devices()
    entry.async_on_unload(coordinator.async_add_listener(_check_devices))


def device_by_id(coordinator: DataUpdateCoordinator, device_id: int) -> dict[str, Any]:
    """Return latest device dict by device_id from coordinator data."""
    for dev in (coordinator.data or {}).get("devices", []):
        if dev.get("device_id") == device_id:
            return dev
    return {}
