"""CONTEC API-AIO device-buffer input. / CONTEC API-AIO のデバイスバッファ入力。"""
from __future__ import annotations

import ctypes as ct
from contextlib import closing
import math
from sys import platform
from threading import Lock
from time import monotonic

import numpy as np

from ._signal_sources import _BUFFER_POLL, _ArrivalClock, _BufferedBlock, _Driver
from .signal_input import (
    _BYTES_PER_VALUE, _IDLE, _MAX_RING_BYTES, SignalInputError, _Packet, _channels, _real, _require, _text,
)

# API-AIO の電圧は V、電流は mA。 / API-AIO reports volts and milliamps.
_RANGES = {
    0: ("V", -10, 10), 1: ("V", -5, 5), 2: ("V", -2.5, 2.5),
    3: ("V", -1.25, 1.25), 4: ("V", -1, 1), 50: ("V", 0, 10),
    51: ("V", 0, 5), 53: ("V", 0, 2.5), 54: ("V", 0, 1.25),
    100: ("mA", 0, 20), 101: ("mA", 4, 20), 102: ("mA", -20, 20),
    150: ("V", 1, 5),
}
_METHODS = {"single-ended": 0, "differential": 1}
_METHOD_NAMES = {code: name for name, code in _METHODS.items()}
_STATUS_FAULTS = {
    0x10000: "FIFO overflow (AIS_OFERR)",
    0x20000: "sampling clock period error (AIS_SCERR)",
    0x40000: "analog conversion error (AIS_AIERR)",
    0x80000: "driver specification error (AIS_DRVERR)",
    0x100000: "reference clock synchronization error (AIS_REFERENCE_CLOCK_ERROR)",
}
_BUSY = 0x1
_WAITING_FOR_START = 0x2
_OVERFLOW = 0x10000
_FAULT_MASK = sum(_STATUS_FAULTS)
_FIFO_EMPTY = 21885
_REDUCED_READ = (21881, 21886)
_LINK_ERRORS = {64, 29064, 29065}
_ERROR_MESSAGES = {
    7: "device resumed from standby and requires recovery in the vendor utility",
    8: "driver file is missing",
    11: "driver and library versions do not match",
    64: "USB communication failed",
    10000: "device name is not registered",
    10001: "device handle is invalid",
    10002: "driver is unavailable or not initialized",
    10003: "device could not be opened. Check the vendor configuration",
    10004: "device could not be closed",
    11060: "analog input range code is invalid",
    11140: "sampling period is outside the API limits",
    20001: "board does not support this function",
    20002: "device must be idle for this operation",
    20003: "another process is using the device",
    21000: "board does not support the requested input method",
    21001: "input method does not match the board jumper",
    21020: "requested channel count exceeds the board limit",
    21060: "board does not support the requested analog input range",
    21061: "requested range requires the unipolar jumper setting",
    21062: "requested range requires the bipolar jumper setting",
    21140: "board does not support the requested sampling period",
    21260: "board does not support stopping conversion by command",
    21469: "the device buffer overflowed before sampling could start",
    21480: "the driver could not stop conversion by command",
    21880: "channel count is outside the board limits",
    21881: "requested more samples than have been converted",
    21885: "device FIFO is empty",
    21886: "requested more samples than fit in device memory",
    29064: "wireless communication timed out",
    29065: "wireless device is absent",
}

_SETTINGS = (
    ("TransferMode", ct.c_short, 0), ("MemoryType", ct.c_short, 0), ("ClockType", ct.c_short, 0),
    ("SamplingClock", ct.c_float, None), ("StartTrigger", ct.c_short, 0), ("StopTrigger", ct.c_short, 4),
)

