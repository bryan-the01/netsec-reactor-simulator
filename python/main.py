"""Run the OpenPLC-controlled thermal simulation or offline flow comparisons."""

import argparse
from pathlib import Path
import sys
import time

import attack_control
import config
from data_logger import RunLog
from reactor import Reactor
from sensor_bank import SensorBank


def _connect_with_retries(plc):
    attempts = max(1, config.PLC_CONNECT_RETRIES + 1)
    for attempt in range(1, attempts + 1):
        try:
            plc.connect()
            return
        except ConnectionError:
            if attempt >= attempts:
                raise
            print(
                f"live: waiting for OpenPLC ({attempt}/{attempts - 1})...",
                flush=True,
            )
            time.sleep(config.PLC_CONNECT_RETRY_DELAY_S)


def _load_legacy_grfics_bridge():
    legacy_dir = Path(__file__).resolve().parents[1] / "legacy" / "grfics"
    if legacy_dir.is_dir() and str(legacy_dir) not in sys.path:
        sys.path.insert(0, str(legacy_dir))
    from grfics_bridge import GRFICSVisualizerBridge

    return GRFICSVisualizerBridge()


def simulate(
    duration,
    *,
    plc=None,
    fixed_speed=None,
    attack_enabled=None,
    control_state_path=None,
):
    plant = Reactor(config.temperature)
    sensors = SensorBank(
        plant,
        attack_enabled=(
            config.SENSOR_ATTACK_ENABLED
            if attack_enabled is None
            else attack_enabled
        ),
    )
    mode = "live" if plc is not None else f"fixed_{fixed_speed}pct"
    elapsed = 0.0
    heat_elapsed = 0.0
    last_reset_nonce = (
        attack_control.load_state(control_state_path)["reset_nonce"]
        if control_state_path is not None
        else None
    )
    visualizer = None
    ready_reported = False
    print(f"{mode}: starting at {plant.temperature:.1f} C", flush=True)

    try:
        if plc is not None:
            _connect_with_retries(plc)
            if config.GRFICS_ENABLED:
                visualizer = _load_legacy_grfics_bridge()
                visualizer.connect()

        with RunLog(mode) as log:
            while elapsed < duration:
                interval_started = time.monotonic()
                dt = min(config.delta_time, duration - elapsed)
                if control_state_path is not None:
                    control_state = attack_control.load_state(control_state_path)
                    if control_state["reset_nonce"] != last_reset_nonce:
                        last_reset_nonce = control_state["reset_nonce"]
                        plant.reset(config.temperature)
                        heat_elapsed = 0.0
                        print(
                            f"live: thermal plant reset to {plant.temperature:.1f} C",
                            flush=True,
                        )
                    sensors.apply_overrides(control_state["overrides"])

                temperature_before = plant.temperature
                flow_before = plant.flow_l_min
                readings = sensors.read_all()
                heat_input_kw = config.HEAT_INPUT_KW

                if plc is None:
                    if fixed_speed is None:
                        raise ValueError(
                            "Offline simulation requires a fixed pump speed."
                        )
                    speed_pct = fixed_speed
                    cooling_on = speed_pct > 0
                    valve_open = True
                    high_alarm = low_flow_alarm = vote_valid = None
                    rejected = (None, None, None)
                    voted_temperature_c = temperature_before
                else:
                    plc.write_sensors(readings)
                    time.sleep(config.PLC_SCAN_WAIT_S)
                    outputs = plc.read_outputs()
                    speed_pct = outputs.speed_pct
                    cooling_on = outputs.cooling_on
                    valve_open = outputs.valve_open
                    high_alarm = outputs.high_alarm
                    low_flow_alarm = outputs.low_flow_alarm
                    vote_valid = outputs.vote_valid
                    rejected = (
                        outputs.rejected_sensor_1,
                        outputs.rejected_sensor_2,
                        outputs.rejected_sensor_3,
                    )
                    voted_temperature_c = outputs.voted_temperature_c
                    if heat_elapsed >= config.HEAT_STEP_TIME_S:
                        heat_input_kw = config.INCREASED_HEAT_KW

                plant.update(
                    cooling_on,
                    dt,
                    pump_speed_pct=speed_pct,
                    valve_open=valve_open,
                    heat_input_kw=heat_input_kw,
                )
                elapsed += dt
                heat_elapsed += dt

                if (
                    plc is not None
                    and config.PLC_TELEMETRY_ENABLED
                    and hasattr(plc, "write_telemetry")
                ):
                    plc.write_telemetry(
                        plant_temperature_c=plant.temperature,
                        heat_input_kw=heat_input_kw,
                        heat_removed_kw=plant.heat_removed_kw,
                    )

                if visualizer is not None:
                    visualizer.sync_reactor_state(
                        plant.temperature,
                        plant.flow_l_min,
                    )

                log.record(
                    elapsed=elapsed,
                    temperature_before=temperature_before,
                    readings=readings,
                    voted_temperature_c=voted_temperature_c,
                    vote_valid=vote_valid,
                    rejected_sensors=rejected,
                    cooling_on=cooling_on,
                    high_alarm=high_alarm,
                    low_flow_alarm=low_flow_alarm,
                    plant=plant,
                    flow_before=flow_before,
                    speed_pct=speed_pct,
                    valve_open=valve_open,
                    heat_input_kw=heat_input_kw,
                )

                if plc is not None and not ready_reported:
                    print(
                        "live: ready after first successful control cycle",
                        flush=True,
                    )
                    ready_reported = True

                sensor_text = ", ".join(
                    f"{value / 10.0:.1f}"
                    for value in readings.temperatures_x10
                )
                vote_text = (
                    "NO CONSENSUS"
                    if voted_temperature_c is None
                    else f"{voted_temperature_c:.1f} C"
                )
                alarm_text = (
                    f" | high alarm={high_alarm} low-flow alarm={low_flow_alarm}"
                    if plc is not None
                    else ""
                )
                print(
                    f"{elapsed:5.1f}s | T={plant.temperature:5.1f} C | "
                    f"sensors=[{sensor_text}] | vote={vote_text} | "
                    f"pump={speed_pct:3}% | flow={plant.flow_l_min:4.1f} L/min | "
                    f"heat in={heat_input_kw:4.1f} kW | "
                    f"heat out={plant.heat_removed_kw:4.1f} kW{alarm_text}",
                    flush=True,
                )

                if plc is not None:
                    time.sleep(
                        max(0.0, dt - (time.monotonic() - interval_started))
                    )

        print(f"CSV saved to {log.path}", flush=True)
    finally:
        if visualizer is not None:
            visualizer.close()
        if plc is not None:
            plc.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--duration",
        type=float,
        default=config.simulation_duration,
        help="simulated seconds",
    )
    parser.add_argument(
        "--compare",
        action="store_true",
        help="run fixed 25%% and 75%% pump-speed cases without OpenPLC",
    )
    parser.add_argument(
        "--sensor-attack",
        dest="sensor_attack_enabled",
        action="store_true",
        help="enable the configured stuck-sensor experiment",
    )
    parser.add_argument(
        "--no-sensor-attack",
        dest="sensor_attack_enabled",
        action="store_false",
        help="run with all three temperature sensors reporting honestly",
    )
    parser.add_argument(
        "--interactive-control",
        action="store_true",
        help="poll python/.attack_state.json for live attack and reset commands",
    )
    parser.add_argument(
        "--control-file",
        type=Path,
        default=attack_control.DEFAULT_STATE_PATH,
        help="path to interactive attack state JSON",
    )
    parser.set_defaults(sensor_attack_enabled=config.SENSOR_ATTACK_ENABLED)
    args = parser.parse_args()
    if args.duration <= 0:
        parser.error("duration must be a positive number of seconds")
    if config.delta_time <= 0:
        parser.error("SIMULATION_STEP_S must be positive")

    if args.compare:
        for speed in (25, 75):
            simulate(
                args.duration,
                fixed_speed=speed,
                attack_enabled=False,
            )
    else:
        from plc_module import PLCModule

        control_path = args.control_file if args.interactive_control else None
        if control_path is not None:
            if args.sensor_attack_enabled:
                attack_control.save_state(
                    attack_control.default_state(), state_path=control_path
                )
                attack_control.set_scenario("single-spoof", state_path=control_path)
            else:
                attack_control.save_state(
                    attack_control.default_state(), state_path=control_path
                )

        simulate(
            args.duration,
            plc=PLCModule(),
            attack_enabled=args.sensor_attack_enabled,
            control_state_path=control_path,
        )


if __name__ == "__main__":
    main()
