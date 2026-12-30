"""Backends for read-only signal input. / 読み取り専用の信号入力アダプター。"""
from __future__ import annotations

from importlib import import_module
import os
from pathlib import Path
import re
from threading import TIMEOUT_MAX
from time import monotonic

import numpy as np

from .signal_input import (
    _IDLE, _MAX_CHANNELS, _MAX_LINE, SignalChannel, SignalInputError, SignalScale, _Packet,
    _channels, _integer, _real, _require, _text, parse_serial_line,
)

_MAX_INDEX = 10**16 - 1
_IO_POLL = 0.1
_BUFFER_POLL = 0.01


def _wait_until(stop, deadline):
    while (remaining := deadline - monotonic()) > 0:
        if stop.wait(min(remaining, TIMEOUT_MAX)):
            return True
    return stop.is_set()


class _Driver:
    def __init__(self, channels, rate, clock, read, *, close=None, live=True, rails=False):
        self.channels = channels
        self.rate = rate
        self.clock = clock
        self.read = read
        self.close = close if close is not None else lambda: None
        self.live = live
        self.rails = rails


def contec(size, **options):
    from ._contec_signal import open_contec

    return open_contec(size, **options)


class _RecordingClock:
    def __init__(self, rate, start, realtime):
        if not isinstance(realtime, bool):
            raise ValueError("realtime must be a boolean")
        self.rate = _real(rate, "rate_hz", positive=True)
        if not np.isfinite(_MAX_INDEX / self.rate):
            raise ValueError("rate_hz is too small for the sample clock")
        self.start = _real(start, "start_time")
        self.realtime = realtime
        self.wall_start = None

    def packet(self, stop, raw, index, lost=0):
        if self.realtime:
            if self.wall_start is None:
                self.wall_start = monotonic()
            target = self.wall_start + (index + len(raw) - 1) / self.rate
            if _wait_until(stop, target):
                return None
        return _Packet(raw, self.start + index / self.rate, lost)


def simulated(size, *, rate_hz=128.0, samples=None, realtime=False, voltage_scale=None,
              drop_at=None, drop_count=1, overrange_at=None, disconnect_at=None, stall_at=None):
    clock = _RecordingClock(rate_hz, 0.0, realtime)
    end = _MAX_INDEX if samples is None else _integer(samples, "samples", 0, _MAX_INDEX)

    def point(value):
        return None if value is None else _integer(value, "fault position", 0, _MAX_INDEX - 1)

    drop_at, overrange_at, disconnect_at, stall_at = map(
        point, (drop_at, overrange_at, disconnect_at, stall_at))
    drop_count = _integer(drop_count, "drop_count", 1, _MAX_INDEX)
    channels = (SignalChannel("voltage", "V", (-2, 2), voltage_scale),
                SignalChannel("current", "A", (-1, 1)))
    index = lost = 0

    def read(stop):
        nonlocal index, lost
        if index == drop_at:
            target = min(p for p in (end, index + drop_count, disconnect_at, stall_at)
                         if p is not None and p >= index)
            lost = target - index
            index = target
        if index == disconnect_at:
            return _Packet(None, None, None, disconnected=True, detail="Simulated disconnection")
        if index == stall_at:
            stop.wait()
            return None
        if index >= end:
            return _Packet(None, None, lost, detail="Simulated samples lost at end") if lost else None
        limit = min(p for p in (index + size, end, drop_at, disconnect_at, stall_at)
                    if p is not None and p > index)
        phase = (np.arange(index, limit, dtype=np.int64) % 4) * (np.pi / 2)
        raw = np.column_stack((np.sin(phase), 0.25 * np.cos(phase)))
        if overrange_at is not None and index <= overrange_at < limit:
            raw[overrange_at - index, 0] = 3.0
        packet = clock.packet(stop, raw, index, lost)
        index, lost = limit, 0
        return packet

    return _Driver(channels, clock.rate, "simulated", read, live=realtime)


