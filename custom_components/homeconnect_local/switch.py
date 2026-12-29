"""Switch platform for the Home Connect Local integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import device_by_id, register_dynamic_device_entities
from .const import DOMAIN, async_send_command, is_hob_appliance
from .sensor import build_device_info


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Home Connect Local switch entities."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    base_url = data["base_url"]
    entry_id = data["entry_id"]

    def _build_for_device(dev: dict[str, Any]) -> list[SwitchEntity]:
        dev_info = build_device_info(dev, entry_id, base_url)
        st = dev.get("state") or {}
        entities: list[SwitchEntity] = []

        power_opts = st.get("PowerOptions") or []
        if not is_hob_appliance(dev) and "On" in power_opts and "Standby" in power_opts:
            entities.append(HCPowerSwitch(coordinator, dev, dev_info, base_url))

        if st.get("ChildLock") is not None:
            entities.append(HCChildLockSwitch(coordinator, dev, dev_info, base_url))

        if not is_hob_appliance(dev) and st.get("FastPreHeatSupported"):
            entities.append(HCFastPreHeatSwitch(coordinator, dev, dev_info, base_url))

        return entities

    register_dynamic_device_entities(entry, coordinator, async_add_entities, _build_for_device)


class _BaseHCSwitch(CoordinatorEntity, SwitchEntity):
    _attr_has_entity_name = True
    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator)
        self._device_id = int(device["device_id"])
        self._dev_info = dev_info
        self._base_url = base_url

    @property
    def device_info(self) -> dict[str, Any]:
        return self._dev_info

    def _state(self) -> dict[str, Any]:
        return device_by_id(self.coordinator, self._device_id).get("state") or {}

    async def _set_feature(self, feature: str, value: Any) -> None:
        if await async_send_command(self.hass, self._base_url, self._device_id, "/set", {"feature": feature, "value": value}):
            await self.coordinator.async_request_refresh()


class HCPowerSwitch(_BaseHCSwitch):
    _attr_translation_key = "power"
    _attr_icon = "mdi:power"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator, device, dev_info, base_url)
        self._attr_unique_id = f"hc_local_{self._device_id}_power_switch"

    @property
    def is_on(self) -> bool:
        return self._state().get("PowerState") == "On"

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set_feature("BSH.Common.Setting.PowerState", "On")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set_feature("BSH.Common.Setting.PowerState", "Standby")


class HCChildLockSwitch(_BaseHCSwitch):
    _attr_translation_key = "child_lock"
    _attr_icon = "mdi:lock-outline"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator, device, dev_info, base_url)
        self._attr_unique_id = f"hc_local_{self._device_id}_child_lock_switch"

    @property
    def is_on(self) -> bool:
        return bool(self._state().get("ChildLock"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set_feature("BSH.Common.Setting.ChildLock", True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set_feature("BSH.Common.Setting.ChildLock", False)


class HCFastPreHeatSwitch(_BaseHCSwitch):
    _attr_translation_key = "fast_preheat"
    _attr_icon = "mdi:fire"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator, device, dev_info, base_url)
        self._attr_unique_id = f"hc_local_{self._device_id}_fast_preheat_switch"

    @property
    def is_on(self) -> bool:
        return bool(self._state().get("FastPreHeat"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set_feature("Cooking.Oven.Option.FastPreHeat", True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set_feature("Cooking.Oven.Option.FastPreHeat", False)
