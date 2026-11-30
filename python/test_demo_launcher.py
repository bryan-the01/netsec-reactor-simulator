import os
import subprocess
import tempfile
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def run_launcher(filename: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["cmd.exe", "/d", "/c", "call", filename, "-DryRun"],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


@unittest.skipUnless(os.name == "nt", "Windows CMD launchers require Windows")
class DemoLauncherTests(unittest.TestCase):
    def test_start_launcher_describes_complete_demo_without_side_effects(self):
        result = run_launcher("Start Reactor Demo.cmd")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = result.stdout + result.stderr
        self.assertIn(
            "docker compose up -d simulation plc hmi router", output
        )
        self.assertIn("reactor-sim-demo", output)
        self.assertIn("--duration 604800", output)
        self.assertIn("http://127.0.0.1/", output)
        self.assertIn("http://127.0.0.1:6081/views.shtm#/", output)
        self.assertIn("http://localhost:8082/", output)

    def test_stop_launcher_stops_only_demo_and_preserves_volumes(self):
        result = run_launcher("Stop Reactor Demo.cmd")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = result.stdout + result.stderr
        self.assertIn("docker stop reactor-sim-demo", output)
        self.assertIn(
            "docker compose stop simulation plc hmi router", output
        )
        self.assertIn("Volumes are preserved", output)

    def test_start_script_handles_demo_container_not_existing_yet(self):
        fixture_directory = REPOSITORY_ROOT / "python" / "fixtures"
        with tempfile.TemporaryDirectory() as temporary_directory:
            environment = os.environ.copy()
            environment["PATH"] = str(fixture_directory) + os.pathsep + environment["PATH"]
            environment["FAKE_DOCKER_STATE"] = str(
                Path(temporary_directory) / "reactor-running.txt"
            )

            result = subprocess.run(
                [
                    "powershell.exe",
                    "-NoLogo",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(REPOSITORY_ROOT / "scripts" / "Start-ReactorDemo.ps1"),
                    "-SkipOpen",
                    "-SimulationDurationSeconds",
                    "60",
                ],
                cwd=REPOSITORY_ROOT,
                env=environment,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Starting the reactor bridge", result.stdout)
        self.assertIn("Reactor demo is ready", result.stdout)

    def test_stopped_docker_engine_starts_through_desktop_cli(self):
        fixture_directory = REPOSITORY_ROOT / "python" / "fixtures"
        with tempfile.TemporaryDirectory() as temporary_directory:
            desktop_state = Path(temporary_directory) / "desktop-running.txt"
            environment = os.environ.copy()
            environment["PATH"] = str(fixture_directory) + os.pathsep + environment["PATH"]
            environment["FAKE_DOCKER_INFO_FAIL_UNTIL"] = str(desktop_state)
            environment["FAKE_DOCKER_DESKTOP_STATE"] = str(desktop_state)
            environment["FAKE_DOCKER_STATE"] = str(
                Path(temporary_directory) / "reactor-running.txt"
            )
            environment["ProgramFiles"] = temporary_directory
            environment["LOCALAPPDATA"] = temporary_directory

            result = subprocess.run(
                [
                    "powershell.exe",
                    "-NoLogo",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(REPOSITORY_ROOT / "scripts" / "Start-ReactorDemo.ps1"),
                    "-SkipOpen",
                    "-SimulationDurationSeconds",
                    "60",
                ],
                cwd=REPOSITORY_ROOT,
                env=environment,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            desktop_started = desktop_state.exists()

        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertTrue(desktop_started, output)
        self.assertIn("Starting Docker Desktop", output)
        self.assertIn("Reactor demo is ready", output)

    def test_running_bridge_is_still_checked_for_readiness(self):
        fixture_directory = REPOSITORY_ROOT / "python" / "fixtures"
        with tempfile.TemporaryDirectory() as temporary_directory:
            state_path = Path(temporary_directory) / "reactor-running.txt"
            state_path.write_text("running", encoding="utf-8")
            environment = os.environ.copy()
            environment["PATH"] = str(fixture_directory) + os.pathsep + environment["PATH"]
            environment["FAKE_DOCKER_STATE"] = str(state_path)
            environment["FAKE_REACTOR_DISAPPEAR_AFTER_REUSE"] = str(
                Path(temporary_directory) / "reactor-checked.txt"
            )

            result = subprocess.run(
                [
                    "powershell.exe",
                    "-NoLogo",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(REPOSITORY_ROOT / "scripts" / "Start-ReactorDemo.ps1"),
                    "-SkipOpen",
                ],
                cwd=REPOSITORY_ROOT,
                env=environment,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )

        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, output)
        self.assertIn(
            "reactor bridge stopped during startup",
            " ".join(output.lower().split()),
        )


if __name__ == "__main__":
    unittest.main()
