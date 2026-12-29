# Home Connect Local for Home Assistant

HACS-compatible **local-push** Home Assistant integration for [HomeConnect-Local-Server](http://10.0.0.181:5002) (Bosch / Siemens / Neff / Gaggenau appliances over LAN without cloud dependency).

## Features

- **Real-time SSE Push + Fallback Polling:** Subscribes to `/events` for instant state updates alongside configurable REST polling (`/devices`, `/status`, `/devices/{id}/statistics`).
- **Siemens Oven (`HB876GDS6S`):** Program selector (English labels, Heating Modes grouped first), Start / Pause / Stop, Target Temperature, Duration, Delayed Start, Fast Pre-Heat, Power On/Standby, Interior Light, Kitchen Timer, Meat Probe telemetry & target, Run Statistics.
- **Siemens Induction Hob (`EX877LYV1E/01`):** Per-zone power levels & operation state (`Zones 100 / 200 / 300 / 400`), Child Lock switch, Bridge Zones (`SplitMode` / `JoinMode`), Kitchen Timer, **with strict safety blocking of remote heating-zone start**.
- **Diagnostics & Services:** Native HA Diagnostics download (with secrets redacted) plus `homeconnect_local.set_feature` and `homeconnect_local.select_program` services.

## Installation

### Option 1: HACS (Custom Repository)
1. Push this repository to GitHub (e.g., `ExcaliburDk/homeconnect-local-homeassistant`).
2. In Home Assistant: **HACS → Custom repositories → Add** as *Integration*.
3. Install **Home Connect Local** and restart Home Assistant.

### Option 2: Manual Install
1. Copy `custom_components/homeconnect_local` into your Home Assistant `/config/custom_components/homeconnect_local` directory.
2. Restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration → Home Connect Local**.
4. Enter your server IP (`10.0.0.181`) and port (`5002`).
