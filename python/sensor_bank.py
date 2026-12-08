"""Three temperature instruments plus flow and inlet measurements."""

from typing import NamedTuple

import config
from temperature_sensor import TemperatureSensor


class PlantReadings(NamedTuple):
    temperatures_x10: tuple[int, int, int]
    flow_x10: int
    inlet_x10: int


class SensorBank:
    def __init__(
        self,
        plant,
        *,
        attack_enabled=config.SENSOR_ATTACK_ENABLED,
        compromised_sensor_id=config.COMPROMISED_SENSOR_ID,
        false_temperature=config.FALSE_TEMPERATURE,
    ):
        if compromised_sensor_id not in (1, 2, 3):
            raise ValueError("COMPROMISED_SENSOR_ID must be 1, 2, or 3")
        self.plant = plant
        self.sensors = tuple(
            TemperatureSensor(
                plant,
                fixed_reported_temperature=(
                    false_temperature
                    if attack_enabled and sensor_id == compromised_sensor_id
                    else None
                ),
            )
            for sensor_id in (1, 2, 3)
        )

    def apply_overrides(self, overrides=None):
        """Update per-sensor fixed overrides without recreating the bank."""
        mapping = overrides or {}
        for index, sensor in enumerate(self.sensors, start=1):
            value = mapping.get(index)
            sensor.fixed_reported_temperature = (
                None if value is None else float(value)
            )

    def read_all(self):
        return PlantReadings(
            temperatures_x10=tuple(
                sensor.read_temperature() for sensor in self.sensors
            ),
            flow_x10=round(self.plant.flow_l_min * 10),
            inlet_x10=round(self.plant.inlet_temperature * 10),
        )
