# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Charts of the numbers in a picture, and the way back from a chart to the pixels. NumPy (Pillow for PNG), no Qt.

One idea carries everything: each chart gives every pixel a CODE of at most 16 bits (its grey level; its hue and colourfulness; its place in a
2-D histogram). The codes are counted once. A selection is then a table with one yes or no per code, so its share is a sum over the counts and
its pixels are ``table[codes]``: chart and picture cannot disagree, and a drag never touches the numbers of the picture again.

* :class:`Model` - state, selection, gestures (``press``, ``drag``, ``release``), numbers, one sentence, PNG, SVG and CSV.
* :func:`threshold`, :func:`hue_range`, :func:`feature_box` - what the commands of a finished selection call.
* :func:`chart`, :func:`pack` - the message for the viewer (``fullseye.show(x, kind="chart")``).
* :func:`register_drawing` - further kinds of charts, written as static functions.
"""
from __future__ import annotations

from _data_kind import _kind_keywords

import csv
import io
import math
import os
import re
import sys
from defs_io import _open_temporary
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import studio_theme
from fullseye_view_tips import Cut
from fullseye_view_chart_draw import Scene, angle_ticks, log_ticks, pillow_width, tick_texts, ticks, to_pillow, to_svg
from fullseye_view_chart_words import LANGUAGES, WORDS, decimal, grouped, percent, word
from fullseye_view_levels import scale_of

VIEWS = ("histogram", "hue", "profile", "joint", "scatter")
CHANNELS = ("grey", "red", "green", "blue")
FEATURES = ("grey", "red", "green", "blue", "hue", "chroma", "brightness", "gradient")
COLOUR_ONLY = ("red", "green", "blue", "hue", "chroma", "brightness")
QUICK_PIXELS = 1_000_000                                         # first look at a large picture: about so many of its pixels
DIRECT_PIXELS = 3_000_000                                        # up to here everything is computed at once
FINE = 4096                                                      # steps for numbers that are not whole
HUES, CHROMAS = 720, 91                                          # half degrees; 720 * 91 codes fit into 16 bits
NONE = 65535                                                     # the code of a pixel without a finite value
MAX_PICTURES = 8
#: Curves of several pictures: told apart also by people who do not see red and green, and by their dashes.
CURVES = {True: ("#56B4E9", "#E69F00", "#2FC496", "#E58FC0", "#F0E442", "#FF7A33", "#9FB4FF", "#C8C8C8"),
          False: ("#0072B2", "#B35C00", "#00795A", "#A8447F", "#7A6A00", "#C23B00", "#3D50C8", "#555555")}
DASHES = (None, (6, 3), (2, 2), (8, 3, 2, 3))
RGB = {True: {"red": "#ff6b6b", "green": "#4cd07d", "blue": "#6ea8ff"}, False: {"red": "#c8242b", "green": "#15803d", "blue": "#1d4ed8"}}
RAMP = {True: ("#254b66", "#2b7fa8", "#4db6ac", "#c5e17a", "#fff6c2"), False: ("#b9d7e8", "#6fb1d3", "#2f7fb5", "#1d4f8c", "#10244a")}

#: Further charts: name -> function, or "module:function" that is loaded when the chart is first asked for.
DRAWINGS = {}


def register_drawing(name, function, words=None):
    """Add a chart written as a static function. It then has a place in the menu, in ``view NAME`` and in every way out (PNG, SVG).

    ``function(data, width, height, dark, lang)`` gets ``data = {"images": [arrays], "names": [...], "line": ((x, y), (x, y)) or None,
    "selection": facts or None, "mask": function that returns the selected pixels}`` and returns a ``Scene``, any drawing of the package
    (``fullseye_diagram_format.as_drawing``), a Pillow image or a uint8 array (H, W, 3 or 4). *function* may be the text ``"module:function"``. *words*: {"en": ..., "ja": ...} for the menu."""
    if name in VIEWS or not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", str(name)):
        raise ValueError("the name of a chart is a word in small letters that is not used yet (%s), not %r" % (", ".join(VIEWS), name))
    if not callable(function) and not re.fullmatch(r"[\w.]+:\w+", str(function)):
        raise ValueError('a chart is a function, or the text "module:function", not %r' % (function,))
    DRAWINGS[name] = function
    if words:
        WORDS[name] = dict(words)


# --------------------------------------------------------------------------- #
# numbers -> codes
# --------------------------------------------------------------------------- #
def as_image(value, name="image"):
    """*value* as (H, W) or (H, W, 3) of numbers, checked. ``ValueError`` says what was expected."""
    array = np.asarray(value)
    shape = "x".join(map(str, array.shape)) or "one number"
    if array.dtype.kind not in "buif":
        raise ValueError("%s: expected a picture of numbers, got %s" % (name, "values of the type %s" % array.dtype))
    if array.ndim == 3 and array.shape[2] == 1:
        array = array[:, :, 0]
    if array.ndim == 3 and array.shape[2] == 4:
        array = array[:, :, :3]                                  # transparency is no number of the picture
    if array.ndim != 2 and not (array.ndim == 3 and array.shape[2] == 3):
        raise ValueError("%s: expected (height, width) or (height, width, 3), got %s" % (name, shape))
    if array.size == 0:
        raise ValueError("%s: the picture is empty (%s)" % (name, shape))
    if array.dtype.kind == "f" and array.dtype.itemsize not in (4, 8):
        array = array.astype(np.float32 if array.dtype.itemsize == 2 else np.float64)
    if not array.dtype.isnative:
        array = array.astype(array.dtype.newbyteorder("="))
    return array


def grey_of(block):
    """Grey from red, green, blue (0.299, 0.587, 0.114); whole numbers are rounded as Pillow does it."""
    if block.ndim == 2:
        return block
    if block.dtype in (np.uint8, np.uint16):
        r, g, b = (block[..., i].astype(np.uint32) for i in range(3))
        return ((r * np.uint32(19595) + g * np.uint32(38470) + b * np.uint32(7471) + np.uint32(32768)) >> np.uint32(16)).astype(block.dtype)
    kind = np.float32 if block.dtype == np.float32 else np.float64
    with np.errstate(over="ignore", invalid="ignore"):
        grey = block[..., 0] * kind(0.299) + block[..., 1] * kind(0.587) + block[..., 2] * kind(0.114)
    return grey if block.dtype.kind == "f" else np.rint(grey).astype(np.int64)


def limits(array):
    """Smallest and largest finite value, or ``None``."""
    if array.dtype.kind == "b":
        return 0, 1
    if array.dtype.kind in "ui":
        return int(array.min()), int(array.max())
    low, high = np.inf, -np.inf
    rows = max(1, (1 << 20) // max(1, array[0].size))
    for start in range(0, len(array), rows):
        part = array[start:start + rows]
        a, b = float(np.min(part)), float(np.max(part))
        if not (math.isfinite(a) and math.isfinite(b)):
            part = part[np.isfinite(part)]
            if not part.size:
                continue
            a, b = float(part.min()), float(part.max())
        low, high = min(low, a), max(high, b)
    return (low, high) if high >= low else None


class Levels:
    """The common value axis of all pictures of a chart: value <-> code. Whole numbers keep each of their levels as long as 65,536 are
    enough; everything else gets 4,096 equal steps, and a step begins exactly at the number that :meth:`low` gives."""

    def __init__(self, pictures):
        found = [f for f in (limits(p.array) for p in pictures) if f is not None]
        if not found:
            raise ValueError("no finite number")
        low, high = min(f[0] for f in found), max(f[1] for f in found)
        self.whole = all(p.array.dtype.kind in "bui" for p in pictures) and high - low <= 65535
        self.least, self.most = low, high                        # of the numbers themselves
        if self.whole:
            self.offset = 0 if low >= 0 and high <= 65535 else low
            small = all(p.array.dtype in (np.uint8, np.bool_) for p in pictures)
            top = 1 if all(p.array.dtype == bool for p in pictures) else 255 if small or 0 <= low and high <= 255 else (
                (1 << int(high).bit_length()) - 1 if low >= 0 and high <= 65535 else high - low)
            self.count = max(2, top + 1)
            self.type = np.uint8 if small else np.uint16
            self.full = small or not self.offset and all(p.array.dtype == np.uint16 for p in pictures)       # the numbers are the codes
            self.fine = False
            return
        self.grain, self.scale = 1, None                         # steps of this axis that belong to one value of the picture
        if low >= 0 and high <= 1:                               # the usual range for pictures: the same axis for all of them
            low, high = 0.0, 1.0
            scales = {scale_of(p.array) for p in pictures if p.array.dtype.kind == "f"}
            scale = scales.pop() if len(scales) == 1 and all(p.array.dtype.kind == "f" for p in pictures) else None
            if scale:                                            # 8 bit as 0..1: each of the 256 values gets 16 steps of its own, and none is left empty
                low, high = -0.5 / scale, 1 + 0.5 / scale
                self.grain, self.scale = max(1, FINE // (scale + 1)), scale
        self.fine = self.scale is None                           # a step holds different numbers: a typed limit can lie inside of it
        low, high = float(low), float(high)
        if low == high:
            low, high = low - max(1.0, abs(low) * 0.5), high + max(1.0, abs(high) * 0.5)
        self.offset, self.count, self.type, self.full = 0, FINE, np.uint16, False
        self.kind = np.float32 if all(p.array.dtype == np.float32 for p in pictures) else np.float64
        self.shrink = 0.25 if self.kind is np.float64 else 1.0   # the difference of two huge numbers must not overflow
        if self.kind is np.float32 and not math.isfinite(float(np.float32(high) - np.float32(low))):
            self.kind, self.shrink = np.float64, 0.25
        self.first = self.kind(low * self.shrink)
        span = float(self.kind(high * self.shrink) - self.first)
        self.factor = self.kind(FINE / span) if span > 0 else self.kind(np.inf)
        if not np.isfinite(self.factor):
            raise ValueError("the numbers differ by less than can be told apart (%g)" % (high - low))
        self.start, self.stop = low, high
        self.edges = self._edges(low, high)

    def _step(self, values):
        with np.errstate(over="ignore", invalid="ignore"):
            place = np.floor((values.astype(self.kind) * self.kind(self.shrink) - self.first) * self.factor)
        return place

    def _edges(self, low, high):
        """The first number of each step, found by halving: rounding cannot move a pixel to the other side of a threshold."""
        want = np.arange(1, FINE)
        a, b = np.full(FINE - 1, low, self.kind), np.full(FINE - 1, high, self.kind)
        for _ in range(2200 if self.kind is np.float64 else 320):
            middle = a * self.kind(0.5) + b * self.kind(0.5)
            open_ = (middle > a) & (middle < b)
            if not open_.any():
                break
            right = self._step(middle) >= want
            b, a = np.where(open_ & right, middle, b), np.where(open_ & ~right, middle, a)
        return np.concatenate([[self.kind(low)], b, [self.kind(high)]])

    def codes(self, block):
        if self.whole:
            if self.full and block.dtype == self.type:
                return block
            return (block.astype(np.int64) - self.offset).astype(self.type) if self.offset else block.astype(self.type)
        place = self._step(block)
        good = np.isfinite(block)
        codes = np.clip(np.where(good, place, 0), 0, FINE - 1).astype(np.uint16)
        codes[~good] = NONE
        return codes

    # -- places on the axis: a level c covers c .. c + 1 ---------------------------------- #
    def place(self, value):
        """Where a value lies, in codes."""
        if self.whole:
            return float(value) - self.offset + 0.5
        return (float(value) * 0.25 - self.start * 0.25) / (self.stop * 0.25 - self.start * 0.25) * FINE

    def value(self, place):
        """The value at a place (for ticks and the wheel; not for a threshold)."""
        if self.whole:
            return place + self.offset - 0.5
        share = place / FINE
        return self.start * (1 - share) + self.stop * share

    def low(self, code):
        return int(code) + self.offset if self.whole else self.edges[int(code)]

    def high(self, code):
        """The largest value that still belongs to the level."""
        if self.whole:
            return int(code) + self.offset
        return self.edges[-1] if code >= FINE - 1 else np.nextafter(self.edges[int(code) + 1], self.kind(-np.inf))

    def between(self, low, high):
        """The codes of the levels from value *low* to value *high*; ``None`` when there are none."""
        if self.whole:
            a, b = math.ceil(low - self.offset - 1e-9), math.floor(high - self.offset + 1e-9)
        elif self.scale:                                         # the values themselves count, and both ends belong to the range
            first, last = (min(max(v, -1.0), 2.0) * self.scale for v in (low, high))
            each = FINE / (self.scale + 1)
            first, last = math.ceil(first - 1e-3), math.floor(last + 1e-3)
            a, b = math.floor(first * each), math.ceil((last + 1) * each) - 1
            if first > last:
                return None
        else:
            a, b = self.place(low), self.place(high)
            a = round(a) if abs(a - round(a)) < 2e-3 else math.floor(a)
            b = round(b) - 1 if abs(b - round(b)) < 2e-3 and round(b) > a else math.floor(b)
        a, b = max(0, a), min(self.count - 1, b)
        return (a, b) if a <= b else None

    def reach(self, low, high, kinds):
        """The first and the last step that can hold a number from *low* to *high* (``None``: open) in pictures whose numbers have one of the
        types *kinds*; ``None`` beside the axis. Both steps may hold other numbers as well: see :func:`_judged_pixels`."""
        if low is not None and low > self.stop or high is not None and high < self.start:
            return None
        found = []
        for limit, end in ((low, 0), (high, self.count - 1)):
            if limit is None:
                found.append([end])
                continue
            limit = min(max(float(limit), self.start), self.stop)
            found.append([int(self.codes(np.array([limit], kind if kind.kind == "f" else np.float64))[0]) for kind in kinds])
        return min(found[0]), max(found[1])

    def text(self, value, lang="en"):
        if self.whole:
            return "%d" % value
        digits = max(3, min(12, 1 + math.ceil(math.log10(max(1.0, FINE * max(abs(self.start), abs(self.stop)) / (self.stop - self.start))))
                            if self.stop - self.start < 1e300 else 4))
        return decimal("%.*g" % (digits, value), lang)

    def same(self, other):
        return other is not None and (self.whole, self.count, self.offset) == (other.whole, other.count, other.offset) and (
            self.whole or (self.start, self.stop) == (other.start, other.stop))


class Axis:
    """One axis of the 2-D histogram: at most 255 steps with their borders in units of the value."""

    def __init__(self, name, edges, whole=False, unit=""):
        self.name, self.edges, self.whole, self.unit = name, np.asarray(edges, np.float64), whole, unit
        self.count, self.steps_of = len(self.edges) - 1, None    # steps_of: the axis of whole numbers behind a scaled one, and the scale

    def value(self, place):
        i = min(self.count - 1, max(0, int(math.floor(place))))
        return float(self.edges[i] * (1 - (place - i)) + self.edges[i + 1] * (place - i))

    def place(self, value):
        i = min(self.count - 1, max(0, int(np.searchsorted(self.edges, value, "right")) - 1))
        width = self.edges[i + 1] - self.edges[i]
        return i + float((value - self.edges[i]) / width) if width else float(i)

    def between(self, low, high):
        a, b = self.place(low), self.place(high + (1 if self.whole else 0))
        a = round(a) if abs(a - round(a)) < 2e-3 else math.floor(a)
        b = round(b) - 1 if abs(b - round(b)) < 2e-3 and round(b) > a else math.floor(b)
        a, b = max(0, a), min(self.count - 1, b)
        return (a, b) if a <= b else None

    def low(self, step):
        return float(self.edges[step])

    def high(self, step):
        return float(self.edges[step + 1] - (1 if self.whole else 0))

    def text(self, value, lang="en"):
        return "%d" % round(value) if self.whole else decimal("%.4g" % value, lang)


class Codes:
    """The codes of the pixels (every *step*-th one in both directions) and how often each code occurs."""

    def __init__(self, array, counts, step, axes=None):
        self.array, self.step, self.axes = array, step, axes
        self.bad = int(counts[NONE]) if counts.size > NONE and axes is not False else 0
        self.counts = counts
        self.total = int(array.size)


_POOL = None


def _parallel(function, parts):
    """NumPy lets other threads run during its loops: two to four rows of blocks at the same time."""
    global _POOL
    parts = list(parts)
    if len(parts) < 2:
        return [function(p) for p in parts]
    if _POOL is None:
        _POOL = ThreadPoolExecutor(max_workers=max(2, min(4, os.cpu_count() or 2)), thread_name_prefix="chart")
    return list(_POOL.map(function, parts))


class Picture:
    """One picture of a chart: its numbers and the codes that have been computed from them."""

    KEPT = 4                                                     # sets of codes; one of them needs 48 MB for 24 million pixels

    def __init__(self, array, name="", path="", features=None):
        self.array, self.name, self.path = as_image(array, name or "image"), str(name), str(path)
        self.height, self.width = self.array.shape[:2]
        self.colour = self.array.ndim == 3
        self.features = OrderedDict()
        for key, plane in (features or {}).items():
            plane = as_image(plane, "feature %s" % key)
            if plane.shape != (self.height, self.width):
                raise ValueError("feature %s: expected one number per pixel (%dx%d), got %s"
                                 % (key, self.height, self.width, "x".join(map(str, plane.shape))))
            self.features[str(key)] = plane
        self.levels, self.range, self.done, self.places = None, None, OrderedDict(), None

    @property
    def pixels(self):
        return self.width * self.height

    def quick_step(self):
        return max(2, math.ceil(math.sqrt(self.pixels / QUICK_PIXELS)))

    # -- values ------------------------------------------------------------------------- #
    def raw(self, channel, rows=slice(None), columns=slice(None)):
        """The numbers of a channel as they are in the picture."""
        block = self.array[rows, columns]
        if not self.colour or channel == "grey":
            return grey_of(block)
        return block[..., CHANNELS.index(channel) - 1]

    def _hue(self, rows, columns):
        """``(hue in 0..6, colourfulness in 0..1)``: difference of the largest and the smallest channel, as a part of the full range.
        Dark noise stays in the middle of the wheel, which would not be so with the saturation of HSV."""
        block = self.array[rows, columns].astype(np.float32, copy=False)
        low, high = self.range
        if low or high != 1:
            block = (block - np.float32(low)) * np.float32(1 / (high - low))
        r, g, b = block[..., 0], block[..., 1], block[..., 2]
        top, bottom = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
        chroma = top - bottom
        with np.errstate(divide="ignore", invalid="ignore"):
            part = 1 / np.where(chroma > 0, chroma, np.float32(1))
            hue = np.where(top == r, (g - b) * part, np.where(top == g, (b - r) * part + 2, (r - g) * part + 4))
        hue = np.where(hue < 0, hue + 6, hue)
        return hue, chroma

    def _hue_codes(self, rows, columns):
        hue, chroma = self._hue(rows, columns)
        good = np.isfinite(chroma) & np.isfinite(hue)
        whole = good.all()
        if not whole:
            hue, chroma = np.where(good, hue, 0), np.where(good, chroma, 0)
        codes = np.minimum((hue * np.float32(HUES / 6)).astype(np.int32), HUES - 1) * CHROMAS
        codes += np.clip((chroma * np.float32(CHROMAS - 1) + np.float32(1e-4)).astype(np.int32), 0, CHROMAS - 1)
        codes = codes.astype(np.uint16)
        if not whole:
            codes[~good] = NONE
        return codes

    def _gradient(self, rows, step):
        """The slope of the grey values in value per pixel (central differences, at the border from the one neighbour there is)."""
        ys = np.arange(*rows.indices(self.height))
        xs = np.arange(0, self.width, step)

        def grey(y, x):
            return self.raw("grey", y, x).astype(np.float32 if self.array.dtype.itemsize < 8 else np.float64)
        with np.errstate(over="ignore", invalid="ignore"):
            if step == 1:
                first, last = max(0, ys[0] - 1), min(self.height, ys[-1] + 2)
                plane = grey(slice(first, last), slice(None))
                up, down = np.clip(ys - 1, 0, None) - first, np.clip(ys + 1, None, self.height - 1) - first
                gy = plane[down] - plane[up]
                middle = plane[ys - first]
                gx = np.zeros_like(middle)
                if self.width > 1:
                    gx[:, 1:-1] = middle[:, 2:] - middle[:, :-2]
                    gx[:, 0], gx[:, -1] = middle[:, 1] - middle[:, 0], middle[:, -1] - middle[:, -2]
                    gx[:, [0, -1]] *= 2
            else:
                down, up = np.minimum(ys + 1, self.height - 1), np.maximum(ys - 1, 0)
                gy = grey(down, slice(0, None, step)) - grey(up, slice(0, None, step))
                right, left = np.minimum(xs + 1, self.width - 1), np.maximum(xs - 1, 0)
                gx = grey(slice(*rows.indices(self.height)), right) - grey(slice(*rows.indices(self.height)), left)
                gx[:, (xs == 0) | (xs == self.width - 1)] *= 2
            gy[(ys == 0) | (ys == self.height - 1)] *= 2         # one pixel apart, not two
            return np.hypot(gx, gy) * 0.5

    def values(self, feature, rows, step):
        """One number per pixel for an axis of the 2-D histogram or the scatter."""
        columns = slice(0, None, step)
        if feature in self.features:
            return self.features[feature][rows, columns]
        if feature == "gradient":
            return self._gradient(rows, step)
        if feature == "brightness" and self.colour:
            return self.array[rows, columns].max(2)
        if feature in ("hue", "chroma") and self.colour:
            hue, chroma = self._hue(rows, columns)
            return np.where(chroma > 0, hue * 60, np.nan) if feature == "hue" else chroma * 100
        return self.raw(feature, rows, columns)

    # -- codes -------------------------------------------------------------------------- #
    def cheap(self, key):
        """Codes that are the numbers of the picture itself."""
        return key == "level:grey" and not self.colour and self.levels is not None and self.levels.full

    def _axis(self, feature, step):
        """The steps of an axis. Whole numbers: the same number of levels in each step (or one less)."""
        if feature in self.features or feature == "gradient":
            if feature == "gradient":
                parts = _parallel(lambda s: limits(self._gradient(slice(s, min(self.height, s + 256 * step), step), step)), range(0, self.height, 256 * step))
                parts = [p for p in parts if p is not None]
                low, high, whole = 0.0, max((p[1] for p in parts), default=0.0), False
            else:
                found = limits(self.features[feature])
                low, high = found or (0.0, 1.0)
                whole = self.features[feature].dtype.kind in "bui" and high - low < 1 << 50
            if whole:
                return self._whole_axis(feature, int(low), int(high))
            if not high > low:
                high = low + (abs(low) * 1e-3 or 1.0)
            return Axis(feature, float(low) * (1 - np.arange(256) / 255) + float(high) * (np.arange(256) / 255))
        if feature == "hue":
            return Axis(feature, np.arange(0, 361, 1.5), unit="°")
        if feature == "chroma":
            return Axis(feature, np.arange(CHROMAS + 1) * 100.0 / (CHROMAS - 1), unit="%")
        levels = self.levels
        if levels is None:                                       # only NaN and infinity
            raise ValueError("the picture holds no finite number: there is no axis to zoom")
        if levels.whole:
            return self._whole_axis(feature, levels.offset, levels.offset + levels.count - 1)
        if levels.scale:                                         # as for whole numbers: borders between the values, equally many in each step
            whole = self._whole_axis(feature, 0, levels.scale)
            axis = Axis(feature, (whole.edges - 0.5) / levels.scale)
            axis.steps_of = whole, levels.scale
            return axis
        return Axis(feature, [levels.value(p) for p in np.arange(256) * FINE / 255])

    @staticmethod
    def _whole_axis(name, low, high):
        count = min(255, high - low + 1)
        return Axis(name, [low + -(-i * (high - low + 1) // count) for i in range(count + 1)], whole=True)

    def _axis_steps(self, axis, values):
        """The step of each value (0..254) and which of them are numbers."""
        good = np.isfinite(values) if values.dtype.kind == "f" else None
        if axis.steps_of:
            whole, scale = axis.steps_of
            codes, _ = self._axis_steps(whole, np.rint(np.where(good, values, 0).astype(np.float64) * scale))
            return codes, None if good.all() else good
        if axis.name == "chroma" and axis.name not in self.features:
            place = values * np.float32((CHROMAS - 1) / 100) + np.float32(1e-4)
        elif axis.whole:
            place = (values.astype(np.int64) - int(axis.edges[0])) * axis.count // int(axis.edges[-1] - axis.edges[0])
        else:
            low, high = float(axis.edges[0]), float(axis.edges[-1])
            with np.errstate(over="ignore", invalid="ignore"):
                place = (values.astype(np.float64) * 0.25 - low * 0.25) * (axis.count / (high * 0.25 - low * 0.25))
        if good is not None and not good.all():
            place = np.where(good, place, 0)
        else:
            good = None
        return np.clip(place, 0, axis.count - 1).astype(np.uint16), good

    def compute(self, key, step=1):
        """The codes for *key* ("level:red", "hue", "joint:grey:gradient") of every *step*-th pixel, counted."""
        height = len(range(0, self.height, step))
        width = len(range(0, self.width, step))
        kind, _, rest = key.partition(":")
        axes = None
        if kind == "joint":
            first, _, second = rest.partition(":")
            axes = self._axis(first, step), self._axis(second, step)
        if self.levels is None and key.startswith("level:"):    # only NaN and infinity
            raise ValueError("no finite number")
        direct = step == 1 and self.cheap(key)
        out = None if direct else np.empty((height, width), self.levels.type if kind == "level" else np.uint16)
        size = 256 if kind == "level" and self.levels.type is np.uint8 else 65536
        rows = max(8, (1 << 19) // max(1, width))

        def block(start):
            stop = min(height, start + rows)
            part = slice(start * step, min(self.height, (stop - 1) * step + 1), step)
            if direct:
                codes = self.array[part]
                codes = codes.view(np.uint8) if codes.dtype == bool else codes
            elif kind == "level":
                codes = out[start:stop] = self.levels.codes(self.raw(rest, part, slice(0, None, step)))
            elif kind == "hue":
                codes = out[start:stop] = self._hue_codes(part, slice(0, None, step))
            else:
                x, good_x = self._axis_steps(axes[0], self.values(axes[0].name, part, step))
                y, good_y = self._axis_steps(axes[1], self.values(axes[1].name, part, step))
                codes = (y << np.uint16(8)) + x
                for good in (good_x, good_y):
                    if good is not None:
                        codes[~good] = NONE
                out[start:stop] = codes
            return np.bincount(codes.ravel(), minlength=size)
        counts = sum(_parallel(block, range(0, height, rows)))
        array = (self.array.view(np.uint8) if self.array.dtype == bool else self.array) if direct else out
        return Codes(array, counts, step, False if kind == "level" and self.levels.whole else axes)

    def get(self, key):
        """The best codes there are now: all pixels, or a first look at a large picture."""
        found = self.done.get(key)
        if found is None:
            step = 1 if self.pixels <= DIRECT_PIXELS or self.cheap(key) else self.quick_step()
            found = self.put(key, self.compute(key, step))
        else:
            self.done.move_to_end(key)
        return found

    def put(self, key, codes):
        self.done[key] = codes
        while len(self.done) > self.KEPT:
            self.done.popitem(last=False)
        return codes

    def inside(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def value_text(self, x, y, lang="en"):
        """The numbers at a pixel."""
        numbers = np.atleast_1d(self.array[int(y), int(x)])
        texts = [("%d" % n if self.array.dtype.kind in "bui" else decimal("%.5g" % n, lang)) if np.isfinite(n) else str(n) for n in numbers]
        return texts[0] if len(texts) == 1 else "(" + ("; " if lang in ("de", "fr") else ", ").join(texts) + ")"


# --------------------------------------------------------------------------- #
# selections
# --------------------------------------------------------------------------- #
def table_for(choice, size=65536):
    """The table of a selection: 1 for each code that belongs to it."""
    table = np.zeros(size, np.uint8)
    if choice["kind"] == "range":
        table[choice["low"]:choice["high"] + 1] = 1
    elif choice["kind"] == "hue":
        wheel = np.zeros((HUES, CHROMAS), np.uint8)
        hues = (choice["start"] + np.arange(choice["count"])) % HUES
        wheel[hues, choice["inner"]:choice["outer"] + 1] = 1
        table[:HUES * CHROMAS] = wheel.ravel()
    elif choice["kind"] == "box":
        square = np.zeros((256, 256), np.uint8)
        square[choice["y0"]:choice["y1"] + 1, choice["x0"]:choice["x1"] + 1] = 1
        square[255] = 0
        table[:] = square.ravel()
    return table


def reduced(codes, table, jump=1, thick=False):
    """The selected pixels of an array of codes: every *jump*-th one, or (*thick*) blocks in which at least one is selected."""
    if not thick or jump == 1:
        codes = codes[::jump, ::jump]
        result = np.empty(codes.shape, table.dtype if table.dtype != np.uint8 else bool)

        def lines(start):
            result[start:start + 256] = table[codes[start:start + 256]]
        _parallel(lines, range(0, codes.shape[0], 256))
        return result
    height, width = -(-codes.shape[0] // jump), -(-codes.shape[1] // jump)
    result = np.zeros((height, width), bool)

    def rows(start):
        some = table[codes[start * jump:(start + 16) * jump]]
        some = np.maximum.reduceat(some, np.arange(0, some.shape[0], jump), axis=0)
        result[start:start + 16] = np.maximum.reduceat(some, np.arange(0, some.shape[1], jump), axis=1)
    _parallel(rows, range(0, height, 16))
    return result


def _within(values, low=None, high=None):
    """``low <= value <= high`` as bool, each limit in the type of the values (0.3 means the float32 0.3 in a float32 picture)."""
    mask = np.ones(values.shape, bool)
    for limit, test, whole in ((low, np.greater_equal, math.ceil), (high, np.less_equal, math.floor)):
        if limit is None:
            continue
        if values.dtype.kind == "f":
            with np.errstate(over="ignore"):
                limit = values.dtype.type(limit)
        elif values.dtype.kind in "ui":                          # as a whole number: float64 cannot tell 2**53 from 2**53 + 1
            limit, info = whole(limit), np.iinfo(values.dtype)
            if not info.min <= limit <= info.max:
                if (limit > info.max) == (test is np.greater_equal):
                    mask[:] = False
                continue
        mask &= test(values, limit)
    return mask


def _judged_pixels(picture, channel, codes, table, ends, cut, rows=slice(None), columns=slice(None)):
    """1 for each selected pixel of ``codes.array[rows, columns]``. The *table* decides for whole steps; in the first and the last one (*ends*) the
    number of the pixel itself is compared with the typed limits *cut* = (low, high)."""
    part, own = codes.array[rows, columns], codes.step
    top, left = rows.indices(codes.array.shape[0])[0], columns.indices(codes.array.shape[1])[0]
    result = np.empty(part.shape, np.uint8)

    def lines(start):
        some = part[start:start + 256]
        chosen = table[some]
        y, x = np.nonzero((chosen != 0) & ((some <= ends[0] + 1) | (some >= ends[1] - 1)))      # + 1: float32 beside float64 pictures
        if y.size:
            numbers = picture.raw(channel, ((y + start + top) * own)[None], ((x + left) * own)[None])[0]
            chosen[y, x] = _within(numbers, *cut)
        result[start:start + 256] = chosen
    _parallel(lines, range(0, part.shape[0], 256))
    return result


def _number(value, what):
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = math.nan
    if not math.isfinite(number) or isinstance(value, bool):
        raise ValueError("%s: expected a number, got %r" % (what, value))
    return number


def _typed(value, what):
    """A number as it was typed: whole numbers keep all their digits."""
    number = _number(value, what)
    if isinstance(value, (int, np.integer)) or isinstance(value, str) and re.fullmatch(r"\s*[+-]?\d+\s*", value):
        return int(value)
    return number


def threshold(image, low=None, high=None, channel="grey"):
    """The pixels with *low* <= value <= *high* as bool, in units of the picture (8 bit: 0..255). One of the two may be left out."""
    picture = Picture(image)
    _channel(picture, channel)
    values = picture.raw(channel)
    if low is None and high is None:
        raise ValueError("threshold: expected low, high or both")
    return _within(values, *(None if limit is None else _typed(limit, "threshold") for limit in (low, high)))


def hue_range(image, start, stop, min_chroma=10.0, max_chroma=100.0):
    """The pixels whose hue lies from *start* clockwise to *stop* degrees (350 to 20 goes over red), as bool.

    *min_chroma*, *max_chroma*: colourfulness in % (largest minus smallest channel, as a part of the full range). Steps: half a degree, 1.1 %."""
    model = Model([image], view="hue")
    model.select_hue(start, stop, min_chroma, max_chroma)
    model.finish()
    return model.mask()


def feature_box(image, x, x_low, x_high, y, y_low, y_high):
    """The pixels inside a box of the 2-D histogram of the features *x* and *y* (:data:`FEATURES`), as bool."""
    model = Model([image], view="joint", features=(x, y))
    model.finish()
    model.select_box(x_low, x_high, y_low, y_high)
    return model.mask()


def _channel(picture, channel):
    if channel not in CHANNELS:
        raise ValueError("channel: expected %s, got %r" % (", ".join(CHANNELS), channel))
    if channel != "grey" and not picture.colour:
        raise ValueError("channel %s: this picture is grey" % channel)


def otsu(counts):
    """The first code of the brighter class (Otsu 1979: largest variance between the two classes)."""
    counts = np.asarray(counts, np.float64)
    place = np.arange(counts.size, dtype=np.float64)
    below = np.cumsum(counts)[:-1]
    mass = np.cumsum(counts * place)
    above = counts.sum() - below
    with np.errstate(divide="ignore", invalid="ignore"):
        between = below * above * (mass[:-1] / below - (mass[-1] - mass[:-1]) / above) ** 2
    between = np.nan_to_num(between, nan=-1.0)
    best = np.flatnonzero(between >= between.max() * (1 - 1e-12))
    return int((best[0] + best[-1]) // 2) + 1 if between.max() > 0 else int(np.argmax(counts))


def count_regions(mask):
    """Connected regions (8 neighbours). SciPy is used where it is installed (Fullseye needs it anyway); NumPy alone gives the same number."""
    mask = np.asarray(mask) != 0
    if not mask.any():
        return 0
    try:
        from scipy import ndimage
    except ImportError:
        return _regions_numpy(mask)
    return int(ndimage.label(mask, np.ones((3, 3), int))[1])


def _regions_numpy(mask):
    """Runs of each row, joined where they touch those of the row above."""
    height, width = mask.shape
    padded = np.zeros((height, width + 2), np.int8)
    padded[:, 1:-1] = mask
    change = np.diff(padded, axis=1).ravel()
    start, stop = np.flatnonzero(change == 1), np.flatnonzero(change == -1)      # as row * (width + 1) + column; stop is one behind
    wide = width + 1
    # for each run: the runs of the row above with start <= own stop and stop >= own start (diagonal neighbours too)
    first = np.searchsorted(stop, start - wide, "left")
    last = np.searchsorted(start, stop - wide, "right")
    many = np.maximum(0, last - first)
    row_start, row_above = start // wide, None
    lower = np.repeat(np.arange(start.size), many)
    offset = np.arange(many.sum()) - np.repeat(np.cumsum(many) - many, many)
    upper = np.repeat(first, many) + offset
    row_above = row_start[upper] == row_start[lower] - 1
    lower, upper = lower[row_above], upper[row_above]
    parent = np.arange(start.size)
    while lower.size:
        a, b = parent[lower], parent[upper]
        keep = a != b
        lower, upper, a, b = lower[keep], upper[keep], a[keep], b[keep]
        if not lower.size:
            break
        np.minimum.at(parent, np.maximum(a, b), np.minimum(a, b))
        while True:
            jump = parent[parent]
            if np.array_equal(jump, parent):
                break
            parent = jump
    return int(np.count_nonzero(parent == np.arange(parent.size)))


# --------------------------------------------------------------------------- #
# line profile
# --------------------------------------------------------------------------- #
def _statistics(values, scale, exact):
    """What :meth:`Model.statistics` says, from the numbers themselves. *scale*: pixels of the picture for each of them."""
    good = np.isfinite(values) if values.dtype.kind == "f" else None
    flat = values.ravel() if good is None or good.all() else values[good]
    if not flat.size:
        return {"count": 0}
    places = [(flat.size - 1) // 2, flat.size // 2]              # the median of an even number is the mean of the two in the middle
    middle = np.partition(flat, places)[places].astype(np.float64)
    low, high = flat.min(), flat.max()
    far = max(abs(float(low)), abs(float(high)))
    unit = 1.0 if 1e-150 < far < 1e150 else far or 1.0           # divided by it first: the square of 1e300 is no number any more
    shares = flat if unit == 1.0 else flat / np.float64(unit)
    mean, spread = float(shares.mean(dtype=np.float64)), float(shares.std(dtype=np.float64))
    return {"count": int(round(flat.size * scale)), "min": _plain(low), "max": _plain(high), "mean": min(max(mean * unit, float(low)), float(high)),
            "std": min(spread * unit, sys.float_info.max), "median": float(middle[0] * 0.5 + middle[1] * 0.5),
            "left_out": int((values.size - flat.size) * scale), "exact": exact}


def sample_line(plane, start, stop, width=1):
    """``(values, spacing)``: the numbers along a line, one per pixel of length, between the pixels linearly. *width*: mean of so many
    parallel lines. (x, y) = (0, 0) is the middle of the first pixel."""
    (x0, y0), (x1, y1) = start, stop
    length = math.hypot(x1 - x0, y1 - y0)
    count = max(2, int(round(length)) + 1)
    share = np.linspace(0, 1, count)
    nx, ny = (-(y1 - y0) / length, (x1 - x0) / length) if length else (0.0, 1.0)
    offsets = np.arange(width) - (width - 1) / 2
    x = np.clip(x0 + (x1 - x0) * share[:, None] + nx * offsets, 0, plane.shape[1] - 1)
    y = np.clip(y0 + (y1 - y0) * share[:, None] + ny * offsets, 0, plane.shape[0] - 1)
    x, y = np.round(x, 9), np.round(y, 9)
    left, top = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    right, bottom = np.minimum(left + 1, plane.shape[1] - 1), np.minimum(top + 1, plane.shape[0] - 1)
    fx, fy = x - left, y - top
    result = np.zeros(x.shape)
    with np.errstate(invalid="ignore", over="ignore"):
        for row, column, part in ((top, left, (1 - fx) * (1 - fy)), (top, right, fx * (1 - fy)), (bottom, left, (1 - fx) * fy), (bottom, right, fx * fy)):
            values = plane(row, column) if callable(plane) else plane[row, column]
            result += np.where(part > 0, values.astype(np.float64) * part, 0.0)
        return result.mean(1), length / (count - 1)


class _Plane:
    """A channel of a picture that computes only the pixels asked for."""

    def __init__(self, picture, channel):
        self.shape = picture.height, picture.width
        self.picture, self.channel = picture, channel

    def __call__(self, rows, columns):
        block = self.picture.array[rows, columns]
        if not self.picture.colour:
            return block
        return grey_of(block) if self.channel == "grey" else block[..., CHANNELS.index(self.channel) - 1]


def find_edges(values, spacing=1.0, share=0.3, sigma=1.2, least=0.0):
    """Edges on a profile: the extremes of its slope after a Gaussian (*sigma* in samples) that reach *share* of the steepest one and
    *least* in value per sample; the place between the samples comes from a parabola. ``[{"at", "rise", "from", "to"}, ...]``"""
    values = np.asarray(values, np.float64)
    good = np.isfinite(values)
    if good.sum() < 4:
        return []
    values = np.interp(np.arange(values.size), np.flatnonzero(good), values[good])
    reach = max(1, math.ceil(3 * sigma))
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / sigma) ** 2)
    smooth = np.convolve(np.pad(values, reach, "edge"), kernel / kernel.sum(), "valid")
    slope = np.gradient(smooth)
    strength = np.abs(slope)
    limit = max(share * strength.max(), least)
    if not strength.max() > 0 or strength.max() < least:
        return []
    middle = strength[1:-1]
    peaks = np.flatnonzero((middle > strength[:-2]) & (middle >= strength[2:]) & (middle >= limit)) + 1
    edges = []
    for i in peaks.tolist():
        a, b, c = strength[i - 1:i + 2]
        bend = a - 2 * b + c
        shift = 0.5 * (a - c) / bend if bend < 0 else 0.0
        edges.append({"at": float((i + shift) * spacing), "rise": bool(slope[i] > 0), "slope": float(slope[i] / (spacing or 1.0))})
    return edges


# --------------------------------------------------------------------------- #
# the chart
# --------------------------------------------------------------------------- #
class Look:
    """Colours, language and text size of a drawing."""

    def __init__(self, dark=True, lang="en", em=12.0, measure=None):
        self.dark, self.lang, self.em = bool(dark), lang if lang in LANGUAGES else "en", float(em)
        roles = studio_theme.PALETTES["instrument" if dark else "panel"]
        self.ground, self.plot, self.line = roles["bg0"], roles["bg1"] if dark else roles["bg2"], roles["line"]
        self.text, self.muted, self.accent, self.mark = roles["text"], roles["muted"], roles["accent"], roles["annot"] if dark else "#a312c4"
        self.curves, self.rgb = CURVES[self.dark], RGB[self.dark]
        self.measure = measure or pillow_width(self.lang)

    def w(self, key, *numbers):
        text = word(key, self.lang)
        return text % numbers if numbers else text

    def fit(self, text, width, size=None):
        """*text*, cut at its end when it is wider than *width*."""
        size = size or self.em
        if self.measure(text, size) <= width:
            return text
        whole = text
        while text and self.measure(text + "…", size) > width:
            text = text[:-1]
        return Cut(text.rstrip(" ·,(") + "…", whole) if text else ""


class Model:
    """The state of a chart window. Everything that the mouse does is a method here; :meth:`do` takes the same as one line of text."""

    def __init__(self, images, names=None, paths=None, view=None, units=None, features=None, planes=None, **options):
        self.view, self.channel, self.channels, self.cumulative, self.log = "histogram", "grey", False, False, False
        self.active, self.pair = 0, None                         # the picture and the two features of wheel and 2-D histogram
        self.pictures, self.levels, self.message = [], None, ""
        self.units = {}
        self.zoomed = {}                                         # view -> what is visible; missing = everything
        self.range, self.hues, self.box = None, None, None       # codes, codes, values
        self.typed = None, None                                  # the limits of the range as numbers; None: the border of its first or last step
        self._shares, self._stats = OrderedDict(), {}            # selected pixels with typed limits; statistics from the numbers themselves
        self.line, self.own_line, self.line_width, self.edge_share, self.along = None, False, 1, 0.3, None
        self.grip = "low"                                        # the threshold line that the arrow keys move
        self.probe, self.pointer, self._drag = None, None, None  # pixel under the mouse in the picture; place of the mouse in the chart
        self.frame, self._regions, self._profile, self._sample = None, OrderedDict(), None, None
        self.replace(images, names, paths, units=units, planes=planes, keep=False)
        self.set(view=view, features=features, **options)

    # -- content ------------------------------------------------------------------------ #
    def replace(self, images, names=None, paths=None, units=None, planes=None, keep=True):
        """New pictures. With *keep* the view, the zoom, the line and the selection stay where they still mean something."""
        if isinstance(images, np.ndarray) or not isinstance(images, (list, tuple)):
            images = [images]
        if not images:
            raise ValueError("chart: expected at least one picture")
        if len(images) > MAX_PICTURES:
            raise ValueError("chart: expected at most %d pictures over each other, got %d" % (MAX_PICTURES, len(images)))
        for what, texts in (("names", names), ("paths", paths)):
            if texts is not None and (isinstance(texts, str) or len(texts) != len(images)):
                raise ValueError("%s: expected %d texts, one for each picture" % (what, len(images)))
        pictures = [Picture(image, (names or [""] * len(images))[i] or ("picture %d" % (i + 1) if len(images) > 1 else ""),
                            (paths or [""] * len(images))[i] or "", planes if i == 0 else None) for i, image in enumerate(images)]
        units = check_units(units)
        old, was = self.levels, self._limits() if keep and self.pictures else None
        message, levels = "", None
        try:
            levels = Levels(pictures)
        except ValueError as exc:
            message = "no number" if "finite" in str(exc) else str(exc)
        for picture in pictures:
            picture.levels = levels
            kind = picture.array.dtype.kind
            found = (levels.least, levels.most) if levels else (0, 1)
            picture.range = ((0.0, 1.0) if kind == "b" or found[0] >= 0 and found[1] <= 1 and (kind == "f" or found[1] < 1 or picture.array.dtype != np.uint8) else
                             (0.0, float((1 << max(8, int(found[1]).bit_length())) - 1)) if kind == "u" and found[1] <= 65535 else
                             (min(0.0, float(found[0])), float(found[1]) if found[1] > found[0] else float(found[0]) + 1.0))
        self.pictures, self.levels, self.message, self.units = pictures, levels, message, units
        self._regions.clear()
        self._shares.clear()
        self._stats.clear()
        self._profile = self._sample = self._drag = self.pointer = self.probe = None
        self.active = min(self.active, len(pictures) - 1) if keep else 0
        first = self.picture
        if not keep or self.pair is None or not all(self._has(f) for f in self.pair):
            self.pair, self.box = (("red", "green") if first.colour else ("grey", "gradient")), None
            self.zoomed.pop("joint", None)
        if not first.colour:
            self.channel, self.channels = "grey", False
        if not keep or levels is None:
            self.zoomed, self.range, self.hues, self.box, self.line, self.own_line, self.along = {}, None, None, None, None, False, None
            self.typed = None, None
        else:
            if not levels.same(old):
                self.range, self.typed = None, (None, None)
                if was and old is not None and (was[1] is None or was[1] >= levels.least) and (was[0] is None or was[0] <= levels.most):
                    self.range, self.typed = self._range_of(*was) or (None, (None, None))
                zoom = self.zoomed.pop("histogram", None)
                if zoom and old is not None:
                    a, b = levels.place(old.value(zoom[0])), levels.place(old.value(zoom[1]))
                    if a < levels.count and b > 0:
                        self._zoom_histogram(a, b)
            if self.line and not all(first.inside(math.floor(x + 0.5), math.floor(y + 0.5)) for x, y in self.line):
                self.line, self.own_line, self.along = None, False, None
                self.zoomed.pop("profile", None)
        if self.line is None:
            self.line = ((0.0, first.height // 2), (first.width - 1.0, first.height // 2)) if first.width > 1 else ((0.0, 0.0), (0.0, first.height - 1.0))

    @property
    def picture(self):
        return self.pictures[self.active]

    def _has(self, feature):
        return feature in self.picture.features or feature in FEATURES and (self.picture.colour or feature not in COLOUR_ONLY)

    def set(self, view=None, features=None, channel=None, channels=None, cumulative=None, log=None, active=None, line=None, line_width=None,
            edge_share=None, range=None, hue=None, box=None, zoom=None, **wrong):
        """Several settings at once. Unknown words and wrong values give a ``ValueError`` that says what was expected."""
        if wrong:
            raise ValueError("chart: unknown setting %s" % ", ".join(sorted(wrong)))
        if active is not None:
            number = _number(active, "active")
            if number != int(number) or not 1 <= number <= len(self.pictures):
                raise ValueError("picture: expected a number from 1 to %d, got %s" % (len(self.pictures), active))
            self.active, self._sample, self._profile = int(number) - 1, None, None
        if view is not None:
            if view not in VIEWS and view not in DRAWINGS:
                raise ValueError("view: expected %s, got %r" % (", ".join([*VIEWS, *DRAWINGS]), view))
            self.view, self.pointer = view, None
        if features is not None:
            if isinstance(features, str) or len(features) != 2:
                raise ValueError("features: expected two of %s" % ", ".join(self.feature_names()))
            for one in features:
                if one not in FEATURES and one not in self.picture.features:
                    raise ValueError("feature: expected %s, got %r" % (", ".join(self.feature_names()), one))
                if not self._has(one):
                    raise ValueError("feature %s: this picture is grey" % one)
            if tuple(features) != self.pair:
                self.pair, self.box, self._sample = tuple(features), None, None
                self.zoomed.pop("joint", None)
        if channel is not None:
            _channel(self.picture, channel)
            if channel != self.channel:
                self.channel, self.range, self.typed = channel, None, (None, None)
            self._profile = None
        if channels is not None:
            if channels and not self.picture.colour:
                raise ValueError("channels: this picture is grey")
            self.channels, self._profile = bool(channels), None
        self.cumulative = self.cumulative if cumulative is None else bool(cumulative)
        self.log = self.log if log is None else bool(log)
        if line_width is not None:
            wide = _number(line_width, "line width")
            if not 1 <= wide <= 999:
                raise ValueError("line width: expected 1 to 999 pixels, got %s" % line_width)
            self.line_width, self._profile = int(wide), None
        if edge_share is not None:
            share = _number(edge_share, "edges")
            if not 0 < share <= 1:
                raise ValueError("edges: expected a share of the steepest edge between 0 and 1, got %s" % edge_share)
            self.edge_share, self._profile = share, None
        if line is not None:
            self.set_line(*line)
        if range is not None:
            self.select_range(*range)
        if hue is not None:
            self.select_hue(*hue)
        if box is not None:
            self.select_box(*box)
        if zoom is not None:
            self.zoom_to(*zoom)

    def feature_names(self):
        return [f for f in FEATURES if self._has(f)] + list(self.picture.features)

    # -- codes -------------------------------------------------------------------------- #
    def _key(self):
        if self.view == "histogram" or self.view == "profile":
            return "level:" + self.channel
        return "hue" if self.view == "hue" else "joint:%s:%s" % self.pair

    def _shown(self):
        """The curves of the histogram: ``[(picture, channel)]``."""
        channels = ["red", "green", "blue"] if self.channels else [self.channel]
        if self.channels and self.channel == "grey":
            channels.insert(0, "grey")
        return [(p, c) for p in self.pictures for c in channels if p.colour or c == "grey"]

    def wanted(self):
        """What the current view still needs for all pixels: ``[(picture, key)]``, to be computed by :meth:`compute` in any thread."""
        if self.levels is None or self.view == "profile" or self.view in DRAWINGS:
            return []
        need = [(p, "level:" + c) for p, c in self._shown()] if self.view == "histogram" else [(self.picture, self._key())]
        if self.view != "histogram" and not self._drawable():
            return []
        return [(p, k) for p, k in need if p.get(k).step > 1]

    @staticmethod
    def compute(job):
        return job[0].compute(job[1])

    def adopt(self, job, codes):
        """The result of :meth:`compute`. ``False`` when the picture has been replaced meanwhile."""
        if not any(job[0] is p for p in self.pictures):
            return False
        job[0].put(job[1], codes)
        return True

    def finish(self):
        """Compute at once what is still missing, also the number of regions (command line, tests, files)."""
        for job in self.wanted():
            self.adopt(job, self.compute(job))
        if self.selection_table() is not None:
            for picture in self.pictures if self.view == "histogram" else [self.picture]:
                self.count(picture)
        return self

    def _drawable(self):
        if self.levels is None:
            return False
        return self.picture.colour if self.view == "hue" else True

    # -- selection ---------------------------------------------------------------------- #
    def _choice(self):
        """The selection of the current view as codes, or ``None``."""
        if self.levels is None:
            return None
        if self.view == "histogram" and self.range:
            return {"kind": "range", "low": self.range[0], "high": self.range[1], "cut": self._cut()}
        if self.view == "hue" and self.hues and self.picture.colour:
            return {"kind": "hue", "start": self.hues[0], "count": self.hues[1], "inner": self.hues[2], "outer": self.hues[3]}
        if self.view in ("joint", "scatter") and self.box:
            x, y = self.picture.get(self._key()).axes
            a, b = x.between(*self.box[:2]), y.between(*self.box[2:])
            if a and b:
                return {"kind": "box", "x0": a[0], "x1": a[1], "y0": b[0], "y1": b[1]}
        return None

    def selection_table(self):
        choice = self._choice()
        return None if choice is None else table_for(choice)

    def selected_values(self):
        if self.range is None or self.levels is None:
            return None
        low, high = self.levels.low(self.range[0]), self.levels.high(self.range[1])
        cut = self._cut()
        if cut:
            low = low if cut[0] is None else max(cut[0], _plain(self.levels.low(0)))
            high = high if cut[1] is None else min(cut[1], _plain(self.levels.high(self.levels.count - 1)))
        return low, high

    def _cut(self):
        """The typed limits, where they can lie inside of a step of the histogram, else ``None``."""
        return self.typed if self.range and self.levels.fine and self.typed != (None, None) else None

    def _limits(self):
        """The range as numbers for other pictures; ``None``: open, because it reaches the end of the axis and no limit was typed."""
        if self.range is None or self.levels is None:
            return None
        ends = self.range[0] > 0, self.range[1] < self.levels.count - 1
        return tuple(typed if typed is not None else _plain(value) if closed else None
                     for typed, value, closed in zip(self.typed, self.selected_values(), ends))

    def _range_of(self, low, high):
        """``(range, typed)`` for two numbers (``None``: open), or ``None`` when they lie beside the axis."""
        levels = self.levels
        if levels.fine:
            found = levels.reach(low, high, {p.raw("grey", slice(0, 1), slice(0, 1)).dtype for p in self.pictures})
        else:
            found = levels.between(levels.low(0) if low is None else low, levels.high(levels.count - 1) if high is None else high)
        return None if found is None else (found, (low, high))

    def _borders(self):
        """Where the two lines of the range stand, in codes."""
        first, last = self.range[0], self.range[1] + 1
        cut = self._cut() or (None, None)
        return tuple(end if limit is None else min(max(self.levels.place(limit), first), last) for limit, end in zip(cut, (first, last)))

    def _judged(self, picture, choice, table, rows=slice(None), columns=slice(None)):
        """``(codes, table)`` for :func:`reduced`, as a function that does not touch the model."""
        channel = self.channel if picture.colour else "grey"
        codes = picture.get("level:" + channel if self.view == "histogram" else self._key())
        if not choice.get("cut"):
            return lambda: (codes.array[rows, columns], table)
        ends, cut = (choice["low"], choice["high"]), choice["cut"]
        taken = (table != 0).astype(np.uint8)
        return lambda: (_judged_pixels(picture, channel, codes, taken, ends, cut, rows, columns), np.array([0, table.max()], table.dtype))

    def _levels(self):
        if self.levels is None:
            raise ValueError(word(self.message))
        return self.levels

    def select_range(self, low, high=None):
        """The values from *low* to *high* (both included); without *high* a threshold: everything from *low* up."""
        levels = self._levels()
        low = _typed(low, "range")
        high = None if high is None else _typed(high, "range")
        if high is not None and low > high:
            low, high = high, low
        found = self._range_of(low, high)
        if found is None:
            raise ValueError("range: expected values between %s and %s, got %g%s"
                             % (levels.text(levels.low(0)), levels.text(levels.high(levels.count - 1)), low, "" if high is None else " to %g" % high))
        (self.range, self.typed), self.view = found, "histogram"

    def start_threshold(self):
        """A threshold line where the two classes of the histogram part best (Otsu)."""
        levels = self._levels()
        codes = self.picture.get("level:" + (self.channel if self.picture.colour else "grey"))
        self.range, self.typed = (min(levels.count - 1, otsu(codes.counts[:levels.count])), levels.count - 1), (None, None)
        self.view, self.grip = "histogram", "low"

    def select_hue(self, start, stop, min_chroma=10.0, max_chroma=100.0):
        """The hues from *start* clockwise to *stop* (degrees), with a colourfulness from *min_chroma* to *max_chroma* per cent."""
        if not self.picture.colour:
            raise ValueError("hue range: expected a colour picture, this one is grey")
        self._levels()
        start, stop = _number(start, "hue range"), _number(stop, "hue range")
        inner, outer = _number(min_chroma, "colourfulness"), _number(max_chroma, "colourfulness")
        if not (0 <= inner <= outer <= 100):
            raise ValueError("colourfulness: expected 0 to 100 per cent, the smaller one first, got %g and %g" % (inner, outer))
        wide = (stop - start) % 360
        if 0 < wide < 0.5:                                       # narrower than a step: the one or two steps in which it lies, not the whole turn
            first = math.floor(start * 2 + 1e-9)
            count = max(1, math.ceil((start + wide) * 2 - 1e-9) - first)
        else:
            first, count = int(math.floor(start * 2 + 0.5)), int(round(wide * 2)) or HUES
        low, high = math.ceil(inner / 100 * (CHROMAS - 1) - 0.01), math.floor(outer / 100 * (CHROMAS - 1) + 0.01)
        if high < low:                                           # both inside of one step
            low = high
        low = min(CHROMAS - 1, max(1, low))                      # grey pixels have no hue
        self.hues = first % HUES, min(HUES, count), low, max(low, high)
        self.view = "hue"

    def select_box(self, x_low, x_high, y_low, y_high):
        """A box of the 2-D histogram, in units of its two axes."""
        self._levels()
        numbers = [_number(v, "box") for v in (x_low, x_high, y_low, y_high)]
        if self.view not in ("joint", "scatter"):
            self.view = "joint"
        axes = self.picture.get(self._key()).axes
        box = []
        for axis, low, high in zip(axes, numbers[::2], numbers[1::2]):
            low, high = min(low, high), max(low, high)
            found = axis.between(low, high) if high >= axis.edges[0] and low <= axis.edges[-1] else None
            if found is None:
                raise ValueError("box: expected %s between %s and %s" % (axis.name, axis.text(axis.edges[0]), axis.text(axis.high(axis.count - 1))))
            box += [axis.low(found[0]), axis.high(found[1])]
        self.box = tuple(box)

    def clear(self):
        """No selection in the current view."""
        if self.view == "histogram":
            self.range, self.typed = None, (None, None)
        elif self.view == "hue":
            self.hues = None
        elif self.view == "profile":
            self.along = None
        else:
            self.box = None

    def set_line(self, x0, y0, x1, y1):
        """The line of the profile, in pixels of the picture; (0, 0) is the middle of the first pixel. Points outside move to the border."""
        numbers = [_number(v, "line") for v in (x0, y0, x1, y1)]
        size = self.picture.width - 1, self.picture.height - 1
        ends = [min(size[i % 2], max(0.0, v)) for i, v in enumerate(numbers)]
        if math.hypot(ends[2] - ends[0], ends[3] - ends[1]) < 1:
            raise ValueError("line: expected two points in the picture (%d x %d) that are at least one pixel apart"
                             % (self.picture.width, self.picture.height))
        self.line, self.own_line, self.along, self._profile = (tuple(ends[:2]), tuple(ends[2:])), True, None, None
        self.zoomed.pop("profile", None)

    def measure(self, start, stop):
        """Mark a part of the profile between two distances from its beginning (in the unit of the axis)."""
        end = self.profile()["length"]
        a, b = sorted(min(end, max(0.0, _number(v, "measure"))) for v in (start, stop))
        self.along, self.view = (a, b), "profile"

    # -- facts -------------------------------------------------------------------------- #
    def _scale(self, codes, picture):
        return picture.pixels / codes.total

    def share(self, picture=None, table=None):
        """The part of the pixels that is selected, 0..1."""
        picture = picture or self.picture
        table = self.selection_table() if table is None else table
        if table is None:
            return None
        codes = picture.get("level:" + (self.channel if picture.colour else "grey") if self.view == "histogram" else self._key())
        choice = self._choice()
        if choice is None or not choice.get("cut"):
            return float(codes.counts[table[:codes.counts.size] != 0].sum()) / codes.total
        key = id(picture), id(codes), self.channel, *choice.values()
        if key not in self._shares:
            self._shares[key] = int(np.count_nonzero(self._judged(picture, choice, table)()[0])), codes      # *codes* stays alive: its id is the key
            while len(self._shares) > 4 * MAX_PICTURES:
                self._shares.popitem(last=False)
        return self._shares[key][0] / codes.total

    def mask(self, picture=None, step=1, area=None, thick=False, ink=None):
        """The selected pixels as bool, (0 or 1) at every *step*-th pixel of *area* (x0, y0, x1, y1). *thick*: a block of step x step pixels
        counts as soon as one of its pixels is selected (nothing small gets lost in a reduced picture). *ink*: this 32-bit colour for the
        selected pixels and 0 for the others, instead of bool."""
        picture, table = picture or self.picture, self.selection_table()
        x0, y0, x1, y1 = area or (0, 0, picture.width, picture.height)
        if table is None:
            return np.zeros((len(range(y0, y1, step)), len(range(x0, x1, step))), bool)
        codes = picture.get("level:" + (self.channel if picture.colour else "grey") if self.view == "histogram" else self._key())
        own = codes.step
        if step % own:
            step = own * max(1, round(step / own))
        jump = step // own
        if ink is not None:
            table = table.astype(np.uint32) * np.uint32(ink)
        part = self._judged(picture, self._choice(), table, slice(y0 // own, -(-y1 // own)), slice(x0 // own, -(-x1 // own)))
        return reduced(*part(), jump, thick)

    def count_job(self):
        """``(key, function)`` that counts the regions of the current selection without touching the model, or ``None`` when that is known."""
        picture = self.picture
        key, table = self._region_key(picture), self.selection_table()
        if key is None or key in self._regions:
            return None
        codes = picture.get(self._key() if self.view != "histogram" or picture.colour else "level:grey")
        if codes.step > 1:
            return None
        part = self._judged(picture, self._choice(), table)
        return key, lambda: count_regions(reduced(*part(), 1, False))

    def mask_job(self, step, area):
        """A function that makes the *thick* :meth:`mask` without touching the model."""
        table = self.selection_table()
        codes = self.picture.get("level:" + (self.channel if self.picture.colour else "grey") if self.view == "histogram" else self._key())
        if table is None or codes.step > 1:
            return None
        x0, y0, x1, y1 = area
        part = self._judged(self.picture, self._choice(), table, slice(y0, y1), slice(x0, x1))
        return lambda: reduced(*part(), step, True)

    def _region_key(self, picture):
        choice = self._choice()
        return None if choice is None else (id(picture), self._key(), tuple(choice.values()))

    def count(self, picture=None, every=True):
        """The number of connected regions of the selection. Not *every*: a quick estimate in a reduced picture."""
        picture = picture or self.picture
        key = self._region_key(picture)
        if key is None:
            return None
        if key not in self._regions:
            if not every:
                step = max(1, math.ceil(math.sqrt(picture.pixels / 250_000)))
                return count_regions(self.mask(picture, step))
            number = count_regions(self.mask(picture))
            if picture.get(self._key() if self.view != "histogram" or picture.colour else "level:grey").step == 1:
                self.store_count(key, number)
            return number
        return self._regions[key]

    def store_count(self, key, number):
        self._regions[key] = number
        while len(self._regions) > 64:
            self._regions.popitem(last=False)

    def regions_known(self, picture=None):
        return self._regions.get(self._region_key(picture or self.picture))

    def selection(self):
        """Facts about the selection as plain numbers, or ``None``."""
        choice = self._choice()
        if self.view == "profile":
            return self._along_facts() if self.along else None
        if choice is None:
            return None
        picture = self.picture                                   # the active one, as :meth:`mask`; *shares* has all of them
        table = table_for(choice)
        share = self.share(picture, table)
        codes = picture.get(self._key() if self.view != "histogram" or picture.colour else "level:grey")
        known = self.regions_known(picture)
        facts = {"kind": choice["kind"], "share": share, "pixels": int(round(share * picture.pixels)), "regions": known,
                 "exact": codes.step == 1, "command": self.command()}
        if choice["kind"] == "range":
            low, high = self.selected_values()
            facts.update(channel=self.channel, low=_plain(low), high=_plain(high))
            if len(self.pictures) > 1:
                facts["shares"] = {p.name: self.share(p, table) for p in self.pictures}
        elif choice["kind"] == "hue":
            facts.update(start=self.hues[0] / 2, stop=(self.hues[0] + self.hues[1]) % HUES / 2, min_chroma=self.hues[2] * 100 / (CHROMAS - 1),
                         max_chroma=self.hues[3] * 100 / (CHROMAS - 1))
        else:
            facts.update(x=self.pair[0], y=self.pair[1], x_low=self.box[0], x_high=self.box[1], y_low=self.box[2], y_high=self.box[3])
        return facts

    def _along_facts(self):
        profile, (a, b) = self.profile(), self.along
        values = profile["curves"][0]["values"]
        at = np.arange(values.size) * profile["spacing"]
        inside = values[(at >= a - 1e-9) & (at <= b + 1e-9)]
        inside = inside[np.isfinite(inside)]
        facts = {"kind": "along", "from": a, "to": b, "length": b - a, "unit": self.length_unit()}
        if inside.size:
            facts.update(mean=float(inside.mean()), low=float(inside.min()), high=float(inside.max()))
        return facts

    def statistics(self, picture=None, channel=None):
        """Number of values, smallest, largest, mean, standard deviation and median: from the counts where each number has its own, else from the
        numbers themselves. ``exact``: all pixels were used (a large picture has a first look at some of them)."""
        picture, channel = picture or self.picture, channel or (self.channel if (picture or self.picture).colour else "grey")
        levels = self._levels()
        codes = picture.get("level:" + channel)
        if not levels.whole:
            key = id(picture), channel, codes.step
            if key not in self._stats:
                self._stats[key] = _statistics(picture.raw(channel, slice(None, None, codes.step), slice(None, None, codes.step)),
                                               self._scale(codes, picture), codes.step == 1)
            return dict(self._stats[key])
        counts = codes.counts[:levels.count].astype(np.float64)
        total = counts.sum()
        if not total:
            return {"count": 0}
        used = np.flatnonzero(counts)
        value = levels.value(np.arange(levels.count) + 0.5)
        mean = float((counts * (value / total)).sum())
        summed = np.cumsum(counts)                               # the median of an even number of pixels is the mean of the two in the middle
        middle = value[np.searchsorted(summed, [np.floor((total - 1) / 2), np.floor(total / 2)], "right")]
        far = float(np.abs(value[used]).max()) or 1.0            # divided by it first: the square of 1e300 is no number any more
        spread = min(far * float(np.sqrt((counts[used] / total * (value[used] / far - mean / far) ** 2).sum())), sys.float_info.max)
        return {"count": int(round(total * self._scale(codes, picture))), "min": _plain(max(levels.low(used[0]), levels.least)),
                "max": _plain(min(levels.high(used[-1]), levels.most)), "mean": mean, "std": spread, "median": float(middle[0] * 0.5 + middle[1] * 0.5),
                "left_out": int(codes.bad * self._scale(codes, picture)), "exact": codes.step == 1}

    def length_unit(self):
        return self.units.get("length", "px")

    def profile(self):
        """The numbers on the line: ``{"length", "spacing", "unit", "curves": [{"name", "channel", "values"}], "edges": [...]}``."""
        if self._profile is not None:
            return self._profile
        self._levels()
        if self.line[0] == self.line[1]:
            raise ValueError("line profile: expected a picture of at least two pixels")
        factor = self.units.get("per_pixel", 1.0)
        curves, spacing = [], 1.0
        channels = ["red", "green", "blue"] if self.channels else [self.channel]
        for picture in self.pictures:
            for channel in channels if picture.colour else ["grey"]:
                values, spacing = sample_line(_Plane(picture, channel), *self.line, self.line_width)
                curves.append({"name": picture.name, "channel": channel, "values": values})
        lead = next((i for i, c in enumerate(curves) if c["channel"] == self.channel), 0)
        curves.insert(0, curves.pop(lead))
        span = float(self.levels.most) * 0.5 - float(self.levels.least) * 0.5
        edges = find_edges(curves[0]["values"], spacing, self.edge_share, least=span * 0.004)
        (x0, y0), (x1, y1) = self.line
        length = math.hypot(x1 - x0, y1 - y0)
        for edge in edges:
            share = edge["at"] / length if length else 0
            edge.update(x=x0 + (x1 - x0) * share, y=y0 + (y1 - y0) * share, at=edge["at"] * factor, slope=edge["slope"] / factor)
        for one, two in zip(edges, edges[1:]):
            one["next"] = two["at"] - one["at"]
        self._profile = {"length": length * factor, "spacing": spacing * factor, "unit": self.length_unit(), "curves": curves, "edges": edges}
        return self._profile

    # -- the mouse in the picture ------------------------------------------------------- #
    def point_at(self, x=None, y=None):
        """The mouse is on this pixel of the picture (``None``: it has left). The chart marks its value. ``True`` when that changes something."""
        new = None if x is None else (int(x), int(y))
        if new is not None and not self.picture.inside(*new):
            new = None
        changed, self.probe = new != self.probe, new
        return changed

    def _probe_places(self):
        """Where the pixel under the mouse lies in the current chart."""
        if self.probe is None or self.levels is None:
            return None
        x, y = self.probe
        rows, columns = slice(y, y + 1), slice(x, x + 1)
        if self.view == "histogram":
            return [(p, c, int(self.levels.codes(p.raw(c, rows, columns))[0, 0])) for p, c in self._shown() if p.inside(x, y)]
        if self.view == "hue" and self.picture.colour:
            hue, chroma = self.picture._hue(rows, columns)
            return (float(hue[0, 0]) * 60, float(chroma[0, 0])) if np.isfinite(chroma[0, 0]) else None
        if self.view in ("joint", "scatter"):
            axes, place = self.picture.get(self._key()).axes, []
            for axis in axes:
                value = float(self.picture.values(axis.name, slice(y, y + 1), 1)[0, x]) if axis.name != "gradient" else float(
                    self.picture._gradient(slice(y, y + 1), 1)[0, x])
                if not math.isfinite(value):
                    return None
                place.append(axis.place(value))
            return place
        if self.view == "profile":
            (x0, y0), (x1, y1) = self.line
            length = math.hypot(x1 - x0, y1 - y0)
            along = ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / length
            aside = abs((x - x0) * (y1 - y0) - (y - y0) * (x1 - x0)) / length
            near = max(3.0, 0.02 * math.hypot(self.picture.width, self.picture.height))
            return along * self.units.get("per_pixel", 1.0) if -1 <= along <= length + 1 and aside <= near else None
        return None

    # -- zoom --------------------------------------------------------------------------- #
    def _zoom_histogram(self, a, b):
        count = self.levels.count
        width = min(count, max(4.0, b - a))
        a = min(max(0.0, a), count - width)
        if width >= count:
            self.zoomed.pop("histogram", None)
        else:
            self.zoomed["histogram"] = (a, a + width)

    def visible(self):
        """What the axes show now: codes, distances, or steps of both axes."""
        if self.levels is None:
            raise ValueError("the picture holds no finite number: there is no axis to zoom")
        if self.view == "histogram":
            return self.zoomed.get("histogram", (0.0, float(self.levels.count)))
        if self.view == "profile":
            return self.zoomed.get("profile", (0.0, self.profile()["length"]))
        axes = self.picture.get(self._key()).axes
        found = self.zoomed.get("joint")
        if found:
            x0, x1, y0, y1 = (axes[i // 2].place(v) for i, v in enumerate(found))
            if x1 - x0 > 0.5 and y1 - y0 > 0.5:
                return x0, x1, y0, y1
        return 0.0, float(axes[0].count), 0.0, float(axes[1].count)

    def zoom_to(self, low=None, high=None, y_low=None, y_high=None):
        """Show this part of the axis (of both axes for the 2-D histogram), in its units; without numbers everything."""
        if low is None:
            self.zoomed.pop({"scatter": "joint"}.get(self.view, self.view), None)
            return
        low, high = _number(low, "zoom"), _number(high, "zoom")
        if low >= high:
            raise ValueError("zoom: expected the smaller value first, got %g and %g" % (low, high))
        if self.view == "histogram":
            levels = self._levels()
            a, b = levels.place(low) - (0.5 if levels.whole else 0), levels.place(high) + (0.5 if levels.whole else 0)
            if b <= 0 or a >= levels.count:
                raise ValueError("zoom: expected values between %s and %s" % (levels.text(levels.low(0)), levels.text(levels.high(levels.count - 1))))
            self._zoom_histogram(max(0.0, a), min(float(levels.count), b))
        elif self.view == "profile":
            end = self.profile()["length"]
            if high <= 0 or low >= end:
                raise ValueError("zoom: expected distances between 0 and %g" % end)
            self._set_profile_zoom(max(0.0, low), min(end, high))
        elif self.view in ("joint", "scatter"):
            axes = self.picture.get(self._key()).axes
            y_low, y_high = (axes[1].edges[0], axes[1].edges[-1]) if y_low is None else (_number(y_low, "zoom"), _number(y_high, "zoom"))
            a, b, c, d = axes[0].place(low), axes[0].place(high), axes[1].place(y_low), axes[1].place(y_high)
            self._set_joint_zoom(a, b, c, d)
        else:
            raise ValueError("zoom: the hue wheel always shows all hues")

    def _set_profile_zoom(self, a, b):
        profile = self.profile()
        end, least = profile["length"], profile["spacing"] * 4
        width = min(end, max(least, b - a))
        a = min(max(0.0, a), end - width)
        if width >= end:
            self.zoomed.pop("profile", None)
        else:
            self.zoomed["profile"] = (a, a + width)

    def _set_joint_zoom(self, a, b, c, d):
        axes, result = self.picture.get(self._key()).axes, []
        for axis, low, high in ((axes[0], a, b), (axes[1], c, d)):
            width = min(axis.count, max(4.0, high - low))
            low = min(max(0.0, low), axis.count - width)
            result += [axis.value(low), axis.value(low + width)]
        if result == [axes[0].value(0), axes[0].value(axes[0].count), axes[1].value(0), axes[1].value(axes[1].count)]:
            self.zoomed.pop("joint", None)
        else:
            self.zoomed["joint"] = tuple(result)

    def zoom_by(self, factor, x=None, y=None):
        """Larger (*factor* > 1) or smaller around a place of the last drawing."""
        if self.levels is None or self.view == "hue" or self.view in DRAWINGS or self.frame is None or "plot" not in self.frame:
            return False
        px, py, pw, ph = self.frame["plot"]
        sx = 0.5 if x is None else min(1.0, max(0.0, (x - px) / pw))
        sy = 0.5 if y is None else min(1.0, max(0.0, 1 - (y - py) / ph))
        now = self.visible()

        def around(a, b, s):
            middle = a + (b - a) * s
            return middle - (middle - a) / factor, middle + (b - middle) / factor
        if self.view == "histogram":
            self._zoom_histogram(*around(*now, sx))
        elif self.view == "profile":
            self._set_profile_zoom(*around(*now, sx))
        else:
            self._set_joint_zoom(*around(*now[:2], sx), *around(*now[2:], sy))
        return self.visible() != now

    def zoom_factor(self):
        if self.levels is None or self.view == "hue" or self.view in DRAWINGS:
            return 1.0
        now = self.visible()
        whole = {"histogram": lambda: self.levels.count, "profile": lambda: self.profile()["length"]}.get(
            self.view, lambda: self.picture.get(self._key()).axes[0].count)()
        return whole / (now[1] - now[0]) if now[1] > now[0] else 1.0


    # -- drawing ------------------------------------------------------------------------ #
    def size_name(self, width):
        """The number of levels in one bar: 1, 2, 4, 8 ... - never a broken number, which would draw a comb that is not in the picture."""
        a, b = self.visible()
        group = getattr(self.levels, "grain", 1)
        while (b - a) / group > max(48, width / (1.5 if len(self.pictures) == 1 else 8)):         # several curves: calmer steps
            group *= 2
        return group

    hidden = frozenset()                                         # what the window does not show: "legend", "selection"

    def is_selected(self):
        """Is something chosen that is marked in the chart and in the picture?"""
        return self._choice() is not None or self.view == "profile" and bool(self.own_line or self.along)

    def draw(self, width, height, look=None, band=0.0, left=0.0, ratio=1.0, quiet=False):
        """The chart without what moves. ``self.frame`` then knows where everything is. *band*: height that stays free at the top for the
        buttons of the window, *left* their width; *ratio*: pixels of the screen per unit (for the density pictures);
        *quiet*: no room for the line of text, because there is nothing to say (files)."""
        look = look or Look()
        scene = Scene(max(1, width), max(1, height), look.ground)
        em = look.em
        head = max(band, em * 2.1)
        self.frame = {"view": self.view, "size": (width, height), "look": look, "ratio": ratio, "line": head + em * 0.8}
        if width < 90 or height < 70:
            return scene
        room = (left + em * 0.6 if band else em * 0.8, head / 2, width - em * 0.8)
        message = self.message
        if self.view == "hue" and not message and not self.picture.colour:
            message = "needs colour"
        if message:
            self._title(scene, look, room, bool(band))
            self._message(scene, look, look.w(message))
            return scene
        area = [em * 0.8, head + em * (0.3 if quiet else 1.7), width - em * 0.8, height - em * 0.5]
        try:
            legend = {"histogram": self._draw_histogram, "hue": self._draw_hue, "profile": self._draw_profile, "joint": self._draw_joint,
                      "scatter": self._draw_joint}.get(self.view, self._draw_foreign)(scene, look, area)
        except Exception as exc:                                 # noqa: BLE001 - a drawing of another module may fail in any way: a message, no crash
            if self.view in VIEWS and not isinstance(exc, (ValueError, MemoryError)):
                raise
            del scene[:]
            self.frame.pop("plot", None)
            legend = None
            self._message(scene, look, look.w("failed: %s", " ".join(str(exc).split())[:200] or type(exc).__name__))
        self.frame["legend"] = bool(legend)
        self._title(scene, look, room, bool(band), None if "legend" in self.hidden else legend)
        return scene

    def _message(self, scene, look, text):
        width, height = scene.size
        size, lines = look.em * 1.15, [""]
        for piece in text.split(" ") if " " in text else [text]:
            if lines[-1] and look.measure(lines[-1] + " " + piece, size) > width - 4 * look.em:
                lines.append("")
            lines[-1] = (lines[-1] + " " + piece).strip()
        for i, line in enumerate(lines[:4]):
            scene.text(width / 2, height / 2 + (i - (len(lines[:4]) - 1) / 2) * size * 1.5, look.fit(line, width - 2 * look.em, size), look.text, size, "center")

    def _title(self, scene, look, room, right, legend=None):
        """The name of the chart, or the legend when there are several curves."""
        x0, y, x1 = room
        em = look.em
        title = look.w(self.view)
        if self.view in ("histogram", "profile"):
            title += "" if self.channels else " · " + look.w(self.channel)
        name = self.picture.name if len(self.pictures) > 1 and self.view not in ("histogram", "profile") or len(self.pictures) == 1 else ""
        if name:
            title += " · " + name
        if not right:
            title = look.fit(title, (x1 - x0) * (0.55 if legend else 1.0))
            scene.text(x0, y, title, look.text, em * 1.08, bold=True)
            x0 += look.measure(title, em * 1.08, True) + em * 1.5
        elif not legend:
            scene.text(x1, y, look.fit(title, x1 - x0), look.muted, em, "right")
        if legend:
            gap = 2.3
            words = [name for name, _c, _d in legend]
            wide = [look.measure(t, em) for t in words]
            if sum(wide) > x1 - x0 - em * gap * len(legend):     # first closer together with short signs, then the longest names are cut
                gap = 1.75
                short = {look.w(c): c[0].upper() for c in CHANNELS[1:]}
                words = [short.get(t, t) for t in words]
                wide = [look.measure(t, em) for t in words]
                most, free = max(wide), x1 - x0 - em * gap * len(legend)
                while sum(min(v, most) for v in wide) > free and most > em * 1.5:
                    most -= 2
                words = [look.fit(t, most) for t in words]
            x = x1 - sum(look.measure(t, em) + em * gap for t in words) + em * 0.4
            for text, (_n, colour, dash) in zip(words, legend):
                scene.line([(x, y), (x + em * (gap - 1.1), y)], colour, 2.5, dash=dash)
                scene.text(x + em * (gap - 0.8), y, text, look.text, em)
                x += look.measure(text, em) + em * gap

    def _axes(self, scene, look, box, xs, ys, x_name, y_name, xt=None, yt=None):
        """Frame, grid, ticks and names. *xs*, *ys*: [(place in pixels, text)]."""
        x, y, w, h = box
        em = look.em
        scene.rect(x, y, w, h, look.plot)
        for at, _t in xs:
            scene.line([(at, y), (at, y + h)], look.line, 1, 0.55)
        for at, _t in ys:
            scene.line([(x, at), (x + w, at)], look.line, 1, 0.55)
        end = -1e9
        for at, text in xs:
            wide = look.measure(text, em)
            middle = min(max(at, wide / 2 + 1), scene.size[0] - wide / 2 - 1)
            if middle - wide / 2 > end + em * 0.5:
                scene.text(middle, y + h + em * 0.95, text, look.muted, em, "center")
                end = middle + wide / 2
        end = 1e9
        for at, text in sorted(ys, key=lambda p: -p[0]):
            if at < end:
                scene.text(x - em * 0.45, at, text, look.muted, em, "right")
                end = at - em * 1.15
        scene.text(x + w / 2, y + h + em * 2.35, look.fit(x_name, w), look.text, em, "center")
        if y_name:
            scene.text(em * 1.1, y + h / 2, look.fit(y_name, h + em), look.text, em, "center", turn=True)

    def _edge(self, scene, look, box):
        x, y, w, h = box
        scene.line([(x, y), (x, y + h), (x + w, y + h)], look.muted, 1)

    def _value_name(self, look, channel=None):
        name = look.w("grey" if self.channels and self.channel == "grey" else self.channel) if channel is None else look.w(channel)
        unit, kind = self.units.get("value"), self.pictures[0].array.dtype
        bits = look.w("%s bit", str(int(self.levels.count).bit_length() - 1)) if self.levels.whole and kind.kind == "u" and not self.levels.offset else ""
        more = ", ".join(t for t in (unit, bits) if t)
        return "%s (%s)" % (name, more) if more else name

    def _heights(self, group, a, b, picture, channel):
        """The bars of a curve: counts per *group* of levels, or the cumulative share."""
        codes = picture.get("level:" + channel)
        counts = codes.counts[:self.levels.count].astype(np.float64)
        if self.cumulative:
            return np.cumsum(counts)[np.minimum(np.arange(a + group - 1, b + group - 1, group), counts.size - 1)] * (100.0 / codes.total)
        part = counts[a:b]
        if part.size % group:
            part = np.pad(part, (0, group - part.size % group))
        return part.reshape(-1, group).sum(1) * (self._scale(codes, picture) if len(self.pictures) == 1 else 100.0 / codes.total)

    def _draw_histogram(self, scene, look, area):
        em, (x0, y0, x1, y1) = look.em, area
        shown, several = self._shown(), len(self.pictures) > 1
        group = self.size_name(x1 - x0 - 5 * em)
        c0, c1 = self.visible()
        a, b = int(c0 // group) * group, min(self.levels.count, int(math.ceil(c1 / group)) * group)
        heights = [self._heights(group, a, b, p, c) for p, c in shown]
        top = max(float(h.max()) for h in heights) or 1.0
        log = self.log and not self.cumulative
        floor = min((float(h[h > 0].min()) for h in heights if (h > 0).any()), default=1.0) if several else 1.0
        plot_h = max(20.0, y1 - y0 - em * 4.6)
        if self.cumulative:
            top = 100.0
            marks = ticks(0, 100, max(2, min(10, plot_h / (em * 2.4))))
            texts = tick_texts(marks)
        elif log:
            reach = max(top / floor, 10.0)
            low = math.floor(math.log10(floor)) if several else 0
            marks = [10.0 ** i for i in range(low, int(math.floor(math.log10(floor * reach) + 1e-9)) + 1) if 10.0 ** i >= floor * (1 - 1e-9)] or [floor]
            texts = [tick_texts([m], True, _comma(look))[0] if m >= 1 else decimal("%g" % m, look.lang) for m in marks]
            top = floor * reach * 1.15
        else:
            top *= 1.05
            marks = ticks(0, top, max(2, min(10, plot_h / (em * 2.4))), whole=not several)
            texts = tick_texts(marks, True, _comma(look))
        wide = max(look.measure(t, em) for t in texts) + em * 2.5
        box = x0 + wide, y0 + em * 1.6, x1 - x0 - wide - em * 0.6, y1 - y0 - em * 4.6
        x, y, w, h = box
        if w < 20 or h < 12:
            return None

        def px(code):
            return x + (code - c0) / (c1 - c0) * w

        def py(value):
            if log:
                span = math.log10(top / floor) + 0.3
                return y + h - np.where(value > 0, (np.log10(np.maximum(value, floor * 1e-3) / floor) + 0.3) / span, 0).clip(0, 1) * h
            return y + h - value / top * h
        levels = self.levels
        lo, hi = levels.value(c0 + (0.5 if levels.whole else 0)), levels.value(c1 - (0.5 if levels.whole else 0))
        values = ticks(lo, hi, max(2, min(14, w / (em * 4.6))), whole=levels.whole)
        self._axes(scene, look, box, [(px(levels.place(v)), t) for v, t in zip(values, tick_texts(values, False, _comma(look)))],
                   [(float(py(np.float64(v))), t) for v, t in zip(marks, texts)], self._value_name(look), self._count_name(look, group, several))
        starts = np.clip(np.append(np.arange(a, b, group), b).astype(np.float64), c0, c1)
        edges = px(starts)
        curves = []
        for index, ((picture, channel), values) in enumerate(zip(shown, heights)):
            number = self.pictures.index(picture)
            colour = look.rgb.get(channel, look.text) if self.channels and not several else (look.curves[number] if several else look.accent)
            dash = DASHES[CHANNELS.index(channel)] if several and self.channels else None        # the colour tells the picture, the dash the channel
            level = py(values)
            points = np.empty((2 * values.size, 2))
            points[0::2, 0], points[1::2, 0] = edges[:-1], edges[1:]
            points[0::2, 1] = points[1::2, 1] = level
            curves.append({"points": points, "colour": colour, "name": self._curve_name(look, picture, channel), "dash": dash,
                           "picture": picture, "channel": channel})
            if len(shown) == 1:
                closed = np.concatenate([[[x, y + h]], points, [[points[-1, 0], y + h]]])
                scene.area(closed, colour, 0.42)
            elif not several and not self.cumulative:
                scene.area(np.concatenate([[[x, y + h]], points, [[points[-1, 0], y + h]]]), colour, 0.13)
        for curve in curves:
            scene.line(curve["points"], curve["colour"], 1.2 if len(curves) == 1 else 1.6, dash=curve["dash"])
        self._edge(scene, look, box)
        self.frame.update(plot=box, group=group, c0=c0, c1=c1, px=px, py=py, curves=curves, first=a, starts=starts, heights=heights)
        return [(c["name"], c["colour"], c["dash"]) for c in curves] if len(curves) > 1 else None

    def _curve_name(self, look, picture, channel):
        words = [picture.name] if len(self.pictures) > 1 else []
        return " ".join(words + ([look.w(channel)] if self.channels or not words else []))

    def _count_name(self, look, group, several):
        if self.cumulative:
            return look.w("cumulative")
        levels = self.levels
        if group == 1 and levels.whole:
            text = look.w("share" if several else "pixels")
        else:
            step = look.w("%s levels", str(group)) if levels.whole else decimal("%.3g" % ((levels.stop - levels.start) / FINE * group), look.lang)
            text = look.w("share per %s" if several else "pixels per %s", step)
        return text + (" · " + look.w("log") if self.log else "")

    # hue
    def _wheel(self, codes, size, look):
        """The wheel as a picture: a ring with the hues, inside it the pixels, the more the brighter (logarithmic)."""
        size = min(size, 900)                                    # its cells are larger than that; the screen makes it smooth
        axis = ((np.arange(size) + 0.5) / size * 2 - 1).astype(np.float32)
        x, y = np.meshgrid(axis, axis)
        r = np.hypot(x, y)
        hue = np.degrees(np.arctan2(x, -y)) % 360
        ring = 0.86
        counts = codes.counts[:HUES * CHROMAS].reshape(HUES, CHROMAS).astype(np.float64)
        around, along = (4, 2) if size > 600 else (6, 3) if size > 300 else (10, 5)
        counts = counts[:, :90].reshape(HUES // around, around, 90 // along, along).sum((1, 3)) + np.pad(
            counts[:, 90:].reshape(HUES // around, around, 1).sum(1), ((0, 0), (90 // along - 1, 0)))
        weight = np.maximum(1, (np.arange(90 // along) + 0.5))
        density = counts / weight                                # per area: a cell near the middle is smaller
        full = np.log1p(density).max() or 1.0
        shade = np.log1p(density) / full
        hb = np.minimum((hue / 360 * density.shape[0]).astype(int), density.shape[0] - 1)
        cb = np.minimum((r / ring * density.shape[1] * 0.985).astype(int), density.shape[1] - 1)
        inside = r < ring * 0.985
        alpha = np.where(inside, np.where(density[hb, cb] > 0, 0.18 + 0.82 * shade[hb, cb], 0), 0)
        chroma = np.where(inside, np.clip(r / ring, 0, 1), 1.0)
        value = 0.95 if look.dark else 0.78
        colour = np.empty((size, size, 4))
        for i, shift in enumerate((0, 240, 120)):                # red, green, blue
            pure = np.clip(np.abs((hue / 60 + shift / 60) % 6 - 3) - 1, 0, 1)
            colour[..., i] = (1 - chroma + chroma * pure) * value
        edge = np.clip((r - ring) * size / 2, 0, 1) * np.clip((1 - r) * size / 2, 0, 1)
        colour[..., 3] = np.where(inside, alpha, edge)
        return (colour * 255).round().astype(np.uint8)

    def _draw_hue(self, scene, look, area):
        em, (x0, y0, x1, y1) = look.em, area
        codes = self.picture.get("hue")
        wide = (x1 - x0) > (y1 - y0) * 1.75 and x1 - x0 > 26 * em
        size = min(y1 - y0 - em * 2.6, (x1 - x0) * (0.45 if wide else 1.0) - em * 6)
        if size < 30:
            return None
        cx = x0 + size / 2 + em * 3 if wide else (x0 + x1) / 2
        cy, r = (y0 + y1) / 2, size / 2
        scene.dot(cx, cy, r * 0.855, look.plot)
        pixels = min(1400, max(40, int(size * self.frame["ratio"])))
        scene.image(cx - r, cy - r, size, size, self._wheel(codes, pixels, look))
        for share in (0.5, 1.0):
            scene.dot(cx, cy, r * 0.86 * share, None, look.line, 1)
        for angle in range(0, 360, 60):
            a = math.radians(angle)
            scene.text(cx + (r + em * 0.95) * math.sin(a) * 1.07, cy - (r + em * 0.75) * math.cos(a), "%d°" % angle, look.muted, em,
                       "center" if angle in (0, 180) else "left" if angle < 180 else "right")
        self.frame.update(centre=(cx, cy), radius=r, inner=r * 0.86)
        if wide:
            hues = codes.counts[:HUES * CHROMAS].reshape(HUES, CHROMAS)[:, 1:].sum(1).reshape(-1, 4).sum(1) * self._scale(codes, self.picture)
            top = (float(hues.max()) or 1.0) * 1.05
            bx, by = cx + r + em * 5, y0 + em * 0.6
            bh = max(12.0, y1 - by - em * 3.2)
            marks = ticks(0, top, max(2, min(10, bh / (em * 2.4))), whole=True)
            texts = tick_texts(marks, True, _comma(look))
            bx += max(look.measure(t, em) for t in texts) + em * 1.6
            bw = x1 - bx - em
            if bw > 60:
                box = bx, by, bw, bh
                self._axes(scene, look, box, [(bx + v / 360 * bw, "%d°" % v) for v in angle_ticks(0, 360, bw / (em * 3.4))],
                           [(by + bh - v / top * bh, t) for v, t in zip(marks, texts)],
                           look.w("hue_axis"), None)
                scene.text(bx - max(look.measure(t, em) for t in texts) - em * 1.4, by + bh / 2, look.fit(look.w("pixels per %s", "2°"), bh), look.text, em,
                           "center", turn=True)
                for i, value in enumerate(hues.tolist()):
                    if value:
                        scene.rect(bx + i * bw / 180, by + bh - value / top * bh, bw / 180 + 0.4, value / top * bh, _hue_colour(i * 2 + 1, look.dark))
                self._edge(scene, look, box)
                self.frame["bars"] = box
        if not codes.counts[:HUES * CHROMAS].reshape(HUES, CHROMAS)[:, 1:].any():
            self._message(scene, look, look.w("grey only"))
        return None

    # profile
    def _draw_profile(self, scene, look, area):
        em, (x0, y0, x1, y1) = look.em, area
        profile = self.profile()
        c0, c1 = self.visible()
        low, high = np.inf, -np.inf
        for curve in profile["curves"]:
            at = np.arange(curve["values"].size) * profile["spacing"]
            part = curve["values"][(at >= c0 - profile["spacing"]) & (at <= c1 + profile["spacing"])]
            part = part[np.isfinite(part)]
            if part.size:
                low, high = min(low, float(part.min())), max(high, float(part.max()))
        if not high >= low:
            raise ValueError(look.w("no number"))
        margin = (high * 0.5 - low * 0.5) * 0.12 or (0.5 if self.levels.whole else abs(high) * 0.05 or 0.5)
        low, high = low - margin, high + margin
        if self.levels.least >= 0:
            low = max(0.0, low)
        low, high = max(low, -1.7e308), min(high, 1.7e308)
        marks = ticks(low, high, max(2, min(10, (y1 - y0 - em * 4.6) / (em * 2.4))))
        texts = tick_texts(marks, False, _comma(look))
        wide = max((look.measure(t, em) for t in texts), default=em) + em * 2.5
        box = x, y, w, h = x0 + wide, y0 + em * 1.6, x1 - x0 - wide - em * 0.6, y1 - y0 - em * 4.6
        if w < 20 or h < 12:
            return None

        def px(at):
            return x + (at - c0) / (c1 - c0) * w

        def py(value):
            return y + h - (value * 0.5 - low * 0.5) / (high * 0.5 - low * 0.5) * h
        along = ticks(c0, c1, max(2, min(14, w / (em * 4.6))))
        self._axes(scene, look, box, [(px(v), t) for v, t in zip(along, tick_texts(along, False, _comma(look)))],
                   [(py(v), t) for v, t in zip(marks, texts)], "%s (%s)" % (look.w("distance"), profile["unit"]), self._value_name(look))
        legend, several = [], len(self.pictures) > 1
        for number, curve in reversed(list(enumerate(profile["curves"]))):
            index = next(i for i, p in enumerate(self.pictures) if p.name == curve["name"]) if several else 0
            colour = look.rgb[curve["channel"]] if self.channels and not several and curve["channel"] in look.rgb else (
                look.curves[index] if several else look.accent)
            at, values = np.arange(curve["values"].size) * profile["spacing"], curve["values"]
            seen = (at >= c0 - 2 * profile["spacing"]) & (at <= c1 + 2 * profile["spacing"])
            points = np.column_stack([px(at[seen]), py(values[seen])])
            points = _inside(points, x, x + w)
            dash, thick = DASHES[CHANNELS.index(curve["channel"])] if several and self.channels else None, 1.7 if number == 0 else 1.3
            for piece in _pieces(points):
                if len(piece) > 0.6 * w and not dash:
                    for part in _ribbon(piece, thick):
                        scene.area(part, colour)
                else:
                    scene.line(_thin(piece, w), colour, thick, dash=dash)
            legend.insert(0, (" ".join(filter(None, (curve["name"] if several else "", look.w(curve["channel"]) if self.channels or not several else ""))),
                              colour, DASHES[CHANNELS.index(curve["channel"])] if several and self.channels else None))
        end = -1e9
        edges = [e for e in profile["edges"] if c0 <= e["at"] <= c1]
        for i, edge in enumerate(edges):
            at = px(edge["at"])
            if len(edges) <= 60:                                 # more would hide the curve: then only the marks at the top
                scene.line([(at, y), (at, y + h)], look.mark, 1, 0.8 if len(edges) < 25 else 0.4, (4, 3))
            tip = -1 if edge["rise"] else 1
            scene.area([(at - 3.5, y - em * 0.15 - tip * 2.5), (at + 3.5, y - em * 0.15 - tip * 2.5), (at, y - em * 0.15 + tip * 2.5)], look.mark)
            if i + 1 < len(edges):
                text = decimal("%.4g" % edge["next"], look.lang)
                middle, half = (at + px(edges[i + 1]["at"])) / 2, look.measure(text, em * 0.95) / 2
                if px(edges[i + 1]["at"]) - at > 2 * half + 12 and middle - half > end:
                    scene.text(middle, y - em * 0.75, text, look.text, em * 0.95, "center")
                    for side in (-1, 1):
                        scene.line([(middle + side * (half + 3), y - em * 0.75), ((at if side < 0 else px(edges[i + 1]["at"])) - side * 5, y - em * 0.75)],
                                   look.mark, 1)
                    end = middle + half
        self._edge(scene, look, box)
        self.frame.update(plot=box, c0=c0, c1=c1, px=px, py=py)
        return legend if len(legend) > 1 else None

    # 2-D histogram and scatter
    def _draw_joint(self, scene, look, area):
        em, (x0, y0, x1, y1) = look.em, area
        codes = self.picture.get(self._key())
        ax, ay = codes.axes
        a0, a1, b0, b1 = self.visible()
        marks = _axis_ticks(ay, b0, b1, max(2, min(10, (y1 - y0 - em * 3.4) / (em * 2.4))))
        texts = tick_texts(marks, False, _comma(look))
        wide = max((look.measure(t, em) for t in texts), default=em) + em * 2.5
        dense = self.view == "joint"
        bar = em * 4.6 if dense and x1 - x0 > 24 * em else em * 0.6
        box = x, y, w, h = x0 + wide, y0 + em * 0.4, x1 - x0 - wide - bar, y1 - y0 - em * 3.4
        if w < 20 or h < 12:
            return None

        def px(place):
            return x + (place - a0) / (a1 - a0) * w

        def py(place):
            return y + h - (place - b0) / (b1 - b0) * h
        along = _axis_ticks(ax, a0, a1, max(2, min(14, w / (em * 4.6))))
        self._axes(scene, look, box, [(px(ax.place(v)), t) for v, t in zip(along, tick_texts(along, False, _comma(look)))],
                   [(py(ay.place(v)), t) for v, t in zip(marks, texts)], self._axis_name(look, ax), self._axis_name(look, ay))
        if dense:
            counts = codes.counts.reshape(256, 256)[:ay.count, :ax.count].astype(np.float64) * self._scale(codes, self.picture)
            i0, i1, j0, j1 = int(a0), int(math.ceil(a1)), int(b0), int(math.ceil(b1))
            part = counts[j0:j1, i0:i1]
            # several steps in one pixel of the screen: their sum, so that nothing disappears
            gx, gy = max(1, math.ceil((i1 - i0) / (w * self.frame["ratio"]))), max(1, math.ceil((j1 - j0) / (h * self.frame["ratio"])))
            part = np.add.reduceat(np.add.reduceat(part, np.arange(0, part.shape[0], gy), 0), np.arange(0, part.shape[1], gx), 1)
            top = max(1.0, float(part.max()))
            image = _ramp(np.log1p(part) / math.log1p(top), look.dark)
            image[..., 3] = np.where(part > 0, 255, 0)
            smooth = w / (a1 - a0) * gx * self.frame["ratio"] < 4
            for r0, r1, low, high in _cells(np.append(np.arange(j0, j1, gy), j1), b0, b1):
                for c0, c1, left, right in _cells(np.append(np.arange(i0, i1, gx), i1), a0, a1):
                    scene.image(px(left), py(high), px(right) - px(left), py(low) - py(high), image[r0:r1, c0:c1][::-1], smooth=smooth)
            if bar > em * 2:
                bx = x + w + em
                scene.image(bx, y, em * 0.8, h, _ramp(np.linspace(1, 0, 128)[:, None], look.dark))
                end = 1e9
                for mark in log_ticks(top):
                    at = y + h - math.log1p(mark) / math.log1p(top) * h
                    if at < end:
                        scene.text(bx + em * 1.1, min(max(at, y + em * 0.4), y + h), tick_texts([mark], True, _comma(look))[0], look.muted, em * 0.92)
                        end = at - em * 1.2
        else:
            sx, sy, colours = self._sampled(ax, ay)
            seen = (sx >= a0) & (sx < a1) & (sy >= b0) & (sy < b1)
            ratio = self.frame["ratio"]
            pw, ph = max(1, min(4000, int(w * ratio))), max(1, min(4000, int(h * ratio)))
            image = np.zeros((ph, pw, 4), np.uint8)
            ix = ((sx[seen] - a0) / (a1 - a0) * pw).astype(int)
            iy = ph - 1 - ((sy[seen] - b0) / (b1 - b0) * ph).astype(int)
            ink = np.concatenate([_readable(colours[seen], look), np.full((ix.size, 1), 225, np.uint8)], 1)
            side = max(2, round(2 * ratio))
            for dx in range(side):
                for dy in range(side):
                    image[np.clip(iy + dy - side // 2, 0, ph - 1), np.clip(ix + dx - side // 2, 0, pw - 1)] = ink
            scene.image(x, y, w, h, image, smooth=False)
        self._edge(scene, look, box)
        self.frame.update(plot=box, px=px, py=py, a0=a0, a1=a1, b0=b0, b1=b1)
        return None

    def _sampled(self, ax, ay):
        """About 20,000 pixels, evenly spread over the picture, for the scatter: their places on both axes and their colours."""
        picture = self.picture
        if self._sample is None or self._sample[0] is not ax:
            step = max(1, int(math.sqrt(picture.pixels / 20000)))
            x, y = (picture.values(a.name, slice(0, None, step), step) for a in (ax, ay))
            good = np.isfinite(x) & np.isfinite(y)
            places = []
            for axis, values in ((ax, x), (ay, y)):
                values = values[good].astype(np.float64)
                index = np.clip(np.searchsorted(axis.edges, values, "right") - 1, 0, axis.count - 1)
                low, wide = axis.edges[index], np.diff(axis.edges)[index]
                part = (values - low + (0.5 if axis.whole else 0)) / np.where(wide > 0, wide, 1)
                if axis.whole:                                   # a whole number fills its cell: no stripes that are not in the picture
                    part = part + (np.random.default_rng(len(places)).random(part.size) - 0.5) / np.where(wide > 0, wide, 1)
                places.append(np.clip(index + part, 0, axis.count - 1e-6))
            colours = None
            if picture.colour:
                low, high = picture.range
                raw = np.nan_to_num(picture.array[::step, ::step][good].astype(np.float64))
                colours = (np.clip((raw - low) / (high - low), 0, 1) * 255).astype(np.uint8)
            self._sample = ax, places[0], places[1], colours
        _a, x, y, colours = self._sample
        return x, y, colours if colours is not None else np.full((x.size, 3), 256, np.int32)

    def _axis_name(self, look, axis):
        name = look.w({"hue": "hue_axis"}.get(axis.name, axis.name))
        unit = axis.unit or (self.units.get("value") if axis.name in (*CHANNELS, "brightness") else "")
        return "%s (%s)" % (name, unit) if unit else name

    def _draw_foreign(self, scene, look, area):
        """A chart that somebody else has written as a static function."""
        function = DRAWINGS[self.view]
        if isinstance(function, str):
            module, _, name = function.partition(":")
            function = DRAWINGS[self.view] = getattr(__import__(module, fromlist=[name]), name)
        x0, y0, x1, y1 = area
        width, height, ratio = int(x1 - x0), int(y1 - y0), self.frame["ratio"]
        data = {"images": [p.array for p in self.pictures], "names": [p.name for p in self.pictures], "line": self.line if self.own_line else None,
                "selection": None, "mask": self.mask}
        result = function(data, width, height, look.dark, look.lang)
        if isinstance(result, Scene):
            for shape in result:
                scene.append(_moved(shape, x0, y0))
            return None
        from fullseye_diagram_format import as_drawing
        drawing = as_drawing(result)
        if drawing is not None:
            from fullseye_diagram_model import DiagramModel
            model = DiagramModel(drawing)
            result = model.picture(min(width / model.bounds[2], height / model.bounds[3]) * ratio, "dark" if look.dark else "light", marks=False)
        if hasattr(result, "convert"):
            result = np.asarray(result.convert("RGBA"))
        result = np.asarray(result)
        if result.dtype != np.uint8 or result.ndim != 3 or result.shape[2] not in (3, 4) or not result.size:
            raise ValueError("the function of %s must return a Scene, a Drawing, a Pillow image or a uint8 array (H, W, 3 or 4)" % self.view)
        if result.shape[2] == 3:
            result = np.dstack([result, np.full(result.shape[:2], 255, np.uint8)])
        scale = min(width / result.shape[1], height / result.shape[0])
        w, h = result.shape[1] * scale, result.shape[0] * scale
        scene.image(x0 + (width - w) / 2, y0 + (height - h) / 2, w, h, result)
        return None

    # -- what moves: selection, marks, read-out ----------------------------------------- #
    def draw_over(self, exact_regions=True):
        """The selection, the marks and the line of text, drawn over :meth:`draw`. Quick: it is made for every movement of the mouse."""
        frame = self.frame
        look, em = frame["look"], frame["look"].em
        scene = Scene(*frame["size"])
        width = frame["size"][0]
        if self.view != frame["view"] or self.levels is None or self.view in DRAWINGS or self.view == "hue" and "centre" not in frame or (
                self.view != "hue" and "plot" not in frame):
            return scene
        marks = {"histogram": self._over_histogram, "hue": self._over_hue, "profile": self._over_profile}.get(self.view, self._over_joint)
        left, hint = self.readout(look, exact_regions)
        if "selection" in self.hidden and not hint:
            left = ""
        else:
            marks(scene, look, frame)
        right = self.hover_text(look)
        room = width - em * 1.6
        if right and not hint and look.measure(left, em) + look.measure(right, em) + 2 * em > room:
            right = ""                                           # the status line of the window says it too
        elif right and hint:
            left = "" if look.measure(left, em) + look.measure(right, em) + 2 * em > room else left
        y = frame["line"]
        if left:
            scene.text(em * 0.8, y, look.fit(left, room), look.muted if hint else look.text, em)
        if right:
            scene.text(width - em * 0.8, y, look.fit(right, room), look.text, em, "right")
        return scene

    def readout(self, look, exact=True):
        """``(text, is it only a hint)`` for the line above the chart."""
        lang = look.lang
        if self.view == "profile":
            profile = self.profile()
            if self.along:
                facts = self._along_facts()
                text = "%s – %s %s · %s" % (*(decimal("%.4g" % v, lang) for v in self.along), profile["unit"],
                                            look.w("length", decimal("%.4g" % facts["length"], lang) + " " + profile["unit"]))
                return text + (" · %s %s" % (look.w("mean"), decimal("%.5g" % facts["mean"], lang)) if "mean" in facts else ""), False
            if not self.own_line:
                return look.w("hint profile"), True
            return "%s · %s" % (look.w("length", decimal("%.4g" % profile["length"], lang) + " " + profile["unit"]),
                                look.w("%s edges", str(len(profile["edges"])))), False
        choice = self._choice()
        codes = self.picture.get(self._key() if self.view != "histogram" or self.picture.colour else "level:grey")
        if choice is None:
            if codes.step > 1:
                return look.w("counting pixels"), True
            bad = int(codes.bad)
            return (look.w("%s left out", grouped(bad, lang)), True) if bad else (
                look.w({"scatter": "hint joint"}.get(self.view, "hint " + self.view)), True)
        if self.view == "histogram":
            low, high = self.selected_values()
            names = "%s – %s" % (self.levels.text(low, lang), self.levels.text(high, lang))
            pictures = self.pictures
        elif self.view == "hue":
            names = "%s° – %s°" % tuple(decimal("%g" % v, lang) for v in (self.hues[0] / 2, (self.hues[0] + self.hues[1]) % HUES / 2))
            names += " · %s %s – %s %%" % (look.w("chroma"), *(decimal("%.3g" % (v * 100 / (CHROMAS - 1)), lang) for v in self.hues[2:]))
            pictures = [self.picture]
        else:
            x, y = codes.axes
            names = "%s – %s × %s – %s" % (x.text(self.box[0], lang), x.text(self.box[1], lang), y.text(self.box[2], lang), y.text(self.box[3], lang))
            pictures = [self.picture]
        table = table_for(choice)
        about = "~ " if codes.step > 1 else ""
        if len(pictures) > 1:
            return names + " · " + " · ".join("%s %s" % (p.name, percent(self.share(p, table), lang)) for p in pictures), False
        share = self.share(pictures[0], table)
        parts = [names, about + look.w("%s of the pixels", percent(share, lang)),
                 about + "%s px" % grouped(round(share * pictures[0].pixels), lang)]
        known = self.regions_known(pictures[0])
        if known is None and exact:
            quick = pictures[0].pixels > 250_000
            known, about = self.count(pictures[0], every=not quick), "~ " if quick else about
        if known is not None:
            parts.insert(2, about * (self.regions_known(pictures[0]) is None) + look.w("%s regions", grouped(known, lang)))
        return " · ".join(parts), False

    def hover_text(self, look=None):
        """The exact numbers under the mouse, in the picture or in the chart."""
        look = look or Look()
        lang, levels = look.lang, self.levels
        if levels is None:
            return ""
        if self.probe is not None:
            x, y = self.probe
            return "%s: %s" % (look.w("point", x, y), self.picture.value_text(x, y, lang))
        if self.pointer is None or self.frame is None:
            return ""
        if self.view == "histogram":
            code = int(min(levels.count - 1, max(0, self.pointer[0])))
            group = self.frame.get("group", 1)
            first = code // group * group
            last = min(levels.count - 1, first + group - 1)
            name = levels.text(levels.low(first), lang) + (" – " + levels.text(levels.high(last), lang) if group > 1 or not levels.whole else "")
            parts = []
            for picture, channel in self._shown():
                codes = picture.get("level:" + channel)
                count = codes.counts[first:last + 1].sum()
                part = count / codes.total
                text = "%s px" % grouped(round(part * picture.pixels), lang) if len(self._shown()) == 1 else percent(part, lang)
                parts.append((self._curve_name(look, picture, channel) + " " if len(self._shown()) > 1 else "") + text)
                if len(self._shown()) == 1:
                    parts += [percent(part, lang), look.w("up to here", percent(codes.counts[:last + 1].sum() / codes.total, lang))]
            return name + ": " + " · ".join(parts)
        if self.view == "hue":
            hue, chroma = self.pointer[:2]
            counts = self.picture.get("hue").counts[:HUES * CHROMAS].reshape(HUES, CHROMAS)
            first = int(hue) // 2 * 4
            total = counts[first:first + 4, 1:].sum() / self.picture.get("hue").total
            return "%s %d° – %d°%s: %s" % (look.w("hue_axis"), first // 2, first // 2 + 2, "" if chroma is None else ", %s %d %%" % (
                look.w("chroma"), round(chroma * 100)), percent(total, lang))
        if self.view == "profile":
            profile = self.profile()
            at = min(profile["length"], max(0.0, self.pointer[0]))
            index = int(round(at / profile["spacing"]))
            parts = []
            for curve in profile["curves"][:4]:
                value = curve["values"][min(index, curve["values"].size - 1)]
                name = curve["name"] if len(self.pictures) > 1 else look.w(curve["channel"]) if len(profile["curves"]) > 1 else ""
                parts.append((name + " " if name else "") + decimal("%.5g" % value, lang))
            return "%s %s: %s" % (decimal("%.4g" % (index * profile["spacing"]), lang), profile["unit"], " · ".join(parts))
        codes = self.picture.get(self._key())
        x, y = codes.axes
        i, j = (int(min(a.count - 1, max(0, v))) for a, v in zip((x, y), self.pointer))
        count = codes.counts[j * 256 + i] / codes.total

        def span(axis, step):
            low, high = axis.text(axis.low(step), lang), axis.text(axis.high(step), lang)
            return low if low == high else low + " – " + high
        return "%s × %s: %s px · %s" % (span(x, i), span(y, j), grouped(round(count * self.picture.pixels), lang), percent(count, lang))

    def _tag(self, scene, look, x, y, text, low, high, taken=None):
        """A number at a threshold line, in the free row above the plot."""
        wide = look.measure(text, look.em)
        x = min(max(x, low + wide / 2), high - wide / 2)
        if taken is not None and abs(x - taken[0]) < (wide + taken[1]) / 2 + 6:
            x = taken[0] + (wide + taken[1]) / 2 + 6
            if x + wide / 2 > high:
                x = taken[0] - (wide + taken[1]) / 2 - 6
        scene.text(x, y, text, look.text, look.em, "center")
        return x, wide

    def _over_histogram(self, scene, look, frame):
        x, y, w, h = frame["plot"]
        em, px = look.em, frame["px"]
        if self.range:
            a, b = (px(v) for v in self._borders())
            left, right = max(x, a), min(x + w, b)
            if right > left:
                scene.rect(left, y, right - left, h, look.mark, 0.13)
                if len(frame["curves"]) == 1:
                    points = _inside(frame["curves"][0]["points"], left, right)
                    if len(points) > 1:
                        scene.area(np.concatenate([[[points[0, 0], y + h]], points, [[points[-1, 0], y + h]]]), look.mark, 0.62)
            low, high = self.selected_values()
            taken = None
            for name, at, value in (("low", a, low), ("high", b, high)):
                if x - 0.5 <= at <= x + w + 0.5:
                    at = min(max(at, x), x + w)
                    scene.line([(at, y - em * 0.1), (at, y + h)], look.mark, 2 if self.grip == name else 1.4)
                    scene.area([(at - 4.5, y - em * 0.45), (at + 4.5, y - em * 0.45), (at, y + 2)], look.mark)
                    taken = self._tag(scene, look, at, y - em * 1.05, self.levels.text(value, look.lang), x - em * 2, x + w, taken)
        if self.pointer is not None and x <= px(self.pointer[0]) <= x + w:
            at = px(self.pointer[0])
            scene.line([(at, y), (at, y + h)], look.text, 1, 0.55, (3, 3))
        for picture, channel, code in self._probe_places() or ():
            if code < self.levels.count and frame["c0"] <= code + 0.5 <= frame["c1"]:
                at = px(code + 0.5)
                curve = next(c for c in frame["curves"] if c["picture"] is picture and c["channel"] == channel)
                index = min(len(curve["points"]) // 2 - 1, (code - frame["first"]) // frame["group"])
                scene.line([(at, y), (at, y + h)], look.text, 1.2)
                scene.dot(at, curve["points"][index * 2, 1], 4, curve["colour"], look.text, 1.5)

    def _over_hue(self, scene, look, frame):
        (cx, cy), r, inner = frame["centre"], frame["radius"], frame["inner"]
        bars = frame.get("bars")
        if self.hues:
            start, count, low, high = self.hues
            a0, a1 = start / 2, (start + count) / 2
            r0, r1 = inner * low / (CHROMAS - 1), inner * min(1.0, (high + 1) / CHROMAS)
            if high >= CHROMAS - 1:
                r1 = r
            angles = np.radians(np.linspace(a0, a1, max(2, int(a1 - a0) + 2)))
            outside = np.radians(np.linspace(a1, a0 + 360, max(2, int(360 - a1 + a0) + 2)))
            if count < HUES:
                scene.area(np.concatenate([_arc(cx, cy, r, outside), _arc(cx, cy, 0, outside[-1:])]), look.ground, 0.62)
            if r0 > 1:
                scene.area(np.concatenate([_arc(cx, cy, r0, angles), _arc(cx, cy, 0, angles[-1:])]), look.ground, 0.62)
            ring = np.concatenate([_arc(cx, cy, r1, angles), _arc(cx, cy, r0, angles[::-1])])
            if count < HUES:
                scene.line(np.concatenate([ring, ring[:1]]), look.mark, 2)
                for angle in (angles[0], angles[-1]):
                    gx, gy = _arc(cx, cy, (inner + r) / 2, [angle])[0]
                    scene.dot(gx, gy, 4.5, look.plot, look.mark, 2)
            else:
                scene.line(_arc(cx, cy, r1, angles), look.mark, 2)
                scene.line(_arc(cx, cy, r0, angles), look.mark, 2)
            if bars:
                x, y, w, h = bars
                for a, b in ((a0, min(360, a1)), (0, a1 - 360)) if a1 > 360 else ((a0, a1),):
                    if b > a:
                        scene.rect(x + a / 360 * w, y, (b - a) / 360 * w, h, look.mark, 0.13)
                for angle in {a0 % 360, a1 % 360 if count < HUES else a0 % 360}:
                    scene.line([(x + angle / 360 * w, y), (x + angle / 360 * w, y + h)], look.mark, 1.6)
        if self.pointer is not None:
            hue, chroma = self.pointer[:2]
            scene.line([(cx, cy), *_arc(cx, cy, r, [math.radians(hue)])], look.text, 1, 0.5, (3, 3))
            if bars:
                scene.line([(bars[0] + hue / 360 * bars[2], bars[1]), (bars[0] + hue / 360 * bars[2], bars[1] + bars[3])], look.text, 1, 0.5, (3, 3))
        place = self._probe_places()
        if place:
            hue, chroma = place
            gx, gy = _arc(cx, cy, inner * min(1.0, chroma), [math.radians(hue)])[0]
            scene.dot(gx, gy, 6, None, look.ground, 4)
            scene.dot(gx, gy, 6, None, look.text, 2)
            if bars and chroma > 0:
                scene.line([(bars[0] + hue / 360 * bars[2], bars[1]), (bars[0] + hue / 360 * bars[2], bars[1] + bars[3])], look.text, 1.2)

    def _over_profile(self, scene, look, frame):
        x, y, w, h = frame["plot"]
        px, py = frame["px"], frame["py"]
        if self.along:
            a, b = max(x, px(self.along[0])), min(x + w, px(self.along[1]))
            if b > a:
                scene.rect(a, y, b - a, h, look.mark, 0.16)
            for at in map(px, self.along):
                if x - 0.5 <= at <= x + w + 0.5:
                    scene.line([(at, y), (at, y + h)], look.mark, 1.6)
        at = self._probe_places() if self.probe is not None else self.pointer[0] if self.pointer is not None else None
        if at is not None and frame["c0"] <= at <= frame["c1"]:
            profile = self.profile()
            index = min(profile["curves"][0]["values"].size - 1, max(0, int(round(at / profile["spacing"]))))
            at = px(index * profile["spacing"])
            if x - 1 <= at <= x + w + 1:
                scene.line([(at, y), (at, y + h)], look.text, 1, 0.7)
                for curve in profile["curves"]:
                    if np.isfinite(curve["values"][index]):
                        scene.dot(at, py(curve["values"][index]), 3.5, look.plot, look.text, 1.5)

    def _over_joint(self, scene, look, frame):
        x, y, w, h = frame["plot"]
        px, py = frame["px"], frame["py"]
        choice = self._choice()
        if choice:
            a, b = min(max(px(choice["x0"]), x), x + w), min(max(px(choice["x1"] + 1), x), x + w)
            c, d = min(max(py(choice["y1"] + 1), y), y + h), min(max(py(choice["y0"]), y), y + h)
            for rect in ((x, y, w, c - y), (x, d, w, y + h - d), (x, c, a - x, d - c), (b, c, x + w - b, d - c)):
                if rect[2] > 0 and rect[3] > 0:
                    scene.rect(*rect, look.plot, 0.5)
            scene.line([(a, c), (b, c), (b, d), (a, d), (a, c)], look.mark, 2)
        if self.pointer is not None:
            at, down = px(self.pointer[0]), py(self.pointer[1])
            if x <= at <= x + w and y <= down <= y + h:
                scene.line([(at, y), (at, y + h)], look.text, 1, 0.45, (3, 3))
                scene.line([(x, down), (x + w, down)], look.text, 1, 0.45, (3, 3))
        place = self._probe_places()
        if place:
            at, down = px(place[0]), py(place[1])
            if x <= at <= x + w and y <= down <= y + h:
                scene.dot(at, down, 6, None, look.ground, 4)
                scene.dot(at, down, 6, None, look.text, 2)

    # -- gestures in the chart (places in the last drawing) ------------------------------ #
    REACH = 7

    def _hue_at(self, x, y):
        """``(degrees, colourfulness or None)`` under a place, on the wheel or in the bars beside it."""
        frame = self.frame
        if "bars" in frame:
            bx, by, bw, bh = frame["bars"]
            if bx - 4 <= x <= bx + bw + 4 and by - 4 <= y <= by + bh + 14:
                return min(359.999, max(0.0, (x - bx) / bw * 360)), None
        cx, cy = frame["centre"]
        return math.degrees(math.atan2(x - cx, cy - y)) % 360, math.hypot(x - cx, y - cy) / frame["inner"]

    def _on_wheel(self, x, y):
        chroma = self._hue_at(x, y)[1]
        return chroma is None or chroma <= self.frame["radius"] / self.frame["inner"] + 0.12

    def hit(self, x, y):
        """What the mouse would take hold of here: a part of the selection ("low", "high", "start", "stop", "inner", "outer", "left", "right",
        "bottom", "top", "move"), "plot" (a new selection) or ``None``."""
        frame = self.frame
        if frame is None or frame["view"] != self.view or self.levels is None:
            return None
        if self.view == "hue":
            if "centre" not in frame or not self._on_wheel(x, y):
                return None
            hue, chroma = self._hue_at(x, y)
            if self.hues:
                start, count, low, high = self.hues
                reach = self.REACH / (frame["bars"][2] / 360 if chroma is None else max(8.0, chroma * frame["inner"]) * math.pi / 180)
                if count < HUES and (chroma is None or chroma > low / CHROMAS):
                    near = [(abs((hue - angle + 180) % 360 - 180), name) for name, angle in (("start", start / 2), ("stop", (start + count) / 2))]
                    if min(near)[0] <= reach:
                        return min(near)[1]
                if chroma is not None and ((hue - start / 2) % 360) <= count / 2:
                    if abs(chroma - low / (CHROMAS - 1)) * frame["inner"] <= self.REACH:
                        return "inner"
                    if high < CHROMAS - 1 and abs(chroma - high / (CHROMAS - 1)) * frame["inner"] <= self.REACH:
                        return "outer"
            return "plot"
        if "plot" not in frame:
            return None
        px, py, pw, ph = frame["plot"]
        above = 1.6 * frame["look"].em if self.view in ("histogram", "profile") else 4
        if not (px - self.REACH <= x <= px + pw + self.REACH and py - above <= y <= py + ph + 6):
            return None
        near = []
        if self.view == "histogram" and self.range:
            near = [(abs(frame["px"](v) - x), name) for v, name in zip(self._borders(), ("low", "high"))]
        elif self.view == "profile" and self.along:
            near = [(abs(frame["px"](self.along[0]) - x), "low"), (abs(frame["px"](self.along[1]) - x), "high")]
        elif self.view in ("joint", "scatter"):
            choice = self._choice()
            if choice:
                a, b = frame["px"](choice["x0"]), frame["px"](choice["x1"] + 1)
                c, d = frame["py"](choice["y0"]), frame["py"](choice["y1"] + 1)
                if d - self.REACH <= y <= c + self.REACH:
                    near += [(abs(a - x), "left"), (abs(b - x), "right")]
                if a - self.REACH <= x <= b + self.REACH:
                    near += [(abs(c - y), "bottom"), (abs(d - y), "top")]
                if a < x < b and d < y < c and min(near)[0] > self.REACH:
                    return "move"
        return min(near)[1] if near and min(near)[0] <= self.REACH else "plot"

    def _place(self, x, y):
        """The place under the mouse on the axes: codes, distance, or steps of both axes."""
        px, py, pw, ph = self.frame["plot"]
        sx, sy = min(1.0, max(0.0, (x - px) / pw)), min(1.0, max(0.0, 1 - (y - py) / ph))
        if self.view in ("histogram", "profile"):
            return (self.frame["c0"] + sx * (self.frame["c1"] - self.frame["c0"]),)
        return self.frame["a0"] + sx * (self.frame["a1"] - self.frame["a0"]), self.frame["b0"] + sy * (self.frame["b1"] - self.frame["b0"])

    def move(self, x=None, y=None):
        """The mouse moves over the chart without a button (``None``: it leaves). ``True`` when something changes."""
        old = self.pointer
        if x is None or self.hit(x, y) is None:
            self.pointer = None
        elif self.view == "hue":
            self.pointer = self._hue_at(x, y)
        elif self.view in VIEWS:
            self.pointer = self._place(x, y)
        return self.pointer != old

    def press(self, x, y, pan=False):
        """The button goes down. ``True`` when a drag begins here."""
        part = self.hit(x, y)
        if part is None:
            return False
        if pan and self.view == "hue":
            return False
        self._drag = {"part": "pan" if pan else part, "from": (x, y), "far": False,
                      "place": self._hue_at(x, y) if self.view == "hue" else self._place(x, y), "seen": self.visible() if self.view != "hue" else None,
                      "before": (self.range, self.hues, self.box, self.along, self.typed), "choice": self._choice(), "turn": 0.0,
                      "group": self.frame.get("group", 1)}
        if part in ("low", "high"):
            self.grip = part
        self.pointer = None
        return True

    def drag(self, x, y):
        """The mouse moves with the button down. ``True`` when the selection or the zoom has changed."""
        d = self._drag
        if d is None:
            return False
        if not d["far"] and math.hypot(x - d["from"][0], y - d["from"][1]) < 3:
            return False
        d["far"] = True
        before = self.range, self.hues, self.box, self.along, self.typed, dict(self.zoomed)
        if d["part"] == "pan":
            self._pan(x, y, d)
        else:
            {"histogram": self._drag_range, "hue": self._drag_hue, "profile": self._drag_along}.get(self.view, self._drag_box)(x, y, d)
        return before != (self.range, self.hues, self.box, self.along, self.typed, self.zoomed)

    def _pan(self, x, y, d):
        _px, _py, pw, ph = self.frame["plot"]
        sx, sy, seen = (x - d["from"][0]) / pw, (y - d["from"][1]) / ph, d["seen"]
        dx = (seen[1] - seen[0]) * sx
        if self.view == "histogram":
            self._zoom_histogram(seen[0] - dx, seen[1] - dx)
        elif self.view == "profile":
            self._set_profile_zoom(seen[0] - dx, seen[1] - dx)
        else:
            dy = (seen[3] - seen[2]) * sy
            self._set_joint_zoom(seen[0] - dx, seen[1] - dx, seen[2] + dy, seen[3] + dy)

    def _drag_range(self, x, y, d):
        here, top = self._place(x, y)[0], self.levels.count - 1
        if d["part"] in ("low", "high"):                         # the other line stays; drawn over it, they change their roles
            low, high = d["before"][0]
            fixed, edge = (high + 1 if d["part"] == "low" else low), int(round(here))
            if edge == fixed:
                edge += -1 if d["part"] == "low" else 1
            self.grip = "low" if edge < fixed else "high"
            low, high = min(edge, fixed), max(edge, fixed) - 1
            typed = d["before"][4]                               # the line that stays keeps the number that was typed for it
            self.typed = (None, None) if self.grip != d["part"] else (None, typed[1]) if self.grip == "low" else (typed[0], None)
        else:
            group = d["group"]                                   # whole bars, so that a line never cuts one
            a, b = sorted((d["place"][0], here))
            low, high = int(a // group) * group, int(b // group) * group + group - 1
            self.grip = "high" if here >= d["place"][0] else "low"
            self.typed = None, None
        low, high = min(top, max(0, low)), max(0, min(top, high))
        self.range = min(low, high), max(low, high)

    def _drag_along(self, x, y, d):
        here = self._place(x, y)[0]
        if d["part"] in ("low", "high"):
            other = d["before"][3][1 if d["part"] == "low" else 0]
        else:
            other = d["place"][0]
        self.along = min(here, other), max(here, other)

    def _drag_hue(self, x, y, d):
        hue, chroma = self._hue_at(x, y)
        if d["part"] in ("inner", "outer"):
            if chroma is not None:
                start, count, low, high = self.hues
                place = min(CHROMAS - 1, max(1, int(round(chroma * (CHROMAS - 1)))))
                self.hues = (start, count, min(place, high), high) if d["part"] == "inner" else (start, count, low, max(place, low))
            return
        last = d.get("last", d["place"][0])
        d["turn"] += (hue - last + 180) % 360 - 180 if chroma is not None else hue - last
        d["last"] = hue
        turn = max(-360.0, min(360.0, d["turn"]))
        low, high = (d["before"][1] or (0, 0, 9, CHROMAS - 1))[2:]
        if d["part"] == "plot":
            a, b = sorted((d["place"][0], d["place"][0] + turn))
        else:
            start, count = d["before"][1][:2]
            a, b = start / 2, (start + count) / 2
            a, b = (min(b - 0.5, a + turn), b) if d["part"] == "start" else (a, max(a + 0.5, b + turn))
        first, last = int(round(a * 2)), int(round(b * 2))
        self.hues = first % HUES, min(HUES, max(1, last - first)), low, high

    def _drag_box(self, x, y, d):
        axes = self.picture.get(self._key()).axes
        place, choice, part = self._place(x, y), d["choice"], d["part"]
        if part == "plot":
            spans = [sorted((int(min(a.count - 1e-6, s)), int(min(a.count - 1e-6, e)))) for a, s, e in zip(axes, d["place"], place)]
        else:
            spans = [[choice["x0"], choice["x1"]], [choice["y0"], choice["y1"]]]
            if part == "move":
                for span, axis, start, here in zip(spans, axes, d["place"], place):
                    shift = max(-span[0], min(axis.count - 1 - span[1], int(round(here - start))))
                    span[0] += shift
                    span[1] += shift
            else:
                span, axis, here = (spans[0], axes[0], place[0]) if part in ("left", "right") else (spans[1], axes[1], place[1])
                if part in ("left", "bottom"):
                    span[0] = max(0, min(span[1], int(round(here))))
                else:
                    span[1] = min(axis.count - 1, max(span[0], int(round(here)) - 1))
        self.box = axes[0].low(spans[0][0]), axes[0].high(spans[0][1]), axes[1].low(spans[1][0]), axes[1].high(spans[1][1])

    def release(self):
        """The button goes up. A click without a drag into the free part of the chart takes the selection away. ``True`` when it has changed."""
        d, self._drag = self._drag, None
        if d is None:
            return False
        if not d["far"] and d["part"] == "plot":
            self.clear()
        return d["before"] != (self.range, self.hues, self.box, self.along, self.typed)

    def dragging(self):
        return self._drag is not None

    def nudge(self, steps):
        """Arrow keys: move the active threshold line (or the hue range, the box, the marked part of the profile). ``False`` without a selection."""
        if self.view == "histogram" and self.range:
            low, high = self.range
            if self.grip == "low":
                low, self.typed = min(high, max(0, low + steps)), (None, self.typed[1])
            else:
                high, self.typed = max(low, min(self.levels.count - 1, high + steps)), (self.typed[0], None)
            self.range = low, high
        elif self.view == "hue" and self.hues:
            self.hues = ((self.hues[0] + steps) % HUES, *self.hues[1:])
        elif self.view in ("joint", "scatter") and self.box:
            choice, (x, y) = self._choice(), self.picture.get(self._key()).axes
            shift = max(-choice["x0"], min(x.count - 1 - choice["x1"], steps))
            self.box = x.low(choice["x0"] + shift), x.high(choice["x1"] + shift), *self.box[2:]
        elif self.view == "profile" and self.along:
            profile, (a, b) = self.profile(), self.along
            shift = max(-a, min(profile["length"] - b, steps * profile["spacing"]))
            self.along = a + shift, b + shift
        else:
            return False
        return True

    # -- the way back: commands, sentences, files ---------------------------------------- #
    def commands(self):
        """``{"shell": ..., "python": ...}``: what repeats the selection exactly, or ``{}``. The words IN and OUT stand for files that are not known."""
        choice = self._choice()
        if self.view == "profile" and self.levels is not None:
            numbers = [_exact(v) for end in self.line for v in end]
            source = _quoted(self.picture.path or "IN.png")
            shell, python = [], []
            channel = self.channel if self.picture.colour else "grey"
            for there, option, name, value in ((self.line_width != 1, "--width", "line_width", self.line_width),
                                               (self.edge_share != 0.3, "--edges", "edge_share", self.edge_share),
                                               (channel != "grey", "--channel", "channel", channel), (self.channels, "--channels", "channels", True)):
                if there:
                    shell.append(option if value is True else "%s %s" % (option, value))
                    python.append(", %s=%r" % (name, value))
            if self.units:
                shell += ["%s %s" % (option, _exact(self.units[key]) if key == "per_pixel" else _quoted(self.units[key].replace('"', "''")))
                          for key, option in (("per_pixel", "--per-pixel"), ("length", "--length-unit"), ("value", "--value-unit")) if key in self.units]
                python.append(", units=%r" % (self.units,))
            return {"shell": " ".join(["fullseye chart %s --view profile --line %s" % (source, " ".join(numbers)), *shell]),
                    "python": "fullseye.show(chart(image, view='profile', line=(%s)%s))" % (", ".join(numbers), "".join(python))}
        if choice is None:
            return {}
        picture = self.picture
        source, target = _quoted(picture.path or "IN.png"), "OUT.png"
        module = "fullseye_view_chart_model"
        if choice["kind"] == "range":
            low, high = (_plain(v) for v in self.selected_values())
            channel = self.channel if picture.colour else "grey"
            shell, python = [], []
            cut = self._cut() or (None, None)
            if self.range[0] > 0 or cut[0] is not None and low > self.levels.least:
                shell.append("--low %s" % _exact(low))
                python.append("low=%s" % _exact(low))
            if self.range[1] < self.levels.count - 1 or cut[1] is not None and high < self.levels.most or not shell:
                shell.append("--high %s" % _exact(high))
                python.append("high=%s" % _exact(high))
            if channel != "grey":
                shell.append("--channel " + channel)
                python.append("channel=%r" % channel)
            result = {"shell": "fullseye chart threshold %s %s %s" % (source, target, " ".join(shell)),
                      "python": "%s.threshold(image, %s)" % (module, ", ".join(python))}
            if self._operator(picture):
                full = float(np.iinfo(picture.array.dtype).max)
                a = repr(round((low - 0.5) / full, 9))           # the operator asks value > a: half way between two levels
                result["shell"] = "fullseye apply threshold %s %s --a %s" % (source, target, a)
                result["python"] = 'fullseye.apply(image / %g, "threshold", %s)' % (full, a)
            return result
        if len(self.pictures) > 1 and any(p.array.dtype != np.uint8 for p in self.pictures):
            return {}                                            # the axes span all pictures here; the command sees one and would have other steps
        if choice["kind"] == "hue":
            facts = self.hues[0] / 2, (self.hues[0] + self.hues[1]) % HUES / 2, *(round(v * 100 / (CHROMAS - 1), 2) for v in self.hues[2:])
            more = " --max-chroma %g" % facts[3] if facts[3] < 100 else ""
            return {"shell": "fullseye chart hue %s %s --from %g --to %g --min-chroma %g%s" % (source, target, *facts[:3], more),
                    "python": "%s.hue_range(image, %g, %g, min_chroma=%g, max_chroma=%g)" % (module, *facts)}
        if any(f in self.picture.features for f in self.pair):
            return {}                                            # a feature that the caller has computed: no command knows it
        numbers = []
        for axis, low, high in zip(self.picture.get(self._key()).axes, self.box[::2], self.box[1::2]):
            numbers += next((pair for pair in ([_exact(float("%.*g" % (digits, v))) for v in (low, high)] for digits in range(3, 17))
                             if axis.between(*map(float, pair)) == axis.between(low, high)), [_exact(low), _exact(high)])
        return {"shell": "fullseye chart box %s %s --x %s %s %s --y %s %s %s" % (source, target, self.pair[0], *numbers[:2], self.pair[1], *numbers[2:]),
                "python": "%s.feature_box(image, %r, %s, %s, %r, %s, %s)" % (module, self.pair[0], *numbers[:2], self.pair[1], *numbers[2:])}

    def _operator(self, picture):
        """Can the operator ``threshold`` (value > a, 0..1) do exactly this? Only for grey pictures of 8 or 16 bit with an open upper end."""
        return (picture.array.dtype in (np.uint8, np.uint16) and self.levels.whole and not picture.colour and self.range[0] > 0
                and self.levels.high(self.range[1]) >= limits(picture.array)[1] and not picture.path.lower().endswith((".npy", ".pfm")))

    def command(self):
        """The command that repeats the current selection, ``""`` when there is none."""
        return self.commands().get("shell", "")

    def sentence(self):
        """One sentence for an AI model: what the chart shows, what is selected, how to repeat it. Always English."""
        picture = self.picture
        name = "%s%s (%d x %d, %s)" % (word(self.view), " of " + picture.name if picture.name else "", picture.width, picture.height, picture.array.dtype)
        if self.levels is None:
            return "%s: %s." % (name, word(self.message))
        text, facts = name, self.selection()
        if self.view == "histogram":
            stats = self.statistics()
            if stats["count"]:
                text += ": %s from %s to %s, mean %.5g, median %.5g" % (self.channel, self.levels.text(stats["min"]), self.levels.text(stats["max"]),
                                                                        stats["mean"], stats["median"])
            if stats.get("left_out"):
                text += ", %d pixels without a finite value left out" % stats["left_out"]
        elif self.view == "hue" and not picture.colour:
            return text + ": this chart needs a colour picture."
        elif self.view == "profile":
            profile = self.profile()
            edges = profile["edges"]
            text += " from (%g, %g) to (%g, %g), %.5g %s long, %d edges" % (*self.line[0], *self.line[1], profile["length"], profile["unit"], len(edges))
            if edges:
                text += " at %s%s" % (", ".join("%.4g" % e["at"] for e in edges[:12]), " ..." if len(edges) > 12 else "")
            gaps = [e["next"] for e in edges if "next" in e]
            if gaps:
                text += ", distances %s%s" % (", ".join("%.4g" % g for g in gaps[:11]), " ..." if len(gaps) > 11 else "")
        elif self.view in ("joint", "scatter"):
            text += " of %s and %s" % self.pair
        elif self.view in DRAWINGS:
            text += " (chart of another module)"
        if len(self.pictures) > 1:
            text += "; compared with %s" % ", ".join(p.name for p in self.pictures if p is not picture)
        if facts and facts["kind"] == "along":
            text += "; marked: %.5g to %.5g %s" % (facts["from"], facts["to"], facts["unit"])
        elif facts:
            what = {"range": lambda f: "%s %s to %s" % (f["channel"], self.levels.text(f["low"]), self.levels.text(f["high"])),
                    "hue": lambda f: "hue %g to %g degrees, colourfulness %.3g to %.3g %%" % (f["start"], f["stop"], f["min_chroma"], f["max_chroma"]),
                    "box": lambda f: "%s %.5g to %.5g, %s %.5g to %.5g" % (f["x"], f["x_low"], f["x_high"], f["y"], f["y_low"], f["y_high"])}[facts["kind"]](facts)
            text += "; selected %s: %s%s, %d pixels" % (what, "" if facts["exact"] else "about ", percent(facts["share"]), facts["pixels"])
            if "shares" in facts:
                text += " (%s)" % ", ".join("%s %s" % (n, percent(s)) for n, s in facts["shares"].items())
            if facts["regions"] is not None:
                text += " in %d region%s" % (facts["regions"], "" if facts["regions"] == 1 else "s")
            if facts["command"]:
                text += "; repeat with: " + facts["command"]
        return text + "."

    def numbers(self):
        """The numbers of the current view as plain values (JSON): settings, statistics, selection, profile."""
        result = {"view": self.view, "size": [self.picture.width, self.picture.height], "type": str(self.picture.array.dtype),
                  "pictures": [p.name for p in self.pictures], "units": dict(self.units), "sentence": self.sentence()}
        if self.levels is None:
            return result
        if self.view == "histogram":
            result["statistics"] = {(p.name or "picture"): self.statistics(p) for p in self.pictures}
            result["channel"] = self.channel
        elif self.view == "profile":
            profile = self.profile()
            result.update(line=[list(p) for p in self.line], length=profile["length"], unit=profile["unit"],
                          edges=[{k: v for k, v in e.items()} for e in profile["edges"]])
        elif self.view in ("joint", "scatter"):
            result["features"] = list(self.pair)
        result["selection"] = self.selection()
        return result

    def table(self):
        """The numbers of the chart as rows, the first one with the names of the columns."""
        if self.levels is None:
            raise ValueError(word(self.message))
        if self.view == "histogram":
            shown, levels = self._shown(), self.levels
            counts = [p.get("level:" + c).counts[:levels.count] * (1 if p.get("level:" + c).step == 1 else p.pixels / p.get("level:" + c).total)
                      for p, c in shown]
            names = [" ".join(filter(None, (p.name if len(self.pictures) > 1 else "", c))) + " pixels" for p, c in shown]
            used = np.flatnonzero(np.sum(counts, 0))
            rows = range(used[0], used[-1] + 1) if used.size else ()
            head = ["value"] if levels.whole else ["from", "to"]
            return [head + names] + [([_plain(levels.low(i))] if levels.whole else [_plain(levels.low(i)), _plain(levels.high(i))])
                                     + [int(round(float(c[i]))) for c in counts] for i in rows]
        if self.view == "hue":
            if not self.picture.colour:
                raise ValueError(word("needs colour"))
            codes = self.picture.get("hue")
            wheel = codes.counts[:HUES * CHROMAS].reshape(HUES, CHROMAS) * self._scale(codes, self.picture)
            return [["hue from", "hue to", "pixels"]] + [[i / 2, (i + 1) / 2, int(round(float(row.sum())))] for i, row in enumerate(wheel[:, 1:])]
        if self.view == "profile":
            profile = self.profile()
            names = [" ".join(filter(None, (c["name"] if len(self.pictures) > 1 else "", c["channel"]))) for c in profile["curves"]]
            values = np.column_stack([c["values"] for c in profile["curves"]])
            rows = [["distance " + profile["unit"], *names]] + [[i * profile["spacing"], *map(float, row)] for i, row in enumerate(values)]
            return rows + [[], ["edge at " + profile["unit"], "direction", "to the next"]] + [
                [e["at"], "up" if e["rise"] else "down", e.get("next", "")] for e in profile["edges"]]
        if self.view in DRAWINGS:
            raise ValueError("this chart has no table of numbers: save it as PNG or SVG")
        codes = self.picture.get(self._key())
        x, y = codes.axes
        counts = codes.counts.reshape(256, 256)[:y.count, :x.count]
        rows, columns = np.nonzero(counts)
        scale = self._scale(codes, self.picture)
        return [["%s from" % x.name, "%s to" % x.name, "%s from" % y.name, "%s to" % y.name, "pixels"]] + [
            [x.low(i), x.high(i), y.low(j), y.high(j), int(round(counts[j, i] * scale))] for j, i in zip(rows.tolist(), columns.tolist())]

    def text_table(self, separator="\t"):
        """:meth:`table` as text: with tabs for a spreadsheet, with commas as CSV."""
        space = io.StringIO()
        csv.writer(space, delimiter=separator, lineterminator="\n").writerows([[_safe(c) for c in row] for row in self.table()])
        return space.getvalue()

    def _whole_scene(self, width, height, dark, lang, em=None, ratio=1.0):
        if not (isinstance(width, (int, np.integer)) and isinstance(height, (int, np.integer)) and 90 <= width <= 20000 and 70 <= height <= 20000):
            raise ValueError("size: expected a width from 90 and a height from 70 to 20000, got %r x %r" % (width, height))
        frame, pointer, probe = self.frame, self.pointer, self.probe
        self.pointer = self.probe = None                         # a file does not show where the mouse was
        try:
            self.finish()
            look = Look(dark, lang, em or max(11.0, min(20.0, min(width / 60, height / 32))))
            hint = self.levels is None or self._choice() is None and not (self.view == "profile" and (self.own_line or self.along))
            scene = self.draw(width, height, look, ratio=ratio, quiet=hint)
            if "plot" in self.frame or "centre" in self.frame:
                over = self.draw_over()
                scene.extend(over[:-1] if hint and len(over) and over[-1][0] == "text" else over)        # the hint is for the mouse
            return scene, look
        finally:
            self.frame, self.pointer, self.probe = frame, pointer, probe

    def picture_file(self, width=960, height=600, dark=False, lang="en", scale=1.0):
        """The chart as a Pillow picture."""
        scene, look = self._whole_scene(width, height, dark, lang, ratio=scale)
        return to_pillow(scene, scale, look.lang)

    def to_drawing(self, width=960, height=600, dark=False, lang="en"):
        """The chart as the drawing type of the package: ``fullseye.show`` puts it into a window of its own as it is now."""
        return self._whole_scene(width, height, dark, lang, ratio=2.0)[0].to_drawing(self.sentence()[:300])

    def svg(self, width=960, height=600, dark=False, lang="en"):
        scene, look = self._whole_scene(width, height, dark, lang, ratio=2.0)
        return to_svg(scene, look.lang, ", ".join(("Segoe UI", *studio_theme.UI_FONTS[look.lang if look.lang in studio_theme.UI_FONTS else "en"], "sans-serif")),
                      self.sentence())

    def save(self, path, width=960, height=600, dark=False, lang="en", scale=1.0):
        """Write PNG, SVG, CSV or JSON (the drawing, see ``Scene.to_drawing``), by the ending of the name: completely or not at all."""
        path = os.path.abspath(os.path.expanduser(os.fspath(path)))
        ending, folder = os.path.splitext(path)[1].lower(), os.path.dirname(path)
        if ending not in (".png", ".svg", ".csv", ".json"):
            raise ValueError("%s: expected a name with .png, .svg, .csv or .json" % (os.path.basename(path) or path))
        if not os.path.isdir(folder):
            raise FileNotFoundError("no folder %s" % folder)
        if ending == ".png":
            space = io.BytesIO()
            self.picture_file(width, height, dark, lang, scale).convert("RGB").save(space, "PNG")
            content = space.getvalue()
        else:
            if ending == ".csv":
                self.finish()
            content = (self.svg(width, height, dark, lang).encode("utf-8") if ending == ".svg" else
                       self.to_drawing(width, height, dark, lang).to_json(indent=1).encode("utf-8") if ending == ".json" else self.text_table(",").encode("utf-8-sig"))
        handle, temporary = _open_temporary(suffix=ending, prefix=".fullseye-", dir=folder)
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(content)
            if os.name != "nt":
                mask = os.umask(0)
                os.umask(mask)
                os.chmod(temporary, 0o666 & ~mask)
            os.replace(temporary, path)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise
        return path

    # -- one line of text for everything ------------------------------------------------- #
    HELP = ("view NAME, range LOW HIGH, threshold LOW or auto, hue FROM TO [MIN_CHROMA [MAX_CHROMA]], box X_LOW X_HIGH Y_LOW Y_HIGH, line X0 Y0 X1 Y1, "
            "width PIXELS, edges SHARE, measure FROM TO, features X Y, channel NAME, channels on or off, log on or off, cumulative on or off, "
            "picture NUMBER, zoom LOW HIGH or fit, point X Y, clear, command, numbers")

    def do(self, text):
        """What the mouse can do, as a line of text (``fullseye windows do NAME "range 100 200"``). Returns a sentence."""
        words = [w for w in re.split(r"[\s,]+", str(text).strip()) if w]
        if not words:
            raise ValueError("expected one of: " + self.HELP)
        verb, rest = words[0].lower(), words[1:]

        def count(*good):
            if len(rest) not in good:
                raise ValueError("%s: expected %s, got %d. Known: %s" % (verb, " or ".join("%d word%s" % (n, "" if n == 1 else "s") for n in good), len(rest), self.HELP))

        def switch():
            count(1)
            if rest[0].lower() not in ("on", "off"):
                raise ValueError("%s: expected on or off, got %r" % (verb, rest[0]))
            return rest[0].lower() == "on"
        if verb == "view":
            count(1)
            self.set(view={"2d": "joint", "wheel": "hue", "hist": "histogram"}.get(rest[0].lower(), rest[0].lower()))
        elif verb == "range":
            count(2)
            self.select_range(*rest)
        elif verb == "threshold":
            count(1, 2)
            self.start_threshold() if rest[0].lower() in ("auto", "otsu") else self.select_range(*rest)
        elif verb == "hue":
            count(2, 3, 4)
            self.select_hue(*rest)
        elif verb == "box":
            count(4)
            self.select_box(*rest)
        elif verb == "line":
            count(4)
            self.set_line(*rest)
            self.view = "profile"
        elif verb == "width":
            count(1)
            self.set(line_width=rest[0])
        elif verb == "edges":
            count(1)
            self.set(edge_share=rest[0])
        elif verb == "measure":
            count(2)
            self.measure(*rest)
        elif verb == "features":
            count(2)
            self.set(features=rest, view=self.view if self.view == "scatter" else "joint")
        elif verb == "channel":
            count(1)
            self.set(channel=rest[0].lower())
        elif verb in ("channels", "log", "cumulative"):
            self.set(**{verb: switch()})
        elif verb == "picture":
            count(1)
            self.set(active=rest[0])
        elif verb == "zoom":
            count(1, 2, 4)
            if len(rest) == 1 and rest[0].lower() != "fit":
                raise ValueError("zoom: expected two numbers or fit, got %r" % rest[0])
            self.zoom_to(*([] if len(rest) == 1 else rest))
        elif verb == "point":
            count(2)
            x, y = (int(_number(v, "point")) for v in rest)
            if not self.picture.inside(x, y):
                raise ValueError("point: expected a pixel of the picture (%d x %d), got %d, %d" % (self.picture.width, self.picture.height, x, y))
            self.point_at(x, y)
            return "x=%d, y=%d: %s" % (x, y, self.picture.value_text(x, y))
        elif verb == "clear":
            self.clear()
        elif verb == "command":
            return self.command() or "nothing is selected"
        elif verb != "numbers":
            raise ValueError("unknown word %r. Known: %s" % (verb, self.HELP))
        if self._choice() is not None and self.picture.pixels <= DIRECT_PIXELS:
            self.finish()
        return self.sentence()


def _plain(value):
    return value.item() if isinstance(value, np.generic) else value


def check_units(units):
    """``{"value": "DN", "length": "µm", "per_pixel": 2.5}``, all of them optional."""
    if not units:
        return {}
    if not isinstance(units, dict) or set(units) - {"value", "length", "per_pixel"}:
        raise ValueError('units: expected a dict with "value", "length" and "per_pixel", got %r' % (units,))
    result = {k: str(v)[:16] for k, v in units.items() if k != "per_pixel" and v}
    if "per_pixel" in units:
        size = _number(units["per_pixel"], "per_pixel")
        if size <= 0:
            raise ValueError("per_pixel: expected the size of a pixel, larger than 0, got %g" % size)
        if "length" not in result:
            raise ValueError('units: per_pixel needs the unit of the length, for example {"length": "µm", "per_pixel": 2.5}')
        result["per_pixel"] = size
    elif "length" in result:
        raise ValueError('units: length needs the size of a pixel, for example {"length": "µm", "per_pixel": 2.5}')
    return result


# --------------------------------------------------------------------------- #
# small helpers of the drawing
# --------------------------------------------------------------------------- #
def _comma(look):
    return "," if look.lang in ("de", "fr") else "."


def _arc(cx, cy, r, angles):
    angles = np.asarray(angles, np.float64)
    return np.column_stack([cx + r * np.sin(angles), cy - r * np.cos(angles)])


def _hue_colour(hue, dark):
    value = 0.95 if dark else 0.78
    parts = [min(1.0, max(0.0, abs((hue / 60 + shift) % 6 - 3) - 1)) * value for shift in (0, 4, 2)]
    return "#%02x%02x%02x" % tuple(round(p * 255) for p in parts)


def _ramp(share, dark):
    """0..1 as colours, RGBA; light and dark run in the direction that stands out from the ground."""
    stops = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in RAMP[dark]], np.float64)
    place = np.clip(share, 0, 1) * (len(stops) - 1)
    result = np.empty(share.shape + (4,), np.uint8)
    for i in range(3):
        result[..., i] = np.interp(place, np.arange(len(stops)), stops[:, i]).round()
    result[..., 3] = 255
    return result


def _readable(colours, look):
    """The colours of pixels as dots: moved a little towards the text colour, so that black is seen on a dark ground and white on a light one."""
    if colours.dtype != np.uint8:
        return np.broadcast_to(np.array([int(look.accent[i:i + 2], 16) for i in (1, 3, 5)], np.uint8), colours.shape)
    text = np.array([int(look.text[i:i + 2], 16) for i in (1, 3, 5)], np.float64)
    return (colours * 0.72 + text * 0.28).round().astype(np.uint8)


def _inside(points, low, high):
    """The part of a curve between two x, with its ends cut there."""
    x = points[:, 0]
    part = points[(x >= low) & (x <= high)]
    order = np.isfinite(points[:, 1])
    if not order.any() or x[-1] < low or x[0] > high:
        return part
    ends = []
    for at in (low, high):
        i = int(np.searchsorted(x, at, "right"))
        if 0 < i < len(x) and x[i] != x[i - 1]:
            share = (at - x[i - 1]) / (x[i] - x[i - 1])
            ends.append([[at, points[i - 1, 1] * (1 - share) + points[i, 1] * share]])
        else:
            ends.append(np.empty((0, 2)))
    return np.concatenate([ends[0], part, ends[1]])


def _pieces(points):
    """A curve without its gaps (values that are no numbers)."""
    good = np.isfinite(points[:, 1])
    if good.all():
        return [points] if len(points) > 1 else []
    cuts = np.flatnonzero(np.diff(good.astype(np.int8))) + 1
    return [p for p in np.split(points, cuts) if len(p) > 1 and np.isfinite(p[0, 1])]


def _ribbon(points, thick, step=0.5):
    """A dense curve as areas: for each half unit of the width from its lowest to its highest place, and the thickness of the pen around
    it. It looks like the line; filling it is much quicker than drawing thousands of short thick strokes. In
    short parts, because the time for one polygon grows with the square of its corners; they overlap, so that no seam shows."""
    x, y = points[:, 0], points[:, 1]
    count = max(2, int(math.ceil((x[-1] - x[0]) / step)))
    borders = np.linspace(x[0], x[-1], count + 1)
    at = np.interp(borders, x, y)
    low, high = np.minimum(at[:-1], at[1:]), np.maximum(at[:-1], at[1:])
    column = np.clip(np.searchsorted(borders, x, "right") - 1, 0, count - 1)
    np.minimum.at(low, column, y)
    np.maximum.at(high, column, y)
    low, high = np.pad(low, 1, "edge"), np.pad(high, 1, "edge")             # the pen is also wide in the direction of x
    low = np.minimum(np.minimum(low[:-2], low[2:]) + thick * 0.2, low[1:-1]) - thick / 2
    high = np.maximum(np.maximum(high[:-2], high[2:]) - thick * 0.2, high[1:-1]) + thick / 2
    middle = (borders[:-1] + borders[1:]) / 2
    middle[0], middle[-1] = x[0], x[-1]
    top, bottom = np.column_stack([middle, low]), np.column_stack([middle, high])
    return [np.concatenate([top[i:i + 26], bottom[i:i + 26][::-1]]) for i in range(0, max(1, count - 2), 24)]


def _thin(points, width):
    """At most four points per pixel of the width (first, lowest, highest, last): the same picture with fewer lines."""
    count = max(64, int(width))
    if len(points) <= 6 * count or not np.isfinite(points).all():
        return points
    size = len(points) // count
    whole = points[:len(points) // size * size].reshape(-1, size, 2)
    row = np.arange(len(whole))
    chosen = np.sort(np.stack([np.zeros_like(row), whole[..., 1].argmin(1), whole[..., 1].argmax(1), np.full_like(row, size - 1)], 1), 1)
    return np.concatenate([whole[row[:, None], chosen].reshape(-1, 2), points[len(points) // size * size:]])


def _axis_ticks(axis, a, b, most):
    if axis.name == "hue":
        return [v for v in angle_ticks(axis.value(a), axis.value(b), most)]
    high = axis.value(b) - (1 if axis.whole and b >= axis.count else 0)
    return ticks(axis.value(a), high, most, whole=axis.whole)


def _cells(borders, low, high):
    """``[(first, end, from, to)]``: runs of cells that are equally wide between *low* and *high*, the longest first. A cell that the border of the
    plot cuts is a run of its own: it is cut there, and the others stay where the axis has them."""
    ends = np.clip(np.asarray(borders, np.float64), low, high)
    wide, runs, first = np.diff(ends), [], 0
    for i in range(1, len(wide) + 1):
        if i == len(wide) or abs(wide[i] - wide[first]) > 1e-9:
            if wide[first] > 1e-9:
                runs.append((first, i, float(ends[first]), float(ends[i])))
            first = i
    return sorted(runs, key=lambda run: run[0] - run[1])


def _moved(shape, dx, dy):
    kind = shape[0]
    if kind in ("line", "area"):
        return (kind, shape[1] + (dx, dy), *shape[2:])
    return (kind, shape[1] + dx, shape[2] + dy, *shape[3:])


def _exact(value):
    """A number for a command line, with every digit that it needs to mean the same number again."""
    return "%d" % value if isinstance(value, int) or float(value).is_integer() and abs(value) < 1e15 else repr(float(value))


def _quoted(path):
    return '"%s"' % path if re.search(r"[^\w.\-/\\:~]", path) and '"' not in path else path


def _safe(cell):
    """A name that begins like a formula must not become one in a spreadsheet."""
    return "'" + cell if isinstance(cell, str) and cell[:1] in ("=", "+", "-", "@", "\t") else cell


# --------------------------------------------------------------------------- #
# the message for the viewer
# --------------------------------------------------------------------------- #
SETTINGS = ("view", "features", "channel", "channels", "cumulative", "log", "active", "line", "line_width", "edge_share", "range", "hue", "box", "zoom")
#: What ``fullseye.show`` takes for this kind: ``zoom`` and ``area`` are words of ``show`` itself.
OPTIONS = (*SETTINGS[:-1], "names", "units", "planes")


def _source(value):
    """``(array, name, path)`` of a file or of numbers; the readers of the picture window do the work."""
    from fullseye_view_source import find_picture, read_picture
    if isinstance(value, (str, os.PathLike)):
        path = os.path.abspath(os.path.expanduser(os.fspath(value)))
        return read_picture(path)[0], os.path.basename(path), path
    found = value if isinstance(value, np.ndarray) else find_picture(value)
    if found is None:
        raise ValueError("chart: expected a file name, an array or a result with a picture, got %s" % type(value).__name__)
    return found, "", ""


def _packed(images, names=None, units=None, planes=None, note="", **options):
    from fullseye_view_source import as_picture, _wire
    several = isinstance(images, (list, tuple)) and not all(isinstance(v, (int, float)) for v in images)
    found = [_source(v) for v in (images if several else [images])]
    arrays = [as_picture(a)[0] for a, _n, _p in found]
    if names is None:
        names = [n or ("picture %d" % (i + 1) if len(found) > 1 else "") for i, (_a, n, _p) in enumerate(found)]
    names = [str(n)[:60] for n in ([names] if isinstance(names, str) else names)]
    options = {k: v for k, v in options.items() if v is not None}
    model = Model([a[:2, :2] for a in arrays], names)            # finds wrong names and options before anything is sent
    wrong = set(options) - set(SETTINGS)
    if wrong or len(names) != len(arrays) or len(arrays) > MAX_PICTURES:
        raise ValueError("chart: unknown setting %s; known: %s" % (", ".join(sorted(wrong)), ", ".join(SETTINGS)) if wrong else
                         "names: expected %d" % len(arrays))
    model.set(**{k: v for k, v in options.items() if k in ("channel", "channels", "cumulative", "log", "active", "view", "line_width", "edge_share")})
    del model
    options = {k: [_plain(v) for v in np.ravel(v)] if isinstance(v, (tuple, np.ndarray)) else list(v) if isinstance(v, list) else _plain(v) for k, v in options.items()}
    planes = {str(k): np.asarray(v) for k, v in (planes or {}).items()}
    meta = {"type": str(arrays[0].dtype), "note": note, "names": names, "paths": [p for _a, _n, p in found], "units": check_units(units), "options": options,
            "planes": list(planes), "bool": [a.dtype == bool for a in arrays]}
    if found[0][2]:
        meta["path"] = found[0][2]
    return {"kind": "chart", "label": "", "meta": meta, "arrays": [_wire(a) for a in arrays] + [_wire(as_image(v, k)) for k, v in planes.items()]}


@_kind_keywords(sort="data_kind")
def pack(value, kind=None, data_kind=None, labels=False, append=False, title="", **options):
    """The message for ``fullseye.show(value, kind="chart", view="hue")``: one picture, or a list of pictures to be laid over each other.
    *kind* may also be the name of the view: "histogram", "profile", "joint", "scatter"."""
    if kind in VIEWS:
        options.setdefault("view", kind)
    return _packed(value, **options)


def chart(images, names=None, *, units=None, planes=None, **options):
    """A chart with settings, ready for ``fullseye.show``: ``show(chart("a.png", view="hue"), window="chart")``.

    *images*: a file, an array, or up to eight of them; *names*: their names; *units*: ``{"value": "DN", "length": "µm", "per_pixel": 2.5}``;
    *planes*: ``{"height": array}``, further numbers per pixel as axes; the others are those of :data:`SETTINGS`."""
    from fullseye_view import Item
    return Item(_packed(images, names, units, planes, **options))


def from_item(item, model=None, keep=True, options=True):
    """A model for the message, or *model* with its new content."""
    meta, arrays = item["meta"], item["arrays"]
    extra = list(meta.get("planes") or ())
    count = len(arrays) - len(extra)
    if count < 1 or not all(len(a.shape) in (2, 3) and a.shape[2:] in ((), (3,), (4,)) for a in arrays):
        raise ValueError("a chart needs pictures with height and width, and 3 or 4 colours at most")
    images = [a.astype(bool) if flag else a for a, flag in zip(arrays[:count], meta.get("bool") or [False] * count)]
    planes = dict(zip(extra, arrays[count:]))
    names, paths = (meta.get("names") or None), (meta.get("paths") or None)
    if model is None:
        model = Model(images, names, paths, units=meta.get("units"), planes=planes)
    else:
        model.replace(images, names, paths, units=meta.get("units"), planes=planes, keep=keep)
    if options and meta.get("options"):
        model.set(**meta["options"])
    return model


# --------------------------------------------------------------------------- #
# command line: fullseye chart ...
# --------------------------------------------------------------------------- #
def cli(argv, prog="fullseye chart"):
    """``fullseye chart FILE`` opens the picture with a linked chart; ``threshold``, ``hue`` and ``box`` repeat a selection without a window."""
    import argparse
    import sys
    parser = argparse.ArgumentParser(prog=prog, description="Open a chart that is linked with its picture, or repeat a selection made in one.",
                                     epilog="Repeat a selection: %s threshold | hue | box IN OUT ... (each with --help)" % prog)
    word_ = argv[0] if argv else ""
    try:
        if word_ in ("threshold", "hue", "box"):
            parser = argparse.ArgumentParser(prog="%s %s" % (prog, word_), description="Write the selected pixels as a black and white picture.")
            parser.add_argument("input", metavar="IN")
            parser.add_argument("output", metavar="OUT")
            if word_ == "threshold":
                parser.add_argument("--low", type=float)
                parser.add_argument("--high", type=float)
                parser.add_argument("--channel", default="grey", choices=CHANNELS)
            elif word_ == "hue":
                parser.add_argument("--from", dest="start", type=float, required=True, metavar="DEGREES")
                parser.add_argument("--to", dest="stop", type=float, required=True, metavar="DEGREES")
                parser.add_argument("--min-chroma", type=float, default=10.0, metavar="PERCENT")
                parser.add_argument("--max-chroma", type=float, default=100.0, metavar="PERCENT")
            else:
                for axis in ("--x", "--y"):
                    parser.add_argument(axis, nargs=3, required=True, metavar=("FEATURE", "LOW", "HIGH"))
            args = parser.parse_args(argv[1:])
            image = _source(args.input)[0]
            mask = (threshold(image, args.low, args.high, args.channel) if word_ == "threshold" else
                    hue_range(image, args.start, args.stop, args.min_chroma, args.max_chroma) if word_ == "hue" else
                    feature_box(image, *args.x, *args.y))
            from PIL import Image
            Image.fromarray(mask.astype(np.uint8) * 255).save(args.output)
            print("%s: %d of %d pixels (%s) -> %s" % (word_, mask.sum(), mask.size, percent(mask.mean()), args.output))
            return 0
        parser.add_argument("files", nargs="+", metavar="FILE", help="one picture, or several for a comparison")
        parser.add_argument("--view", choices=(*VIEWS, *DRAWINGS), default="histogram")
        parser.add_argument("--line", nargs=4, type=float, metavar=("X0", "Y0", "X1", "Y1"))
        parser.add_argument("--width", type=int, metavar="PIXELS", help="profile: mean of so many parallel lines")
        parser.add_argument("--edges", type=float, metavar="SHARE", help="profile: edges from this share of the steepest one, 0 to 1")
        parser.add_argument("--channel", choices=CHANNELS)
        parser.add_argument("--channels", action="store_true", default=None, help="red, green and blue as curves of their own")
        parser.add_argument("--per-pixel", type=float, metavar="SIZE", help="size of a pixel, with --length-unit")
        parser.add_argument("--length-unit", metavar="UNIT", help="unit of the size of a pixel, such as mm")
        parser.add_argument("--value-unit", metavar="UNIT", help="unit of the values, such as DN")
        parser.add_argument("--log", action="store_true", default=None)
        parser.add_argument("--save", metavar="FILE", help="write PNG, SVG or CSV and open no window")
        args = parser.parse_args(argv)
        units = {k: v for k, v in (("value", args.value_unit), ("length", args.length_unit), ("per_pixel", args.per_pixel)) if v is not None}
        more = {"units": units, "line_width": args.width, "edge_share": args.edges, "channel": args.channel, "channels": args.channels}
        if args.save:
            found = [_source(f) for f in args.files]
            model = Model([f[0] for f in found], [f[1] for f in found], [f[2] for f in found], view=args.view, line=args.line, log=args.log, **more)
            print(model.sentence() + "\nsaved: " + model.save(args.save))
            return 0
        import fullseye_view
        item = chart(args.files if len(args.files) > 1 else args.files[0], view=args.view, line=args.line, log=args.log, **more)
        fullseye_view.show(args.files[0], window="main", place="left")
        answer = fullseye_view.show(item, window="chart", place="right", source="window:main")
        print(answer)
        return 0 if answer else 1
    except (OSError, ValueError, TypeError) as exc:
        print("%s: error: %s" % (prog, exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    import sys
    sys.exit(cli(sys.argv[1:] or ["--help"]))
