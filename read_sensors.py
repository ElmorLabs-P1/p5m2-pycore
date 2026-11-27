"""Print averaged PMD-AD-P5M2 readings, refreshing in place. Ctrl+C to stop."""

import argparse
import statistics
import time

from p5m2_pycore import (
    is_plausible,
    open_device,
    read_sensors,
    restart_adc,
    translate_sensors,
)

NUM_SAMPLES = 20


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="e.g. COM3 (default: auto-detect)")
    parser.add_argument("--once", action="store_true", help="print one reading and exit")
    parser.add_argument("--restart-adc", action="store_true", help="restart the ADC before reading")
    args = parser.parse_args()

    try:
        ser = open_device(args.port)
    except RuntimeError as e:
        raise SystemExit(str(e))

    with ser:
        if args.restart_adc:
            restart_adc(ser)
        print(f"Reading from {ser.port}")
        print(f'{"Voltage":>10}{"Current":>10}{"Power":>10}{"Vdd":>10}')
        while True:
            samples = []
            for _ in range(NUM_SAMPLES):
                sensors = read_sensors(ser)
                if sensors is None:
                    raise SystemExit("\nSensor read timed out.")
                samples.append(sensors)

            values = [translate_sensors(s) for s in samples]
            avg = {key: statistics.mean(v[key] for v in values) for key in values[0]}
            warning = "" if all(map(is_plausible, samples)) else "  BAD Vdd, try --restart-adc"
            line = (
                f'{avg["voltage"]:>8.3f} V{avg["current"]:>8.3f} A'
                f'{avg["power"]:>8.2f} W{avg["vdd"]:>8.3f} V{warning}'
            )
            if args.once:
                print(line)
                return
            print(f"\r{line:<80}", end="", flush=True)
            time.sleep(0.1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
