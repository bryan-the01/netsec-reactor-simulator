# ==========================================
# REACTOR CONFIGURATION
# ==========================================

temperature = 60.0          # Initial temperature (°C)
cooling_active = False      # Initial cooling state
high_temp_alarm = False     # Initial 

delta_time = 1.0            # Simulation time step (seconds)
simulation_duration = 60    # Total simulation steps


# ==========================================
# MODBUS CONFIGURATION
# ==========================================

PLC_IP = "127.0.0.1"
PLC_PORT = 502
DEVICE_ID = 1

TEMPERATURE_REGISTER = 1024
COOLING_COIL = 0
ALARM_COIL = 1


# ==========================================
# SENSOR-COMPROMISE EXPERIMENT
# ==========================================

SENSOR_ATTACK_ENABLED = False
COMPROMISED_SENSOR_ID = 3
FALSE_TEMPERATURE = 100.0  # Celsius; held constant from simulation startup

# Startup readiness applies before simulated time begins.
PLC_STARTUP_TIMEOUT = 60.0  # Maximum real seconds to wait for communication
PLC_STARTUP_MAX_AGE = 2.0   # Each sensor poll and actuator write must be recent


# ==========================================
# THERMAL ENERGY BALANCE (adapted from Daniel)
# ==========================================
# Well-mixed coolant model: heat input minus heat carried away by coolant.
# Pump enable, speed, and valve position come from the PLC actuator writes.
INLET_TEMPERATURE_C = 25.0
HEAT_INPUT_KW = 20.0
THERMAL_CAPACITY_KJ_PER_K = 100.0
WATER_DENSITY_KG_PER_L = 1.0
WATER_SPECIFIC_HEAT_KJ_PER_KG_K = 4.18
FULL_FLOW_L_MIN = 12.0
FLOW_RAMP_L_MIN_PER_S = 3.0

DEVICE_HOST = "127.0.0.1"
SENSOR_PORT = 1502
ACTUATOR_PORT = 1503
HEAT_STEP_ENABLED = True
HEAT_STEP_TIME_S = 30.0
INCREASED_HEAT_KW = 40.0
