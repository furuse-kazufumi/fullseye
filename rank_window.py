"""Exact float order statistics for image windows / 画像窓のビット厳密な浮動小数点順位選択。"""

import os
from functools import cache
from importlib import import_module
from math import isqrt
from typing import NamedTuple

import numpy as np

from lazy_scipy import ndimage
import native_gate


_FLOAT_BITS = {np.dtype("float32"): (np.uint32, 1 << 31),
               np.dtype("float64"): (np.uint64, 1 << 63)}
_PAD = {"reflect": "symmetric", "mirror": "reflect", "nearest": "edge", "constant": "constant", "wrap": "wrap"}
_COLUMN_SORT = {
    1: (),
    3: ((0, 1), (1, 2), (0, 1)),
    5: ((0, 1), (3, 4), (2, 4), (2, 3), (0, 3), (0, 2), (1, 4), (1, 3), (1, 2)),
    7: ((0, 6), (2, 3), (4, 5), (0, 2), (1, 4), (3, 6), (0, 1), (2, 5),
        (3, 4), (1, 2), (4, 6), (2, 3), (4, 5), (1, 2), (3, 4), (5, 6)),
}


class Selection(NamedTuple):
    """Selected images and the kernel that produced them / 順位画像と実際に使ったカーネル。"""

    images: tuple[np.ndarray, ...]
    kernel: str


def _merge(left, right, steps):
    """Odd-even merge of two sorted wire lists / ソート済みワイヤ列を奇偶マージする。"""
    if not left or not right:
        return left + right
    if len(left) == len(right) == 1:
        steps.append((left[0], right[0]))
        return left + right
    even = _merge(left[::2], right[::2], steps)
    odd = _merge(left[1::2], right[1::2], steps)
    wires = [wire for pair in zip(even, odd) for wire in pair] + even[len(odd):]
    steps.extend(zip(wires[1::2], wires[2::2]))
    return wires


@cache
def _network(heights, ranks):
    """Build and prune a merge network / マージ網を作り、不要な出力を刈り込む。"""
    if heights == (3, 3, 3) and ranks == (4,):
        # Middle of max(column lows), median(column middles), min(column highs).
        # 各列の最小値の最大、中央の中央値、最大値の最小から中央値を取る。
        return ((0, 3, 2), (3, 6, 2), (2, 5, 1), (2, 8, 1),
                (1, 4, 3), (4, 7, 1), (1, 4, 2),
                (6, 4, 3), (4, 2, 1), (6, 4, 2)), (4,)
    steps = []
    columns = []
    first = 0
    for height in heights:
        columns.append(list(range(first, first + height)))
        first += height
    while len(columns) > 1:
        columns = [_merge(columns[i], columns[i + 1], steps) if i + 1 < len(columns)
                   else columns[i] for i in range(0, len(columns), 2)]
    outputs = tuple(columns[0][rank] for rank in ranks)
    live = set(outputs)
    pruned = []
    for low, high in reversed(steps):
        writes = (low in live) + 2 * (high in live)
        if writes:
            pruned.append((low, high, writes))
            live.update((low, high))
    return tuple(reversed(pruned)), outputs


@cache
def _native_network(heights, ranks):
    steps, outputs = _network(heights, ranks)
    first = 0
    sort_columns = []
    for height in heights:
        sort_columns.extend((first + low, first + high, 3) for low, high in _COLUMN_SORT[height])
        first += height
    return tuple(sort_columns) + steps, outputs


def _compare(wires, temp, low, high, writes):
    if writes == 3:
        np.minimum(wires[low], wires[high], out=temp)
        np.maximum(wires[low], wires[high], out=wires[high])
        wires[low], temp = temp, wires[low]
    elif writes == 1:
        np.minimum(wires[low], wires[high], out=wires[low])
    else:
        np.maximum(wires[low], wires[high], out=wires[high])
    return temp


