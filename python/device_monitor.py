"""Read sensor values and stored PLC commands for the HMI."""

from dataclasses import dataclass
from pymodbus.client import ModbusTcpClient

import config


# Package the readings together for the HMI.
# frozen=True prevents reassigning these fields after creation.
@dataclass(frozen=True)
class DeviceState:
    temperatures_c: tuple
    flow_l_min: float
    inlet_temperature_c: float
    commands: dict

class DeviceMonitor:
    def __init__(self):
        # Create a client for the sensor server on port 1502.
        self.sensors = ModbusTcpClient(
            config.DEVICE_HOST,
            port=config.SENSOR_PORT,
            timeout=1,
        )

        # Create a client for the actuator server on port 1503.
        self.actuator = ModbusTcpClient(
            config.DEVICE_HOST,
            port=config.ACTUATOR_PORT,
            timeout=1,
        )

    # This helper checks responses without needing access to self.
    @staticmethod
    def checked(response):
        # Stop this update if the server reports a Modbus error.
        if response.isError():
            raise RuntimeError(f"Device read failed: {response}")
        return response

    def read_state(self):
        # Connect to both servers, or reuse their existing connections.
        if not self.sensors.connect() or not self.actuator.connect():
            raise ConnectionError(
                "Python device servers unavailable; start main.py"
            )

        # Read input register 0 from each device ID:
        # IDs 1–3 = temperatures, ID 4 = flow, ID 5 = inlet temperature.
        # Divide by 10 to restore the original measurement units.
        values = [
            self.checked(
                self.sensors.read_input_registers(
                    address=0,
                    count=1,
                    device_id=i,
                )
            ).registers[0] / 10.0
            for i in range(1, 6)
        ]

        # Read the nine Boolean commands/status values from coils 0–8.
        # Keep only nine bits because the response may contain padding.
        bits = [
            bool(x)
            for x in self.checked(
                self.actuator.read_coils(
                    address=0,
                    count=9,
                    device_id=1,
                )
            ).bits[:9]
        ]

        # Read holding register 0 (pump %) and register 1 (voted temp ×10).
        speed, voted = self.checked(
            self.actuator.read_holding_registers(
                address=0,
                count=2,
                device_id=1,
            )
        ).registers

        # Give the numbered coils/registers meaningful names.
        commands = {
            "cooling_on": bits[0],
            "high_alarm": bits[1],
            "valve_open": bits[2],
            "low_flow_alarm": bits[3],
            "vote_valid": bits[4],
            "rejected_sensors": tuple(bits[5:8]),
            "sensor_fault": bits[8],
            "speed_pct": speed,

            # Only report a voted temperature when the vote is valid.
            "voted_temperature_c": voted / 10.0 if bits[4] else None,
        }

        # Return the temperatures, flow, inlet, and commands to the HMI.
        return DeviceState(
            tuple(values[:3]),
            values[3],
            values[4],
            commands,
        )

    def close(self):
        # Release both client connections.
        self.sensors.close()
        self.actuator.close()