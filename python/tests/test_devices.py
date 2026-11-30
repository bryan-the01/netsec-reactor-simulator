"""Wire-level checks using real PyModbus 3.11.1 TCP clients and servers."""
import asyncio
from contextlib import suppress
import csv
import socket
import tempfile
import time
import unittest
from pathlib import Path

from pymodbus.client import AsyncModbusTcpClient

import config
from cooling_actuator import CoolingActuator
from data_logger import RunLog
from main import wait_for_plc
from modbus_sensor_server import ModbusSensorServer
from reactor import Reactor
from temperature_sensor import TemperatureSensor


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class DeviceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.plant = Reactor(70.0)
        self.instruments = {i: TemperatureSensor(self.plant) for i in (1, 2, 3)}
        readers = {i: sensor.read_temperature for i, sensor in self.instruments.items()}
        readers[4] = lambda: round(self.plant.flow_l_min * 10)
        readers[5] = lambda: round(self.plant.inlet_temperature * 10)
        sensor_port, actuator_port = free_port(), free_port()
        self.io = ModbusSensorServer(readers, port=sensor_port, sample_interval=0.01)
        self.actuator = CoolingActuator(port=actuator_port)
        self.tasks = [asyncio.create_task(self.io.run()), asyncio.create_task(self.actuator.run())]
        await asyncio.sleep(0.05)
        self.sensor_client = AsyncModbusTcpClient("127.0.0.1", port=sensor_port)
        self.command_client = AsyncModbusTcpClient("127.0.0.1", port=actuator_port)
        self.assertTrue(await self.sensor_client.connect())
        self.assertTrue(await self.command_client.connect())

    async def asyncTearDown(self):
        self.sensor_client.close()
        self.command_client.close()
        for task in self.tasks:
            task.cancel()
        for task in self.tasks:
            with suppress(asyncio.CancelledError):
                await task

    async def poll_all(self):
        result = []
        for i in range(1, 6):
            response = await self.sensor_client.read_input_registers(address=0, count=1, device_id=i)
            self.assertFalse(response.isError())
            result.append(response.registers[0])
        return result

    async def test_measurements_and_attack_isolation(self):
        self.assertEqual(await self.poll_all(), [700, 700, 700, 0, 250])
        self.instruments[3].fixed_reported_temperature = 100.0
        self.plant.temperature = 73.2
        await asyncio.sleep(0.03)
        self.assertEqual((await self.poll_all())[:3], [732, 732, 1000])
        self.assertEqual(self.plant.temperature, 73.2)

    async def test_commands_drive_flow_and_validate_speed(self):
        bits = [True, False, True, False, True, False, False, True, True]
        self.assertFalse((await self.command_client.write_coils(address=0, values=bits, device_id=1)).isError())
        self.assertFalse((await self.command_client.write_registers(address=0, values=[75, 700], device_id=1)).isError())
        c = self.actuator.snapshot()
        self.assertEqual((c.speed_pct, c.voted_temperature_c, c.rejected_sensors), (75, 70.0, (False, False, True)))
        self.plant.update(c.cooling_on, 1.0, pump_speed_pct=c.speed_pct, valve_open=c.valve_open)
        self.assertEqual(self.plant.flow_l_min, 3.0)
        for _ in range(5):
            self.plant.update(True, 1.0, pump_speed_pct=75, valve_open=True)
        self.assertEqual(self.plant.flow_l_min, 9.0)
        response = await self.command_client.write_registers(address=0, values=[101, 900], device_id=1)
        self.assertTrue(response.isError())
        self.assertEqual(self.actuator.snapshot().speed_pct, 75)
        self.assertEqual(self.actuator.snapshot().voted_temperature_c, 70.0)

    async def test_readiness_requires_all_new_channels(self):
        await self.poll_all()
        await self.command_client.write_coil(address=0, value=False, device_id=1)
        pending = self.actuator.pending_writes(time.monotonic(), 2, max(self.io.first_poll_at.values()))
        self.assertIn("register 0", pending)
        self.assertIn("coil 8", pending)
        waiter = asyncio.create_task(wait_for_plc(self.io, self.actuator))
        await asyncio.sleep(0.02)
        self.assertFalse(waiter.done())
        await self.command_client.write_coils(address=0, values=[False] * 9, device_id=1)
        await self.command_client.write_registers(address=0, values=[0, 700], device_id=1)
        await asyncio.wait_for(waiter, 1)
        self.assertIn("coil 0", self.actuator.pending_writes(time.monotonic() + 3, 2, 0))

    async def test_partial_command_ranges_and_unavailable_vote(self):
        for i in range(9):
            self.assertFalse((await self.command_client.write_coil(address=i, value=False, device_id=1)).isError())
        await self.command_client.write_register(address=0, value=100, device_id=1)
        await self.command_client.write_register(address=1, value=0, device_id=1)
        self.assertIsNone(self.actuator.snapshot().voted_temperature_c)
        self.assertEqual(self.actuator.pending_writes(time.monotonic(), 2, 0), [])


class PhysicsAndLogTests(unittest.TestCase):
    def test_no_flow_heating_and_flow_dependence(self):
        p = Reactor(70)
        p.update(False, 1)
        self.assertAlmostEqual(p.temperature, 70.2)
        low, high = Reactor(70), Reactor(70)
        for _ in range(60):
            low.update(True, 1, pump_speed_pct=25)
            high.update(True, 1, pump_speed_pct=75)
        self.assertLess(high.temperature, low.temperature)
        for _ in range(4):
            high.update(True, 1, pump_speed_pct=75, valve_open=False)
        self.assertEqual(high.flow_l_min, 0)

    def test_csv_preserves_unavailable_vote_and_distinct_runs(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            with RunLog("baseline", directory) as log:
                log.record(Voted_Temperature=None, Pump_Speed_Percent=75)
                path = log.path
            with RunLog("baseline", directory) as other:
                self.assertNotEqual(path, other.path)
            with path.open(newline="") as file:
                self.assertEqual(list(csv.DictReader(file)), [{"Voted_Temperature": "", "Pump_Speed_Percent": "75"}])


if __name__ == "__main__":
    unittest.main()
