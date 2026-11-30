"""Exercise the real launcher loop with in-process PLC writes (no sockets)."""
import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import config
from cooling_actuator import CoolingActuator
from data_logger import RunLog
from main import simulation_loop
from modbus_sensor_server import ModbusSensorServer
from reactor import Reactor
from tests.test_contracts import complete


class LoopTests(unittest.TestCase):
    def test_applies_plc_speed_valve_and_heat_step_and_logs_status(self):
        plant = Reactor(70)
        io = ModbusSensorServer({1: lambda: 700, 2: lambda: 700, 3: lambda: 1000,
                                4: lambda: 0, 5: lambda: 250})
        actuator = CoolingActuator()
        actuator.store.setValues(15, 0, [True, False, True, False, True, False, False, True, True])
        actuator.store.setValues(16, 0, [50, 700])

        async def no_wait(_):
            return None

        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            with RunLog("test", directory) as log:
                with patch("main.asyncio.sleep", no_wait), patch("builtins.print"), \
                     patch.object(config, "simulation_duration", 3), \
                     patch.object(config, "HEAT_STEP_TIME_S", 1):
                    complete(simulation_loop(plant, io, actuator, log))
            with log.path.open(newline="") as file:
                rows = list(csv.DictReader(file))
        self.assertEqual([r["Heat_Input_kW"] for r in rows], ["20.0", "40.0", "40.0"])
        self.assertEqual([r["Next_Flow"] for r in rows], ["3.0", "6.0", "6.0"])
        self.assertEqual(rows[0]["Sensor_3_Temperature"], "100.0")
        self.assertEqual(rows[0]["Sensor_3_Rejected"], "True")
        self.assertEqual(rows[0]["Pump_Speed_Percent"], "50")
        self.assertEqual(rows[0]["Voted_Temperature"], "70.0")


if __name__ == "__main__":
    unittest.main()
