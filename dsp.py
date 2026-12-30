"""dsp.py — 1-D signal / acoustic / vibration processing (beyond images).

HALCON is 2-D/3-D imaging only; Fullseye also handles **1-D signals** — audio,
acoustic emission, vibration — for NDT, predictive maintenance and audio anomaly
detection. A genuine differentiator: acquire a waveform, run the same
design→measure→decide→signal-the-line loop the image side uses.

Core is numpy + scipy (already required). WAV I/O uses the stdlib ``wave`` module
(native, no deps); other audio formats come through the optional ``soundfile``
extra. Signals are float64 in ``[-1, 1]`` and must be **finite** — a NaN / Inf
sample is refused with ``ValueError`` (fail-closed, as in volops / complexops /
specops) instead of quietly turning every downstream feature into NaN.

    import fullseye
    x, rate = fullseye.read_wav("knock.wav")
    f, mag = fullseye.spectrum(x, rate)          # where is the energy?
    amp = mag * (2.0 / len(x))                   # ...and how much: see spectrum()
    feats = fullseye.signal_features(x, rate)    # rms / zcr / centroid / peak_freq …
    ok = feats["peak_freq"] < 4000               # a simple acoustic verdict
"""
from __future__ import annotations

import math
import os
import re
import struct
import wave
from collections import defaultdict, deque
from functools import lru_cache

import numpy as np
from backend_safe import require_int_param, require_positive_finite

__all__ = [
    "read_wav", "write_wav", "read_audio", "read_wav_channels",
    "spectrum", "spectrogram", "spectrogram_calibrated", "bandpass", "lowpass", "highpass",
    "envelope", "rms", "zero_crossing_rate", "find_peaks", "peak_subbin",
    "resample", "signal_features", "point_spectrum", "signal_level_intervals",
    # 2-D で入れた族の 1 次元版(局所標準偏差・量子化・圧伸)。
    # mu 則はもともと 1 次元(G.711)の技術なので、次元を揃える意味が大きい。
    "local_std", "quantize", "companding_mu_law",
]


def signal_level_intervals(pairs, *, lower: float | None = None, upper: float | None = None,
                           min_duration: float = 0.0, max_gap: float = 0.0,
                           drop_short_first: bool = False, noise_level_db: float | None = None,
                           quiet_span_s: tuple[float, float] | None = None):
    """Find intervals where a sampled level crosses a lower or upper limit.

    時刻とレベルの対から、下限未満・上限超過の区間を測る。

    Pass (seconds, level) pairs in strictly increasing time order. The level
    at row i holds over [time[i], time[i+1]). The last time closes the record.
    Use at least one limit. Comparisons are strict; equality is in range.
    Merge same-direction runs across in-range gaps <= max_gap seconds, then
    discard runs shorter than min_duration seconds. The inclusive limits allow
    rounding of decimal timestamps: the tolerance is float64 epsilon times
    the larger absolute endpoint in seconds. A zero gap allows no bridging.
    With drop_short_first=True, discard short excursions before merging.
    Measure the gap between the surviving endpoints, including any discarded
    excursions inside it. An opposite excursion always breaks the merge.
    On a slow rise, the start is the timestamp of the first retained sample
    strictly above the upper threshold. There is no interpolation.

    For dB levels, optionally pass noise_level_db in the same reference or give
    quiet_span_s=(start, end) inside the record to estimate the noise Leq.
    These options are mutually exclusive and add above_noise_db (interval Leq
    minus noise Leq), uncertain (less than 3 dB above noise), and noise_level_db.
    Leq weights power by time and includes bridged gaps. The flag describes
    separation from the supplied background, independent of excursion direction.

    Returns parallel columns start, end, duration (seconds), direction
    (+1 above, -1 below), peak (maximum above or minimum below), and mean
    (time-weighted arithmetic mean including bridged gaps). Output levels
    retain input units; averaging dB here does not compute Leq. No events
    gives empty columns. Raises ValueError for invalid pairs, limits or times.
    標本値を次の時刻まで保持し、最終時刻を観測終了とする。閾値と同値は範囲内。
    通常は同方向の区間を結合してから継続時間を判定する。drop_short_first で順序を逆にできる。
    緩やかな立ち上がりでも、採用された区間で最初に上限を超える標本時刻を開始とする。
    時間の境界では両端の絶対値の最大値に float64 の機械イプシロンを掛けた許容差を使う。
    平均には結合した隙間も含む。dB 入力の平均はエネルギー平均ではない。
    雑音レベルまたは静穏区間を指定した場合は、等価レベルの差が 3 dB 未満なら不確かとする。
    """
    from acoustics import _finite_scalar, _nonneg
    from reprconv import _n2

    columns = pairs if isinstance(pairs, tuple) and len(pairs) == 2 else (pairs,)
    if any(np.ma.is_masked(column) or np.iscomplexobj(column) for column in columns):
        raise ValueError("signal_level_intervals: pairs must contain unmasked real values")
    data = _n2(pairs, "signal_level_intervals pairs")
    if data.shape[0] < 2:
        raise ValueError("signal_level_intervals: need at least two finite (time, level) pairs")
    times = data[:, 0]
    levels = data[:-1, 1]
    with np.errstate(over="ignore"):
        widths = np.diff(times)
        span = times[-1] - times[0]
    if not np.isfinite(span) or np.any(widths <= 0):
        raise ValueError("signal_level_intervals: times must strictly increase over a finite span")
    minimum = _nonneg(min_duration, "min_duration")
    gap = _nonneg(max_gap, "max_gap")
    lo = -np.inf if lower is None else _finite_scalar(lower, "lower")
    hi = np.inf if upper is None else _finite_scalar(upper, "upper")
    if (lower is None and upper is None) or lo >= hi:
        raise ValueError("signal_level_intervals: supply a lower or upper limit with lower < upper")
    if not isinstance(drop_short_first, (bool, np.bool_)):
        raise ValueError("drop_short_first must be boolean")
    if noise_level_db is not None and quiet_span_s is not None:
        raise ValueError("Supply noise_level_db or quiet_span_s, not both")
    noise = None if noise_level_db is None else _finite_scalar(noise_level_db, "noise_level_db")
    if quiet_span_s is not None:
        try:
            quiet_start, quiet_end = quiet_span_s
        except (ValueError, TypeError):
            raise ValueError("quiet_span_s must contain a start and end time") from None
        quiet_start = _finite_scalar(quiet_start, "quiet start")
        quiet_end = _finite_scalar(quiet_end, "quiet end")
        if not times[0] <= quiet_start < quiet_end <= times[-1]:
            raise ValueError("quiet_span_s must lie inside the record and have positive duration")
        first = np.searchsorted(times, quiet_start, side="right") - 1
        last = np.searchsorted(times, quiet_end)
        quiet_widths = np.minimum(times[first + 1:last + 1], quiet_end) - np.maximum(
            times[first:last], quiet_start)
        noise = _interval_leq(levels[first:last], quiet_widths, quiet_end - quiet_start)
    states = (levels > hi).astype(np.int8) - (levels < lo).astype(np.int8)
    edges = np.r_[0, np.flatnonzero(states[1:] != states[:-1]) + 1, states.size]
    active = states[edges[:-1]] != 0
    starts, ends = edges[:-1][active], edges[1:][active]

    # Save barriers before dropping short runs. / 短区間を落とす前に逆方向の境界を記録する。
    directions = states[starts]
    epsilon = np.finfo(np.float64).eps
    groups = np.cumsum(np.r_[True, directions[1:] != directions[:-1]])[:starts.size]
    if drop_short_first:
        tolerance = epsilon * np.maximum(np.abs(times[starts]), np.abs(times[ends]))
        keep = minimum - (times[ends] - times[starts]) <= tolerance
        starts, ends, groups = starts[keep], ends[keep], groups[keep]
    gap_start, gap_end = times[ends[:-1]], times[starts[1:]]
    gap_tolerance = epsilon * np.maximum(np.abs(gap_start), np.abs(gap_end)) if gap else 0.0
    merge = (groups[1:] == groups[:-1]) & (gap_end - gap_start - gap <= gap_tolerance)
    cuts = np.flatnonzero(~merge) + 1
    if starts.size:
        starts, ends = starts[np.r_[0, cuts]], ends[np.r_[cuts - 1, starts.size - 1]]
    durations = times[ends] - times[starts]
    duration_tolerance = epsilon * np.maximum(np.abs(times[starts]), np.abs(times[ends]))
    keep = minimum - durations <= duration_tolerance
    starts, ends, durations = starts[keep], ends[keep], durations[keep]
    direction = states[starts]
    peaks, means = np.empty(starts.size), np.empty(starts.size)
    above_noise = np.empty(starts.size) if noise is not None else None
    for i, (start, end, sign, duration) in enumerate(zip(starts, ends, direction, durations, strict=True)):
        y = levels[start:end]
        peaks[i] = y.max() if sign > 0 else y.min()
        scale = float(np.max(np.abs(y)))
        if scale:
            normalized = np.dot(y / scale, widths[start:end] / duration)
            means[i] = np.clip(normalized, -1, 1) * scale
        else:
            means[i] = 0.0
        if above_noise is not None:
            above_noise[i] = float(_interval_leq(y, widths[start:end], duration)) - noise
    result = dict(start=times[starts], end=times[ends], duration=durations, direction=direction,
                  peak=peaks, mean=means)
    if above_noise is not None:
        if not np.all(np.isfinite(above_noise)):
            raise ValueError("Noise separation is outside the numeric range")
        result.update(above_noise_db=above_noise, uncertain=above_noise < 3.0, noise_level_db=noise)
    return result


