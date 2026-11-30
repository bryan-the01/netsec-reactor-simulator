"""Operator panel for three sensor readings and coolant-loop outputs."""

import tkinter as tk
from datetime import datetime

from plc_module import PLCModule


class HMI:
    def __init__(self):
        self.window = tk.Tk()
        self.window.title("Reactor — Operator Panel")
        self.window.geometry("650x640")
        self.plc = PLCModule()

        self.connection_text = tk.StringVar(value="NOT CONNECTED")
        self.temperature_text = tk.StringVar(value="--.- C")
        self.vote_text = tk.StringVar(value="Voting: UNKNOWN")
        self.flow_text = tk.StringVar(value="Coolant flow: --.- L/min")
        self.inlet_text = tk.StringVar(value="Inlet temperature: --.- C")
        self.pump_text = tk.StringVar(value="Pump speed: --%")
        self.cooling_text = tk.StringVar(value="Cooling command: UNKNOWN")
        self.valve_text = tk.StringVar(value="Cooling valve: UNKNOWN")
        self.alarm_text = tk.StringVar(value="High-temp alarm: UNKNOWN")
        self.low_flow_text = tk.StringVar(value="Low-flow alarm: UNKNOWN")
        self.fault_text = tk.StringVar(value="Sensor fault: UNKNOWN")
        self.last_update_text = tk.StringVar(value="Last successful PLC read: --")

        tk.Label(
            self.window,
            text="REACTOR — OPERATOR PANEL",
            font=("Arial", 17, "bold"),
        ).pack(pady=12)
        self.connection_label = tk.Label(
            self.window,
            textvariable=self.connection_text,
            fg="gray",
        )
        self.connection_label.pack()

        tk.Label(
            self.window,
            text="PLC VOTED TEMPERATURE",
            font=("Arial", 11),
        ).pack(pady=(12, 0))
        self.temperature_label = tk.Label(
            self.window,
            textvariable=self.temperature_text,
            font=("Arial", 30, "bold"),
        )
        self.temperature_label.pack()
        self.vote_label = tk.Label(self.window, textvariable=self.vote_text)
        self.vote_label.pack()

        sensors = tk.LabelFrame(
            self.window,
            text="Temperature sensor readings",
            padx=12,
            pady=8,
        )
        sensors.pack(fill="x", padx=18, pady=12)
        self.sensor_values = []
        self.sensor_statuses = []
        self.sensor_status_labels = []
        for index in range(3):
            value = tk.StringVar(value="--.- C")
            state = tk.StringVar(value="UNKNOWN")
            tk.Label(sensors, text=f"Sensor {index + 1}").grid(
                row=index, column=0, padx=10, pady=4, sticky="w"
            )
            tk.Label(
                sensors,
                textvariable=value,
                font=("Arial", 12, "bold"),
            ).grid(row=index, column=1, padx=12, sticky="w")
            state_label = tk.Label(sensors, textvariable=state)
            state_label.grid(row=index, column=2, padx=10, sticky="w")
            self.sensor_values.append(value)
            self.sensor_statuses.append(state)
            self.sensor_status_labels.append(state_label)

        process = tk.LabelFrame(
            self.window,
            text="Coolant loop",
            padx=12,
            pady=8,
        )
        process.pack(fill="x", padx=18, pady=(0, 12))
        for row, variable in enumerate(
            (self.flow_text, self.inlet_text, self.pump_text)
        ):
            tk.Label(process, textvariable=variable).grid(
                row=row, column=0, padx=10, pady=3, sticky="w"
            )

        for variable in (
            self.cooling_text,
            self.valve_text,
            self.alarm_text,
            self.low_flow_text,
            self.fault_text,
            self.last_update_text,
        ):
            tk.Label(self.window, textvariable=variable).pack(pady=2)

    def update_values(self, state):
        outputs = state.outputs
        self.connection_text.set("PLC READ SUCCESSFUL")
        self.connection_label.config(fg="green")
        self.flow_text.set(f"Coolant flow: {state.flow_l_min:.1f} L/min")
        self.inlet_text.set(
            f"Inlet temperature: {state.inlet_temperature_c:.1f} C"
        )
        self.pump_text.set(f"Pump speed: {outputs.speed_pct}%")
        self.cooling_text.set(
            f"Cooling command: {'ON' if outputs.cooling_on else 'OFF'}"
        )
        self.valve_text.set(
            f"Cooling valve: {'Open' if outputs.valve_open else 'Closed'}"
        )
        self.alarm_text.set(
            "High-temp alarm: "
            + ("ON" if outputs.high_alarm else "OFF")
            if outputs.vote_valid
            else "High-temp assessment: UNAVAILABLE"
        )
        self.low_flow_text.set(
            f"Low-flow alarm: {'ON' if outputs.low_flow_alarm else 'OFF'}"
        )
        self.fault_text.set(
            "Sensor fault: "
            + (
                "ON"
                if (
                    not outputs.vote_valid
                    or outputs.rejected_sensor_1
                    or outputs.rejected_sensor_2
                    or outputs.rejected_sensor_3
                )
                else "OFF"
            )
        )

        if outputs.vote_valid:
            self.temperature_text.set(
                f"{outputs.voted_temperature_c:.1f} C"
            )
            self.temperature_label.config(fg="black")
            self.vote_text.set("Voting: AGREEMENT FOUND")
            self.vote_label.config(fg="green")
        else:
            self.temperature_text.set("UNAVAILABLE")
            self.temperature_label.config(fg="red")
            self.vote_text.set("Voting: NO CONSENSUS — COOLING FALLBACK")
            self.vote_label.config(fg="red")

        rejected = (
            outputs.rejected_sensor_1,
            outputs.rejected_sensor_2,
            outputs.rejected_sensor_3,
        )
        for index, value in enumerate(state.sensor_temperatures_c):
            self.sensor_values[index].set(f"{value:.1f} C")
            if not outputs.vote_valid:
                status, color = "NO CONSENSUS", "red"
            elif rejected[index]:
                status, color = "REJECTED", "red"
            else:
                status, color = "WITHIN TOLERANCE", "green"
            self.sensor_statuses[index].set(status)
            self.sensor_status_labels[index].config(fg=color)

        self.last_update_text.set(
            "Last successful PLC read: "
            + datetime.now().strftime("%H:%M:%S")
        )

    def mark_stale(self):
        self.connection_text.set("PLC READ FAILED — DISPLAYED VALUES STALE")
        self.connection_label.config(fg="red")
        for status, label in zip(
            self.sensor_statuses,
            self.sensor_status_labels,
        ):
            status.set("STALE")
            label.config(fg="gray")

    def poll_plc(self):
        try:
            self.plc.connect()
            self.update_values(self.plc.read_state())
        except Exception as error:
            print(f"HMI update failed: {error}")
            self.plc.close()
            self.mark_stale()
        self.window.after(1000, self.poll_plc)

    def run(self):
        self.window.after(0, self.poll_plc)
        try:
            self.window.mainloop()
        finally:
            self.plc.close()


if __name__ == "__main__":
    HMI().run()

