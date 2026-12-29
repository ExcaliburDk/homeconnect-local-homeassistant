"""Number platform for the Home Connect Local integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import device_by_id, register_dynamic_device_entities
from .const import DOMAIN, async_send_command, is_hob_appliance
from .sensor import build_device_info


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Home Connect Local number entities."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    base_url = data["base_url"]
    entry_id = data["entry_id"]

    def _build_for_device(dev: dict[str, Any]) -> list[NumberEntity]:
        dev_info = build_device_info(dev, entry_id, base_url)
        st = dev.get("state") or {}
        entities: list[NumberEntity] = []

        if st.get("AlarmClockSupported"):
            entities.append(HCKitchenTimerNumber(coordinator, dev, dev_info, base_url))

        if not is_hob_appliance(dev):
            entities.extend(
                [
                    HCOvenTargetTempNumber(coordinator, dev, dev_info, base_url),
                    HCProgramDurationNumber(coordinator, dev, dev_info, base_url),
                    HCDelayedStartNumber(coordinator, dev, dev_info, base_url),
                ]
            )
            if st.get("MeatProbeTargetSupported"):
                entities.append(HCMeatProbeTargetNumber(coordinator, dev, dev_info, base_url))

        return entities

    register_dynamic_device_entities(entry, coordinator, async_add_entities, _build_for_device)


class _BaseHCNumber(CoordinatorEntity, NumberEntity):
    _attr_has_entity_name = True
    _attr_mode = NumberMode.BOX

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

    async def _write_feature(self, feature: str, value: float | int) -> None:
        if await async_send_command(self.hass, self._base_url, self._device_id, "/set", {"feature": feature, "value": value}):
            await self.coordinator.async_request_refresh()


class HCOvenTargetTempNumber(_BaseHCNumber):
    _attr_translation_key = "setpoint_temperature"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 30
    _attr_native_max_value = 300
    _attr_native_step = 5

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator, device, dev_info, base_url)
        self._attr_unique_id = f"hc_local_{self._device_id}_setpoint_temp"

    @property
    def native_value(self) -> float | None:
        v = self._state().get("TargetTemperature")
        return float(v) if isinstance(v, (int, float)) else None

    async def async_set_native_value(self, value: float) -> None:
        await self._write_feature("Cooking.Oven.Option.SetpointTemperature", int(round(value)))


class HCProgramDurationNumber(_BaseHCNumber):
    _attr_translation_key = "duration_minutes"
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_min_value = 1
    _attr_native_max_value = 600
    _attr_native_step = 1

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator, device, dev_info, base_url)
        self._attr_unique_id = f"hc_local_{self._device_id}_duration_min"

    @property
    def native_value(self) -> float | None:
        sec = self._state().get("DurationSeconds")
        return round(float(sec) / 60) if isinstance(sec, (int, float)) else None

    async def async_set_native_value(self, value: float) -> None:
        await self._write_feature("BSH.Common.Option.Duration", int(round(value)) * 60)


class HCDelayedStartNumber(_BaseHCNumber):
    _attr_translation_key = "delayed_start_minutes"
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_min_value = 0
    _attr_native_max_value = 1439
    _attr_native_step = 1

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator, device, dev_info, base_url)
        self._attr_unique_id = f"hc_local_{self._device_id}_delay_min"

    @property
    def native_value(self) -> float | None:
        sec = self._state().get("StartInRelativeSeconds")
        return round(float(sec) / 60) if isinstance(sec, (int, float)) else 0

    async def async_set_native_value(self, value: float) -> None:
        await self._write_feature("BSH.Common.Option.StartInRelative", int(round(value)) * 60)


class HCKitchenTimerNumber(_BaseHCNumber):
    _attr_translation_key = "kitchen_timer_minutes"
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_min_value = 0
    _attr_native_max_value = 1440
    _attr_native_step = 1
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator, device, dev_info, base_url)
        self._attr_unique_id = f"hc_local_{self._device_id}_kitchen_timer_min"

    @property
    def native_value(self) -> float | None:
        sec = self._state().get("AlarmClockSeconds")
        return round(float(sec) / 60) if isinstance(sec, (int, float)) else 0

    async def async_set_native_value(self, value: float) -> None:
        await self._write_feature("BSH.Common.Setting.AlarmClock", int(round(value)) * 60)


class HCMeatProbeTargetNumber(_BaseHCNumber):
    _attr_translation_key = "meatprobe_target"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 30
    _attr_native_max_value = 99
    _attr_native_step = 1
    _attr_icon = "mdi:thermometer-probe"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], base_url: str) -> None:
        super().__init__(coordinator, device, dev_info, base_url)
        self._attr_unique_id = f"hc_local_{self._device_id}_meatprobe_target"

    @property
    def native_value(self) -> float | None:
        v = self._state().get("MeatProbeTarget")
        return float(v) if isinstance(v, (int, float)) else None

    async def async_set_native_value(self, value: float) -> None:
        await self._write_feature("Cooking.Oven.Option.MeatProbeTemperature", int(round(value)))
