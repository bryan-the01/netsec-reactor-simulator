# Offline Reactor Image Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove runtime Python package downloads from the one-click reactor demo.

**Architecture:** A project Dockerfile installs `python/requirements.txt` into
`netsec-reactor-sim:local`. The launcher builds that image only when absent,
then starts the bridge with a direct Python command.

**Tech Stack:** Docker Compose, Python 3.11, PowerShell 5.1, Python unittest

**Spec:** `docs/reactor-demo/offline-reactor-image-design.md`

## Global Constraints

- Preserve existing container names, PLC addresses, URLs, and Docker volumes.
- Keep the `./python:/app` bind mount for live source changes.
- Do not download Python packages when starting the reactor container.
- Support Windows PowerShell 5.1 and project paths containing spaces.

## Review Focus

- Missing local image: the launcher builds it before starting core services.
- Existing local image: the launcher skips the build.
- Build failure: the launcher exits before partially starting the demo.
- Runtime network has no internet: `pymodbus` still imports from the image.
- Dry run: reports the conditional build and direct Python launch without side effects.

---

### Task 1: Conditional local image build

**Files:**
- Create: `python/Dockerfile`
- Modify: `docker-compose.grfics.yml`
- Modify: `scripts/Start-ReactorDemo.ps1`
- Modify: `python/fixtures/docker.ps1`
- Test: `python/test_demo_launcher.py`

**Interfaces:**
- Consumes: `python/requirements.txt` and the Docker CLI.
- Produces: `netsec-reactor-sim:local` and a launcher that builds it only when missing.

- [ ] **Step 1: Add launcher behavior tests for missing and existing images**

  Run the real PowerShell launcher against the fake Docker CLI. Assert a missing
  image creates the build marker, an existing image does not, and both reach the
  ready state. The production mutation caught is removing or unconditionally
  invoking the image build.

- [ ] **Step 2: Run the launcher tests and verify RED**

  Run: `python -m unittest python.test_demo_launcher -v`

  Expected: FAIL because no image check or build exists.

- [ ] **Step 3: Implement the image and conditional launcher build**

  Build `netsec-reactor-sim:local` from `python/Dockerfile`, remove the runtime
  `pip install`, and start `python main.py --duration <seconds>` directly.

- [ ] **Step 4: Run the launcher tests and full Python suite**

  Run: `python -m unittest python.test_demo_launcher -v`

  Expected: all launcher tests PASS.

  Run: `python -m unittest discover -s python -p "test_*.py" -v`

  Expected: all tests PASS in the built image.

### Task 2: Operator documentation and offline verification

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes: image name and launcher behavior from Task 1.
- Produces: first-build, repeat-launch, and manual-build instructions.

- [ ] **Step 1: Update startup and manual fallback instructions**

  Explain the one-time build requirement and replace the manual runtime install
  command with a build followed by a direct Python launch.

- [ ] **Step 2: Build and prove the image works without a network**

  Run: `docker compose -f docker-compose.grfics.yml build reactor-sim`

  Expected: exit 0.

  Run: `docker run --rm --network none netsec-reactor-sim:local python -c "import pymodbus; print(pymodbus.__version__)"`

  Expected: prints the pinned version and exits 0.

- [ ] **Step 3: Run repository checks**

  Run: `git diff --check`

  Expected: no output and exit 0.