class _Rows:
    """Group consecutive rows, preserving the first row after each gap.

    連続する行をまとめ、欠落直後の行は次のブロックに渡す。
    """

    def __init__(self, size, read_row, packet):
        self.size = size
        self.read_row = read_row
        self.packet = packet
        self.next_index = 0
        self.pending = None

    def read(self, stop):
        values = []
        start = lost = 0
        while len(values) < self.size and not stop.is_set():
            row = self.pending if self.pending is not None else self.read_row(stop)
            self.pending = None
            if row is None or row is _IDLE or isinstance(row, _Packet):
                if not values:
                    return row
                self.pending = row if isinstance(row, _Packet) else None
                break
            index, raw = row
            if index < self.next_index:
                raise ValueError("signal sample indices must be strictly increasing")
            if values and index != self.next_index:
                self.pending = row
                break
            if not values:
                start, lost = index, index - self.next_index
            values.append(raw)
            self.next_index = index + 1
        return self.packet(stop, values, start, lost) if values else None


def replay(size, *, path, realtime=False, rate_hz=None, channels=None, start_time=None):
    path = Path(path)
    start = 0.0 if start_time is None else _real(start_time, "start_time")
    clock_name = "recording_relative" if start_time is None else "recording_supplied"
    if path.suffix.lower() == ".csv":
        channels = _channels(channels)
        clock = _RecordingClock(rate_hz, start, realtime)
        header = b"sample," + ",".join(c.name for c in channels).encode("ascii")
        file = path.open("rb")
        try:
            line = file.readline(_MAX_LINE + 1)
            if not line.endswith(b"\n") or line[:-1].removesuffix(b"\r") != header:
                raise ValueError("CSV header must be sample followed by the configured channel names")
        except BaseException:
            file.close()
            raise

        def row(stop):
            line = file.readline(_MAX_LINE + 1)
            return parse_serial_line(line, len(channels)) if line else None

        return _Driver(channels, clock.rate, clock_name, _Rows(size, row, clock.packet).read,
                       close=file.close, live=realtime)
    if path.suffix.lower() != ".wav" or rate_hz is not None or channels is not None:
        raise ValueError("replay requires a CSV with channel metadata or a WAV with its own format")
    return _wav(size, path, start, realtime, clock_name)


