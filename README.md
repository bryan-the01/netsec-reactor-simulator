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

## One-click Windows demo

After installing Docker Desktop, the normal startup procedure is:

1. Double-click **Start Reactor Demo.cmd** in the repository folder.
2. Leave the command window open while it starts Docker Desktop (if needed),
   OpenPLC, Scada-LTS HMI, the router, provisions OpenPLC with
   `OpenPLC/pous/programs/main.st` and `OpenPLC/mbconfig-grfics-reactor.cfg`,
   provisions the Scada-LTS `Reactor Control` view (`GV_REACTOR_DEMO`) when
   needed, and starts the reactor bridge.
3. Wait for the `Reactor demo is ready` message. The launcher then opens:

| Page | Address | Sign-in |
|---|---|---|
| Scada-LTS HMI (`Reactor Control`) | http://127.0.0.1:6081/views.shtm?viewXid=GV_REACTOR_DEMO | `admin` / `admin` |
| OpenPLC management | http://localhost:8082/ | `openplc` / `openplc` |

On the first launch, Docker builds the local `netsec-reactor-sim:local`
image and installs the pinned Python dependency into it. That first build may
need internet access to download the base image and package. Later launches use
the local image and do not download Python packages when the reactor bridge
starts. If the image is removed or `python/requirements.txt` changes, rebuild
it with the manual build command below.

OpenPLC uses host port 8082 because Windows applications and WSL/Docker relay
processes already listen on port 8080 on this laptop. The OpenPLC container
still uses its normal internal port 8080.

When the demonstration is finished, double-click **Stop Reactor Demo.cmd**.
It stops the reactor bridge and the three core containers without deleting the
saved OpenPLC or Scada-LTS volumes. Do not use `docker compose down -v` unless
you intentionally want to delete that saved configuration.

The launcher starts only the core Scada-LTS demonstration (`plc`, `hmi`,
`router`, and `reactor-sim-demo`). Optional GRFICS 3D `simulation`, EWS, Kali,
Caldera, Wazuh, and Zeek services are not started. The reactor bridge runs in
a clean baseline (`--no-sensor-attack --interactive-control`) for one week by
default, or until the stop launcher is used.

## Interactive Attack & Reset Console

Once **Start Reactor Demo.cmd** reports ready, double-click
**Launch Attack Console.cmd** to trigger repeatable cybersecurity scenarios
against OpenPLC and watch Scada-LTS (`Reactor Control`) react in real time:

| Key | Scenario | What happens in OpenPLC / Scada-LTS |
|---|---|---|
| `1` | Single-sensor spoof (`S3 -> 100.0 C`) | Sensor 3 turns `REJECTED (OUTLIER)`; `Voted Temp` stays accurate |
| `2` | Loss of consensus (`S2 -> 55.0 C`, `S3 -> 100.0 C`) | `VOTE CONSENSUS` turns red `NO CONSENSUS`; pump locks to `100 %` fail-safe |
| `3` | Coordinated 2-of-3 spoof (`S1 & S2 -> 40.0 C`) | PLC trusts the spoofed pair and cuts cooling to `0 %` while core heats |
| `4` | External Modbus TCP flood | Runs `reactor-modbus-attacker` writing directly to `192.168.95.2:502` |
| `0` | Stop attack | Stops external Modbus flood and restores honest sensors |
| `R` | Full thermal reset | Stops attack, restores honest sensors, and resets tank to `70.0 C` / `20 kW` |

You can also script the same transitions from a terminal for experiment runs:

~~~powershell
python .\python\attack_control.py set single-spoof
python .\python\attack_control.py set no-consensus
python .\python\attack_control.py set majority-spoof
python .\python\attack_control.py reset
~~~

### Startup checks and manual fallback

To preview every action without starting Docker or opening a browser, run:

~~~powershell
.\Start Reactor Demo.cmd -DryRun
.\Stop Reactor Demo.cmd -DryRun
~~~

To start the same demo manually without opening browser tabs, run these commands
from the repository root:

~~~powershell
docker compose -f docker-compose.grfics.yml build reactor-sim
docker compose up -d plc hmi router
docker compose -f docker-compose.grfics.yml run -d --rm --no-deps --name reactor-sim-demo -e PLC_IP=192.168.95.2 -e PLC_PORT=502 -e PLC_HOLDING_REGISTER_BASE=1024 -e GRFICS_ENABLED=false reactor-sim python main.py --duration 604800 --no-sensor-attack --interactive-control
~~~

If startup fails, read the final message in the command window. Useful checks
are `docker ps` for container state and `docker logs reactor-sim-demo` for the
Python/OpenPLC bridge. Docker Desktop may take several minutes to become ready
immediately after the laptop boots.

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

To run against the OpenPLC v3 container bundled with GRFICS instead of a host
OpenPLC v4 Runtime, load the included `main.st` into that PLC and set these
values before starting the overlay:

~~~powershell
$env:PLC_IP = "192.168.95.2"
$env:PLC_HOLDING_REGISTER_BASE = "1024"
docker compose -f docker-compose.grfics.yml up
~~~

OpenPLC v3 maps `%MW0` to holding register 1024; OpenPLC v4 uses the default
base of 0. The included Structured Text uses syntax accepted by both versions.

When the Python bridge is driving the stock GRFICS Feed2 and Purge devices,
disable the GRFICS PLC's built-in Modbus master by installing
`OpenPLC/mbconfig-grfics-reactor.cfg` as its `mbconfig.cfg` and restarting the
PLC runtime. This keeps the stock master from overwriting the bridge's values
every 100 ms. The PLC remains a Modbus TCP server on port 502.

The Structured Text also mirrors the live reactor state into the Scada-LTS
points used by `TenEastView1`: Feed2 at holding registers 102-103, Purge at
104-105, the display-only pressure and level proxies at 108-109, and the Run
indicator at coil 40. These pressure and level values are visualization
proxies, not a detailed pressure or inventory model.

On a fresh stock GRFICS image, edit the `TenEast` data points `BValve`,
`BFlow`, `PurgeValve`, `PurgeFlow`, `Pressure`, and `Level` so their Modbus
range is `HOLDING_REGISTER` instead of `INPUT_REGISTER`; keep their existing
offsets and scaling. The Run point remains coil 40.

## Project files

| Path | Purpose |
|---|---|
| python/reactor.py | Coolant flow ramp and energy balance |
| python/sensor_bank.py | Three sensor readings plus flow and inlet values |
| python/main.py | Live PLC loop and fixed-speed comparison |
| python/attack_control.py | Scenario state controller and CLI for live attacks/resets |
| python/plc_module.py | Modbus sensor writes and PLC output reads |
| python/grfics_bridge.py | Flow and temperature updates for GRFICSv3 |
| python/data_logger.py | Timestamped CSV results |
| python/hmi.py | Sensor voting and coolant-loop operator panel |
| OpenPLC/pous/programs/main.st | Sensor voting, pump control, alarms, and GRFICS display outputs |
| OpenPLC/mbconfig-grfics-reactor.cfg | GRFICS PLC master-disable configuration |
| scripts/provision_openplc.py | Idempotent OpenPLC program and Modbus provisioning |
| scripts/provision_scadalts.py | Idempotent Scada-LTS reactor points and `Reactor Control` view |
| docker-compose.grfics.yml | Reactor-simulator overlay for the GRFICS network |
| python/Dockerfile | Local reactor image with pinned Python dependencies |
| Start Reactor Demo.cmd | One-click Windows startup |
| Launch Attack Console.cmd | Interactive attack and reset console for live demos |
| Stop Reactor Demo.cmd | Safe Windows shutdown that preserves volumes |
