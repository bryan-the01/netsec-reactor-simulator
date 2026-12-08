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
            "docker compose up -d plc hmi router", output
        )
        self.assertNotIn("simulation", output)
        self.assertIn("netsec-reactor-sim:local", output)
        self.assertIn(
            "docker compose -f docker-compose.grfics.yml build reactor-sim",
            output,
        )
        self.assertIn("reactor-sim-demo", output)
        self.assertIn(
            "PROVISION OpenPLC with OpenPLC/pous/programs/main.st and OpenPLC/mbconfig-grfics-reactor.cfg",
            output,
        )
        self.assertIn("GRFICS_ENABLED=false", output)
        self.assertIn("--duration 604800", output)
        self.assertNotIn("pip install", output)
        self.assertNotIn("http://127.0.0.1/", output)
        self.assertIn("http://127.0.0.1:6081/views.shtm#/", output)
        self.assertIn("http://localhost:8082/", output)

    def test_stop_launcher_stops_only_demo_and_preserves_volumes(self):
        result = run_launcher("Stop Reactor Demo.cmd")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = result.stdout + result.stderr
        self.assertIn("docker stop reactor-sim-demo", output)
        self.assertIn(
            "docker compose stop plc hmi router", output
        )
        self.assertNotIn("simulation", output)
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

    def test_start_script_builds_missing_reactor_image_only_once(self):
        fixture_directory = REPOSITORY_ROOT / "python" / "fixtures"
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_path = Path(temporary_directory)
            image_state = temporary_path / "reactor-image.txt"
            build_log = temporary_path / "image-builds.txt"
            environment = os.environ.copy()
            environment["PATH"] = str(fixture_directory) + os.pathsep + environment["PATH"]
            environment["FAKE_DOCKER_STATE"] = str(
                temporary_path / "reactor-running.txt"
            )
            environment["FAKE_DOCKER_IMAGE_STATE"] = str(image_state)
            environment["FAKE_DOCKER_BUILD_LOG"] = str(build_log)

            command = [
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
            ]
            first_result = subprocess.run(
                command,
                cwd=REPOSITORY_ROOT,
                env=environment,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            second_result = subprocess.run(
                command,
                cwd=REPOSITORY_ROOT,
                env=environment,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            build_count = (
                len(build_log.read_text(encoding="utf-8").splitlines())
                if build_log.exists()
                else 0
            )

        first_output = first_result.stdout + first_result.stderr
        second_output = second_result.stdout + second_result.stderr
        self.assertEqual(first_result.returncode, 0, first_output)
        self.assertEqual(second_result.returncode, 0, second_output)
        self.assertEqual(build_count, 1, first_output + second_output)
        self.assertIn("Building the local reactor image", first_output)
        self.assertNotIn("Building the local reactor image", second_output)

    def test_image_build_failure_stops_before_core_services_start(self):
        fixture_directory = REPOSITORY_ROOT / "python" / "fixtures"
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_path = Path(temporary_directory)
            command_log = temporary_path / "docker-commands.txt"
            environment = os.environ.copy()
            environment["PATH"] = str(fixture_directory) + os.pathsep + environment["PATH"]
            environment["FAKE_DOCKER_STATE"] = str(
                temporary_path / "reactor-running.txt"
            )
            environment["FAKE_DOCKER_IMAGE_STATE"] = str(
                temporary_path / "reactor-image.txt"
            )
            environment["FAKE_DOCKER_BUILD_FAIL"] = "1"
            environment["FAKE_DOCKER_COMMAND_LOG"] = str(command_log)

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
            commands = (
                command_log.read_text(encoding="utf-8")
                if command_log.exists()
                else ""
            )

        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, output)
        self.assertIn("Docker command failed", " ".join(output.split()))
        self.assertIn(
            "compose -f docker-compose.grfics.yml build reactor-sim",
            commands,
        )
        self.assertNotIn("compose up", commands)
        self.assertNotIn("compose -f docker-compose.grfics.yml run", commands)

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

    def test_openplc_provisioning_restarts_plc_only_when_changed(self):
        fixture_directory = REPOSITORY_ROOT / "python" / "fixtures"
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_path = Path(temporary_directory)
            changed_log = temporary_path / "commands-changed.txt"
            unchanged_log = temporary_path / "commands-unchanged.txt"
            command = [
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
            ]

            changed_env = os.environ.copy()
            changed_env["PATH"] = str(fixture_directory) + os.pathsep + changed_env["PATH"]
            changed_env["FAKE_DOCKER_STATE"] = str(temporary_path / "running-1.txt")
            changed_env["FAKE_OPENPLC_NEEDS_PROVISION"] = "1"
            changed_env["FAKE_DOCKER_COMMAND_LOG"] = str(changed_log)
            changed_result = subprocess.run(
                command,
                cwd=REPOSITORY_ROOT,
                env=changed_env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )

            unchanged_env = os.environ.copy()
            unchanged_env["PATH"] = str(fixture_directory) + os.pathsep + unchanged_env["PATH"]
            unchanged_env["FAKE_DOCKER_STATE"] = str(temporary_path / "running-2.txt")
            unchanged_env["FAKE_DOCKER_COMMAND_LOG"] = str(unchanged_log)
            unchanged_result = subprocess.run(
                command,
                cwd=REPOSITORY_ROOT,
                env=unchanged_env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )

            changed_commands = changed_log.read_text(encoding="utf-8")
            unchanged_commands = unchanged_log.read_text(encoding="utf-8")

        self.assertEqual(
            changed_result.returncode, 0, changed_result.stdout + changed_result.stderr
        )
        self.assertEqual(
            unchanged_result.returncode,
            0,
            unchanged_result.stdout + unchanged_result.stderr,
        )
        self.assertIn("exec plc /workdir/.venv/bin/python3 /tmp/provision_openplc.py", changed_commands)
        self.assertIn("restart plc", changed_commands)
        self.assertIn("exec plc /workdir/.venv/bin/python3 /tmp/provision_openplc.py", unchanged_commands)
        self.assertNotIn("restart plc", unchanged_commands)


if __name__ == "__main__":
    unittest.main()
