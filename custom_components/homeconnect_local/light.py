"""Light platform for Home Connect Local interior appliance lighting."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import device_by_id, register_dynamic_device_entities
from .const import DOMAIN, async_send_command
from .sensor import build_device_info


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Home Connect Local light entities."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    base_url = data["base_url"]
    entry_id = data["entry_id"]

    def _build_for_device(dev: dict[str, Any]) -> list[LightEntity]:
        st = dev.get("state") or {}
        if not st.get("LightSettingFeature"):
            return []
        dev_info = build_device_info(dev, entry_id, base_url)
        return [HCInteriorLight(coordinator, dev, dev_info, base_url)]

    register_dynamic_device_entities(entry, coordinator, async_add_entities, _build_for_device)


class HCInteriorLight(CoordinatorEntity, LightEntity):
    """Controls oven / appliance interior illumination."""

    _attr_has_entity_name = True
    _attr_translation_key = "interior_light"
    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = {ColorMode.ONOFF}

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator)
        self._device_id = int(device["device_id"])
        self._dev_info = dev_info
        self._base_url = base_url
        self._attr_unique_id = f"hc_local_{self._device_id}_interior_light"

    @property
    def device_info(self) -> dict[str, Any]:
        return self._dev_info

    @property
    def is_on(self) -> bool | None:
        st = device_by_id(self.coordinator, self._device_id).get("state") or {}
        val = st.get("InteriorLightOn")
        return bool(val) if val is not None else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        if await async_send_command(self.hass, self._base_url, self._device_id, "/light", {"on": True}):
            await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        if await async_send_command(self.hass, self._base_url, self._device_id, "/light", {"on": False}):
            await self.coordinator.async_request_refresh()
