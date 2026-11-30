# One-Click Reactor Demo Launcher Design

## Intent

Provide a Windows double-click experience that starts the reactor demo after a
laptop boot, waits for Docker and the required services, starts the continuous
reactor bridge, and opens the operator pages. Provide a matching stop launcher
that preserves PLC and HMI data.

## Goals

- Start Docker Desktop when its engine is not ready.
- Start the GRFICS simulation, PLC, HMI, and router containers.
- Wait for container health before starting the reactor bridge.
- Run the reactor bridge for one week or until stopped.
- Open GRFICS 3D, Scada-LTS, and OpenPLC in the default browser.
- Fail with a readable message and keep the window open on error.
- Stop only this demo's containers without deleting volumes.

## Non-goals

- Starting optional EWS, Kali, Caldera, Wazuh, or Zeek services.
- Rebuilding a clean machine from an empty Docker installation.
- Editing the GRFICS or Scada-LTS visuals.

## Approach

Use `Start Reactor Demo.cmd` and `Stop Reactor Demo.cmd` as the user-facing
files. Each wrapper calls a focused PowerShell script under `scripts/` using a
path relative to the repository, so spaces in the project path are safe.
PowerShell owns Docker discovery, readiness polling, error handling, and browser
opening. Both scripts expose `-DryRun` for automated behavioral tests that do
not mutate Docker state.

The start script uses the existing Compose files and the tested GRFICS/OpenPLC
addresses. The stop script uses `docker stop` and `docker compose stop`, never
`docker compose down` or volume deletion.

## Constraints

- Windows with Docker Desktop and PowerShell 5.1 or newer.
- Preserve the current `scadalts_db` and `plc_volume` volumes.
- OpenPLC must use `http://localhost:8082/` on this laptop because host port
  8080 is occupied by Windows, WSL, and Docker relay listeners.
- The core demo remains the four services already tested live.
