"""Datastore/PDU contract checks that do not need network permission."""
import json
from pathlib import Path
import time
import unittest

from pymodbus.constants import ExcCodes

from cooling_actuator import CoolingActuator
from main import wait_for_plc
from modbus_sensor_server import ModbusSensorServer
from reactor import Reactor
from temperature_sensor import TemperatureSensor


def complete(coro):
    # These datastore coroutines have no I/O suspension points.
    try:
        coro.send(None)
    except StopIteration as result:
        return result.value
    finally:
        coro.close()
    raise AssertionError("Unexpected I/O suspension")


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.plant = Reactor(70)
        self.sensors = {i: TemperatureSensor(self.plant) for i in (1, 2, 3)}
        self.sensors[3].fixed_reported_temperature = 100
        readers = {i: s.read_temperature for i, s in self.sensors.items()}
        readers.update({4: lambda: round(self.plant.flow_l_min * 10),
                        5: lambda: round(self.plant.inlet_temperature * 10)})
        self.io = ModbusSensorServer(readers)
        self.actuator = CoolingActuator()

    def test_fc04_units_and_scaled_values(self):
        values = [self.io.context[i].getValues(4, 0, 1)[0] for i in range(1, 6)]
        self.assertEqual(values, [700, 700, 1000, 0, 250])
        self.assertEqual(set(self.io.last_poll_at), set(range(1, 6)))
        self.assertEqual(self.plant.temperature, 70)
        self.assertEqual(self.io.context[1].getValues(4, 1, 1), ExcCodes.ILLEGAL_ADDRESS)

    def test_fc15_fc16_and_reactor_response(self):
        self.assertIsNone(self.actuator.store.setValues(15, 0, [True, False, True, False, True, False, False, True, True]))
        self.assertIsNone(self.actuator.store.setValues(16, 0, [75, 700]))
        c = self.actuator.snapshot()
        self.assertEqual((c.speed_pct, c.voted_temperature_c, c.rejected_sensors), (75, 70, (False, False, True)))
        self.assertTrue(c.sensor_fault)
        self.plant.update(c.cooling_on, 1, pump_speed_pct=c.speed_pct, valve_open=c.valve_open)
        self.assertEqual(self.plant.flow_l_min, 3)
        self.assertAlmostEqual(self.plant.heat_removed_kw, 9.405)

    def test_invalid_speed_and_address_do_not_refresh_readiness(self):
        self.assertEqual(self.actuator.store.setValues(16, 0, [101, 999]), 3)
        self.assertEqual(self.actuator.store.setValues(16, 2, [75]), ExcCodes.ILLEGAL_ADDRESS)
        self.assertEqual(self.actuator.last_write_at, {})
        self.assertEqual(self.actuator.words.getValues(1, 2), [0, 0])

    def test_startup_requires_every_write_after_all_first_polls(self):
        for i in range(1, 6):
            self.io.context[i].getValues(4, 0, 1)
        latest = max(self.io.first_poll_at.values())
        self.actuator.store.setValues(5, 0, [False])
        self.assertIn("register 0", self.actuator.pending_writes(time.monotonic(), 2, latest))
        self.actuator.store.setValues(15, 0, [False] * 9)
        self.actuator.store.setValues(16, 0, [0, 0])
        self.assertEqual(self.actuator.pending_writes(time.monotonic(), 2, latest), [])
        complete(wait_for_plc(self.io, self.actuator))
        self.assertIsNone(self.actuator.snapshot().voted_temperature_c)
        self.assertTrue(self.actuator.pending_writes(time.monotonic() + 3, 2, latest))

    def test_saved_remote_maps_match_st_locations(self):
        root = Path(__file__).resolve().parents[2] / "OpenPLC"
        st = (root / "pous/programs/main.st").read_text()
        points = []
        for file in (root / "devices/remote").glob("*.json"):
            config = json.loads(file.read_text())["modbusTcpConfig"]
            for group in config["ioGroups"]:
                self.assertEqual(group["length"], len(group["ioPoints"]))
                points.extend(p["iecLocation"] for p in group["ioPoints"])
        self.assertEqual(len(points), 16)
        self.assertEqual(len(points), len(set(points)))
        for location in points:
            self.assertIn("AT " + location + " :", st)


if __name__ == "__main__":
    unittest.main()
