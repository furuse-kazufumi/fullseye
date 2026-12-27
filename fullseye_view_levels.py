# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Histograms without false gaps: the values of a picture lie on steps, and a bar must hold the same number of steps as its neighbours.

An 8 bit photograph has whole numbers; divided by 255 it has 256 different values, 1/255 apart. Bars that do not begin between two
steps hold now one step, now two, or none, and the picture seems to have gaps that it does not have."""
import math

import numpy as np

SCALES = (255, 1023, 4095, 65535)                                # 8, 10, 12 and 16 bits, divided by their largest value


def scale_of(array):
    """The largest whole number by which a picture has been divided: 1 for whole numbers, 255 for 8 bit as 0..1, or ``None`` for real numbers."""
    array = np.asarray(array)
    if array.dtype.kind in "bui":
        return 1
    if array.dtype.kind != "f" or not array.size:
        return None
    flat = array.reshape(-1)
    for part in (flat[::max(1, flat.size // 5000)], flat):       # most pictures are told by a few values
        part = part[np.isfinite(part)].astype(np.float64)
        if not part.size or part.min() < 0 or part.max() > 1:
            return None
        room = 1e-3 if array.dtype.itemsize < 8 else 1e-6
        found = [n for n in SCALES if np.abs(part * n - np.rint(part * n)).max() < (room if n < 65535 else 10 * room)]
        if not found:
            return None
    return found[0]


def bar_borders(low, high, bins):
    """Borders between whole numbers from *low* to *high*, at most *bins* bars, each for equally many numbers."""
    low, high = math.floor(low), math.ceil(high)
    wide = max(1, math.ceil((high - low + 1) / bins))
    count = math.ceil((high - low + 1) / wide)
    return low - 0.5 + wide * np.arange(count + 1, dtype=np.float64)


def histogram(array, bins, low=None, high=None):
    """``(counts, edges)`` like ``numpy.histogram``, with at most *bins* bars; the borders lie between the steps of the values. Only values from
    *low* to *high* (both included) are counted, also where the first and the last bar reach beyond them."""
    values = np.asarray(array).reshape(-1)
    scale = scale_of(values)
    values = values[np.isfinite(values)].astype(np.float64) if values.dtype.kind == "f" else values.astype(np.float64)
    if not values.size:
        return np.zeros(bins, np.int64), np.linspace(0.0, 1.0, bins + 1)
    low, high = float(values.min()) if low is None else low, float(values.max()) if high is None else high
    if scale is None or high <= low and scale != 1:
        return np.histogram(values, bins, (low, high))
    low, high = round(low * scale, 6), round(high * scale, 6)
    edges, steps = bar_borders(low, high, bins), np.rint(values * scale)
    counts = np.histogram(steps[(steps >= low) & (steps <= high)], edges)[0]
    return counts, edges / scale
