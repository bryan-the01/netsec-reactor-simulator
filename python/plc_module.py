"""Modbus client for sensor inputs, OpenPLC control outputs, and FUXA telemetry."""

from typing import NamedTuple

from pymodbus.client import ModbusTcpClient

import config


class Outputs(NamedTuple):
    cooling_on: bool
    high_alarm: bool
    valve_open: bool
    low_flow_alarm: bool
    vote_valid: bool
    rejected_sensor_1: bool
    rejected_sensor_2: bool
    rejected_sensor_3: bool
    speed_pct: int
    voted_temperature_c: float | None


class PLCState(NamedTuple):
    sensor_temperatures_c: tuple[float, float, float]
    flow_l_min: float
    inlet_temperature_c: float
    outputs: Outputs


class PLCModule:
    def __init__(
        self,
        ip=config.PLC_IP,
        port=config.PLC_PORT,
        device_id=config.DEVICE_ID,
    ):
        self.device_id = device_id
        self.client = ModbusTcpClient(ip, port=port, timeout=2)
        self._telemetry_supported = True

    def connect(self):
        if not self.client.connect():
            raise ConnectionError(
                "Could not connect to OpenPLC. Check that it is RUNNING "
                "and the configured Modbus TCP port is available."
            )

    @staticmethod
    def _checked(response, operation):
        if response.isError():
            raise RuntimeError(f"Modbus {operation} failed: {response}")
        return response

    def write_sensors(self, readings):
        values = [
            *readings.temperatures_x10,
            readings.flow_x10,
            readings.inlet_x10,
        ]
        response = self.client.write_registers(
            address=config.TEMPERATURE_REGISTER_START,
            values=values,
            device_id=self.device_id,
        )
        self._checked(response, "sensor write")

    def write_telemetry(
        self,
        *,
        plant_temperature_c: float,
        heat_input_kw: float,
        heat_removed_kw: float,
    ):
        """Mirror display-only plant telemetry registers (%MW7..%MW9) for FUXA."""
        if not self._telemetry_supported:
            return
        values = [
            round(plant_temperature_c * 10.0),
            round(heat_input_kw * 10.0),
            round(heat_removed_kw * 10.0),
        ]
        response = self.client.write_registers(
            address=config.PLANT_TEMPERATURE_REGISTER,
            values=values,
            device_id=self.device_id,
        )
        if response.isError():
            self._telemetry_supported = False
            print(
                "note: OpenPLC server does not expose telemetry registers "
                "%MW7..%MW9; continuing with core control registers only.",
                flush=True,
            )

    def write_sensor_temperature(self, sensor_id, temperature_x10):
        """Write one reported sensor value without replacing its peers."""
        if sensor_id not in (1, 2, 3):
            raise ValueError("sensor_id must be 1, 2, or 3")
        response = self.client.write_register(
            address=config.TEMPERATURE_REGISTER_START + sensor_id - 1,
            value=temperature_x10,
            device_id=self.device_id,
        )
        self._checked(response, "single-sensor write")

    def read_outputs(self):
        words = self._checked(
            self.client.read_holding_registers(
                address=config.VOTED_TEMPERATURE_REGISTER,
                count=2,
                device_id=self.device_id,
            ),
            "controller output register read",
        ).registers
        bits = self._checked(
            self.client.read_coils(
                address=config.COOLING_COIL,
                count=config.COIL_COUNT,
                device_id=self.device_id,
            ),
            "controller output coil read",
        ).bits[:config.COIL_COUNT]
        speed = words[1]
        if not 0 <= speed <= 100:
            raise ValueError(
                f"Unexpected pump speed {speed}; check the PLC buffer mapping."
            )
        vote_valid = bool(bits[config.VOTE_VALID_COIL])
        return Outputs(
            cooling_on=bool(bits[config.COOLING_COIL]),
            high_alarm=bool(bits[config.ALARM_COIL]),
            valve_open=bool(bits[config.VALVE_COIL]),
            low_flow_alarm=bool(bits[config.LOW_FLOW_COIL]),
            vote_valid=vote_valid,
            rejected_sensor_1=bool(bits[5]),
            rejected_sensor_2=bool(bits[6]),
            rejected_sensor_3=bool(bits[7]),
            speed_pct=speed,
            voted_temperature_c=words[0] / 10.0 if vote_valid else None,
        )

    def read_state(self):
        words = self._checked(
            self.client.read_holding_registers(
                address=config.TEMPERATURE_REGISTER_START,
                count=7,
                device_id=self.device_id,
            ),
            "process register read",
        ).registers
        return PLCState(
            sensor_temperatures_c=tuple(value / 10.0 for value in words[:3]),
            flow_l_min=words[config.FLOW_REGISTER] / 10.0,
            inlet_temperature_c=words[config.INLET_REGISTER] / 10.0,
            outputs=self.read_outputs(),
        )

    def close(self):
        self.client.close()
