"""Process, controller, sensor-compromise, and GRFICS settings."""

import os


def _env_bool(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


temperature = float(os.getenv("INITIAL_TEMPERATURE_C", "70.0"))
delta_time = float(os.getenv("SIMULATION_STEP_S", "1.0"))
simulation_duration = int(os.getenv("SIMULATION_DURATION_S", "60"))

INLET_TEMPERATURE_C = float(os.getenv("INLET_TEMPERATURE_C", "25.0"))
HEAT_INPUT_KW = float(os.getenv("HEAT_INPUT_KW", "20.0"))
INCREASED_HEAT_KW = float(os.getenv("INCREASED_HEAT_KW", "40.0"))
HEAT_STEP_TIME_S = float(os.getenv("HEAT_STEP_TIME_S", "30.0"))
THERMAL_CAPACITY_KJ_PER_K = float(
    os.getenv("THERMAL_CAPACITY_KJ_PER_K", "100.0")
)
WATER_DENSITY_KG_PER_L = float(os.getenv("WATER_DENSITY_KG_PER_L", "1.0"))
WATER_SPECIFIC_HEAT_KJ_PER_KG_K = float(
    os.getenv("WATER_SPECIFIC_HEAT_KJ_PER_KG_K", "4.18")
)
FULL_FLOW_L_MIN = float(os.getenv("FULL_FLOW_L_MIN", "12.0"))
FLOW_RAMP_L_MIN_PER_S = float(os.getenv("FLOW_RAMP_L_MIN_PER_S", "3.0"))

# Keep the main branch's sensor-compromise experiment enabled by default.
SENSOR_ATTACK_ENABLED = _env_bool("SENSOR_ATTACK_ENABLED", True)
COMPROMISED_SENSOR_ID = int(os.getenv("COMPROMISED_SENSOR_ID", "3"))
FALSE_TEMPERATURE = float(os.getenv("FALSE_TEMPERATURE_C", "100.0"))
SENSOR_VOTE_TOLERANCE_C = float(os.getenv("SENSOR_VOTE_TOLERANCE_C", "5.0"))

# Zero-based Modbus addresses. OpenPLC v4 exposes %MW0 at holding register 0,
# while the OpenPLC v3 runtime bundled with GRFICS exposes it at register 1024.
# The first five words are Python inputs; words 5 and 6 are PLC outputs.
PLC_IP = os.getenv("PLC_IP", "127.0.0.1")
PLC_PORT = int(os.getenv("PLC_PORT", "502"))
DEVICE_ID = int(os.getenv("PLC_DEVICE_ID", "1"))
PLC_HOLDING_REGISTER_BASE = int(
    os.getenv("PLC_HOLDING_REGISTER_BASE", "0")
)
TEMPERATURE_REGISTER_START = PLC_HOLDING_REGISTER_BASE
FLOW_REGISTER = 3
INLET_REGISTER = 4
VOTED_TEMPERATURE_REGISTER = PLC_HOLDING_REGISTER_BASE + 5
PUMP_SPEED_REGISTER = PLC_HOLDING_REGISTER_BASE + 6

COOLING_COIL = 0
ALARM_COIL = 1
VALVE_COIL = 2
LOW_FLOW_COIL = 3
VOTE_VALID_COIL = 4
REJECTED_SENSOR_COILS = (5, 6, 7)
COIL_COUNT = 8
PLC_SCAN_WAIT_S = float(os.getenv("PLC_SCAN_WAIT_S", "0.1"))

GRFICS_ENABLED = _env_bool("GRFICS_ENABLED", False)
GRFICS_SIM_IP = os.getenv("GRFICS_SIM_IP", "192.168.95.11")
GRFICS_PURGE_IP = os.getenv("GRFICS_PURGE_IP", "192.168.95.12")
GRFICS_SIM_PORT = int(os.getenv("GRFICS_SIM_PORT", "502"))
GRFICS_FLOW_REGISTER = int(os.getenv("GRFICS_FLOW_REGISTER", "1"))
GRFICS_PURGE_REGISTER = int(os.getenv("GRFICS_PURGE_REGISTER", "1"))
GRFICS_TEMP_MIN_C = float(os.getenv("GRFICS_TEMP_MIN_C", "50.0"))
GRFICS_TEMP_MAX_C = float(os.getenv("GRFICS_TEMP_MAX_C", "110.0"))

