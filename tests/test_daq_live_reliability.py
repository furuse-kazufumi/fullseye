"""Offline live-input regressions. / 模擬機器によるライブ入力の回帰試験。"""
from collections import deque
import json
import math
from pathlib import Path
from random import Random
import re
from threading import Event
from time import sleep
from types import SimpleNamespace

import numpy as np
import pytest

import fullseye_comm as comm
from fullseye import _signal_sources as sources, signal_input as si, signal_input_cli as cli
from fullseye.signal_input_cli import main


class ByteWire:
    """Timed USB chunks with the serial read contract. / 時刻付き USB 受信チャンク。"""

    def __init__(self, packets, *, unplug=True):
        self.packets = deque(packets)
        self.waiting = bytearray()
        self.now = 1000.0
        self.unplug = unplug

    def sdk(self, *, port, baudrate, timeout):
        assert port is None
        self.timeout = timeout
        return self

    def open(self):
        assert self.dtr is self.rts is False

    def close(self):
        pass

    def _fill(self):
        while self.packets and self.packets[0][0] <= self.now:
            self.waiting.extend(self.packets.popleft()[1])

    @property
    def in_waiting(self):
        self._fill()
        return len(self.waiting)

    def read(self, size):
        self._fill()
        if not self.waiting:
            if not self.packets and self.unplug:
                raise OSError("Fake cable removed")
            deadline = self.now + self.timeout
            self.now = min(deadline, self.packets[0][0]) if self.packets else deadline
            self._fill()
        out = bytes(self.waiting[:size])
        del self.waiting[:size]
        return out

    def read_until(self, expected, size):
        # pySerial の全体期限を再現する。 / Model pySerial's whole-call timeout.
        deadline = self.now + self.timeout
        row = bytearray()
        while self.now < deadline and len(row) < size:
            byte = self.read(1)
            if not byte:
                break
            row.extend(byte)
            if row.endswith(expected):
                break
        return bytes(row)


def _serial(monkeypatch, wire, **options):
    monkeypatch.setattr(sources, "monotonic", lambda: wire.now)
    monkeypatch.setattr(sources, "_require", lambda name: SimpleNamespace(Serial=wire.sdk))
    defaults = dict(port="fake", baudrate=9600, rate_hz=10, ring_blocks=128,
                    channels=[si.SignalChannel("a0", "count", (0, 1023))])
    return si.open_source("serial", **(defaults | options))


@pytest.mark.parametrize("baud", [9600, 115200, 2000000])
@pytest.mark.parametrize("flush", [0.001, 0.008, 0.016, None])
def test_serial_keeps_all_rows_across_usb_chunks(monkeypatch, baud, flush):
    packets = [(1000.02, b"\n")]
    for i in range(60):
        # 9600 baud では一行が旧 0.1 秒期限を超える。 / One row exceeds the former limit at 9600 baud.
        row = f"{5000 + i},+{i}.{'0' * 112}\r\n".encode()
        start = 1000.095 + i * 0.160
        offset = 0
        while offset < len(row):
            packet_size = 64 if flush is None else min(64, max(1, int(flush * baud / 10)))
            next_offset = min(len(row), offset + packet_size)
            wire_time = next_offset * 10 / baud
            receipt = start + (wire_time if flush is None else math.ceil(wire_time / flush) * flush)
            packets.append((receipt, row[offset:next_offset]))
            offset = next_offset
    with _serial(monkeypatch, ByteWire(packets), baudrate=baud, rate_hz=1 / 0.160) as source:
        blocks = list(source.stream(timeout=2))
    assert [value for block in blocks for value in block.raw[:, 0]] == list(range(60))
    assert sum(block.lost_samples or 0 for block in blocks) == 0


