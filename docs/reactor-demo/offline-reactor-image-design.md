# Offline Reactor Image Design

## Intent

Make the one-click demo start reliably after the laptop boots even when the
GRFICS runtime network cannot reach the Python package index.

## Goals

- Install the pinned `pymodbus` dependency while building a local Docker image.
- Build that image automatically on the first launch when it is missing.
- Start the reactor bridge directly, without downloading packages at runtime.
- Keep the existing one-click launcher, container names, networks, and URLs.
- Explain that the first image build may require internet access, while later
  launches use the local image.

## Non-goals

- Bundling the upstream GRFICS images into this repository.
- Changing reactor physics, PLC mappings, or HMI behavior.
- Replacing Docker Desktop or the existing GRFICS Compose stack.

## Approaches

1. Keep installing dependencies on every launch. This is simple but fails on
   the isolated runtime network and makes demonstrations depend on the internet.
2. Vendor Python packages into the repository. This works offline but adds
   platform-specific package artifacts and manual dependency upkeep.
3. Build a small project image from `python:3.11-slim` and install the pinned
   requirements during the image build. This preserves normal Python dependency
   management and removes runtime internet access.

The selected approach is 3. The launcher checks for
`netsec-reactor-sim:local` after Docker becomes ready and builds it only when
missing. The Compose service then runs `python main.py` directly.

## Constraints

- Windows PowerShell 5.1 compatibility.
- Existing Docker volumes must be preserved.
- The live source mount remains so Python edits are visible without rebuilding.
- A clean computer still needs internet access to pull base images and build the
  local image once.
