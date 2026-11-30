"""Store PLC commands on TCP 1503, unit 1. Requires PyModbus 3.11.1."""
from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext
from pymodbus.server import ModbusTcpServer


class CoolingActuator:
    def __init__(self, host="127.0.0.1", port=1503, device_id=1):
        self.address = (host, port)
        # PyModbus 3.11.1: internal address 1 corresponds to wire offset 0.
        self.coils = ModbusSequentialDataBlock(1, [False] * 9)
        # 65535 means "not received yet": pump 0% is a valid PLC command.
        self.words = ModbusSequentialDataBlock(1, [65535, 65535])
        self.store = ModbusDeviceContext(co=self.coils, hr=self.words)
        self.context = ModbusServerContext(devices={device_id: self.store}, single=False)

    def has_commands(self):
        """One-time check that both command registers have been initialized."""
        speed, voted = self.words.getValues(1, count=2)
        return speed != 65535 and voted != 65535

    def snapshot(self):
        """Read the commands/status currently stored by PLC writes."""
        bits = self.coils.getValues(1, count=9)
        speed, voted = self.words.getValues(1, count=2)
        return {
            "cooling_on": bool(bits[0]),
            "high_alarm": bool(bits[1]),
            "valve_open": bool(bits[2]),
            "low_flow_alarm": bool(bits[3]),
            "vote_valid": bool(bits[4]),
            "rejected_sensors": tuple(bool(value) for value in bits[5:8]),
            "sensor_fault": bool(bits[8]),
            "speed_pct": speed,
            "voted_temperature_c": voted / 10.0 if bits[4] else None,
        }

    async def run(self):
        server = ModbusTcpServer(self.context, address=self.address)
        try:
            await server.serve_forever()
        finally:
            await server.shutdown()
