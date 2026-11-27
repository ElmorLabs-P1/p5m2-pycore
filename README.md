# p5m2-pycore

Python interface for the ElmorLabs PMD-AD-P5M2: read voltage, current and power over USB, either one reading at a time or as a continuous stream.

## Requirements

- Python 3.11 or newer
- pyserial 3.5 or newer
- Tested on Windows. The device shows up as an STM32 virtual COM port.

## Setup

```
git clone https://github.com/ElmorLabs-P1/p5m2-pycore.git
cd p5m2-pycore
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Close the monitor software before running anything, as only one program can hold the COM port.

## Scripts

Both scripts use every connected device. Use `--port COM3` to pick one, and repeat it to pick several. Devices are told apart by their unique ID (UID). Ctrl+C stops the scripts.

### Polled readings

```
.venv\Scripts\python read_sensors.py            # live, refreshed in place
.venv\Scripts\python read_sensors.py --once     # single reading
```

```
COM3  UID 27005900085032304b353620  Vdd 2.231 V
                mean       min       max
voltage      3.337 V   3.330 V   3.344 V
current      0.407 A   0.368 A   0.676 A
power        1.350 W   1.220 W   2.250 W
```

`mean` covers the latest 20 polls. `min` and `max` cover every poll since the script started; with `--once`, those 20 polls. `Vdd` is the supply voltage reported by the device's microcontroller. Devices are polled one after another. Polling can miss short peaks, so use streaming to catch them.

### Streaming

```
.venv\Scripts\python stream_sensors.py                 # refreshed each second
.venv\Scripts\python stream_sensors.py --duration 5    # stop after 5 s
```

```
Streaming from 1 device(s). Ctrl+C to stop.

COM3  UID 27005900085032304b353620  Vdd 2.231 V
322 blocks/s, 40894 samples
                 min      mean       max    ses. min  ses. max
voltage      3.320 V   3.336 V   3.346 V     3.314 V   3.349 V
current      0.333 A   0.426 A   0.767 A     0.331 A   1.188 A
power        1.115 W   1.420 W   2.553 W     1.107 W   3.948 W
```

`min`, `mean` and `max` cover the last second. `ses. min` and `ses. max` cover all samples shown since the start; restart the script to reset them.

With several devices, each gets its own table. They are read in parallel but are not synchronized in time. Two devices have been tested together.

## Library use

Run your code from the repository folder; there is no installable package yet.

### Polling

```python
from p5m2_pycore import open_device, read_sensors, translate_sensors

with open_device() as ser:
    sensors = read_sensors(ser)  # None on timeout
    if sensors is not None:
        print(translate_sensors(sensors))  # keys: vdd, voltage, current, power
```

### Several devices

```python
from p5m2_pycore import open_devices, read_sensors, read_uid, translate_sensors

devices = open_devices()  # or open_devices(["COM3", "COM4"])
try:
    for ser in devices:
        sensors = read_sensors(ser)  # None on timeout
        if sensors is not None:
            print(read_uid(ser), translate_sensors(sensors))
finally:
    for ser in devices:
        ser.close()
```

To stream from several devices at once, use one thread per device, as `stream_sensors.py` does.

### Streaming

```python
from p5m2_pycore import Stream, open_device

with open_device() as ser, Stream(ser) as stream:
    for _ in range(100):
        block = stream.read_block()  # None on timeout
        if block is not None:
            print(max(block["current"]))
```

A block is a dict with the keys `voltage`, `current` and `power`, each a list of 127 samples. Leaving the `with` block stops streaming.

### Functions

Values are in volts, amps and watts.

| Name | Description |
|---|---|
| `open_device(port=None)` | Open the given or first matching port. Raises `RuntimeError` if no device is available. |
| `open_devices(ports=None)` | Open the given ports, or all matching ones. During auto-detection, ports that cannot be opened are skipped with a warning. |
| `read_uid(ser)` | The microcontroller's unique ID as hex, or `None` on timeout. |
| `get_ports()` | List candidate ports without opening them. PMD2/PMD2X use the same USB IDs and are listed too. |
| `read_vendor_data(ser)` | Vendor ID, product ID and firmware version, or `None` if the device does not match. |
| `read_sensors(ser)` | One raw sensor reading, or `None` on timeout. |
| `translate_sensors(sensors)` | Convert a raw reading to a dict. |
| `is_plausible(sensors)` | `False` if Vdd shows the reading cannot be trusted. |
| `restart_adc(ser)` | Restart the ADC with the firmware's startup settings. |
| `Stream(ser)` | Context manager for streaming. `read_block()` returns the next block, `vdd` holds the supply voltage used. |

## Polling or streaming

| | Polling | Streaming |
|---|---|---|
| Samples | One per request | About 40,000 per second (about 320 blocks) |
| Conversion | By the device | By this library |
| User calibration | Applied | Not applied |

Use streaming to catch short current peaks. When streaming:

- Values differ from polled ones on a unit with non-zero calibration.
- Vdd is polled once at the start and used for all conversions.
- Blocks have no counter or timestamp, so lost data cannot be detected. Read continuously to keep up.
- Do not poll the same device while streaming.
- Conversion assumes the ADC settings the firmware starts with.

## Frozen readings

The device has been seen to return the same wrong values repeatedly, with an implausibly high Vdd (about 19 V). Restarting the ADC recovered it:

```
.venv\Scripts\python read_sensors.py --restart-adc --once
```

The cause is unknown. The restart is not saved to flash. The `BAD Vdd` warning only catches an out-of-range Vdd, not every kind of frozen reading.

## Limitations

- The calibration read and write commands are not implemented.
- Absolute accuracy has not been checked against a multimeter.

## License

MIT, see [LICENSE](LICENSE).
