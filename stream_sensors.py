"""Stream PMD-AD-P5M2 samples and show min/mean/max each second. Ctrl+C to stop."""

import argparse
import os
import statistics
import sys
import time

from p5m2_pycore import Stream, open_device

INTERVAL = 1.0  # seconds
CLEAR = "\033[H\033[J"  # cursor home, then clear to the end of the screen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="e.g. COM3 (default: auto-detect)")
    parser.add_argument("--duration", type=float, help="stop after this many seconds")
    args = parser.parse_args()

    try:
        with open_device(args.port) as ser, Stream(ser) as stream:
            header = f"Streaming from {ser.port}, Vdd {stream.vdd:.3f} V. Ctrl+C to stop."
            run(stream, header, args.duration)
    except RuntimeError as e:
        raise SystemExit(str(e))


def run(stream, header, duration):
    # Redraw in place in a terminal; redirected output stays free of escape codes.
    redraw = sys.stdout.isatty()
    if redraw:
        os.system("cls" if os.name == "nt" else "clear")
    print(header, flush=True)

    start = last = time.monotonic()
    values = {"voltage": [], "current": [], "power": []}
    blocks = 0
    while True:
        block = stream.read_block()
        if block is None:
            raise RuntimeError("Stream timed out.")
        blocks += 1
        for key in values:
            values[key] += block[key]

        now = time.monotonic()
        if now - last >= INTERVAL:
            lines = [
                f"{blocks / (now - last):.0f} blocks/s, {len(values['voltage'])} samples",
                f'{"":10}{"min":>10}{"mean":>10}{"max":>10}',
            ]
            for key, unit in (("voltage", "V"), ("current", "A"), ("power", "W")):
                v = values[key]
                lines.append(
                    f"{key:10}{min(v):>8.3f} {unit}"
                    f"{statistics.fmean(v):>8.3f} {unit}{max(v):>8.3f} {unit}"
                )
                v.clear()
            # One write per update, to avoid flicker.
            prefix = f"{CLEAR}{header}\n" if redraw else ""
            print(prefix + "\n".join(["", *lines]), flush=True)
            blocks = 0
            last = now

        if duration is not None and now - start >= duration:
            return


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
