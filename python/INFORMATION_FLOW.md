# Integrated information flow

The authoritative address tables and deployment procedure are in [README](../README.md).

1. `reactor.py` stores physical temperature, inlet temperature, and coolant flow.
2. Three `TemperatureSensor` objects read the same reactor; an optional override
   changes only one reported reading.
3. `ModbusSensorServer` samples instruments into local input registers every 0.1 s.
   Unit IDs 1/2/3 are temperature, 4 is flow, and 5 is inlet temperature.
4. OpenPLC initiates FC04 polls on TCP 1502 and puts the results in `%IW0..%IW4`.
5. The PLC performs temperature voting, calculates pump speed/valve commands,
   and evaluates high-temperature, sensor-fault, and delayed low-flow alarms.
6. OpenPLC initiates FC15/FC16 writes to the Python actuator on TCP 1503.
7. Python reads its local actuator snapshot and advances the thermal model.
8. Logging records physical/exposed values and received PLC commands. The HMI
   independently reads the Python device endpoints and mirrored PLC status.

Python does not write measurements to the PLC. Startup checks include recent polls for all five sensors and receipt of both
holding command registers. Actuator storage starts with 65535 as an uninitialized
marker. Coil-write tracking and actuator freshness checks are omitted for this
demo. No runtime freshness watchdog or authenticated PLC identity is implemented. GRFICS remains a later display stage.