@pytest.mark.parametrize(("payload", "message"), [
    (b"\n1,2,3\n", "got 3, expected 2"),
    (b"\n1,\xff\n", "check the baud rate"),
    (b"\xfe\x80\xf1", "no complete row.*baud rate"),
    (b"\n\xfe\x80\xf1", "no complete row.*baud rate"),
])
def test_serial_reports_why_every_row_is_unusable(monkeypatch, payload, message):
    with _serial(monkeypatch, ByteWire([(1000.02, payload)], unplug=False)) as source:
        with pytest.raises(TimeoutError, match=message):
            source.read(timeout=0.04)
        with pytest.raises(TimeoutError, match=message):
            list(source.stream(timeout=0.04))


def test_serial_omits_the_baud_hint_after_a_correct_row(monkeypatch):
    wire = ByteWire([(1000.02, b"\n1,\xff\n2,512\n3,\xff\n4,")], unplug=False)
    with _serial(monkeypatch, wire, block_samples=1) as source:
        block = source.read()
        assert block.raw.tolist() == [[512]] and block.detail.endswith("unreadable bytes")
        with pytest.raises(TimeoutError) as stalled:
            list(source.stream(timeout=1, read_timeout=0.04))
        assert "malformed row" in str(stalled.value) and "baud" not in str(stalled.value)
        assert list(source.stream(timeout=0.04)) == []


@pytest.mark.parametrize(("rate", "baud"), [(10, 9600), (50, 9600), (200, 115200)])
@pytest.mark.parametrize("via_cli", [False, True])
def test_serial_duration_ends_during_a_row(monkeypatch, tmp_path, capsys, rate, baud, via_cli):
    config = dict(port="fake", baudrate=baud, rate_hz=rate, block_samples=2,
                  channels=[dict(name="a0", raw_unit="count", raw_range=[0, 1023])])
    settings = tmp_path / "serial.json"
    settings.write_text(json.dumps(config), encoding="utf-8")
    rng = Random(rate)
    byte_time = 10 / baud
    tail = b"1002,514\r\n"
    for _ in range(40):
        now_reading_tail = Event()
        start = 1000 + 3 / rate
        cutoff = start + rng.uniform(1, len(tail)) * byte_time
        packets = [(1000, b"\n"), (1000 + 1 / rate, b"1000,512\r\n"),
                   (1000 + 2 / rate, b"1001,513\r\n")]
        packets += [(receipt, bytes([byte])) for i, byte in enumerate(tail, 1)
                    if (receipt := start + i * byte_time) < cutoff]
        assert 3 < len(packets) < 3 + len(tail)

        class CutWire(ByteWire):
            def read(self, size):
                if not self.packets and not self.waiting:
                    # 行途中で時計を止め、全体期限まで残りのバイトを保留する。
                    # Hold the wire at the chosen point until the stream deadline.
                    self.now = cutoff
                    now_reading_tail.set()
                    sleep(self.timeout)
                    return b""
                return super().read(size)

        wire = CutWire(packets, unplug=False)
        monkeypatch.setattr(sources, "monotonic", lambda: wire.now)
        monkeypatch.setattr(sources, "_require", lambda name: SimpleNamespace(Serial=wire.sdk))

        def open_at_cut(*args, **options):
            source = si.open_source(*args, **options)
            if not now_reading_tail.wait(1):
                source.close()
                pytest.fail("fake serial reader did not reach the partial row")
            return source

        if via_cli:
            monkeypatch.setattr(cli, "open_source", open_at_cut)
            assert main(["read", "serial", "--config", str(settings), "--duration", "0.02"]) == 0
            captured = capsys.readouterr()
            assert not captured.err and json.loads(captured.out)["raw"] == [[512], [513]]
        else:
            options = config | {"channels": [si.SignalChannel("a0", "count", (0, 1023))]}
            with open_at_cut("serial", **options) as source:
                block, = source.stream(timeout=0.02)
            assert block.raw.tolist() == [[512], [513]] and block.detail is None


