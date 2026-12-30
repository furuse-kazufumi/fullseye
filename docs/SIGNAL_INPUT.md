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

Serial, Modbus, NI-DAQmx, sound and CONTEC have been exercised with fakes and are **not yet tried on real hardware** (実機では未確認). Their catalogue cards include current limits.

- `simulated` generates closed-form voltage and current waves. Set `samples` for a finite recording. Set `drop_at`, `drop_count`, `overrange_at`, `disconnect_at`, or `stall_at` to inject faults by sample index. `realtime=True` paces delivery.
- `replay` takes `path`. CSV requires `rate_hz` and `channels`, with a header `sample,<channel names>` followed by the same numbered rows as serial input. WAV takes its rate and channel count from the file. Integer PCM keeps counts in `raw` and scales them to full scale (`FS`) in `values`. IEEE floating-point WAV keeps the original full-scale values, including readings outside the nominal range. Both formats accept `realtime=True` and a caller-supplied `start_time` in seconds for the recording origin.
- `serial` takes `port`, `baudrate`, `rate_hz` and `channels`. Send ASCII `sample,value,...` rows ending in LF or CRLF, with one finite decimal per channel and strictly increasing sample indices. The receiver synchronizes at the first LF. Send a leading LF when you control when transmission starts. It assembles rows across reads and discards overlong or interrupted rows through the next LF. The first complete row establishes the sequence origin, and later gaps split blocks and count missing samples once. Wrong column counts and unreadable bytes appear in `detail` or the read timeout message. If bytes arrive without a complete row, the read timeout names a baud rate mismatch as a probable cause. A lower sequence number is skipped. If the next number continues that lower count and is still below the expected index, capture ends with a possible board-reset diagnostic. Reopen the source to resume capture. The receiver briefly looks ahead after a forward jump to catch a single disturbed index. Text rows have no checksum, so byte corruption that leaves a valid number can go undetected.
- `modbus` takes `address` (zero-based), `rate_hz`, `channels` in contiguous register order and `host` for TCP or a serial `port` and `baudrate` for RTU. Select `kind="input"` or `"holding"`, `unit`, and `signed=True` for signed register words. Every poll is a one-sample block. The rate is the requested polling rate. Device register refresh and host latency can differ from it. RTU drains pending bytes before each request. The first read also waits out a response window for an earlier exchange. Set `request_timeout` to cover slave and bridge latency. RTU adds the request and reply wire times at the configured baud rate, plus frame silence. When using a slow device or increasing `request_timeout`, allow time for both the initial drain and the request in the read timeout. Every RTU reading flags that a late reply with the same unit, function and width is indistinguishable on the wire. The first reading and readings after pending bytes were discarded carry `lost_samples: null`.
- `sound` requires an explicit `device` name or index, `rate_hz` and `channel_count`. Values are normalized full scale. A voltage reading requires a measured calibration. Sound inputs may be AC-coupled and unsuitable for DC measurements.
- `ni-daqmx` takes `physical_channels` such as `["Dev1/ai0"]`, `rate_hz`, and matching `channels` with raw units `V` or `A`. It configures an analog-input task with those channels, ranges and rate. Check the terminal wiring and current-input mode against the device manual.
- `contec` takes the registered `device` name, `rate_hz`, `channels` in physical order from `ai0`, and `input_method` (`single-ended`, the default, or `differential`). Acquisition requires `allow_reconfigure: true`. See the board checklist below.

RTU frame settling can reduce the achieved rate at fast polling settings. The adapter reports skipped polls when their count is known. RTU changes the pySerial read timeout several times during a request, which can reconfigure the port. The effect on USB serial adapters still needs hardware testing.

`raw`, `values` and `overrange` have shape `(samples, channels)`. `SignalChannel` stores raw and converted units and ranges. The shunt uses `I = V/R` and the clamp uses `I = V/(V/A)`. The current loop uses `y = y4 + (I − 4 mA) × (y20 − y4) / (20 mA − 4 mA)`. Values outside its current span are extrapolated and marked. For digitizer backends, a sample at a range endpoint is marked as possible clipping. For CSV, serial and Modbus, a sample strictly outside the declared range is marked. Within-range sensor or ADC faults require independent checks.

