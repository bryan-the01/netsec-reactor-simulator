#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DRY_RUN=false

if [[ "${1:-}" == "--dry-run" || "${1:-}" == "-DryRun" ]]; then
    DRY_RUN=true
fi

cd "$REPO_ROOT"

if [[ "$DRY_RUN" == "true" ]]; then
    echo "DRY RUN - no Docker changes will be made."
    echo "docker stop reactor-modbus-attacker"
    echo "docker compose stop reactor-sim fuxa openplc"
    echo "Volumes are preserved."
    exit 0
fi

echo "Stopping reactor-sim, FUXA, and OpenPLC (preserving volumes)..."
docker stop reactor-modbus-attacker >/dev/null 2>&1 || true
docker compose stop reactor-sim fuxa openplc
echo "Reactor demo stopped. Volumes are preserved."
