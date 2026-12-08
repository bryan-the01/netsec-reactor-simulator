"""Unit tests for the Modbus boundary, FUXA SCADA project, and simulator tools."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import config
import main as simulator_main
from plc_module import PLCModule
from reactor import Reactor
from sensor_bank import PlantReadings, SensorBank

REPO_ROOT = Path(__file__).resolve().parents[1]
LEGACY_GRFICS_DIR = REPO_ROOT / "legacy" / "grfics"
FUXA_DIR = REPO_ROOT / "fuxa"


class _SuccessfulResponse:
    def __init__(self, *, registers=None, bits=None):
        self.registers = registers
        self.bits = bits

    @staticmethod
    def isError():
        return False


class _ErrorResponse:
    @staticmethod
    def isError():
        return True


class _RecordingClient:
    def __init__(self, *, fail_block_writes=False):
        self.register_writes = []
        self.register_block_writes = []
        self.fail_block_writes = fail_block_writes

    def write_register(self, **kwargs):
        self.register_writes.append(kwargs)
        return _SuccessfulResponse()

    def write_registers(self, **kwargs):
        self.register_block_writes.append(kwargs)
        if self.fail_block_writes:
            return _ErrorResponse()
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

    def test_write_telemetry_mirrors_plant_and_heat_registers(self):
        plc = PLCModule()
        client = _RecordingClient()
        plc.client = client

        plc.write_telemetry(
            plant_temperature_c=70.14,
            heat_input_kw=20.0,
            heat_removed_kw=9.41,
        )

        self.assertEqual(
            client.register_block_writes,
            [
                {
                    "address": config.PLANT_TEMPERATURE_REGISTER,
                    "values": [701, 200, 94],
                    "device_id": 1,
                }
            ],
        )

    def test_write_telemetry_degrades_gracefully_on_7_register_server(self):
        plc = PLCModule()
        client = _RecordingClient(fail_block_writes=True)
        plc.client = client

        output = io.StringIO()
        with redirect_stdout(output):
            plc.write_telemetry(
                plant_temperature_c=70.0,
                heat_input_kw=20.0,
                heat_removed_kw=0.0,
            )
            plc.write_telemetry(
                plant_temperature_c=71.0,
                heat_input_kw=20.0,
                heat_removed_kw=5.0,
            )

        self.assertEqual(len(client.register_block_writes), 1)
        self.assertIn("%MW7..%MW9", output.getvalue())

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


class FUXAProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        project_path = FUXA_DIR / "reactor.fuxap.json"
        cls.project = json.loads(project_path.read_text(encoding="utf-8"))

    def test_openplc_device_maps_all_reactor_holding_registers_and_coils(self):
        device = self.project["devices"]["d_openplc_reactor"]
        self.assertEqual(device["type"], "ModbusTCP")
        self.assertEqual(device["property"]["address"], "openplc:502")
        tags = device["tags"]

        # FUXA ModbusTCP uses 1-based addresses; OpenPLC v3 %MW0 is 0-based 1024 -> 1025.
        expected_holding = {
            "t_sensor1_temp": ("1025", 10),
            "t_sensor2_temp": ("1026", 10),
            "t_sensor3_temp": ("1027", 10),
            "t_coolant_flow": ("1028", 10),
            "t_inlet_temp": ("1029", 10),
            "t_voted_temp": ("1030", 10),
            "t_pump_speed": ("1031", 1),
            "t_plant_temp": ("1032", 10),
            "t_heat_input": ("1033", 10),
            "t_heat_removed": ("1034", 10),
        }
        for tag_id, (addr, divisor) in expected_holding.items():
            self.assertIn(tag_id, tags)
            self.assertEqual(tags[tag_id]["memaddress"], "400000")
            self.assertEqual(tags[tag_id]["address"], addr)
            self.assertEqual(tags[tag_id]["divisor"], divisor)

        expected_coils = {
            "t_cooling_on": "1",
            "t_high_temp_alarm": "2",
            "t_valve_open": "3",
            "t_low_flow_alarm": "4",
            "t_vote_valid": "5",
            "t_sensor1_rejected": "6",
            "t_sensor2_rejected": "7",
            "t_sensor3_rejected": "8",
            "t_sensor_fault": "9",
        }
        for tag_id, addr in expected_coils.items():
            self.assertIn(tag_id, tags)
            self.assertEqual(tags[tag_id]["memaddress"], "000000")
            self.assertEqual(tags[tag_id]["address"], addr)
            self.assertEqual(tags[tag_id]["type"], "Bool")

    def test_views_contain_valid_svg_and_bound_items(self):
        tags = self.project["devices"]["d_openplc_reactor"]["tags"]
        charts = {chart["id"] for chart in self.project["charts"]}
        views = self.project["hmi"]["views"]
        self.assertGreaterEqual(len(views), 2)

        for view in views:
            root = ET.fromstring(view["svgcontent"])
            svg_ids = {
                elem.attrib["id"]
                for elem in root.iter()
                if "id" in elem.attrib
            }
            for item_id, item in view["items"].items():
                self.assertIn(item_id, svg_ids)
                if item["type"] == "svg-ext-html_chart":
                    self.assertIn(item["property"]["id"], charts)
                    self.assertIn(f"D-{item_id}", svg_ids)
                else:
                    self.assertIn(item["property"]["variableId"], tags)

    def test_shape_groups_do_not_shadow_dynamic_fill_or_stroke_on_children(self):
        view = next(
            v for v in self.project["hmi"]["views"] if v["id"] == "v_reactor_pid"
        )
        root = ET.fromstring(view["svgcontent"])
        for elem in root.iter():
            elem_id = elem.attrib.get("id", "")
            if not elem_id.startswith("SHP_"):
                continue
            for child in elem:
                if child.tag.endswith(("rect", "circle", "polygon")) and not (
                    elem_id == "SHP_valve_body" and child.tag.endswith("rect")
                ):
                    self.assertNotIn(
                        "fill",
                        child.attrib,
                        f"{elem_id} child <{child.tag}> overrides dynamic fill",
                    )
                    self.assertNotIn(
                        "stroke",
                        child.attrib,
                        f"{elem_id} child <{child.tag}> overrides dynamic stroke",
                    )


class LegacyGRFICSBridgeTests(unittest.TestCase):
    def test_archived_grfics_bridge_remains_importable(self):
        if str(LEGACY_GRFICS_DIR) not in sys.path:
            sys.path.insert(0, str(LEGACY_GRFICS_DIR))
        from grfics_bridge import GRFICSVisualizerBridge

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
                    "config.PUMP_SPEED_REGISTER, "
                    "config.PLANT_TEMPERATURE_REGISTER)"
                ),
            ],
            cwd=Path(__file__).resolve().parent,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "1024 1029 1030 1031")


if __name__ == "__main__":
    unittest.main()