def _wav(size, path, start, realtime, clock_name):
    from dsp import _wav_chunks, _wav_format, _wav_pcm

    file = path.open("rb")

    def read_at(offset, length):
        file.seek(offset)
        data = file.read(length)
        if len(data) != length:
            raise SignalInputError("truncated WAV data")
        return data

    try:
        length = os.fstat(file.fileno()).st_size
        chunks, container, ds64_frames, inferred = _wav_chunks(read_at, length)
        if inferred:
            raise SignalInputError("truncated WAV or missing declared data size")
        fmt_offset, fmt_size = chunks[b"fmt "]
        if fmt_size > 18 + 0xFFFF:
            raise SignalInputError("WAV format chunk exceeds its size limit")
        tag, count, rate, byte_rate, align, bits, valid, _ = _wav_format(read_at(fmt_offset, fmt_size))
        count = _integer(count, "WAV channel_count", 1, _MAX_CHANNELS)
        clock = _RecordingClock(rate, start, realtime)
        if (tag, bits) not in {(1, 8), (1, 16), (1, 24), (1, 32), (3, 32), (3, 64)}:
            raise SignalInputError("WAV replay requires integer PCM or IEEE floating-point samples")
        offset, data_size = chunks[b"data"]
        if align != count * (bits // 8) or byte_rate != rate * align or data_size % align:
            raise SignalInputError("WAV data and declared frame dimensions disagree")
        frames = data_size // align
        if b"fact" in chunks:
            fact_offset, fact_size = chunks[b"fact"]
            width = 8 if container == "Wave64" and fact_size >= 8 else 4
            if fact_size < width:
                raise SignalInputError("truncated WAV fact chunk")
            fact_frames = int.from_bytes(read_at(fact_offset, width), "little")
            if container == "RF64" and fact_frames == 0xFFFFFFFF:
                fact_frames = ds64_frames or frames
            if fact_frames != frames:
                raise SignalInputError("WAV fact and data frame counts disagree")
        if ds64_frames and ds64_frames != frames:
            raise SignalInputError("RF64 ds64 and data frame counts disagree")
        if tag == 1:
            half = 1 << (bits - 1)
            zero = half if bits == 8 else 0
            bounds = (zero - half, zero + half - (1 << (bits - valid)))
            scale = SignalScale("count", "FS", 1 / half, -zero / half)
            channels = tuple(SignalChannel(f"ch{i + 1}", "count", bounds, scale) for i in range(count))
        else:
            channels = tuple(SignalChannel(f"ch{i + 1}", "FS", (-1, 1)) for i in range(count))
    except BaseException:
        file.close()
        raise
    index = 0

    def read(stop):
        nonlocal index
        wanted = min(size, frames - index)
        if os.fstat(file.fileno()).st_size != length:
            raise SignalInputError("WAV size changed while reading")
        if wanted == 0:
            return None
        data = read_at(offset + index * align, wanted * align)
        if tag == 1:
            # 2 の累乗で整数コードに正確に戻す。 / Restore exact codes from binary full scale.
            raw = _wav_pcm(data, bits, valid) * half + zero
        else:
            raw = np.frombuffer(data, dtype="<f4" if bits == 32 else "<f8")
        packet = clock.packet(stop, raw.reshape(wanted, count), index)
        index += wanted
        return packet

    return _Driver(channels, clock.rate, clock_name, read, close=file.close, live=realtime, rails=True)


def serial(size, *, port, baudrate, rate_hz, channels):
    port = _text(port, "serial port")
    baudrate = _integer(baudrate, "baudrate", 1, 2**31 - 1)
    channels = _channels(channels)
    rate = _RecordingClock(rate_hz, 0.0, False).rate
    sdk = _require("serial")
    line = sdk.Serial(port=None, baudrate=baudrate, timeout=_IO_POLL)
    try:
        line.dtr = line.rts = False
        line.port = port
        line.open()
    except BaseException:
        line.close()
        raise
    partial = b""
    anchor = None

    def row(stop):
        nonlocal partial, anchor
        try:
            partial += line.read_until(expected=b"\n", size=_MAX_LINE + 1 - len(partial))
        except OSError:
            return _Packet(None, None, None, disconnected=True, detail="Serial input unavailable")
        if len(partial) > _MAX_LINE:
            raise ValueError("serial input row exceeds the line length limit")
        if not partial.endswith(b"\n"):
            return _IDLE
        index, values = parse_serial_line(partial, len(channels))
        partial = b""
        if anchor is None:
            anchor = monotonic() - index / rate
        return index, values

    def packet(stop, values, index, lost):
        return _Packet(values, anchor + index / rate, lost)

    return _Driver(channels, rate, "host_monotonic_serial_estimate", _Rows(size, row, packet).read,
                   close=line.close)


def modbus(size, *, address, rate_hz, channels, host=None, port=None, baudrate=9600,
           unit=1, signed=False, kind="input", request_timeout=0.25, transport=None):
    import fullseye_comm as comm

    channels = _channels(channels)
    count = len(channels)
    address = _integer(address, "register address", 0, 65536 - count)
    timeout = _real(request_timeout, "request_timeout", positive=True)
    rate = _RecordingClock(rate_hz, 0.0, False).rate
    if kind not in ("input", "holding") or not isinstance(signed, bool):
        raise ValueError("Modbus requires input or holding registers and a boolean signed option")
    if host is not None:
        if transport is not None:
            raise ValueError("Modbus transport injection is only for RTU")
        host = _text(host, "Modbus host")
        port = 502 if port is None else _integer(port, "TCP port", 1, 65535)
        unit = _integer(unit, "Modbus TCP unit", 0, 255)
        client = comm.open_channel("modbus-tcp", host=host, port=port, unit=unit, timeout=timeout)
    else:
        unit = _integer(unit, "Modbus RTU unit", 1, 247)
        baudrate = _integer(baudrate, "baudrate", 1, 2**31 - 1)
        if transport is None:
            port = _text(port, "Modbus RTU port")
            _require("serial")
        client = comm.open_channel("modbus-rtu", port=port, baudrate=baudrate, unit=unit,
                                   timeout=timeout, transport=transport)
    epoch = monotonic()
    next_index = 0

    def read(stop):
        nonlocal next_index
        if _wait_until(stop, epoch + next_index / rate):
            return None
        index = max(next_index, int((monotonic() - epoch) * rate))
        lost = index - next_index
        next_index = index + 1
        try:
            registers = client.read(kind, address, count)
        except TimeoutError:
            return _Packet(None, None, None, detail="Modbus request timed out")
        except OSError:
            return _Packet(None, None, None, disconnected=True, detail="Modbus connection lost")
        except comm.CommError as exc:
            if str(exc).startswith("Modbus RTU timed out"):
                return _Packet(None, None, None, detail="Modbus request timed out")
            if "closed mid-frame" in str(exc):
                return _Packet(None, None, None, disconnected=True, detail="Modbus connection lost")
            raise SignalInputError("invalid Modbus register reply") from exc
        if not isinstance(registers, (list, tuple)) or len(registers) != count:
            raise SignalInputError("Modbus reply has the wrong register count")
        words = [_integer(word, "register value", 0, 65535) for word in registers]
        if signed:
            words = [word - 65536 if word >= 32768 else word for word in words]
        return _Packet([words], monotonic(), lost)

    return _Driver(channels, rate, "host_monotonic_receipt", read, close=client.close)


def sound(size, *, device, rate_hz, channel_count, channels=None):
    if isinstance(device, str):
        _text(device, "sound device")
    else:
        device = _integer(device, "sound device index", 0, 2**31 - 1)
    count = _integer(channel_count, "channel_count", 1, _MAX_CHANNELS)
    rate = _real(rate_hz, "rate_hz", positive=True)
    if channels is None:
        channels = tuple(SignalChannel(f"ch{i + 1}", "FS", (-1, 1)) for i in range(count))
    else:
        channels = _channels(channels)
        if len(channels) != count or any(c.raw_unit != "FS" or c.raw_range != (-1, 1) for c in channels):
            raise ValueError("sound channel metadata must match the input channel count and FS range")
    sdk = _require("sound")
    stream = None
    try:
        stream = sdk.InputStream(device=device, samplerate=rate, channels=count, dtype="float32")
        stream.start()
        rate = _real(stream.samplerate, "actual sound rate", positive=True)
    except BaseException as exc:
        if stream is not None:
            stream.close()
        if isinstance(exc, (sdk.PortAudioError, OSError)):
            raise SignalInputError("could not open the requested sounddevice input through PortAudio") from exc
        raise
    estimate = None

    def read(stop):
        nonlocal estimate
        try:
            if not stream.active:
                return _Packet(None, None, None, disconnected=True, detail="Sound input inactive")
            available = stream.read_available
            if available <= 0:
                stop.wait(_BUFFER_POLL)
                return _IDLE
            wanted = min(available, size)
            raw, overflowed = stream.read(wanted)
        except (sdk.PortAudioError, OSError):
            return _Packet(None, None, None, disconnected=True, detail="Sound input unavailable")
        if not isinstance(raw, np.ndarray) or raw.shape != (wanted, count):
            raise SignalInputError("sound input returned the wrong sample shape")
        if estimate is None or overflowed:
            estimate = monotonic() - (available - 1) / rate
        start = estimate
        estimate += wanted / rate
        return _Packet(raw, start, None if overflowed else 0)

    return _Driver(channels, rate, "host_monotonic_audio_estimate", read, close=stream.close, rails=True)


def ni_daqmx(size, *, physical_channels, rate_hz, channels):
    channels = _channels(channels)
    if not isinstance(physical_channels, (list, tuple)) or len(physical_channels) != len(channels):
        raise ValueError("supply one NI physical channel per signal channel")
    for physical in physical_channels:
        _text(physical, "NI physical channel")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/ai[0-9]+", physical):
            raise ValueError("supply individual NI analog-input channels, for example Dev1/ai0")
    if len(set(physical_channels)) != len(physical_channels) or any(c.raw_unit not in ("V", "A") for c in channels):
        raise ValueError("NI physical channels must be unique with raw units V or A")
    rate = _real(rate_hz, "rate_hz", positive=True)
    sdk = _require("ni-daqmx")
    try:
        constants = import_module("nidaqmx.constants")
        errors = import_module("nidaqmx.errors")
        readers = import_module("nidaqmx.stream_readers")
    except (ImportError, OSError) as exc:
        raise SignalInputError("NI analog input needs the nidaqmx package and the NI-DAQmx driver") from exc
    driver_missing = getattr(errors, "DaqNotFoundError", errors.DaqError)
    task = None
    try:
        task = sdk.Task()
        actual_channels = []
        for physical, channel in zip(physical_channels, channels):
            low, high = channel.raw_range
            if channel.raw_unit == "V":
                ai = task.ai_channels.add_ai_voltage_chan(physical, min_val=low, max_val=high,
                                                          units=constants.VoltageUnits.VOLTS)
            else:
                ai = task.ai_channels.add_ai_current_chan(physical, min_val=low, max_val=high,
                                                          units=constants.CurrentUnits.AMPS)
            actual_channels.append(SignalChannel(channel.name, channel.raw_unit, (ai.ai_min, ai.ai_max),
                                                 channel.scale))
        task.timing.cfg_samp_clk_timing(rate, sample_mode=constants.AcquisitionType.CONTINUOUS,
                                        samps_per_chan=size)
        reader = readers.AnalogMultiChannelReader(task.in_stream)
        task.start()
        rate = _real(task.timing.samp_clk_rate, "actual NI sample clock rate", positive=True)
        start = monotonic()
    except BaseException as exc:
        if task is not None:
            task.close()
        if isinstance(exc, (errors.DaqError, driver_missing, OSError)):
            raise SignalInputError("NI analog input requires nidaqmx and the NI-DAQmx driver, plus a valid task") from exc
        raise
    index = 0

    def read(stop):
        nonlocal index
        try:
            wanted = min(size, task.in_stream.avail_samp_per_chan)
            if wanted <= 0:
                stop.wait(_BUFFER_POLL)
                return _IDLE
            raw = np.full((len(channels), wanted), np.nan, dtype=np.float64)
            n = reader.read_many_sample(raw, number_of_samples_per_channel=wanted, timeout=_IO_POLL)
        except errors.DaqError as exc:
            if exc.error_code == -200284:
                return _Packet(None, None, None, detail="NI-DAQmx read timed out")
            if exc.error_code in (-200279, -200361):
                return _Packet(None, None, None, detail="NI-DAQmx input buffer overrun")
            elif exc.error_code == -88705:
                return _Packet(None, None, None, disconnected=True, detail="NI-DAQmx device unavailable")
            else:
                raise SignalInputError(f"NI-DAQmx read failed with error {exc.error_code}") from exc
        if n != wanted:
            return _Packet(None, None, None, detail="NI-DAQmx returned a partial read")
        packet = _Packet(raw.T, start + index / rate)
        index += n
        return packet

    return _Driver(actual_channels, rate, "host_monotonic_ni_start_estimate", read, close=task.close,
                   rails=True)
