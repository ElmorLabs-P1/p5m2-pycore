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

## Notes

- Each reading shown is the mean of 20 polls.
- A `BAD Vdd` warning only catches an out-of-range supply value, not every kind of frozen reading.
- Continuous streaming and calibration commands are not implemented.

## License

MIT, see [LICENSE](LICENSE).
