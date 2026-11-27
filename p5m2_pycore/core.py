"""
Serial I/O and sensor translation for the ElmorLabs PMD-AD-P5M2.

Wire format taken from the el-p5m2-fw sources (pmd_cmd.c, pmd-ad.h).
"""

import time
import warnings
from ctypes import LittleEndianStructure, c_uint8, c_uint16, sizeof
from enum import IntEnum
from typing import Dict, List, Optional

import serial
import serial.tools.list_ports

VENDOR_ID = 0xEE
PRODUCT_ID = 0x16

# STM32 virtual COM port. PMD2/PMD2X use the same VID:PID, so open_device()
# also checks the vendor data.
_USB_VID = 0x0483
_USB_PID = 0x5740

_UID_LENGTH = 12

# Plausible range for the reported Vdd. Working units read 2.2 V and 3.3 V, a
# stuck one 19.4 V.
_VDD_MIN_MV = 1600
_VDD_MAX_MV = 3600


class CMD(IntEnum):
    READ_VENDOR_DATA = 0x01
    READ_UID = 0x02
    READ_SENSOR_VALUES = 0x04
    WRITE_CONT_TX = 0x05
    CONFIG_ADC = 0x06


class VendorDataStruct(LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("VendorId", c_uint8),
        ("ProductId", c_uint8),
        ("FwVersion", c_uint8),
    ]


class SensorStruct(LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("Vdd", c_uint16),      # mV
        ("Tchip", c_uint16),    # not set by firmware
        ("Vref", c_uint16),     # not set by firmware
        ("Voltage", c_uint16),  # mV
        ("Current", c_uint16),  # mA
        ("Power", c_uint16),    # 10 mW
    ]


def get_ports() -> List[str]:
    """Return candidate COM ports without opening them."""
    return [
        p.device
        for p in serial.tools.list_ports.comports()
        if p.vid == _USB_VID and p.pid == _USB_PID
    ]


def _query(ser: serial.Serial, cmd: CMD, size: int) -> Optional[bytes]:
    ser.reset_input_buffer()
    ser.write(bytes([cmd]))
    time.sleep(0.005)
    buffer = ser.read(size)
    return buffer if len(buffer) == size else None


def read_vendor_data(ser: serial.Serial) -> Optional[Dict[str, int]]:
    """Return vendor data, or None if the read failed or it is not a PMD-AD-P5M2."""
    buffer = _query(ser, CMD.READ_VENDOR_DATA, sizeof(VendorDataStruct))
    if buffer is None:
        return None
    data = VendorDataStruct.from_buffer_copy(buffer)
    if (data.VendorId, data.ProductId) != (VENDOR_ID, PRODUCT_ID):
        return None
    return {"VendorId": data.VendorId, "ProductId": data.ProductId, "FwVersion": data.FwVersion}


def open_device(port: Optional[str] = None) -> serial.Serial:
    """Open the given port, or the first port that identifies as a PMD-AD-P5M2."""
    errors = []
    for candidate in [port] if port else get_ports():
        try:
            ser = serial.Serial(candidate, 115200, timeout=1, write_timeout=1)
        except serial.SerialException as e:
            errors.append(str(e))
            continue
        try:
            time.sleep(0.1)  # let the unsolicited welcome string arrive before flushing
            if read_vendor_data(ser) is not None:
                return ser
            errors.append(f"{candidate}: not a PMD-AD-P5M2")
        except serial.SerialException as e:
            errors.append(f"{candidate}: {e}")
        ser.close()
    raise RuntimeError("No PMD-AD-P5M2 available. " + "; ".join(errors))


def open_devices(ports: Optional[List[str]] = None) -> List[serial.Serial]:
    """Open the given ports, or every port that identifies as a PMD-AD-P5M2.

    A port that was asked for and cannot be opened is an error. During
    auto-detection it is skipped with a warning. Close the returned ports when
    done.
    """
    candidates = ports or sorted(get_ports(), key=lambda p: (len(p), p))  # COM4 before COM10
    devices = []
    errors = []
    for candidate in dict.fromkeys(candidates):  # drop duplicates, keep the order
        try:
            devices.append(open_device(candidate))
        except RuntimeError as e:
            errors.append(str(e))
    if errors and (ports or not devices):
        for ser in devices:
            ser.close()
        raise RuntimeError("\n".join(errors))
    if not devices:
        raise RuntimeError("No PMD-AD-P5M2 found.")
    for error in errors:
        warnings.warn(error)
    return devices


def read_uid(ser: serial.Serial) -> Optional[str]:
    """Return the microcontroller's unique ID as hex, or None on timeout."""
    buffer = _query(ser, CMD.READ_UID, _UID_LENGTH)
    return None if buffer is None else buffer.hex()


def read_sensors(ser: serial.Serial) -> Optional[SensorStruct]:
    buffer = _query(ser, CMD.READ_SENSOR_VALUES, sizeof(SensorStruct))
    return None if buffer is None else SensorStruct.from_buffer_copy(buffer)


def translate_sensors(sensors: SensorStruct) -> Dict[str, float]:
    """Convert raw values to volts, amps and watts."""
    return {
        "vdd": sensors.Vdd / 1000,
        "voltage": sensors.Voltage / 1000,
        "current": sensors.Current / 1000,
        "power": sensors.Power / 100,
    }


def is_plausible(sensors: SensorStruct) -> bool:
    """False if Vdd shows the readings cannot be trusted."""
    return _VDD_MIN_MV <= sensors.Vdd <= _VDD_MAX_MV


def restart_adc(ser: serial.Serial) -> None:
    """Restart the ADC with the firmware's startup settings (not saved to flash).

    Channels 0-2, 640.5 cycle sample time, 127 samples, 12 bit.
    """
    ser.write(bytes([CMD.CONFIG_ADC, 0x07, 0x07, 127, 0]))
    ser.flush()
    time.sleep(0.5)
