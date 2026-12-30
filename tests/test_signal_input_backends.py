"""Read-only drivers driven by fakes. / 模擬 SDK で読み取り専用ドライバーを検証する。"""
import json
from pathlib import Path
import re
import sys
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest

import fullseye_comm as comm
from fullseye import signal_input as si
from fullseye.signal_input_cli import main


def _text_port(monkeypatch, parts):
    parts = iter(parts)

    class Port:
        def __init__(self, *, port, baudrate, timeout):
            assert port is None

        def open(self):
            assert self.dtr is self.rts is False

        def read_until(self, *, expected, size):
            part = next(parts, None)
            if part is None:
                raise OSError("fake unplug")
            return part() if callable(part) else part

        def close(self):
            pass

    monkeypatch.setitem(sys.modules, "serial", SimpleNamespace(Serial=Port))


def _text_source(**options):
    return si.open_source("serial", port="fake", baudrate=9600, rate_hz=10,
                          channels=[si.SignalChannel("ai", "V", (-5, 5))], **options)


def test_review_serial_cut_never_creates_a_sample(monkeypatch):
    _text_port(monkeypatch, [b"0,1", b"", b"9\n", b"2,3\n"])
    with _text_source() as source:
        blocks = list(source.stream(timeout=1))
    assert [block.raw.tolist() for block in blocks if len(block.raw)] == [[[3]]]
    assert sum(block.lost_samples for block in blocks if block.lost_samples is not None) == 2


def test_review_serial_buffered_gap_stays_at_or_before_arrival(monkeypatch):
    from fullseye import _signal_sources

    monkeypatch.setattr(_signal_sources, "monotonic", lambda: 1000.0)
    _text_port(monkeypatch, [b"0,1\n", b"3,-3\n"])
    with _text_source() as source:
        first, second, _ = list(source.stream(timeout=1))
    assert first.start_time <= 1000 and second.start_time <= 1000
    assert second.start_time - first.start_time == pytest.approx(0.3)
    assert second.raw.tolist() == [[-3]] and second.lost_samples == 2


def test_review_serial_bad_row_keeps_valid_rows_and_counts_once(monkeypatch):
    _text_port(monkeypatch, [b"0,1\n", b"1,2,3\n", b"2,-3\n"])
    with _text_source() as source:
        first, second, _ = list(source.stream(timeout=1))
    assert first.raw.tolist() == [[1]] and "malformed" in first.detail
    assert second.raw.tolist() == [[-3]] and second.lost_samples == 1


def test_review_serial_cancellation_counts_the_pending_sample(monkeypatch):
    waiting, release = Event(), Event()

    def blocked():
        waiting.set()
        assert release.wait(2)
        return b"1,2\n"

    _text_port(monkeypatch, [b"0,1\n", blocked])
    source = _text_source()
    try:
        assert waiting.wait(1)
        with pytest.raises(TimeoutError, match="closing"):
            source.close(timeout=0.01)
    finally:
        release.set()
        source.close()
    assert source.cancelled_samples == 2


def test_review_rtu_late_reply_after_reopen(monkeypatch):
    now = 1000.0

    def advance(seconds):
        nonlocal now
        now += seconds

    monkeypatch.setattr(comm, "monotonic", lambda: now)
    monkeypatch.setattr(comm, "sleep", advance)

    class Line(comm.ModbusRtuLoopback):
        late_at = None
        late = b""

        def write(self, data):
            if int.from_bytes(data[2:4], "big") == 8:
                super().write(data)
                self.late, self._out = self._out, b""
                self.late_at = now + 0.03
                return len(data)
            return super().write(data)

        def read(self, n):
            if self.late and (self._out or now >= self.late_at):
                self._out = self.late + self._out
                self.late = b""
            return super().read(n)

    line = Line(unit=1, registers={8: 32768, 9: 32767})
    options = dict(rate_hz=1, transport=line, request_timeout=0.02, signed=True,
                   channels=[si.SignalChannel("ai", "count", (-32768, 32767))])
    with si.open_source("modbus", address=8, **options) as source:
        assert source.read().detail == "Modbus request timed out"
    with si.open_source("modbus", address=9, **options) as source:
        block = source.read()
    assert block.raw.tolist() == [[32767]]
    assert "indistinguishable" in block.detail


