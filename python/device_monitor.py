"""Read-only Python device monitor; never pushes measurements into OpenPLC."""
from dataclasses import dataclass
from pymodbus.client import ModbusTcpClient

import config


@dataclass(frozen=True)
class DeviceState:
    temperatures_c: tuple
    flow_l_min: float
    inlet_temperature_c: float
    commands: dict


class DeviceMonitor:
    def __init__(self):
        self.sensors = ModbusTcpClient(config.DEVICE_HOST, port=config.SENSOR_PORT, timeout=1)
        self.actuator = ModbusTcpClient(config.DEVICE_HOST, port=config.ACTUATOR_PORT, timeout=1)

    @staticmethod
    def checked(response):
        if response.isError():
            raise RuntimeError(f"Device read failed: {response}")
        return response

    def read_state(self):
        if not self.sensors.connect() or not self.actuator.connect():
            raise ConnectionError("Python device servers unavailable; start main.py")
        values = [self.checked(self.sensors.read_input_registers(
            address=0, count=1, device_id=i)).registers[0] / 10.0 for i in range(1, 6)]
        bits = [bool(x) for x in self.checked(self.actuator.read_coils(
            address=0, count=9, device_id=1)).bits[:9]]
        speed, voted = self.checked(self.actuator.read_holding_registers(
            address=0, count=2, device_id=1)).registers
        commands = {
            "cooling_on": bits[0], "high_alarm": bits[1],
            "valve_open": bits[2], "low_flow_alarm": bits[3],
            "vote_valid": bits[4], "rejected_sensors": tuple(bits[5:8]),
            "sensor_fault": bits[8], "speed_pct": speed,
            "voted_temperature_c": voted / 10.0 if bits[4] else None,
        }
        return DeviceState(tuple(values[:3]), values[3], values[4], commands)

    def close(self):
        self.sensors.close()
        self.actuator.close()
