"""Manual connectivity check for the integrated OpenPLC register map."""

import time

import config
from plc_module import PLCModule
from sensor_bank import PlantReadings


def main():
    plc = PLCModule()
    try:
        plc.connect()
        plc.write_sensors(
            PlantReadings(
                temperatures_x10=(850, 850, 850),
                flow_x10=0,
                inlet_x10=250,
            )
        )
        time.sleep(config.PLC_SCAN_WAIT_S)
        outputs = plc.read_outputs()

        print("Temperatures sent: 85.0 C, 85.0 C, 85.0 C")
        print("Voted temperature:", outputs.voted_temperature_c)
        print("Pump speed:", outputs.speed_pct)
        print("Cooling ON:", outputs.cooling_on)
        print("High Temp Alarm:", outputs.high_alarm)
    finally:
        plc.close()


if __name__ == "__main__":
    main()
