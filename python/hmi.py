"""Read-only display of sensor readings and PLC commands."""

import tkinter as tk
from datetime import datetime

from device_monitor import DeviceMonitor


class HMI:
    def __init__(self):
        self.monitor = DeviceMonitor()

        self.window = tk.Tk()
        self.window.title("Reactor - Operator Panel")
        self.window.geometry("700x610")

        tk.Label(
            self.window,
            text="REACTOR - OPERATOR PANEL",
            font=("Arial", 18, "bold"),
        ).pack(pady=15)

        self.status = tk.Label(
            self.window,
            text="CONNECTING",
            wraplength=650,
        )
        self.status.pack()

        tk.Label(
            self.window,
            text="Python sensor readings / PLC-written command mirror",
        ).pack(pady=5)

        field_names = [
            "Sensors",
            "Voted temperature",
            "Sensor status",
            "Flow",
            "Inlet",
            "Pump command",
            "Cooling / valve",
            "High-temperature alarm",
            "Low-flow alarm",
            "Sensor fault",
            "Last read",
        ]

        self.values = {}

        for name in field_names:
            row = tk.Frame(self.window)
            row.pack(fill="x", padx=20, pady=7)

            tk.Label(
                row,
                text=name,
                width=24,
                anchor="w",
            ).pack(side="left")

            value_label = tk.Label(row, text="--", anchor="w")
            value_label.pack(side="left")

            self.values[name] = value_label

        tk.Label(
            self.window,
            text=(
                "Read success does not prove PLC liveness; "
                "values may be retained."
            ),
            wraplength=650,
        ).pack(pady=12)

    def poll(self):
        try:
            state = self.monitor.read_state()
            commands = state.commands

            # Format the three temperature readings.
            sensor_temperatures = []

            for temperature in state.temperatures_c:
                sensor_temperatures.append(f"{temperature:.1f} C")

            # Display voting results only when a valid vote exists.
            if commands["vote_valid"]:
                voted_temperature = (
                    f"{commands['voted_temperature_c']:.1f} C"
                )

                sensor_statuses = []

                for rejected in commands["rejected_sensors"]:
                    if rejected:
                        sensor_statuses.append("REJECTED")
                    else:
                        sensor_statuses.append("ACCEPTED")

                sensor_status = " / ".join(sensor_statuses)

                if commands["high_alarm"]:
                    high_temperature_alarm = "ON"
                else:
                    high_temperature_alarm = "OFF"
            else:
                voted_temperature = "UNAVAILABLE"
                sensor_status = "NO CONSENSUS / NOT READY"
                high_temperature_alarm = "ASSESSMENT UNAVAILABLE"

            # Format equipment commands and alarms.
            cooling_status = "ON" if commands["cooling_on"] else "OFF"
            valve_status = "OPEN" if commands["valve_open"] else "CLOSED"
            low_flow_alarm = "ON" if commands["low_flow_alarm"] else "OFF"
            sensor_fault = "ON" if commands["sensor_fault"] else "OFF"

            display_values = {
                "Sensors": " / ".join(sensor_temperatures),
                "Voted temperature": voted_temperature,
                "Sensor status": sensor_status,
                "Flow": f"{state.flow_l_min:.1f} L/min",
                "Inlet": f"{state.inlet_temperature_c:.1f} C",
                "Pump command": f"{commands['speed_pct']}%",
                "Cooling / valve": f"{cooling_status} / {valve_status}",
                "High-temperature alarm": high_temperature_alarm,
                "Low-flow alarm": low_flow_alarm,
                "Sensor fault": sensor_fault,
                "Last read": datetime.now().strftime("%H:%M:%S"),
            }

            for name, text in display_values.items():
                self.values[name].config(text=text, fg="black")

            self.status.config(
                text="DEVICE READ SUCCESSFUL",
                fg="green",
            )

        except Exception as error:
            self.monitor.close()

            self.status.config(
                text=f"READ FAILED - VALUES STALE: {error}",
                fg="red",
            )

            for label in self.values.values():
                label.config(fg="gray")

        # Read again after one second.
        self.window.after(1000, self.poll)

    def run(self):
        self.window.after(0, self.poll)

        try:
            self.window.mainloop()
        finally:
            self.monitor.close()


if __name__ == "__main__":
    HMI().run()