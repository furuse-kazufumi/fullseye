"""CONTEC API-AIO device-buffer input. / CONTEC API-AIO のデバイスバッファ入力。"""
from __future__ import annotations

import ctypes as ct
import math
from sys import platform
from threading import Lock
from time import monotonic

import numpy as np

from ._signal_sources import _BUFFER_POLL, _Driver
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
_FIFO_EMPTY = 21885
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

# 入力タスクに必要な関数だけを呼び出す。 / Restrict SDK calls to the input task.
_ALLOWED_CALLS = frozenset({
    "AioInit", "AioQueryDeviceName", "AioExit",
    "AioGetAiInputMethod", "AioSetAiInputMethod", "AioGetAiMaxChannels",
    "AioSetAiChannels", "AioGetAiChannels", "AioGetAiRange", "AioSetAiRangeAll",
    "AioSetAiTransferMode", "AioSetAiMemoryType", "AioSetAiStartTrigger", "AioSetAiStopTrigger",
    "AioSetAiClockType", "AioSetAiSamplingClock", "AioGetAiSamplingClock",
    "AioResetAiStatus", "AioResetAiMemory", "AioStartAi", "AioStopAi",
    "AioGetAiStatus", "AioGetAiSamplingCount", "AioGetAiSamplingDataEx",
})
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
        devices.append(f"{name.value.decode(encoding, errors='replace')!r} "
                       f"({model.value.decode(encoding, errors='replace')!r})")
    return ", ".join(devices) or "none"


def _range_name(code):
    if code not in _RANGES:
        return f"CAIO range code {code}"
    unit, low, high = _RANGES[code]
    return f"{low:g} to {high:g} {unit} (code {code})"


class _InputTask:
    def __init__(self, sdk, device, encoding):
        self.sdk = sdk
        self.id = ct.c_short()
        self.started = False
        code = _call(sdk, "AioInit", device.encode(encoding), ct.byref(self.id), accept=(10000,))
        if code:
            try:
                names = _registered_devices(sdk, encoding)
            except SignalInputError as exc:
                names = f"unavailable ({exc})"
            raise _CAIOError("AioInit", code, f" for {device!r}. Registered devices: {names}")

    def call(self, function, *args, **kwargs):
        return _call(self.sdk, function, self.id, *args, **kwargs)

    def get(self, function, *args, kind=ct.c_short):
        value = kind(-1)
        self.call(function, *args, ct.byref(value))
        return value.value

    def configure(self, method, count, requested_range, period):
        maximum = self.get("AioGetAiMaxChannels")
        if maximum == 0:
            raise SignalInputError(f"CONTEC requested {count} channels. Board reports no analog input channels")
        if self.get("AioGetAiStatus", kind=ct.c_long) & _BUSY:
            raise SignalInputError("CONTEC analog input is already running")
        active = self.get("AioGetAiInputMethod")
        if active != _METHODS[method]:
            self.call("AioSetAiInputMethod", _METHODS[method],
                      detail=f". Active input method: {_METHOD_NAMES.get(active, active)}")
            active = self.get("AioGetAiInputMethod")
            maximum = self.get("AioGetAiMaxChannels")
        if active != _METHODS[method]:
            raise SignalInputError(f"CONTEC requested {method}. Active input method: {_METHOD_NAMES.get(active, active)}")
        if not 1 <= count <= maximum:
            raise SignalInputError(f"CONTEC requested {count} channels. Board reports {maximum} for {method}")
        self.call("AioSetAiChannels", count, detail=f". Board reports up to {maximum} channels for {method}")
        actual = self.get("AioGetAiChannels")
        if actual != count:
            raise SignalInputError(f"CONTEC requested {count} channels. Board configured {actual} (maximum {maximum})")

        active_ranges = self.ranges(count)
        range_code = next((code for code, bounds in _RANGES.items() if bounds == requested_range), None)
        if range_code is None:
            unit, low, high = requested_range
            raise SignalInputError(f"CONTEC has no CAIO range code for {low:g} to {high:g} {unit}. "
                                   f"Board currently reports {self.describe_ranges(active_ranges)}")
        expected_ranges = [range_code] * count
        if active_ranges != expected_ranges:
            self.call("AioSetAiRangeAll", range_code,
                      detail=f". Requested {_range_name(range_code)}. "
                             f"Board currently reports {self.describe_ranges(active_ranges)}")
            active_ranges = self.ranges(count)
        if active_ranges != expected_ranges:
            raise SignalInputError(f"CONTEC requested {_range_name(range_code)}. "
                                   f"Board reports {self.describe_ranges(active_ranges)}")

        self.call("AioSetAiTransferMode", 0)  # デバイスバッファ / device buffer
        self.call("AioSetAiMemoryType", 0)  # 先入れ先出し / FIFO
        self.call("AioSetAiClockType", 0)  # 内部クロック / internal clock
        self.call("AioSetAiSamplingClock", period)
        actual = self.get("AioGetAiSamplingClock", kind=ct.c_float)
        if not math.isfinite(actual) or actual <= 0:
            raise SignalInputError("CONTEC reported an invalid sampling period")
        self.call("AioSetAiStartTrigger", 0)  # ソフトウェア開始 / software start
        self.call("AioSetAiStopTrigger", 4)  # コマンド停止 / stop by command
        self.call("AioResetAiStatus")
        self.call("AioResetAiMemory")
        return 1e6 / actual

    def ranges(self, count):
        return [self.get("AioGetAiRange", i) for i in range(count)]

    @staticmethod
    def describe_ranges(codes):
        return ", ".join(f"ai{i} {_range_name(code)}" for i, code in enumerate(codes))

    def start(self):
        start = monotonic()
        self.call("AioStartAi")
        self.started = True
        return start

    def close(self):
        error = None
        try:
            if self.started:
                self.call("AioStopAi")
        except Exception as exc:
            error = exc
        try:
            self.call("AioExit")
        except Exception as exc:
            if error is None:
                raise
            error.add_note(str(exc))
        if error is not None:
            raise error


