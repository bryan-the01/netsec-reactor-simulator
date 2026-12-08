# One-Click Reactor FUXA Demo Launcher Design

## Intent

Provide a single-command / double-click experience on Linux, macOS, and Windows
that starts the containerized OpenPLC controller, FUXA SCADA dashboard, and
continuous Python reactor simulator, waits for health and control-loop
readiness, and opens the FUXA and OpenPLC operator pages. Provide matching stop
launchers that preserve saved OpenPLC and FUXA volumes.

## Goals

- Start Docker Desktop automatically on Windows when its engine is not ready.
- Build and start `openplc`, `fuxa`, and `reactor-sim` from root
  `docker-compose.yml` on a standard bridge network (no macvlan setup required).
- Wait for `openplc` and `fuxa` health checks and `reactor-sim`'s first
  successful PLC control cycle (`live: ready`).
- Open FUXA (`http://localhost:1881/home`) and OpenPLC (`http://localhost:8082/`)
  in the default browser.
- Stop only the demo services (`docker compose stop`) without deleting volumes.

## Approach

- **Linux / macOS:** `scripts/start-reactor-demo.sh` and
  `scripts/stop-reactor-demo.sh` (supporting `--dry-run`, `--skip-open`, and
  `--duration`).
- **Windows:** `Start Reactor Demo.cmd` and `Stop Reactor Demo.cmd`, wrapping
  `scripts/Start-ReactorDemo.ps1` and `scripts/Stop-ReactorDemo.ps1` (supporting
  `-DryRun`, `-SkipOpen`, and `-SimulationDurationSeconds`).
- **Archived GRFICS:** Preserved separately under `legacy/grfics/`.
