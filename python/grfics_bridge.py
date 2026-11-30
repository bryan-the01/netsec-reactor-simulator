"""Send the calculated coolant flow and temperature to GRFICSv3 Modbus I/O."""

from pymodbus.client import ModbusTcpClient

import config


class GRFICSVisualizerBridge:
    def __init__(self):
        self.cooling_client = ModbusTcpClient(
            config.GRFICS_SIM_IP,
            port=config.GRFICS_SIM_PORT,
            timeout=2,
        )
        self.purge_client = ModbusTcpClient(
            config.GRFICS_PURGE_IP,
            port=config.GRFICS_SIM_PORT,
            timeout=2,
        )

    def connect(self):
        if not self.cooling_client.connect():
            raise ConnectionError(
                f"Could not connect to GRFICS cooling I/O at "
                f"{config.GRFICS_SIM_IP}:{config.GRFICS_SIM_PORT}"
            )
        if not self.purge_client.connect():
            self.cooling_client.close()
            raise ConnectionError(
                f"Could not connect to GRFICS purge I/O at "
                f"{config.GRFICS_PURGE_IP}:{config.GRFICS_SIM_PORT}"
            )

    @staticmethod
    def _checked(response, description):
        if response.isError():
            raise RuntimeError(f"GRFICS {description} failed: {response}")

    def sync_reactor_state(self, temperature_c, flow_l_min):
        flow_fraction = max(
            0.0,
            min(1.0, flow_l_min / config.FULL_FLOW_L_MIN),
        )
        flow_setpoint = round(flow_fraction * 65535)

        temperature_range = config.GRFICS_TEMP_MAX_C - config.GRFICS_TEMP_MIN_C
        if temperature_range <= 0:
            raise ValueError("GRFICS temperature display range must be positive")
        temperature_fraction = max(
            0.0,
            min(
                1.0,
                (temperature_c - config.GRFICS_TEMP_MIN_C) / temperature_range,
            ),
        )
        purge_setpoint = round(temperature_fraction * 65535)

        self._checked(
            self.cooling_client.write_register(
                address=config.GRFICS_FLOW_REGISTER,
                value=flow_setpoint,
                device_id=1,
            ),
            "coolant flow update",
        )
        self._checked(
            self.purge_client.write_register(
                address=config.GRFICS_PURGE_REGISTER,
                value=purge_setpoint,
                device_id=1,
            ),
            "temperature visualization update",
        )

    def close(self):
        self.cooling_client.close()
        self.purge_client.close()

