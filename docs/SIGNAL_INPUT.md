# Read-only signal input

**Do not connect mains directly to a computer input. Use an isolated sensor designed and rated for the measurement.**

Open a source by name in `fullseye.signal_input`. Use `list_channels()`, `read(timeout=…)`, or `stream(timeout=…, read_timeout=…)` inside a `with` block. The timeouts are in seconds. The stream deadline covers time spent between reads. A stall before that deadline raises `TimeoutError` when the per-read limit expires. The source owns its device until `close()`. If a vendor call hangs, the caller's wait still ends. The worker releases the device when the call returns, and `close()` can report a teardown timeout.

```python
from fullseye.signal_input import SignalScale, open_source

with open_source("simulated", rate_hz=8, samples=8, block_samples=4,
                 voltage_scale=SignalScale.shunt(2), drop_at=4, overrange_at=6) as source:
    for block in source.stream(timeout=2):
        print(block.values, block.lost_samples, block.overrange)
```

[`examples/read_simulated_signal.py`](../examples/read_simulated_signal.py) checks the signed current, the missing sample and the out-of-range voltage. Run the CLI with `python -m fullseye.signal_input_cli catalog`, `channels simulated`, or `read simulated --timeout 1` in place of `catalog`. `read --duration` emits one JSON object per block. `channels` and `read` accept `--config PATH`, a UTF-8 JSON object containing the keyword options shown below. For channels, use objects with `name`, `raw_unit`, `raw_range` and optional `scale`. Scale objects accept `kind` (`linear`, `shunt`, `clamp`, or `current_loop`) and the arguments to the matching `SignalScale` constructor or method.

| Source | Implemented | Availability shown by `catalog` | Real hardware tested |
|---|---|---|---|
| `simulated` | Yes | Built in | No |
| `replay` | Yes | Built in | No |
| `serial` | Yes | `pyserial` (`serial`) | No |
| `modbus` | Yes | Built-in TCP client. A physical RTU port also needs `pyserial` | No |
| `sound` | Yes | `sounddevice` Python package. Requires PortAudio at runtime | No |
| `ni-daqmx` | Yes | `nidaqmx` Python package. Requires the separate NI-DAQmx driver at runtime | No |
| `picoscope` | No | `picosdk` | No |
| `mcc` | No | `mcculw` on Windows or `uldaq` on Linux | No |
| `labjack` | No | `labjack-ljm` | No |
| `scpi` | No | `PyVISA` | No |

The catalogue checks package discovery without opening a device. Driver installation, device access and compatible hardware are checked when the named source is opened. `pyserial` uses the BSD 3-Clause License and `sounddevice` uses the MIT License, as recorded in the [dependency inventory](licenses/DEPENDENCY_INVENTORY.md). The `nidaqmx` Python package and the NI-DAQmx driver are separate distributions with separate license terms. Consult the upstream terms for the versions in use. [pySerial API](https://pyserial.readthedocs.io/en/latest/pyserial_api.html), [sounddevice streams](https://python-sounddevice.readthedocs.io/en/latest/api/streams.html), [NI-DAQmx Python and driver installation](https://nidaqmx-python.readthedocs.io/en/latest/), [PicoSDK wrappers](https://github.com/picotech/picosdk-python-wrappers), [MCC Windows](https://github.com/mccdaq/mcculw), [MCC Linux](https://github.com/mccdaq/uldaq), [LabJack LJM Python](https://support.labjack.com/docs/python-for-ljm-windows-mac-linux), [PyVISA](https://pyvisa.readthedocs.io/en/latest/).

- `simulated` generates closed-form voltage and current waves. Set `samples` for a finite recording. Set `drop_at`, `drop_count`, `overrange_at`, `disconnect_at`, or `stall_at` to inject faults by sample index. `realtime=True` paces delivery.
- `replay` takes `path`. CSV requires `rate_hz` and `channels`, with a header `sample,<channel names>` followed by the same numbered rows as serial input. WAV takes its rate and channel count from the file. Integer PCM keeps counts in `raw` and scales them to full scale (`FS`) in `values`. IEEE floating-point WAV keeps the original full-scale values, including readings outside the nominal range. Both formats accept `realtime=True` and a caller-supplied `start_time` in seconds for the recording origin.
- `serial` takes `port`, `baudrate`, `rate_hz` and `channels`. Send ASCII `sample,value,...` rows ending in LF or CRLF, with one finite decimal per channel and strictly increasing sample indices counted from zero. Gaps split blocks. The port opens with DTR and RTS requested inactive. Some systems may pulse control lines on open.
- `modbus` takes `address` (zero-based), `rate_hz`, `channels` in contiguous register order and `host` for TCP or a serial `port` and `baudrate` for RTU. Select `kind="input"` or `"holding"`, `unit`, and `signed=True` for signed register words. Every poll is a one-sample block. The rate is the requested polling rate. Device register refresh and host latency can differ from it. For RTU, verify the line configuration and the device's behavior when the port opens.
- `sound` requires an explicit `device` name or index, `rate_hz` and `channel_count`. Values are normalized full scale. A voltage reading requires a measured calibration. Sound inputs may be AC-coupled and unsuitable for DC measurements.
- `ni-daqmx` takes `physical_channels` such as `["Dev1/ai0"]`, `rate_hz`, and matching `channels` with raw units `V` or `A`. It configures an analog-input task with those channels, ranges and rate. Check the terminal wiring and current-input mode against the device manual.

`raw`, `values` and `overrange` have shape `(samples, channels)`. `SignalChannel` stores raw and converted units and ranges. The shunt uses `I = V/R` and the clamp uses `I = V/(V/A)`. The current loop uses `y = y4 + (I − 4 mA) × (y20 − y4) / (20 mA − 4 mA)`. Values outside its current span are extrapolated and marked. For digitizer backends, a sample at a range endpoint is marked as possible clipping. For CSV, serial and Modbus, a sample strictly outside the declared range is marked. Within-range sensor or ADC faults require independent checks.

Each block identifies its source, rate, first-sample time in seconds and clock source. Replay times are relative to the recording origin unless supplied. Audio, serial and NI timestamps are host monotonic estimates. Modbus timestamps are host receipt times. Cross-device clock synchronization requires an independent reference.

`lost_samples` records source gaps or missed polls. `None` marks an unknown count. `dropped_samples` counts additional samples evicted from the ring since the last delivered block. The ring keeps the newest `ring_blocks` up to its fixed sample-memory ceiling. Unpaced replay and simulation run on demand, so a slow consumer can keep every available sample. End of input returns `None`. An explicit device failure can return a terminal empty block with `detail`, and `disconnected` is set when the backend detects loss of the device. Malformed data raises an error. Acquisition is exposed through Python and CLI, with no hardware-source tool registered in MCP. Any future AI opening tool requires a user-configured allowlist of specific sources.