def _numpy_select(padded, shape, columns, ranks, strip_rows):
    """Sort vertical columns once per strip / 各帯の縦列を一度だけ整列する。"""
    height, width = shape
    heights = tuple(stop - start for start, stop in columns)
    steps, outputs = _network(heights, ranks)
    padded_width = padded.shape[1]
    groups = tuple(dict.fromkeys(columns))
    count = sum(heights)
    vertical = np.empty((sum(stop - start for start, stop in groups), strip_rows, padded_width),
                        dtype=padded.dtype)
    temporary = np.empty((strip_rows, padded_width), dtype=padded.dtype)
    work = np.empty((count + 1, strip_rows, width), dtype=padded.dtype)
    result = tuple(np.empty(shape, dtype=padded.dtype) for _ in ranks)
    for top in range(0, height, strip_rows):
        rows = min(strip_rows, height - top)
        sorted_columns = {}
        first = 0
        temp = temporary[:rows]
        for start, stop in groups:
            size = stop - start
            wires = list(vertical[first:first + size, :rows])
            for offset, wire in enumerate(wires, start):
                np.copyto(wire, padded[top + offset:top + offset + rows])
            for low, high in _COLUMN_SORT[size]:
                temp = _compare(wires, temp, low, high, 3)
            sorted_columns[start, stop] = wires
            first += size
        wires = list(work[:-1, :rows])
        first = 0
        for x, column in enumerate(columns):
            for source in sorted_columns[column]:
                np.copyto(wires[first], source[:, x:x + width])
                first += 1
        temp = work[-1, :rows]
        for low, high, writes in steps:
            temp = _compare(wires, temp, low, high, writes)
        for output, wire in zip(result, outputs):
            np.copyto(output[top:top + rows], wires[wire])
    return result


@cache
def disk_spans(radius):
    """Half-open occupied chord for each disk row / 円板の各行の半開区間。"""
    return tuple((radius - extent, radius + extent + 1)
                 for extent in (isqrt(radius * radius - dy * dy)
                                for dy in range(-radius, radius + 1)))


@cache
def _columns(size, spans):
    kh, kw = size
    if spans is None:
        return ((0, kh),) * kw
    tops = (next(row for row, (lo, hi) in enumerate(spans) if lo <= x < hi) for x in range(kw))
    return tuple((top, kh - top) for top in tops)


@cache
def _native_module():
    if not native_gate._native_candidate() or not native_gate.LEDGER_PATH.is_file():
        return None
    try:
        module = import_module("fullseye_native")
    except Exception:  # noqa: BLE001 - optional extension / オプションの拡張
        return None
    if (getattr(module, "__version__", None) == native_gate._package_version()
            and getattr(module, "CONTRACT_VERSION", None) == native_gate._CONTRACT_VERSION):
        return module
    return None


def _choose(shape, size, dtype, ranks, spans, native, native_only):
    """Choose by measured window, layout and image sizes / 実測した窓・配置・画像サイズで選ぶ。"""
    height, width = shape
    if dtype not in _FLOAT_BITS or min(shape) < 8 or height * width < 4096:
        return None
    kh, kw = size
    if min(size) < 3 or max(size) > 31 or not all(side % 2 for side in size):
        return None
    area = sum(end - start for start, end in spans) if spans else kh * kw
    if ranks[0] == 0 or ranks[-1] == area - 1:
        return None
    small = max(size) <= 5
    if native is not None and dtype == np.dtype("float64"):
        # These wide-image cases favor the shared-column NumPy network.
        # 画像が大きいとき、これらの窓は列共有の NumPy 比較網が速い。
        if not native_only and height * width >= 1024 ** 2:
            if (size == (5, 3) or (size == (3, 3) and spans is None and ranks == (4,))
                    or (size == (7, 7) and spans is not None)):
                return "numpy"
        if (small and hasattr(native, "rank_network_f64")
                and (native_only or getattr(native, "rank_network_simd", lambda: False)())):
            return "network"
        if max(size) >= 7 and hasattr(native, "rank_histogram_f64"):
            return "histogram"
    if max(size) <= 7:
        return "numpy"
    return None


