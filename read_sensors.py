"""Print averaged readings of all connected PMD-AD-P5M2 devices. Ctrl+C to stop."""

import argparse
import os
import statistics
import sys
import time

import serial

from p5m2_pycore import (
    is_plausible,
    open_devices,
    read_sensors,
    read_uid,
    restart_adc,
    translate_sensors,
)

NUM_SAMPLES = 20
CLEAR = "\033[H\033[J"  # cursor home, then clear to the end of the screen


def read_row(ser):
    """Return averaged values as a table row, or a description of the failure."""
    samples = []
    try:
        for _ in range(NUM_SAMPLES):
            sensors = read_sensors(ser)
            if sensors is None:
                return "  Sensor read timed out."
            samples.append(sensors)
    except serial.SerialException as e:
        return f"  Read failed: {e}"

    values = [translate_sensors(s) for s in samples]
    avg = {key: statistics.mean(v[key] for v in values) for key in values[0]}
    warning = "" if all(map(is_plausible, samples)) else "  BAD Vdd, try --restart-adc"
    return (
        f'{avg["voltage"]:>8.3f} V{avg["current"]:>8.3f} A'
        f'{avg["power"]:>8.2f} W{avg["vdd"]:>8.3f} V{warning}'
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--port", action="append",
        help="e.g. COM3, repeat for several (default: all detected devices)",
    )
    parser.add_argument("--once", action="store_true", help="print one reading and exit")
    parser.add_argument(
        "--restart-adc", action="store_true",
        help="restart the ADC of the selected devices before reading",
    )
    args = parser.parse_args()

    try:
        devices = open_devices(args.port)
    except RuntimeError as e:
        raise SystemExit(str(e))

    try:
        if args.restart_adc:
            for ser in devices:
                restart_adc(ser)
        names = [f"{ser.port:<7}{read_uid(ser) or 'unknown':<24}" for ser in devices]
        header = f'{"Port":<7}{"UID":<24}{"Voltage":>10}{"Current":>10}{"Power":>10}{"Vdd":>10}'

        # Redraw in place in a terminal; otherwise append one row per device.
        redraw = not args.once and sys.stdout.isatty()
        if redraw:
            os.system("cls" if os.name == "nt" else "clear")
        else:
            print(header)
        while True:
            rows = [name + read_row(ser) for name, ser in zip(names, devices)]
            if redraw:
                print(CLEAR + "\n".join([header, *rows]), flush=True)
            else:
                print("\n".join(rows), flush=True)
            if args.once:
                return
            time.sleep(0.1 if redraw else 1)
    finally:
        for ser in devices:
            ser.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
