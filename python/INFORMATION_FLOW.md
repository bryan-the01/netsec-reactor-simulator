# How one simulated second works

The Python process owns the simulated plant state. It tracks the mixed coolant
temperature, coolant flow, and inlet temperature. Three virtual temperature
instruments read the same plant state. The configured compromised sensor can
instead report a fixed false value, while the physical temperature continues to
be calculated independently.

At the start of each interval, Python sends three temperatures, the current
flow, and the inlet temperature to OpenPLC over Modbus TCP. The measurements
are scaled by ten so one register represents a value to one decimal place.
OpenPLC checks whether temperature sensors agree within 5 C. When exactly one
pair agrees, it uses their average and marks the other sensor rejected. If all
three agree pairwise, it averages all three. Overlapping pairs without unanimous
agreement are ambiguous, so the PLC marks the temperature unavailable and
requests 100% pump speed as the cooling fallback.

When a valid temperature is available, the PLC requests 0% pump speed at or
below 60 C, 100% at or above 85 C, and a linear value between those points.
It enables the cooling valve whenever the requested speed is above zero.
The high-temperature alarm activates at 90 C. A low-flow alarm activates if
measured flow stays below half the requested design flow for three seconds.

Python reads the controller outputs and advances the process model. Pump speed,
cooling enable, and valve state determine a target coolant flow. Flow approaches
that target at no more than 3 L/min per second. The model converts flow from
liters per minute to kilograms per second, then calculates heat carried away:

Heat removed (kW) = mass flow (kg/s) x specific heat (kJ/kg-K) x
(outlet temperature (C) - inlet temperature (C)).

It updates the mixed coolant temperature from the net heat:

Next temperature (C) = current temperature + (heat input - heat removed) x
elapsed seconds / thermal capacity (kJ/K).

The live run increases heat input from 20 kW to 40 kW after 30 simulated
seconds. Offline comparison mode holds heat input at 20 kW and runs fixed pump
speeds of 25% and 75%. Each run writes sensor readings, controller outputs,
flow, heat input, heat removed, and the next temperature to a timestamped CSV
under python/results/.

## Modbus register map

All addresses are zero-based. The core controller map uses seven `%MW` words
and eight coils. `B` below is `PLC_HOLDING_REGISTER_BASE`: use 0 for OpenPLC v4
and 1024 for the OpenPLC v3 runtime bundled with GRFICS. The separate SCADA
compatibility map later in this document extends the server through holding
register 109 and coil 40.

| Signal | PLC location | Modbus address | Direction |
|---|---|---:|---|
| Sensor 1 temperature x10 | %MW0 | Holding B+0 | Python to PLC |
| Sensor 2 temperature x10 | %MW1 | Holding B+1 | Python to PLC |
| Sensor 3 temperature x10 | %MW2 | Holding B+2 | Python to PLC |
| Coolant flow x10 | %MW3 | Holding B+3 | Python to PLC |
| Inlet temperature x10 | %MW4 | Holding B+4 | Python to PLC |
| Voted temperature x10 | %MW5 | Holding B+5 | PLC to Python/HMI |
| Pump speed percent | %MW6 | Holding B+6 | PLC to Python/HMI |
| Cooling enable | %QX0.0 | Coil 0 | PLC to Python/HMI |
| High-temperature alarm | %QX0.1 | Coil 1 | PLC to Python/HMI |
| Cooling valve open | %QX0.2 | Coil 2 | PLC to Python |
| Low-flow alarm | %QX0.3 | Coil 3 | PLC to Python/HMI |
| Sensor vote valid | %QX0.4 | Coil 4 | PLC to HMI |
| Sensor 1 rejected | %QX0.5 | Coil 5 | PLC to HMI |
| Sensor 2 rejected | %QX0.6 | Coil 6 | PLC to HMI |
| Sensor 3 rejected | %QX0.7 | Coil 7 | PLC to HMI |

The GRFICS bridge scales the calculated coolant flow against the 12 L/min
design flow and sends it to the Feed 2 visual input. It also sends the
temperature-derived purge setpoint used by Alex's current visualization.
That purge setpoint is a display mapping, not a calculated plant pressure.

### GRFICS Scada-LTS compatibility map

The Structured Text mirrors the reactor state into the stock `TenEastView1`
points so the graphic can read the same PLC that runs the reactor controller.

| Graphic point | PLC location | Modbus address | Display source |
|---|---|---:|---|
| Feed2 valve | %QW102 | Holding 102 | Coolant flow / 12 L/min |
| Feed2 flow | %QW103 | Holding 103 | Coolant flow / 12 L/min |
| Purge valve | %QW104 | Holding 104 | Temperature display mapping |
| Purge flow | %QW105 | Holding 105 | Temperature display mapping |
| Pressure | %QW108 | Holding 108 | Temperature display proxy |
| Level | %QW109 | Holding 109 | Coolant-flow display proxy |
| Run indicator | %QX5.0 | Coil 40 | PLC program running |

The stock `TenEastView1` data points at offsets 102-105 and 108-109 are input
registers by default. Change those six Scada-LTS point ranges to holding
registers while preserving their offsets and scaling. The Run point remains a
coil.

When this bridge owns the GRFICS Feed2 and Purge values, the PLC's stock
Modbus master must have zero configured devices. Use
`OpenPLC/mbconfig-grfics-reactor.cfg`; otherwise the stock polling loop writes
over the bridge values every 100 ms. The Modbus TCP server remains enabled.

## Model assumptions

This is a lumped, well-mixed coolant model for an educational CPS experiment.
It assumes constant water density and heat capacity, a fixed inlet temperature,
a 100 kJ/K effective thermal capacity, and a pump-speed-to-flow relationship
that is linear up to 12 L/min. It does not model fission dynamics, boiling,
pipe pressure, heat-exchanger behavior, or plant-specific safety limits.