def _interval_leq(levels, widths, duration):
    """Average dB levels in power over time. / dB レベルを時間加重の電力平均にする。"""
    peak = float(np.max(levels))
    if levels.min() == peak:
        return peak
    with np.errstate(over="ignore", under="ignore", divide="ignore"):
        # Work in log power to retain very short cells. / 短い区間も対数電力のまま合算する。
        natural_per_db = np.log(10) / 10
        relative = (levels - peak) * natural_per_db + np.log(widths)
        correction = (np.logaddexp.reduce(relative) - np.log(duration)) / natural_per_db
    return peak + min(0.0, correction)


def _require_finite(x, name: str = "signal") -> np.ndarray:
    """Coerce to a float64 array and reject any NaN / Inf.

    One poisoned sample spreads across the whole spectrum through the FFT, so the
    1-D layer refuses it up front rather than emitting NaN/Inf features that look
    like measurements. Empty signals are allowed (they are the documented
    zero-feature case).

    Shape: a 1-D signal, or a column/row vector ``(N,1)`` / ``(1,N)`` (the usual
    shape from CSV loaders) which is flattened. Any other multi-dimensional input
    raises ``ValueError`` — before 2026-09-02 an ``(N,1)`` column went through
    ``rfft`` row by row and silently produced a "spectrum" of per-sample |x|."""
    if x is None:
        raise TypeError("%s is None — pass a 1-D array of samples" % name)
    if np.iscomplexobj(x):
        raise ValueError("%s must be real-valued; complex samples are not supported" % name)
    a = np.asarray(x, np.float64)
    if a.ndim > 1:
        if sum(1 for s in a.shape if s != 1) > 1:
            raise ValueError("%s: expected a 1-D signal (or an (N,1)/(1,N) vector), got shape %s"
                             % (name, a.shape))
        a = a.ravel()
    elif a.ndim == 0:
        a = a.ravel()
    if a.size and not np.isfinite(a).all():
        n = int((~np.isfinite(a)).sum())
        raise ValueError("%s has %d non-finite sample(s) (NaN/Inf) — refusing" % (name, n))
    return a


