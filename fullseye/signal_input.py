"""Read-only, channel-labelled signal acquisition. / チャンネル情報付きの読み取り専用信号入力。

Serial, Modbus, NI-DAQmx, sound and CONTEC were tried with stand-ins only, not yet on real hardware.
シリアル・Modbus・NI-DAQmx・音・CONTEC は、代わりの部品でだけ試した。実機では未確認。
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from importlib import import_module
from importlib.machinery import PathFinder
from importlib.util import find_spec
import math
from numbers import Integral, Real
import re
from sys import platform
from threading import TIMEOUT_MAX, Condition, Event, Lock, Thread
from time import monotonic

import numpy as np

__all__ = ["SignalBlock", "SignalChannel", "SignalInputError", "SignalScale", "SignalSource",
           "capabilities", "open_source", "parse_serial_line"]

_MAX_CHANNELS = 64
_MAX_RING_BYTES = 16 * 1024 * 1024
_BYTES_PER_VALUE = 17  # 生値、換算値、範囲外の印 / raw, scaled and overrange arrays
_NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9.-]{0,63}")
_NUMBER = re.compile(rb"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_INDEX = re.compile(rb"0|[1-9][0-9]{0,15}")
_MAX_LINE = 8192
_IDLE = object()


class SignalInputError(RuntimeError):
    """A source or adapter failed. / 入力元またはアダプターの失敗。"""


def _real(value, name, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite number")
    try:
        value = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(value) or (positive and value <= 0):
        raise ValueError(f"{name} must be a finite {'positive ' if positive else ''}number")
    return value


def _integer(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, Integral) or not low <= value <= high:
        raise ValueError(f"{name} must be an integer from {low} to {high}")
    return int(value)


def _timeout(value, name):
    value = _real(value, name, positive=True)
    if value > TIMEOUT_MAX:
        raise ValueError(f"{name} exceeds the platform timeout limit")
    return value


def _range(bounds):
    low, high = (_real(value, "range endpoint") for value in bounds)
    if low >= high:
        raise ValueError("range endpoints must be in increasing order")
    return low, high


def _text(value, name):
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError(f"{name} must be nonempty printable text")
    return value


@dataclass(frozen=True)
class SignalScale:
    """Apply ``raw * gain + offset`` and optionally mark values outside ``valid_range``.

    ``raw * gain + offset`` で換算し、指定した有効入力範囲を外れた値に印を付ける。
    """

    raw_unit: str
    unit: str
    gain: float
    offset: float = 0.0
    valid_range: tuple[float, float] | None = None

    def __post_init__(self):
        _text(self.raw_unit, "raw_unit")
        _text(self.unit, "unit")
        gain = _real(self.gain, "gain")
        if gain == 0:
            raise ValueError("gain must be nonzero")
        object.__setattr__(self, "gain", gain)
        object.__setattr__(self, "offset", _real(self.offset, "offset"))
        if self.valid_range is not None:
            object.__setattr__(self, "valid_range", _range(self.valid_range))

    @classmethod
    def shunt(cls, ohms):
        """Convert V to A using I = V/R. / シャント抵抗の電圧を I = V/R で A に換算する。"""
        return cls("V", "A", 1 / _real(ohms, "shunt resistance", positive=True))

    @classmethod
    def clamp(cls, volts_per_amp):
        """Convert V to A using I = V/(V/A). / クランプの感度 V/A で電圧を割って A にする。"""
        return cls("V", "A", 1 / _real(volts_per_amp, "clamp sensitivity", positive=True))

    @classmethod
    def current_loop(cls, at_4ma, at_20ma, unit, *, raw_unit="mA"):
        """Map the loop endpoints linearly and mark extrapolated samples.

        ループ電流の両端を線形に対応させ、外挿したサンプルに印を付ける。
        """
        if raw_unit not in ("A", "mA"):
            raise ValueError("current loop raw_unit must be A or mA")
        low, high = (4.0, 20.0) if raw_unit == "mA" else (0.004, 0.020)
        start = _real(at_4ma, "4 mA endpoint")
        stop = _real(at_20ma, "20 mA endpoint")
        gain = (stop - start) / (high - low)
        return cls(raw_unit, unit, gain, start - low * gain, (low, high))


@dataclass(frozen=True)
class SignalChannel:
    """Metadata for one column, including its raw range. / 入力範囲を含む列ごとの情報。"""

    name: str
    raw_unit: str
    raw_range: tuple[float, float]
    scale: SignalScale | None = None

    def __post_init__(self):
        if not _NAME.fullmatch(_text(self.name, "channel name")):
            raise ValueError("channel name must be a short ASCII identifier")
        _text(self.raw_unit, "raw unit")
        object.__setattr__(self, "raw_range", _range(self.raw_range))
        if self.scale is not None:
            if not isinstance(self.scale, SignalScale) or self.scale.raw_unit != self.raw_unit:
                raise ValueError("scale input unit must match channel raw unit")
            _range(self.range)

    @property
    def unit(self):
        """Unit of the returned value. / 換算後の単位。"""
        return self.raw_unit if self.scale is None else self.scale.unit

    @property
    def range(self):
        """Raw range transformed into the output unit. / 出力単位に換算した入力範囲。"""
        if self.scale is None:
            return self.raw_range
        return tuple(sorted(x * self.scale.gain + self.scale.offset for x in self.raw_range))


def _channels(channels):
    if not isinstance(channels, (list, tuple)) or not 1 <= len(channels) <= _MAX_CHANNELS:
        raise ValueError(f"channels must be a list or tuple of up to {_MAX_CHANNELS} channels")
    if not all(isinstance(channel, SignalChannel) for channel in channels):
        raise ValueError("each channel must be a SignalChannel")
    if len({channel.name for channel in channels}) != len(channels):
        raise ValueError("channel names must be unique")
    return tuple(channels)


def parse_serial_line(line: bytes, channel_count: int) -> tuple[int, tuple[float, ...]]:
    """Parse ``sample,value,...`` with LF or CRLF and finite ASCII decimals.

    LF/CRLF で終わる厳密な ASCII 行を検証し、サンプル番号と有限な数値を返す。
    """
    count = _integer(channel_count, "channel_count", 1, _MAX_CHANNELS)
    if not isinstance(line, bytes) or len(line) > _MAX_LINE or not line.endswith(b"\n"):
        raise ValueError("expected a bounded, newline-terminated signal row")
    fields = line[:-1].removesuffix(b"\r").split(b",")
    if len(fields) != count + 1 or not _INDEX.fullmatch(fields[0]):
        raise ValueError("signal row must contain a sample index and one value per channel")
    if not all(_NUMBER.fullmatch(field) for field in fields[1:]):
        raise ValueError("signal row contains an invalid decimal")
    return int(fields[0]), tuple(_real(float(field), "sample value") for field in fields[1:])


@dataclass(frozen=True)
class SignalBlock:
    """Read-only arrays shaped ``(samples, channels)``, metadata and loss since the prior block.

    読み取り専用のサンプル×チャンネル配列、測定情報、前回からの取りこぼしを保持する。
    """

    source: str
    channels: tuple[SignalChannel, ...]
    rate_hz: float
    start_time: float | None
    clock_source: str
    raw: np.ndarray
    values: np.ndarray
    overrange: np.ndarray
    lost_samples: int | None = 0
    dropped_samples: int = 0
    disconnected: bool = False
    detail: str | None = None


@dataclass(frozen=True)
class _TimedSignalBlock(SignalBlock):
    """Live clock observations. / ライブ入力の時刻推定情報。"""

    clock_error_s: float | None = None
    nominal_rate_hz: float | None = None


@dataclass
class _Packet:
    values: object
    start: float | None
    lost: int | None = 0
    disconnected: bool = False
    detail: str | None = None
    timing_rate: float | None = None
    clock_error_s: float | None = None


def _sum_loss(left, right):
    return None if left is None or right is None else left + right


class SignalSource:
    """A single-reader source with a bounded ring and a worker that owns the device.

    固定長リングと機器を所有するワーカーを持つ単一読み手の入力。open_source で作成する。
    """

    def __init__(self, source, factory, block_samples, ring_blocks, open_timeout):
        self._source = source
        self._block_samples = block_samples
        self._ring = deque(maxlen=ring_blocks)
        self._condition = Condition()
        self._reader = Lock()
        self._stop = Event()
        self._ready = Event()
        self._requested = False
        self._done = False
        self._error = None
        self._open_error = None
        self._close_error = None
        self._read_diagnostic = None
        self._dropped = self._lost = 0
        self._cancelled = 0
        self._thread = Thread(target=self._run, args=(factory,), name="fullseye-signal", daemon=True)
        self._thread.start()
        try:
            if not self._ready.wait(open_timeout):
                raise TimeoutError(f"timed out opening signal source {source}")
            if self._open_error is not None:
                raise self._open_error
        except BaseException:
            self._stop.set()
            with self._condition:
                self._condition.notify_all()
            raise

    def _run(self, factory):
        driver = None
        try:
            driver = factory()
            self._channels = _channels(driver.channels)
            self._rate = _real(driver.rate, "rate_hz", positive=True)
            self._clock = driver.clock
            self._read_diagnostic = getattr(driver, "read_diagnostic", None)
            if (self._block_samples * self._ring.maxlen * len(self._channels)
                    * _BYTES_PER_VALUE > _MAX_RING_BYTES):
                raise ValueError("requested signal ring exceeds its sample memory limit")
            self._ready.set()
            self._produce(driver)
        except (ValueError, TypeError, SignalInputError, OSError) as exc:
            self._error = exc
        except Exception as exc:
            self._error = SignalInputError(f"signal source {self._source} failed: {type(exc).__name__}")
        finally:
            # 読み手に先に通知する。close が止まっても読み取りは終わる。
            # Notify the reader before teardown, which can itself block in a driver.
            with self._condition:
                if self._stop.is_set() and driver is not None:
                    self._cancelled += getattr(driver, "cancel_pending", lambda: 0)()
                self._done = True
                if not self._ready.is_set():
                    self._open_error = self._error
                self._ready.set()
                self._condition.notify_all()
            if driver is not None:
                try:
                    driver.close()
                except SignalInputError as exc:
                    self._close_error = exc
                except Exception as exc:
                    self._close_error = SignalInputError(
                        f"signal source {self._source} could not close: {type(exc).__name__}")

    def _produce(self, driver):
        while True:
            with self._condition:
                self._condition.wait_for(lambda: driver.live or self._requested or self._stop.is_set())
                if self._stop.is_set():
                    return
            packet = driver.read(self._stop)
            if packet is _IDLE:
                continue
            if packet is None:
                return
            block = self._make_block(packet, driver.rails)
            with self._condition:
                if self._stop.is_set():
                    self._cancelled += len(block.raw)
                    return
                if len(self._ring) == self._ring.maxlen:
                    evicted = self._ring.popleft()
                    self._dropped += len(evicted.raw)
                    self._lost = _sum_loss(self._lost, evicted.lost_samples)
                self._ring.append(block)
                self._requested = False
                self._condition.notify_all()
            if packet.disconnected or (packet.start is None and packet.detail):
                return

    def _make_block(self, packet, rails):
        shape = (0, len(self._channels))
        raw = (np.empty(shape) if packet.values is None else
               np.array(packet.values, dtype=np.float64, copy=True, order="C"))
        if (raw.ndim != 2 or raw.shape[1] != shape[1] or len(raw) > self._block_samples
                or not np.isfinite(raw).all() or bool(len(raw)) != (packet.start is not None)):
            raise SignalInputError("signal source returned an invalid sample block")
        values = raw.copy()
        overrange = np.empty(raw.shape, dtype=bool)
        for i, channel in enumerate(self._channels):
            column = raw[:, i]
            low, high = channel.raw_range
            mask = (column <= low) | (column >= high) if rails else (column < low) | (column > high)
            if channel.scale is not None:
                scale = channel.scale
                with np.errstate(over="ignore", invalid="ignore"):
                    values[:, i] = column * scale.gain + scale.offset
                if scale.valid_range is not None:
                    low, high = scale.valid_range
                    mask |= (column < low) | (column > high)
            overrange[:, i] = mask
        if not np.isfinite(values).all():
            raise SignalInputError("signal conversion produced a non-finite value")
        for array in (raw, values, overrange):
            array.setflags(write=False)
        start = None if packet.start is None else _real(packet.start, "start time")
        rate = self._rate if packet.timing_rate is None else packet.timing_rate
        args = (self._source, self._channels, rate, start,
                self._clock if start is not None else "unavailable", raw, values, overrange, packet.lost)
        options = dict(disconnected=packet.disconnected, detail=packet.detail)
        if packet.clock_error_s is not None:
            return _TimedSignalBlock(*args, **options, clock_error_s=packet.clock_error_s,
                                     nominal_rate_hz=self._rate if rate != self._rate else None)
        return SignalBlock(*args, **options)

    def list_channels(self) -> tuple[SignalChannel, ...]:
        """Return channels in array-column order. / 配列の列順にチャンネル情報を返す。"""
        return self._channels

    @property
    def cancelled_samples(self) -> int:
        """Count acquired samples discarded by close, final after teardown.

        終了時に破棄した取得済みサンプル数。ワーカーの終了後に確定する。
        """
        with self._condition:
            return self._cancelled

    def read(self, *, timeout=1.0) -> SignalBlock | None:
        """Wait up to ``timeout`` seconds, return a block or None at EOF, or raise TimeoutError.

        指定秒数まで待ってブロックを返す。終端では None、時間切れでは TimeoutError。
        """
        deadline = monotonic() + _timeout(timeout, "timeout")
        if not self._reader.acquire(blocking=False):
            raise SignalInputError("signal source supports only one reader at a time")
        try:
            with self._condition:
                if self._stop.is_set():
                    raise SignalInputError("signal source is closed")
                if not self._ring and not self._done:
                    self._requested = True
                    self._condition.notify_all()
                    self._condition.wait_for(
                        lambda: self._ring or self._done or self._stop.is_set(),
                        timeout=max(0.0, deadline - monotonic()),
                    )
                if self._stop.is_set():
                    raise SignalInputError("signal source is closed")
                if self._ring:
                    block = self._ring.popleft()
                    if self._dropped or self._lost != 0:
                        block = replace(block, dropped_samples=self._dropped,
                                        lost_samples=_sum_loss(self._lost, block.lost_samples))
                        self._dropped = self._lost = 0
                    return block
                if self._done:
                    if self._error is not None:
                        raise self._error.with_traceback(None)
                    return None
                message = f"timed out reading signal source {self._source}"
                if self._read_diagnostic is not None and (detail := self._read_diagnostic()):
                    message += f". {detail}"
                raise TimeoutError(message)
        finally:
            self._reader.release()

    def stream(self, *, timeout, read_timeout=1.0):
        """Yield blocks with a total deadline and a per-read stall limit, both in seconds.

        全体と各読み取りの待ち時間を秒で制限し、ブロックを順に返す。
        """
        deadline = monotonic() + _timeout(timeout, "stream timeout")
        limit = _timeout(read_timeout, "read_timeout")
        while (remaining := deadline - monotonic()) > 0:
            try:
                block = self.read(timeout=min(remaining, limit))
            except TimeoutError:
                if (monotonic() >= deadline
                        and not (self._read_diagnostic is not None and self._read_diagnostic(startup_only=True))):
                    return
                raise
            if block is None:
                return
            yield block

    def close(self, *, timeout=1.0):
        """Stop reads and wait at most ``timeout`` seconds for driver cleanup.

        読み取りを止め、ドライバーの終了を指定秒数まで待つ。
        """
        limit = _timeout(timeout, "close timeout")
        with self._condition:
            self._stop.set()
            self._cancelled += sum(len(block.raw) for block in self._ring)
            self._ring.clear()
            self._condition.notify_all()
        self._thread.join(limit)
        if self._thread.is_alive():
            raise TimeoutError(f"timed out closing signal source {self._source}")
        if self._close_error is not None:
            raise self._close_error

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            self.close()
        except (TimeoutError, SignalInputError) as close_error:
            if exc is None:
                raise
            exc.add_note(str(close_error))


@dataclass(frozen=True)
class _Backend:
    opener: str | None
    packages: tuple[tuple[str, str], ...] = ()
    driver: str | None = None
    platforms: tuple[str, ...] = ()
    limits: str | None = None


_BACKENDS = {
    "simulated": _Backend("simulated"),
    "replay": _Backend("replay"),
    "serial": _Backend("serial", (("serial", "pyserial"),),
                       limits="Prepare values before sending the whole row. A long gap within a row discards it. "
                              "Valid-looking corruption may escape detection. A confirmed lower count ends capture."),
    "modbus": _Backend("modbus", limits="RTU frame settling can limit fast polls. Repeated pySerial timeout changes "
                                      "can reconfigure the port. Same-signature late RTU replies are indistinguishable."),
    "sound": _Backend("sound", (("sounddevice", "sounddevice"),), "PortAudio",
                      limits="Inputs may be AC-coupled. Voltage requires calibration. Timestamps are host estimates."),
    "ni-daqmx": _Backend("ni_daqmx", (("nidaqmx", "nidaqmx"),), "NI-DAQmx driver",
                         limits="Timestamps are host estimates. Check device wiring, input mode and ranges."),
    "contec": _Backend("contec", (("caio", "caio.py"),),
                       "CONTEC API-AIO(WDM) or API-AIO(LNX)", ("win32", "linux"),
                       limits="After a delayed stop or USB disconnect, settings restoration can fail and close can raise. "
                              "Unread loss reports are unavailable after close."),
    "interface": _Backend(None, driver="Interface Corporation GPC-3100 (Windows) or GPG-3100 (Linux)"),
    "picoscope": _Backend(None, (("picosdk", "picosdk"),), "PicoSDK driver"),
    "mcc": _Backend(None, (("mcculw", "mcculw"), ("uldaq", "uldaq")), "MCC Universal Library"),
    "labjack": _Backend(None, (("labjack.ljm", "labjack-ljm"),), "LabJack LJM"),
    "scpi": _Backend(None, (("pyvisa", "PyVISA"),), "VISA implementation"),
}


def capabilities() -> list[dict]:
    """List adapters and discoverable SDKs without importing them or probing devices.

    SDK の読み込みや機器の探索をせず、実装と SDK の検出可否を一覧にする。
    """
    def installed(module):
        try:
            parent, _, child = module.partition(".")
            spec = find_spec(parent)
            if child and spec and spec.submodule_search_locations is not None:
                return PathFinder.find_spec(module, spec.submodule_search_locations) is not None
            return bool(spec and not child)
        except (ImportError, ValueError):
            return False

    cards = []
    for name, backend in _BACKENDS.items():
        card = dict(name=name, implemented=backend.opener is not None,
                    available=(not backend.platforms or platform in backend.platforms) and (
                        any(installed(m) for m, _ in backend.packages) if backend.packages else backend.driver is None),
                    tested_on_real_hardware=False, packages=[p for _, p in backend.packages], driver=backend.driver)
        if backend.limits is not None:
            card.update(validation="Not yet tried on real hardware / 実機では未確認", limits=backend.limits)
        cards.append(card)
    return cards


def _require(name):
    backend = _BACKENDS[name]
    module, package = backend.packages[0]
    try:
        return import_module(module)
    except (ImportError, OSError) as exc:
        extra = f" and {backend.driver}" if backend.driver else ""
        raise SignalInputError(f"signal source {name} needs {package}{extra}") from exc


def open_source(name: str, *, block_samples=None, ring_blocks=None, open_timeout=2.0, **options) -> SignalSource:
    """Open a named read-only source. Options are specific to the adapter.

    名前で読み取り専用の入力を開く。アダプターごとの設定はガイドを参照。
    """
    _text(name, "source name")
    if name not in _BACKENDS:
        raise ValueError(f"unknown signal source {name!r}. Choose from {', '.join(_BACKENDS)}")
    backend = _BACKENDS[name]
    if backend.opener is None:
        packages = " or ".join(p for _, p in backend.packages)
        sdk = f"{packages} with {backend.driver}" if packages else backend.driver
        raise SignalInputError(f"signal source {name} is not implemented. Use {sdk}")
    if backend.platforms and platform not in backend.platforms:
        raise SignalInputError(f"signal source {name} requires {backend.driver} on Windows or Linux")
    buffered = name in ("sound", "ni-daqmx", "contec")
    rate = _real(options["rate_hz"], "rate_hz", positive=True) if buffered and "rate_hz" in options else 0
    if ring_blocks is None:
        ring_blocks = 16 if rate > 128 / 0.04 else 8
    ring_blocks = _integer(ring_blocks, "ring_blocks", 1, 1024)
    if block_samples is None:
        block_samples = 128
        if buffered:
            metadata = options.get("channels")
            count = len(_channels(metadata)) if metadata is not None else _integer(
                options.get("channel_count", 1), "channel_count", 1, _MAX_CHANNELS)
            ceiling = _MAX_RING_BYTES // (_BYTES_PER_VALUE * ring_blocks * count)
            # 高速入力の適度なバッチ化。 / Batch high-rate input within the ring memory budget.
            block_samples = min(ceiling, max(128, math.ceil(min(4096, rate * 0.04))))
    block_samples = _integer(block_samples, "block_samples", 1, _MAX_RING_BYTES // _BYTES_PER_VALUE)
    open_timeout = _timeout(open_timeout, "open_timeout")
    if block_samples * ring_blocks * _BYTES_PER_VALUE > _MAX_RING_BYTES:
        raise ValueError("requested signal ring exceeds its sample memory limit")
    from . import _signal_sources

    opener = getattr(_signal_sources, backend.opener)
    return SignalSource(name, lambda: opener(block_samples, **options), block_samples, ring_blocks,
                        open_timeout)
