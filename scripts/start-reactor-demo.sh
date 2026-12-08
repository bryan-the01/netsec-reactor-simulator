#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DRY_RUN=false
SKIP_OPEN=false
SIMULATION_DURATION_S="${SIMULATION_DURATION_S:-604800}"
SENSOR_ATTACK_ENABLED="${SENSOR_ATTACK_ENABLED:-false}"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run|-DryRun)
            DRY_RUN=true
            shift
            ;;
        --skip-open|-SkipOpen)
            SKIP_OPEN=true
            shift
            ;;
        --duration)
            SIMULATION_DURATION_S="$2"
            shift 2
            ;;
        *)
            echo "Unknown option: $1" >&2
            echo "Usage: $0 [--dry-run] [--skip-open] [--duration SECONDS]" >&2
            exit 1
            ;;
    esac
done

PAGES=(
    "http://localhost:1881/home"
    "http://localhost:8082/"
)

cd "$REPO_ROOT"

if [[ "$DRY_RUN" == "true" ]]; then
    echo "DRY RUN - no Docker or browser changes will be made."
    echo "SIMULATION_DURATION_S=$SIMULATION_DURATION_S docker compose up -d --build openplc fuxa reactor-sim"
    echo "WAIT healthy: openplc fuxa"
    echo "WAIT logs reactor-sim: live: ready"
    for page in "${PAGES[@]}"; do
        echo "OPEN $page"
    done
    exit 0
fi

if ! command -v docker >/dev/null 2>&1; then
    echo "Error: docker command not found. Install Docker Engine / Docker Desktop first." >&2
    exit 1
fi

echo "Starting OpenPLC, FUXA SCADA, and the reactor thermal simulator..."
SIMULATION_DURATION_S="$SIMULATION_DURATION_S" SENSOR_ATTACK_ENABLED="$SENSOR_ATTACK_ENABLED" docker compose up -d --build openplc fuxa reactor-sim

echo "Waiting for OpenPLC and FUXA to report healthy..."
deadline=$((SECONDS + 240))
while (( SECONDS < deadline )); do
    openplc_health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' openplc 2>/dev/null || echo "starting")"
    fuxa_health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' fuxa 2>/dev/null || echo "starting")"
    if [[ "$openplc_health" == "healthy" && "$fuxa_health" == "healthy" ]]; then
        break
    fi
    if [[ "$openplc_health" == "unhealthy" || "$fuxa_health" == "unhealthy" ]]; then
        echo "Error: a core container reported unhealthy (openplc=$openplc_health, fuxa=$fuxa_health)." >&2
        exit 1
    fi
    sleep 2
done

echo "Waiting for reactor-sim first control cycle..."
started_at="$(docker inspect --format '{{.State.StartedAt}}' reactor-sim)"
deadline=$((SECONDS + 120))
ready=false
while (( SECONDS < deadline )); do
    if docker logs --since "$started_at" reactor-sim 2>&1 | grep -q "live: ready"; then
        ready=true
        break
    fi
    state="$(docker inspect --format '{{.State.Status}}' reactor-sim 2>/dev/null || echo "unknown")"
    if [[ "$state" == "exited" || "$state" == "dead" ]]; then
        echo "Error: reactor-sim stopped unexpectedly:" >&2
        docker logs --tail 40 reactor-sim >&2
        exit 1
    fi
    sleep 2
done

if [[ "$ready" != "true" ]]; then
    echo "Error: timed out waiting for reactor-sim readiness." >&2
    exit 1
fi

if [[ "$SKIP_OPEN" != "true" ]]; then
    for page in "${PAGES[@]}"; do
        if command -v xdg-open >/dev/null 2>&1; then
            xdg-open "$page" >/dev/null 2>&1 || true
        elif command -v open >/dev/null 2>&1; then
            open "$page" >/dev/null 2>&1 || true
        fi
    done
fi

echo ""
echo "Reactor FUXA demo is ready."
echo "FUXA SCADA HMI: ${PAGES[0]}"
echo "OpenPLC Web UI: ${PAGES[1]} (openplc / openplc)"
