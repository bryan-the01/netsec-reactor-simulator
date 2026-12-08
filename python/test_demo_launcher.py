import io
import json
import os
import subprocess
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _make_fake_scadalts_server():
    empty_export = {
        "dataSources": [
            {
                "xid": "DS_939670",
                "host": "192.168.95.2",
                "port": 502,
                "updatePeriods": 2,
            }
        ],
        "dataPoints": [],
        "graphicalViews": [],
    }
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w") as archive:
        archive.writestr("json_project.txt", json.dumps(empty_export))
    export_bytes = zip_buffer.getvalue()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            if self.path.startswith("/api/auth/"):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"true")
                return
            if self.path.startswith("/api/export/config/only-text"):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(export_bytes)
                return
            if self.path.startswith("/api/datasource/getAll"):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    json.dumps([{"id": 1, "xid": "DS_939670", "enabled": True}]).encode()
                )
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            self.rfile.read(length)
            if "importData.dwr" in self.path:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"s0.importStarted=true;\n")
                return
            if "importUpdate.dwr" in self.path:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"s0.complete=true;\n")
                return
            if "toggleDataSource.dwr" in self.path:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{id:1,enabled:true}\n")
                return
            self.send_response(404)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}"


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
        self.assertIn(
            "PROVISION Scada-LTS Reactor Control view (GV_REACTOR_DEMO)",
            output,
        )
        self.assertIn("GRFICS_ENABLED=false", output)
        self.assertIn("--duration 604800 --no-sensor-attack --interactive-control", output)
        self.assertNotIn("pip install", output)
        self.assertNotIn("http://127.0.0.1/", output)
        self.assertIn("http://127.0.0.1:6081/views.shtm?viewXid=GV_REACTOR_DEMO", output)
        self.assertIn("http://localhost:8082/", output)

    def test_stop_launcher_stops_only_demo_and_preserves_volumes(self):
        result = run_launcher("Stop Reactor Demo.cmd")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = result.stdout + result.stderr
        self.assertIn("docker stop reactor-modbus-attacker", output)
        self.assertIn("docker stop reactor-sim-demo", output)
        self.assertIn(
            "docker compose stop plc hmi router", output
        )
        self.assertNotIn("simulation", output)
        self.assertIn("Volumes are preserved", output)

    def test_start_script_handles_demo_container_not_existing_yet(self):
        fixture_directory = REPOSITORY_ROOT / "python" / "fixtures"
        server, scada_url = _make_fake_scadalts_server()
        try:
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
                        "-ScadaLtsUrl",
                        scada_url,
                    ],
                    cwd=REPOSITORY_ROOT,
                    env=environment,
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
        finally:
            server.shutdown()
            server.server_close()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Starting the reactor bridge", result.stdout)
        self.assertIn("Reactor demo is ready", result.stdout)

    def test_start_script_builds_missing_reactor_image_only_once(self):
        fixture_directory = REPOSITORY_ROOT / "python" / "fixtures"
        server, scada_url = _make_fake_scadalts_server()
        try:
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
                    "-ScadaLtsUrl",
                    scada_url,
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
        finally:
            server.shutdown()
            server.server_close()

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
        server, scada_url = _make_fake_scadalts_server()
        try:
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
                        "-ScadaLtsUrl",
                        scada_url,
                    ],
                    cwd=REPOSITORY_ROOT,
                    env=environment,
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                desktop_started = desktop_state.exists()
        finally:
            server.shutdown()
            server.server_close()

        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertTrue(desktop_started, output)
        self.assertIn("Starting Docker Desktop", output)
        self.assertIn("Reactor demo is ready", output)

    def test_running_bridge_is_still_checked_for_readiness(self):
        fixture_directory = REPOSITORY_ROOT / "python" / "fixtures"
        server, scada_url = _make_fake_scadalts_server()
        try:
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
                        "-ScadaLtsUrl",
                        scada_url,
                    ],
                    cwd=REPOSITORY_ROOT,
                    env=environment,
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
        finally:
            server.shutdown()
            server.server_close()

        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 1, output)
        self.assertIn(
            "reactor bridge stopped during startup",
            " ".join(output.lower().split()),
        )

    def test_openplc_provisioning_restarts_plc_only_when_changed(self):
        fixture_directory = REPOSITORY_ROOT / "python" / "fixtures"
        server, scada_url = _make_fake_scadalts_server()
        try:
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
                    "-ScadaLtsUrl",
                    scada_url,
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
        finally:
            server.shutdown()
            server.server_close()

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