def test_serial_joins_at_newline_and_reports_reset(monkeypatch):
    wire = ByteWire([(1000.01, b"23,9\n"), (1000.1, b"5024,1\n"),
                     (1000.2, b"5025,2\n"), (1000.3, b"0,3\n"), (1000.4, b"1,4\n")])
    with _serial(monkeypatch, wire, block_samples=2) as source:
        block, reset = list(source.stream(timeout=1))
    assert block.raw.tolist() == [[1], [2]] and block.lost_samples == 0
    assert block.start_time == pytest.approx(1000.1)
    assert reset.lost_samples is None and "Possible board reset" in reset.detail


@pytest.mark.parametrize(("size", "expected"), [(None, [1, 2, 3]), (2, [1, 2])])
def test_serial_block_fills_or_flushes_from_first_row(monkeypatch, size, expected):
    wire = ByteWire([(1000.02, b"\n"), (1000.1, b"10,1\n"), (1000.19, b"11,2\n"),
                     (1000.28, b"12,3\n"), (1000.4, b"13,4\n")], unplug=False)
    monkeypatch.setattr(sources, "monotonic", lambda: wire.now)
    monkeypatch.setattr(sources, "_require", lambda name: SimpleNamespace(Serial=wire.sdk))
    driver = sources.serial(size or 128, port="fake", baudrate=9600, rate_hz=10,
                            channels=[si.SignalChannel("a0", "count", (0, 1023))])
    try:
        block = driver.read(Event())
        assert [row[0] for row in block.values] == expected
        assert wire.now == pytest.approx(1000.3 if size is None else 1000.19, abs=0.015)
    finally:
        driver.close()


@pytest.mark.parametrize(("disturbed", "expected_raw", "lost"), [
    (b"1213,99\n", [1, 3, 4], 1),
    (b"12,99\n", [1, 3, 4], 1),
    (b"0,99\n", [1, 3, 4], 1),
])
def test_serial_survives_one_disturbed_sequence_number(monkeypatch, disturbed, expected_raw, lost):
    wire = ByteWire([(1000.02, b"\n"), (1000.1, b"12,1\n"), (1000.2, disturbed),
                     (1000.3, b"14,3\n"), (1000.4, b"15,4\n")])
    with _serial(monkeypatch, wire) as source:
        blocks = list(source.stream(timeout=1))
    assert [value for block in blocks for value in block.raw[:, 0]] == expected_raw
    assert sum(block.lost_samples or 0 for block in blocks) == lost
    assert blocks[-1].disconnected and all("Possible board reset" not in (b.detail or "") for b in blocks)


