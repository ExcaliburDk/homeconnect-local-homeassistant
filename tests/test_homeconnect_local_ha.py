"""Unit tests for Home Connect Local Home Assistant integration."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import py_compile
import sys
import types

ROOT = Path(__file__).resolve().parents[1]
COMP = ROOT / "custom_components" / "homeconnect_local"


def _stub_ha(monkeypatch):
    def _ensure_pkg(name: str, path: Path | None = None):
        mod = types.ModuleType(name)
        if path is not None:
            mod.__path__ = [str(path)]
        monkeypatch.setitem(sys.modules, name, mod)
        return mod

    for mod_name in (
        "homeassistant",
        "homeassistant.config_entries",
        "homeassistant.core",
        "homeassistant.const",
        "homeassistant.data_entry_flow",
        "homeassistant.helpers",
        "homeassistant.helpers.aiohttp_client",
        "homeassistant.helpers.config_validation",
        "homeassistant.helpers.entity_platform",
        "homeassistant.helpers.update_coordinator",
        "homeassistant.components",
        "homeassistant.components.sensor",
        "homeassistant.components.binary_sensor",
        "homeassistant.components.switch",
        "homeassistant.components.number",
        "homeassistant.components.select",
        "homeassistant.components.button",
        "homeassistant.components.light",
        "aiohttp",
        "voluptuous",
    ):
        _ensure_pkg(mod_name)

    sys.modules["homeassistant.config_entries"].ConfigEntry = object
    sys.modules["homeassistant.core"].HomeAssistant = object
    sys.modules["homeassistant.core"].ServiceCall = object
    sys.modules["homeassistant.helpers.aiohttp_client"].async_get_clientsession = lambda hass: None
    cv = sys.modules["homeassistant.helpers.config_validation"]
    cv.positive_int = int
    cv.string = str
    sys.modules["homeassistant.helpers.entity_platform"].AddEntitiesCallback = object
    coord = sys.modules["homeassistant.helpers.update_coordinator"]
    coord.CoordinatorEntity = type("CoordinatorEntity", (), {"__init__": lambda self, c: setattr(self, "coordinator", c)})
    coord.DataUpdateCoordinator = object
    coord.UpdateFailed = Exception

    const_mod = sys.modules["homeassistant.const"]
    const_mod.EntityCategory = type("EntityCategory", (), {"DIAGNOSTIC": "diagnostic"})
    const_mod.UnitOfTemperature = type("UnitOfTemperature", (), {"CELSIUS": "°C"})
    const_mod.UnitOfTime = type("UnitOfTime", (), {"SECONDS": "s", "MINUTES": "min", "HOURS": "h"})
    const_mod.PERCENTAGE = "%"

    sys.modules["aiohttp"].ClientTimeout = lambda **kw: kw
    vol = sys.modules["voluptuous"]
    vol.Schema = lambda x: x
    vol.Required = lambda *a, **kw: a[0]
    vol.Optional = lambda *a, **kw: a[0]

    for comp_name, cls_name in (
        ("sensor", "SensorEntity"),
        ("binary_sensor", "BinarySensorEntity"),
        ("switch", "SwitchEntity"),
        ("number", "NumberEntity"),
        ("select", "SelectEntity"),
        ("button", "ButtonEntity"),
        ("light", "LightEntity"),
    ):
        m = sys.modules[f"homeassistant.components.{comp_name}"]
        setattr(m, cls_name, type(cls_name, (), {}))
        setattr(m, f"{cls_name[:-6]}DeviceClass", type("DC", (), {
            "DURATION": "duration", "TIMESTAMP": "timestamp", "TEMPERATURE": "temperature",
            "CONNECTIVITY": "connectivity", "RUNNING": "running", "DOOR": "door",
            "PROBLEM": "problem", "PLUG": "plug", "SWITCH": "switch",
        }))
        if comp_name == "sensor":
            m.SensorStateClass = type("SC", (), {"MEASUREMENT": "measurement", "TOTAL_INCREASING": "total_increasing"})
        if comp_name == "number":
            m.NumberMode = type("NM", (), {"BOX": "box"})
        if comp_name == "light":
            m.ColorMode = type("CM", (), {"ONOFF": "onoff"})

    _ensure_pkg("custom_components", ROOT / "custom_components")
    pkg = _ensure_pkg("custom_components.homeconnect_local", COMP)

    def _load(subname: str):
        fq = f"custom_components.homeconnect_local.{subname}" if subname != "__init__" else "custom_components.homeconnect_local"
        path = COMP / f"{subname}.py"
        spec = importlib.util.spec_from_file_location(fq, path)
        mod = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, fq, mod)
        spec.loader.exec_module(mod)
        return mod

    pkg.const = _load("const")
    pkg.init = _load("__init__")
    pkg.sensor = _load("sensor")
    pkg.binary_sensor = _load("binary_sensor")
    pkg.switch = _load("switch")
    pkg.number = _load("number")
    pkg.button = _load("button")
    pkg.select = _load("select")
    pkg.light = _load("light")
    pkg.diagnostics = _load("diagnostics")
    return pkg


def test_python_syntax_all_component_files(tmp_path):
    for py_file in COMP.glob("*.py"):
        py_compile.compile(str(py_file), cfile=str(tmp_path / f"{py_file.stem}.pyc"), doraise=True)


def test_manifests_and_translations():
    manifest = json.loads((COMP / "manifest.json").read_text(encoding="utf-8"))
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    strings = json.loads((COMP / "strings.json").read_text(encoding="utf-8"))
    en = json.loads((COMP / "translations" / "en.json").read_text(encoding="utf-8"))

    assert manifest["domain"] == "homeconnect_local"
    assert manifest["iot_class"] == "local_push"
    assert manifest["config_flow"] is True
    assert hacs["name"] == "Home Connect Local"
    assert strings == en


def test_helpers_sse_diagnostics_and_hob_safety(monkeypatch):
    pkg = _stub_ha(monkeypatch)
    const = pkg.const
    init_mod = pkg.init
    diag = pkg.diagnostics

    assert const.is_hob_appliance({"type": "Hob"}) is True
    assert const.is_hob_appliance({"type": "Oven"}) is False
    assert const.format_enum_label("TopBottomHeating") == "Top Bottom Heating"

    ft = const.compute_finish_time({"OperationState": "Run", "RemainingSeconds": 600}, 1700000000.0)
    assert ft is not None and ft.minute == 23

    cur = {"devices": [{"device_id": 2, "name": "Oven", "state": {"OperationState": "Inactive"}}], "status": {}, "statistics": {}}
    _, needs_refresh = init_mod.apply_sse_event(cur, {"type": "device_update", "device_id": 2})
    assert needs_refresh is True

    scrubbed = diag._sanitize({"psk64": "SECRET1", "iv64": "SECRET2", "host": "10.0.0.95", "name": "Oven"})
    assert scrubbed["psk64"] == "**redacted**"
    assert scrubbed["iv64"] == "**redacted**"
    assert scrubbed["host"] == "**redacted**"
    assert scrubbed["name"] == "Oven"

    # Exercise every platform's async_setup_entry and verify Hob safety lock
    import asyncio

    hob = {
        "device_id": 1,
        "name": "SIEMENS EX877LYV1E",
        "haid": "HOB1",
        "brand": "SIEMENS",
        "type": "Hob",
        "connection_type": "AES",
        "connected": True,
        "host": "10.0.0.191",
        "state": {
            "OperationState": "Inactive",
            "ChildLock": False,
            "AlarmClockSupported": True,
            "BridgeZoneSupported": True,
            "BridgeZoneMode": "SplitMode",
            "Zones": [{"zone_id": "100", "PowerLevel": "Off", "OperationState": "Inactive"}],
            "Programs": [{"name": "Dummy", "label": "Dummy"}],
        },
    }
    oven = {
        "device_id": 2,
        "name": "SIEMENS HB876GDS6S",
        "haid": "OVEN1",
        "brand": "SIEMENS",
        "type": "Oven",
        "connection_type": "AES",
        "connected": True,
        "host": "10.0.0.95",
        "state": {
            "OperationState": "Inactive",
            "PowerState": "Standby",
            "PowerOptions": ["On", "Standby"],
            "DoorState": "Closed",
            "FastPreHeatSupported": True,
            "FastPreHeat": False,
            "MeatProbeTargetSupported": True,
            "AlarmClockSupported": True,
            "LightSettingFeature": "Cooking.Oven.Setting.OvenLightDuringOperation",
            "InteriorLightOn": False,
            "Programs": [{"name": "Cooking.Oven.Program.HeatingMode.HotAir", "raw_label": "HotAir", "label": "Hot Air (4D / Fan)"}],
        },
    }

    class FakeCoord:
        last_update_success = True
        data = {"devices": [hob, oven], "status": {"version": "1.0.0"}, "statistics": {1: {"total_runs": 0}, 2: {"total_runs": 3}}}
        def async_add_listener(self, fn):
            return lambda: None

    class FakeEntry:
        entry_id = "e1"
        def async_on_unload(self, cb):
            pass

    class FakeHass:
        data = {"homeconnect_local": {"e1": {"coordinator": FakeCoord(), "base_url": "http://10.0.0.181:5002", "entry_id": "e1"}}}

    async def _run_platforms():
        added = []
        for mod in (pkg.sensor, pkg.binary_sensor, pkg.switch, pkg.number, pkg.select, pkg.button, pkg.light):
            await mod.async_setup_entry(FakeHass(), FakeEntry(), added.extend)
        return added

    entities = asyncio.run(_run_platforms())
    unique_ids = {getattr(e, "_attr_unique_id", None) for e in entities}

    # Hob has Bridge Zone select + Refresh + Acknowledge Alert, NEVER Start/Pause/Stop/ProgramSelect
    assert "hc_local_1_bridge_zones" in unique_ids
    assert "hc_local_1_selected_program" not in unique_ids
    assert "hc_local_1_start" not in unique_ids
    assert "hc_local_1_pause" not in unique_ids
    assert "hc_local_1_stop" not in unique_ids

    # Oven has full control set
    assert "hc_local_2_selected_program" in unique_ids
    assert "hc_local_2_start" in unique_ids
    assert "hc_local_2_power_switch" in unique_ids
    assert "hc_local_2_fast_preheat_switch" in unique_ids
    assert "hc_local_2_interior_light" in unique_ids
    assert "hc_local_2_setpoint_temp" in unique_ids
    assert "hc_local_2_meatprobe_target" in unique_ids


def test_brand_assets_valid_png_and_dimensions():
    import struct

    brand_dir = COMP / "brand"
    for fname, exp_w, exp_h in (("icon.png", 256, 256), ("icon@2x.png", 512, 512)):
        data = (brand_dir / fname).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        w, h = struct.unpack(">II", data[16:24])
        assert (w, h) == (exp_w, exp_h)

    for fname, min_h, max_h in (
        ("logo.png", 128, 256),
        ("logo@2x.png", 256, 512),
        ("dark_logo.png", 128, 256),
        ("dark_logo@2x.png", 256, 512),
    ):
        data = (brand_dir / fname).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        w, h = struct.unpack(">II", data[16:24])
        assert min_h <= h <= max_h
        assert w > h