def test_review_rtu_requests_inactive_control_lines(monkeypatch):
    opened = []

    class Port(comm.ModbusRtuLoopback):
        rts = dtr = True

        def __init__(self, *, port, baudrate, timeout):
            super().__init__(unit=1, registers={8: 7})
            self.port = port
            self.timeout = timeout
            if port is not None:
                self.open()

        def open(self):
            opened.append((self.port, self.rts, self.dtr))

    monkeypatch.setitem(sys.modules, "serial", SimpleNamespace(Serial=Port))
    with si.open_source("modbus", address=8, rate_hz=1, port="fake", request_timeout=0.01,
                        channels=[si.SignalChannel("ai", "count", (0, 65535))]) as source:
        assert source.read().raw.tolist() == [[7]]
    assert opened == [("fake", False, False)]


def test_review_arduino_guide_runs_with_fake(monkeypatch, tmp_path, capsys):
    guide = (Path(__file__).resolve().parents[1] / "docs/SIGNAL_INPUT.md").read_text(encoding="utf-8")
    section = guide.split("## Arduino serial quickstart")[1].split("\n## ")[0]
    sketch = re.search(r"```cpp\n(.*?)\n```", section, re.S)[1]
    assert all(token in sketch for token in ("Serial.begin(", "analogRead(A0)", "Serial.println("))
    config = tmp_path / "arduino.json"
    config_text = re.search(r"```json\n(.*?)\n```", section, re.S)[1]
    config.write_text(config_text, encoding="utf-8")
    assert f"Serial.begin({json.loads(config_text)['baudrate']})" in sketch
    assert "python -m fullseye.signal_input_cli read serial --config arduino.json --timeout 4" in section
    _text_port(monkeypatch, [b"0,512\r\n", b"1,513\r\n", b""])
    assert main(["read", "serial", "--config", str(config), "--timeout", "4"]) == 0
    assert json.loads(capsys.readouterr().out)["raw"] == [[512], [513]]


def test_pyserial_partial_line_gap_and_unplug(monkeypatch):
    from fullseye import _signal_sources

    monkeypatch.setattr(_signal_sources, "monotonic", lambda: 1000.0)
    events = []

    class Port:
        def __init__(self, *, port, baudrate, timeout):
            assert (port, baudrate) == (None, 9600) and timeout > 0
            self.parts = iter([(b"0,-", b"1.5\r", b"\n"), (b"2,+2.0e0\n",)])

        def open(self):
            events.append((self.port, self.rts, self.dtr))

        def read_until(self, *, expected, size):
            assert expected == b"\n" and 0 < size <= 8193
            part = next(self.parts, None)
            if part is None:
                raise OSError("fake unplug")
            return b"".join(part)

        def close(self):
            events.append("closed")

    monkeypatch.setitem(sys.modules, "serial", SimpleNamespace(Serial=Port))
    channels = [si.SignalChannel("ai", "V", (-1, 2))]
    with si.open_source("serial", port="fake", baudrate=9600, rate_hz=50, channels=channels) as source:
        first, second, end = list(source.stream(timeout=2))
    assert first.values.tolist() == [[-1.5]] and first.overrange.tolist() == [[True]]
    assert second.values.tolist() == [[2]] and second.lost_samples == 1
    assert second.start_time - first.start_time == pytest.approx(0.04, abs=1e-6)
    assert end.disconnected and end.detail == "Serial input unavailable"
    assert events == [("fake", False, False), "closed"]


def test_modbus_rtu_reuses_read_registers_with_a_loopback_transport():
    requests = []

    class Loop(comm.ModbusRtuLoopback):
        def write(self, data):
            requests.append(data[:6].hex())
            return super().write(data)

    transport = Loop(unit=7, registers={100: 65534, 101: 12})
    channels = [si.SignalChannel("voltage", "count", (-32768, 32767), si.SignalScale("count", "V", 0.5)),
                si.SignalChannel("current", "count", (-32768, 32767), si.SignalScale("count", "A", 0.25))]
    with si.open_source("modbus", address=100, channels=channels, kind="holding", unit=7,
                        transport=transport, rate_hz=1, signed=True) as source:
        block = source.read()
    assert block.raw.tolist() == [[-2, 12]] and block.values.tolist() == [[-1, 3]]
    assert requests == ["070300640002"]
    assert block.clock_source == "host_monotonic_receipt"


