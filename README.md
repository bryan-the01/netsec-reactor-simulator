# Simplified Reactor-Inspired Thermal Control

Educational Python/OpenPLC v4 simulation for false-data-injection experiments.
This branch integrates Daniel's coolant energy balance, variable-speed control,
sensor voting, and flow monitoring with the original PLC-polls-Python architecture.
GRFICS is the next integration stage and is not required for this version.

## Communication

Python updates local sensor registers every 0.1 s. **OpenPLC is the Modbus client**:
it polls five instruments, executes the controller, then writes commands and status
to Python's actuator server. Python never pushes measurements into OpenPLC.
All endpoints below bind to `127.0.0.1`.

### Sensor server: TCP 1502

Every instrument has **one input register at PDU offset 0**, read with FC04,
count 1, every 100 ms. Device/unit ID selects the instrument.

| Unit ID | Measurement | Scaling | PLC location |
|---|---|---|---|
| 1 | Temperature sensor 1 | Celsius x10 | `%IW0` |
| 2 | Temperature sensor 2 | Celsius x10 | `%IW1` |
| 3 | Temperature sensor 3 | Celsius x10 | `%IW2` |
| 4 | Coolant flow | L/min x10 | `%IW3` |
| 5 | Coolant inlet temperature | Celsius x10 | `%IW4` |

The three temperature instruments measure the same physical reactor. The built-in
attack overrides only the selected sensor's reported value, not reactor temperature.

### Actuator/status server: TCP 1503, unit 1

Write coils 0..8 in one FC15 group, offset 0, count 9, every 100 ms:

| Coil | Meaning | PLC location |
|---|---|---|
| 0 | Cooling enable | `%QX0.0` |
| 1 | High-temperature alarm | `%QX0.1` |
| 2 | Cooling valve open | `%QX0.2` |
| 3 | Low-flow alarm | `%QX0.3` |
| 4 | Temperature vote valid | `%QX0.4` |
| 5 | Sensor 1 rejected | `%QX0.5` |
| 6 | Sensor 2 rejected | `%QX0.6` |
| 7 | Sensor 3 rejected | `%QX0.7` |
| 8 | Sensor fault alarm | `%QX1.0` |

Write holding registers 0..1 in one FC16 group, offset 0, count 2, every 100 ms:

| Holding register | Meaning | PLC location |
|---|---|---|
| 0 | Pump speed, integer 0..100% | `%QW0` |
| 1 | Voted temperature x10 (interpret only if coil 4 is true) | `%QW1` |

The server also accepts FC05/FC06 writes to individual mapped points. Pump speed must be 0..100%; the reactor model checks this when applying it.
The standard datastore does not add custom validation to incoming writes. Alarm and voting bits are PLC-written telemetry, not
decisions made by Python. Coil and register groups are separate Modbus requests,
so the command/status mirror is not an atomic PLC-scan snapshot.

## Deploying this version

1. Stop the running Python simulation. Close the OpenPLC project in the Editor
   before updating files, so unsaved Editor state cannot overwrite the new files.
2. Update your local `integration` checkout:

   ```powershell
   git switch integration
   git pull --ff-only origin integration
   python -m pip install -r .\python\requirements.txt
   ```

   If Git reports local modifications, preserve them before pulling. You can
   inspect them with `git diff`; do not discard them blindly.
3. Open this checkout's **OpenPLC** directory in OpenPLC Editor v4.
4. Under **Remote Devices**, verify the six saved devices loaded from
   `OpenPLC/devices/remote/`: three temperature instruments, flow, inlet, and actuator.
   Confirm the PLC locations match the tables above. Remove duplicate old devices
   only in this integration project if you previously copied settings into it.
   If your Editor version does not load them, create the six devices using the
   tables (TCP, timeout 1000 ms, cycle 100 ms, keep-last-value).
5. Connect to your runtime, then **Build and upload** this project's new `main`
   program and device configuration. Confirm the PLC is RUNNING.
   The earlier hysteresis program is not compatible with the expanded commands.
6. Run an honest baseline:

   ```powershell
   python .\python\main.py --no-sensor-attack --duration 120
   ```

7. In a second terminal, optionally launch the read-only HMI:

   ```powershell
   python .\python\hmi.py
   ```

   It reads the Python sensor endpoints and PLC-written actuator/status mirror.
   It does not read the PLC's internal input image or make control decisions.