@pytest.mark.parametrize("boot", [False, True])
def test_arduino_guide_runs_with_timed_sender(monkeypatch, tmp_path, capsys, boot):
    doc = (Path(__file__).resolve().parents[1] / "docs/SIGNAL_INPUT.md").read_text(encoding="utf-8")
    section = doc.split("## Arduino serial quickstart")[1].split("\n## ")[0]
    config = re.search(r"```json\n(.*?)\n```", section, re.S)[1]
    sketch = re.search(r"```cpp\n(.*?)\n```", section, re.S)[1]
    command = re.search(r"`python -m fullseye\.signal_input_cli (read serial [^`]+)`", section)[1]
    (tmp_path / "arduino.json").write_text(config, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    settings = json.loads(config)
    baud = settings["baudrate"]
    assert f"Serial.begin({baud})" in sketch and "analogRead(A0)" in sketch
    period = 1 / settings["rate_hz"]
    phase = 1.6 if boot else 0.095
    prefix = b"\r\n" if boot and "Serial.println();" in sketch else b""
    packets = [(1000 + phase, prefix if boot else b"23,789\r\n")]
    first = 0 if boot else 5024
    rows = [f"{first + i},{value}\r\n".encode() for i, value in enumerate(range(512, 516))]
    for i, data in enumerate(rows, start=1):
        for j, byte in enumerate(data, start=1):
            packets.append((1000 + phase + i * period + j * 10 / baud, bytes([byte])))
    wire = ByteWire(packets, unplug=False)
    monkeypatch.setattr(sources, "monotonic", lambda: wire.now)
    monkeypatch.setattr(sources, "_require", lambda name: SimpleNamespace(Serial=wire.sdk))
    assert main(command.split()) == 0
    result = json.loads(capsys.readouterr().out)
    expected = json.loads(re.search(r"offline example sender returned `(.*?)`", section)[1])
    assert result["raw"] == result["values"] == expected == [[512], [513], [514]]
    assert result["lost_samples"] == 0


@pytest.mark.parametrize("result", ["duplicate", "silent", "unplug"])
def test_rtu_1200_defaults_and_teardown(result):
    class Line(comm.ModbusRtuLoopback):
        requests = 0

        def write(self, data):
            self.requests += 1
            if result == "duplicate":
                self.registers[8] = self.requests
                super().write(data)
                if self.requests == 1:
                    self._out *= 2
            return len(data)

        def read(self, size):
            if result == "unplug" and self.requests:
                raise OSError("Fake cable removed")
            return super().read(size)

        def close(self):
            if result == "unplug":
                raise OSError("Fake cable removed")
            super().close()

    with si.open_source("modbus", transport=Line(), baudrate=1200, address=8, rate_hz=20,
                        channels=[si.SignalChannel("v", "count", (0, 65535))]) as source:
        first = source.read()
        if result == "duplicate":
            second, third = source.read(), source.read()
            assert [block.raw.item() for block in (first, second, third)] == [1, 2, 3]
            assert second.lost_samples is None and "Discarded pending RTU bytes" in second.detail
            assert "indistinguishable" in third.detail
        else:
            assert first.raw.size == 0 and first.lost_samples is None
            assert first.disconnected == (result == "unplug")


def test_rtu_1200_response_window_includes_time_on_wire(monkeypatch):
    class TimedLine(comm.ModbusRtuLoopback):
        now = 10.0
        ready = math.inf
        timeout = 0.0

        def sleep(self, delay):
            self.now += delay

        def write(self, data):
            written = super().write(data)
            self.ready = self.now + 0.23 + (len(data) + len(self._out)) * 11 / 1200
            return written

        def read(self, size):
            deadline = self.now + self.timeout
            if not self._out or self.ready > deadline:
                self.now = deadline
                return b""
            self.now = max(self.now, self.ready)
            return super().read(size)

    wire = TimedLine(registers={8: 7})
    monkeypatch.setattr(comm, "monotonic", lambda: wire.now)
    monkeypatch.setattr(comm, "sleep", wire.sleep)
    with si.open_source("modbus", transport=wire, baudrate=1200, address=8, rate_hz=1,
                        channels=[si.SignalChannel("v", "count", (0, 65535))]) as source:
        assert source.read().raw.tolist() == [[7]]


def test_arrival_clock_reports_fast_clock_and_keeps_grid_monotonic():
    rate = 100.0
    clock = sources._ArrivalClock(rate, 1000.0)
    previous = -math.inf
    data = np.zeros((64, 1))
    for index in range(0, 360064, len(data)):
        arrival = 1000 + (index + len(data)) / (rate * 1.00005)
        block = clock.packet(data, arrival, available=len(data))
        end = block.start + (len(data) - 1) / block.timing_rate
        assert previous <= block.start <= end <= arrival
        previous = end
    assert block.clock_error_s == pytest.approx(0.17, abs=0.001)
    queued = clock.packet(data, arrival, available=len(data))
    assert end <= queued.start <= queued.start + (len(data) - 1) / queued.timing_rate <= arrival


def test_default_sound_ring_keeps_a_high_rate_burst(monkeypatch):
    drained = Event()
    rate = 100000
    samples = 8192

    class Input:
        active = True
        samplerate = rate
        latency = 0.2
        cursor = 0

        def start(self):
            pass

        def close(self):
            pass

        @property
        def read_available(self):
            if self.cursor == samples:
                drained.set()
            return samples - self.cursor

        def read(self, wanted):
            positions = np.arange(self.cursor, self.cursor + wanted) / samples
            self.cursor += wanted
            return np.column_stack((positions, -positions)), False

    sdk = SimpleNamespace(InputStream=lambda **options: Input(), PortAudioError=OSError)
    monkeypatch.setattr(sources, "_require", lambda name: sdk)
    with si.open_source("sound", device="fake", rate_hz=rate, channel_count=2) as source:
        assert drained.wait(1)
        blocks = list(source.stream(timeout=0.03))
    assert sum(block.dropped_samples for block in blocks) == 0
    positions = np.arange(samples) / samples
    np.testing.assert_array_equal(np.concatenate([block.raw for block in blocks]),
                                  np.column_stack((positions, -positions)))


def test_sound_flushes_a_partial_block_by_age(monkeypatch):
    class Input:
        active = True
        samplerate = 10
        latency = 0.5
        now = 1000.0
        remaining = 1

        def start(self):
            pass

        def close(self):
            pass

        @property
        def read_available(self):
            self.now += 0.01
            return self.remaining

        def read(self, wanted):
            assert wanted == 1 and 1000.19 <= self.now <= 1000.23
            self.remaining = 0
            return np.array([[-0.5]]), False

    stream = Input()
    monkeypatch.setattr(sources, "monotonic", lambda: stream.now)
    monkeypatch.setattr(sources, "_require", lambda name: SimpleNamespace(
        InputStream=lambda **options: stream, PortAudioError=OSError))
    with si.open_source("sound", device="fake", rate_hz=10, channel_count=1) as source:
        assert source.read().raw.tolist() == [[-0.5]]


@pytest.mark.parametrize("rate", [8000, 16000, 44100, 48000, 100000])
@pytest.mark.parametrize("latency_ms", [20, 30, 40, 60, 80, 100, 120, 140, 160, 180, 200])
@pytest.mark.parametrize("size", [64, 128, 256, 512, 1024, 2048, 4096])
def test_sound_drains_the_device_buffer_before_overflow(monkeypatch, rate, latency_ms, size):
    latency = latency_ms / 1000
    capacity = rate * latency_ms // 1000
    samples = rate * 3 // 5 + 13
    expected = np.linspace(-0.75, 0.75, samples, dtype=np.float32).reshape(-1, 1)
    now = 0.0

    def wait(delay):
        nonlocal now
        assert delay > 0
        now += delay

    class Input:
        active = True
        samplerate = rate
        cursor = 0

        def start(self):
            pass

        def close(self):
            pass

        @property
        def produced(self):
            return min(samples, int(now * rate))

        @property
        def read_available(self):
            return min(capacity, self.produced - self.cursor)

        def read(self, wanted):
            start = max(self.cursor, self.produced - capacity)
            overflowed = start > self.cursor
            assert 0 < wanted <= min(self.read_available, size)
            self.cursor = start + wanted
            return expected[start:self.cursor], overflowed

    stream = Input()
    stream.latency = latency
    monkeypatch.setattr(sources, "monotonic", lambda: now)
    monkeypatch.setattr(sources, "_require", lambda name: SimpleNamespace(
        InputStream=lambda **options: stream, PortAudioError=OSError))
    driver = sources.sound(size, device="fake", rate_hz=rate, channel_count=1)
    blocks = []
    try:
        for _ in range(samples + 1000):
            packet = driver.read(SimpleNamespace(wait=wait))
            if packet is not si._IDLE:
                assert packet.lost == 0
                blocks.append(packet.values)
            if stream.cursor == samples:
                break
    finally:
        driver.close()
    np.testing.assert_array_equal(np.concatenate(blocks), expected)
