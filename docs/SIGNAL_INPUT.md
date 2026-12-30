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
| `contec` | Yes | Vendor `caio.py` on Windows or Linux. Requires CONTEC API-AIO(WDM) or API-AIO(LNX) at runtime | No |
| `interface` | No | Interface Corporation [GPC-3100 for Windows][interface-windows] or [GPG-3100 for Linux][interface-linux] | No |
| `picoscope` | No | `picosdk` | No |
| `mcc` | No | `mcculw` on Windows or `uldaq` on Linux | No |
| `labjack` | No | `labjack-ljm` | No |
| `scpi` | No | `PyVISA` | No |

The catalogue checks package discovery without opening a device. Driver installation, device access and compatible hardware are checked when the named source is opened. `pyserial` uses the BSD 3-Clause License and `sounddevice` uses the MIT License, as recorded in the [dependency inventory](licenses/DEPENDENCY_INVENTORY.md). The `nidaqmx` Python package and the NI-DAQmx driver are separate distributions with separate license terms. Consult the upstream terms for the versions in use. [pySerial API](https://pyserial.readthedocs.io/en/latest/pyserial_api.html), [sounddevice streams](https://python-sounddevice.readthedocs.io/en/latest/api/streams.html), [NI-DAQmx Python and driver installation](https://nidaqmx-python.readthedocs.io/en/latest/), [PicoSDK wrappers](https://github.com/picotech/picosdk-python-wrappers), [MCC Windows](https://github.com/mccdaq/mcculw), [MCC Linux](https://github.com/mccdaq/uldaq), [LabJack LJM Python](https://support.labjack.com/docs/python-for-ljm-windows-mac-linux), [PyVISA](https://pyvisa.readthedocs.io/en/latest/).

- `simulated` generates closed-form voltage and current waves. Set `samples` for a finite recording. Set `drop_at`, `drop_count`, `overrange_at`, `disconnect_at`, or `stall_at` to inject faults by sample index. `realtime=True` paces delivery.
- `replay` takes `path`. CSV requires `rate_hz` and `channels`, with a header `sample,<channel names>` followed by the same numbered rows as serial input. WAV takes its rate and channel count from the file. Integer PCM keeps counts in `raw` and scales them to full scale (`FS`) in `values`. IEEE floating-point WAV keeps the original full-scale values, including readings outside the nominal range. Both formats accept `realtime=True` and a caller-supplied `start_time` in seconds for the recording origin.
- `serial` takes `port`, `baudrate`, `rate_hz` and `channels`. Send ASCII `sample,value,...` rows ending in LF or CRLF, with one finite decimal per channel and strictly increasing sample indices counted from zero. Gaps split blocks. An unfinished row at a timeout is discarded through its next LF. Malformed rows are reported in `detail`, valid rows are retained, and sequence gaps count missing samples once. Serial block times use receipt times and nominal sequence spacing. Each estimated time is at or before its row's receipt. USB buffering and sender jitter leave the absolute sampling uncertainty unknown and estimates across blocks can overlap.
- `modbus` takes `address` (zero-based), `rate_hz`, `channels` in contiguous register order and `host` for TCP or a serial `port` and `baudrate` for RTU. Select `kind="input"` or `"holding"`, `unit`, and `signed=True` for signed register words. Every poll is a one-sample block. The rate is the requested polling rate. Device register refresh and host latency can differ from it. RTU drains the line before the first request and after a failed exchange. Set `request_timeout` to cover the maximum slave and bridge response latency. The drain also allows a maximum-length RTU frame and the required inter-frame silence. A later reply with the same unit, function and width is indistinguishable on the wire. The first RTU reading carries a diagnostic and `lost_samples: null`.
- `sound` requires an explicit `device` name or index, `rate_hz` and `channel_count`. Values are normalized full scale. A voltage reading requires a measured calibration. Sound inputs may be AC-coupled and unsuitable for DC measurements.
- `ni-daqmx` takes `physical_channels` such as `["Dev1/ai0"]`, `rate_hz`, and matching `channels` with raw units `V` or `A`. It configures an analog-input task with those channels, ranges and rate. Check the terminal wiring and current-input mode against the device manual.
- `contec` takes the registered `device` name, `rate_hz`, `channels` in physical order from `ai0`, and `input_method` (`single-ended`, the default, or `differential`). Acquisition requires `allow_reconfigure: true`. See the board checklist below.

`raw`, `values` and `overrange` have shape `(samples, channels)`. `SignalChannel` stores raw and converted units and ranges. The shunt uses `I = V/R` and the clamp uses `I = V/(V/A)`. The current loop uses `y = y4 + (I − 4 mA) × (y20 − y4) / (20 mA − 4 mA)`. Values outside its current span are extrapolated and marked. For digitizer backends, a sample at a range endpoint is marked as possible clipping. For CSV, serial and Modbus, a sample strictly outside the declared range is marked. Within-range sensor or ADC faults require independent checks.

Each block identifies its source, rate, first-sample time in seconds and clock source. Replay times are relative to the recording origin unless supplied. Audio, serial, NI and CONTEC timestamps are host monotonic estimates. Modbus timestamps are host receipt times. Cross-device clock synchronization requires an independent reference.

`lost_samples` records source gaps or missed polls. `None` marks an unknown count. `dropped_samples` counts additional samples evicted from the ring since the last delivered block. After `close()` finishes, Python's `source.cancelled_samples` counts acquired samples discarded because the source closed, including unread ring entries and any complete rows that the serial worker had already received. The ring keeps the newest `ring_blocks` up to its fixed sample-memory ceiling. Unpaced replay and simulation run on demand, so a slow consumer can keep every available sample. End of input returns `None`. An explicit device failure can return a terminal empty block with `detail`, and `disconnected` is set when the backend detects loss of the device. Acquisition is exposed through Python and CLI, with no hardware-source tool registered in MCP. Any future AI opening tool requires a user-configured allowlist of specific sources.

## Arduino serial quickstart

Install pySerial in the Fullseye environment. Upload this sketch to a classic Arduino Uno using the Arduino IDE. For a simple check, connect A0 to GND. The sketch sends raw ADC counts. Use a measured reference and separate calibration if you need volts. Close the IDE's Serial Monitor after uploading.

```cpp
unsigned long nextSample;
unsigned long sample = 0;

void setup() {
    Serial.begin(9600);
    nextSample = millis();
}

void loop() {
    unsigned long now = millis();
    if ((long)(now - nextSample) < 0) {
        return;
    }
    unsigned long missed = (now - nextSample) / 100;
    sample += missed;
    nextSample += (missed + 1) * 100;
    Serial.print(sample++);
    Serial.print(',');
    Serial.println(analogRead(A0));
}
```

Save this as `arduino.json` and set `port` to the board's port as shown in the IDE. The sketch takes a nominal reading every 100 ms.

```json
{
  "port": "COM3",
  "baudrate": 9600,
  "rate_hz": 10,
  "block_samples": 2,
  "channels": [{"name": "a0", "raw_unit": "count", "raw_range": [0, 1023]}]
}
```

Run `python -m fullseye.signal_input_cli read serial --config arduino.json --timeout 4`. Expect a JSON block with the received ADC counts under `raw` and `values`. The offline example sender returned `[[512.0], [513.0]]`. A grounded input should read near the low end of the ADC range. If the board was already streaming before capture, `lost_samples` includes skipped sequence numbers from startup.

Both serial text and RTU request inactive DTR and RTS before opening. The OS driver or USB bridge can briefly assert the lines during open, and some Arduino boards reset or re-enumerate when the port opens. Software cannot suppress an opening pulse generated by the driver or bridge. Allow for the boot delay or use the board's documented auto-reset control when a reset would disrupt the acquisition.

## CONTEC board checklist

1. Install CONTEC's driver and development environment for your board under the vendor terms supplied with that release. Use API-AIO(WDM) on Windows or API-AIO(LNX) on Linux. Put the directory of the installed `caio.py` on `PYTHONPATH`. Find the registered board name in Windows Device Manager, the vendor setting tool, or Linux `config`. Save this as `board.json` with the registered name, then run `python -m fullseye.signal_input_cli channels contec --config board.json` to ask the board for its active input method and per-channel range settings. The output lists the configured range and CAIO range code for each channel. For all ranges supported by the board and its jumper settings, consult its manual. [CONTEC Windows Python module][contec-windows] · [CONTEC Linux Python setup][contec-linux]

   ```json
   {"device": "AIO000"}
   ```

2. Find the analog input pins and the allowed input and common-mode limits in the manual for the exact model. With the signal disconnected, match the board's switches or jumpers to voltage input and choose the correct single-ended or differential wiring. For single-ended input, use the specified analog input and analog common. For differential input, use the manual's positive and negative input pair and follow its reference wiring for a floating source. **Never connect mains directly. Use an isolated sensor rated for the measurement.**
3. Start with an isolated battery on a voltage input. Measure its voltage with a meter first. Choose a supported voltage range that contains the measured value with headroom and includes both signs if you plan to reverse the battery. Connect the positive lead to the positive signal terminal and the negative lead to the return specified by the manual. Compare the reading and sign with the meter. Use the board's current-input wiring and an appropriate current source when validating current mode. [CAIO range table and per-board jumper settings][contec-range]
4. Save the example below as `battery.json`, using the method and range reported for your board as the starting point. Close other applications using the board before opting in. `allow_reconfigure: true` authorizes changes to the analog input settings and clears the previous FIFO and status. Fullseye attempts to restore the settings it could read. Previous FIFO data, status and settings without a supported getter cannot be restored. Run `python -m fullseye.signal_input_cli read contec --config battery.json`. The list position selects the physical channel, starting at `ai0`. All requested inputs share one raw range and unit. The offline example board reported `[-10, 10]` V for `ai0` and returned `[[1.5]]` under `raw` and `values`. Compare your board's reading with the meter.
5. Send the Fullseye revision, OS, board model, driver version, registered name, wiring/pin list, switch or jumper settings, meter reading, JSON config and the CLI output or full error. For timing or overflow checks, include the requested rate, reported `rate_hz`, `lost_samples`, `dropped_samples` and `detail`.

```json
{
  "device": "AIO000",
  "rate_hz": 100,
  "allow_reconfigure": true,
  "input_method": "single-ended",
  "channels": [{"name": "battery", "raw_unit": "V", "raw_range": [-10, 10]}]
}
```

The adapter uses an internal clock, software start and device FIFO with command stop. It returns the rate derived from the driver's sampling-period readback. Each first-sample time is estimated from the host clock at start and the number of scans read. Blocks can contain fewer scans than `block_samples`, including when the driver returns a reduced count. On FIFO overflow the adapter delivers the available valid scans, followed by a diagnostic with `lost_samples: null`. Other driver status faults terminate with a diagnostic. `overrange` evaluates the nominal analog range independently. An unsupported range reports the board's current per-channel ranges. [Windows FIFO example][contec-fifo-win] · [Linux FIFO example][contec-fifo-lnx] · [CAIO status flags][contec-status] · [CAIO error codes][contec-errors]

[contec-windows]: https://help.contec.com/pc-helper/api-tool-wdm/en/mergedProjects/CAIO/tutorial/common/note/Note_Python.htm
[contec-linux]: https://help.contec.com/pc-helper/api-tool-lnx/en/mergedProjects/CAIO/Tutorial/Creating_Project/create_application.htm
[contec-range]: https://help.contec.com/pc-helper/api-tool-wdm/en/mergedProjects/CAIO/reference/function_reference/analog_input/range/AioSetAiRangeAll.htm
[contec-fifo-win]: https://help.contec.com/pc-helper/api-tool-wdm/en/mergedProjects/CAIO/sample_program/VC/Ai/AiSamplingInfiniteDev.htm
[contec-fifo-lnx]: https://help.contec.com/pc-helper/api-tool-lnx/en/mergedProjects/CAIO/Sample_Program/cpp_cui/ai/ai_sampling_infinite_dev.htm
[contec-status]: https://help.contec.com/pc-helper/api-tool-wdm/en/mergedProjects/CAIO/reference/function_reference/analog_input/status/AioGetAiStatus.htm
[contec-errors]: https://help.contec.com/pc-helper/api-tool-wdm/en/mergedProjects/CAIO/reference/Error_code_details.htm
[interface-windows]: https://www.interface.co.jp/pub/prdc/soft/GPC-3100.htm
[interface-linux]: https://www5.interface.co.jp/pub/prdc/soft/GPG-3100.htm
