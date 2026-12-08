# Reactor-Inspired Thermal Control CPS (FUXA + OpenPLC)

This project combines an OpenPLC 2-of-3 temperature-sensor voting controller
and sensor-compromise (False-Data Injection) experiment with a Python
coolant-flow thermal model and a pre-configured **FUXA** web SCADA/HMI
dashboard. It is an educational CPS security simulation; it does not model a
complete nuclear reactor, plant safety systems, or real operating limits.

## Architecture

The primary stack runs on a standard Docker bridge network (`reactor-net`) with
three containers:

1. **`openplc`** (`./OpenPLC/Dockerfile`): Builds OpenPLC v3, automatically
   compiles [`OpenPLC/pous/programs/main.st`](OpenPLC/pous/programs/main.st),
   and boots directly into `RUN` mode with Modbus TCP enabled on port `502`.
2. **`fuxa`** (`frangoteam/fuxa:latest`): Web-based SCADA/HMI pre-seeded on
   first startup from [`fuxa/reactor.fuxap.json`](fuxa/reactor.fuxap.json) via
   [`fuxa/seed-project.js`](fuxa/seed-project.js). Includes:
   - **Reactor P&ID** view: Interactive coolant-loop schematic with animated
     hot/cold piping, valve `CV-101`, spinning pump `P-101`, color-mapped
     reactor core vessel, triple-sensor voting status matrix, alarm
     annunciator tiles, and live temperature trend chart.
   - **Thermal Trends** view: Full-width real-time temperature, pump/flow, and
     heat-balance (`kW`) charts comparing reported sensors, PLC voted
     temperature, and true plant temperature.
3. **`reactor-sim`** (`./python/Dockerfile`): Runs the lumped thermal-hydraulic
   plant and three virtual temperature sensors (with Sensor 3 compromised at
   `100.0 °C` by default), exchanging sensor inputs and PLC actuator commands
   over Modbus TCP every second.

> Legacy GRFICSv3 Compose files and the GRFICS visualization bridge are
> archived under [`legacy/grfics/`](legacy/grfics/README.md).

## Quick start (Linux, macOS, or Windows with Docker)

From the repository root:

```bash
docker compose up -d --build
```

Or use the platform launcher scripts (which wait for container health checks
and the first PLC control cycle before opening the browser):

- **Linux / macOS:**
  ```bash
  ./scripts/start-reactor-demo.sh
  ./scripts/stop-reactor-demo.sh
  ```
- **Windows:** Double-click **`Start Reactor Demo.cmd`** (and **`Stop Reactor Demo.cmd`** when finished).

### Operator endpoints

| Service | URL | Default Sign-in |
|---|---|---|
| **FUXA SCADA Operator View** | http://localhost:1881/home | None |
| **FUXA Visual Editor** | http://localhost:1881/editor | None |
| **OpenPLC Web Management** | http://localhost:8082/ | `openplc` / `openplc` |
| **OpenPLC Modbus TCP (host)** | `localhost:5020` (`502` inside Docker) | Modbus Slave ID `1` |

### Running without the sensor attack (or changing attack parameters)

By default, Sensor 3 reports a fixed false reading of `100.0 °C` while Sensors
1 and 2 report the true coolant temperature (demonstrating 2-of-3 outlier
rejection in FUXA). Override environment variables when launching Compose:

```bash
SENSOR_ATTACK_ENABLED=false docker compose up -d
```

Or test an external Modbus register-overwrite attack from the host against the
exposed OpenPLC Modbus port (`5020`):

```bash
PLC_IP=127.0.0.1 PLC_PORT=5020 PLC_HOLDING_REGISTER_BASE=1024 python3 python/attacker.py
```

### Resetting or customizing the FUXA dashboard

Edits saved in the FUXA Web Editor (`http://localhost:1881/editor`) persist in
the `reactor_fuxa_appdata` Docker volume. To re-seed FUXA from
`fuxa/reactor.fuxap.json` (or regenerate the JSON from
`fuxa/generate_project.py`):

```bash
python3 fuxa/generate_project.py
FUXA_FORCE_SEED=true docker compose up -d fuxa
```

## What the model calculates

Python represents one well-mixed coolant volume. At each step, pump speed sets
a target flow up to `12 L/min`, and flow approaches that target at no more than
`3 L/min` per second. Python converts flow to mass flow and calculates cooling
using the water heat balance:

- `Heat removed = mass flow * specific heat * (outlet temperature - inlet temperature)`
- `Next temperature = current temperature + (heat input - heat removed) * elapsed time / effective thermal capacity`

Current classroom-scale parameters: fixed `25 °C` inlet, water density
`1 kg/L`, specific heat `4.18 kJ/(kg·K)`, and effective thermal capacity
`100 kJ/K`. Live runs step heat input from `20 kW` to `40 kW` after `30`
simulated seconds.

## Sensor and PLC behavior

OpenPLC accepts a sensor vote when all three readings agree pairwise within
`5 °C`, or when exactly one sensor pair agrees and the third sensor is a clear
outlier. Overlapping pairs without unanimous agreement are ambiguous, so the
vote is marked unavailable (`%QX0.4 = FALSE`) and the PLC commands `100%` pump
speed as a fail-safe cooling fallback. With a valid vote, pump speed ramps
linearly from `0%` at `60 °C` to `100%` at `85 °C`. The high-temperature alarm
activates at `90 °C`, and the low-flow alarm activates when actual flow stays
below half the requested design flow for `3` seconds.

Exact register and FUXA tag addresses are documented in
[`python/INFORMATION_FLOW.md`](python/INFORMATION_FLOW.md).

## Local offline & host OpenPLC v4 usage

To run offline fixed-speed comparisons (`25%` and `75%` pump speed) without
Docker or OpenPLC:

```bash
python3 -m pip install -r python/requirements.txt
python3 python/main.py --compare --duration 60
```

To connect `python/main.py` or the desktop Tkinter panel (`python/hmi.py`) to a
local OpenPLC Runtime v4 on host port `502` (register base `0`):

```bash
python3 python/main.py --duration 90
python3 python/hmi.py
```

## Project files

| Path | Purpose |
|---|---|
| `docker-compose.yml` | Primary Docker stack: OpenPLC + FUXA SCADA + `reactor-sim` |
| `fuxa/reactor.fuxap.json` | Pre-built FUXA SCADA project (P&ID, trends, tags, alarms) |
| `fuxa/generate_project.py` | Deterministic generator for `fuxa/reactor.fuxap.json` |
| `fuxa/seed-project.js` | First-boot SQLite project seeder for the FUXA container |
| `OpenPLC/Dockerfile` | Self-contained OpenPLC v3 container build |
| `OpenPLC/docker-entrypoint.sh` | Auto-compiles `main.st` and boots OpenPLC in `RUN` mode |
| `OpenPLC/pous/programs/main.st` | 2-of-3 sensor voting, pump control, alarms, and telemetry |
| `python/reactor.py` | Coolant flow ramp and thermal energy balance |
| `python/sensor_bank.py` | Three virtual temperature sensors and FDI experiment |
| `python/main.py` | Live PLC control loop and offline fixed-speed comparison |
| `python/plc_module.py` | Modbus TCP client for sensors, outputs, and FUXA telemetry |
| `python/hmi.py` | Optional desktop Tkinter operator panel |
| `scripts/start-reactor-demo.sh` | One-command Linux/macOS launcher |
| `Start Reactor Demo.cmd` | One-click Windows launcher |
| `legacy/grfics/` | Archived GRFICSv3 Compose files and Modbus bridge |
