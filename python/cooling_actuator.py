"""PLC-written commands/status: TCP 1503 unit 1, PyModbus 3.11.1.

Coils 0..8 mirror PLC outputs; HR 0/1 contain pump % and voted temp x10.
Last commands persist on disconnect; startup checking is not a watchdog.
"""
import time
from dataclasses import dataclass

from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext
from pymodbus.server import ModbusTcpServer


@dataclass(frozen=True)
class Commands:
    cooling_on: bool
    high_alarm: bool
    valve_open: bool
    low_flow_alarm: bool
    vote_valid: bool
    rejected_sensors: tuple
    sensor_fault: bool
    speed_pct: int
    voted_temperature_c: float | None


class _ActuatorDeviceContext(ModbusDeviceContext):
    def __init__(self, coils, words, on_command):
        super().__init__(co=coils, hr=words)
        self.on_command = on_command

    def setValues(self, fc_as_hex, address, values):
        if fc_as_hex in (6, 16) and address == 0 and not 0 <= values[0] <= 100:
            return 3  # Modbus Illegal Data Value; no partial write.
        result = super().setValues(fc_as_hex, address, values)
        if result is None and fc_as_hex in (5, 6, 15, 16):
            area = "coil" if fc_as_hex in (5, 15) else "register"
            self.on_command(area, address, len(values))
        return result


class CoolingActuator:
    def __init__(self, host="127.0.0.1", port=1503, device_id=1):
        self.address = (host, port)
        self.started_at = time.monotonic()
        self.first_command_at = self.last_command_at = None
        self.last_write_at = {}
        # Wire address 0 maps to internal address 1 in PyModbus 3.11.1.
        self.coils = ModbusSequentialDataBlock(1, [False] * 9)
        self.words = ModbusSequentialDataBlock(1, [0, 0])
        self.store = _ActuatorDeviceContext(self.coils, self.words, self._record_command)
        self.context = ModbusServerContext(devices={device_id: self.store}, single=False)

    def _record_command(self, area, address, count):
        now = time.monotonic()
        for offset in range(address, address + count):
            self.last_write_at[(area, offset)] = now
        self.last_command_at = now
        if self.first_command_at is None:
            self.first_command_at = now
            print(f"Actuator: first PLC write after {now - self.started_at:.1f}s", flush=True)

    def pending_writes(self, now, max_age, after):
        required = [("coil", i) for i in range(9)] + [("register", i) for i in range(2)]
        return [f"{area} {offset}" for area, offset in required
                if self.last_write_at.get((area, offset), float("-inf")) < after
                or now - self.last_write_at.get((area, offset), float("-inf")) > max_age]

    def snapshot(self):
        bits = [bool(x) for x in self.coils.getValues(1, count=9)]
        speed, voted = self.words.getValues(1, count=2)
        return Commands(*bits[:5], tuple(bits[5:8]), bits[8], speed,
                        voted / 10.0 if bits[4] else None)

    @property
    def cooling_active(self):
        return self.snapshot().cooling_on

    async def run(self):
        server = ModbusTcpServer(self.context, address=self.address)
        try:
            await server.serve_forever()
        finally:
            await server.shutdown()
