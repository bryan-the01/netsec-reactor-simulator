# One-Click Demo Launcher Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add tested Windows start/stop launchers and README instructions for the complete reactor demo.

**Architecture:** Double-clickable CMD files delegate to PowerShell scripts. The start script checks Docker, starts and health-checks the four core services, starts the reactor bridge, then opens three browser pages; the stop script preserves volumes while stopping only those components.

**Tech Stack:** Windows CMD, Windows PowerShell 5.1+, Docker Compose, Python unittest

**Spec:** `docs/superpowers/specs/2026-11-30-one-click-demo-launcher-design.md`

## Global Constraints

- Preserve `scadalts_db` and `plc_volume`; never delete volumes.
- Use `http://localhost:8080/` for OpenPLC.
- Start only `simulation`, `plc`, `hmi`, and `router` plus `reactor-sim-demo`.
- Support project paths containing spaces.
- Both launchers must provide `-DryRun` with no Docker or browser side effects.

## Review Focus

- Docker CLI missing: start launcher exits nonzero with a readable message.
- Docker Desktop installed but engine stopped: launcher starts it and waits with a timeout.
- Existing running `reactor-sim-demo`: launcher reuses it instead of failing on a name collision.
- A core service becomes unhealthy or times out: browser pages do not open.
- Project path contains spaces: CMD wrappers still resolve their PowerShell scripts.

---

### Task 1: Start and stop launchers

**Files:**
- Create: `Start Reactor Demo.cmd`
- Create: `Stop Reactor Demo.cmd`
- Create: `scripts/Start-ReactorDemo.ps1`
- Create: `scripts/Stop-ReactorDemo.ps1`
- Test: `python/test_demo_launcher.py`

**Interfaces:**
- Consumes: existing `docker-compose.yml` and `docker-compose.grfics.yml`
- Produces: double-click launchers; PowerShell `-DryRun` and `-SkipOpen` options

- [ ] **Step 1: Write failing launcher behavior tests**

  Execute both CMD files with `-DryRun`; assert success, the literal core
  services, reactor container name, safe stop operation, and expected URLs.

- [ ] **Step 2: Run the tests and verify RED**

  Run: `python -m unittest python.test_demo_launcher -v`

  Expected: FAIL because both CMD files are absent.

- [ ] **Step 3: Implement the CMD wrappers and PowerShell scripts**

  Build command arrays once and use the same arrays for dry-run output and real
  execution. Poll Docker and container health with bounded timeouts. Open pages
  only after successful startup.

- [ ] **Step 4: Run launcher tests and the complete Python suite**

  Run: `python -m unittest python.test_demo_launcher -v`

  Expected: PASS.

  Run: `python -m unittest discover -s python -p "test_*.py" -v`

  Expected: all tests PASS.

### Task 2: Operator documentation and live verification

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes: launcher file names and URLs from Task 1
- Produces: boot, start, stop, credentials, and troubleshooting instructions

- [ ] **Step 1: Document double-click startup and manual fallback**

  Explain Docker Desktop prerequisites, the three pages, credentials, safe stop,
  `-DryRun`, and the existing manual commands.

- [ ] **Step 2: Verify the real start script without opening browser tabs**

  Run: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/Start-ReactorDemo.ps1 -SkipOpen -SimulationDurationSeconds 120`

  Expected: four healthy core services and a running `reactor-sim-demo`.

- [ ] **Step 3: Verify endpoint responses and Modbus**

  Expected: GRFICS HTTP 200, Scada-LTS HTTP 200, OpenPLC redirect/login, and a
  successful Modbus read on PLC port 502.

- [ ] **Step 4: Run repository checks**

  Run: `git diff --check`

  Expected: no output and exit 0.
