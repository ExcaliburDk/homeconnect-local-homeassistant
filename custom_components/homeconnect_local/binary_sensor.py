"""Binary sensor platform for the Home Connect Local integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import device_by_id, register_dynamic_device_entities
from .const import DOMAIN
from .sensor import build_device_info, build_server_device_info


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Home Connect Local binary sensors."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    base_url = data["base_url"]
    entry_id = data["entry_id"]

    status_data = (coordinator.data or {}).get("status", {})
    server_info = build_server_device_info(entry_id, base_url, status_data)
    async_add_entities([HCServerConnectedBinarySensor(coordinator, entry_id, server_info)])

    def _build_for_device(dev: dict[str, Any]) -> list[BinarySensorEntity]:
        dev_info = build_device_info(dev, entry_id, base_url)
        st = dev.get("state") or {}
        entities: list[BinarySensorEntity] = [
            HCApplianceOnlineBinarySensor(coordinator, dev, dev_info),
            HCApplianceRunningBinarySensor(coordinator, dev, dev_info),
            HCApplianceRemoteStartBinarySensor(coordinator, dev, dev_info),
            HCApplianceActiveEventBinarySensor(coordinator, dev, dev_info),
            HCApplianceCommErrorBinarySensor(coordinator, dev, dev_info),
        ]
        if st.get("DoorState") is not None:
            entities.append(HCApplianceDoorBinarySensor(coordinator, dev, dev_info))
        if st.get("WipeProtectionActive") is not None:
            entities.append(HCApplianceWipeProtectionBinarySensor(coordinator, dev, dev_info))
        if st.get("MeatProbeTargetSupported") or st.get("MeatprobePlugged") is not None:
            entities.append(HCApplianceMeatProbePluggedBinarySensor(coordinator, dev, dev_info))
        return entities

    register_dynamic_device_entities(entry, coordinator, async_add_entities, _build_for_device)


class HCServerConnectedBinarySensor(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "server_connected"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, entry_id: str, dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"hc_local_server_connected_{entry_id}"
        self._dev_info = dev_info

    @property
    def device_info(self) -> dict[str, Any]:
        return self._dev_info

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.last_update_success and self.coordinator.data)


class _BaseBinary(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator)
        self._device_id = int(device["device_id"])
        self._dev_info = dev_info

    @property
    def device_info(self) -> dict[str, Any]:
        return self._dev_info

    def _device(self) -> dict[str, Any]:
        return device_by_id(self.coordinator, self._device_id)

    def _state(self) -> dict[str, Any]:
        return self._device().get("state") or {}


class HCApplianceOnlineBinarySensor(_BaseBinary):
    _attr_translation_key = "online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_online"

    @property
    def is_on(self) -> bool:
        return bool(self._device().get("connected"))


class HCApplianceRunningBinarySensor(_BaseBinary):
    _attr_translation_key = "running"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_running"

    @property
    def is_on(self) -> bool:
        return self._state().get("OperationState") == "Run"


class HCApplianceDoorBinarySensor(_BaseBinary):
    _attr_translation_key = "door"
    _attr_device_class = BinarySensorDeviceClass.DOOR

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_door"

    @property
    def is_on(self) -> bool | None:
        door = self._state().get("DoorState")
        if door is None:
            return None
        return str(door).lower() == "open"


class HCApplianceRemoteStartBinarySensor(_BaseBinary):
    _attr_translation_key = "remote_start_allowed"
    _attr_icon = "mdi:play-network-outline"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_remote_start_allowed"

    @property
    def is_on(self) -> bool:
        return bool(self._state().get("RemoteControlStartAllowed"))


class HCApplianceActiveEventBinarySensor(_BaseBinary):
    _attr_translation_key = "active_alert"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_active_alert"

    @property
    def is_on(self) -> bool:
        return bool(self._state().get("ActiveEvents"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"events": self._state().get("ActiveEvents") or []}


class HCApplianceCommErrorBinarySensor(_BaseBinary):
    _attr_translation_key = "communication_error"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_comm_error"

    @property
    def is_on(self) -> bool:
        dev = self._device()
        return bool(not dev.get("connected") and dev.get("last_error"))


class HCApplianceWipeProtectionBinarySensor(_BaseBinary):
    _attr_translation_key = "wipe_protection"
    _attr_icon = "mdi:hand-wash-outline"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_wipe_protection"

    @property
    def is_on(self) -> bool:
        return bool(self._state().get("WipeProtectionActive"))


class HCApplianceMeatProbePluggedBinarySensor(_BaseBinary):
    _attr_translation_key = "meatprobe_plugged"
    _attr_device_class = BinarySensorDeviceClass.PLUG

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_meatprobe_plugged"

    @property
    def is_on(self) -> bool:
        return bool(self._state().get("MeatprobePlugged"))