def _positive_int(value, name: str) -> int:
    """Validate a positive integer window parameter without truncating floats."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError("%s must be a positive integer, got %r" % (name, value))
    value = int(value)
    if value < 1:
        raise ValueError("%s must be a positive integer, got %r" % (name, value))
    return value


def _wav_rate(value) -> int:
    """Validate a finite positive WAV rate while retaining legacy truncation."""
    if isinstance(value, (bool, np.bool_)):
        raise ValueError("rate must be a positive number, got %r" % (value,))
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("rate must be a positive number, got %r" % (value,)) from None
    if not np.isfinite(numeric) or numeric <= 0:
        raise ValueError("rate must be a positive number, got %r" % (value,))
    return int(numeric)


# --------------------------------------------------------------------------- #
# I/O
# --------------------------------------------------------------------------- #
def _require_path(path, fn: str):
    """``path`` は str / os.PathLike。None や配列を ``str()`` してファイル名にしない。

    ★2026-09-20(GenSpark 第 15 報 N71): ``write_wav(<signal>, ...)`` と引数を取り違えると
    ``wave.open(str(array))`` が失敗し、stdlib の ``Wave_write.__del__`` が「Exception ignored …
    no attribute '_file'」を標準エラーに 1 呼び出しごとに吐いていた(本当の原因が裏に隠れる)。
    ``read_wav(None)`` も ``'None'`` というファイル名を探していた。
    """
    if path is None:
        raise TypeError("%s: path is None — pass a file path" % fn)
    if not isinstance(path, (str, os.PathLike)):
        raise TypeError("%s: path must be a str or os.PathLike, got %s%s"
                        % (fn, type(path).__name__,
                           " — the signal is the second argument: write_wav(path, x, rate)"
                           if fn == "write_wav" else ""))
    path = os.fspath(path)
    if fn.startswith("read") and not os.path.exists(path):
        raise FileNotFoundError("%s: no such file: %r" % (fn, path))
    if fn.startswith("read") and os.path.isdir(path):
        raise IsADirectoryError("%s: %r is a directory" % (fn, path))
    return path


def _check_wav_complete(path, op):
    """Refuse a WAV file that holds fewer sample bytes than its header declares.

    A program that writes WAV into a pipe does not know the length and declares about 2 or 4 GB instead; such a file is read to its end.
    Other formats, and WAV files in which the chunks cannot be followed, are left to the decoder.
    """
    size = os.path.getsize(path)
    if size == 0:
        raise ValueError("%s: %s is empty (0 bytes)" % (op, path))
    with open(path, "rb") as f:
        head = f.read(24)
        declared = None
        if head[:4] == b"FORM" and head[8:12] in (b"AIFF", b"AIFC"):
            declared = 8 + int.from_bytes(head[4:8], "big")
        elif head[:4] == b".snd" and head[8:12] != b"\xff" * 4:
            declared = int.from_bytes(head[4:8], "big") + int.from_bytes(head[8:12], "big")
        elif head[:4] == b"riff" and head[4:16] == bytes.fromhex("2e91cf11a5d628db04c10000"):       # Sony Wave64
            declared = int.from_bytes(head[16:24], "little")
        if declared is not None and declared < 0x7FFFF000 and size < declared - 1:                  # - 1: a missing pad byte
            raise ValueError("%s: %s is cut off: the header declares %d bytes, the file holds %d" % (op, path, declared, size))
        if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
            return
        f.seek(12)
        while True:
            chunk = f.read(8)
            if len(chunk) < 8:
                raise ValueError("%s: %s is a WAV file without sample data; it is damaged or cut off" % (op, path))
            declared = int.from_bytes(chunk[4:], "little")
            if chunk[:4] == b"data":
                there = size - f.tell()
                if there < declared < 0x7FFFF000:
                    raise ValueError("%s: %s is cut off: the header declares %d bytes of samples, the file holds %d"
                                     % (op, path, declared, there))
                return
            f.seek(declared + declared % 2, 1)


def read_wav(path):
    """Read a WAV file (stdlib) -> ``(x float64 [-1,1], rate)``. Multi-channel is
    averaged to mono. Handles 8/16/32-bit PCM.

    Empty input (``path`` an empty string) raises ``ValueError``.
    """
    if isinstance(path, (str, bytes)) and len(path) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("read_wav: path is empty — pass a file path")
    path = _require_path(path, "read_wav")
    _check_wav_complete(path, "read_wav")
    try:
        with wave.open(path, "rb") as w:
            rate = w.getframerate()
            n = w.getnframes()
            ch = w.getnchannels()
            width = w.getsampwidth()
            # wave reserves the declared length at once: not more than the file has
            raw = w.readframes(min(n, os.path.getsize(path) // max(1, ch * width)))
    except (wave.Error, EOFError) as exc:
        raise ValueError("read_wav: %s cannot be read as a WAV file (%s)" % (path, exc or "it ends too early")) from exc
    if width * ch:
        raw = raw[:len(raw) - len(raw) % (width * ch)]       # a recording of unknown length can end inside a frame
    if width == 1:                                   # 8-bit PCM is unsigned
        a = (np.frombuffer(raw, np.uint8).astype(np.float64) - 128.0) / 128.0
    elif width == 2:
        a = np.frombuffer(raw, np.int16).astype(np.float64) / 32768.0
    elif width == 4:
        a = np.frombuffer(raw, np.int32).astype(np.float64) / 2147483648.0
    else:
        raise ValueError("unsupported WAV sample width %d bytes" % width)
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    return a, rate


def write_wav(path, x, rate=44100):
    """Write a float ``[-1,1]`` mono signal to a 16-bit PCM WAV (stdlib).
    Non-finite samples raise (they would become garbage PCM).

    Returns the path written (``str``) -- the ledger declares this op's output as the
    ``file`` data kind, which ``read_wav`` / ``read_audio`` consume (it used to return ``None``).

    Empty input (``path`` an empty string) raises ``ValueError``.
    """
    from argcheck import check_path_order

    check_path_order("write_wav", path, x, "x")
    if isinstance(path, (str, bytes)) and len(path) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("write_wav: path is empty — pass a file path")
    path = _require_path(path, "write_wav")
    rate = _wav_rate(rate)
    a = np.clip(_require_finite(x), -1.0, 1.0)
    pcm = np.round(a * 32767.0).astype(np.int16)
    # ファイルは自分で開く: wave.open(str) は open に失敗すると半端な Wave_write が残り、
    # その __del__ が「Exception ignored」を吐く。開けなければ OSError がそのまま出る。
    with open(path, "wb") as f, wave.open(f, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return os.fspath(path)


def read_audio(path):
    """Read any audio format -> ``(x, rate)``. Uses ``soundfile`` if available
    (mp3/flac/ogg/…), else falls back to the stdlib WAV reader.

    Empty input (``path`` an empty string) raises ``ValueError``.
    """
    if isinstance(path, (str, bytes)) and len(path) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("read_audio: path is empty — pass a file path")
    path = _require_path(path, "read_audio")
    _check_wav_complete(path, "read_audio")
    try:
        import soundfile as sf
        x, rate = sf.read(path, always_2d=False)
        x = np.asarray(x, np.float64)
        if x.ndim > 1:
            x = x.mean(axis=1)
        return x, rate
    except Exception:
        return read_wav(path)


MAX_WAV_BYTES = 16 << 20
MAX_WAV_SAMPLES = 4 << 20
MAX_SPECTROGRAM_CELLS = 4 << 20
_WAV_GUID_TAIL = bytes.fromhex("00001000800000aa00389b71")
_WAVE64_RIFF = b"riff" + bytes.fromhex("2e91cf11a5d628db04c10000")
_WAVE64_GUID_TAIL = bytes.fromhex("f3acd3118cd100c04f8edb8a")
_RIFF_STREAM_SIZES = (0, 0x7FFFFFFF, 0xFFFFFFFF)
_RIFF_CHUNK_ID = re.compile(rb"(?=[ -~]{4})")


def _read_wav_bytes(stream):
    """Read a bounded MCP file handle. / MCP ファイルハンドル用に上限内で読む。"""
    size = os.fstat(stream.fileno()).st_size
    if size > MAX_WAV_BYTES:
        head = stream.read(16)
        container = "RF64" if head[:4] == b"RF64" else "Wave64" if head == _WAVE64_RIFF else "WAV"
        raise ValueError(f"{container} exceeds the {MAX_WAV_BYTES / (1 << 20):g} MiB MCP file limit."
                         + _wav_conversion(container))
    raw = stream.read(size + 1)
    if len(raw) != size:
        raise ValueError("read_wav_channels: WAV size changed while reading")
    return raw


def _wav_conversion(container):
    """Suggest a portable format for large-file containers. / 大容量形式からの変換先を案内する。"""
    return " Convert to a shorter RIFF/WAVE PCM file." if container in ("RF64", "Wave64") else ""


def _rf64_sizes(read_at, end):
    """Read the mandatory ds64 and its size table. / 必須の ds64 とサイズ表を読む。"""
    if end < 48:
        raise ValueError("read_wav_channels: truncated RF64 ds64 chunk")
    kind, size, riff, data, frames, count = struct.unpack("<4sIQQQI", read_at(12, 36))
    if kind != b"ds64" or size != 28 + 12 * count or 20 + size > end or riff != end - 8:
        raise ValueError("read_wav_channels: invalid RF64 ds64 chunk or RIFF size")
    if size > MAX_WAV_BYTES:
        raise ValueError("read_wav_channels: RF64 ds64 size table exceeds the byte limit." + _wav_conversion("RF64"))
    sizes = defaultdict(deque)
    for chunk, length in struct.iter_unpack("<4sQ", read_at(48, 12 * count)):
        sizes[chunk].append(length)
    return 20 + size, data, frames, sizes


def _wav_chunks(read_at, end):
    """Validate the container and locate chunks by offset. / 容器の境界を検査してチャンクの位置を求める。"""
    head = read_at(0, min(end, 12))
    frames = None
    riff_size = None
    if head[:4] == b"riff" and end >= 40:
        guid, declared, form = struct.unpack("<16sQ16s", read_at(0, 40))
        if guid != _WAVE64_RIFF or form != b"wave" + _WAVE64_GUID_TAIL or declared != end:
            raise ValueError("read_wav_channels: invalid Wave64 header or container size")
        container, start, header, alignment = "Wave64", 40, 24, 8
    elif end >= 12 and head[:4] in (b"RIFF", b"RF64") and head[8:] == b"WAVE":
        riff_size = struct.unpack_from("<I", head, 4)[0]
        container, start, header, alignment = "RIFF/WAVE", 12, 8, 2
        if head[:4] == b"RF64":
            if riff_size != 0xFFFFFFFF:
                raise ValueError("read_wav_channels: missing RF64 RIFF size marker")
            container = "RF64"
            start, rf64_data, frames, sizes = _rf64_sizes(read_at, end)
    else:
        raise ValueError("read_wav_channels: expected a little-endian RIFF/WAVE, RF64 or Wave64 header")

    chunks = {}
    inferred = False
    cut_data_size = None
    while start < end:
        if end - start < header:
            raise ValueError(f"read_wav_channels: truncated chunk header in {container}")
        if header == 24:
            guid, size = struct.unpack("<16sQ", read_at(start, header))
            if size < header:
                raise ValueError("read_wav_channels: invalid Wave64 chunk size")
            size -= header
            kind = guid[:4] if guid[4:] == _WAVE64_GUID_TAIL else guid
        else:
            kind, size = struct.unpack("<4sI", read_at(start, header))
            if container == "RF64" and size == 0xFFFFFFFF:
                if kind == b"data":
                    size = rf64_data
                elif sizes[kind]:
                    size = sizes[kind].popleft()
                else:
                    raise ValueError("read_wav_channels: RF64 chunk size is missing from ds64")
        start += header
        if container == "RIFF/WAVE" and kind == b"data":
            inferred = (size in _RIFF_STREAM_SIZES or size > end - start) and (size != 0 or start < end)
            # A recorder can leave the RIFF length of the empty template it started with.
            # レコーダーが書き始めの空テンプレートの RIFF サイズを残すことがある。
            if (riff_size not in _RIFF_STREAM_SIZES and riff_size < end - 8
                    and (not inferred or riff_size + 8 < start)):
                raise ValueError("read_wav_channels: RIFF size disagrees with actual size")
            if inferred:
                # Trust agreeing original sizes only for an apparently final data chunk.
                # data が末尾にあると両方のサイズ欄から判断できる場合だけ元のサイズを使う。
                if (size not in _RIFF_STREAM_SIZES and size > end - start
                        and riff_size + 8 in (start + size, start + size + size % 2)):
                    cut_data_size = size
                size = end - start
        stop = start + size
        padded = stop + (-size % alignment)
        # Python wave and libsndfile Wave64 may omit the final data pad.
        # Python wave と libsndfile の Wave64 は末尾の data パッドを省くことがある。
        if stop > end or (padded > end and not (kind == b"data" and stop == end)):
            raise ValueError(f"read_wav_channels: truncated chunk or missing pad in {container}")
        if kind in (b"fmt ", b"data", b"fact"):
            if kind in chunks or (kind == b"data" and b"fmt " not in chunks):
                raise ValueError("read_wav_channels: repeated or out-of-order WAV chunk")
            chunks[kind] = (start, size)
        start = padded
    if container == "RIFF/WAVE" and riff_size != end - 8 and not inferred:
        raise ValueError("read_wav_channels: RIFF size disagrees with actual size")
    if container == "RF64" and (any(sizes.values()) or chunks.get(b"data", (0, None))[1] != rf64_data):
        raise ValueError("read_wav_channels: RF64 chunk sizes disagree with ds64")
    if b"fmt " not in chunks or b"data" not in chunks:
        raise ValueError("read_wav_channels: missing format or sample data")
    return chunks, container, frames, inferred, cut_data_size


def _riff_has_trailing_chunks(read_at, start, end):
    """Look for a final chunk inside inferred data. / 推定した data の内側に別の末尾チャンクがないか調べる。"""
    # Every trailing chunk chain has a final chunk. Search backwards with bounded reads.
    # 後続チャンク列には必ず末尾がある。読み取り量を区切って末尾側から探す。
    block = 1 << 16
    for base in reversed(range(start, end - 7, block)):
        region = read_at(base, min(block + 7, end - base))
        for found in _RIFF_CHUNK_ID.finditer(region, 0, min(block + 3, len(region))):
            offset = found.start()
            if offset % 2 or offset + 8 > len(region):
                continue
            size = struct.unpack_from("<I", region, offset + 4)[0]
            stop = base + offset + 8 + size
            if stop == end or stop + size % 2 == end:
                return True
    return False


def _wav_format(fmt):
    """Check the format fields and extensible layout. / 形式と拡張ヘッダーを検査する。"""
    if len(fmt) < 16:
        raise ValueError("read_wav_channels: truncated format chunk")
    tag, channels, rate, byte_rate, align, bits = struct.unpack_from("<HHIIHH", fmt)
    if not channels or not rate or not byte_rate or not align:
        raise ValueError("read_wav_channels: zero channel count, rate or block size")
    extra = 0
    if len(fmt) != 16:
        if len(fmt) < 18 or (extra := struct.unpack_from("<H", fmt, 16)[0]) != len(fmt) - 18:
            raise ValueError("read_wav_channels: format extension size disagrees with its header")
    valid, mask = bits, 0
    if tag == 0xFFFE:
        if extra < 22 or fmt[28:40] != _WAV_GUID_TAIL:
            raise ValueError("read_wav_channels: invalid extensible format GUID or header")
        valid, mask, tag = struct.unpack_from("<HII", fmt, 18)
        if mask and mask.bit_count() != channels:
            raise ValueError("read_wav_channels: channel mask disagrees with channel count")
        if tag in (1, 3) and (not 0 < valid <= bits or (tag == 3 and valid != bits)):
            raise ValueError("read_wav_channels: invalid extensible valid bits")
    return tag, channels, rate, byte_rate, align, bits, valid, mask


def _wav_pcm(data, bits, valid):
    """Decode signed full-scale amplitudes. / 符号つきのフルスケール振幅に変換する。"""
    if bits == 24:
        b = np.frombuffer(data, np.uint8).reshape(-1, 3).astype(np.int32)
        integers = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        integers = (integers ^ (1 << 23)) - (1 << 23)
    elif bits == 8:
        integers = np.frombuffer(data, np.uint8).astype(np.int16) - 128
    else:
        integers = np.frombuffer(data, "<i%d" % (bits // 8))
    if valid < bits and np.any(integers & ((1 << (bits - valid)) - 1)):
        raise ValueError("read_wav_channels: nonzero padding bits contradict the extensible header")
    return integers.astype(np.float64) / (1 << (bits - 1))


def _wav_soundfile(raw, channels, rate, frames, first, count):
    """Decode an additional WAV codec inside the declared bounds. / 別の WAV コーデックを宣言範囲内で復号する。"""
    import io
    try:
        import soundfile as sf
    except ImportError as exc:
        raise ValueError("read_wav_channels: this WAV encoding requires SoundFile") from exc
    try:
        with sf.SoundFile(io.BytesIO(raw), "r") as handle:
            if (handle.channels, handle.samplerate, handle.frames) != (channels, rate, frames):
                raise ValueError("read_wav_channels: decoded dimensions disagree with the WAV header")
            if first:
                handle.seek(first)
            return handle.read(count, always_2d=True), handle.subtype
    except RuntimeError as exc:
        raise ValueError("read_wav_channels: SoundFile could not decode the WAV") from exc


def read_wav_channels(recording, *, start: float = 0.0, duration: float | None = None):
    """Open a stereo or multichannel WAV recording and keep each signed waveform.

    WAV を開いて符号つきのチャンネル列を分けて返す。各列は同じ時刻の標本を持つ。

    Pass a seekable path or in-memory WAV bytes (also a 1-D uint8 buffer from MCP).
    ``start`` and ``duration`` are seconds, each rounded down to whole frames.
    Omit duration to read through the end. An excerpt stops at the recording end.
    Returns a table with ``channel_1``, ``channel_2``, … float64 columns in
    interleave order, ``rate`` [Hz], ``encoding``, ``channel_count``,
    ``channel_mask`` (0 if unspecified), ``valid_bits``, ``time_origin``
    (first selected frame / rate) and ``recording_duration`` [s] for the whole
    recording. PCM is in signed full-scale units (FS).
    Float values retain their numerical scale, including values beyond ±1 FS.

    Supports RIFF/WAVE, RF64 and Wave64 with PCM 8/16/24/32 and IEEE float32/64,
    including extensible headers. Only the selected PCM/float frames are
    decoded. Additional codecs require optional SoundFile and a bounded file.
    For RIFF data with an unusable size, recovery checks the tail for following
    chunks and partial frames. A recovered table has ``size_from_file=True`` and
    a ``notice``. If the original sizes agree, the notice gives the available and
    declared frame counts. An ambiguous last byte (sample or pad) is refused.
    Raises ValueError for invalid selections, malformed headers,
    incomplete frames, non-finite samples, or selections over 16 MiB of payload
    or 4,194,304 decoded samples.
    秒で区間を指定できる。先頭標本の時刻は選択した先頭フレーム番号を標本率で割った値。
    上限は選択区間に適用し、全録音の長さも返す。末尾の完全なフレームだけを復旧する。
    元のサイズ欄が一致する場合は欠損をフレーム数で示し、末尾のパッドを特定できない場合は拒否する。
    """
    try:
        start = require_positive_finite(start, "start", "read_wav_channels", allow_zero=True)
        if duration is not None:
            duration = require_positive_finite(duration, "duration", "read_wav_channels", allow_zero=True)
    except OverflowError:
        raise ValueError("read_wav_channels: start and duration must be finite") from None
    if isinstance(recording, np.ndarray):
        if recording.ndim != 1 or recording.dtype != np.uint8:
            raise ValueError("read_wav_channels: a WAV buffer must be one-dimensional uint8")
    if isinstance(recording, (np.ndarray, bytes)):
        raw = memoryview(recording)

        def read_at(offset, size):
            return raw[offset:offset + size].tobytes()

        return _read_wav_selection(read_at, len(raw), start, duration)
    if isinstance(recording, (str, os.PathLike)) and not os.fspath(recording):
        raise ValueError("read_wav_channels: the path is empty; give the name of a WAV file")
    path = _require_path(recording, "read_wav_channels")
    with open(path, "rb", buffering=0) as stream:
        size = os.fstat(stream.fileno()).st_size

        def read_at(offset, length):
            stream.seek(offset)
            data = stream.read(length)
            if len(data) != length:
                raise ValueError("read_wav_channels: WAV size changed while reading")
            return data

        result = _read_wav_selection(read_at, size, start, duration)
        if os.fstat(stream.fileno()).st_size != size:
            raise ValueError("read_wav_channels: WAV size changed while reading")
        return result


def _read_wav_selection(read_at, size, start, duration):
    """Validate dimensions, then decode the selected frames. / 寸法を検査して選択フレームを復号する。"""
    chunks, container, ds64_frames, inferred, cut_data_size = _wav_chunks(read_at, size)
    fmt_offset, fmt_size = chunks[b"fmt "]
    if fmt_size > 18 + 0xFFFF:
        raise ValueError("read_wav_channels: format extension size disagrees with its header")
    tag, channels, rate, byte_rate, align, bits, valid, mask = _wav_format(read_at(fmt_offset, fmt_size))
    data_offset, data_size = chunks[b"data"]
    if data_size % align:
        if inferred:
            raise ValueError("read_wav_channels: truncated chunk ends inside a sample block (partial frame)")
        raise ValueError("read_wav_channels: data ends inside a sample block (partial frame)")
    frames = data_size // align
    fact_frames = None
    if b"fact" in chunks:
        offset, length = chunks[b"fact"]
        if length < 4:
            raise ValueError("read_wav_channels: truncated fact chunk")
        width = 8 if container == "Wave64" and length >= 8 else 4
        fact_frames = int.from_bytes(read_at(offset, width), "little")
    if container == "RF64" and fact_frames == 0xFFFFFFFF:
        fact_frames = ds64_frames or None
    if inferred and cut_data_size is None and align == 1 and data_size > 0 and data_size % 2 == 0:
        if fact_frames == frames - 1:
            frames -= 1
        elif fact_frames != frames:
            raise ValueError("read_wav_channels: ambiguous final WAV byte (sample or pad)")
    expected_frames = frames
    if cut_data_size is not None:
        if cut_data_size % align:
            raise ValueError("read_wav_channels: declared data size ends inside a sample block (partial frame)")
        expected_frames = cut_data_size // align
    widths = {1: (8, 16, 24, 32), 3: (32, 64), 6: (8,), 7: (8,)}
    if tag in widths:
        if bits not in widths[tag]:
            raise ValueError("read_wav_channels: invalid sample width for this WAV encoding")
        if align != channels * (bits // 8) or byte_rate != rate * align:
            raise ValueError("read_wav_channels: sample width, block size or byte rate disagree")
        if fact_frames is not None and fact_frames != expected_frames:
            raise ValueError("read_wav_channels: fact and data frame counts disagree")
    else:
        if fact_frames is None:
            raise ValueError("read_wav_channels: compressed WAV needs a fact frame count")
        frames = fact_frames
    if ds64_frames and ds64_frames != frames:
        raise ValueError("read_wav_channels: RF64 ds64 and data frame counts disagree")
    if inferred and tag not in (1, 3):
        raise ValueError("read_wav_channels: cannot infer a data size for this WAV encoding")

    total = frames / rate
    if start > total:
        raise ValueError(f"read_wav_channels: start is beyond the recording duration of {total:.9g} s")
    first = frames if start == total else _wav_frame_floor(start, rate)
    remaining = frames - first
    count = remaining if duration is None or duration >= remaining / rate else _wav_frame_floor(duration, rate)
    frame_limit = MAX_WAV_SAMPLES // channels
    if tag in widths:
        frame_limit = min(frame_limit, MAX_WAV_BYTES // align)
    if count > frame_limit:
        limit = ("decoded sample limit" if count * channels > MAX_WAV_SAMPLES
                 else f"{MAX_WAV_BYTES / (1 << 20):g} MiB payload limit")
        allowed = frame_limit / rate
        raise ValueError(f"read_wav_channels: {container} recording is {total:.9g} s. Selection exceeds the "
                         f"{limit}. Longest duration allowed is {allowed:.9g} s ({frame_limit} frames). "
                         f"Example: read_wav_channels(recording, duration={min(1.0, allowed)!r})."
                         + _wav_conversion(container))
    if inferred and _riff_has_trailing_chunks(read_at, data_offset, size):
        raise ValueError("read_wav_channels: cannot infer data size with possible following chunks")

    if tag in (1, 3):
        data = read_at(data_offset + first * align, count * align)
    if tag == 1:
        samples, encoding = _wav_pcm(data, bits, valid), f"PCM_{bits}"
    elif tag == 3:
        samples = np.frombuffer(data, "<f4" if bits == 32 else "<f8").astype(np.float64)
        encoding = "FLOAT" if bits == 32 else "DOUBLE"
    else:
        if size > MAX_WAV_BYTES:
            raise ValueError(f"read_wav_channels: {container} codec requires a file within the "
                             f"{MAX_WAV_BYTES / (1 << 20):g} MiB byte limit. Convert to RIFF/WAVE PCM.")
        samples, encoding = _wav_soundfile(read_at(0, size), channels, rate, frames, first, count)
    if samples.size != count * channels or not np.isfinite(samples).all():
        raise ValueError("read_wav_channels: incomplete or non-finite samples")
    # Contiguous columns are usable as signal inputs. / 各列をそのまま信号入力に渡せる。
    columns = np.ascontiguousarray(samples.reshape(count, channels).T)
    result = {"kind": "wav_channels", "rate": rate, "encoding": encoding, "channel_count": channels,
              "channel_mask": mask, "valid_bits": valid, "time_origin": first / rate, "unit": "FS",
              "recording_duration": total, "size_from_file": inferred,
              **{f"channel_{i}": column for i, column in enumerate(columns, 1)}}
    if cut_data_size is not None:
        result["notice"] = f"WAV cut short: {frames} of {expected_frames} frames."
    elif inferred:
        result["notice"] = "WAV data size inferred from the remaining file bytes."
    return result


def _wav_frame_floor(seconds, rate):
    """Round down while preserving frame timestamps returned by the reader. / 返した標本時刻は同じフレームに戻す。"""
    frame = int(seconds * rate)
    if seconds >= (frame + 1) / rate:
        return frame + 1
    return frame - (seconds < frame / rate)


# --------------------------------------------------------------------------- #
# spectral
# --------------------------------------------------------------------------- #
def spectrum(x, rate=1.0):
    """Raw one-sided magnitude spectrum -> ``(freqs, magnitude)`` (``np.fft.rfft``).

    **Scaling convention — read this before comparing any number.** *One-sided*
    describes the frequency axis, not the amplitude axis. ``rfft`` keeps only the
    non-negative frequencies, so ``freqs`` runs from 0 to ``rate/2`` in
    ``len(x)//2 + 1`` bins — but ``magnitude`` is the **unnormalised**
    ``|rfft(x)|``. It is *not* an amplitude and it grows with ``len(x)``: the same
    tone recorded twice as long comes back twice as tall. Nothing here divides by
    ``N``; the caller does, and the exact factor depends on the bin::

        freqs, mag = spectrum(x, rate)
        amp = mag * (2.0 / len(x))       # one-sided amplitude, bins 1 .. N/2-1
        amp[0] /= 2.0                    # DC has no mirror twin -> no factor 2
        if len(x) % 2 == 0:
            amp[-1] /= 2.0               # nor does the Nyquist bin of an even N

    The factor is ``2/N`` and not ``1/N`` because a real sinusoid of amplitude
    ``A`` splits its energy over a positive and a negative frequency; ``rfft``
    discards the negative half, so the surviving bin holds ``A*N/2``. DC and (for
    even ``N``) Nyquist are their own mirror image and are *not* doubled —
    applying ``2/N`` to them reports twice the true level.

    Measured, so the convention can be checked rather than assumed. A unit sine
    at a bin centre (``rate = 25600`` Hz, ``N = 25600``, 3000 Hz, amplitude
    exactly 1.0): the returned ``mag`` at 3000 Hz is ``12799.999999999998``
    (= ``N/2``), and ``mag * 2/N`` is ``0.9999999999999999``. A constant signal
    of value 1.0 with ``N = 1024``: ``mag[0] = 1024.0``, so ``mag[0] * 1/N`` is
    exactly ``1.0`` while ``mag[0] * 2/N`` would claim ``2.0``. Likewise
    ``cos(pi n)`` (amplitude 1.0 at Nyquist, ``N = 1024``): ``mag[-1] = 1024.0``,
    ``* 1/N`` = ``1.0``, ``* 2/N`` = ``2.0``.

    Everything scale-*invariant* — where the peak is, the spectral centroid, the
    bandwidth, a ratio between two bins — is unaffected by the convention, which
    is why :func:`signal_features` can build on this directly. Everything
    absolute (an amplitude in the signal's own units, a dB level) needs the
    division above. :func:`acoustics.envelope_spectrum` and
    :func:`acoustics.order_spectrum` already return calibrated one-sided
    amplitudes (they apply their own ``2/N`` internally) — do **not** apply the
    factor twice when comparing their output with this one.
    """
    rate = require_positive_finite(rate, "rate", "spectrum")
    x = _require_finite(x)
    mag = np.abs(np.fft.rfft(x))
    freqs = np.fft.rfftfreq(len(x), d=1.0 / float(rate))
    return freqs, mag


def spectrogram(x, rate=1.0, win=256, hop=None):
    """STFT magnitude spectrogram -> ``(freqs, times, S)`` with ``S`` shape
    ``(n_freqs, n_frames)``. Hann-windowed; *hop* defaults to ``win//2``.

    **Same raw convention as :func:`spectrum`, but a different divisor.** Each
    column is the unnormalised ``|rfft(frame * hann(win))|``, so it is not an
    amplitude either — and dividing by ``2/win`` is *wrong* here, because the
    Hann window has already thrown away part of the signal. The correct one-sided
    amplitude conversion divides by the window's coherent gain::

        w = np.hanning(win)
        amp = S * (2.0 / w.sum())        # bins 1 .. win/2-1; DC / Nyquist: 1/w.sum()

    Measured on a unit sine at a bin centre (``rate = 16000`` Hz, 1000 Hz,
    amplitude exactly 1.0, ``win = 256``): the raw column peak is
    ``63.7497786196906``; ``* 2/win`` gives ``0.49804514546633283`` (too small by
    exactly the Hann coherent gain ``sum(w)/win = 0.498046875``), while
    ``* 2/sum(w)`` gives ``0.9999965273676957``. Only the second one is the
    amplitude that was actually in the signal.

    Peak *positions*, frame-to-frame ratios and any dB *difference* are unaffected
    by either factor. This function returns magnitudes only — the phase is
    discarded, so it cannot be inverted; use ``acoustics.stft`` / ``acoustics.istft``
    for a round-trip.

    Empty input (``x`` with 0 elements) raises ``ValueError``.
    """
    if (len(x) if isinstance(x, (list, tuple)) else np.asarray(x).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("spectrogram: x is empty — pass at least one element")
    rate = require_positive_finite(rate, "rate", "spectrogram")
    x = _require_finite(x)
    win = _positive_int(win, "win")
    hop = max(1, win // 2) if hop is None else _positive_int(hop, "hop")
    if len(x) < win:
        x = np.pad(x, (0, win - len(x)))
    window = np.hanning(win)
    starts = np.arange(0, len(x) - win + 1, hop, dtype=np.int64)
    S = _frame_magnitudes(x, window, hop)
    freqs = np.fft.rfftfreq(win, d=1.0 / float(rate))
    times = starts / float(rate)
    return freqs, times, S


def _frame_magnitudes(x, window, hop):
    """Compute FFT magnitudes in bounded batches. / 窓付き FFT 振幅を小分けに求める。"""
    frames = np.lib.stride_tricks.sliding_window_view(x, len(window))[::hop]
    S = np.empty((len(window) // 2 + 1, len(frames)), dtype=np.float64)
    batch = max(1, min(256, (1 << 20) // len(window)))
    for first in range(0, len(frames), batch):
        last = min(first + batch, len(frames))
        S[:, first:last] = np.abs(np.fft.rfft(frames[first:last] * window, axis=1)).T
    return S


def _wav_channel(audio, channel):
    """Take one channel and its time base. / 1 チャンネルと時刻の基準を取り出す。"""
    channel = _positive_int(channel, "channel")
    key = f"channel_{channel}"
    if not isinstance(audio, dict) or audio.get("kind") != "wav_channels" or key not in audio:
        raise ValueError("expected a read_wav_channels table with " + key)
    rate = require_positive_finite(audio.get("rate"), "rate", "WAV channel")
    origin = float(audio["time_origin"])
    if not math.isfinite(origin):
        raise ValueError("WAV channel: time_origin must be finite")
    return _require_finite(audio[key], key), rate, origin


def spectrogram_calibrated(audio, channel=1, win=256, hop: int | None = None, db_ref=0.0, db_floor=-120.0):
    """Measure how loud each frequency is over time in one WAV channel.

    WAV の 1 チャンネルについて、周波数別の振幅が時間とともにどう変わるかを測る。

    Takes the table from ``read_wav_channels`` and a one-based ``channel``.
    Returns a table with ``magnitude[freq, frame]`` (one-sided peak amplitude
    in FS), ``freqs`` [Hz] and ``times`` [s] at the midpoint between the
    first and last sample of each frame. The even-length periodic Hann is
    corrected by its sum. Interior bins are doubled, DC and Nyquist are
    single-sided already. An isolated bin-centred sine reads its peak
    amplitude. An isolated off-bin tone away from DC and Nyquist can read
    about 1.4 dB low at a half-bin offset.

    Positive ``db_ref`` [FS] adds ``db`` = 20 log10(magnitude / db_ref)
    floored at ``db_floor`` (negative dB). Zero reference disables dB.
    Only complete frames are used. The default hop is half the window.
    Raises for missing channels, non-finite values, windows below four or
    odd, windows longer than the record, hops above win or outputs over
    4,194,304 time-frequency cells. Phase is discarded.
    偶数長 Hann 窓の和で補正する。ビンの中間にある孤立トーンは約 1.4 dB 低く出ることがある。
    短すぎる記録や無効な窓は拒否し、位相は返さない。
    """
    from acoustics import _window_values

    x, rate, origin = _wav_channel(audio, channel)
    win = _positive_int(win, "win")
    hop = win // 2 if hop is None else _positive_int(hop, "hop")
    if win < 4 or win % 2 or win > len(x) or hop > win:
        raise ValueError("spectrogram_calibrated: need an even win from 4 to record length and hop <= win")
    reference, floor = float(db_ref), float(db_floor)
    if not math.isfinite(reference) or reference < 0 or not math.isfinite(floor) or floor >= 0:
        raise ValueError("spectrogram_calibrated: db_ref must be nonnegative and db_floor negative, both finite")
    count = 1 + (len(x) - win) // hop
    if count * (win // 2 + 1) > MAX_SPECTROGRAM_CELLS:
        raise ValueError("spectrogram_calibrated: output exceeds the 4,194,304 cell limit")
    window = _window_values("hann", win, "spectrogram_calibrated")
    S = _frame_magnitudes(x, window, hop)
    S /= window.sum()
    S[1:-1] *= 2
    df, dt = rate / win, hop / rate
    times = origin + (np.arange(count) * hop + (win - 1) / 2) / rate
    freqs = np.arange(win // 2 + 1) * df
    if not (np.isfinite(S).all() and np.isfinite(times).all() and np.isfinite(dt) and df > 0):
        raise ValueError("spectrogram_calibrated: magnitude or axes are outside the numeric range")
    result = {"kind": "spectrogram_calibrated", "channel": int(channel), "unit": "FS", "magnitude": S,
              "freqs": freqs, "times": times, "freq_step": df, "time_step": dt}
    if reference:
        # Work in log space so a small reference cannot overflow the quotient.
        # 小さい基準値でも商があふれないよう、対数で計算する。
        db = np.full_like(S, -np.inf)
        np.log10(S, out=db, where=S > 0)
        result.update(db=np.maximum(20 * (db - math.log10(reference)), floor), db_ref=reference, db_floor=floor)
    return result


# --------------------------------------------------------------------------- #
# filters
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=64)
def _butter_coefficients(rate, cutoff, order, btype):
    from scipy.signal import butter
    cut = np.asarray(cutoff, np.float64)
    wn = cut / (0.5 * rate)
    # R134 DSP-SOS: second-order sections, not one polynomial. A narrow or
    # high-order band (tb_bandpass at a = 1: order 16 at 0.001 of Nyquist)
    # loses its poles to rounding in the polynomial form and returned up to
    # 1e23 for an input in [0, 1], with a value that depended on the SciPy
    # version and the CPU.
    return butter(order, wn if wn.size > 1 else wn[0], btype=btype, output="sos")


def _butter(x, rate, cutoff, btype, order=4):
    from scipy.signal import sosfiltfilt
    rate = float(rate)
    if not np.isfinite(rate) or rate <= 0.0:
        raise ValueError("rate must be a positive finite sample rate, got %r" % (rate,))
    nyq = 0.5 * rate
    cut = np.atleast_1d(np.asarray(cutoff, np.float64))
    if not np.isfinite(cut).all() or np.any(cut <= 0.0) or np.any(cut >= nyq):
        raise ValueError(                            # never clip to a near-allpass
            "cutoff %s Hz must lie inside (0, %g) Hz — the Nyquist limit for "
            "rate=%g Hz; an out-of-band cutoff cannot be filtered, it would only "
            "return the signal essentially unchanged" % (cut.tolist(), nyq, rate))
    key_cutoff = tuple(float(v) for v in cut)
    sos = _butter_coefficients(rate, key_cutoff, int(order), str(btype))
    x = _require_finite(x)
    # The padding of the polynomial form, 3 * (filter order + 1), kept so that
    # the shortest accepted signal stays the same. A band-pass doubles the order.
    pad = 3 * (int(order) * (2 if str(btype) == "band" else 1) + 1)
    if len(x) <= pad:                                # filtfilt needs enough samples
        raise ValueError(
            "signal has %d sample(s); zero-phase filtfilt needs more than %d for an "
            "order-%d filter — use a longer signal or a lower order"
            % (len(x), pad, int(order)))
    return sosfiltfilt(sos, x, padlen=pad)


def lowpass(x, rate, cutoff, order=4):
    """Butterworth low-pass (scipy, zero-phase, in second-order sections). *cutoff* must be inside
    ``(0, rate/2)``; an out-of-Nyquist cutoff raises instead of passing the signal
    through. A signal too short for zero-phase filtfilt also raises (the message
    names the exact minimum) instead of silently coming back unfiltered."""
    return _butter(x, rate, cutoff, "low", order)


def highpass(x, rate, cutoff, order=4):
    """Butterworth high-pass. Same Nyquist / length contract as :func:`lowpass`."""
    return _butter(x, rate, cutoff, "high", order)


def bandpass(x, rate, low, high, order=4):
    """Butterworth band-pass between *low* and *high* Hz. Both edges must be inside
    ``(0, rate/2)``; same length contract as :func:`lowpass`."""
    return _butter(x, rate, [low, high], "band", order)


# --------------------------------------------------------------------------- #
# analysis
# --------------------------------------------------------------------------- #
def envelope(x):
    """Amplitude envelope via the analytic (Hilbert) signal — the shape of a
    knock / impact / acoustic-emission burst."""
    from scipy.signal import hilbert
    return np.abs(hilbert(_require_finite(x)))


def rms(x, frame=None, hop=None):
    """RMS level. Scalar for the whole signal, or a framewise array when *frame*
    is given (a vibration/energy envelope over time).

    Empty input (``x`` with 0 elements) raises ``ValueError``.
    """
    if (len(x) if isinstance(x, (list, tuple)) else np.asarray(x).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("rms: x is empty — pass at least one element")
    x = _require_finite(x)
    if frame is None:
        return float(np.sqrt(np.mean(x * x))) if x.size else 0.0
    frame = _positive_int(frame, "frame")
    hop = max(1, frame // 2) if hop is None else _positive_int(hop, "hop")
    if hop == frame:
        n = max(1, (len(x) - frame) // hop + 1)
        if len(x) >= frame:
            blocks = x[:n * frame].reshape(n, frame)
            return np.sqrt(np.mean(blocks * blocks, axis=1))
    return np.array([np.sqrt(np.mean(x[s:s + frame] ** 2))
                     for s in range(0, max(1, len(x) - frame + 1), hop)])


def zero_crossing_rate(x):
    """Fraction of adjacent samples that change sign — a cheap pitch/noisiness cue.

    Exact zeros are neither a crossing nor a sign: a crossing is counted only when
    the sign changes between consecutive *non-zero* samples, and the rate divides
    by the number of adjacent sample pairs ``len(x) - 1``. So ``[1, 0, 1, 0, 1]`` is
    ``0.0`` and ``[1, 0, -1]`` is ``0.5`` (before 2026-09-02 ``diff(sign(x))`` counted
    every touch of zero as a crossing: ``1.0`` for both).

    Empty input (``x`` with 0 elements) raises ``ValueError``.
    """
    if (len(x) if isinstance(x, (list, tuple)) else np.asarray(x).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("zero_crossing_rate: x is empty — pass at least one element")
    x = _require_finite(x)
    if x.size < 2:
        return 0.0
    nz = x[x != 0.0]
    if nz.size < 2:
        return 0.0
    return float(np.count_nonzero(np.signbit(nz[:-1]) != np.signbit(nz[1:]))) / float(x.size - 1)


def find_peaks(x, height=None, distance=None):
    """Peak indices (scipy.signal.find_peaks) — impacts / defect echoes.

    Empty input (``x`` with 0 elements) raises ``ValueError``.
    """
    if (len(x) if isinstance(x, (list, tuple)) else np.asarray(x).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("find_peaks: x is empty — pass at least one element")
    from scipy.signal import find_peaks as _fp
    if distance is not None:
        distance = require_positive_finite(distance, "distance", "find_peaks")
    idx, _ = _fp(_require_finite(x), height=height, distance=distance)
    return idx


def peak_subbin(x, idx=None, mode="parabola"):
    """Peak position **between** samples — the vertex of a fit through 3 points.

    :func:`find_peaks` returns integer indices, so the position of a spectral
    line or a correlation peak is quantised to the bin grid no matter how
    finely the peak itself is resolved. This refines each index to a float by
    fitting the sample and its two neighbours.

    *mode* picks what is fitted:

    ``"parabola"``
        ``a x^2 + b x + c`` through the three raw values. The classic estimator;
        exact for a genuinely parabolic top and cheap.
    ``"gauss"``
        the same parabola through ``log`` of the three values, which is exact for
        a Gaussian peak. **Requires all three values positive** — a magnitude
        spectrum qualifies, a signed correlation does not. Non-positive
        neighbourhoods raise ``ValueError`` rather than silently returning the
        integer index, because "the refinement quietly did nothing" is the
        failure this operator exists to remove.

    Measured on a Gaussian of width 1.7 bins centred at 40.37: the integer
    argmax gives 40 (error 0.37 bins), ``parabola`` gives 40.3553 (error
    **0.0147**) and ``gauss`` gives 40.3700 (error 0, to machine precision).
    **The parabola is biased on a Gaussian, and the bias grows as the peak gets
    narrower** — the same measurement at widths 6.0 / 3.0 / 1.7 / 1.0 bins errs
    by 0.0012 / 0.0047 / 0.0147 / 0.0434. That is the whole reason ``gauss``
    exists: for a spectral line the log-parabola is not an approximation, it is
    the exact model.

    The refinement is still an assumption about shape, not a measurement of it.
    On a triangular peak, whose top is not smooth, ``parabola`` errs by 0.0857
    bins where the integer index errs by 0.30 — better, but three times worse
    than on the Gaussian it was designed for.

    **The shift is not clamped.** A vertex more than half a sample away from the
    index means the index was not a local maximum in the first place, and that is
    information: clamping it to +/-0.5 would return a plausible number for a bin
    that has no peak in it. Run :func:`find_peaks` first, or clamp deliberately
    at the call site when evaluating bins that are not maxima (a harmonic comb,
    for instance).

    A peak sitting on the first or last sample has no neighbour on one side and
    keeps its integer position (there is nothing to interpolate against); the
    returned array says so by being exactly equal to the input index there.

    Parameters
    ----------
    x : array_like
        The 1-D signal the peaks were found in.
    idx : int, sequence of int, or None
        Peak indices. ``None`` means "the argmax", so ``peak_subbin(mag)`` is the
        one-liner for a single line.
    mode : {"parabola", "gauss"}

    Returns
    -------
    float or ndarray
        Refined position(s) in samples. Scalar in, scalar out.

    See also
    --------
    find_peaks : which indices to refine.
    """
    x = _require_finite(x)
    if x.size < 3:
        raise ValueError("peak_subbin needs at least 3 samples, got %d" % x.size)
    if mode not in ("parabola", "gauss"):
        raise ValueError("mode must be 'parabola' or 'gauss', got %r" % (mode,))
    scalar = np.ndim(idx) == 0 and idx is not None
    if idx is None:
        idx, scalar = np.array([int(np.argmax(x))]), True
    ii = np.atleast_1d(np.asarray(idx, np.int64))
    if ii.ndim != 1:
        raise ValueError("idx must be scalar or 1-D, got shape %r" % (ii.shape,))
    if ii.size and (ii.min() < 0 or ii.max() >= x.size):
        raise ValueError("peak index out of range for a signal of %d samples"
                         % x.size)
    out = ii.astype(np.float64)
    inner = (ii > 0) & (ii < x.size - 1)
    if inner.any():
        j = ii[inner]
        y0, y1, y2 = x[j - 1], x[j], x[j + 1]
        if mode == "gauss":
            if np.min([y0, y1, y2]) <= 0.0:
                raise ValueError(
                    "mode='gauss' needs all three samples positive around every "
                    "peak (log of a non-positive value); use mode='parabola' for "
                    "signed data")
            y0, y1, y2 = np.log(y0), np.log(y1), np.log(y2)
        denom = y0 - 2.0 * y1 + y2
        # denom == 0 -> the three points are collinear: no vertex exists, so the
        # honest answer is the sample itself, not a division by zero.
        shift = np.where(denom != 0.0, 0.5 * (y0 - y2) / np.where(denom == 0.0, 1.0, denom), 0.0)
        out[inner] = j + shift
    return float(out[0]) if scalar else out


def point_spectrum(positions, extent=None, n_freq=2048, f_max=None,
                   method="direct", weights=None, bins_per_period=8,
                   memory_budget=None):
    """Periodogram of **event positions** — defects, impacts, counts, arrivals.

    :func:`spectrum` needs an evenly sampled signal, but a great deal of
    industrial data arrives as a *list of positions*: where each defect was on
    the web, when each particle was counted, at what angle each dent sits. The
    usual workaround is to histogram the positions and FFT the histogram, which
    works but hides two choices — bin width and record length — that decide the
    answer. This operator makes both explicit and returns them.

    *method* picks the estimator:

    ``"direct"``
        the point-process (Bartlett) periodogram
        ``|sum_j w_j exp(-2 pi i f x_j) - rate * integral|^2 / sum_j w_j``,
        evaluated at each requested frequency. **No binning at all**, so no bin
        width to choose and no aliasing from one. The subtracted term is the
        contribution a *uniform* process of the same rate would make; without it
        every spectrum peaks at f -> 0 simply because events exist.
    ``"binned"``
        histogram the positions, then ``rfft``, with the bin width set so the
        finest frequency asked for still gets ``bins_per_period`` samples per
        cycle. Cheaper for very many events, and the result is what a
        histogram-and-FFT pipeline would have produced.

    **The frequency resolution is a property of the record, not of the method.**
    Two periods closer than ``1/extent`` apart cannot be told apart by either
    estimator, and the returned dict says so in ``resolution``: read it before
    reading a peak, not after.

    **A periodic train of events is a comb, not a line.** Its harmonics at
    ``k/period`` are as tall as the fundamental, so ``argmax`` of this spectrum
    routinely returns ``period/k`` rather than the period. Measured on 93 events
    (43 spaced 471.24 apart with 1.5 of jitter, plus 50 uniformly random) over a
    record of 20000: the global maximum lands on ``58.90`` with ``direct`` (the
    8th harmonic) and ``52.35`` with ``binned`` (the 9th), while the fundamental
    is present and prominent in both — ``direct`` puts 0.947 of the maximum
    power at ``1/471.24``, ``binned`` 0.379. Take the lowest frequency whose
    first few harmonics *all* stand, rather than the tallest line — see
    ``examples/poc_web_roll_periodicity.py``, which is what this operator was
    added for.

    Returns a dict: ``freq`` (cycles per unit of *positions*), ``power``,
    ``resolution`` (``1/extent``), ``extent``, ``n_events``, ``method``, and
    ``bin_width`` (``None`` for ``"direct"``).

    Fail-closed: fewer than two events raises ``ValueError`` — a periodogram of
    one point is not a weak measurement, it is not a measurement.
    """
    pos = _require_finite(positions, "positions")
    if pos.size < 2:
        raise ValueError("point_spectrum needs at least 2 events, got %d"
                         % pos.size)
    if extent is None:
        lo, hi = float(pos.min()), float(pos.max())
    else:
        lo, hi = 0.0, float(extent)
        # 2026-10-11: events outside the declared record [0, extent] were not checked --
        # "binned" silently dropped them (a flat zero spectrum) and "direct" kept them
        # (a plausible peak from a record that does not hold them). Positions on an
        # absolute axis (1000..1950 with extent=1000) are a caller error: refuse it.
        if np.isfinite(hi) and hi > 0.0:
            out = int(np.count_nonzero((pos < 0.0) | (pos > hi)))
            if out:
                raise ValueError(
                    "point_spectrum: %d of %d events lie outside [0, extent=%g] "
                    "(positions span %g..%g); shift the positions to start at 0 "
                    "or pass the extent that covers them"
                    % (out, pos.size, hi, float(pos.min()), float(pos.max())))
    span = hi - lo
    if not span > 0.0:
        raise ValueError("the events span zero length; pass extent= explicitly")
    if weights is not None:
        w = _require_finite(weights, "weights")
        if w.shape != pos.shape:
            raise ValueError("weights must match positions (%r vs %r)"
                             % (w.shape, pos.shape))
    else:
        w = np.ones_like(pos)
    fmax = float(f_max) if f_max is not None else 0.5 * pos.size / span
    if not fmax > 0.0:
        raise ValueError("f_max must be positive, got %r" % (f_max,))
    freq = np.linspace(1.0 / span, fmax, int(n_freq))
    x = pos - lo
    if method == "direct":
        wsum = float(w.sum())
        # exp(-2 pi i f x) summed over events, minus what a uniform process of
        # the same rate would give: that difference is the periodic structure.
        # Keep the temporary phase matrix bounded for large event lists.  The
        # arithmetic within each requested frequency is unchanged.
        if memory_budget is None:
            raw = np.exp(-2j * np.pi * np.outer(freq, x)) @ w
        else:
            budget = int(memory_budget)
            if budget < 16 * max(1, x.size):
                raise ValueError("memory_budget is too small for one frequency row")
            block = max(1, budget // (16 * max(1, x.size)))
            raw = np.empty(freq.size, dtype=np.complex128)
            for start in range(0, freq.size, block):
                fs = freq[start:start + block]
                raw[start:start + block] = np.exp(-2j * np.pi * fs[:, None] * x) @ w
        u = np.where(freq != 0.0,
                     (1.0 - np.exp(-2j * np.pi * freq * span))
                     / (2j * np.pi * np.where(freq == 0.0, 1.0, freq)),
                     span)
        power = np.abs(raw - (wsum / span) * u) ** 2 / max(wsum, 1e-12)
        bin_width = None
    elif method == "binned":
        nb = max(8, int(np.ceil(span * fmax * float(bins_per_period))))
        hist, _ = np.histogram(x, bins=nb, range=(0.0, span), weights=w)
        mag = np.abs(np.fft.rfft(hist - hist.mean()))
        fb = np.fft.rfftfreq(nb, d=span / nb)
        power = np.interp(freq, fb, mag ** 2, left=0.0, right=0.0)
        bin_width = span / nb
    else:
        raise ValueError("method must be 'direct' or 'binned', got %r"
                         % (method,))
    return {"freq": freq, "power": np.asarray(power, np.float64),
            "resolution": 1.0 / span, "extent": span, "n_events": int(pos.size),
            "method": method, "bin_width": bin_width}


def resample(x, rate, new_rate):
    """Resample a signal to *new_rate* (Fourier method).

    Returns ``(samples, new_rate)``.

    Sample ``k`` is the band-limited signal at time ``k / new_rate``, also when
    ``len(x) * new_rate / rate`` is not a whole number (the length is then rounded).
    The record is treated as periodic, so its two ends influence each other.
    """
    from scipy.signal import czt, resample as _rs
    rate = require_positive_finite(rate, "rate", "resample")
    new_rate = require_positive_finite(new_rate, "new_rate", "resample")
    x = _require_finite(x)
    exact = len(x) * new_rate / rate
    n = max(1, int(round(exact)))
    if abs(exact - n) <= 1e-12 * n:                  # n samples span the record exactly
        return _rs(x, n), new_rate
    # scipy's resample spreads n samples over the whole record, i.e. at the rate
    # n * rate / len(x). Evaluate the same Fourier series at k / new_rate instead.
    X = np.fft.rfft(x)
    X = X[:np.searchsorted(np.arange(X.size) * (rate / len(x)), 0.5 * new_rate)]
    X[1:] *= 2.0
    if len(x) % 2 == 0 and X.size == len(x) // 2 + 1:
        X[-1] *= 0.5                                 # Nyquist has no mirrored partner
    y = czt(X, m=n, w=np.exp(2j * np.pi * rate / (new_rate * len(x))))
    return y.real / len(x), new_rate


def _round_keep(v, decimals, sig):
    """``round(v, decimals)``、ただし小さい値でも有効数字 ``sig`` 桁は残す(abs-floor2)。

    小数点以下の桁数で丸めると、振幅 1e-9 の信号(m 単位の振動・ひずみ)の rms が 0 に潰れる。
    ``|v| >= 10**(sig - 1 - decimals)`` では従来の ``round(v, decimals)`` と同じ値。
    """
    v = float(v)
    if v == 0.0 or not math.isfinite(v):
        return v
    return round(v, max(int(decimals), int(sig) - 1 - int(math.floor(math.log10(abs(v))))))


def signal_features(x, rate=1.0):
    """A compact acoustic/vibration feature vector for anomaly detection:
    ``rms``, ``peak``, ``crest_factor``, ``zcr``, ``spectral_centroid`` (Hz),
    ``peak_freq`` (Hz), ``bandwidth`` (Hz). All finite — a NaN / Inf sample raises
    ``ValueError`` rather than producing NaN features (an empty signal too, since 2026-10-12;
    it used to give zeros).

    The three spectral entries are built on :func:`spectrum`, but every one of
    them is a *ratio* of magnitudes (``argmax``, a magnitude-weighted mean, a
    magnitude-weighted spread), so the raw ``|rfft|`` convention documented there
    cancels out and these numbers are unaffected by it. ``rms``, ``peak`` and
    ``crest_factor`` are computed in the time domain and never touch the FFT.

    Empty input (``x`` with 0 elements) raises ``ValueError``.
    """
    if (len(x) if isinstance(x, (list, tuple)) else np.asarray(x).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("signal_features: x is empty — pass at least one element")
    rate = require_positive_finite(rate, "rate", "signal_features")
    x = _require_finite(x)
    if x.size == 0:
        return {k: 0.0 for k in ("rms", "peak", "crest_factor", "zcr",
                                 "spectral_centroid", "peak_freq", "bandwidth")}
    r = rms(x)
    peak = float(np.max(np.abs(x)))
    freqs, mag = spectrum(x, rate)
    # 床を足さない(abs-floor2): 以前の ``mag.sum() + 1e-12`` は振幅 1e-9 以下の信号で
    # 重心・帯域を 0 側へ潰した(比なので振幅の尺度に依らないはずの量)。
    msum = float(mag.sum())
    if not msum > 0.0:
        msum = 1.0                      # 全部 0 の信号: 分子も 0 なので重心・帯域は 0
    centroid = float((freqs * mag).sum() / msum)
    peak_freq = float(freqs[int(np.argmax(mag))])
    bandwidth = float(np.sqrt(((freqs - centroid) ** 2 * mag).sum() / msum))
    return {
        "rms": _round_keep(r, 6, 6),
        "peak": _round_keep(peak, 6, 6),
        "crest_factor": round(peak / r, 4) if r > 0.0 else 0.0,
        "zcr": round(zero_crossing_rate(x), 6),
        "spectral_centroid": _round_keep(centroid, 3, 3),
        "peak_freq": _round_keep(peak_freq, 3, 3),
        "bandwidth": _round_keep(bandwidth, 3, 3),
    }


# ------------------------------------------------------------------------- #
# 2-D で入れた族の 1 次元版
# ------------------------------------------------------------------------- #
def local_std(x, window=9):
    """Rolling standard deviation with a stated error bound.

    The 1-D counterpart of the image operator ``local_std`` (HALCON's
    ``deviation_image``): the variance is taken after subtracting the mean
    (``E[x^2] - E[x]^2`` loses its significant digits on a signal that sits far
    from zero), unbiased by ``n/(n-1)``, and the residual bias of the square root
    removed by ``c4(n)``, so the estimate of ``sigma`` itself is unbiased.

    *window* is the number of samples in the sliding window, **rounded up to the
    next odd number** so the window can be centred (10 becomes 11). The error
    bound below is computed from the window actually used, so the number quoted
    stays true. The 2-D side does the same thing — ``_k(a)`` snaps the knob to
    3/5/7/9 — and the typed bridge that exposes this op as ``tb_local_std``
    scales the knob continuously, so an even value arrives whenever the knob
    lands between two odd ones.
    **The relative standard error of each estimate is ``1/sqrt(2(n-1))``** —
    35 % for a 5-sample window, 11 % for 41. Quote it next to any noise figure:
    a rolling sigma over 9 samples is +- 25 %, which is wider than most of the
    changes people try to read off it.

    Returns an array the same length as *x* (the ends are reflected).
    """
    x = _require_finite(x)
    n = int(window)
    if n < 3:
        raise ValueError("window must be >= 3 samples, got %r" % (window,))
    if n % 2 == 0:
        n += 1                                   # 中心を取れるよう次の奇数へ
    if x.size < n:
        raise ValueError("signal shorter than the window (%d < %d)" % (x.size, n))
    pad = n // 2
    xp = np.pad(np.asarray(x, np.float64) - float(np.mean(x)), pad, mode="reflect")
    win = np.lib.stride_tricks.sliding_window_view(xp, n)
    var = win.var(axis=-1, ddof=1)
    return np.sqrt(var) / _c4(n)


def _c4(n: int) -> float:
    """``sqrt(2/(n-1)) * Gamma(n/2)/Gamma((n-1)/2)`` ~ ``1 - 1/(4n)``."""
    from scipy.special import gammaln
    import math
    return math.sqrt(2.0 / (n - 1)) * math.exp(gammaln(n / 2.0) - gammaln((n - 1) / 2.0))


def quantize(x, bits=8, mode="round", dither: str | None = None, seed=0):
    """Scalar quantiser with the error model stated, plus optional dither.

    *bits* sets the number of levels ``L = 2**bits`` over the signal's own
    min..max range. *mode* is ``"round"`` (mid-tread, unbiased) or ``"truncate"``
    (floor, the convention PIL's posterize and most fixed-point casts use).

    **The two differ by more than a rounding convention.** With step
    ``Delta = range/(L-1)`` both have error variance ``Delta**2/12``, but
    truncation also carries a mean of ``-Delta/2``, so its mean square error is

        truncate:  Delta**2/12 + (Delta/2)**2 = Delta**2/3
        round:     Delta**2/12

    — a factor of **4**. Anything that measures a level (not just displays it)
    must round.

    *dither* adds noise **before** quantising so the error stops being a function
    of the signal: ``"tpdf"`` (triangular, the audio standard — two uniform draws
    summed, so the error's variance no longer depends on the sample value) or
    ``"rpdf"`` (one uniform draw). Dither raises the total error power but removes
    the correlation that makes quantisation audible as distortion rather than as
    hiss. ``seed`` fixes the draw so the op stays deterministic.

    **Applicability.** (1) The range is taken from *this* signal, so two signals
    quantised separately do not share a scale. (2) ``bits=1`` with no dither is a
    comparator, not a quantiser — the error model does not apply. (3) The error
    model assumes the signal moves by more than a step between samples; on a flat
    stretch the error is a constant offset, not noise.

    Empty input (``x`` with 0 elements) raises ``ValueError``.
    """
    if (len(x) if isinstance(x, (list, tuple)) else np.asarray(x).size) == 0:   # ★2026-10-12 空入力の方針 A: 黙って値を返さず、何が空かを名指しで拒否
        raise ValueError("quantize: x is empty — pass at least one element")
    x = _require_finite(x)
    if x.size == 0:
        return np.asarray(x, np.float64)
    bits = require_int_param(bits, "bits", "quantize", minimum=1)
    if not 1 <= bits <= 24:
        raise ValueError("bits must be 1..24, got %r" % (bits,))
    lo, hi = float(np.min(x)), float(np.max(x))
    if hi <= lo:
        return np.asarray(x, np.float64)
    L = 1 << bits
    step = (hi - lo) / float(L - 1)
    u = (np.asarray(x, np.float64) - lo) / step
    if dither is not None:
        rng = np.random.default_rng(int(seed))
        if dither == "tpdf":
            u = u + rng.random(u.shape) + rng.random(u.shape) - 1.0
        elif dither == "rpdf":
            u = u + rng.random(u.shape) - 0.5
        else:
            raise ValueError("dither must be None, 'tpdf' or 'rpdf', got %r" % (dither,))
    if mode == "round":
        q = np.round(u)
    elif mode == "truncate":
        q = np.floor(u)
    else:
        raise ValueError("mode must be 'round' or 'truncate', got %r" % (mode,))
    return lo + np.clip(q, 0, L - 1) * step


def companding_mu_law(x, mu=255.0, bits=8):
    """mu-law companding — the G.711 curve, used here on any 1-D signal.

    Compress with ``F(v) = sign(v) * ln(1 + mu|v|) / ln(1 + mu)`` on the signal
    scaled to ``[-1, 1]``, quantise uniformly, expand back. The steps end up fine
    near zero and coarse near full scale, which is the right allocation when the
    interesting part of the signal is small compared with its peaks — speech,
    vibration, anything with a large crest factor.

    **This is where mu-law comes from**: the image operator
    ``companding_mu_law`` is the same curve applied to intensity. Reporting both
    keeps the family honest about which dimension the technique was designed for.

    **Applicability — it is the crest factor that decides.** Measured on a sine
    of amplitude *A* with one sample pinned at full scale, so the crest factor is
    exactly ``1/A`` (mean square error relative to a uniform quantiser):

        crest 50    4 bit 0.011   6 bit 0.014     (about 90x better)
        crest 20    4 bit 0.122   6 bit 0.101
        crest 6.7   4 bit 0.613   6 bit 0.616
        crest 2.0   4 bit 4.22    6 bit 6.03      (several times WORSE)

    So the rule is **crest factor above roughly 7** — speech, vibration, impact.
    Below that, a plain uniform quantiser wins and mu-law actively hurts.
    ★Note the peak is a **single sample**: on random signals of the same family
    the advantage swung between 0.55 and 0.87 purely with the seed, because the
    largest excursion sets the scale. Measure the crest factor of *your* signal,
    do not assume it from the distribution.

    Other limits: ``mu`` near 0 degenerates to uniform quantisation (that is how
    you check the curve is doing anything), and the curve is fixed — unlike a
    Lloyd-Max codebook fitted to the signal — which is the point when values must
    stay comparable across recordings.
    """
    x = _require_finite(x)
    if x.size == 0:
        return np.asarray(x, np.float64)
    mu = float(mu)
    if mu < 0.0:
        raise ValueError("mu must be >= 0, got %r" % (mu,))
    peak = float(np.max(np.abs(x)))
    if peak <= 0.0:
        return np.asarray(x, np.float64)
    v = np.asarray(x, np.float64) / peak
    if mu == 0.0:
        y = v
    else:
        y = np.sign(v) * np.log1p(mu * np.abs(v)) / np.log1p(mu)
    yq = quantize(y, bits=int(bits), mode="round")
    if mu == 0.0:
        out = yq
    else:
        out = np.sign(yq) * (np.expm1(np.abs(yq) * np.log1p(mu))) / mu
    return out * peak