def test_modbus_tcp_opens_only_requested_client_and_rejects_bad_reply(monkeypatch):
    calls = []

    def open_channel(protocol, **options):
        calls.append((protocol, options))
        return SimpleNamespace(read=lambda *args: [1, 2], close=lambda: calls.append("closed"))

    monkeypatch.setattr(comm, "open_channel", open_channel)
    channels = [si.SignalChannel("ai", "count", (0, 65535))]
    with si.open_source("modbus", address=100, channels=channels, host="fake", rate_hz=10) as source:
        with pytest.raises(si.SignalInputError, match="wrong register count"):
            source.read()
    assert calls == [("modbus-tcp", dict(host="fake", port=502, unit=1, timeout=0.25)), "closed"]


def test_modbus_rtu_silence_has_no_values_and_unknown_loss():
    transport = comm.ModbusRtuLoopback(unit=1, registers={100: 10})
    channels = [si.SignalChannel("ai", "count", (0, 65535))]
    with si.open_source("modbus", address=100, channels=channels, unit=2,
                        transport=transport, rate_hz=1) as source:
        end = source.read()
        assert source.read() is None
    assert end.detail == "Modbus request timed out" and end.lost_samples is None
    assert end.values.shape == (0, 1) and not end.disconnected


def test_optional_adapters_name_missing_packages(monkeypatch):
    def missing(name):
        raise ModuleNotFoundError(name)

    monkeypatch.setattr(si, "import_module", missing)
    channels = [si.SignalChannel("voltage", "V", (-2, 2))]
    with pytest.raises(si.SignalInputError, match="pyserial"):
        si.open_source("serial", port="fake", baudrate=9600, rate_hz=50, channels=channels)
    with pytest.raises(si.SignalInputError, match="sounddevice.*PortAudio"):
        si.open_source("sound", device="fake", rate_hz=8000, channel_count=1)
    with pytest.raises(si.SignalInputError, match="nidaqmx.*NI-DAQmx driver"):
        si.open_source("ni-daqmx", physical_channels=["Dev1/ai0"], rate_hz=50, channels=channels)


def test_ni_reports_the_separate_driver_when_only_python_is_installed(monkeypatch):
    class DaqNotFoundError(Exception):
        pass

    def task():
        raise DaqNotFoundError()

    monkeypatch.setitem(sys.modules, "nidaqmx", SimpleNamespace(Task=task))
    monkeypatch.setitem(sys.modules, "nidaqmx.constants", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "nidaqmx.errors", SimpleNamespace(DaqError=RuntimeError,
                                                                     DaqNotFoundError=DaqNotFoundError))
    monkeypatch.setitem(sys.modules, "nidaqmx.stream_readers", SimpleNamespace())
    channels = [si.SignalChannel("ai", "V", (-1, 1))]
    with pytest.raises(si.SignalInputError, match="nidaqmx.*NI-DAQmx driver"):
        si.open_source("ni-daqmx", physical_channels=["Dev1/ai0"], rate_hz=50, channels=channels)


def test_sounddevice_reads_input_only_and_marks_unknown_overflow(monkeypatch):
    closed = []

    class InputStream:
        active = True
        read_available = 2
        samplerate = 8001

        def __init__(self, **options):
            assert options == dict(device="testing only", samplerate=8000, channels=2, dtype="float32")

        def start(self):
            pass

        def read(self, frames):
            assert frames == 2
            self.active = False
            return np.array([[-1, 0.5], [0.25, 1]], dtype=np.float32), True

        def close(self):
            closed.append(True)

    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(InputStream=InputStream,
                                                                  PortAudioError=RuntimeError))
    with si.open_source("sound", device="testing only", rate_hz=8000, channel_count=2) as source:
        block, end = list(source.stream(timeout=2))
    assert block.lost_samples is None and block.rate_hz == 8001 and block.channels[0].unit == "FS"
    assert block.raw.tolist() == [[-1, 0.5], [0.25, 1]]
    assert block.overrange.tolist() == [[True, False], [False, True]]
    assert end.disconnected and closed == [True]