Each block identifies its source, rate, first-sample time in seconds and clock source. Replay times are relative to the recording origin unless supplied. Audio, serial, NI and CONTEC times are monotonic host estimates bounded by receipt. `clock_error_s` is the signed difference between the last sample's uncorrected nominal-clock estimate and the host receipt. Positive values mean the nominal estimate ran ahead. Buffering and driver delays also affect this difference. When a receipt interval is too short for nominal spacing, `rate_hz` describes the compressed block timeline and `nominal_rate_hz` records the configured or reported rate. Add the sample offset divided by `rate_hz` to `start_time` for the estimated time within a block. Modbus timestamps are host receipt times. Absolute sampling time and cross-device synchronization require an independent reference.

`lost_samples` records source gaps or missed polls. `None` marks an unknown count. `dropped_samples` counts additional samples evicted from the ring since the last delivered block. After `close()` finishes, Python's `source.cancelled_samples` counts acquired samples discarded because the source closed, including unread ring entries and any complete rows that the serial worker had already received. The ring keeps the newest `ring_blocks` up to its fixed sample-memory ceiling. Unpaced replay and simulation run on demand, so a slow consumer can keep every available sample. End of input returns `None`. An explicit device failure can return a terminal empty block with `detail`, and `disconnected` is set when the backend detects loss of the device. Acquisition is exposed through Python and CLI, with no hardware-source tool registered in MCP. Any future AI opening tool requires a user-configured allowlist of specific sources.

For serial, sound, NI and CONTEC, `block_samples` is an upper limit. A block is delivered when full or about 0.2 seconds after its first row is available, whichever comes first. Gaps or faults can end a block earlier. Modbus delivers each poll immediately in its own block. For sound, NI and CONTEC, the default block capacity grows with the requested rate and the ring holds more blocks at higher rates. The default block capacity respects the ring's sample-memory ceiling. Set `block_samples` and `ring_blocks` explicitly if you need a different latency or consumer backlog allowance.

## Arduino serial quickstart

Install pySerial in the Fullseye environment. Upload this sketch to a classic Arduino Uno using the Arduino IDE. For a simple check, connect A0 to GND. The sketch sends raw ADC counts. Use a measured reference and separate calibration if you need volts. Close the IDE's Serial Monitor after uploading.

```cpp
unsigned long nextSample;
unsigned long sample = 0;

void setup() {
    Serial.begin(9600);
    Serial.println();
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
    int value = analogRead(A0);
    Serial.print(sample++);
    Serial.print(',');
    Serial.println(value);
}
```

Save this as `arduino.json` and set `port` to the board's port as shown in the IDE. The sketch takes a nominal reading every 100 ms.

```json
{
  "port": "COM3",
  "baudrate": 9600,
  "rate_hz": 10,
  "channels": [{"name": "a0", "raw_unit": "count", "raw_range": [0, 1023]}]
}
```

Run `python -m fullseye.signal_input_cli read serial --config arduino.json --timeout 4`. Expect a JSON block with the received ADC counts under `raw` and `values`. The offline example sender returned `[[512.0], [513.0], [514.0]]`. A grounded input should read near the low end of the ADC range. If the board is already streaming, capture starts with the first full row after synchronization. `lost_samples` counts gaps after that row.

Collect all sensor values before sending the row. A pause between fields can cause the receiver to discard the row. Serial bridges that pause mid-row can cause the same symptom.

Both serial text and RTU request inactive DTR and RTS before opening. The OS driver or USB bridge can briefly assert the lines during open, and some Arduino boards reset or re-enumerate when the port opens. Software cannot suppress an opening pulse generated by the driver or bridge. Allow for the boot delay or use the board's documented auto-reset control when a reset would disrupt the acquisition.

## CONTEC board checklist

1. Install CONTEC's driver and development environment for your board under the vendor terms supplied with that release. Use API-AIO(WDM) on Windows or API-AIO(LNX) on Linux. Put the directory of the installed `caio.py` on `PYTHONPATH`. Find the registered board name in Windows Device Manager, the vendor setting tool, or Linux `config`. Save this as `board.json` with the registered name, then run `python -m fullseye.signal_input_cli channels contec --config board.json`. The `devices` list gives the registered names and models. Input method, active channel count and ranges are unknown because they require a device handle. `AioInit` can reset settings and `AioExit` can stop acquisition. Consult the board manual for its channel names, supported ranges and jumper settings. [CONTEC Windows Python module][contec-windows] · [CONTEC Linux Python setup][contec-linux]

   ```json
   {"device": "AIO000"}
   ```

