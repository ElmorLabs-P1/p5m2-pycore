"""Print polled readings of all connected PMD-AD-P5M2 devices.

Shows the current mean, and the min and max since the start. Ctrl+C to stop.
"""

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
UNITS = {"voltage": "V", "current": "A", "power": "W"}
CLEAR = "\033[H\033[J"  # cursor home, then clear to the end of the screen


class Device:
    """Poll one device and keep the min and max of every poll since the start."""

    def __init__(self, ser):
        self.ser = ser
        self.label = f"{ser.port}  UID {read_uid(ser) or 'unknown'}"
        self._low = {}
        self._high = {}

    def report(self):
        """Take NUM_SAMPLES polls and return the lines to print."""
        samples = []
        try:
            for _ in range(NUM_SAMPLES):
                sensors = read_sensors(self.ser)
                if sensors is None:
                    return [self.label, "Sensor read timed out."]
                samples.append(sensors)
        except serial.SerialException as e:
            return [self.label, f"Read failed: {e}"]

        values = [translate_sensors(s) for s in samples]
        vdd = statistics.mean(v["vdd"] for v in values)
        warning = "" if all(map(is_plausible, samples)) else "  BAD Vdd, try --restart-adc"
        lines = [
            f"{self.label}  Vdd {vdd:.3f} V{warning}",
            f'{"":10}{"mean":>10}{"min":>10}{"max":>10}',
        ]
        for key, unit in UNITS.items():
            polls = [v[key] for v in values]
            low = self._low[key] = min(self._low.get(key, polls[0]), *polls)
            high = self._high[key] = max(self._high.get(key, polls[0]), *polls)
            lines.append(
                f"{key:10}{statistics.mean(polls):>8.3f} {unit}"
                f"{low:>8.3f} {unit}{high:>8.3f} {unit}"
            )
        return lines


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
        readers = [Device(ser) for ser in devices]
        header = f"Reading from {len(devices)} device(s). Ctrl+C to stop."

        # Redraw in place in a terminal; otherwise append each update.
        redraw = not args.once and sys.stdout.isatty()
        if redraw:
            os.system("cls" if os.name == "nt" else "clear")
        while True:
            text = "\n\n".join("\n".join(reader.report()) for reader in readers)
            # One write per update, to avoid flicker.
            prefix = f"{CLEAR}{header}\n\n" if redraw else ""
            print(prefix + text + ("" if redraw or args.once else "\n"), flush=True)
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
