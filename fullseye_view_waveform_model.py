# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A window for recorded waveforms: up to four lines over time, a trigger, cursors and measured values. NumPy, no Qt.

    fullseye.show(volts, kind="waveform", rate=1e6, unit="V")

Only arrays and files (``.npy``, ``.wav``) are read; no instrument, sound device or port is opened. The measured values, their bounds and the
sentences about them are those of :func:`analog_waveforms.waveform_edges`; nothing is measured here. The drawing is a ``Scene`` of
:mod:`fullseye_view_chart_draw`, so the window, PNG and SVG come from the same shapes.

記録した波形の窓。線は 4 本まで。入力は配列とファイルだけ。測定の値・範囲・知らせは waveform_edges の物をそのまま見せる。
"""
from __future__ import annotations

import functools
import math

import numpy as np

from fullseye_view_chart_draw import Scene, tick_texts, ticks
from fullseye_view_chart_model import Look
from fullseye_view_chart_words import decimal, grouped
from fullseye_view_tips import Cut
from fullseye_view_waveform_words import word

OPTIONS = ("rate", "unit", "start", "names", "trigger", "level")
FILES = (".npy", ".wav")
MOST = 4                                                         # lines in one window
BLOCK = 16                                                       # samples behind one pair (lowest, highest) of the small copy
CORNERS = 2000                                                   # up to so many samples are joined by lines, more are drawn by pixel columns
SWEEPS = 8                                                       # passes that are laid over each other
REARM = 6.0                                                      # how many times its noise the signal must go back before the next trigger
LARGEST = 1e300                                                  # beyond it the differences of two samples leave the range of the numbers
READABLE = 4.5                                                   # contrast of the faintest line with the ground (WCAG 2: text)
_DOT = "   ·   "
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
    y = np.ascontiguousarray(y)
    if y.dtype == np.float64 and not _plain(y) and ((np.abs(y) > LARGEST) & np.isfinite(y)).any():
        raise ValueError("waveform: %s holds numbers beyond 1e300, which cannot be drawn to scale" % name)
    return y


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


def _plain(y):
    """Quick yes for the usual record: a finite sum of squares has only finite parts, none of them near the end of the range."""
    with np.errstate(over="ignore", invalid="ignore"):
        return math.isfinite(float(np.dot(y, y)))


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
_PREFIXES = ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f"))
#: Units that take a prefix. Any other text is written as it was given ("mV", "FS", "%", a word).
PREFIXED = ("s", "Hz", "V", "A", "W", "Ω", "F", "H", "C", "N", "Pa", "J", "T", "m")


def _prefix(size, unit):
    """Factor and unit for a value of this *size*."""
    if unit not in PREFIXED or not size:
        return 1.0, unit
    fits = [(f, p + unit) for f, p in _PREFIXES if not (unit == "s" and f > 1)]
    return next((x for x in fits if size >= x[0] * 0.9995), fits[-1])


def _writer(size, digits, lang):
    """A function that writes numbers up to *size* with *digits* decimals, or with a power of ten where that would be a row of zeros."""
    power = digits > 7 or size >= 1e7
    if power:
        digits = min(8, max(0, digits + math.floor(math.log10(size or 1.0))))

    def text(number, digits=digits):
        out = "%.*e" % (digits, number) if power else "%.*f" % (digits, number)
        return decimal(out[1:] if out.startswith("-") and not float(out) else out, lang)
    return text, power


def quantity_text(found, unit, lang="en", size=None):
    """``(value, range)`` of a measured quantity with its bounds. The range is "± half" when both sides are the same as written, else "lower – upper".

    size: what decides the prefix of the unit, so that values below each other have the same."""
    value, lower, upper = found["value"], found["lower"], found["upper"]
    factor, name = _prefix(max(abs(value), upper - value, value - lower) if size is None else size, unit)
    value, lower, upper = value / factor, lower / factor, upper / factor
    down, up = value - lower, upper - value
    wide = max(down, up)
    tail = " " + name if name else ""
    if not (math.isfinite(wide) and wide > 0):
        return decimal("%.6g" % value, lang) + tail, ""
    digits = max(0, 1 - math.floor(math.log10(wide * (1 + 1e-9))))
    text, power = _writer(max(abs(value), wide), digits, lang)
    if text(down) == text(up):
        return text(value) + tail, "± " + (text(wide, 1) if power else text(wide))
    return text(value) + tail, "%s – %s" % (text(lower), text(upper))


def _place(value, span, unit, lang, size=None, steps=3):
    """A place on an axis: as many digits as one pixel of the visible *span* needs."""
    factor, name = _prefix((abs(value) if abs(value) >= span / 1000 else span) if size is None else size, unit)
    digits = max(0, steps - math.floor(math.log10(span / factor))) if span > 0 else 3
    return _writer(max(abs(value), span) / factor, digits, lang)[0](value / factor + 0.0) + (" " + name if name else "")


# --------------------------------------------------------------------------- #
# lines
# --------------------------------------------------------------------------- #
def _even(places):
    """No two places are far closer together than usual."""
    steps = np.diff(places)
    return places.size > 0 and (steps.size < 2 or float(steps.min()) > 0.25 * float(np.median(steps)))


class Trace:
    """One line and, for long ones, the lowest and the highest of every 16 samples."""

    def __init__(self, y):
        self.given = y
        if y.dtype.kind == "f" and not _plain(y) and not np.isfinite(y).all():
            y = np.where(np.isfinite(y), y, np.nan)
        self.y, self.small, self._noise = y, None, None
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
            last = -(-int(inside[-1]) // BLOCK)                  # the block with the last sample counts in full
            inside = np.where(inside >= inside[-1], last, inside // BLOCK)
        some, stop = inside[1:] > inside[:-1], max(1, int(inside[-1]))
        starts = np.minimum(inside[:-1], stop - 1)
        lows = np.where(some, np.fmin.reduceat(low[:stop], starts), np.nan)
        highs = np.where(some, np.fmax.reduceat(high[:stop], starts), np.nan)
        return np.fmin(lows, np.fmin(at[:-1], at[1:])), np.fmax(highs, np.fmax(at[:-1], at[1:]))

    def crossings(self, level, falling=False):
        """Places (in samples, between two of them) where the line passes *level*; see :meth:`counted`."""
        return self._count(level, falling)[0]

    def counted(self, level, falling=False):
        """``(places, least, most)``: where the line passes *level*, and how many places other ways to count find."""
        found, others = self._count(level, falling)
        return (found, *others())

    def _count(self, level, falling):
        """The places, and a function for ``(least, most)``, so that the lines need not wait for it.

        After each place the signal must first go back: by 6 times its noise, or by half of the way to where it usually is on that side, whichever
        is less. Where places are far closer together than usual, half of that way is asked for (ringing), and in strong noise the mean of some
        neighbours is looked at; this counts only when it gives an even row. Peaks do not change any of it. When nothing is found so, every
        passage counts: "none" means that the line never passes the level. *least* and *most* are for half and twice the way back; for waves
        on which the count depends on it they differ from the number of places."""
        noise, room = REARM * self.noise(), self._room(level, falling)
        back = most = min(noise, 0.5 * room)
        strong = room > 0 and noise > 0.4 * room

        beyond = 0.1 * min(room, self._room(level, not falling))
        near = []

        def plain(back, level=level):
            if not near:                                         # strong noise does not need it
                near.extend(self._near(level, falling, min(2 * most, 0.9 * room) + beyond, beyond))
            return self._passages(near[0], level, falling, back, near[1], self.y)

        def smooth(back, level=level):
            return self._passages(means, level, falling, back) * step + shift
        look, found = plain, None
        if not strong or noise < 0.8 * room:                     # else the line itself says nothing but noise
            found = plain(back)
            if not found.size:
                found = plain(0.0)
                return found, lambda: (found.size, found.size)
        if room > 0 and (found is None or not _even(found)):
            if strong:
                means, step, shift = self._means(level, room, noise)
                look = smooth
            other = look(0.5 * room)
            if other.size and _even(other):
                found, back = other, 0.5 * room
            else:
                look = plain
        if found is None:
            found = plain(back)
            if not found.size:
                found = plain(0.0)
        # the same count in other ways: half and twice the way back, heights a little above and below, and what lies before the first way back

        def others():
            half, twice = look(back / 2), look(min(2 * back, 0.9 * room))
            heights = [look(back, level + d) for d in (-beyond, beyond)]
            counts = [found.size, twice.size]
            if _even(half) or not _even(found):                      # else it only adds the noise near the level
                counts.append(half.size)
            if beyond > self.noise() or look is smooth:
                counts += [h.size for h in heights]
            return min(counts), max(counts) + self._begins(means if look is smooth else self.y, level, falling, back)
        return found, others

    @staticmethod
    def _begins(y, level, falling, back):
        """1 if the line passes the level once before it was far enough back for the count."""
        y = y[:65536]
        over, under = (y <= level, y > level + back) if falling else (y >= level, y < level - back)
        first = int(over.argmax())
        return int(first > 0 and not under[:first].any())

    def _means(self, level, room, noise):
        """Means of so many neighbours that their noise is small against *room*: ``(means, samples from one to the next, place of the first)``."""
        count = min(1000, 2 * math.ceil((noise / (0.5 * room)) ** 2) + 1)
        step = max(1, count // 4)
        size, part = self.y.size // step, max(1, 65536 // step)
        near, room_for, weights = np.empty(size), np.empty(part * step), np.full(step, 1.0 / step)
        for i in range(0, size, part):                           # in parts that stay in the fast memory
            y = self.y[i * step:min(size, i + part) * step]
            clipped = room_for[:y.size]
            np.copyto(clipped, y)
            np.clip(clipped, level - 2 * room, level + 2 * room, out=clipped)
            near[i:i + part] = clipped.reshape(-1, step) @ weights
        near[np.isnan(near)] = level
        count = max(1, round(count / step)) | 1
        total = np.cumsum(np.r_[0.0, np.pad(near, count // 2, "edge")])
        return (total[count:] - total[:-count]) / count, step, (step - 1) / 2

    def _near(self, level, falling, back, beyond):
        """``(samples, their places)`` that decide every count at *level* or up to *beyond* it, with a way back of up to *back*.

        Of parts that lie on one side of all of that, only the first sample. Without parts the line itself, and None."""
        if self.small is None:
            return self.y, None
        low, high = self.small
        over, under = (high <= level - beyond, low > level + back) if falling else (low >= level + beyond, high < level - back)
        first = self.y[::BLOCK]
        over &= first <= level - beyond if falling else first >= level + beyond       # else its first sample is missing
        under &= first > level + back if falling else first < level - back
        kind = over.view(np.int8) - under.view(np.int8)
        keep = np.empty(kind.size, bool)                         # the first of each row of equal parts
        keep[0] = True
        np.not_equal(kind[1:], kind[:-1], out=keep[1:])
        mixed = kind == 0
        rows = np.flatnonzero(keep | mixed)
        counts = np.where(mixed[rows], BLOCK, 1)
        ends = np.cumsum(counts)
        index = np.repeat(rows * BLOCK - (ends - counts), counts) + np.arange(ends[-1])
        if index[-1] >= self.y.size:
            index = index[:np.searchsorted(index, self.y.size)]
        return self.y[index], index

    def noise(self):
        """Size of the noise from the differences of neighbours: their median and, for few steps of a converter, the smallest of them."""
        if self._noise is None:
            y, part = self.y, 4096
            if y.size > 64 * part:                               # 64 runs of neighbours tell it, too
                y = y[np.linspace(0, y.size - part, 64).astype(np.int64)[:, None] + np.arange(part)]
            steps = np.abs(np.diff(y.astype(np.float64)))
            steps = steps[np.isfinite(steps)]
            real = steps[steps > 0]
            self._noise = max(float(np.median(steps)) / 0.954, float(real.min()) / 4) if real.size else 0.0
        return self._noise

    def _room(self, level, falling):
        """How far the signal usually is from *level*, on the side where it must be before it passes it."""
        def side(y):
            return y[y > level] if falling else y[y < level]
        there = side(self.y[::max(1, self.y.size // 200_003)])
        if not there.size:
            there = side(self.y)
        return abs(level - float(np.median(there))) if there.size else 0.0

    @staticmethod
    def _passages(y, level, falling, back, index=None, line=None):
        over, under = (y <= level, y > level + back) if falling else (y >= level, y < level - back)
        turns = np.flatnonzero(over | under)
        if not turns.size:
            return np.empty(0)
        state = over[turns]
        at = turns[1:][state[1:] & ~state[:-1]]
        if index is not None:                                    # y holds only the deciding samples of the line
            y, at = line, index[at]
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
    if not x.size:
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
    pieces = [points] if not gaps.size else [q[~np.isnan(q[:, 1])] for q in np.split(points, gaps)]
    lone = np.array([(-0.75, 0.0), (0.75, 0.0)])                 # a sample between two missing ones is a point
    return [p if len(p) > 1 else p + lone for p in pieces if len(p)]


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


@functools.lru_cache(64)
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
    with fsi18n._spoken(lang):                                   # the sentences come in the language of the window
        try:
            return waveform_edges(np.column_stack((start + np.arange(y.size) / rate, y)))
        except (ValueError, MemoryError) as exc:
            return {"refused": str(exc) or type(exc).__name__, "why": _why(y, exc)}


def _why(y, exc):
    """Which of the sentences of the window (``no ...`` in the words) says why the operator refused."""
    text = str(exc)
    if isinstance(exc, MemoryError):
        return "no memory"
    if y.dtype.kind == "f" and not np.isfinite(y).all():
        return "no gaps"
    if y.size < 20 or "too few samples" in text:
        return "no samples"
    if y.min() == y.max():
        return "no change"
    if any(part in text.lower() for part in ("numeric", "precision", "clock")):
        return "no range"
    return "no levels"


def levels_in_order(found):
    """``[(from, to, number, level), ...]``: the levels between the edges of the result, in the order of time. Taken from it as they are.

    Levels of the same height have the same number, from the lowest."""
    edges, levels = found.get("edges") or [], found.get("levels") or []
    numbers = found.get("level_numbers") or range(1, len(levels) + 1)
    if not edges:
        return [(-math.inf, math.inf, k, level) for k, level in zip(numbers, levels, strict=True)]
    times = [e["time"] for e in edges]
    shown = [edges[0]["from_level"], *(e["to_level"] for e in edges)]
    if len(numbers) != len(shown) or "level_numbers" not in found:
        numbers = [next((k for k, known in zip(numbers, levels) if known == level), 0) for level in shown]
    return [(a, b, k, level) for a, b, k, level in zip([-math.inf, *times], [*times, math.inf], numbers, shown, strict=True) if level is not None]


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
        self.by_hand = [False] * len(self.traces)                # heights that a person has set
        self.trigger, self.source, self.level = None, 0, None
        self._between, self._others = None, None
        self.short, self.panel_end, self._foot = False, None, (None, [])
        self.times, self.levels, self.grip, self.boxes, self._events, self._unseen = None, None, None, [], (None, None), (None, [])
        self.span = self.start, self.end
        if meta["trigger"]:
            self.set_trigger(meta["trigger"], meta["level"])

    def _height(self, trace):
        room = 0.1 * (trace.high - trace.low) or max(1.0, abs(trace.high)) * 0.5
        return trace.low - room, trace.high + room

    def take_over(self, old):
        """Another record in the same window: what a person has set stays, but the heights only while the line can be seen in them."""
        self.chosen, self.times, self.levels = old.chosen, old.times, old.levels
        same = (self.rate, self.start, self.end) == (old.rate, old.start, old.end)
        asked = self.item["meta"]["trigger"]
        if not asked and old.trigger:
            self.trigger, self.source, self.level = old.trigger, old.source, old.level
        for i, trace in enumerate(self.traces):
            low, high = old.heights[i]
            seen = trace.high >= low and trace.low <= high
            fits = trace.low >= low and trace.high <= high and trace.high - trace.low >= 0.25 * (old.traces[i].high - old.traces[i].low)
            if seen if old.by_hand[i] else fits:
                self.heights[i], self.by_hand[i] = (low, high), old.by_hand[i]
        if self.levels and not self.heights[self.chosen][0] <= min(self.levels) <= max(self.levels) <= self.heights[self.chosen][1]:
            self.levels = None                                   # they would lie outside of the picture
        if same and self.trigger == old.trigger and self.aligned == old.aligned:
            self.show_span(*old.span)
        else:
            self.fit(heights=False)

    # -- the visible part ----------------------------------------------------------- #
    @property
    def aligned(self):
        """Are the passes laid over each other? Only when the trigger finds a place."""
        return bool(self.trigger) and self.events().size > 0

    def full(self):
        if not self.aligned:
            return self.start, self.end
        events = self.events()
        return self.start - float(events[-1]), self.end - float(events[0])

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
            self.heights[channel], self.by_hand[channel] = (low, high), True

    def fit(self, heights=True):
        """The whole record; with a trigger as much time as it has, a tenth of it before the trigger."""
        if heights:
            self.heights, self.by_hand = [self._height(t) for t in self.traces], [False] * len(self.traces)
        whole = self.end - self.start
        self.show_span(*((-0.1 * whole, 0.9 * whole) if self.aligned else (self.start, self.end)))

    # -- trigger -------------------------------------------------------------------- #
    def set_trigger(self, mode, level=None):
        """*mode*: "rising", "falling" or None. The chosen line is the source; *level* None: as before, else the middle of its span."""
        if mode not in TRIGGERS:
            raise ValueError("trigger takes rising, falling or off, not %r" % (mode,))
        before = self.aligned, self._last()
        if mode and not self.trigger:
            self.source, self.level = self.chosen, None
        self.trigger = mode
        if level is not None:
            self.level = float(level)
        self._move_over(*before, new=True)

    def set_level(self, level):
        """Another height for the trigger, with the lines where they are."""
        before = self.aligned, self._last()
        self.level = float(level)
        self._move_over(*before)

    def _move_over(self, aligned, last, new=False):
        """Times count from the trigger or from the record: when that changes, the visible part and the cursors move with it."""
        if aligned == self.aligned:
            return
        (a, b), wide = self.span, self.span[1] - self.span[0]
        if aligned:
            shift = last
            self.show_span(a + last, b + last)
        else:
            shift = -self._last()
            steps = np.diff(self.events())
            if new and steps.size:                               # at first about one repeat
                wide = min(wide, 1.5 * float(np.median(steps)))
            self.show_span(-0.1 * wide, 0.9 * wide)
        if self.times:
            self.times = [t + shift for t in self.times]

    def height(self):
        trace = self.traces[self.source]
        return (trace.low + trace.high) / 2 if self.level is None else self.level

    def events(self):
        """The times at which the source passes the height of the trigger."""
        if not self.trigger:
            return np.empty(0)
        key = self.source, self.trigger, self.height()
        if self._events[0] != key:
            found, self._others = self.traces[self.source]._count(self.height(), self.trigger == "falling")
            self._events, self._between = (key, self.start + found / self.rate), None
        return self._events[1]

    def between(self):
        """``(least, most)``: how many passes other ways to count find. Unlike the number of events: that number is only about right."""
        self.events()
        if self._between is None:
            self._between, self._others = self._others() if self._others else (0, 0), None
        return self._between

    def sweeps(self):
        """The passes that are drawn, the brightest last: at most 8, the latest ones that fill the visible time (else those that touch it)."""
        if not self.aligned:
            return [0.0]
        events, (a, b) = self.events(), self.span
        within = events[(events + a >= self.start) & (events + b <= self.end)]
        if not within.size:
            within = events[(events + b > self.start) & (events + a < self.end)]
        return within[-SWEEPS:].tolist()

    def _last(self):
        passes = self.sweeps()
        return passes[-1] if passes else 0.0

    def _reach(self, trace, starts, wide):
        """Lowest and highest of *trace* in the times from each of *starts*, *wide* long: ``(low, high, time of the lowest, of the highest)``."""
        size = BLOCK if trace.small is not None and wide * self.rate >= 4 * BLOCK else 1
        low, high = trace.small if size > 1 else (trace.y, trace.y)
        first = np.clip(np.ceil((starts - self.start) * self.rate / size), 0, low.size).astype(np.int64)      # only what lies inside in full
        last = np.clip(np.floor((starts + wide - self.start) * self.rate / size), 0, low.size).astype(np.int64)
        some = last > first
        first, last = first[some], last[some]
        if not first.size:
            return None
        new = np.r_[True, first[1:] > np.maximum.accumulate(last)[:-1]]
        first, last = first[new], np.maximum.reduceat(last, np.flatnonzero(new))
        found = []
        for y, best in ((low, np.fmin), (high, np.fmax)):
            edges = np.column_stack((first, last)).ravel()
            edges = edges[:-1] if edges[-1] >= y.size else edges
            each = best.reduceat(y, edges)[::2]
            value = best.reduce(each)
            if not np.isfinite(value):
                return None
            k = int(np.flatnonzero(each == value)[0])
            at = (int(first[k]) + int(np.flatnonzero(y[first[k]:last[k]] == value)[0])) * size
            at += int(np.flatnonzero(trace.y[at:at + size] == value)[0])                   # the sample itself, not only its part
            found.append((float(value), self.start + at / self.rate))
        return found[0][0], found[1][0], found[0][1], found[1][1]

    def unseen(self):
        """``[(line, value, time), ...]``: peaks of earlier passes far outside of all that the drawn ones reach."""
        shown, (a, b) = self.sweeps(), self.span
        if not self.aligned or not shown:
            return []
        key = self._events[0], self.span
        if self._unseen[0] != key:
            events, found = self.events(), []
            old = events[(events < shown[0]) & (events + b > self.start) & (events + a < self.end)]
            for i, trace in enumerate(self.traces) if old.size else ():
                now, before = self._reach(trace, np.array(shown) + a, b - a), self._reach(trace, old + a, b - a)
                if now and before:
                    far = max(0.1 * (now[1] - now[0]), 8 * trace.noise())
                    found += [(i, before[k], before[k + 2]) for k, over in ((1, before[1] - now[1]), (0, now[0] - before[0])) if over > far]
            self._unseen = key, found
        return self._unseen[1]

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
            self.set_level(min(max(self.value_at(y, self.source), low), high))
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
    def layout(self, width, height, em, foot_lines=1):
        """Boxes of the lines. The names, the units and what is said about a line stand above its box, never on it."""
        left, right, top, foot = 5.2 * em, 21.5 * em, 3.7 * em, (3.8 + 1.4 * foot_lines) * em
        if width < left + right + 14 * em:                       # a narrow window: the lines come first
            right = 1.5 * em
        count, gap = len(self.traces), 1.7 * em
        tall = max(10.0, (height - top - foot - gap * (count - 1)) / count)
        left, wide = round(left), max(1, round(width - left - right))             # one column is one pixel
        self.boxes = [(left, top + i * (tall + gap), wide, tall) for i in range(count)]
        return width - right + 2.6 * em if right > 2 * em else None

    def draw(self, width, height, look, panel=True, fine=1.0, quick=False):
        """Everything except the cursors: axes, lines, foot and the values of the chosen line.

        fine: pixels of the device in one of the drawing. quick: while a hand moves the picture, without the look at the earlier passes."""
        s, em = Scene(width, height, look.ground), look.em
        small, muted = 0.92 * em, look.muted
        self.layout(width, height, em)
        foot_lines = self._foot_lines(look, self.boxes[0][2], small, 1 if height < 24 * em else 3, quick)
        side = self.layout(width, height, em, len(foot_lines))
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
            size, name = _prefix(max(abs(low), abs(high)), self.units[i])
            values = ticks(low / size, high / size, max(2, int(tall / (3 * em))))
            for v, text in zip(values, tick_texts(values, decimal=decimal(".", look.lang)), strict=True):
                y = self._y(v * size, i)
                s.line([(left, y), (left + wide, y)], look.line, 1)
                s.text(left - 0.6 * em, y, text if len(text) < 6 else look.fit(text, left - 0.8 * em, small), muted, small, "right")
            if name:
                s.text(left - 0.6 * em, top - 0.85 * em, name if len(name) < 4 else look.fit(name, left - 0.8 * em, small), muted, small, "right")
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
                s.text(left, top - 0.85 * em, look.fit(self.names[i], 0.4 * wide, em), look.curves[i], em, bold=True)
        for i, text in () if quick else self.earlier(look.lang).items():
            s.text(left + wide, self.boxes[i][1] - 0.85 * em, look.fit(text, 0.58 * wide, small), look.curves[1], small, "right")
        foot = self.boxes[-1][1] + self.boxes[-1][3]
        for t, text in zip(at, tick_texts(at, decimal=decimal(".", look.lang)), strict=True):
            s.text(left + (t * factor - a) / (b - a) * wide, foot + 1.1 * em, text, muted, small, "center")
        s.text(left + wide, foot + 2.6 * em, unit, muted, small, "right")
        for k, text in enumerate(foot_lines):
            s.text(left, foot + (4.0 + 1.4 * k) * em, text, muted, small)
        if self.trigger:
            y, x = self._y(self.height(), self.source), left + -a / (b - a) * wide
            top, tall = self.boxes[self.source][1], self.boxes[self.source][3]
            if top <= y <= top + tall:
                s.area([(left, y - 0.5 * em), (left, y + 0.5 * em), (left + 0.8 * em, y)], look.curves[self.source])
            if self.aligned and left <= x <= left + wide:
                s.line([(x, self.boxes[0][1]), (x, foot)], muted, 1, 1.0, (2, 3))
        if panel and side is not None:
            self._panel(s, side, width - 0.8 * em, height, look)
        return s

    def _foot_parts(self, lang, quick=False):
        parts = []
        if self.trigger:
            low, high = self.heights[self.source]
            parts.append("%s  %s %s %s" % (word("trigger", lang), self.names[self.source], "↑" if self.trigger == "rising" else "↓",
                                           _place(self.height(), high - low, self.units[self.source], lang, max(abs(low), abs(high)))))
            shown, total = len(self.sweeps()), self.events().size
            least, most = (total, total) if quick and self._between is None else self.between()
            if not total:
                parts.append(word("none found", lang))
            elif shown == total:
                parts.append(word("%s laid over", lang, shown))
            else:
                parts.append(word("latest %s of %s", lang, shown, grouped(total, lang)) if least == most else word("latest %s", lang, shown))
            if least != most:
                parts.append(word("about %s, %s to %s", lang, *(grouped(n, lang) for n in (total, least, most))))
        factor, unit = _prefix(self.rate, "Hz")
        parts.append(word("%s samples", lang, grouped(max(t.y.size for t in self.traces), lang)))
        parts.append(decimal("%.6g" % (self.rate / factor), lang) + " " + unit)
        return parts

    def foot(self, lang):
        """One line: the trigger, how many passes are laid over each other, how many samples there are."""
        return _DOT.join(self._foot_parts(lang))

    def _foot_lines(self, look, wide, size, most, quick=False):
        """The same in lines that fit; where only few have room, the last parts are left out as a whole."""
        parts = self._foot_parts(look.lang, quick)
        key = parts, wide, size, most
        if self._foot[0] == key:
            return self._foot[1]
        lines = []
        for part in parts:
            if lines and look.measure(lines[-1] + _DOT + part, size) <= wide:
                lines[-1] += _DOT + part
            else:
                lines.append(part)
        self._foot = key, [look.fit(line, wide, size) for line in lines[:most]]
        return self._foot[1]

    def earlier(self, lang="en"):
        """``{line: sentence}`` for lines whose earlier passes, not drawn any more, have a peak that the drawn ones have not."""
        out = {}
        for i, value, time in self.unseen():
            low, high = self.heights[i]
            text = word("earlier: %s at %s", lang, _place(value, high - low, self.units[i], lang), _place(time, self.span[1] - self.span[0], "s", lang))
            out[i] = out[i] + _DOT + text if i in out else text
        return out

    def rows(self, lang="en", room=None, unit=None):
        """What the panel says about the chosen line: ``[(name, value, range), ...]`` and a sentence or ''.

        The sentence is that of the operator; when it refused, that of the window. room: at most so many rows. unit: another text for the unit."""
        found, unit = self.found.get(self.chosen), self.units[self.chosen] if unit is None else unit
        if found is None:
            return [], word("measuring", lang) if self.measuring else ""
        if "refused" in found:
            return [], word(found["why"], lang)
        levels = found["levels"] or [found[k] for k in ("low", "high") if found.get(k)]
        size = max((abs(q[k]) for q in levels for k in ("value", "lower", "upper")), default=0.0)      # one prefix for all levels
        many = len(found["levels"]) > 2
        rows = [(word(key, lang), *(quantity_text(found[key], own, lang) if own else quantity_text(found[key], unit, lang, size))) for key, own in QUANTITIES
                if found.get(key) is not None and not (many and key in ("low", "high"))]
        if many:
            zero, wide = self._last(), self.span[1] - self.span[0]
            a, b = self.span[0] + zero, self.span[1] + zero
            seen = [part for part in levels_in_order(found) if part[1] > a and part[0] < b]
            free = len(seen) if room is None or len(seen) + len(rows) <= room else max(0, room - len(rows) - 1)
            rows += [(word("level %s from %s", lang, number, _place(max(start, self.start) - zero, wide, "s", lang, steps=2)),
                      *quantity_text(level, unit, lang, size)) for start, _stop, number, level in seen[:free]]
            if len(seen) > free:
                rows.append((word("%s more levels", lang, len(seen) - free), "", ""))
        elif room is not None and len(rows) > room:
            rows = [*rows[:max(0, room - 1)], ("…", "", "")]
        return rows, "" if found["within_contract"] else found["notice"]

    def _panel(self, s, x, right, height, look):
        """The values. In a low window the rows move together; then the sentence, the last rows and the places of the cursors give way."""
        em, y = look.em, 3.4 * look.em
        s.dot(x + 0.35 * em, y, 0.32 * em, look.curves[self.chosen])
        s.text(x + 1.4 * em, y, look.fit(self.names[self.chosen], right - x - 1.5 * em, 1.1 * em), look.text, 1.1 * em, bold=True)
        y += 2.2 * em
        unit = look.fit(self.units[self.chosen], 4.5 * em, em)
        middle, small = x + 13.2 * em, 0.88 * em                 # values end here, their ranges begin behind
        room = (height - y - 0.4 * em) / em
        rows, note = self.rows(look.lang, unit=unit)
        lines = _wrapped(note, right - x, em, look.measure)

        def heights(name, value, wide):
            first = 1.5 * (look.measure(name, em) > middle - x - look.measure(value, em) - 0.6 * em)       # the name alone in its line
            return first, 1.5 * (look.measure(wide, small) > right - middle - 0.5 * em)

        def needed(rows, lines, cursors):
            return sum(2 + sum(heights(*r)) for r in rows) + 1.6 * len(lines) + 0.3 * bool(lines) + (1.8 * cursors + 1.2 if cursors else 0)
        cursors, least = 3 * (bool(self.times) + bool(self.levels)), 0.72
        if least * needed(rows, lines, cursors) > room and len(lines) > 3:
            lines = [*lines[:2], Cut(_ended(lines[2], right - x, em, look.measure), note)]
        self.short = least * needed(rows[:3], lines, cursors) > room       # only the differences of the cursors
        cursors = cursors // 3 if self.short else cursors
        if least * needed(rows, lines, cursors) > room:
            count = len(rows)
            while count > 1 and least * needed(rows, lines, cursors) > room:
                count -= 1
                rows = self.rows(look.lang, count, unit)[0]
        pitch = min(1.0, max(least, room / max(0.1, needed(rows, lines, cursors)))) * em
        for name, value, wide in rows:
            first, last = heights(name, value, wide)
            s.text(x, y, look.fit(name, right - x if first else middle - x - look.measure(value, em) - 0.6 * em, em), look.muted, em)
            y += first * pitch
            s.text(middle, y, value, look.text, em, "right")
            y += last * pitch
            if last:                                             # "lower – upper" is wider: it gets its own line
                s.text(middle, y, look.fit(wide, middle - x, small), look.muted, small, "right")
            else:
                s.text(middle + 0.6 * em, y, wide, look.muted, small)
            y += 2 * pitch
        if lines:
            y += 0.3 * pitch
            waiting = self.chosen not in self.found
            for text in lines:
                s.text(x, y, text, look.muted if waiting else look.curves[1], em)
                y += 1.6 * pitch
        self.panel_end = x, y + 0.2 * pitch, middle, right, pitch, unit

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
                s.text(x, top - 2.3 * em, name, ink, small, "center", True)
        low, high = self.heights[self.chosen]
        for name, v in zip("12", self.levels or ()):
            if low <= v <= high:
                y = self._y(v, self.chosen)
                s.line([(left, y), (left + wide, y)], ink, 1, 0.7, (2, 3))
                s.text(left + wide + 0.6 * em, y, name, ink, small, "left", True)
        if panel and width - left - wide > 5 * em and (self.times or self.levels):
            x, y, middle, right, pitch, unit = self.panel_end
            s.line([(x, y - 0.4 * pitch), (right, y - 0.4 * pitch)], look.line, 1)
            y += 0.7 * pitch
            for name, value in self.cursor_rows(look.lang, unit)[2 if self.short else 0::3 if self.short else 1]:
                s.text(x, y, name, look.muted, em)
                s.text(middle, y, value, look.text, em, "right")
                y += 1.8 * pitch
        return s

    def cursor_rows(self, lang="en", unit=None):
        """``[("A", place), ("B", place), ("B − A", difference), ...]``."""
        rows = []
        low, high = self.heights[self.chosen]
        unit = self.units[self.chosen] if unit is None else unit
        for pair, names, span, own, size in ((self.times, "AB", self.span[1] - self.span[0], "s", None), (self.levels, "12", high - low, unit, max(abs(low), abs(high)))):
            if pair:
                rows += [(names[0], _place(pair[0], span, own, lang, size)), (names[1], _place(pair[1], span, own, lang, size)),
                         ("%s − %s" % (names[1], names[0]), _place(pair[1] - pair[0], span, own, lang, size))]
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
            rows += [("level %d from %r s" % (k, float(max(a, self.start))), q["value"], q["lower"], q["upper"], unit) for a, _b, k, q in levels_in_order(found)]
        for pair, names, own in ((self.times, "AB", "s"), (self.levels, "12", unit)):
            if pair:
                rows += [("cursor " + names[0], pair[0], "", "", own), ("cursor " + names[1], pair[1], "", "", own),
                         ("%s - %s" % (names[1], names[0]), pair[1] - pair[0], "", "", own)]
        return rows

    def text(self, lang="en"):
        """The table with tabs, for a spreadsheet; the sentence of the panel stands in the last line."""
        found = self.found.get(self.chosen) or {}
        note = self.rows(lang)[1] if found else ""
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


def _ended(line, wide, size, measure):
    """The line with "…" behind it, shortened until both fit."""
    line = line.rstrip("。. ")
    while line and measure(line + "…", size) > wide:
        line = line[:-1].rstrip("。. ")
    return line + "…"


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