8. Repeat with sensor 3 stuck at 100 C:

   ```powershell
   python .\python\main.py --sensor-attack --duration 120
   ```

   Sensors 1 and 2 should agree; the PLC should reject sensor 3, flag a sensor
   fault, and control using the agreeing pair while it remains outside tolerance.
   If the true temperature approaches 100 C within tolerance, the stuck reading
   is no longer distinguishable by agreement alone.

## Process and control

The well-mixed coolant model uses `heat_removed = mass_flow * specific_heat *
(temperature - inlet_temperature)`, then divides net heat input by thermal
capacity to calculate temperature change. Cooling enable, speed, and valve state
set target flow, which ramps by at most 3 L/min each second. Flow also ramps down
when cooling is disabled or the valve closes. This is a lumped thermal model,
not nuclear kinetics or a full reactor safety model.

Defaults in `python/config.py`:

- Initial temperature 60 C; inlet 25 C; thermal capacity 100 kJ/K.
- Heat input 20 kW, stepping to 40 kW at simulated t=30 s.
  Set `HEAT_STEP_ENABLED = False` for constant heat input.
- Full flow 12 L/min; one-second physics step; 60 steps by default.
- Honest sensors by default. Attack flags override the configuration per run.

The PLC accepts either all three mutually agreeing temperatures or one unique
agreeing pair, using a 5 C tolerance. An ambiguous chain of agreement is treated
as no consensus. The accepted readings are averaged. Pump command rises linearly
from 0% at 60 C to 100% at 85 C. A valid vote >=90 C sets the high-temperature
alarm. No consensus sets maximum cooling and a sensor fault; the temperature
assessment is unavailable. The low-flow alarm uses a 3-second TON when measured
flow stays below half the commanded flow. That timer runs on PLC wall time.

`Sensor_Tolerance_C` and `Design_Flow_L_Min` are PLC constants in `main.st`.
If full-flow configuration changes, update the PLC's design-flow constant too.

## Startup, logs, and limitations

Simulated time stays at zero until all five devices have recent FC04 polls and
both holding command registers have been initialized by PLC writes. Registers
start at 65535 as an explicit "not received yet" marker; valid zero commands
therefore count as received. This assumes the verified coil mapping is deployed:
it does not track coil writes, per-address timestamps, or actuator-write freshness.
The startup message lists missing polls or initial register writes. OpenPLC may need time to
retry connections if it started before Python. The default startup timeout is 60 s.

Sensor poll tracking observes valid read operations, not authenticated PLC identity. A monitoring client
can also create sensor reads. It is a startup check, not a runtime watchdog:
commands and PLC input images retain their last values when disconnected.
An HMI read success does not prove that the PLC is still updating commands.

Each run writes a distinct timestamped CSV under `python/results/`. Rows contain
pre-update temperature, exposed sensor values, received PLC status, applied pump
and valve commands, heat input/removal, and post-update flow/temperature.
These exposed sensor values are not proof of what the PLC consumed in that scan.
An invalid voted temperature is blank in CSV; high-alarm false during an invalid
vote must be interpreted alongside `Vote_Valid`, not as a valid low-temperature result.

`python/attacker.py`, `python/plc_module.py`, and `python/old/` are retained legacy
client-to-PLC examples and are not used by this launcher. Use `--sensor-attack`
for this version's controlled experiment. `python/test_modbus.py` now performs
read-only device monitoring and never writes temperature into the PLC.

## Validation

Requires Python 3.11+ and PyModbus **3.11.1** (pinned for datastore/address behavior).

From the `python` directory:

```powershell
python -m unittest tests.test_contracts tests.test_devices.PhysicsAndLogTests tests.test_loop -v
python -m unittest tests.test_devices.DeviceTests -v
```

The actuator uses a standard ModbusDeviceContext. snapshot() returns a plain\nPython dictionary; the HMI and launcher read its named entries.\n\nThe first command checks datastore contracts, saved mappings, physics, logging,
and launcher behavior without network sockets. The second exercises real local
TCP clients/servers. Neither substitutes for building and testing the PLC program
in OpenPLC Editor. Local implementation verification passed the eight non-socket
checks; the execution environment blocked TCP tests and the installed Editor CLI,
so PLC compilation, timer behavior, and live controller operation require validation
on the development machine.
