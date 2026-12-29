"""Select platform for the Home Connect Local integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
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
    """Set up Home Connect Local select entities."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    base_url = data["base_url"]
    entry_id = data["entry_id"]

    def _build_for_device(dev: dict[str, Any]) -> list[SelectEntity]:
        dev_info = build_device_info(dev, entry_id, base_url)
        st = dev.get("state") or {}
        entities: list[SelectEntity] = []

        # Program selection is strictly blocked on induction hobs
        if not is_hob_appliance(dev) and st.get("Programs"):
            entities.append(HCProgramSelect(coordinator, dev, dev_info, base_url))

        if is_hob_appliance(dev) and st.get("BridgeZoneSupported"):
            entities.append(HCHobBridgeZoneSelect(coordinator, dev, dev_info, base_url))

        return entities

    register_dynamic_device_entities(entry, coordinator, async_add_entities, _build_for_device)


class HCProgramSelect(CoordinatorEntity, SelectEntity):
    """Program selector using English labels mapped back to BSH program keys."""

    _attr_has_entity_name = True
    _attr_translation_key = "selected_program"
    _attr_icon = "mdi:pot-mix"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator)
        self._device_id = int(device["device_id"])
        self._dev_info = dev_info
        self._base_url = base_url
        self._attr_unique_id = f"hc_local_{self._device_id}_selected_program"

    @property
    def device_info(self) -> dict[str, Any]:
        return self._dev_info

    def _programs(self) -> list[dict[str, Any]]:
        st = device_by_id(self.coordinator, self._device_id).get("state") or {}
        return list(st.get("Programs") or [])

    @property
    def options(self) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for p in self._programs():
            lbl = p.get("label") or p.get("name")
            if lbl and lbl not in seen:
                seen.add(lbl)
                out.append(lbl)
        return out

    @property
    def current_option(self) -> str | None:
        st = device_by_id(self.coordinator, self._device_id).get("state") or {}
        sel = st.get("SelectedProgram")
        if not sel:
            return None
        for p in self._programs():
            if sel in (p.get("raw_label"), p.get("name"), p.get("label")):
                return p.get("label")
        return st.get("SelectedProgramLabel")

    async def async_select_option(self, option: str) -> None:
        raw_name = option
        for p in self._programs():
            if p.get("label") == option or p.get("name") == option:
                raw_name = p["name"]
                break
        if await async_send_command(
            self.hass, self._base_url, self._device_id, "/select-program", {"program": raw_name}
        ):
            await self.coordinator.async_request_refresh()


class HCHobBridgeZoneSelect(CoordinatorEntity, SelectEntity):
    """Flex/Bridge zone mode selector (SplitMode / JoinMode) on induction hob."""

    _attr_has_entity_name = True
    _attr_translation_key = "bridge_zones"
    _attr_icon = "mdi:link-variant"
    _attr_options = ["SplitMode", "JoinMode"]

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator)
        self._device_id = int(device["device_id"])
        self._dev_info = dev_info
        self._base_url = base_url
        self._attr_unique_id = f"hc_local_{self._device_id}_bridge_zones"

    @property
    def device_info(self) -> dict[str, Any]:
        return self._dev_info

    @property
    def current_option(self) -> str | None:
        st = device_by_id(self.coordinator, self._device_id).get("state") or {}
        return st.get("BridgeZoneMode")

    async def async_select_option(self, option: str) -> None:
        if await async_send_command(
            self.hass,
            self._base_url,
            self._device_id,
            "/set",
            {"feature": "Cooking.Hob.Setting.BridgeZoneMode", "value": option},
        ):
            await self.coordinator.async_request_refresh()