# 入力タスクに必要な関数だけを呼び出す。 / Restrict SDK calls to the input task.
_ALLOWED_CALLS = frozenset({
    "AioInit", "AioQueryDeviceName", "AioExit",
    "AioGetAiInputMethod", "AioSetAiInputMethod", "AioGetAiMaxChannels",
    "AioSetAiChannels", "AioGetAiChannels", "AioGetAiRange", "AioSetAiRangeAll", "AioSetAiRange",
    "AioResetAiStatus", "AioResetAiMemory", "AioStartAi", "AioStopAi",
    "AioGetAiStatus", "AioGetAiSamplingCount", "AioGetAiSamplingDataEx",
}) | frozenset(f"Aio{verb}Ai{name}" for name, _, _ in _SETTINGS for verb in ("Get", "Set"))
_active_devices = set()
_device_lock = Lock()


class _CAIOError(SignalInputError):
    def __init__(self, function, code, detail=""):
        self.code = code
        message = _ERROR_MESSAGES.get(code, "driver rejected the operation. See the CAIO error-code list")
        super().__init__(f"CONTEC {function} returned {code}: {message}{detail}")


def _call(sdk, function, *args, accept=(), detail=""):
    if function not in _ALLOWED_CALLS:
        raise SignalInputError(f"CONTEC function {function} is outside the input allowlist")
    entry = getattr(sdk, function, None)
    if not callable(entry):
        raise SignalInputError(f"Installed CONTEC caio.py does not provide {function}")
    code = entry(*args)
    if code != 0 and code not in accept:
        raise _CAIOError(function, code, detail)
    return code


def _registered_devices(sdk, encoding):
    devices = []
    for index in range(1 << (ct.sizeof(ct.c_short) * 8 - 1)):
        name = ct.create_string_buffer(256)
        model = ct.create_string_buffer(256)
        if _call(sdk, "AioQueryDeviceName", index, name, model, accept=(10006,)) == 10006:
            break
        devices.append(dict(name=name.value.decode(encoding, errors="replace"),
                            model=model.value.decode(encoding, errors="replace")))
    return devices


def _range_name(code):
    if code not in _RANGES:
        return f"CAIO range code {code}"
    unit, low, high = _RANGES[code]
    return f"{low:g} to {high:g} {unit} (code {code})"


