# How one simulated second works

The Python process (`python/main.py`) owns the simulated plant state. It tracks
the mixed coolant temperature, coolant flow, and inlet temperature. Three
virtual temperature instruments read the same plant state. The configured
compromised sensor can instead report a fixed false value (`100.0 °C` on Sensor
3 by default), while the physical plant temperature continues to evolve
independently.

At the start of each interval, Python sends three temperatures, the current
flow, and the inlet temperature to OpenPLC over Modbus TCP. Measurements are
scaled by `10` so one 16-bit signed integer register represents one decimal
place. OpenPLC checks whether temperature sensors agree pairwise within `5 °C`:

- If all three agree pairwise, it averages all three.
- If exactly one pair agrees, it averages that pair and marks the third sensor
  rejected.
- If overlapping pairs agree without unanimous consensus (or no pair agrees),
  the PLC marks the vote invalid (`%QX0.4 = FALSE`) and commands `100%` pump
  speed as a fail-safe cooling fallback.

When a valid temperature is available, OpenPLC commands `0%` pump speed at or
below `60 °C`, `100%` at or above `85 °C`, and a linear ramp in between. It
opens the cooling valve (`%QX0.2`) whenever requested pump speed is above zero.
The high-temperature alarm (`%QX0.1`) activates at `90 °C`. A low-flow alarm
(`%QX0.3`) activates if measured flow stays below half the requested design
flow for `3` seconds. Coil `%QX1.0` (`Sensor_Fault_Active`) asserts whenever
any sensor is rejected or consensus is lost.

Python reads the controller outputs and advances the thermal balance:

- `Heat removed (kW) = mass flow (kg/s) * specific heat (kJ/(kg·K)) * (outlet temperature (°C) - inlet temperature (°C))`
- `Next temperature (°C) = current temperature + (heat input - heat removed) * elapsed seconds / thermal capacity (kJ/K)`

After advancing the physical model, Python also mirrors the true plant
temperature, heat input (`kW`), and heat removed (`kW`) into display-only
telemetry registers `%MW7..%MW9` so **FUXA SCADA** can plot true thermal state
against reported sensors and the PLC's voted reading without exposing true
plant state to the PLC control logic.

## Modbus register & FUXA tag map

In Python (`pymodbus`), addresses are **zero-based**, where `B` is
`PLC_HOLDING_REGISTER_BASE` (`1024` for containerized OpenPLC v3, `0` for
OpenPLC Runtime v4). In **FUXA** (`ModbusTCP`), addresses are **one-based**
(`B + offset + 1`, so `1025..1034` for OpenPLC v3 holding registers and `1..9`
for coils).

| Signal | PLC location | Python 0-based | FUXA 1-based (`memaddress`) | Scale | Direction |
|---|---|---:|---:|---|---|
| Sensor 1 temperature | `%MW0` | Holding `B+0` | `1025` (`400000`) | `/ 10` (`°C`) | Python → PLC / FUXA |
| Sensor 2 temperature | `%MW1` | Holding `B+1` | `1026` (`400000`) | `/ 10` (`°C`) | Python → PLC / FUXA |
| Sensor 3 temperature | `%MW2` | Holding `B+2` | `1027` (`400000`) | `/ 10` (`°C`) | Python → PLC / FUXA |
| Coolant flow | `%MW3` | Holding `B+3` | `1028` (`400000`) | `/ 10` (`L/min`) | Python → PLC / FUXA |
| Coolant inlet temp | `%MW4` | Holding `B+4` | `1029` (`400000`) | `/ 10` (`°C`) | Python → PLC / FUXA |
| Voted temperature | `%MW5` | Holding `B+5` | `1030` (`400000`) | `/ 10` (`°C`) | PLC → Python / FUXA |
| Pump speed percent | `%MW6` | Holding `B+6` | `1031` (`400000`) | `1` (`%`) | PLC → Python / FUXA |
| True plant temp (telemetry) | `%MW7` | Holding `B+7` | `1032` (`400000`) | `/ 10` (`°C`) | Python → FUXA (via PLC) |
| Heat input (telemetry) | `%MW8` | Holding `B+8` | `1033` (`400000`) | `/ 10` (`kW`) | Python → FUXA (via PLC) |
| Heat removed (telemetry) | `%MW9` | Holding `B+9` | `1034` (`400000`) | `/ 10` (`kW`) | Python → FUXA (via PLC) |
| Cooling enable | `%QX0.0` | Coil `0` | `1` (`000000`) | `Bool` | PLC → Python / FUXA |
| High-temperature alarm | `%QX0.1` | Coil `1` | `2` (`000000`) | `Bool` | PLC → Python / FUXA |
| Cooling valve open | `%QX0.2` | Coil `2` | `3` (`000000`) | `Bool` | PLC → Python / FUXA |
| Low-flow alarm | `%QX0.3` | Coil `3` | `4` (`000000`) | `Bool` | PLC → Python / FUXA |
| Sensor vote valid | `%QX0.4` | Coil `4` | `5` (`000000`) | `Bool` | PLC → Python / FUXA |
| Sensor 1 rejected | `%QX0.5` | Coil `5` | `6` (`000000`) | `Bool` | PLC → Python / FUXA |
| Sensor 2 rejected | `%QX0.6` | Coil `6` | `7` (`000000`) | `Bool` | PLC → Python / FUXA |
| Sensor 3 rejected | `%QX0.7` | Coil `7` | `8` (`000000`) | `Bool` | PLC → Python / FUXA |
| Sensor fault active | `%QX1.0` | Coil `8` | `9` (`000000`) | `Bool` | PLC → FUXA |

## Model assumptions

This is a lumped, well-mixed coolant model for an educational CPS experiment.
It assumes constant water density and heat capacity, a fixed `25 °C` inlet
temperature, a `100 kJ/K` effective thermal capacity, and a linear
pump-speed-to-flow relationship up to `12 L/min`. It does not model fission
dynamics, boiling, pipe pressure, heat-exchanger transients, or real nuclear
plant safety limits.
