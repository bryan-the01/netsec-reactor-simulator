"""Read-only sensor and PLC-written command display; no control decisions."""
import tkinter as tk
from datetime import datetime
from device_monitor import DeviceMonitor


class HMI:
    def __init__(self):
        self.monitor = DeviceMonitor()
        self.window = tk.Tk()
        self.window.title("Reactor - Operator Panel")
        self.window.geometry("700x610")
        tk.Label(self.window, text="REACTOR - OPERATOR PANEL", font=("Arial", 18, "bold")).pack(pady=15)
        self.status = tk.Label(self.window, text="CONNECTING", wraplength=650)
        self.status.pack()
        tk.Label(self.window, text="Python sensor readings / PLC-written command mirror").pack(pady=5)
        self.values = {}
        for name in ("Sensors", "Voted temperature", "Sensor status", "Flow", "Inlet",
                     "Pump command", "Cooling / valve", "High-temperature alarm",
                     "Low-flow alarm", "Sensor fault", "Last read"):
            row = tk.Frame(self.window)
            row.pack(fill="x", padx=20, pady=7)
            tk.Label(row, text=name, width=24, anchor="w").pack(side="left")
            label = tk.Label(row, text="--", anchor="w")
            label.pack(side="left")
            self.values[name] = label
        tk.Label(self.window, text="Read success does not prove PLC liveness; values may be retained.",
                 wraplength=650).pack(pady=12)

    def poll(self):
        try:
            s = self.monitor.read_state()
            c = s.commands
            rows = {
                "Sensors": " / ".join(f"{t:.1f} C" for t in s.temperatures_c),
                "Voted temperature": f"{c['voted_temperature_c']:.1f} C" if c['vote_valid'] else "UNAVAILABLE",
                "Sensor status": " / ".join("REJECTED" if r else "ACCEPTED" for r in c['rejected_sensors'])
                                 if c['vote_valid'] else "NO CONSENSUS / NOT READY",
                "Flow": f"{s.flow_l_min:.1f} L/min",
                "Inlet": f"{s.inlet_temperature_c:.1f} C",
                "Pump command": f"{c['speed_pct']}%",
                "Cooling / valve": f"{'ON' if c['cooling_on'] else 'OFF'} / {'OPEN' if c['valve_open'] else 'CLOSED'}",
                "High-temperature alarm": ("ON" if c['high_alarm'] else "OFF") if c['vote_valid'] else "ASSESSMENT UNAVAILABLE",
                "Low-flow alarm": "ON" if c['low_flow_alarm'] else "OFF",
                "Sensor fault": "ON" if c['sensor_fault'] else "OFF",
                "Last read": datetime.now().strftime("%H:%M:%S"),
            }
            for name, text in rows.items():
                self.values[name].config(text=text, fg="black")
            self.status.config(text="DEVICE READ SUCCESSFUL", fg="green")
        except Exception as error:
            self.monitor.close()
            self.status.config(text=f"READ FAILED - VALUES STALE: {error}", fg="red")
            for label in self.values.values():
                label.config(fg="gray")
        self.window.after(1000, self.poll)

    def run(self):
        self.window.after(0, self.poll)
        try:
            self.window.mainloop()
        finally:
            self.monitor.close()


if __name__ == "__main__":
    HMI().run()