class _InputTask:
    def __init__(self, sdk, device, encoding, key):
        self.sdk = sdk
        self.key = key
        self.id = ct.c_short()
        self.started = False
        self.restore = []
        code = _call(sdk, "AioInit", device.encode(encoding), ct.byref(self.id), accept=(10000,))
        if code:
            try:
                names = ", ".join(f"{item['name']!r} ({item['model']!r})"
                                  for item in _registered_devices(sdk, encoding)) or "none"
            except SignalInputError as exc:
                names = f"unavailable ({exc})"
            raise _CAIOError("AioInit", code, f" for {device!r}. Registered devices: {names}")

    def call(self, function, *args, **kwargs):
        return _call(self.sdk, function, self.id, *args, **kwargs)

    def get(self, function, *args, kind=ct.c_short):
        value = kind(-1)
        self.call(function, *args, ct.byref(value))
        return value.value

    def _previous_setting(self, name, kind):
        getter = f"AioGetAi{name}"
        if callable(getattr(self.sdk, getter, None)):
            try:
                return self.get(getter, kind=kind)
            except _CAIOError as exc:
                if exc.code != 20001:
                    raise
        return None

    def configure(self, method, count, requested_range, period):
        maximum = self.get("AioGetAiMaxChannels")
        if maximum <= 0:
            raise SignalInputError(f"CONTEC requested {count} channels. Board reports no analog input channels")
        if self.get("AioGetAiStatus", kind=ct.c_long) & (_BUSY | _WAITING_FOR_START):
            raise SignalInputError("CONTEC analog input is already running")
        active = self.get("AioGetAiInputMethod")
        if active not in _METHOD_NAMES:
            raise SignalInputError(f"CONTEC reported an unknown input method {active}")
        previous_count = self.get("AioGetAiChannels")
        if not 1 <= previous_count <= maximum:
            raise SignalInputError("CONTEC reported an invalid active channel count")
        previous_ranges = self.ranges(maximum)
        range_code = next((code for code, bounds in _RANGES.items() if bounds == requested_range), None)
        if range_code is None:
            unit, low, high = requested_range
            raise SignalInputError(f"CONTEC has no CAIO range code for {low:g} to {high:g} {unit}. "
                                   f"Board currently reports {self.describe_ranges(previous_ranges)}")
        settings = [(name, kind, self._previous_setting(name, kind), target) for name, kind, target in _SETTINGS]
        change_method = active != _METHODS[method]
        if not change_method and count > maximum:
            raise SignalInputError(f"CONTEC requested {count} channels. Board reports {maximum} for {method}")

        # 入力方式、チャンネル数、レンジの順に戻す。 / Restore method, channel count and ranges in order.
        if change_method:
            self.restore.append((self._restore_setting, ("InputMethod", ct.c_short, active)))
        if change_method or previous_count != count:
            self.restore.append((self._restore_setting, ("Channels", ct.c_short, previous_count)))
        self.restore.append((self._restore_ranges, (previous_ranges,)))
        self.restore.extend((self._restore_setting, (name, kind, previous))
                            for name, kind, previous, _ in settings if previous is not None)

        if change_method:
            self.call("AioSetAiInputMethod", _METHODS[method],
                      detail=f". Active input method: {_METHOD_NAMES.get(active, active)}")
            active = self.get("AioGetAiInputMethod")
            maximum = self.get("AioGetAiMaxChannels")
        if active != _METHODS[method]:
            raise SignalInputError(f"CONTEC requested {method}. Active input method: {_METHOD_NAMES.get(active, active)}")
        if not 1 <= count <= maximum:
            raise SignalInputError(f"CONTEC requested {count} channels. Board reports {maximum} for {method}")
        if change_method or previous_count != count:
            self.call("AioSetAiChannels", count, detail=f". Board reports up to {maximum} channels for {method}")
        actual = self.get("AioGetAiChannels")
        if actual != count:
            raise SignalInputError(f"CONTEC requested {count} channels. Board configured {actual} (maximum {maximum})")

        active_ranges = self.ranges(count)
        expected_ranges = [range_code] * count
        if active_ranges != expected_ranges:
            self.call("AioSetAiRangeAll", range_code,
                      detail=f". Requested {_range_name(range_code)}. "
                             f"Board currently reports {self.describe_ranges(active_ranges)}")
            active_ranges = self.ranges(count)
        if active_ranges != expected_ranges:
            raise SignalInputError(f"CONTEC requested {_range_name(range_code)}. "
                                   f"Board reports {self.describe_ranges(active_ranges)}")

        # デバイス FIFO、内部クロック、ソフトウェア開始、コマンド停止。
        # Device FIFO, internal clock, software start and command stop.
        for name, _, _, target in settings:
            self.call(f"AioSetAi{name}", period if name == "SamplingClock" else target)
        actual = self.get("AioGetAiSamplingClock", kind=ct.c_float)
        if not math.isfinite(actual) or actual <= 0:
            raise SignalInputError("CONTEC reported an invalid sampling period")
        self.call("AioResetAiStatus")
        self.call("AioResetAiMemory")
        return 1e6 / actual

    def ranges(self, count):
        return [self.get("AioGetAiRange", i) for i in range(count)]

    def _restore_setting(self, name, kind, previous):
        getter = f"AioGetAi{name}"
        if self.get(getter, kind=kind) != previous:
            self.call(f"AioSetAi{name}", previous)
            if self.get(getter, kind=kind) != previous:
                raise SignalInputError(f"CONTEC could not restore {name} to {previous}")

    def _restore_ranges(self, previous):
        current = self.ranges(len(previous))
        if current == previous:
            return
        if len(set(previous)) == 1:
            self.call("AioSetAiRangeAll", previous[0])
        else:
            for index, (old, new) in enumerate(zip(previous, current)):
                if old != new:
                    self.call("AioSetAiRange", index, old)
        if self.ranges(len(previous)) != previous:
            raise SignalInputError("CONTEC could not restore prior analog input ranges")

    @staticmethod
    def describe_ranges(codes):
        return ", ".join(f"ai{i} {_range_name(code)}" for i, code in enumerate(codes))

    def start(self):
        start = monotonic()
        self.call("AioStartAi")
        self.started = True
        return start

    def close(self):
        commands = [(self.call, ("AioStopAi",))] if self.started else []
        commands.extend(self.restore)
        commands.append((self.call, ("AioExit",)))
        errors = []
        try:
            for action, args in commands:
                try:
                    action(*args)
                except Exception as exc:
                    errors.append(exc)
        finally:
            with _device_lock:
                _active_devices.remove(self.key)
        if errors:
            for exc in errors[1:]:
                errors[0].add_note(str(exc))
            raise errors[0]


