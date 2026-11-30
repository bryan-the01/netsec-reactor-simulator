"""Read-only device check. Run main.py first; this does not control the PLC."""
from device_monitor import DeviceMonitor


if __name__ == "__main__":
    monitor = DeviceMonitor()
    try:
        print(monitor.read_state())
    finally:
        monitor.close()
