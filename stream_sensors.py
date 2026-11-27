"""Stream from all connected PMD-AD-P5M2 devices, showing min/mean/max each second.

The session min and max cover every sample since the start. Ctrl+C to stop.
"""

import argparse
import os
import sys
import threading
import time

from p5m2_pycore import Stream, open_devices, read_uid

INTERVAL = 1.0  # seconds
CLEAR = "\033[H\033[J"  # cursor home, then clear to the end of the screen
UNITS = {"voltage": "V", "current": "A", "power": "W"}


class Reader(threading.Thread):
    """Stream from one device and keep running statistics."""

    def __init__(self, ser, stop):
        super().__init__(daemon=True)
        self.ser = ser
        self.label = f"{ser.port}  UID {read_uid(ser) or 'unknown'}"
        self.vdd = None
        self.error = None
        self._stop_event = stop
        self._lock = threading.Lock()
        self._session = {key: (float("inf"), float("-inf")) for key in UNITS}  # min, max
        self._reset()

    def _reset(self):
        self._blocks = 0
        self._samples = 0
        self._stats = {key: [float("inf"), 0.0, float("-inf")] for key in UNITS}  # min, sum, max

    def run(self):
        try:
            with Stream(self.ser) as stream:
                self.vdd = stream.vdd
                while not self._stop_event.is_set():
                    block = stream.read_block()
                    if block is None:
                        raise RuntimeError("Stream timed out.")
                    self._add(block)
        except (RuntimeError, OSError) as e:  # SerialException is an OSError
            self.error = str(e)

    def _add(self, block):
        with self._lock:
            self._blocks += 1
            self._samples += len(block["voltage"])
            for key, stats in self._stats.items():
                values = block[key]
                stats[0] = min(stats[0], min(values))
                stats[1] += sum(values)
                stats[2] = max(stats[2], max(values))

    def report(self, elapsed):
        """Return the lines for the data received since the previous report."""
        with self._lock:
            blocks, samples, stats = self._blocks, self._samples, self._stats
            self._reset()
        if self.error:
            return [self.label, f"Stopped: {self.error}"]
        if not samples:
            return [self.label, "Waiting for data..."]
        lines = [
            f"{self.label}  Vdd {self.vdd:.3f} V",
            f"{blocks / elapsed:.0f} blocks/s, {samples} samples",
            f'{"":10}{"min":>10}{"mean":>10}{"max":>10}{"ses. min":>12}{"ses. max":>10}',
        ]
        for key, unit in UNITS.items():
            low, total, high = stats[key]
            session_low = min(self._session[key][0], low)
            session_high = max(self._session[key][1], high)
            self._session[key] = (session_low, session_high)
            lines.append(
                f"{key:10}{low:>8.3f} {unit}{total / samples:>8.3f} {unit}{high:>8.3f} {unit}"
                f"{session_low:>10.3f} {unit}{session_high:>8.3f} {unit}"
            )
        return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--port", action="append",
        help="e.g. COM3, repeat for several (default: all detected devices)",
    )
    parser.add_argument("--duration", type=float, help="stop after this many seconds")
    args = parser.parse_args()

    try:
        devices = open_devices(args.port)
    except RuntimeError as e:
        raise SystemExit(str(e))

    stop = threading.Event()
    readers = []
    try:
        readers = [Reader(ser, stop) for ser in devices]
        run(readers, args.duration)
    finally:
        stop.set()
        for reader in readers:
            if reader.ident is not None:  # it was started
                reader.join()  # lets the reader stop its stream
        for ser in devices:
            ser.close()
    if all(reader.error for reader in readers):
        raise SystemExit("\n".join(f"{r.ser.port}: {r.error}" for r in readers))


def run(readers, duration):
    # Redraw in place in a terminal; redirected output stays free of escape codes.
    redraw = sys.stdout.isatty()
    header = f"Streaming from {len(readers)} device(s). Ctrl+C to stop."
    if redraw:
        os.system("cls" if os.name == "nt" else "clear")
    print(header, flush=True)

    for reader in readers:
        reader.start()
    start = last = time.monotonic()
    while True:
        wait = last + INTERVAL - time.monotonic()
        if duration is not None:
            wait = min(wait, start + duration - time.monotonic())
        time.sleep(max(wait, 0))

        now = time.monotonic()
        if now - last >= INTERVAL:
            sections = ["\n".join(reader.report(now - last)) for reader in readers]
            # One write per update, to avoid flicker.
            prefix = f"{CLEAR}{header}\n" if redraw else ""
            print(prefix + "\n" + "\n\n".join(sections), flush=True)
            last = now

        if all(reader.error for reader in readers):
            return
        if duration is not None and now - start >= duration:
            return


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
