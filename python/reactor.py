"""Energy balance for one well-mixed volume of liquid coolant."""

import config


class Reactor:
    def __init__(self, initial_temperature):
        self.temperature = initial_temperature
        self.inlet_temperature = config.INLET_TEMPERATURE_C
        self.flow_l_min = 0.0
        self.heat_removed_kw = 0.0

    def reset(self, initial_temperature=None):
        """Restore the plant to clean baseline temperature and zero flow."""
        self.temperature = (
            config.temperature
            if initial_temperature is None
            else initial_temperature
        )
        self.inlet_temperature = config.INLET_TEMPERATURE_C
        self.flow_l_min = 0.0
        self.heat_removed_kw = 0.0

    def update(
        self,
        cooling_active,
        delta_time,
        *,
        pump_speed_pct=100,
        valve_open=True,
        heat_input_kw=config.HEAT_INPUT_KW,
    ):
        """Advance flow and temperature by one interval."""
        if not 0 <= pump_speed_pct <= 100 or delta_time <= 0:
            raise ValueError(
                "Expected pump speed from 0-100% and a positive time step"
            )
        target_flow = config.FULL_FLOW_L_MIN * pump_speed_pct / 100.0
        if not cooling_active or not valve_open:
            target_flow = 0.0

        max_change = config.FLOW_RAMP_L_MIN_PER_S * delta_time
        flow_change = max(
            -max_change,
            min(max_change, target_flow - self.flow_l_min),
        )
        self.flow_l_min += flow_change

        mass_flow_kg_s = (
            self.flow_l_min * config.WATER_DENSITY_KG_PER_L / 60.0
        )
        temperature_difference = self.temperature - self.inlet_temperature
        self.heat_removed_kw = (
            mass_flow_kg_s
            * config.WATER_SPECIFIC_HEAT_KJ_PER_KG_K
            * temperature_difference
        )
        net_heat_kw = heat_input_kw - self.heat_removed_kw
        self.temperature += (
            net_heat_kw * delta_time / config.THERMAL_CAPACITY_KJ_PER_K
        )
