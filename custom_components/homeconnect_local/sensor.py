"""Sensor platform for the Home Connect Local integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import device_by_id, register_dynamic_device_entities
from .const import (
    DOMAIN,
    HOB_ZONE_NAMES,
    compute_finish_time,
    format_enum_label,
    is_hob_appliance,
)


def build_server_device_info(
    entry_id: str, base_url: str, status_data: dict[str, Any]
) -> dict[str, Any]:
    """Build Home Assistant DeviceInfo for the Home Connect Local Server hub."""
    return {
        "identifiers": {(DOMAIN, "server", entry_id)},
        "name": status_data.get("home_name") or "Home Connect Local Server",
        "manufacturer": "Home Connect Local",
        "model": "Home Connect Local Bridge",
        "sw_version": status_data.get("version"),
        "configuration_url": base_url,
    }


def build_device_info(
    device: dict[str, Any], entry_id: str, base_url: str
) -> dict[str, Any]:
    """Build Home Assistant DeviceInfo for a Home Connect appliance."""
    haid = str(device.get("haid") or device["device_id"])
    brand = device.get("brand") or "Siemens"
    model = device.get("model") or device.get("vib") or device.get("type") or "Appliance"
    return {
        "identifiers": {(DOMAIN, "device", haid)},
        "name": device.get("name") or f"{brand} {model}",
        "manufacturer": brand,
        "model": f"{model} ({device.get('connection_type') or 'AES'})",
        "configuration_url": base_url,
        "via_device": (DOMAIN, "server", entry_id),
    }


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Home Connect Local sensor entities."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    base_url = data["base_url"]
    entry_id = data["entry_id"]

    status_data = (coordinator.data or {}).get("status", {})
    server_info = build_server_device_info(entry_id, base_url, status_data)
    async_add_entities(
        [
            HCServerStatusSensor(coordinator, entry_id, server_info),
            HCServerVersionSensor(coordinator, entry_id, server_info),
            HCServerApplianceCountSensor(coordinator, entry_id, server_info),
            HCServerConnectedCountSensor(coordinator, entry_id, server_info),
        ]
    )

    def _build_for_device(dev: dict[str, Any]) -> list[SensorEntity]:
        dev_info = build_device_info(dev, entry_id, base_url)
        st = dev.get("state") or {}
        entities: list[SensorEntity] = [
            HCApplianceStateSensor(coordinator, dev, dev_info),
            HCApplianceProgramSensor(coordinator, dev, dev_info),
            HCApplianceRemainingTimeSensor(coordinator, dev, dev_info),
            HCApplianceFinishTimeSensor(coordinator, dev, dev_info),
            HCApplianceElapsedTimeSensor(coordinator, dev, dev_info),
            HCApplianceProgressSensor(coordinator, dev, dev_info),
            HCApplianceTotalRunsSensor(coordinator, dev, dev_info),
            HCApplianceTotalRuntimeSensor(coordinator, dev, dev_info),
            HCApplianceHostSensor(coordinator, dev, dev_info),
            HCApplianceHaidSensor(coordinator, dev, dev_info),
            HCApplianceTransportSensor(coordinator, dev, dev_info),
        ]

        if is_hob_appliance(dev):
            zone_ids = sorted(
                {str(z["zone_id"]) for z in (st.get("Zones") or []) if z.get("zone_id")}
                | {"100", "200", "300", "400"},
                key=lambda x: int(x),
            )
            for zid in zone_ids:
                entities.append(HCHobZonePowerSensor(coordinator, dev, dev_info, zid))
                entities.append(HCHobZoneStateSensor(coordinator, dev, dev_info, zid))
        else:
            entities.extend(
                [
                    HCApplianceCurrentTempSensor(coordinator, dev, dev_info),
                    HCApplianceTargetTempSensor(coordinator, dev, dev_info),
                ]
            )
            if st.get("MeatProbeTargetSupported") or st.get("MeatprobeTemperature") is not None:
                entities.append(HCApplianceMeatProbeTempSensor(coordinator, dev, dev_info))

        return entities

    register_dynamic_device_entities(entry, coordinator, async_add_entities, _build_for_device)


class _BaseServerSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry_id: str, dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator)
        self._entry_id = entry_id
        self._dev_info = dev_info

    @property
    def device_info(self) -> dict[str, Any]:
        return self._dev_info


class HCServerStatusSensor(_BaseServerSensor):
    _attr_translation_key = "server_status"
    _attr_icon = "mdi:server-network"

    def __init__(self, coordinator, entry_id: str, dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, entry_id, dev_info)
        self._attr_unique_id = f"hc_local_server_status_{entry_id}"

    @property
    def native_value(self) -> str:
        return "Connected" if (self.coordinator.last_update_success and self.coordinator.data) else "Disconnected"


class HCServerVersionSensor(_BaseServerSensor):
    _attr_translation_key = "server_version"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:tag-outline"

    def __init__(self, coordinator, entry_id: str, dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, entry_id, dev_info)
        self._attr_unique_id = f"hc_local_server_version_{entry_id}"

    @property
    def native_value(self) -> str | None:
        return ((self.coordinator.data or {}).get("status") or {}).get("version")


class HCServerApplianceCountSensor(_BaseServerSensor):
    _attr_translation_key = "server_appliances"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:devices"

    def __init__(self, coordinator, entry_id: str, dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, entry_id, dev_info)
        self._attr_unique_id = f"hc_local_server_appliances_{entry_id}"

    @property
    def native_value(self) -> int:
        return len((self.coordinator.data or {}).get("devices", []))


class HCServerConnectedCountSensor(_BaseServerSensor):
    _attr_translation_key = "server_connected_appliances"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:lan-connect"

    def __init__(self, coordinator, entry_id: str, dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, entry_id, dev_info)
        self._attr_unique_id = f"hc_local_server_connected_{entry_id}"

    @property
    def native_value(self) -> int:
        devices = (self.coordinator.data or {}).get("devices", [])
        return sum(1 for d in devices if d.get("connected"))


class HCApplianceBaseSensor(CoordinatorEntity, SensorEntity):
    """Base sensor reading from a Home Connect appliance."""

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

    def _stats(self) -> dict[str, Any]:
        return ((self.coordinator.data or {}).get("statistics") or {}).get(self._device_id) or {}


class HCApplianceStateSensor(HCApplianceBaseSensor):
    _attr_translation_key = "operation_state"
    _attr_icon = "mdi:state-machine"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_operation_state"

    @property
    def native_value(self) -> str:
        dev = self._device()
        if not dev.get("connected"):
            return "Offline"
        op = self._state().get("OperationState")
        return format_enum_label(op) or "Connected"


class HCApplianceProgramSensor(HCApplianceBaseSensor):
    _attr_translation_key = "program"
    _attr_icon = "mdi:format-list-bulleted"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_program"

    @property
    def native_value(self) -> str | None:
        st = self._state()
        return (
            st.get("ActiveProgramLabel")
            or st.get("SelectedProgramLabel")
            or format_enum_label(st.get("ActiveProgram") or st.get("SelectedProgram"))
        )


class HCApplianceRemainingTimeSensor(HCApplianceBaseSensor):
    _attr_translation_key = "remaining_time"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_suggested_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_remaining_time"

    @property
    def native_value(self) -> int | None:
        val = self._state().get("RemainingSeconds")
        return int(val) if isinstance(val, (int, float)) else None


class HCApplianceElapsedTimeSensor(HCApplianceBaseSensor):
    _attr_translation_key = "elapsed_time"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_suggested_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_elapsed_time"

    @property
    def native_value(self) -> int | None:
        val = self._state().get("ElapsedSeconds")
        return int(val) if isinstance(val, (int, float)) else None


class HCApplianceFinishTimeSensor(HCApplianceBaseSensor):
    _attr_translation_key = "finish_time"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_finish_time"

    @property
    def native_value(self):
        return compute_finish_time(self._state(), self._device().get("last_seen"))


class HCApplianceProgressSensor(HCApplianceBaseSensor):
    _attr_translation_key = "progress"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:progress-clock"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_progress"

    @property
    def native_value(self) -> float | None:
        val = self._state().get("ProgressPercent")
        return float(val) if isinstance(val, (int, float)) else None


class HCApplianceCurrentTempSensor(HCApplianceBaseSensor):
    _attr_translation_key = "current_temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_current_temp"

    @property
    def native_value(self) -> float | None:
        val = self._state().get("CurrentTemperature")
        return float(val) if isinstance(val, (int, float)) else None


class HCApplianceTargetTempSensor(HCApplianceBaseSensor):
    _attr_translation_key = "target_temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_target_temp"

    @property
    def native_value(self) -> float | None:
        val = self._state().get("TargetTemperature")
        return float(val) if isinstance(val, (int, float)) else None


class HCApplianceMeatProbeTempSensor(HCApplianceBaseSensor):
    _attr_translation_key = "meatprobe_temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_meatprobe_temp"

    @property
    def native_value(self) -> float | None:
        val = self._state().get("MeatprobeTemperature")
        return float(val) if isinstance(val, (int, float)) else None


class HCApplianceTotalRunsSensor(HCApplianceBaseSensor):
    _attr_translation_key = "total_runs"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:counter"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_total_runs"

    @property
    def native_value(self) -> int:
        return int(self._stats().get("total_runs") or 0)


class HCApplianceTotalRuntimeSensor(HCApplianceBaseSensor):
    _attr_translation_key = "total_runtime"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_suggested_unit_of_measurement = UnitOfTime.HOURS
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_total_runtime"

    @property
    def native_value(self) -> int:
        return int(self._stats().get("total_runtime_seconds") or 0)


class HCApplianceHostSensor(HCApplianceBaseSensor):
    _attr_translation_key = "host"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:ip-network"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_host"

    @property
    def native_value(self) -> str | None:
        return self._device().get("host")


class HCApplianceHaidSensor(HCApplianceBaseSensor):
    _attr_translation_key = "haid"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:identifier"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_haid"

    @property
    def native_value(self) -> str | None:
        return self._device().get("haid")


class HCApplianceTransportSensor(HCApplianceBaseSensor):
    _attr_translation_key = "connection_type"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:shield-lock-outline"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any]) -> None:
        super().__init__(coordinator, device, dev_info)
        self._attr_unique_id = f"hc_local_{self._device_id}_transport"

    @property
    def native_value(self) -> str | None:
        return self._device().get("connection_type")


class _HCHobZoneBaseSensor(HCApplianceBaseSensor):
    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], zone_id: str) -> None:
        super().__init__(coordinator, device, dev_info)
        self._zone_id = zone_id
        self._zone_label = HOB_ZONE_NAMES.get(zone_id, f"Zone {zone_id}")

    def _zone(self) -> dict[str, Any]:
        for z in self._state().get("Zones") or []:
            if str(z.get("zone_id")) == self._zone_id:
                return z
        return {}


class HCHobZonePowerSensor(_HCHobZoneBaseSensor):
    _attr_icon = "mdi:pot-steam"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], zone_id: str) -> None:
        super().__init__(coordinator, device, dev_info, zone_id)
        self._attr_unique_id = f"hc_local_{self._device_id}_zone_{zone_id}_power"
        self._attr_name = f"{self._zone_label} Power Level"

    @property
    def native_value(self) -> str:
        z = self._zone()
        return str(z.get("PowerLevel") or "Off")


class HCHobZoneStateSensor(_HCHobZoneBaseSensor):
    _attr_icon = "mdi:stove"

    def __init__(self, coordinator, device: dict[str, Any], dev_info: dict[str, Any], zone_id: str) -> None:
        super().__init__(coordinator, device, dev_info, zone_id)
        self._attr_unique_id = f"hc_local_{self._device_id}_zone_{zone_id}_state"
        self._attr_name = f"{self._zone_label} State"

    @property
    def native_value(self) -> str:
        z = self._zone()
        return str(z.get("OperationState") or z.get("State") or "Inactive")
