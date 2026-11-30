"""Run three temperature devices and a cooling actuator on one reactor."""
import asyncio
import argparse
import time

import config
import data_logger
import reactor
from temperature_sensor import TemperatureSensor
from cooling_actuator import CoolingActuator
from modbus_sensor_server import ModbusSensorServer


async def wait_for_plc(sensor_io, actuator):
    """Hold simulated time until all device paths have recent activity.

    This observes valid Modbus operations, not authenticated PLC identity
    or the HMI connection. It is a startup check, not a runtime watchdog.
    """
    started = time.monotonic()
    next_status = started
    while True:
        now = time.monotonic()
        missing_sensors = [
            device_id for device_id in sensor_io.read_measurements
            if now - sensor_io.last_poll_at.get(device_id, float("-inf"))
            > config.PLC_STARTUP_MAX_AGE
        ]
        latest_first_poll = max(sensor_io.first_poll_at.values(), default=float("inf"))
        pending_writes = actuator.pending_writes(
            now, config.PLC_STARTUP_MAX_AGE, latest_first_poll
        )
        command_ready = not pending_writes
        if not missing_sensors and command_ready:
            print(
                f"Communication ready after {now - started:.1f}s. "
                "Starting reactor simulation at t=0.",
                flush=True,
            )
            return

        pending = []
        if missing_sensors:
            pending.append(f"recent polls for sensor IDs {missing_sensors}")
        if not command_ready:
            pending.append("recent PLC writes after initial polls: " + ", ".join(pending_writes))
        status = "; ".join(pending)
        if now - started >= config.PLC_STARTUP_TIMEOUT:
            raise TimeoutError(
                f"PLC startup timed out: waiting for {status}. "
                "Reactor simulation was not started. Check PLC RUN state "
                "and Remote Device settings."
            )
        if now >= next_status:
            print(f"Waiting for PLC communication: {status}", flush=True)
            next_status = now + 1.0
        await asyncio.sleep(0.05)


async def simulation_loop(plant, sensor_io, actuator, logger):
    for step in range(config.simulation_duration):
        # Let the sensor refresh and OpenPLC poll/write while time passes.
        await asyncio.sleep(config.delta_time)

        actual_temperature = plant.temperature
        # This is the sensor's exposed measurement, not a PLC readback.
        readings = sensor_io.get_measurements()
        reported_temperatures = {i: readings[i] / 10.0 for i in (1, 2, 3)}
        commands = actuator.snapshot()
        elapsed_before = step * config.delta_time
        heat_input = (config.INCREASED_HEAT_KW
                      if config.HEAT_STEP_ENABLED and elapsed_before >= config.HEAT_STEP_TIME_S
                      else config.HEAT_INPUT_KW)
        flow_before = plant.flow_l_min
        plant.update(commands.cooling_on, config.delta_time,
                     pump_speed_pct=commands.speed_pct,
                     valve_open=commands.valve_open, heat_input_kw=heat_input)

        elapsed_time = (step + 1) * config.delta_time
        cooling_status = "ON" if commands.cooling_on else "OFF"
        sensor_status = " | ".join(
            f"Sensor {device_id}: {value:.1f} C"
            for device_id, value in reported_temperatures.items()
        )
        print(
            f"Time: {elapsed_time:.1f}s | "
            f"Temperature: {plant.temperature:.1f} C | "
            f"{sensor_status} | "
            f"Cooling: {cooling_status} | Pump: {commands.speed_pct}% | "
            f"Flow: {plant.flow_l_min:.1f} L/min | "
            f"Heat in/out: {heat_input:.1f}/{plant.heat_removed_kw:.1f} kW | "
            f"Vote valid: {commands.vote_valid} | Rejected: {commands.rejected_sensors}",
            flush=True,
        )

        logger.record(
            Time=elapsed_time, Actual_Temperature=actual_temperature,
            Sensor_1_Temperature=reported_temperatures[1],
            Sensor_2_Temperature=reported_temperatures[2],
            Sensor_3_Temperature=reported_temperatures[3],
            Reported_Flow=readings[4] / 10.0, Reported_Inlet=readings[5] / 10.0,
            Voted_Temperature=commands.voted_temperature_c,
            Vote_Valid=commands.vote_valid, Sensor_1_Rejected=commands.rejected_sensors[0],
            Sensor_2_Rejected=commands.rejected_sensors[1],
            Sensor_3_Rejected=commands.rejected_sensors[2], Sensor_Fault=commands.sensor_fault,
            Cooling_ON=commands.cooling_on, Valve_Open=commands.valve_open,
            Pump_Speed_Percent=commands.speed_pct, High_Temp_Alarm=commands.high_alarm,
            Low_Flow_Alarm=commands.low_flow_alarm, Flow_Before=flow_before,
            Next_Flow=plant.flow_l_min, Heat_Input_kW=heat_input,
            Heat_Removed_kW=plant.heat_removed_kw, Next_Temperature=plant.temperature,
        )


