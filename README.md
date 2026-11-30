# Reactor-Inspired Thermal Control CPS

This project combines the team's OpenPLC temperature-control and sensor
compromise work with a coolant-flow model and Alex's GRFICS visualization
bridge. It is an educational simulation; it does not model a complete nuclear
reactor, plant safety systems, or real operating limits.

## What the model calculates

Python represents one well-mixed coolant volume. At each step, pump speed
sets a target flow up to 12 L/min, and flow approaches that target at no more
than 3 L/min per second. Python converts flow to mass flow and calculates
cooling using the water heat balance:

- Heat removed = mass flow x specific heat x (outlet temperature - inlet temperature)
- Next temperature = current temperature + (heat input - heat removed) x elapsed time / effective thermal capacity

The current assumptions are a fixed 25 C inlet, water density of 1 kg/L,
specific heat of 4.18 kJ/(kg K), and an effective thermal capacity of 100 kJ/K.
The live demo raises heat input from 20 kW to 40 kW after 30 simulated seconds.
These are classroom-scale assumptions; the model omits fission, boiling, pipe
pressure, and heat-exchanger dynamics.

## Sensor and PLC behavior

Three virtual temperature sensors observe the same simulated plant. The
sensor-compromise experiment can make one sensor report a fixed false
temperature while the plant's actual state continues independently. The
experiment is enabled by default on live runs; use the no-attack option for a
normal run.

OpenPLC accepts a sensor vote when all three readings agree pairwise within 5 C,
or when exactly one sensor pair agrees and the third sensor is a clear outlier.
Overlapping pairs without unanimous agreement are ambiguous, so the vote is
marked unavailable and the PLC requests 100% pump speed as a cooling fallback.
With a valid vote, pump speed ramps from 0% at 60 C to 100% at 85 C. The high
temperature alarm activates at 90 C. The low-flow alarm activates when actual
flow stays below half the requested design flow for three seconds.

The exact addresses and interval sequence are in [INFORMATION_FLOW.md](python/INFORMATION_FLOW.md).

## Local Windows demo

1. Start OpenPLC Runtime v4. In the Editor, open the OpenPLC folder, connect to
   the local Runtime, build and upload the project, and start it.
2. In the server settings, use TCP port 502 with seven holding registers and
   eight output coils, matching the included Reactor_Modbus_Server configuration.
3. From the repository root, install the Python dependency:

~~~powershell
python -m pip install -r .\python\requirements.txt
~~~

4. Run the offline comparison. This does not require a running PLC:

~~~powershell
python .\python\main.py --compare --duration 60
~~~

The comparison runs at fixed 25% and 75% pump speed and saves separate CSV
files under python/results/.

5. With OpenPLC RUNNING, launch the live simulation:

~~~powershell
python .\python\main.py --duration 90
~~~

To run without the compromised sensor, add --no-sensor-attack. To display the
current sensor values and PLC outputs in a separate window, install the
dependency above and run this command in another terminal:

~~~powershell
python .\python\hmi.py
~~~

## GRFICSv3 visualization

The root Docker Compose file starts the GRFICSv3 services from their published
images. The compose overlay adds the reactor simulator and a local Modbus proxy.
Start OpenPLC Runtime on the host first, then from the repository root run:

~~~powershell
docker compose up -d
docker compose -f docker-compose.grfics.yml up
~~~

The overlay expects the GRFICS network named grficsv3_b-ics-net and the current
Feed 2 and Purge Modbus endpoints at 192.168.95.11 and 192.168.95.12. It sends
calculated coolant flow as a percentage of the 12 L/min design flow. It sends
the existing temperature-to-purge visualization mapping separately. That
mapping is for the display and is not a calculated pressure signal. The reactor
container retries up to ten times while OpenPLC and the GRFICS endpoints start.
The macvlan networks and VLAN parent interfaces in the base GRFICS Compose file
require a Linux Docker host configured for those interfaces.

## Project files

| Path | Purpose |
|---|---|
| python/reactor.py | Coolant flow ramp and energy balance |
| python/sensor_bank.py | Three sensor readings plus flow and inlet values |
| python/main.py | Live PLC loop and fixed-speed comparison |
| python/plc_module.py | Modbus sensor writes and PLC output reads |
| python/grfics_bridge.py | Flow and temperature updates for GRFICSv3 |
| python/data_logger.py | Timestamped CSV results |
| python/hmi.py | Sensor voting and coolant-loop operator panel |
| OpenPLC/pous/programs/main.st | Sensor voting, pump-speed request, and alarms |
| docker-compose.grfics.yml | Reactor-simulator overlay for the GRFICS network |
