# p5m2-pycore

Read voltage, current and power from an ElmorLabs PMD-AD-P5M2 in Python.

## Setup (Windows, Python 3.11+)

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

## Run

Close the monitor software first, as only one program can hold the COM port.

```
.venv\Scripts\python read_sensors.py            # live readings
.venv\Scripts\python read_sensors.py --once     # single reading
```

Options: `--port COM3`, and `--restart-adc` to recover from frozen readings.

## Use as a library

```python
from p5m2_pycore import open_device, read_sensors, translate_sensors

with open_device() as ser:
    sensors = read_sensors(ser)
    if sensors is not None:
        print(translate_sensors(sensors))  # keys: vdd, voltage, current, power
```

## Streaming

Polling returns one sample per request. Streaming returns every sample the device sends, about 320 blocks of 127 samples per second (roughly 40,000 samples per second).

```
.venv\Scripts\python stream_sensors.py                 # min/mean/max, refreshed each second
.venv\Scripts\python stream_sensors.py --duration 5    # stop after 5 s
```

```python
from p5m2_pycore import Stream, open_device

with open_device() as ser, Stream(ser) as stream:
    block = stream.read_block()  # None on timeout
    if block is not None:
        print(max(block["current"]))  # keys: voltage, current, power
```

- Streamed values do not include the device's user calibration, so they differ from polled values on a unit with non-zero calibration.
- Vdd is polled once when streaming starts and used for all conversions.
- Blocks have no counter or timestamp, so lost data cannot be detected. Read continuously to keep up.
- Do not poll while streaming.

## Notes

- `read_sensors.py` shows the mean of 20 polls.
- A `BAD Vdd` warning only catches an out-of-range supply value, not every kind of frozen reading.
- The calibration commands are not implemented.

## License

MIT, see [LICENSE](LICENSE).
