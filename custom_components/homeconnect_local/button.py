"""Button platform for Home Connect Local control and refresh actions."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import register_dynamic_device_entities
from .const import DOMAIN, async_send_command, is_hob_appliance
from .sensor import build_device_info


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Home Connect Local button entities."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    base_url = data["base_url"]
    entry_id = data["entry_id"]

    def _build_for_device(dev: dict[str, Any]) -> list[ButtonEntity]:
        dev_info = build_device_info(dev, entry_id, base_url)
        buttons: list[ButtonEntity] = [
            HCActionButton(coordinator, dev, dev_info, base_url, "refresh", "/refresh", None, "mdi:refresh", EntityCategory.DIAGNOSTIC),
            HCActionButton(coordinator, dev, dev_info, base_url, "acknowledge_event", "/set", {"feature": "BSH.Common.Command.AcknowledgeEvent", "value": True}, "mdi:bell-check-outline"),
        ]
        # Safety: never expose remote Start / Pause / Stop buttons on induction hobs
        if not is_hob_appliance(dev):
            buttons.extend(
                [
                    HCActionButton(coordinator, dev, dev_info, base_url, "start", "/start", None, "mdi:play"),
                    HCActionButton(coordinator, dev, dev_info, base_url, "pause", "/pause", None, "mdi:pause"),
                    HCActionButton(coordinator, dev, dev_info, base_url, "stop", "/stop", None, "mdi:stop"),
                ]
            )
        return buttons

    register_dynamic_device_entities(entry, coordinator, async_add_entities, _build_for_device)


class HCActionButton(CoordinatorEntity, ButtonEntity):
    """Button entity invoking a Home Connect Local REST control action."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator,
        device: dict[str, Any],
        dev_info: dict[str, Any],
        base_url: str,
        key: str,
        path: str,
        payload: dict[str, Any] | None,
        icon: str,
        entity_category: EntityCategory | None = None,
    ) -> None:
        super().__init__(coordinator)
        self._device_id = int(device["device_id"])
        self._dev_info = dev_info
        self._base_url = base_url
        self._path = path
        self._payload = payload
        self._attr_translation_key = key
        self._attr_icon = icon
        self._attr_unique_id = f"hc_local_{self._device_id}_{key}"
        if entity_category is not None:
            self._attr_entity_category = entity_category

    @property
    def device_info(self) -> dict[str, Any]:
        return self._dev_info

    async def async_press(self) -> None:
        """Invoke REST action on Home Connect Local Server."""
        if await async_send_command(self.hass, self._base_url, self._device_id, self._path, self._payload):
            await self.coordinator.async_request_refresh()