def _status_fault(status):
    flags = [message for bit, message in _STATUS_FAULTS.items() if status & bit]
    if flags:
        return _Packet(None, None, None, detail=f"CONTEC status 0x{status:08X}: {', '.join(flags)}")
    return None


def _reader(task, size, count, rate, start, device):
    buffer = (ct.c_float * (size * count))()
    rows = np.ctypeslib.as_array(buffer).reshape(size, count)
    clock = _ArrivalClock(rate, start)
    batch = _BufferedBlock(size)
    overflow = remaining = None
    poll_interval = min(_BUFFER_POLL, size / rate)

    def read(stop):
        nonlocal overflow, remaining
        try:
            status = task.get("AioGetAiStatus", kind=ct.c_long)
            if status & (_FAULT_MASK ^ _OVERFLOW):
                return _status_fault(status)
            if status & _OVERFLOW and overflow is None:
                overflow = _status_fault(status)
            if remaining == 0:
                return overflow
            available = task.get("AioGetAiSamplingCount", kind=ct.c_long)
            if available < 0:
                raise SignalInputError("CONTEC returned an invalid FIFO sample count")
            if overflow is not None:
                remaining = available if remaining is None else min(remaining, available)
                available = remaining
            requested = min(available, size)
            draining = overflow is not None or not status & _BUSY
            if batch.ready(available, monotonic()) or (draining and requested):
                samples = ct.c_long(requested)
                rows[:requested].fill(np.nan)
                code = task.call("AioGetAiSamplingDataEx", ct.byref(samples), buffer,
                                 accept=(_FIFO_EMPTY, *_REDUCED_READ))
                arrival = monotonic()
                status = task.get("AioGetAiStatus", kind=ct.c_long)
                if status & (_FAULT_MASK ^ _OVERFLOW):
                    return _status_fault(status)
                if status & _OVERFLOW and overflow is None:
                    overflow = _status_fault(status)
                if code != _FIFO_EMPTY and (samples.value != 0 or code not in _REDUCED_READ):
                    if not 1 <= samples.value <= requested:
                        raise SignalInputError("CONTEC returned an invalid number of scans read")
                    batch.deadline = None
                    packet = clock.packet(rows[:samples.value], arrival, available=available)
                    if remaining is not None:
                        remaining -= samples.value
                    return packet
            if overflow is not None:
                return overflow
            if not status & _BUSY:
                return _Packet(None, None, None, detail=f"CONTEC analog input {device!r} stopped unexpectedly")
        except _CAIOError as exc:
            return _Packet(None, None, None, disconnected=exc.code in _LINK_ERRORS, detail=str(exc))
        stop.wait(poll_interval)
        return _IDLE

    return read


