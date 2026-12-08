"""Scenario definitions and runtime state control for repeatable attack demos."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_STATE_PATH = Path(__file__).resolve().parent / ".attack_state.json"


@dataclass(frozen=True)
class AttackScenario:
    key: str
    label: str
    description: str
    overrides: dict[int, float]


SCENARIOS: dict[str, AttackScenario] = {
    "normal": AttackScenario(
        key="normal",
        label="Normal / Honest Sensors",
        description="All 3 sensors report actual reactor temperature.",
        overrides={},
    ),
    "single-spoof": AttackScenario(
        key="single-spoof",
        label="Single-Sensor Spoof (S3 -> 100.0 C)",
        description="Compromises Sensor 3 at 100.0 C; PLC voting rejects outlier.",
        overrides={3: 100.0},
    ),
    "no-consensus": AttackScenario(
        key="no-consensus",
        label="Loss of Consensus (S2 -> 55.0 C, S3 -> 100.0 C)",
        description="Breaks sensor agreement; triggers NO CONSENSUS 100% fail-safe.",
        overrides={2: 55.0, 3: 100.0},
    ),
    "majority-spoof": AttackScenario(
        key="majority-spoof",
        label="Coordinated Majority Spoof (S1 & S2 -> 40.0 C)",
        description="Spoofs 2 of 3 sensors low so PLC cuts cooling while core heats.",
        overrides={1: 40.0, 2: 40.0},
    ),
}


def default_state() -> dict[str, Any]:
    return {
        "scenario": "normal",
        "overrides": {},
        "reset_nonce": 0,
    }


def _normalize_overrides(raw: Any) -> dict[int, float]:
    if not isinstance(raw, dict):
        return {}
    normalized: dict[int, float] = {}
    for key, value in raw.items():
        if value is None:
            continue
        sensor_id = int(key)
        if sensor_id not in (1, 2, 3):
            raise ValueError(f"Unsupported sensor id: {sensor_id}")
        normalized[sensor_id] = float(value)
    return normalized


def load_state(state_path: Path = DEFAULT_STATE_PATH) -> dict[str, Any]:
    """Read the attack control state, returning clean defaults if absent."""
    if not state_path.is_file():
        return default_state()
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default_state()
    if not isinstance(data, dict):
        return default_state()

    scenario = str(data.get("scenario", "normal"))
    if scenario not in SCENARIOS and scenario != "custom":
        scenario = "normal"
    return {
        "scenario": scenario,
        "overrides": _normalize_overrides(data.get("overrides", {})),
        "reset_nonce": int(data.get("reset_nonce", 0)),
    }


def save_state(state: dict[str, Any], state_path: Path = DEFAULT_STATE_PATH) -> dict[str, Any]:
    """Atomically persist the attack control state."""
    payload = {
        "scenario": str(state.get("scenario", "normal")),
        "overrides": {
            str(sensor_id): float(temp_c)
            for sensor_id, temp_c in _normalize_overrides(
                state.get("overrides", {})
            ).items()
        },
        "reset_nonce": int(state.get("reset_nonce", 0)),
    }
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_name(f".{state_path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, state_path)
    return load_state(state_path)


def set_scenario(
    scenario_key: str, *, state_path: Path = DEFAULT_STATE_PATH
) -> dict[str, Any]:
    """Activate a named attack scenario while preserving the reset counter."""
    if scenario_key not in SCENARIOS:
        available = ", ".join(SCENARIOS)
        raise ValueError(f"Unknown scenario {scenario_key!r}. Choose from: {available}")
    current = load_state(state_path)
    scenario = SCENARIOS[scenario_key]
    return save_state(
        {
            "scenario": scenario.key,
            "overrides": dict(scenario.overrides),
            "reset_nonce": current["reset_nonce"],
        },
        state_path=state_path,
    )


def trigger_full_reset(*, state_path: Path = DEFAULT_STATE_PATH) -> dict[str, Any]:
    """Restore normal sensors and request a thermal plant reset to 70.0 C."""
    current = load_state(state_path)
    return save_state(
        {
            "scenario": "normal",
            "overrides": {},
            "reset_nonce": current["reset_nonce"] + 1,
        },
        state_path=state_path,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state-file", type=Path, default=DEFAULT_STATE_PATH, help="control JSON path"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("status", help="print current scenario state as JSON")
    set_parser = subparsers.add_parser("set", help="activate an attack scenario")
    set_parser.add_argument("scenario", choices=tuple(SCENARIOS))
    subparsers.add_parser(
        "reset", help="restore normal sensors and reset plant temperature to initial state"
    )

    args = parser.parse_args()
    if args.command == "status":
        result = load_state(args.state_file)
    elif args.command == "set":
        result = set_scenario(args.scenario, state_path=args.state_file)
    else:
        result = trigger_full_reset(state_path=args.state_file)

    serializable = {
        "scenario": result["scenario"],
        "overrides": {str(k): v for k, v in result["overrides"].items()},
        "reset_nonce": result["reset_nonce"],
    }
    print(json.dumps(serializable, sort_keys=True))


if __name__ == "__main__":
    main()
