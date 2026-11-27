"""
Continuous streaming from the PMD-AD-P5M2.

The device sends blocks of raw 12 bit ADC samples: 127 sets of (current,
voltage, VREFINT), followed by a 4 byte tag. Conversion follows sensor.c and
sensor_calc.h in el-p5m2-fw, without the user calibration. Assumes the ADC
settings the firmware starts with (see restart_adc).
"""

import struct
import time
from typing import Dict, List, Optional

import serial

from .core import CMD, is_plausible, read_sensors

SAMPLES_PER_BLOCK = 127

_TAG = bytes([0x70, 0x71, 0x72, 0x73])
_CHANNELS = 3  # current, voltage, VREFINT
_BLOCK = struct.Struct(f"<{SAMPLES_PER_BLOCK * _CHANNELS}H")
_ADC_MAX = 4095


class Stream:
    """Stream sample blocks. Use as a context manager so streaming is stopped.

    Do not call read_sensors() on the same port while streaming.

    The raw samples need the supply voltage (Vdd) to be converted. It is polled
    once before streaming starts and held constant.
    """

    def __init__(self, ser: serial.Serial):
        self._ser = ser
        self._buffer = bytearray()
        self._skip_block = True
        self.vdd = 0.0  # volts, set on start

    def __enter__(self) -> "Stream":
        sensors = read_sensors(self._ser)
        if sensors is None:
            raise RuntimeError("Sensor read timed out.")
        if not is_plausible(sensors):
            raise RuntimeError(f"Bad Vdd ({sensors.Vdd} mV), restart the ADC first.")
        self.vdd = sensors.Vdd / 1000

        self._buffer.clear()
        self._skip_block = True
        self._ser.reset_input_buffer()
        self._ser.write(bytes([CMD.WRITE_CONT_TX, 1]))
        return self

    def __exit__(self, *exc) -> None:
        self._ser.write(bytes([CMD.WRITE_CONT_TX, 0]))
        self._ser.flush()
        time.sleep(0.1)  # let data already on its way arrive before discarding it
        self._ser.reset_input_buffer()

    def read_block(self) -> Optional[Dict[str, List[float]]]:
        """Return the next block as lists of volts, amps and watts.

        Returns None if no data arrived within the port timeout. Incomplete
        blocks are dropped. The device does not number its blocks, so data lost
        between blocks cannot be detected.
        """
        while True:
            end = self._buffer.find(_TAG)
            if end < 0:
                data = self._ser.read(max(self._ser.in_waiting, 1))
                if not data:
                    return None
                self._buffer += data
                continue

            payload = bytes(self._buffer[:end])
            del self._buffer[: end + len(_TAG)]

            # The first block holds stale data from the device's transmit buffer.
            if self._skip_block:
                self._skip_block = False
                continue
            if len(payload) != _BLOCK.size:
                continue
            raw = _BLOCK.unpack(payload)
            if max(raw) > _ADC_MAX:
                continue
            return self._convert(raw)

    def _convert(self, raw) -> Dict[str, List[float]]:
        volts_per_count = self.vdd / _ADC_MAX
        current = [x * volts_per_count * 4 for x in raw[0::_CHANNELS]]  # 4 A per volt
        voltage = [x * volts_per_count * 2 for x in raw[1::_CHANNELS]]  # 2:1 divider
        power = [v * i for v, i in zip(voltage, current)]
        return {"voltage": voltage, "current": current, "power": power}