def _status_fault(status):
    flags = [message for bit, message in _STATUS_FAULTS.items() if status & bit]
    if flags:
        return _Packet(None, None, None, detail=f"CONTEC status 0x{status:08X}: {', '.join(flags)}")
    return None


def _reader(task, size, count, rate, start, device):
    buffer = (ct.c_float * (size * count))()
    rows = np.ctypeslib.as_array(buffer).reshape(size, count)
    index = 0
    poll_interval = min(_BUFFER_POLL, size / rate)

    def read(stop):
        nonlocal index
        try:
            status = task.get("AioGetAiStatus", kind=ct.c_long)
            if fault := _status_fault(status):
                return fault
            available = task.get("AioGetAiSamplingCount", kind=ct.c_long)
            if available < 0:
                raise SignalInputError("CONTEC returned an invalid FIFO sample count")
            requested = min(available, size)
            if requested:
                samples = ct.c_long(requested)
                rows[:requested].fill(np.nan)
                code = task.call("AioGetAiSamplingDataEx", ct.byref(samples), buffer, accept=(_FIFO_EMPTY,))
                status = task.get("AioGetAiStatus", kind=ct.c_long)
                if fault := _status_fault(status):
                    return fault
                if code != _FIFO_EMPTY:
                    if not 1 <= samples.value <= requested:
                        raise SignalInputError("CONTEC returned an invalid number of scans read")
                    packet = _Packet(rows[:samples.value], start + index / rate)
                    index += samples.value
                    return packet
            if not status & _BUSY:
                return _Packet(None, None, None, detail=f"CONTEC analog input {device!r} stopped unexpectedly")
        except _CAIOError as exc:
            return _Packet(None, None, None, disconnected=exc.code in _LINK_ERRORS, detail=str(exc))
        stop.wait(poll_interval)
        return _IDLE

    return read


def open_contec(size, *, device, rate_hz, channels, input_method="single-ended"):
    """Read contiguous AI channels with a shared range and an internal sampling clock.

    連続したアナログ入力チャンネルを共通レンジと内部クロックで読み取る。
    """
    device = _text(device, "CONTEC device name")
    encoding = "mbcs" if platform == "win32" else "utf-8"
    if len(device.encode(encoding)) >= 256:
        raise ValueError("CONTEC device name must fit in the driver name buffer")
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
    key = device.casefold() if platform == "win32" else device
    with _device_lock:
        if key in _active_devices:
            raise SignalInputError(f"CONTEC device {device!r} already has an open Fullseye input task")
        _active_devices.add(key)
    task = None

    def close():
        try:
            if task is not None:
                task.close()
        finally:
            with _device_lock:
                _active_devices.remove(key)

    try:
        task = _InputTask(_require("contec"), device, encoding)
        rate = task.configure(input_method, len(channels), ranges.pop(), period)
        start = task.start()
        return _Driver(channels, rate, "host_monotonic_contec_start_estimate",
                       _reader(task, size, len(channels), rate, start, device), close=close, rails=True)
    except Exception as exc:
        try:
            close()
        except Exception as close_error:
            exc.add_note(str(close_error))
        raise