def select(image, size, ranks, *, mode="reflect", spans=None, native=None,
           native_only=False, allow_native=True):
    """Return selected ranks or None to use the reference / 順位画像を返す。対象外なら既存実装を使う。

    Only finite float32/float64 images without negative zero are eligible.
    負のゼロを持たない有限の float32/float64 画像だけを処理する。
    """
    if type(image) is not np.ndarray or image.ndim != 2 or mode not in _PAD:
        return None
    if native is None and allow_native and image.size >= 4096 and image.dtype == np.dtype("float64"):
        backend = os.environ.get("FULLSEYE_FILTERS_BACKEND", "auto").strip().lower()
        if backend in {"auto", "native"}:
            native = _native_module()
            native_only = backend == "native" and native is not None
    route = _choose(image.shape, size, image.dtype, ranks, spans, native, native_only)
    if route is None or (native_only and route == "numpy"):
        return None
    bits, negative_zero = _FLOAT_BITS[image.dtype]
    # SciPy's tie selection for signed zero and its NaN handling depend on its algorithm.
    # 符号付きゼロの同順位処理と NaN の扱いは SciPy のアルゴリズムに依存する。
    samples = image.view(bits)
    first = samples[0, 0]
    if (not native_only and mode != "constant" and first == samples[-1, -1]
            and first == samples[image.shape[0] // 2, image.shape[1] // 2]
            and (samples == first).all()):
        if first == negative_zero or not np.isfinite(image[0, 0]):
            return None
        return Selection(tuple(image.copy() for _ in ranks), "constant")
    if not np.isfinite(image).all() or (samples == negative_zero).any():
        return None
    kh, kw = size
    padded = np.ascontiguousarray(np.pad(image, ((kh // 2,) * 2, (kw // 2,) * 2), mode=_PAD[mode]))
    if route != "numpy":
        try:
            if route == "histogram":
                values = native.rank_histogram_f64(padded, image.shape, kw, spans or ((0, kw),) * kh, ranks)
            else:
                columns = _columns(size, spans)
                heights = tuple(stop - start for start, stop in columns)
                steps, outputs = _native_network(heights, ranks)
                values = native.rank_network_f64(padded, image.shape, size, columns, steps, outputs)
        except (TypeError, ValueError, RuntimeError, OSError):
            # Keep the caller's original fallback on optional-kernel failures.
            # 任意カーネルが失敗した場合は呼び出し元の従来経路に戻る。
            return None
        return Selection(tuple(values), route)
    columns = _columns(size, spans)
    strip_rows = max(8, min(256, 196608 // ((kh + kh * kw + 1) * padded.shape[1])))
    values = _numpy_select(padded, image.shape, columns, ranks, min(image.shape[0], strip_rows))
    return Selection(values, route)


def median_filter(image, size, *, mode="reflect", allow_native=True):
    """Rectangular median with the original SciPy fallback / 矩形中央値と従来の SciPy 経路。"""
    window = (size, size) if isinstance(size, int) else size
    selected = select(image, window, (window[0] * window[1] // 2,), mode=mode,
                      allow_native=allow_native)
    return ndimage.median_filter(image, size=size, mode=mode) if selected is None else selected.images[0]


def percentile_filter(image, size, percentile):
    """Select the same discrete percentile as SciPy / SciPy と同じ離散分位点を選ぶ。"""
    selected = None
    if 0 <= percentile < 100:
        selected = select(image, (size, size), (int(size * size * percentile / 100.0),))
    return ndimage.percentile_filter(image, percentile, size=size) if selected is None else selected.images[0]


def trimmed_mean(image, size):
    """Average the original two percentile images / 従来どおり二つの分位点画像を平均する。"""
    count = size * size
    selected = select(image, (size, size), (int(count * 0.2), int(count * 0.8)))
    if selected is None:
        lo = ndimage.percentile_filter(image, 20, size=size)
        hi = ndimage.percentile_filter(image, 80, size=size)
    else:
        lo, hi = selected.images
    return (lo + hi) / 2
