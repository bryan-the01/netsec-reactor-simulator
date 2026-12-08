"""Unit and launcher tests for interactive attack scenarios and resets."""

from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import attack_control
import main as simulator_main
from reactor import Reactor
from sensor_bank import SensorBank

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


class AttackControlTests(unittest.TestCase):
    def test_scenarios_and_full_reset_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / ".attack_state.json"

            initial = attack_control.load_state(state_path)
            self.assertEqual(initial, {"scenario": "normal", "overrides": {}, "reset_nonce": 0})

            spoof = attack_control.set_scenario("majority-spoof", state_path=state_path)
            self.assertEqual(spoof["scenario"], "majority-spoof")
            self.assertEqual(spoof["overrides"], {1: 40.0, 2: 40.0})
            self.assertEqual(spoof["reset_nonce"], 0)

            reset_state = attack_control.trigger_full_reset(state_path=state_path)
            self.assertEqual(reset_state["scenario"], "normal")
            self.assertEqual(reset_state["overrides"], {})
            self.assertEqual(reset_state["reset_nonce"], 1)

    def test_sensor_bank_and_reactor_reset_restore_honest_baseline(self):
        plant = Reactor(85.0)
        plant.flow_l_min = 9.0
        bank = SensorBank(plant, attack_enabled=False)

        bank.apply_overrides({2: 55.0, 3: 100.0})
        self.assertEqual(bank.read_all().temperatures_x10, (850, 550, 1000))

        bank.apply_overrides({})
        self.assertEqual(bank.read_all().temperatures_x10, (850, 850, 850))

        plant.reset(70.0)
        self.assertEqual(plant.temperature, 70.0)
        self.assertEqual(plant.flow_l_min, 0.0)
        self.assertEqual(plant.heat_removed_kw, 0.0)

    def test_simulate_applies_live_scenario_and_reset_nonce(self):
        written_readings = []

        class FakePLC:
            def connect(self):
                pass

            def write_sensors(self, readings):
                written_readings.append(readings.temperatures_x10)
                if len(written_readings) == 1:
                    attack_control.set_scenario("single-spoof", state_path=state_path)
                elif len(written_readings) == 2:
                    attack_control.trigger_full_reset(state_path=state_path)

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

        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / ".attack_state.json"
            attack_control.save_state(attack_control.default_state(), state_path=state_path)
            output = io.StringIO()
            with (
                patch.object(simulator_main.config, "GRFICS_ENABLED", False),
                patch.object(simulator_main.config, "delta_time", 1.0),
                patch.object(simulator_main.config, "PLC_SCAN_WAIT_S", 0),
                patch.object(simulator_main, "RunLog", FakeRunLog),
                patch.object(simulator_main.time, "sleep", return_value=None),
                redirect_stdout(output),
            ):
                simulator_main.simulate(
                    3.0,
                    plc=FakePLC(),
                    attack_enabled=False,
                    control_state_path=state_path,
                )

        self.assertEqual(written_readings[0], (700, 700, 700))
        self.assertEqual(written_readings[1][2], 1000)
        self.assertEqual(written_readings[2], (700, 700, 700))
        self.assertIn("live: thermal plant reset to 70.0 C", output.getvalue())


@unittest.skipUnless(os.name == "nt", "Windows CMD launchers require Windows")
class AttackConsoleScriptTests(unittest.TestCase):
    def test_attack_console_dry_run_succeeds_without_side_effects(self):
        result = subprocess.run(
            ["cmd.exe", "/d", "/c", "call", "Launch Attack Console.cmd", "-DryRun"],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("reactor-modbus-attacker", output)
        self.assertIn("python/attack_control.py", output)

    def test_attack_console_starts_and_stops_external_modbus_flood(self):
        fixture_directory = REPOSITORY_ROOT / "python" / "fixtures"
        state_file = REPOSITORY_ROOT / "python" / ".attack_state.json"
        had_state = state_file.exists()
        previous_state = state_file.read_text(encoding="utf-8") if had_state else None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                demo_state = tmp_path / "demo-running.txt"
                demo_state.write_text("running", encoding="utf-8")
                attacker_state = tmp_path / "attacker-running.txt"
                command_log = tmp_path / "docker-commands.txt"

                env = os.environ.copy()
                env["PATH"] = str(fixture_directory) + os.pathsep + env["PATH"]
                env["FAKE_DOCKER_STATE"] = str(demo_state)
                env["FAKE_MODBUS_ATTACKER_STATE"] = str(attacker_state)
                env["FAKE_DOCKER_COMMAND_LOG"] = str(command_log)

                def run_action(action: str) -> subprocess.CompletedProcess[str]:
                    return subprocess.run(
                        [
                            "powershell.exe",
                            "-NoLogo",
                            "-NoProfile",
                            "-ExecutionPolicy",
                            "Bypass",
                            "-File",
                            str(REPOSITORY_ROOT / "scripts" / "Attack-Console.ps1"),
                            "-Action",
                            action,
                        ],
                        cwd=REPOSITORY_ROOT,
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=30,
                        check=False,
                    )

                flood = run_action("modbus-flood")
                self.assertEqual(flood.returncode, 0, flood.stdout + flood.stderr)
                self.assertTrue(attacker_state.exists())

                reset = run_action("reset")
                self.assertEqual(reset.returncode, 0, reset.stdout + reset.stderr)
                self.assertFalse(attacker_state.exists())

                commands = command_log.read_text(encoding="utf-8")
                self.assertIn("run -d --rm --name reactor-modbus-attacker", commands)
                self.assertIn("stop reactor-modbus-attacker", commands)
        finally:
            if had_state and previous_state is not None:
                state_file.write_text(previous_state, encoding="utf-8")
            elif state_file.exists():
                state_file.unlink()


if __name__ == "__main__":
    unittest.main()