def _claim_task(device):
    if platform not in ("win32", "linux"):
        raise SignalInputError("CONTEC requires API-AIO(WDM) or API-AIO(LNX) on Windows or Linux")
    device = _text(device, "CONTEC device name")
    encoding = "mbcs" if platform == "win32" else "utf-8"
    if len(device.encode(encoding)) >= 256:
        raise ValueError("CONTEC device name must fit in the driver name buffer")
    key = device.casefold() if platform == "win32" else device
    with _device_lock:
        if key in _active_devices:
            raise SignalInputError(f"CONTEC device {device!r} already has an open Fullseye input task")
        _active_devices.add(key)
    try:
        return _InputTask(_require("contec"), device, encoding, key)
    except BaseException:
        with _device_lock:
            _active_devices.remove(key)
        raise


def describe_contec(device=None, *, allow_reconfigure=False, channels=None):
    """List registered names, or inspect settings after authorized initialization.

    登録名を取得する。許可された場合は初期化後の設定を取得する。
    """
    if not isinstance(allow_reconfigure, bool):
        raise ValueError("allow_reconfigure must be a boolean")
    if not allow_reconfigure:
        if device is not None:
            _text(device, "CONTEC device name")
        encoding = "mbcs" if platform == "win32" else "utf-8"
        names = _registered_devices(_require("contec"), encoding)
        channel_names = [dict(name=channel.name, raw_unit=None, raw_range=None, range_code=None)
                         for channel in _channels(channels)] if channels is not None else []
        return dict(device=device, devices=names, input_method=None, active_channel_count=None,
                    channels=channel_names, detail="Channel count, input method and ranges are unknown. "
                    "They require a device handle. AioInit can reset settings and AioExit can stop "
                    "acquisition. Channel names, if supplied, come from the configuration.")

    with closing(_claim_task(device)) as task:
        method = task.get("AioGetAiInputMethod")
        maximum = task.get("AioGetAiMaxChannels")
        count = task.get("AioGetAiChannels") if maximum > 0 else 0
        if not 0 <= count <= maximum:
            raise SignalInputError("CONTEC reported an invalid active or maximum channel count")
        channels = []
        for index, code in enumerate(task.ranges(maximum)):
            unit, low, high = _RANGES.get(code, (None, None, None))
            channels.append(dict(name=f"ai{index}", raw_unit=unit, raw_range=[low, high] if unit else None,
                                 range_code=code))
        return dict(device=device, input_method=_METHOD_NAMES.get(method), active_channel_count=count,
                    channels=channels, detail="Settings after AioInit")


def open_contec(size, *, device, rate_hz, channels, input_method="single-ended", allow_reconfigure=False):
    """Read contiguous AI channels with a shared range and an internal sampling clock.

    連続したアナログ入力チャンネルを共通レンジと内部クロックで読み取る。
    """
    if allow_reconfigure is not True:
        raise SignalInputError("CONTEC acquisition requires allow_reconfigure=true. Initialization can reset "
                               "settings and teardown can stop acquisition. Acquisition clears the board FIFO "
                               "and status. Close other programs first.")
    if not isinstance(input_method, str) or input_method not in _METHODS:
        raise ValueError("CONTEC input_method must be single-ended or differential")
    channels = _channels(channels)
    if size * len(channels) * _BYTES_PER_VALUE > _MAX_RING_BYTES:
        raise ValueError("requested signal block exceeds the sample memory limit")
    ranges = {(channel.raw_unit, *channel.raw_range) for channel in channels}
    if len(ranges) != 1:
        raise ValueError("CONTEC input channels must share one raw unit and range")
    period = ct.c_float(1e6 / _real(rate_hz, "rate_hz", positive=True)).value
    if not math.isfinite(period) or period <= 0:
        raise ValueError("CONTEC sampling period cannot be represented by API-AIO")
    task = _claim_task(device)
    try:
        rate = task.configure(input_method, len(channels), ranges.pop(), period)
        start = task.start()
        return _Driver(channels, rate, "host_monotonic_contec_start_estimate",
                       _reader(task, size, len(channels), rate, start, device), close=task.close, rails=True)
    except BaseException as exc:
        try:
            task.close()
        except Exception as close_error:
            exc.add_note(str(close_error))
        raise
