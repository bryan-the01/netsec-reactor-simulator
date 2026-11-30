"""Record reported sensor inputs, controller outputs, and process calculations."""

import csv
from datetime import datetime
from pathlib import Path


RESULTS = Path(__file__).resolve().parent / "results"
COLUMNS = (
    "Time",
    "Actual_Temperature",
    "Sensor_1_Temperature",
    "Sensor_2_Temperature",
    "Sensor_3_Temperature",
    "Voted_Temperature",
    "Sensor_Vote_Valid",
    "Sensor_1_Rejected",
    "Sensor_2_Rejected",
    "Sensor_3_Rejected",
    "Cooling_ON",
    "High_Temp_Alarm",
    "Low_Flow_Alarm",
    "Next_Temperature",
    "Flow_Before_L_Min",
    "Flow_Applied_L_Min",
    "Inlet_Temperature_C",
    "Pump_Speed_Pct",
    "Valve_Open",
    "Heat_Input_kW",
    "Heat_Removed_kW",
)


class RunLog:
    def __init__(self, mode):
        RESULTS.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.path = RESULTS / f"{mode}_{stamp}.csv"

    def __enter__(self):
        self.file = self.path.open("x", newline="", encoding="utf-8")
        self.writer = csv.writer(self.file)
        self.writer.writerow(COLUMNS)
        return self

    def record(
        self,
        *,
        elapsed,
        temperature_before,
        readings,
        voted_temperature_c,
        vote_valid,
        rejected_sensors,
        cooling_on,
        high_alarm,
        low_flow_alarm,
        plant,
        flow_before,
        speed_pct,
        valve_open,
        heat_input_kw,
    ):
        self.writer.writerow(
            (
                round(elapsed, 3),
                round(temperature_before, 4),
                *(value / 10.0 for value in readings.temperatures_x10),
                voted_temperature_c,
                vote_valid,
                *rejected_sensors,
                cooling_on,
                high_alarm,
                low_flow_alarm,
                round(plant.temperature, 4),
                round(flow_before, 3),
                round(plant.flow_l_min, 3),
                readings.inlet_x10 / 10.0,
                speed_pct,
                valve_open,
                heat_input_kw,
                round(plant.heat_removed_kw, 3),
            )
        )
        self.file.flush()

    def __exit__(self, *exc):
        self.file.close()