@pytest.mark.parametrize("partial", [None, "short", "timeout"])
def test_ni_reads_voltage_and_current_using_the_hardware_reported_rate(monkeypatch, partial):
    from enum import Enum

    events = []
    constants = SimpleNamespace(VoltageUnits=Enum("VoltageUnits", "VOLTS"),
                                CurrentUnits=Enum("CurrentUnits", "AMPS"),
                                AcquisitionType=Enum("AcquisitionType", "CONTINUOUS"))

    class DaqError(Exception):
        error_code = -200279

    class DaqReadError(DaqError):
        error_code = -200284
        samps_per_chan_read = 1

    def add_chan(kind, physical, **options):
        events.append((kind, physical, options))
        return SimpleNamespace(ai_min=options["min_val"], ai_max=options["max_val"])

    class Task:
        ai_channels = SimpleNamespace(add_ai_voltage_chan=lambda *a, **k: add_chan("V", *a, **k),
                                      add_ai_current_chan=lambda *a, **k: add_chan("A", *a, **k))
        timing = SimpleNamespace(cfg_samp_clk_timing=lambda *a, **k: events.append((a, k)),
                                 samp_clk_rate=501)
        in_stream = SimpleNamespace(avail_samp_per_chan=2)

        def start(self):
            events.append("start")

        def close(self):
            events.append("close")

    class Reader:
        def __init__(self, stream):
            assert stream is Task.in_stream
            self.done = False

        def read_many_sample(self, data, *, number_of_samples_per_channel, timeout):
            assert data.shape == (2, 2) and number_of_samples_per_channel == 2 and timeout > 0
            if self.done:
                raise DaqError()
            self.done = True
            if partial:
                data[:, 0] = [-3, 0.005]
                if partial == "timeout":
                    raise DaqReadError()
                return 1
            data[:] = [[-3, 2], [0.005, -0.02]]
            return 2

    monkeypatch.setitem(sys.modules, "nidaqmx", SimpleNamespace(Task=Task))
    monkeypatch.setitem(sys.modules, "nidaqmx.constants", constants)
    monkeypatch.setitem(sys.modules, "nidaqmx.errors", SimpleNamespace(DaqError=DaqError, DaqReadError=DaqReadError))
    monkeypatch.setitem(sys.modules, "nidaqmx.stream_readers", SimpleNamespace(AnalogMultiChannelReader=Reader))
    channels = [si.SignalChannel("voltage", "V", (-2, 2)), si.SignalChannel("current", "A", (-0.1, 0.1))]
    with si.open_source("ni-daqmx", physical_channels=["Dev1/ai0", "Dev1/ai1"], rate_hz=500,
                        channels=channels, block_samples=2) as source:
        block, end = list(source.stream(timeout=2))
    expected = [[-3, 0.005]] if partial else [[-3, 0.005], [2, -0.02]]
    assert block.rate_hz == 501 and block.values.tolist() == expected
    assert block.overrange.tolist() == [[True, False]] * len(expected)
    assert end.lost_samples is None and end.detail == {
        None: "NI-DAQmx input buffer overrun", "short": "NI-DAQmx returned a partial read",
        "timeout": "NI-DAQmx read timed out",
    }[partial]
    assert events == [("V", "Dev1/ai0", dict(min_val=-2, max_val=2, units=constants.VoltageUnits.VOLTS)),
                      ("A", "Dev1/ai1", dict(min_val=-0.1, max_val=0.1, units=constants.CurrentUnits.AMPS)),
                      ((500,), dict(sample_mode=constants.AcquisitionType.CONTINUOUS, samps_per_chan=2)),
                      "start", "close"]


def test_stuck_vendor_call_is_bounded_for_reader_and_close(monkeypatch):
    from fullseye import _signal_sources

    release, reading, closed = Event(), Event(), Event()

    def stuck(stop):
        reading.set()
        release.wait(5)
        return None

    fake = SimpleNamespace(channels=(si.SignalChannel("ai", "V", (-1, 1)),), rate=1,
                           clock="fake", live=True, read=stuck, close=closed.set)
    monkeypatch.setattr(_signal_sources, "simulated", lambda size: fake)
    source = si.open_source("simulated")
    try:
        assert reading.wait(1)
        with pytest.raises(TimeoutError, match="reading"):
            source.read(timeout=0.02)
        with pytest.raises(TimeoutError, match="closing"):
            source.close(timeout=0.02)
    finally:
        release.set()
        source.close()
    assert closed.is_set()