async def main():
    if config.delta_time <= 0 or config.simulation_duration <= 0:
        raise ValueError("delta_time and simulation_duration must be positive")
    if config.PLC_STARTUP_TIMEOUT <= 0 or config.PLC_STARTUP_MAX_AGE <= 0:
        raise ValueError("PLC startup timeout and maximum age must be positive")

    plant = reactor.Reactor(initial_temperature=config.temperature)
    # Independent simulated instruments measuring the same physical reactor.
    temperature_sensors = {
        1: TemperatureSensor(plant),
        2: TemperatureSensor(plant),
        3: TemperatureSensor(plant),
    }
    if config.SENSOR_ATTACK_ENABLED:
        if config.COMPROMISED_SENSOR_ID not in temperature_sensors:
            raise ValueError("COMPROMISED_SENSOR_ID must be 1, 2, or 3")
        temperature_sensors[
            config.COMPROMISED_SENSOR_ID
        ].fixed_reported_temperature = config.FALSE_TEMPERATURE
    measurements = {
            device_id: instrument.read_temperature
            for device_id, instrument in temperature_sensors.items()
    }
    measurements[4] = lambda: round(plant.flow_l_min * 10)
    measurements[5] = lambda: round(plant.inlet_temperature * 10)
    sensor_io = ModbusSensorServer(
        read_measurements=measurements,
        host=config.DEVICE_HOST, port=config.SENSOR_PORT,
    )
    actuator = CoolingActuator(host=config.DEVICE_HOST, port=config.ACTUATOR_PORT, device_id=1)

    print("====================================", flush=True)
    print(" SIMPLIFIED REACTOR THERMAL CONTROL", flush=True)
    print("====================================", flush=True)
    print("Temperature: port 1502, input register 0, device IDs 1/2/3", flush=True)
    print("Flow/inlet: port 1502, input register 0, device IDs 4/5", flush=True)
    print("Actuator: port 1503, device 1, coils 0..8, holding registers 0..1", flush=True)
    if config.SENSOR_ATTACK_ENABLED:
        print(
            f"ATTACK: sensor {config.COMPROMISED_SENSOR_ID} reports a fixed "
            f"{config.FALSE_TEMPERATURE:.1f} C; other sensors remain honest.",
            flush=True,
        )
    else:
        print("Baseline: all sensors report honest measurements.", flush=True)
    print("OpenPLC must poll IDs 1..5 and write ALL command/status channels.", flush=True)
    print("Voting and variable-speed control execute in the PLC.", flush=True)

    log_mode = f"sensor-{config.COMPROMISED_SENSOR_ID}-stuck" if config.SENSOR_ATTACK_ENABLED else "baseline"
    logger = None
    try:
        # If any task fails, TaskGroup cancels the other tasks as well.
        async with asyncio.TaskGroup() as tasks:
            sensor_task = tasks.create_task(sensor_io.run())
            actuator_task = tasks.create_task(actuator.run())
            # Servers remain active while the physical model stays at t=0.
            await wait_for_plc(sensor_io, actuator)
            logger = data_logger.RunLog(log_mode)
            print(f"CSV: {logger.path}", flush=True)
            loop_task = tasks.create_task(
                simulation_loop(plant, sensor_io, actuator, logger)
            )
            await loop_task
            # The finite simulation has completed; close both endpoints.
            sensor_task.cancel()
            actuator_task.cancel()
    finally:
        if logger is not None:
            logger.file.close()

    print("\nSimulation complete.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    attack = parser.add_mutually_exclusive_group()
    attack.add_argument("--sensor-attack", dest="attack", action="store_true")
    attack.add_argument("--no-sensor-attack", dest="attack", action="store_false")
    parser.set_defaults(attack=config.SENSOR_ATTACK_ENABLED)
    parser.add_argument("--duration", type=int, help="number of simulation seconds")
    args = parser.parse_args()
    config.SENSOR_ATTACK_ENABLED = args.attack
    if args.duration is not None:
        if args.duration <= 0 or args.duration / config.delta_time % 1:
            parser.error("duration must be positive and a multiple of delta_time")
        config.simulation_duration = int(args.duration / config.delta_time)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nSimulation stopped.")