2. Find the analog input pins and the allowed input and common-mode limits in the manual for the exact model. With the signal disconnected, match the board's switches or jumpers to voltage input and choose the correct single-ended or differential wiring. For single-ended input, use the specified analog input and analog common. For differential input, use the manual's positive and negative input pair and follow its reference wiring for a floating source. **Never connect mains directly. Use an isolated sensor rated for the measurement.**
3. Start with an isolated battery on a voltage input. Measure its voltage with a meter first. Choose a supported voltage range that contains the measured value with headroom and includes both signs if you plan to reverse the battery. Connect the positive lead to the positive signal terminal and the negative lead to the return specified by the manual. Compare the reading and sign with the meter. Use the board's current-input wiring and an appropriate current source when validating current mode. [CAIO range table and per-board jumper settings][contec-range]
4. Close other applications using the board. Save the example below as `battery.json`, selecting the input method and range from the board manual. `allow_reconfigure: true` authorizes initialization, changes to the analog input settings, clearing the FIFO and status, and stopping input on close. Fullseye attempts to restore the settings it can read after initialization. Settings reset during initialization and prior FIFO data and status cannot be restored. If you add the same opt-in to `board.json`, the channel listing shows settings after initialization. Run `python -m fullseye.signal_input_cli read contec --config battery.json`. The list position selects the physical channel, starting at `ai0`. All requested inputs share one raw range and unit. The offline example board used `[-10, 10]` V for `ai0` and returned `[[1.5]]` under `raw` and `values`. Compare your board's reading with the meter.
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

The adapter uses an internal clock, software start and device FIFO with command stop. The nominal rate comes from the driver's sampling-period readback. Blocks can contain fewer scans than `block_samples`, including when the driver returns a reduced count. On FIFO overflow the adapter delivers the available valid scans, followed by a diagnostic with `lost_samples: null`. Other driver status faults terminate with a diagnostic. `overrange` evaluates the nominal analog range independently. An unsupported range reports the per-channel ranges read after initialization. [Windows FIFO example][contec-fifo-win] · [Linux FIFO example][contec-fifo-lnx] · [CAIO status flags][contec-status] · [CAIO error codes][contec-errors]

On boards where input takes time to stop, restoration can fail and `close()` can raise. A USB disconnect during capture can also make `close()` raise. Read loss diagnostics during capture, since unread loss reports are unavailable after closing the source.

[contec-windows]: https://help.contec.com/pc-helper/api-tool-wdm/en/mergedProjects/CAIO/tutorial/common/note/Note_Python.htm
[contec-linux]: https://help.contec.com/pc-helper/api-tool-lnx/en/mergedProjects/CAIO/Tutorial/Creating_Project/create_application.htm
[contec-range]: https://help.contec.com/pc-helper/api-tool-wdm/en/mergedProjects/CAIO/reference/function_reference/analog_input/range/AioSetAiRangeAll.htm
[contec-fifo-win]: https://help.contec.com/pc-helper/api-tool-wdm/en/mergedProjects/CAIO/sample_program/VC/Ai/AiSamplingInfiniteDev.htm
[contec-fifo-lnx]: https://help.contec.com/pc-helper/api-tool-lnx/en/mergedProjects/CAIO/Sample_Program/cpp_cui/ai/ai_sampling_infinite_dev.htm
[contec-status]: https://help.contec.com/pc-helper/api-tool-wdm/en/mergedProjects/CAIO/reference/function_reference/analog_input/status/AioGetAiStatus.htm
[contec-errors]: https://help.contec.com/pc-helper/api-tool-wdm/en/mergedProjects/CAIO/reference/Error_code_details.htm
[interface-windows]: https://www.interface.co.jp/pub/prdc/soft/GPC-3100.htm
[interface-linux]: https://www5.interface.co.jp/pub/prdc/soft/GPG-3100.htm
