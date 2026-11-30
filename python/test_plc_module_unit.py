"""Unit tests for the Modbus boundary used by the simulator tools."""

from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import main as simulator_main
from grfics_bridge import GRFICSVisualizerBridge
from plc_module import PLCModule
from reactor import Reactor
from sensor_bank import PlantReadings, SensorBank


class _SuccessfulResponse:
    def __init__(self, *, registers=None, bits=None):
        self.registers = registers
        self.bits = bits

    @staticmethod
    def isError():
        return False


class _RecordingClient:
    def __init__(self):
        self.register_writes = []
        self.register_block_writes = []

    def write_register(self, **kwargs):
        self.register_writes.append(kwargs)
        return _SuccessfulResponse()

    def write_registers(self, **kwargs):
        self.register_block_writes.append(kwargs)
        return _SuccessfulResponse()


class PLCModuleTests(unittest.TestCase):
    def test_write_sensors_uses_complete_process_register_map(self):
        plc = PLCModule()
        client = _RecordingClient()
        plc.client = client

        plc.write_sensors(
            PlantReadings(
                temperatures_x10=(700, 710, 1000),
                flow_x10=35,
                inlet_x10=250,
            )
        )

        self.assertEqual(
            client.register_block_writes,
            [
                {
                    "address": 0,
                    "values": [700, 710, 1000, 35, 250],
                    "device_id": 1,
                }
            ],
        )

    def test_write_sensor_temperature_targets_selected_sensor_register(self):
        plc = PLCModule()
        client = _RecordingClient()
        plc.client = client

        self.assertTrue(
            hasattr(plc, "write_sensor_temperature"),
            "PLCModule must expose a single-sensor write for the attack tool",
        )
        plc.write_sensor_temperature(sensor_id=3, temperature_x10=1000)

        self.assertEqual(
            client.register_writes,
            [{"address": 2, "value": 1000, "device_id": 1}],
        )

    def test_write_sensor_temperature_rejects_unknown_sensor(self):
        plc = PLCModule()
        plc.client = _RecordingClient()

        with self.assertRaisesRegex(ValueError, "sensor_id must be 1, 2, or 3"):
            plc.write_sensor_temperature(sensor_id=4, temperature_x10=1000)


class ReactorTests(unittest.TestCase):
    def test_flow_ramp_and_energy_balance_use_documented_units(self):
        plant = Reactor(70.0)

        plant.update(
            True,
            1.0,
            pump_speed_pct=100,
            valve_open=True,
            heat_input_kw=20.0,
        )

        self.assertEqual(plant.flow_l_min, 3.0)
        self.assertAlmostEqual(plant.heat_removed_kw, 9.405)
        self.assertAlmostEqual(plant.temperature, 70.10595)

    def test_compromised_sensor_does_not_change_plant_temperature(self):
        plant = Reactor(70.0)
        readings = SensorBank(
            plant,
            attack_enabled=True,
            compromised_sensor_id=3,
            false_temperature=100.0,
        ).read_all()

        self.assertEqual(readings.temperatures_x10, (700, 700, 1000))
        self.assertEqual(plant.temperature, 70.0)


class GRFICSBridgeTests(unittest.TestCase):
    def test_half_scale_state_maps_to_half_scale_registers(self):
        cooling_client = _RecordingClient()
        purge_client = _RecordingClient()
        bridge = GRFICSVisualizerBridge()
        bridge.cooling_client = cooling_client
        bridge.purge_client = purge_client

        bridge.sync_reactor_state(80.0, 6.0)

        self.assertEqual(
            cooling_client.register_writes,
            [{"address": 1, "value": 32768, "device_id": 1}],
        )
        self.assertEqual(
            purge_client.register_writes,
            [{"address": 1, "value": 32768, "device_id": 1}],
        )


class SimulatorReadinessTests(unittest.TestCase):
    def test_live_ready_marker_is_emitted_after_first_successful_plc_cycle(self):
        class FakePLC:
            def connect(self):
                pass

            def write_sensors(self, readings):
                pass

            def read_outputs(self):
                return SimpleNamespace(
                    speed_pct=50,
                    cooling_on=True,
                    valve_open=True,
                    high_alarm=False,
                    low_flow_alarm=False,
                    vote_valid=True,
                    rejected_sensor_1=False,
                    rejected_sensor_2=False,
                    rejected_sensor_3=False,
                    voted_temperature_c=70.0,
                )

            def close(self):
                pass

        class FakeRunLog:
            path = "unused.csv"

            def __init__(self, mode):
                self.mode = mode

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def record(self, **kwargs):
                pass

        output = io.StringIO()
        with (
            patch.object(simulator_main.config, "GRFICS_ENABLED", False),
            patch.object(simulator_main.config, "delta_time", 0.1),
            patch.object(simulator_main.config, "PLC_SCAN_WAIT_S", 0),
            patch.object(simulator_main, "RunLog", FakeRunLog),
            patch.object(simulator_main.time, "sleep", return_value=None),
            redirect_stdout(output),
        ):
            simulator_main.simulate(0.1, plc=FakePLC(), attack_enabled=False)

        self.assertEqual(output.getvalue().count("live: ready"), 1)


class CommandModuleTests(unittest.TestCase):
    def assert_import_has_no_command_side_effects(self, module_name):
        result = subprocess.run(
            [sys.executable, "-c", f"import {module_name}"],
            cwd=Path(__file__).resolve().parent,
            env=os.environ.copy(),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_attacker_import_does_not_start_attack(self):
        self.assert_import_has_no_command_side_effects("attacker")

    def test_modbus_check_import_does_not_connect(self):
        self.assert_import_has_no_command_side_effects("test_modbus")

    def test_main_help_renders_successfully(self):
        result = subprocess.run(
            [sys.executable, "main.py", "--help"],
            cwd=Path(__file__).resolve().parent,
            env=os.environ.copy(),
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("run fixed 25% and 75% pump-speed cases", result.stdout)

    def test_register_base_offsets_absolute_plc_addresses(self):
        env = os.environ.copy()
        env["PLC_HOLDING_REGISTER_BASE"] = "1024"
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import config; print("
                    "config.TEMPERATURE_REGISTER_START, "
                    "config.VOTED_TEMPERATURE_REGISTER, "
                    "config.PUMP_SPEED_REGISTER)"
                ),
            ],
            cwd=Path(__file__).resolve().parent,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "1024 1029 1030")


if __name__ == "__main__":
    unittest.main()
