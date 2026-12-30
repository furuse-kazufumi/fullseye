# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A window for recorded waveforms: up to four lines over time, a trigger, cursors and measured values. NumPy, no Qt.

    fullseye.show(volts, kind="waveform", rate=1e6, unit="V")

Only arrays and files (``.npy``, ``.wav``) are read; no instrument, sound device or port is opened. The measured values, their bounds and the
sentences about them are those of :func:`analog_waveforms.waveform_edges`; nothing is measured here. The drawing is a ``Scene`` of
:mod:`fullseye_view_chart_draw`, so the window, PNG and SVG come from the same shapes.

記録した波形の窓。線は 4 本まで。入力は配列とファイルだけ。測定の値・範囲・知らせは waveform_edges の物をそのまま見せる。
"""
from __future__ import annotations

import math

import numpy as np

from fullseye_view_chart_draw import Scene, tick_texts, ticks
from fullseye_view_chart_model import Look
from fullseye_view_chart_words import decimal, grouped
from fullseye_view_waveform_words import word

OPTIONS = ("rate", "unit", "start", "names", "trigger", "level")
FILES = (".npy", ".wav")
MOST = 4                                                         # lines in one window
BLOCK = 16                                                       # samples behind one pair (lowest, highest) of the small copy
CORNERS = 2000                                                   # up to so many samples are joined by lines, more are drawn by pixel columns
SWEEPS = 8                                                       # passes that are laid over each other
REARM = 0.05                                                     # share of the span that the signal must go back before the next trigger
READABLE = 4.5                                                   # contrast of the faintest line with the ground (WCAG 2: text)
TRIGGERS = (None, "rising", "falling")
QUANTITIES = (("period", "s"), ("frequency", "Hz"), ("width", "s"), ("rise_time", "s"), ("fall_time", "s"), ("low", ""), ("high", ""))
HELP = ("channel 2 | view 0.001 0.002 (seconds) | all | trigger rising [HEIGHT] | trigger falling [HEIGHT] | trigger off | "
        "cursors 0.001 0.002 | cursors off | levels 0 5 | levels off")


# --------------------------------------------------------------------------- #
# the message
# --------------------------------------------------------------------------- #
def _positive(value, name):
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = math.nan
    if isinstance(value, bool) or not (math.isfinite(number) and number > 0):
        raise ValueError("%s is the number of samples per second, for example rate=1e6, not %r" % (name, value))
    return number


def _line(value, name):
    """One line as a 1-D array of real numbers in its own type."""
    y = np.ma.filled(np.ma.asarray(value, float), np.nan) if np.ma.isMaskedArray(value) else np.asarray(value)
    if y.dtype == bool:
        y = y.astype(np.uint8)
    if y.dtype.kind not in "iuf":
        raise ValueError("waveform: %s holds %s, not real numbers" % (name, y.dtype))
    if y.ndim != 1 or y.size < 2:
        raise ValueError("waveform: %s needs at least 2 samples in one row, its shape is %s" % (name, y.shape))
    if y.dtype.kind == "f" and y.dtype.itemsize not in (4, 8):
        y = y.astype(np.float64)
    return np.ascontiguousarray(y)


def _texts(value, count, what):
    parts = [value] * count if value is None or isinstance(value, str) else list(value)
    if len(parts) != count:
        raise ValueError("waveform: %s has %d entries for %d lines" % (what, len(parts), count))
    return [None if p is None else str(p) for p in parts]


def _read(path):
    from fullseye_view_kinds import _name_to_read
    if not path.lower().endswith(FILES):
        raise ValueError("waveform reads %s, not %r" % (" and ".join(FILES), path))
    path = _name_to_read(path, FILES)
    if path.lower().endswith(".npy"):
        return np.load(path, allow_pickle=False)
    from dsp import read_wav_channels
    return read_wav_channels(path)


def pack(value, kind=None, data_kind=None, labels=False, append=False, title="", rate=None, unit=None, start=None, names=None, trigger=None, level=None):
    """The message for the window: a row of numbers, up to four of them (list, dictionary with names, 2-D array), a ``.npy`` or ``.wav`` file.

    rate: samples per second. A WAV file and the table of ``read_wav_channels`` have their own.
    unit: unit of the levels, one for all or one for each line. Without it no unit is written.
    start: time of the first sample in seconds. trigger: "rising" or "falling", with *level* as its height (else the middle)."""
    if kind != "waveform":
        return None
    label = value if isinstance(value, str) else ""
    if isinstance(value, str):
        value = _read(value)
    if isinstance(value, dict) and value.get("kind") == "wav_channels":
        from dsp import _wav_channel
        found = [_wav_channel(value, i + 1) for i in range(value["channel_count"])]
        if rate is not None and float(rate) != found[0][1]:
            raise ValueError("waveform: the recording has %g samples per second; leave rate out" % found[0][1])
        rate, start, unit = found[0][1], found[0][2] if start is None else start, "FS" if unit is None else unit
        value = [y for y, _r, _o in found]
    if isinstance(value, dict):
        names, value = names if names is not None else [str(k) for k in value], list(value.values())
    elif isinstance(value, (list, tuple)) and len(value) and np.ndim(value[0]) == 1:
        value = list(value)
    else:
        whole = value if np.ma.isMaskedArray(value) else np.asarray(value)
        if whole.ndim == 2:                                      # the short side counts the lines: (lines, samples) or (samples, lines)
            value = list(whole if whole.shape[0] <= whole.shape[1] else whole.T)
        else:
            value = [whole]
    if not 1 <= len(value) <= MOST:
        raise ValueError("waveform shows 1 to %d lines in a window, not %d" % (MOST, len(value)))
    if rate is None:
        raise ValueError("waveform needs the number of samples per second, for example rate=1e6")
    rate = _positive(rate, "rate")
    names = [n or "CH%d" % (i + 1) for i, n in enumerate(_texts(names, len(value), "names"))]
    if len(set(names)) < len(names):
        raise ValueError("waveform: every line needs its own name")
    arrays = [_line(y, n) for y, n in zip(value, names, strict=True)]
    if not math.isfinite(start := float(start or 0.0)):
        raise ValueError("waveform: start is a time in seconds")
    if trigger not in TRIGGERS:
        raise ValueError('trigger is "rising" or "falling", not %r' % (trigger,))
    if level is not None and (trigger is None or not math.isfinite(float(level))):
        raise ValueError('level is the height of the trigger: say trigger="rising" or "falling" with it')
    return {"kind": "waveform", "label": label, "arrays": arrays, "meta": {
        "rate": rate, "start": start, "names": names, "units": [u or "" for u in _texts(unit, len(value), "unit")], "trigger": trigger,
        "level": None if level is None else float(level)}}


# --------------------------------------------------------------------------- #
# numbers as text
# --------------------------------------------------------------------------- #
_PREFIXES = ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"))


def _prefix(size, unit):
    """Factor and unit for a value of this *size*; only seconds and hertz get a prefix, other units are written as they were given."""
    if unit not in ("s", "Hz") or not size:
        return 1.0, unit
    return next(((f, p + unit) for f, p in _PREFIXES if size >= f * (1 - 1e-12) and not (unit == "s" and f > 1)), (1e-12, "p" + unit))


def quantity_text(found, unit, lang="en"):
    """``(value, range)`` of a measured quantity with its bounds. The range is "± half" when both sides are the same as written, else "lower – upper"."""
    value, lower, upper = found["value"], found["lower"], found["upper"]
    factor, name = _prefix(max(abs(value), 0.0), unit)
    value, lower, upper = value / factor, lower / factor, upper / factor
    down, up = value - lower, upper - value
    wide = max(down, up)
    tail = " " + name if name else ""
    if not (math.isfinite(wide) and wide > 0):
        return decimal("%.6g" % value, lang) + tail, ""
    digits = max(0, min(9, 1 - math.floor(math.log10(wide * (1 + 1e-9)))))

    def text(number):
        out = "%.*f" % (digits, number)
        return decimal(out[1:] if out.startswith("-") and not float(out) else out, lang)
    if text(down) == text(up):
        return text(value) + tail, "± " + text(wide)
    return text(value) + tail, "%s – %s" % (text(lower), text(upper))


def _place(value, span, unit, lang):
    """A place on an axis: as many digits as one pixel of the visible *span* needs."""
    factor, name = _prefix(max(abs(value), span / 1000), unit)
    digits = max(0, min(9, 3 - math.floor(math.log10(span / factor)))) if span > 0 else 3
    return decimal("%.*f" % (digits, value / factor + 0.0), lang) + (" " + name if name else "")


# --------------------------------------------------------------------------- #
# lines
# --------------------------------------------------------------------------- #
class Trace:
    """One line and, for long ones, the lowest and the highest of every 16 samples."""

    def __init__(self, y):
        self.given = y
        if y.dtype.kind == "f" and not np.isfinite(y).all():
            y = np.where(np.isfinite(y), y, np.nan)
        self.y, self.small = y, None
        if y.size > 256 * BLOCK:
            whole = y.size // BLOCK * BLOCK
            blocks = y[:whole].reshape(-1, BLOCK)
            low, high = np.fmin.reduce(blocks, axis=1), np.fmax.reduce(blocks, axis=1)
            if whole < y.size:
                low, high = np.append(low, np.fmin.reduce(y[whole:])), np.append(high, np.fmax.reduce(y[whole:]))
            self.small = low, high
        low, high = self.small or (y, y)
        self.low, self.high = float(np.fmin.reduce(low)), float(np.fmax.reduce(high))
        if not math.isfinite(self.low):
            self.low, self.high = 0.0, 1.0

    def samples(self, first, last):
        """``(index, value)`` of every sample from *first* to *last* and of the one beside each end."""
        a, b = max(0, math.floor(first)), min(self.y.size, math.ceil(last) + 1)
        return np.arange(a, max(a, b), dtype=np.float64), self.y[a:max(a, b)].astype(np.float64)

    def columns(self, first, step, wide):
        """``(lowest, highest)`` of the joined samples in each of *wide* pixel columns of *step* samples, the first beginning at *first*.

        A peak of one sample stays; the line between two samples counts, too. NaN: nothing there."""
        size = self.y.size
        borders = first + step * np.arange(wide + 1)
        i = np.clip(np.floor(borders), 0, size - 2).astype(np.int64)
        there = (borders >= 0) & (borders <= size - 1)
        part = np.where(there, borders - i, np.nan)
        at = self.y[i] * (1 - part) + self.y[i + 1] * part       # the height of the line at the borders
        low = high = self.y
        inside = np.clip(np.ceil(borders), 0, size).astype(np.int64)
        if self.small is not None and step >= 4 * BLOCK:         # a border moves by at most a quarter of a pixel
            low, high = self.small
            inside = np.where(inside >= size, low.size, inside // BLOCK)
        some, stop = inside[1:] > inside[:-1], max(1, int(inside[-1]))
        starts = np.minimum(inside[:-1], stop - 1)
        lows = np.where(some, np.fmin.reduceat(low[:stop], starts), np.nan)
        highs = np.where(some, np.fmax.reduceat(high[:stop], starts), np.nan)
        return np.fmin(lows, np.fmin(at[:-1], at[1:])), np.fmax(highs, np.fmax(at[:-1], at[1:]))

    def crossings(self, level, falling=False):
        """Places (in samples, between two of them) where the line passes *level*; after each it must first go back by 5 % of its span."""
        y, back = self.y, REARM * (self.high - self.low)
        over, under = (y <= level, y > level + back) if falling else (y >= level, y < level - back)
        turns = np.flatnonzero(over | under)
        if not turns.size:
            return np.empty(0)
        state = over[turns]
        at = turns[1:][state[1:] & ~state[:-1]]
        before, after = y[at - 1].astype(np.float64), y[at].astype(np.float64)
        with np.errstate(invalid="ignore", divide="ignore"):
            part = (level - before) / (after - before)
        return at - 1 + np.where((part >= 0) & (part <= 1), part, 1.0)


def cut(x, y, box, low, high):
    """The line inside of the box, in pieces: exact where it leaves the range, open where a value is missing. y: values, x: pixels."""
    left, top, wide, tall = box
    keep = np.ones(x.size, bool)
    if x.size > 1 and (x[0] < left or x[-1] > left + wide):      # samples just outside: their line is cut at the edge
        ends = np.array([left, left + wide], float)
        at = np.interp(ends, x, y, left=np.nan, right=np.nan)
        keep = (x > left) & (x < left + wide)
        extra = ~np.isnan(at)
        x, y = x[keep], y[keep]
        if extra[0]:
            x, y = np.r_[left, x], np.r_[at[0], y]
        if extra[1]:
            x, y = np.r_[x, left + wide], np.r_[y, at[1]]
    if x.size < 2:
        return []
    if np.fmin.reduce(y) < low or np.fmax.reduce(y) > high:
        xs, ys = [x], [y]
        order = [np.arange(x.size, dtype=float)]
        for border in (low, high):
            i = np.flatnonzero((y[:-1] < border) != (y[1:] < border))
            i = i[~(np.isnan(y[i]) | np.isnan(y[i + 1]))]
            part = (border - y[i]) / (y[i + 1] - y[i])
            order.append(i + np.clip(part, 1e-9, 1 - 1e-9))
            xs.append(x[i] + part * (x[i + 1] - x[i]))
            ys.append(np.full(i.size, border))
        sort = np.argsort(np.concatenate(order), kind="stable")
        x, y = np.concatenate(xs)[sort], np.concatenate(ys)[sort]
        y = np.where((y < low) | (y > high), np.nan, y)
    points = np.column_stack((x, top + tall - (y - low) / (high - low) * tall))
    gaps = np.flatnonzero(np.isnan(y))
    return [p for p in (points,) if len(p) > 1] if not gaps.size else [
        p for p in (q[~np.isnan(q[:, 1])] for q in np.split(points, gaps)) if len(p) > 1]


def bands(lows, highs, box, low, high, thick):
    """``(column, upper, lower)`` in pixels for several passes (rows) at once. What touches in a column becomes one piece, never thinner than *thick*."""
    _l, top, _w, tall = box
    seen = (highs >= low) & (lows <= high)                       # a comparison with NaN is False
    upper, lower = (np.where(seen, top + tall - (np.clip(v, low, high) - low) / (high - low) * tall, np.inf) for v in (highs, lows))
    room = np.where(seen, np.maximum(0, thick - (np.where(seen, lower, 0) - np.where(seen, upper, 0))) / 2, 0)
    upper, lower = upper - room, lower + room
    if len(upper) > 1:
        order = np.argsort(upper, axis=0)
        upper, lower = np.take_along_axis(upper, order, 0), np.take_along_axis(lower, order, 0)
        lower = np.maximum.accumulate(np.where(np.isfinite(lower), lower, -np.inf), axis=0)
        first = np.isfinite(upper)
        first[1:] &= upper[1:] > lower[:-1]                      # a gap above it: a new piece begins
        last = np.ones_like(first)
        last[:-1] = first[1:] | ~np.isfinite(upper[1:])
        last &= np.isfinite(upper)
        column, k = np.nonzero(first.T)
        column_end, k_end = np.nonzero(last.T)
        upper, lower = upper[k, column], lower[k_end, column_end]
    else:
        column = np.flatnonzero(seen[0])
        upper, lower = upper[0, column], lower[0, column]
    return column, np.maximum(top, upper), np.minimum(top + tall, lower)


def _rgb(colour):
    return np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)], float)


def contrast(a, b):
    """Contrast of two colours (WCAG 2): 1 to 21."""
    def light(c):
        c = _rgb(c) / 255
        return float(np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) @ (0.2126, 0.7152, 0.0722))
    a, b = sorted((light(a), light(b)))
    return (b + 0.05) / (a + 0.05)


def pale(colour, ground):
    """The colour of the earlier passes: weaker than *colour*, but easy to see on *ground*."""
    for part in np.arange(0.5, 1.0, 0.05):
        mixed = "#%02x%02x%02x" % tuple(int(round(v)) for v in _rgb(colour) * part + _rgb(ground) * (1 - part))
        if contrast(mixed, ground) >= READABLE:
            return mixed
    return colour


def measure(y, rate, start=0.0, lang="en"):
    """What :func:`analog_waveforms.waveform_edges` says about the whole line: its result, or ``{"refused": sentence}``."""
    import fsi18n
    from analog_waveforms import waveform_edges
    before = fsi18n._lang
    fsi18n.set_language(lang)                                    # the sentences come in the language of the window
    try:
        return waveform_edges(np.column_stack((start + np.arange(y.size) / rate, y)))
    except (ValueError, MemoryError) as exc:
        return {"refused": str(exc) or type(exc).__name__}
    finally:
        fsi18n.set_language(before)


def levels_in_order(found):
    """``[(from, to, level), ...]``: the levels between the edges of the result, in the order of time. Taken from it as they are."""
    edges = found.get("edges") or []
    if not edges:
        return [(-math.inf, math.inf, level) for level in found.get("levels") or []]
    times = [e["time"] for e in edges]
    shown = [edges[0]["from_level"], *(e["to_level"] for e in edges)]
    return [(a, b, level) for a, b, level in zip([-math.inf, *times], [*times, math.inf], shown, strict=True) if level is not None]


# --------------------------------------------------------------------------- #
# the window
# --------------------------------------------------------------------------- #
class Scope:
    """What the window shows and what a hand can do in it. Times are seconds; with a trigger they count from it."""

    def __init__(self, item):
        meta = item["meta"]
        self.item, self.rate, self.start = item, meta["rate"], meta["start"]
        self.names, self.units = meta["names"], meta["units"]
        self.traces = [Trace(y) for y in item["arrays"]]
        self.end = self.start + (max(t.y.size for t in self.traces) - 1) / self.rate
        self.chosen, self.found, self.measuring = 0, {}, False
        self.heights = [self._height(t) for t in self.traces]
        self.trigger, self.source, self.level = None, 0, None
        self.times, self.levels, self.grip, self.boxes, self._events = None, None, None, [], (None, None)
        self.span = self.start, self.end
        if meta["trigger"]:
            self.set_trigger(meta["trigger"], meta["level"])

    def _height(self, trace):
        room = 0.1 * (trace.high - trace.low) or max(1.0, abs(trace.high)) * 0.5
        return trace.low - room, trace.high + room * (1 if len(self.traces) == 1 else 3)      # with several lines their names stand above them

    # -- the visible part ----------------------------------------------------------- #
    def full(self):
        whole = self.end - self.start
        return (-whole, whole) if self.trigger else (self.start, self.end)

    def show_span(self, a, b):
        """Show the times *a* to *b*, inside of the record and not finer than four samples."""
        low, high = self.full()
        most = self.end - self.start
        wide = min(most, max(b - a, min(most, 4 / self.rate)))
        a = min(max((a + b - wide) / 2, low), high - wide)
        self.span = a, a + wide

    def zoom(self, factor, at=None):
        a, b = self.span
        at = (a + b) / 2 if at is None else at
        self.show_span(at - (at - a) / factor, at + (b - at) / factor)

    def zoom_height(self, factor, channel, at=None):
        low, high = self.heights[channel]
        at = (low + high) / 2 if at is None else at
        low, high = at - (at - low) / factor, at + (high - at) / factor
        limit = self._height(self.traces[channel])
        if 1e-9 * (limit[1] - limit[0]) < high - low < 100 * (limit[1] - limit[0]):
            self.heights[channel] = low, high

    def fit(self):
        self.heights = [self._height(t) for t in self.traces]
        whole = self.end - self.start
        self.span = (-0.1 * whole, 0.9 * whole) if self.trigger else (self.start, self.end)

    # -- trigger -------------------------------------------------------------------- #
    def set_trigger(self, mode, level=None):
        """*mode*: "rising", "falling" or None. The chosen line is the source; *level* None: as before, else the middle of its span."""
        if mode not in TRIGGERS:
            raise ValueError("trigger takes rising, falling or off, not %r" % (mode,))
        a, b = self.span
        last = self._last()
        if mode is None:
            if self.trigger:
                self.trigger = None
                self.show_span(a + last, b + last)
                self.times = None
            return
        if self.trigger is None:
            self.source, self.level, self.times = self.chosen, None, None
            self.trigger = mode
            events = self.events()
            steps = np.diff(events)
            wide = min(b - a, 1.5 * float(np.median(steps)) if steps.size else b - a)     # at first about one repeat
            self.show_span(-0.1 * wide, 0.9 * wide)
        self.trigger = mode
        if level is not None:
            self.level = float(level)

    def height(self):
        trace = self.traces[self.source]
        return (trace.low + trace.high) / 2 if self.level is None else self.level

    def events(self):
        """The times at which the source passes the height of the trigger."""
        if not self.trigger:
            return np.empty(0)
        key = self.source, self.trigger, self.height()
        if self._events[0] != key:
            self._events = key, self.start + self.traces[self.source].crossings(self.height(), self.trigger == "falling") / self.rate
        return self._events[1]

    def sweeps(self):
        """The passes that are drawn, the brightest last: at most 8, the latest ones that fill the visible time (else those that touch it)."""
        if not self.trigger:
            return [0.0]
        events, (a, b) = self.events(), self.span
        within = events[(events + a >= self.start) & (events + b <= self.end)]
        if not within.size:
            within = events[(events + b > self.start) & (events + a < self.end)]
        return within[-SWEEPS:].tolist()

    def _last(self):
        passes = self.sweeps() if self.trigger else []
        return passes[-1] if passes else 0.0

    # -- cursors -------------------------------------------------------------------- #
    def set_times(self, a=None, b=None):
        low, high = self.span
        self.times = [low + 0.3 * (high - low) if a is None else float(a), low + 0.7 * (high - low) if b is None else float(b)]

    def set_levels(self, a=None, b=None):
        low, high = self.heights[self.chosen]
        self.levels = [low + 0.25 * (high - low) if a is None else float(a), low + 0.75 * (high - low) if b is None else float(b)]

    # -- hand ----------------------------------------------------------------------- #
    def channel_at(self, x, y):
        return next((i for i, (a, b, w, h) in enumerate(self.boxes) if a <= x <= a + w and b <= y <= b + h), None)

    def time_at(self, x):
        left, _t, wide, _h = self.boxes[0]
        return self.span[0] + (x - left) / wide * (self.span[1] - self.span[0])

    def value_at(self, y, channel):
        _l, top, _w, tall = self.boxes[channel]
        low, high = self.heights[channel]
        return low + (top + tall - y) / tall * (high - low)

    def _y(self, value, channel):
        _l, top, _w, tall = self.boxes[channel]
        low, high = self.heights[channel]
        return top + tall - (value - low) / (high - low) * tall

    def grip_at(self, x, y, near=6.0):
        """What the hand would take at this place: ("trigger",), ("time", 0 or 1), ("level", 0 or 1), ("view", line) or None."""
        channel = self.channel_at(x, y)
        left, _t, wide, _h = self.boxes[0] if self.boxes else (0, 0, 1, 1)
        if self.trigger and self.boxes and abs(x - left) <= 2 * near and abs(y - self._y(self.height(), self.source)) <= 1.5 * near:
            return ("trigger",)
        if channel is None:
            return None
        if self.times:
            places = [abs(left + (t - self.span[0]) / (self.span[1] - self.span[0]) * wide - x) for t in self.times]
            if min(places) <= near:
                return "time", int(np.argmin(places))
        if self.levels and channel == self.chosen:
            places = [abs(self._y(v, channel) - y) for v in self.levels]
            if min(places) <= near:
                return "level", int(np.argmin(places))
        return "view", channel

    def press(self, x, y):
        found = self.grip_at(x, y)
        self.grip = None if found is None else (*found, x, y, self.span, None if found[0] != "view" else self.heights[found[1]], [False])
        return self.grip is not None

    def drag(self, x, y):
        """Returns whether the lines themselves changed (else only cursors)."""
        if self.grip is None:
            return False
        what = self.grip[0]
        *_r, x0, y0, (a, b), heights, moved = self.grip
        if abs(x - x0) + abs(y - y0) > 3:
            moved[0] = True
        if not moved[0]:
            return False
        if what == "time":
            self.times[self.grip[1]] = min(max(self.time_at(x), self.span[0]), self.span[1])
        elif what == "level":
            self.levels[self.grip[1]] = min(max(self.value_at(y, self.chosen), self.heights[self.chosen][0]), self.heights[self.chosen][1])
        elif what == "trigger":
            low, high = self.heights[self.source]
            self.level = min(max(self.value_at(y, self.source), low), high)
            return True
        else:
            channel = self.grip[1]
            _l, _t, wide, tall = self.boxes[channel]
            shift = (x - x0) / wide * (b - a)
            self.show_span(a - shift, b - shift)
            up = (y - y0) / tall * (heights[1] - heights[0])
            usual = self._height(self.traces[channel])
            if heights != usual:                                 # the whole height is seen: nothing to move
                self.heights[channel] = heights[0] + up, heights[1] + up
            return True
        return False

    def release(self):
        """A click without a move chooses the line; returns whether the choice changed."""
        grip, self.grip = self.grip, None
        if grip is None or grip[0] != "view" or grip[-1][0]:
            return False
        return self.choose(grip[1])

    def choose(self, channel):
        if not 0 <= channel < len(self.traces):
            raise ValueError("there are %d lines, not %d" % (len(self.traces), channel + 1))
        if channel == self.chosen:
            return False
        self.chosen, self.levels = channel, None                 # their heights belong to the other line
        return True

    # -- drawing -------------------------------------------------------------------- #
    def layout(self, width, height, em):
        left, right, top, foot = 5.2 * em, 21.5 * em, 2.6 * em, 5.2 * em
        if width < left + right + 14 * em:                       # a narrow window: the lines come first
            right = 1.5 * em
        count, gap = len(self.traces), 0.8 * em
        tall = max(10.0, (height - top - foot - gap * (count - 1)) / count)
        left, wide = round(left), max(1, round(width - left - right))             # one column is one pixel
        self.boxes = [(left, top + i * (tall + gap), wide, tall) for i in range(count)]
        return width - right + 2.6 * em if right > 2 * em else None

    def draw(self, width, height, look, panel=True, fine=1.0):
        """Everything except the cursors: axes, lines, foot and the values of the chosen line. *fine*: pixels of the device in one of the drawing."""
        s, em = Scene(width, height, look.ground), look.em
        side = self.layout(width, height, em)
        small, muted = 0.92 * em, look.muted
        a, b = self.span
        left, _t, wide, _h = self.boxes[0]
        count = max(1, round(wide * fine))                       # columns of pixels
        factor, unit = _prefix(max(abs(a), abs(b)), "s")
        at = ticks(a / factor, b / factor, max(2, int(wide / (7 * em))))
        passes = self.sweeps()
        across = (b - a) * self.rate                             # samples from the left to the right edge
        dense = across * len(passes) * len(self.traces) > CORNERS
        for i, (trace, box) in enumerate(zip(self.traces, self.boxes, strict=True)):
            _l, top, _w, tall = box
            low, high = self.heights[i]
            for t in at:
                x = left + (t * factor - a) / (b - a) * wide
                s.line([(x, top), (x, top + tall)], look.line, 1)
            values = ticks(low, high, max(2, int(tall / (3 * em))))
            for v, text in zip(values, tick_texts(values, decimal=decimal(".", look.lang)), strict=True):
                y = self._y(v, i)
                s.line([(left, y), (left + wide, y)], look.line, 1)
                if not (self.units[i] and y < top + 1.3 * em):   # the unit stands at the upper end, like that of the time at the right
                    s.text(left - 0.6 * em, y, text, muted, small, "right")
            if self.units[i]:
                s.text(left - 0.6 * em, top + 0.2 * em, look.fit(self.units[i], left - em, small), muted, small, "right")
            faint = pale(look.curves[i], look.ground)
            starts = [(a + zero - self.start) * self.rate for zero in passes]
            groups = ((starts[:-1], faint, 1.0), (starts[-1:], look.curves[i], 1.3))      # the latest pass lies on top
            for firsts, ink, thick in groups:
                if firsts and dense:
                    pairs = [trace.columns(first, across / count, count) for first in firsts]
                    column, upper, lower = bands(np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs]), box, low, high, thick)
                    pitch = wide / count                 # a peak in one column is as wide as a line, also on a fine screen
                    s.columns(left + (column + 0.5) * pitch - max(1.0, pitch) / 2, max(1.0, pitch), upper, lower, ink)
                for first in () if dense else firsts:
                    index, y = trace.samples(first, first + across)
                    for piece in cut(left + (index - first) / across * wide, y, box, low, high):
                        s.line(piece, ink, thick)
            if len(self.traces) > 1:
                s.text(left + 0.8 * em, top + 0.9 * em, look.fit(self.names[i], wide / 3, em), look.curves[i], em, bold=True)
        foot = self.boxes[-1][1] + self.boxes[-1][3]
        for t, text in zip(at, tick_texts(at, decimal=decimal(".", look.lang)), strict=True):
            s.text(left + (t * factor - a) / (b - a) * wide, foot + 1.1 * em, text, muted, small, "center")
        s.text(left + wide, foot + 2.6 * em, unit, muted, small, "right")
        s.text(left, foot + 3.6 * em, look.fit(self.foot(look.lang), wide - 3 * em, small), muted, small)
        if self.trigger:
            y, x = self._y(self.height(), self.source), left + -a / (b - a) * wide
            top, tall = self.boxes[self.source][1], self.boxes[self.source][3]
            if top <= y <= top + tall:
                s.area([(left, y - 0.5 * em), (left, y + 0.5 * em), (left + 0.8 * em, y)], look.curves[self.source])
            if left <= x <= left + wide:
                s.line([(x, self.boxes[0][1]), (x, foot)], muted, 1, 1.0, (2, 3))
        if panel and side is not None:
            self._panel(s, side, width - 0.8 * em, height, look)
        return s

    def foot(self, lang):
        """One line: the trigger, how many passes are laid over each other, how many samples there are."""
        parts = []
        if self.trigger:
            low, high = self.heights[self.source]
            parts.append("%s  %s %s %s" % (word("trigger", lang), self.names[self.source], "↑" if self.trigger == "rising" else "↓",
                                           _place(self.height(), high - low, self.units[self.source], lang)))
            parts.append(word("%s of %s laid over", lang, len(self.sweeps()), grouped(self.events().size, lang)) if self.events().size else word("none found", lang))
        factor, unit = _prefix(self.rate, "Hz")
        parts.append(word("%s samples", lang, grouped(max(t.y.size for t in self.traces), lang)))
        parts.append(decimal("%.6g" % (self.rate / factor), lang) + " " + unit)
        return "   ·   ".join(parts)

    def rows(self, lang="en", room=None):
        """What the panel says about the chosen line: ``[(name, value, range), ...]`` and the sentence of the operator or ''."""
        found, unit = self.found.get(self.chosen), self.units[self.chosen]
        if found is None:
            return [], word("measuring", lang) if self.measuring else ""
        if "refused" in found:
            return [], found["refused"]
        many = len(found["levels"]) > 2
        rows = [(word(key, lang), *quantity_text(found[key], own or unit, lang)) for key, own in QUANTITIES
                if found.get(key) is not None and not (many and key in ("low", "high"))]
        if many:
            zero = self._last()
            a, b = self.span[0] + zero, self.span[1] + zero
            seen = [(i, level) for i, (start, stop, level) in enumerate(levels_in_order(found)) if stop > a and start < b]
            free = len(seen) if room is None or len(seen) + len(rows) <= room else max(0, room - len(rows) - 1)
            rows += [(word("level %s", lang, i + 1), *quantity_text(level, unit, lang)) for i, level in seen[:free]]
            if len(seen) > free:
                rows.append((word("%s more levels", lang, len(seen) - free), "", ""))
        return rows, "" if found["within_contract"] else found["notice"]

    def _panel(self, s, x, right, height, look):
        em, y = look.em, 3.4 * look.em
        s.dot(x + 0.35 * em, y, 0.32 * em, look.curves[self.chosen])
        s.text(x + 1.4 * em, y, look.fit(self.names[self.chosen], right - x - 1.5 * em, 1.1 * em), look.text, 1.1 * em, bold=True)
        y += 2.4 * em
        note = self.rows(look.lang, 0)[1]
        lines = _wrapped(note, right - x, em, look.measure)
        most = 12
        lines = lines if len(lines) <= most else [*lines[:most - 1], lines[most - 1] + "…"]
        rows = self.rows(look.lang, int((height - y - (len(lines) + 9) * 1.7 * em) / (2 * em)))[0]
        middle = x + 13.2 * em                                   # values end here, their ranges begin behind
        for name, value, wide in rows:
            both = look.measure(wide, 0.88 * em) > right - middle - 0.5 * em
            s.text(x, y, look.fit(name, middle - x - look.measure(value, em) - 0.6 * em, em), look.muted, em)
            s.text(middle, y, value, look.text, em, "right")
            if both:                                             # "lower – upper" is wider: it gets its own line
                y += 1.5 * em
                s.text(middle, y, wide, look.muted, 0.88 * em, "right")
            else:
                s.text(middle + 0.6 * em, y, wide, look.muted, 0.88 * em)
            y += 2 * em
        if lines:
            y += 0.3 * em
            waiting = self.chosen not in self.found
            for text in lines:
                s.text(x, y, text, look.muted if waiting else look.curves[1], em)
                y += 1.6 * em
        self.panel_end = x, y + 0.6 * em, middle, right

    def draw_over(self, width, height, look, panel=True):
        """The cursors and their values; drawn above the rest, so that moving them does not touch the lines."""
        s, em = Scene(width, height), look.em
        ink, small = look.text, 0.92 * em
        a, b = self.span
        left, top, wide, _h = self.boxes[0]
        foot = self.boxes[-1][1] + self.boxes[-1][3]
        for name, t in zip("AB", self.times or ()):
            if a <= t <= b:
                x = left + (t - a) / (b - a) * wide
                s.line([(x, top), (x, foot)], ink, 1, 0.85, (5, 4))
                s.text(x, top - 0.9 * em, name, ink, small, "center", True)
        low, high = self.heights[self.chosen]
        for name, v in zip("12", self.levels or ()):
            if low <= v <= high:
                y = self._y(v, self.chosen)
                s.line([(left, y), (left + wide, y)], ink, 1, 0.7, (2, 3))
                s.text(left + wide + 0.6 * em, y, name, ink, small, "left", True)
        if panel and width - left - wide > 5 * em and (self.times or self.levels):
            x, y, middle, right = self.panel_end
            s.line([(x, y - 0.8 * em), (right, y - 0.8 * em)], look.line, 1)
            y += 0.6 * em
            for name, value in self.cursor_rows(look.lang):
                s.text(x, y, name, look.muted, em)
                s.text(middle, y, value, look.text, em, "right")
                y += 1.8 * em
        return s

    def cursor_rows(self, lang="en"):
        """``[("A", place), ("B", place), ("B − A", difference), ...]``."""
        rows = []
        low, high = self.heights[self.chosen]
        for pair, names, span, unit in ((self.times, "AB", self.span[1] - self.span[0], "s"), (self.levels, "12", high - low, self.units[self.chosen])):
            if pair:
                rows += [(names[0], _place(pair[0], span, unit, lang)), (names[1], _place(pair[1], span, unit, lang)),
                         ("%s − %s" % (names[1], names[0]), _place(pair[1] - pair[0], span, unit, lang))]
        return rows

    def scene(self, width, height, look, fine=1.0):
        """The whole picture, for PNG, SVG and the clipboard."""
        s = self.draw(width, height, look, fine=fine)
        s.extend(self.draw_over(width, height, look))
        return s

    # -- values and words ----------------------------------------------------------- #
    def table(self):
        """``[(name, value, lower, upper, unit), ...]`` of the chosen line in full, not rounded, and of the cursors."""
        found, unit, rows = self.found.get(self.chosen) or {}, self.units[self.chosen], []
        for key, own in QUANTITIES:
            q = found.get(key)
            if q is not None:
                rows.append((key, q["value"], q["lower"], q["upper"], own or unit))
        if len(found.get("levels") or ()) > 2:
            rows = [r for r in rows if r[0] not in ("low", "high")]
            rows += [("level %d" % (i + 1), q["value"], q["lower"], q["upper"], unit) for i, (_a, _b, q) in enumerate(levels_in_order(found))]
        for pair, names, own in ((self.times, "AB", "s"), (self.levels, "12", unit)):
            if pair:
                rows += [("cursor " + names[0], pair[0], "", "", own), ("cursor " + names[1], pair[1], "", "", own),
                         ("%s - %s" % (names[1], names[0]), pair[1] - pair[0], "", "", own)]
        return rows

    def text(self):
        """The table with tabs, for a spreadsheet; the sentence of the operator stands in the last line."""
        found = self.found.get(self.chosen) or {}
        note = found.get("refused") or ("" if found.get("within_contract", True) else found["notice"])
        lines = ["%s\tvalue\tlower\tupper\tunit" % self.names[self.chosen], *("\t".join(v if isinstance(v, str) else repr(float(v)) for v in row) for row in self.table())]
        return "\n".join(lines + [note] * bool(note)) + "\n"

    def do(self, text):
        """A line of words does what the hand can do."""
        words = str(text).replace(",", " ").split()
        name, rest = (words[0].lower(), words[1:]) if words else ("help", [])

        def numbers(count):
            try:
                found = [float(w) for w in rest]
            except ValueError:
                found = []
            if len(found) != count or not all(map(math.isfinite, found)):
                raise ValueError("%s takes %d number%s; the words are: %s" % (name, count, "s" * (count > 1), HELP))
            return found
        if name == "help":
            return HELP
        if name == "channel":
            self.choose(int(numbers(1)[0]) - 1)
        elif name == "view":
            a, b = numbers(2)
            if a >= b:
                raise ValueError("view takes the first and the last time in seconds")
            self.show_span(a, b)
        elif name == "all" and not rest:
            self.fit()
        elif name == "trigger" and rest and rest[0].lower() in ("rising", "falling", "off"):
            mode = rest.pop(0).lower()
            self.set_trigger(None if mode == "off" else mode, numbers(1)[0] if rest else None)
        elif name in ("cursors", "levels"):
            pair = [None, None] if not rest else None if rest == ["off"] else numbers(2)
            if pair is None:
                self.times, self.levels = (None, self.levels) if name == "cursors" else (self.times, None)
            else:
                (self.set_times if name == "cursors" else self.set_levels)(*pair)
        else:
            raise ValueError("the words are: " + HELP)
        return self.foot("en")


def dark_look(lang="en", em=13.0, measure_text=None):
    """The colours of the window: always the dark ones, whatever the theme of the other windows."""
    return Look(True, lang, em, measure_text)


def _wrapped(text, wide, size, measure_text):
    """*text* in lines not wider than *wide*; between words where the language has spaces, else between letters."""
    import re
    lines, line = [], ""
    for part in re.findall(r"[ -~µ–°À-ɏ가-힣ऀ-ॿ]+?(?:\s+|$|(?=[^ -~µ–°À-ɏ가-힣ऀ-ॿ]))|.", text or ""):
        if line and part not in "。、，．！？）」』】" and measure_text((line + part).rstrip(), size) > wide:
            lines.append(line.rstrip())
            line = part.lstrip()
        else:
            line += part
    return [*lines, line.rstrip()] if line.strip() else lines
