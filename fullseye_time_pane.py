# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The window kind "timing": the steps of a run as bars over time, the single runs or cycles, two runs side by side, and the numbers as a table.

What a pane offers is written in ``fullseye_view_service.PANE``. The message comes from ``fullseye_time.pack``. The drawing is made once for
every size, part and selection and kept as a pixmap; the mouse only puts a line over it. Bars that are thinner than three pixels are summed up
in columns with NumPy, so that a hundred thousand of them cost no more than the width of the window.
"""
from __future__ import annotations

import json
import math
import os

import numpy as np

import studio_theme

from defs_io import write_output
from fullseye_time import FORMAT, KINDS, Report, _union, number, parse_limit, parse_rule, shown_ms, text_limit, text_ms
from fullseye_time_widget import tr
from fullseye_view_overlays import Overlays
from fullseye_view_paint import _grab_picture, _guard_paint, _middle

COLOURS = {"compute": "accent", "read": "ok", "write": "ok", "display": "title", "load": "off", "start": "off", "other": "off"}
PLOTS = ("steps", "compare", "cycles")


class Lanes:
    """Bars in rows: sorted by row and start, so that a part of a row is a slice."""

    def __init__(self, start, end, name, kind, lane, run, computing, step, slow, names, labels):
        order = np.lexsort((-end, start, lane))
        self.start, self.end, self.name, self.kind = start[order], end[order], name[order], kind[order]
        self.lane, self.run, self.computing = lane[order], run[order], computing[order]
        self.step, self.slow = step[order], slow[order]          # position in the table (-1: none); the slowest of its run?
        self.names, self.labels = names, labels
        self.at = np.searchsorted(self.lane, np.arange(len(labels) + 1))
        self.high = np.empty_like(self.end)                      # the largest end so far in a row: finds long bars that began before
        for a, b in zip(self.at, self.at[1:]):
            self.high[a:b] = np.maximum.accumulate(self.end[a:b])
        self.first, self.last = float(self.start.min()), float(self.end.max())

    def part(self, row, low, high):
        """The slice of a row that can touch *low* .. *high*."""
        a, b = int(self.at[row]), int(self.at[row + 1])
        return a + int(np.searchsorted(self.high[a:b], low)), a + int(np.searchsorted(self.start[a:b], high, "right"))

    def find(self, row, low, high):
        """The bar nearest to the middle of *low* .. *high* in a row, or ``None``."""
        a, b = self.part(row, low, high)
        if b <= a:
            return None
        middle = (low + high) / 2
        away = np.maximum(np.maximum(self.start[a:b] - middle, middle - self.end[a:b]), 0.0)
        best = away.min()
        if best > (high - low) / 2:
            return None
        near = np.flatnonzero(away == best)
        return a + int(near[np.argmin((self.end[a:b] - self.start[a:b])[near])])


def _busy(run, start, end, count):
    """For each run the time that is covered by at least one of its steps, as ``Clock.report`` counts it."""
    order = np.lexsort((start, run))
    run, start, end = run[order], start[order], end[order]
    total = np.bincount(run, end - start, count)
    for one in np.unique(run[1:][(run[1:] == run[:-1]) & (start[1:] < end[:-1])]):      # steps of several threads at the same time
        at = slice(*np.searchsorted(run, (one, one + 1)))
        total[one] = _union(list(zip(start[at].tolist(), end[at].tolist())))
    return total


def typical_run(part, data):
    """``(begin, end, number)`` of the run whose computing time (gaps between the steps do not count) is nearest to the median."""
    counted = part["run"] >= 0
    if not counted.any():
        return None
    numbers, index = np.unique(part["run"][counted], return_inverse=True)
    low, high = np.full(len(numbers), np.inf), np.full(len(numbers), -np.inf)
    np.minimum.at(low, index, part["start"][counted])
    np.maximum.at(high, index, part["end"][counted])
    away = np.abs(_busy(index, part["start"][counted], part["end"][counted], len(numbers)) - (shown_ms(data["compute"])[0] or 0.0))
    if data["compute"]["median"] is not None and len(numbers) > 1 and data["compute"]["first"] is not None:
        away[0] = np.inf                                         # the cold run is not typical
    best = int(np.argmin(away))
    return float(low[best]), float(high[best]), int(numbers[best])


def step_keys(steps):
    """``((("step", name, how often it came before), position), ...)``: the same name can come twice in a run."""
    seen, result = {}, []
    for at, step in enumerate(steps):
        nth = seen[step["name"]] = seen.get(step["name"], -1) + 1
        result.append((("step", step["name"], nth), at))
    return result


def slowest(steps):
    return next((at for at, step in enumerate(steps) if step.get("slowest")), -2)


def nice_ticks(low, high, most):
    """Round numbers from *low* to *high*, at most *most* of them, and how many digits they need."""
    span = high - low
    if not (span > 0 and math.isfinite(span)) or most < 1:
        return [], 0
    rough = span / most
    power = 10.0 ** math.floor(math.log10(rough))
    step = next(power * f for f in (1, 2, 5, 10, 20) if power * f >= rough * 0.999)
    first, ticks = math.ceil(low / step - 1e-9), []
    while len(ticks) < 1000 and (first + len(ticks)) * step <= high + step * 1e-9:
        ticks.append((first + len(ticks)) * step)
    return ticks, max(0, -math.floor(math.log10(step) + 1e-9))


def table_rows(data, comparison=None):
    """The rows of the table as dicts with the raw numbers; ``key`` stays the same for the same row of the next report."""
    comparison = comparison or {}
    rows, partner = [], comparison.get("steps") or []
    for (key, index), step in zip(step_keys(data["steps"]), data["steps"]):
        other = partner[index] if index < len(partner) else {}
        rows.append({"key": key, "name": step["name"], "time": shown_ms(step)[0], "low": step["q1"], "high": step["q3"],
                     "first": step["first"], "share": step.get("share"), "slowest": step.get("slowest"),
                     "waiting": None if step.get("computing") is None else 1 - step["computing"], "before": number(other.get("before")),
                     "verdict": other.get("verdict")})
    if data["steps"]:
        whole = data["compute"]
        rows.append({"key": ("compute",), "name": tr("compute"), "bold": True, "time": shown_ms(whole)[0], "low": whole["q1"],
                     "high": whole["q3"], "first": whole["first"], "before": number(comparison.get("before")),
                     "verdict": comparison.get("verdict")})
    for kind in ("start", "load", "read", "write", "display", "repeat", "other", "whole"):
        if data["phases"].get(kind) is not None:
            rows.append({"key": ("phase", kind), "name": tr(kind), "time": data["phases"][kind], "bold": kind == "whole"})
    cycles = data.get("cycles")
    if cycles:
        rows += [{"key": ("cycle", k), "name": tr(k), "time": cycles[k]} for k in ("min", "median", "mean", "max", "p99", "jitter")
                 if cycles[k] is not None]
    for order, row in enumerate(rows):
        row["order"] = order
        if row.get("time") is not None and row.get("before"):
            row["change"] = row["time"] / row["before"] - 1
    return rows


def pane_class(QtWidgets, QtGui, QtCore):
    """The class of the pane for times (built once per process)."""
    Qt = QtCore.Qt

    def colour(role, alpha=255):
        one = QtGui.QColor(studio_theme.colour(role))
        one.setAlpha(alpha)
        return one

    # ----------------------------------------------------------------------- #
    class Headline(QtWidgets.QWidget):
        """The most important number, how it was found, and pass or fail. Its first line leaves room for the buttons of the window."""

        ROW = 38

        def __init__(self, parent, room):
            super().__init__(parent)
            self.room, self.big, self.how, self.facts, self.badge = room, "", "", "", None
            self.hidden = frozenset()
            self.legend, self.fits = False, False                # is there a line for computing and waiting below the bars?
            self.ensurePolished()
            self.setFixedHeight(self.ROW + self.fontMetrics().height() + 8)
            self.setMinimumWidth(1)

        def set(self, big, how, facts, badge):
            self.big, self.how, self.facts, self.badge = big, how, facts, badge
            self.setAccessibleName(" · ".join(filter(None, (big, how, facts, badge and badge[0]))))
            self.setToolTip(self.accessibleName())
            self.update()

        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:
                p.fillRect(self.rect(), colour("bg1"))
                p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                large = QtGui.QFont(self.font())
                large.setPixelSize(round(max(12, QtGui.QFontInfo(self.font()).pixelSize()) * 1.75))
                large.setBold(True)
                small, left, right, middle = self.fontMetrics(), self.room, self.width() - 10, Qt.AlignmentFlag.AlignVCenter
                number_wide, rest, badge = QtGui.QFontMetrics(large).horizontalAdvance(self.big), self.facts, self.badge
                wide = small.horizontalAdvance(badge[0]) + 18 if badge else 0
                if badge and left + number_wide + 12 > right - wide:  # a narrow window: pass or fail comes first in the second line
                    rest, badge = "   ·   ".join(filter(None, (badge[0], rest))), None
                if badge:
                    text, good = badge
                    box = QtCore.QRect(right - wide, (self.ROW - small.height() - 6) // 2 + 1, wide, small.height() + 6)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(colour("ok" if good else "err"))
                    p.drawRoundedRect(box, 4, 4)
                    p.setPen(colour("accent_ink"))
                    p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
                    right = box.left() - 10
                p.setFont(large)
                p.setPen(colour("readout" if self.big != "-" else "muted"))
                p.drawText(QtCore.QRect(left, 0, max(0, right - left), self.ROW), middle, self.big)
                p.setFont(self.font())
                p.setPen(colour("text"))
                at = left + number_wide + 12
                if small.horizontalAdvance(self.how) <= right - at:
                    p.drawText(QtCore.QRect(at, 3, right - at, self.ROW - 3), middle, self.how)
                else:                                                # no room beside the number: it comes first in the second line
                    rest = "   ·   ".join(filter(None, (self.how, rest)))
                p.setPen(colour("muted"))
                line = QtCore.QRect(10, self.ROW, self.width() - 20, small.height() + 4)
                p.drawText(line, middle, small.elidedText(rest, Qt.TextElideMode.ElideRight, line.width()))
                signs = ((tr("computing"), colour("text")), (tr("waiting"), colour("off", 90)))
                need = sum(small.horizontalAdvance(word) + 34 for word, _ in signs)
                self.fits = need + small.horizontalAdvance(rest) + 20 < line.width()
                if self.legend and self.fits and "legend" not in self.hidden:
                    at = line.right() - need + 12
                    for word, ink in signs:
                        p.fillRect(at, line.center().y(), 16, 3, ink)
                        p.drawText(QtCore.QRect(at + 21, line.top(), need, line.height()), middle, word)
                        at += small.horizontalAdvance(word) + 34

    # ----------------------------------------------------------------------- #
    class Chart(QtWidgets.QWidget):
        """Bars over time or a line over the cycles. Wheel: zoom at the mouse; drag: move; click: select; double click: the computation."""

        drawn = QtCore.Signal()
        hovered = QtCore.Signal(str)
        picked = QtCore.Signal(object)
        changed = QtCore.Signal()

        def __init__(self, parent=None):
            super().__init__(parent)
            self.lanes, self.samples, self.limit, self.lines = {}, np.empty(0), None, {}
            self.plot, self.ranges, self.home, self.origin, self.keys = "steps", {}, None, 0.0, {}
            self.chosen = None                                   # key of the selected row of the table
            self.hidden = frozenset()                            # what the pane does not show
            self.mouse, self._press, self._moved, self._kept = None, None, False, (None, None)
            self.setMouseTracking(True)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

        # -- what is seen -------------------------------------------------------- #
        def whole(self):
            if self.plot == "cycles":
                return 0.0, float(max(2, len(self.samples)))
            lanes = self.lanes.get(self.plot)
            if lanes is None:
                return 0.0, 1.0
            margin = max(1e-6, (lanes.last - lanes.first) * 0.01)
            return lanes.first - margin, lanes.last + margin

        def range(self):
            return self.ranges.get(self.plot) or self.whole()

        def mode(self):
            now = self.ranges.get(self.plot)
            return "fit" if now is None else "1:1" if self.plot == "steps" and now == self.home else "free"

        def show_range(self, low=None, high=None):
            """The part from *low* to *high*, inside of what there is; without numbers all of it."""
            first, last = self.whole()
            self.ranges.pop(self.plot, None)
            if low is not None:
                span = min(max(high - low, 2.0 if self.plot == "cycles" else 1e-4), last - first)
                low = min(max(low, first), last - span)
                if span < last - first:
                    self.ranges[self.plot] = low, low + span
            self.forget()

        def least(self):
            """Three rows (or all, when there are fewer) can always be read."""
            lanes, line = self.lanes.get(self.plot), self.fontMetrics().height()
            count = 2 if lanes is None else min(3, len(lanes.labels))
            return 16 + line + max(2, count) * (line + 3)

        def show_home(self):
            """The computation alone: the typical run."""
            if self.plot == "steps" and self.home:
                self.ranges["steps"] = self.home
                self.forget()
            else:
                self.show_range()

        def zoom(self, factor, at=None):
            low, high = self.range()
            at = (low + high) / 2 if at is None else at
            self.show_range(at - (at - low) / factor, at + (high - at) / factor)

        def pan(self, share):
            low, high = self.range()
            step = (high - low) * share
            self.show_range(low + step, high + step)

        def forget(self):
            self._kept = None, None
            self.update()
            self.changed.emit()

        # -- geometry ------------------------------------------------------------ #
        def field(self):
            """The part for bars or the line; below it the numbers of the axis, to the left the names of the rows."""
            letters, left = self.fontMetrics(), 8
            lanes = self.lanes.get(self.plot)
            if self.plot == "cycles":
                left = letters.horizontalAdvance("0000 ms") + 10
            elif lanes is not None and len(lanes.labels) > 1:
                left = min(self.width() // 3, max(map(letters.horizontalAdvance, lanes.labels[:64])) + 16)
            return QtCore.QRect(left, 6, max(1, self.width() - left - 8), max(1, self.height() - 6 - letters.height() - 8))

        def rows(self):
            """``[(number, y, height), ...]`` of the rows that have room, and how many have none."""
            field, lanes = self.field(), self.lanes.get(self.plot)
            count = len(lanes.labels) if lanes is not None else 0
            if not count:
                return [], 0
            fit = max(1, field.height() // (self.fontMetrics().height() + 2))
            shown = count if count <= fit else max(1, fit - 1)
            places = shown + (count > shown)
            height = min(field.height() // places, max(60, min(120, field.height() // 4)))
            top = field.top() + max(0, (field.height() - height * places) // 2)
            return [(i, top + i * height, height) for i in range(shown)], count - shown

        def x(self, value):
            (low, high), field = self.range(), self.field()
            return field.left() + (value - low) / (high - low) * field.width()

        def value(self, x):
            (low, high), field = self.range(), self.field()
            return low + (x - field.left()) / field.width() * (high - low)

        # -- drawing ------------------------------------------------------------- #
        def picture(self):
            """The drawing without the mouse as a pixmap."""
            ratio = self.devicePixelRatioF()
            mark = self.width(), self.height(), ratio, self.plot, self.range(), self.chosen
            if self._kept[0] != mark:
                pixmap = QtGui.QPixmap(round(self.width() * ratio), round(self.height() * ratio))
                pixmap.setDevicePixelRatio(ratio)
                pixmap.fill(colour("bg0"))
                with QtGui.QPainter(pixmap) as p:
                    p.setFont(self.font())
                    self._draw_cycles(p) if self.plot == "cycles" else self._draw_bars(p)
                self._kept = mark, pixmap
            return self._kept[1]

        def _axis(self, p, scale, unit):
            field, (low, high), letters = self.field(), self.range(), self.fontMetrics()
            shift = self.origin if self.plot == "steps" else 0.0
            ticks, digits = nice_ticks((low - shift) / scale, (high - shift) / scale, max(1, field.width() // 80))
            until = -1000
            for tick in ticks:
                x = round(self.x(tick * scale + shift))
                p.setPen(colour("line", 150))
                p.drawLine(x, field.top(), x, field.bottom())
                text = "%.*f%s" % (min(digits, 7), tick + 0.0, " " + unit if unit else "")
                wide = letters.horizontalAdvance(text)
                at = min(max(2, x - wide // 2), self.width() - wide - 2)
                if at > until + 8:                               # numbers never touch each other
                    p.setPen(colour("muted"))
                    p.drawText(at, field.bottom() + 5 + letters.ascent(), text)
                    until = at + wide
            p.setPen(colour("line"))
            p.drawLine(field.left(), field.bottom() + 1, field.right(), field.bottom() + 1)

        def _draw_bars(self, p):
            lanes, field = self.lanes.get(self.plot), self.field()
            if lanes is None:
                p.setPen(colour("muted"))
                p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, tr("no bars were recorded"))
                return
            low, high = self.range()
            self._axis(p, *((1000.0, "s") if high - low >= 2000 else (1.0, "ms") if high - low >= 0.02 else (0.001, "µs")))
            (rows, hidden), letters = self.rows(), self.fontMetrics()
            for row, y, height in rows:
                if len(lanes.labels) > 1:
                    p.setPen(colour("muted"))
                    p.drawText(QtCore.QRect(4, y, field.left() - 10, height), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                               letters.elidedText(lanes.labels[row], Qt.TextElideMode.ElideRight, field.left() - 12))
                self._row(p, lanes, row, y + 2, max(6, height - 5), low, high, field)
            if hidden:
                p.setPen(colour("muted"))
                p.drawText(QtCore.QRect(field.left(), rows[-1][1] + rows[-1][2], field.width(), rows[-1][2]),
                           Qt.AlignmentFlag.AlignVCenter, tr("+ %s more") % hidden)

        def _row(self, p, lanes, row, y, height, low, high, field):
            a, b = lanes.part(row, low, high)
            if b <= a:
                return
            per = field.width() / (high - low)
            x0 = np.clip((lanes.start[a:b] - low) * per, 0, field.width())
            x1 = np.clip((lanes.end[a:b] - low) * per, 0, field.width())
            kinds = lanes.kind[a:b]
            slow = lanes.slow[a:b]
            picked = self._picked(lanes, a, b)
            track = 5 if height >= 20 else 0                     # the thin line below a bar: computing and waiting
            bar = height - track
            wide = x1 - x0 >= 3
            thin = ~wide
            if thin.any():                                       # how full is each column of pixels?
                columns = np.minimum(x0[thin].astype(np.int64), field.width() - 1)
                size = np.maximum(x1 - x0, 0.15)[thin]
                full, warm, marked, other = (np.bincount(columns, size * w, field.width())
                                             for w in (1.0, slow[thin], picked[thin], kinds[thin] != 0))
                inks = np.array([colour(role).rgb() & 0xFFFFFF for role in ("accent", "off", "warn")], np.uint32)
                which = np.where(warm * 2 > full, 2, np.where(other * 2 > full, 1, 0))
                alpha = np.where(full > 0, 90 + (165 * np.minimum(1.0, full)).astype(np.uint32), 0).astype(np.uint32)
                self._columns(p, field, y, bar, inks[which] | alpha << 24)
                if marked.any():
                    self._columns(p, field, y - 2, 2, np.where(marked > 0, np.uint32(colour("text").rgb()), np.uint32(0)))
            letters = self.fontMetrics()
            for i in np.flatnonzero(wide):
                left, right = field.left() + float(x0[i]), field.left() + float(x1[i])
                box = QtCore.QRectF(left, y, max(1.0, right - left - 1), bar)
                p.fillRect(box, colour("warn" if slow[i] else COLOURS[KINDS[int(kinds[i])]]))
                part = float(lanes.computing[a + i])
                if track and part >= 0:
                    line = QtCore.QRectF(left, y + bar + 2, box.width(), track - 2)
                    p.fillRect(line, colour("off", 90))
                    p.fillRect(QtCore.QRectF(left, line.top(), line.width() * part, line.height()), colour("text"))
                if box.width() > 26 and bar >= letters.height() - 2:
                    text = letters.elidedText(self.called(lanes, a + i), Qt.TextElideMode.ElideRight, int(box.width()) - 8)
                    if len(text) > 3 or "…" not in text:
                        p.setPen(colour("accent_ink"))
                        p.drawText(box.adjusted(4, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
                if picked[i]:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QtGui.QPen(colour("text"), 2))
                    p.drawRect(box.adjusted(1, 1, -1, -1))

        @staticmethod
        def _columns(p, field, y, height, colours):
            """One colour for every column of pixels, drawn at once: thousands of single rectangles would be too slow for the mouse at 4K."""
            line = np.ascontiguousarray(colours, np.uint32)
            image = QtGui.QImage(line.data, len(line), 1, line.nbytes, QtGui.QImage.Format.Format_ARGB32)
            p.drawImage(QtCore.QRect(field.left(), y, len(line), height), image)

        @staticmethod
        def called(lanes, i):
            """The words on a bar: the kind in the language of the window where it has no name of its own."""
            kind, name = KINDS[int(lanes.kind[i])], lanes.names[int(lanes.name[i])]
            return name if kind == "compute" else tr(kind) if name in (kind, "") else "%s: %s" % (tr(kind), name)

        def _picked(self, lanes, a, b):
            key = None if "selection" in self.hidden else self.chosen
            if key in self.keys:                                 # the position of this row among the steps
                return lanes.step[a:b] == self.keys[key]
            if key and key[0] == "phase" and key[1] in KINDS:
                return lanes.kind[a:b] == KINDS.index(key[1])
            return np.zeros(b - a, bool)

        def _draw_cycles(self, p):
            field, (low, high), letters = self.field(), self.range(), self.fontMetrics()
            if not len(self.samples):
                return
            a, b = max(0, int(low)), min(len(self.samples), math.ceil(high) + 1)
            part, top = self.samples[a:b], self.top()
            ticks, digits = nice_ticks(0, top, max(1, field.height() // 34))
            for tick in ticks:
                y = round(field.bottom() - tick / top * field.height())
                p.setPen(colour("line", 150))
                p.drawLine(field.left(), y, field.right(), y)
                p.setPen(colour("muted"))
                p.drawText(QtCore.QRect(0, max(0, y - letters.height() // 2), field.left() - 6, letters.height()), Qt.AlignmentFlag.AlignRight,
                           "%.*f ms" % (digits, tick))
            self._axis(p, 1.0, "")
            per = field.width() / (high - low)
            few = len(part) < field.width()
            if few:
                x = field.left() + (np.arange(a, b) + 0.5 - low) * per
                y = field.bottom() - np.minimum(part, top) / top * field.height()
                over = part > self.limit if self.limit else np.zeros(len(part), bool)
                p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
                p.setPen(QtGui.QPen(colour("accent"), 1.3))
                p.drawPolyline([QtCore.QPointF(float(u), float(v)) for u, v in zip(x, y)])
                p.setPen(Qt.PenStyle.NoPen)
                for u, v, bad in zip(x[part <= top], y[part <= top], over[part <= top]):
                    if bad or len(part) * 5 < field.width():
                        p.setBrush(colour("err" if bad else "accent"))
                        p.drawEllipse(QtCore.QPointF(float(u), float(v)), 2.6, 2.6)
            else:                                                # one line per column from the smallest to the largest value
                starts = np.unique(np.clip(np.ceil(low - 0.5 + np.arange(field.width()) / per).astype(np.int64) - a, 0, len(part) - 1))
                column = np.clip(((starts + a + 0.5 - low) * per + 1e-6).astype(np.int64), 0, field.width() - 1)
                least, most = np.minimum.reduceat(part, starts), np.maximum.reduceat(part, starts)
                upper, lower = (field.bottom() - np.minimum(v, top) / top * field.height() for v in (most, least))
                over = most > self.limit if self.limit else np.zeros(len(starts), bool)
                groups = {False: [], True: []}
                for at, s, t, bad in zip(column.tolist(), upper.tolist(), lower.tolist(), over.tolist()):
                    groups[bad].append(QtCore.QRectF(field.left() + at, s, 1, max(1.0, t - s)))
                p.setPen(Qt.PenStyle.NoPen)
                for bad, lines in groups.items():
                    p.setBrush(colour("err" if bad else "accent"))
                    p.drawRects(lines) if lines else None
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(colour("err" if self.limit else "warn"))
            for u in np.unique(np.round(field.left() + (np.flatnonzero(part > top) + a + 0.5 - low) * per)):         # higher than the drawing: a small arrow at the top
                p.drawPolygon([QtCore.QPointF(u - 4, field.top() + 6), QtCore.QPointF(u + 4, field.top() + 6), QtCore.QPointF(u, field.top())])
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, False)
            taken = []
            words = []
            for name, role, line in (("limit", "err", Qt.PenStyle.DashLine), ("p99", "warn", Qt.PenStyle.DashLine), ("median", "text", Qt.PenStyle.SolidLine)):
                value = self.limit if name == "limit" else self.lines.get(name)
                if value is None or value > top or "limits" in self.hidden:
                    continue
                height = round(field.bottom() - value / top * field.height())
                p.setPen(QtGui.QPen(colour(role), 1, line))
                p.drawLine(field.left(), height, field.right(), height)
                text = "%s %s" % (tr(name), text_limit(value) if name == "limit" else text_ms(value))
                box = QtCore.QRect(0, 0, letters.horizontalAdvance(text) + 8, letters.height())
                box.moveBottomRight(QtCore.QPoint(field.right(), height - 1))
                words.append((role, text, box, box.width() + 6))
            for role, text, box, step in words:                  # after all lines: none goes through a word
                for place in (box, box.translated(0, box.height() + 2), box.translated(-step, 0), box.translated(-2 * step, 0)):
                    if field.contains(place) and not any(place.intersects(t) for t in taken):
                        taken.append(place)
                        p.fillRect(place, colour("bg0"))
                        p.setPen(colour(role))
                        p.drawText(place, Qt.AlignmentFlag.AlignCenter, text)
                        break

        def top(self):
            """The upper end of the scale: a single very long cycle does not press all others to the ground."""
            most = float(self.samples.max())
            usual = max(self.lines.get("p99") or 0.0, self.lines.get("median") or 0.0) * 1.6
            return max(min(most, usual or most) * 1.1, (self.limit or 0.0) * 1.15, 1e-6)

        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:
                p.drawPixmap(0, 0, self.picture())
                field = self.field()
                if self.mouse is not None and field.left() <= self.mouse.x() <= field.right():
                    p.setPen(colour("text", 170))
                    p.drawLine(self.mouse.x(), field.top(), self.mouse.x(), field.bottom())
                if self.hasFocus():
                    p.setPen(colour("accent_hi"))
                    p.drawRect(self.rect().adjusted(0, 0, -1, -1))
                self.drawn.emit()

        # -- the mouse ------------------------------------------------------------ #
        def under(self, position):
            """Index of the bar (or number of the cycle) that is seen at a position of the mouse, or ``None``."""
            x, y = _middle(self, position, laid=True)
            if self.plot == "cycles":
                index = math.floor(self.value(x))
                return index if 0 <= index < len(self.samples) and QtCore.QRectF(self.field()).contains(x, y) else None
            lanes = self.lanes.get(self.plot)
            row = next((r for r, top, height in self.rows()[0] if top <= y < top + height), None)
            return None if lanes is None or row is None else lanes.find(row, self.value(x - 2), self.value(x + 2))

        def told(self, position):
            """What is under the mouse, in words."""
            index = self.under(position)
            if index is None:
                return ""
            if self.plot == "cycles":
                return "%s: %s" % (tr("run %s") % (index + 1), text_ms(float(self.samples[index])))
            lanes = self.lanes[self.plot]
            parts = [self.called(lanes, index), text_ms(float(lanes.end[index] - lanes.start[index]))]
            if lanes.run[index] >= 0 and self.plot == "steps":
                parts.append(tr("run %s") % (int(lanes.run[index]) + 1))
            part = float(lanes.computing[index])
            if part >= 0:
                parts += ["%s %.0f %%" % (tr("computing"), part * 100), "%s %.0f %%" % (tr("waiting"), 100 - part * 100)]
            return "   ·   ".join(parts)

        def mouseMoveEvent(self, event):
            here = event.position()
            if self._press is not None and event.buttons() & Qt.MouseButton.LeftButton:
                if self._moved or abs(here.x() - self._press[0].x()) > 4:
                    self._moved = True
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)
                    low, high = self._press[1]
                    shift = (here.x() - self._press[0].x()) / self.field().width() * (high - low)
                    self.show_range(low - shift, high - shift)
            self.mouse = here.toPoint()
            self.hovered.emit(self.told(here))
            self.update()

        def leaveEvent(self, _event):
            self.mouse = None
            self.hovered.emit("")
            self.update()

        def mousePressEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton:
                self._press, self._moved = (event.position(), self.range()), False

        def mouseReleaseEvent(self, event):
            if event.button() != Qt.MouseButton.LeftButton or self._press is None:
                return
            press, self._press = self._press, None
            self.unsetCursor()
            if self._moved or self.plot == "cycles":
                return
            index = self.under(press[0])
            if index is None:
                self.picked.emit(None)
                return
            lanes = self.lanes[self.plot]
            kind = KINDS[int(lanes.kind[index])]
            step = next((k for k, at in self.keys.items() if at == lanes.step[index]), None)
            self.picked.emit(step if kind == "compute" else ("phase", kind))

        def mouseDoubleClickEvent(self, _event):
            self._press = None
            self.show_home()

        def wheelEvent(self, event):
            step = event.angleDelta().y() or event.pixelDelta().y()
            if step:
                self.zoom(1.25 ** max(-4.0, min(4.0, step / 120)), self.value(event.position().x()))
            event.accept()

        def keyPressEvent(self, event):
            keys = {Qt.Key.Key_Plus: lambda: self.zoom(1.25), Qt.Key.Key_Equal: lambda: self.zoom(1.25), Qt.Key.Key_Minus: lambda: self.zoom(0.8),
                    Qt.Key.Key_0: self.show_range, Qt.Key.Key_1: self.show_home, Qt.Key.Key_Home: lambda: self.pan(-1e9),
                    Qt.Key.Key_End: lambda: self.pan(1e9), Qt.Key.Key_Escape: lambda: self.picked.emit(None)}
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:      # the arrows alone go through the results of the window
                keys.update({Qt.Key.Key_Left: lambda: self.pan(-0.2), Qt.Key.Key_Right: lambda: self.pan(0.2)})
            action = keys.get(event.key())
            if action is None:
                super().keyPressEvent(event)
            else:
                action()
                event.accept()

    # ----------------------------------------------------------------------- #
    class Model(QtCore.QAbstractTableModel):
        FIELDS = {"Time": "time", "Before": "before", "Change": "change", "Share": "share", "Middle half": "low", "First": "first",
                  "Waiting": "waiting"}

        def __init__(self, parent):
            super().__init__(parent)
            self.rows, self.columns, self.sorted_by = [], [], (None, False)      # the name of the column; downwards?

        def set(self, rows, columns):
            self.beginResetModel()
            self.columns, self.rows = columns, rows
            self._sort()
            self.endResetModel()

        def rowCount(self, parent=QtCore.QModelIndex()):
            return 0 if parent.isValid() else len(self.rows)

        def columnCount(self, parent=QtCore.QModelIndex()):
            return 0 if parent.isValid() else len(self.columns)

        def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
            if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self.columns):
                if role == Qt.ItemDataRole.DisplayRole:
                    return tr(self.columns[section])
                if role == Qt.ItemDataRole.TextAlignmentRole:
                    return Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if section else Qt.AlignmentFlag.AlignLeft)
            return None

        def text(self, row, column):
            name = self.columns[column]
            if name == "Step":
                return row["name"]
            value = row.get(self.FIELDS[name])
            if value is None:
                return ""
            if name == "Middle half":
                low, high = text_ms(value), text_ms(row["high"])
                return "%s – %s" % (low.split(" ")[0] if low.split(" ")[1:] == high.split(" ")[1:] else low, high)
            return text_ms(value) if name in ("Time", "Before", "First") else {
                "Change": "%+.1f %%", "Share": "%.1f %%", "Waiting": "%.0f %%"}[name] % (value * 100)

        def data(self, index, role=Qt.ItemDataRole.DisplayRole):
            if not index.isValid():
                return None
            row, name = self.rows[index.row()], self.columns[index.column()]
            if role == Qt.ItemDataRole.DisplayRole:
                return self.text(row, index.column())
            if role == Qt.ItemDataRole.ToolTipRole and name == "Step":
                return row["name"]
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if index.column() else Qt.AlignmentFlag.AlignLeft)
            if role == Qt.ItemDataRole.ForegroundRole:
                if row.get("slowest") and name in ("Step", "Time", "Share"):
                    return colour("warn")
                if name == "Change" and row.get("verdict") in ("faster", "slower"):
                    return colour("ok" if row["verdict"] == "faster" else "err")
                if row["key"][0] == "phase" and not row.get("bold"):
                    return colour("muted")
            if role == Qt.ItemDataRole.FontRole and row.get("bold"):
                font = QtGui.QFont(self.parent().font())
                font.setBold(True)
                return font
            return None

        def _sort(self):
            name, down = self.sorted_by
            field = self.FIELDS.get(name) if name in self.columns else None
            self.rows.sort(key=lambda r: r["order"])
            if name == "Step":
                self.rows.sort(key=lambda r: r["name"].casefold(), reverse=down)
            elif field:                                          # what has no value comes last, whatever the direction
                self.rows.sort(key=lambda r: (r.get(field) is None, (-1 if down else 1) * (r.get(field) or 0.0)))

        def sort(self, column, order=Qt.SortOrder.AscendingOrder):
            self.layoutAboutToBeChanged.emit()
            old = self.persistentIndexList()
            keys = [self.rows[i.row()]["key"] for i in old]
            self.sorted_by = (self.columns[column] if 0 <= column < len(self.columns) else None), order == Qt.SortOrder.DescendingOrder
            self._sort()
            where = {row["key"]: n for n, row in enumerate(self.rows)}
            self.changePersistentIndexList(old, [self.index(where[k], i.column()) for k, i in zip(keys, old)])
            self.layoutChanged.emit()

    class Table(QtWidgets.QTableView):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setModel(Model(self))
            self.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
            self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
            self.setShowGrid(False)
            self.setWordWrap(False)
            self.setTabKeyNavigation(False)
            self.setCornerButtonEnabled(False)
            self.setStyleSheet(studio_theme.fill(
                "QTableView {{ background: {bg1}; border: none; border-top: 1px solid {line}; border-radius: 0; padding: 0; }}"
                "QTableView:focus {{ border-top: 1px solid {accent_hi}; }} QTableView::item {{ padding: 0px 6px; }} QHeaderView::section {{ padding: 0px 6px; }}"))
            self.ensurePolished()
            side, head = self.verticalHeader(), self.horizontalHeader()
            side.hide()
            side.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Fixed)
            side.setMinimumSectionSize(16)
            side.setDefaultSectionSize(self.fontMetrics().height() + 5)
            head.setHighlightSections(False)
            head.setFixedHeight(self.fontMetrics().height() + 9)
            head.setMinimumSectionSize(30)
            head.setSortIndicatorClearable(True)                 # a third click: the order of the processing again
            head.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
            self.setSortingEnabled(True)
            self.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.setMinimumHeight(66)

        def show_rows(self, rows, columns):
            """New rows; the sorting goes with its column, also when that one has another place now."""
            model = self.model()
            model.set(rows, columns)
            name, down = model.sorted_by
            head = self.horizontalHeader()
            head.blockSignals(True)
            head.setSortIndicator(columns.index(name) if name in columns else -1, Qt.SortOrder.DescendingOrder if down else Qt.SortOrder.AscendingOrder)
            head.blockSignals(False)
            self.fit_columns()

        def fit_columns(self):
            """Every column as wide as its words; the names get the rest, but never less than they need up to 170 pixels."""
            model, letters = self.model(), self.fontMetrics()
            bold = QtGui.QFont(self.font())
            bold.setBold(True)
            strong, rest, some = QtGui.QFontMetrics(bold), 0, model.rows[:200]
            for column in range(1, model.columnCount()):
                wide = max([letters.horizontalAdvance(tr(model.columns[column])) + 18] +
                           [(strong if r.get("bold") else letters).horizontalAdvance(model.text(r, column)) for r in some]) + 28
                self.setColumnWidth(column, wide)
                rest += wide
            if model.columnCount():
                longest = max([strong.horizontalAdvance(r["name"]) for r in some], default=0) + 18
                self.setColumnWidth(0, max(min(longest, 170), self.viewport().width() - rest))

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.fit_columns()

        def keyPressEvent(self, event):
            if event.key() == Qt.Key.Key_Escape:
                self.clearSelection()
                self.setCurrentIndex(QtCore.QModelIndex())
            else:
                super().keyPressEvent(event)

    # ----------------------------------------------------------------------- #
    def icon(name):
        from fullseye_view_widget import icon as of_windows
        if name != "bars":
            return of_windows(QtGui, QtCore, name)
        pixmap = QtGui.QPixmap(80, 80)
        pixmap.fill(Qt.GlobalColor.transparent)
        with QtGui.QPainter(pixmap) as p:
            for x, y, wide in ((16, 18, 24), (28, 36, 36), (48, 54, 18)):
                p.fillRect(x, y, wide, 9, colour("text"))
        pixmap.setDevicePixelRatio(2)
        return QtGui.QIcon(pixmap)

    class TimingPane(Overlays, QtWidgets.QWidget):
        """The pane for times; the methods are those of ``fullseye_view_service.PANE``."""

        kind = "timing"
        COPIES = ("table", "step", "picture")
        painted = QtCore.Signal(int)
        status = QtCore.Signal(str)
        view_changed = QtCore.Signal()
        said = QtCore.Signal(str)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.serial, self.item, self.numbers, self.arrays, self.file_name = 0, None, None, {}, "timing.png"
            self.comparison, self.plots, self._quiet, self.actions_by_name = None, ["steps"], False, {}
            for name, words, picture, run, keys in (
                    ("home", "Show the computation", "actual", lambda: self.chart.show_home(), ("Ctrl+Alt+1",)),
                    ("fit", "Show everything", "fit", lambda: self.chart.show_range(), ("Ctrl+0",)),
                    ("zoom_in", "Zoom in", "zin", lambda: self.chart.zoom(1.6), ("Ctrl+=", "Ctrl++")),
                    ("zoom_out", "Zoom out", "zout", lambda: self.chart.zoom(1 / 1.6), ("Ctrl+-",)),
                    ("next", "Next drawing", "bars", self.next_plot, ("Ctrl+T",)),
                    ("copy", "Copy table", "copy", lambda: self._try(self.copy, "table"), ("Ctrl+C",)),
                    ("copy_step", "Copy selected step", None, lambda: self._try(self.copy, "step"), ()),
                    ("copy_picture", "Copy as picture", None, lambda: self._try(self.copy, "picture"), ("Ctrl+Shift+C",)),
                    ("save", "Save…", "save", self.save_dialog, ("Ctrl+S",))):
                action = QtGui.QAction(tr(words), self)
                action.setToolTip(tr(words) + (" (%s)" % keys[0] if keys else ""))
                if picture:
                    action.setIcon(icon(picture))
                if keys:
                    action.setShortcuts([QtGui.QKeySequence(k) for k in keys])
                action.triggered.connect(lambda _checked=False, r=run: r())
                self.addAction(action)
                self.actions_by_name[name] = action
            action = self.actions_by_name["every"] = QtGui.QAction(tr("One run over the limit fails"), self, checkable=True, enabled=False)
            action.triggered.connect(lambda on: self._try(self.command, "rule %s" % ("every" if on else "p99")))
            count = len(self.tool_actions())
            self.head = Headline(self, 6 + 6 + 24 * count + 2 * (count - 1) + 12)     # the buttons lie beside the number, not over it
            self.chart, self.table = Chart(self), Table(self)
            self.halves = QtWidgets.QSplitter(Qt.Orientation.Vertical, self)
            self.halves.addWidget(self.chart)
            self.halves.addWidget(self.table)
            self.halves.setChildrenCollapsible(False)
            self.moved = False                                   # has the person moved the border?
            self.halves.splitterMoved.connect(lambda *_: setattr(self, "moved", True))
            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            layout.addWidget(self.head)
            layout.addWidget(self.halves, 1)
            self.setFocusProxy(self.chart)
            self.note = QtCore.QTimer(self, singleShot=True, interval=2000)
            self.note.timeout.connect(lambda: self._hover(""))
            self.chart.drawn.connect(lambda: self.painted.emit(self.serial))
            self.chart.hovered.connect(self._hover)
            self.chart.picked.connect(self.select)
            self.chart.changed.connect(self.view_changed)
            self.table.selectionModel().selectionChanged.connect(lambda *_: self._row_chosen())

        # -- content ------------------------------------------------------------- #
        def set_content(self, item, serial, keep=True):
            try:
                data, parts, lanes, home = self._read(item)
            except (KeyError, TypeError, ValueError, IndexError, AttributeError) as exc:
                raise ValueError("this timing cannot be shown: %s" % (
                    exc if type(exc) is ValueError else "damaged data (%s)" % type(exc).__name__)) from None
            chart, old = self.chart, self.numbers
            was, plot, part, seen, key = chart.mode(), chart.plot, chart.range(), chart.whole(), chart.chosen
            origin = chart.origin if plot == "steps" else 0.0
            same = old is not None and keep and [s["name"] for s in old["steps"]] == [s["name"] for s in data["steps"]] and (
                bool(old.get("cycles")) == bool(data.get("cycles")))
            self.serial, self.item, self.numbers, self.arrays = serial, item, data, parts
            self.comparison = item["meta"].get("comparison")
            chart.lanes, chart.home, chart.samples, chart.ranges = lanes, home and home[:2], parts["now"]["samples"], {}
            chart.origin = home[2] if home else 0.0
            found = data.get("cycles") or data["compute"]
            chart.lines = {k: found.get(k) for k in ("median", "p99")}
            chart.limit = (data.get("limit") or {}).get("ms")
            rows = table_rows(data, self.comparison)
            chart.keys = {row["key"]: row["order"] for row in rows if row["key"][0] == "step"}
            self.plots = [p for p in PLOTS if p in lanes or p == "cycles" and len(chart.samples) > 1] or ["steps"]
            if same and plot in self.plots:
                chart.plot = plot
                first, last = chart.whole()
                if was == "free" and 0.1 < (last - first) / max(1e-9, seen[1] - seen[0]) < 10:
                    shift = chart.origin - origin if plot == "steps" else 0.0      # the same part of the computation, wherever it is now
                    chart.show_range(part[0] + shift, part[1] + shift)
                elif was != "fit":
                    chart.show_home()
            else:
                chart.plot = "compare" if "compare" in self.plots else "cycles" if data.get("cycles") else self.plots[0]
                chart.show_home()
            self.actions_by_name["next"].setEnabled(len(self.plots) > 1)
            self.actions_by_name["every"].setEnabled(bool(data.get("limit")))
            self.actions_by_name["every"].setChecked((data.get("limit") or {}).get("rule") == "every")
            columns = ["Step", "Time"] + (["Before", "Change"] if self.comparison else [])
            if data["steps"] or not data.get("cycles"):
                columns += ["Share", "Middle half", "First", "Waiting"]
            self._quiet = True
            self.table.show_rows(rows, columns)
            self._quiet = False
            self._headline()
            self.select(key)
            chart.forget()
            self._halve()

        def _halve(self):
            """The table gets what its rows need, at most the larger half; the person can move the border."""
            chart, table = self.chart, self.table
            chart.setMinimumSize(120, chart.least())
            if not self.moved:
                room = self.halves.height() - self.halves.handleWidth()
                need = table.horizontalHeader().height() + table.verticalHeader().defaultSectionSize() * table.model().rowCount() + 20
                low = min(need, max(66, room * 55 // 100, room - 260))
                if low < need:                                   # no row is cut in half
                    line = table.verticalHeader().defaultSectionSize()
                    side = table.verticalScrollBar().sizeHint().width()
                    bar = table.horizontalHeader().length() > table.width() - side      # asked of the columns: the bar itself may come later
                    edge = table.horizontalHeader().height() + 1 + (table.horizontalScrollBar().sizeHint().height() if bar else 0)
                    count = max(2, (low - edge) // line)
                    low = edge + count * line
                self.halves.setSizes([max(chart.least(), room - low), low])

        def resizeEvent(self, event):
            super().resizeEvent(event)
            QtCore.QTimer.singleShot(0, self, self._halve)

        def _read(self, item):
            meta, parts = item["meta"], {}
            for who in ("now", "before"):
                if who in meta:
                    parts[who] = {**{k: np.empty(0) for k in ("samples", "start", "end", "computing")},
                                  **{k: np.empty(0, np.int32) for k in ("name", "lane", "run", "kind", "step")}}
            for (who, key), array in zip(meta["parts"], item["arrays"]):
                parts[who][key] = np.asarray(array)
            for who, part in parts.items():
                part["samples"] = part["samples"][np.isfinite(part["samples"]) & (part["samples"] >= 0)]
                if part["start"].size:
                    if any(part[k].shape != part["start"].shape for k in ("end", "name", "lane", "run", "kind", "computing", "step")):
                        raise ValueError("the bars do not have the same number of values")
                    if not (np.isfinite(part["start"]).all() and np.isfinite(part["end"]).all()):
                        raise ValueError("a bar has no finite time")
                    if min(part["name"].min(), part["kind"].min()) < 0 or part["name"].max() >= len(meta[who]["names"]) or part["kind"].max() >= len(KINDS):
                        raise ValueError("a bar has no name or kind")
            data = Report.load(dict(meta["now"]["data"], fullseye_timing=FORMAT)).data
            lanes, home, now = {}, None, parts["now"]
            if now["start"].size:
                threads, lane = np.unique(now["lane"], return_inverse=True)
                run = typical_run(now, data)
                if run:
                    margin = max(1e-5, (run[1] - run[0]) * 0.01)
                    home = run[0] - margin, run[1] + margin, run[0]
                lanes["steps"] = Lanes(now["start"], now["end"], now["name"], now["kind"], lane, now["run"], now["computing"],
                                       now["step"], now["step"] == slowest(data["steps"]), meta["now"]["names"], [tr("thread %s") % (n + 1) for n in range(len(threads))])
                if run and "before" in parts:
                    lanes.update(self._side_by_side(parts, meta, run, data))
            return data, parts, lanes, home

        @staticmethod
        def _side_by_side(parts, meta, run, data):
            """The typical run of now and of before, both from 0, on one scale."""
            before = Report.load(dict(meta["before"]["data"], fullseye_timing=FORMAT)).data
            other = typical_run(parts["before"], before)
            if other is None:
                return {}
            names = list(dict.fromkeys([*meta["now"]["names"], *meta["before"]["names"]]))
            pieces, places = [], {k[1:]: at for k, at in step_keys(data["steps"])}
            for row, (who, (low, _high, count)) in enumerate((("now", run), ("before", other))):
                part = parts[who]
                steps = (before if row else data)["steps"]
                partner = np.array([places.get(k[1:], -1) for k, _at in step_keys(steps)] + [-1])      # the row of this name in the table
                mask, place = part["run"] == count, np.array([names.index(n) for n in meta[who]["names"]])
                pieces.append((part["start"][mask] - low, part["end"][mask] - low, place[part["name"][mask]], part["kind"][mask],
                               np.full(mask.sum(), row), part["run"][mask], part["computing"][mask],
                               partner[part["step"][mask]], part["step"][mask] == slowest(steps)))
            return {"compare": Lanes(*(np.concatenate(c) for c in zip(*pieces)), names, [tr("this run"), tr("earlier run")])}

        def _headline(self):
            d, badge, facts = self.numbers, None, []
            c, cycles, limit, picture = d["compute"], d.get("cycles"), d.get("limit"), d["picture"]
            if cycles:
                big, how = text_ms(cycles["mean"]), tr("mean of %s cycles") % cycles["runs"]
            else:
                ms, cold = shown_ms(c)
                big = text_ms(ms)
                how = "" if ms is None else tr("first run, cold: not the speed") if cold else (
                    tr("one run") if c["runs"] == 1 else tr("median of %s runs") % c["runs"])
            if self.comparison:
                verdict, ratio = self.comparison.get("verdict"), number(self.comparison.get("ratio"))
                if verdict in ("faster", "slower") and ratio:
                    how = tr("%%s × %s than before" % verdict) % ("%.2f" % (ratio if verdict == "faster" else 1 / ratio))
                else:
                    how = tr("no clear difference" if verdict == "same" else "too few runs to compare")
                if self.comparison.get("differs"):
                    facts.append(tr("different: %s") % ", ".join(tr(str(w)) for w in self.comparison["differs"]))
            if limit:
                badge = tr("limit %s: pass" if limit["pass"] else "limit %s: fail") % text_limit(limit["ms"]), limit["pass"]
                if number(limit.get("value")) is not None:       # what was compared with the limit, and by which rule
                    every = limit.get("rule") == "every" or limit["runs"] < 100
                    facts.append(tr("every run must keep it (longest %s)" if every else "99 % of the runs must keep it (p99 %s)").replace(
                        "%s", text_ms(limit["value"])))
                if limit["over"]:
                    facts.append(tr("%s of %s over") % (limit["over"], limit["runs"]))
            if cycles and cycles["pictures_per_second"]:
                facts.append(tr("%s pictures/s") % ("%.3g" % cycles["pictures_per_second"]))
            if picture:
                facts.append("%d × %d %s" % (picture["width"], picture["height"], picture["type"]))
            if d["megapixels_per_second"]:
                facts.append(tr("%s MP/s") % ("%.3g" % d["megapixels_per_second"]))
            facts.append(d["machine"]["device"].upper())
            if d["machine"]["busy_cpus"]:
                facts.append(tr("%s threads busy") % ("%.1f" % d["machine"]["busy_cpus"]))
            self.head.legend = bool((self.arrays["now"]["computing"] >= 0).any())
            self.head.set(big, how, "   ·   ".join(facts), badge)

        # -- selection ----------------------------------------------------------- #
        def select(self, key):
            """The same row in the table and in the drawing; none when *key* is not there."""
            row = next((i for i, r in enumerate(self.table.model().rows) if r["key"] == key), None) if key else None
            self._quiet = True
            if row is None:
                self.table.clearSelection()
                self.table.setCurrentIndex(QtCore.QModelIndex())
            else:
                self.table.selectRow(row)
                self.table.scrollTo(self.table.model().index(row, 0))
            self._quiet = False
            self.chart.chosen = key if row is not None else None
            self.chart.update()
            self._hover("")

        def _row_chosen(self):
            if not self._quiet:
                rows = self.table.selectionModel().selectedRows()
                self.chart.chosen = self.table.model().rows[rows[0].row()]["key"] if rows else None
                self.chart.update()
                self._hover("")

        def _chosen_row(self):
            return next((r for r in self.table.model().rows if r["key"] == self.chart.chosen), None)

        def next_plot(self):
            if len(self.plots) > 1:
                self.chart.plot = self.plots[(self.plots.index(self.chart.plot) + 1) % len(self.plots)]
                self.chart.show_home() if self.chart.plot not in self.chart.ranges else self.chart.forget()

        def _hover(self, text):
            if not text:
                if self.note.isActive():
                    return
                row = self._chosen_row()
                text = "%s: %s" % (row["name"], text_ms(row["time"])) if row else "   ·   ".join(filter(None, (self.head.big, self.head.how)))
            self.note.stop()
            self.status.emit(text)

        def _tell(self, text):
            """A note in the status line, where it covers nothing."""
            self.note.start()
            self.status.emit(text)

        def _try(self, run, *more):
            try:
                self._tell(run(*more))
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self._tell(tr("not possible: %s") % (str(exc) or type(exc).__name__))

        # -- what every pane offers ---------------------------------------------- #
        def describe(self):
            return {} if self.item is None else {"type": "timing", "note": str(self.item["meta"].get("note") or "")}

        def view(self):
            if self.item is None:
                return {}
            (low, high), (first, last) = self.chart.range(), self.chart.whole()
            return {"zoom": round((last - first) / (high - low), 3), "mode": self.chart.mode(), "area": [round(low, 3), 0, round(high - low, 3), 0]}

        def set_view(self, zoom=None, at=None, area=None):
            """The same words as for pictures; ``area`` is start, 0, length, 0 in milliseconds and ``at`` milliseconds, 0."""
            from fullseye_view_widget import _numbers, _zoom
            chart = self.chart
            if area is not None:
                box = _numbers(area, 4, "area is start, 0, length, 0 in milliseconds of the run")
                if box[2] <= 0:
                    raise ValueError("the length of the area must be above 0 milliseconds")
                chart.show_range(box[0], box[0] + box[2])
            if zoom is not None:
                scale = _zoom(zoom)
                if scale == "fit":
                    chart.show_range()
                elif scale == "1:1":
                    chart.show_home()
                else:
                    (low, high), (first, last) = chart.range(), chart.whole()
                    chart.zoom(scale[0] if isinstance(scale, tuple) else scale * (high - low) / (last - first))
            if at is not None:
                point = _numbers(at, 2, "at is milliseconds, 0")
                low, high = chart.range()
                chart.show_range(point[0] - (high - low) / 2, point[0] + (high - low) / 2)

        @staticmethod
        def thumbnail(item, width, height):
            """Small stairs of the steps, or dots for the cycles."""
            image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
            image.fill(colour("bg0"))
            steps = item["meta"]["now"]["data"].get("steps") or []
            with QtGui.QPainter(image) as p:
                if steps:
                    at, rise = 4.0, (height - 12) / min(40, len(steps))
                    for index, step in enumerate(steps[:40]):
                        wide = (width - 8) * float(step.get("share") or 0)
                        p.fillRect(QtCore.QRectF(at, 6 + index * rise, max(1.0, wide), max(2.0, min(rise - 1, 9))),
                                   colour("warn" if step.get("slowest") else "accent"))
                        at += wide
                for (who, key), array in zip(item["meta"]["parts"], item["arrays"]):
                    if not steps and (who, key) == ("now", "samples"):
                        values = np.asarray(array)[-(width - 8):]
                        for x, y in enumerate(values / (float(values.max()) or 1.0) * (height - 10)):
                            p.fillRect(4 + x, height - 5 - int(y), 2, 2, colour("accent"))
            return image

        def tool_actions(self):
            return [self.actions_by_name[k] for k in ("home", "fit", "zoom_in", "zoom_out", "next", "copy", "save")]

        def menu_actions(self):
            a = self.actions_by_name
            a["copy_step"].setEnabled(self.chart.chosen is not None)
            return [a["home"], a["fit"], a["zoom_in"], a["zoom_out"], a["next"], None, a["every"], None, a["copy"], a["copy_step"], a["copy_picture"], None, a["save"]]

        COMMANDS = "limit TIME (20ms), limit none, rule every (one run over the limit fails), rule p99 (99 % of the runs keep it), plot, state"

        def command(self, text):
            """What the mouse can do with the limit, as text. Several commands with ``;`` between them."""
            if self.item is None:
                raise ValueError("the window is empty")
            text = text if isinstance(text, str) else " ".join(map(str, text if isinstance(text, (list, tuple)) else ()))
            parts = [p.split() for p in text.split(";") if p.strip()]
            if not parts:
                raise ValueError("what? %s" % self.COMMANDS)
            old = self.numbers.get("limit") or {}
            limit, rule, plots = old.get("ms"), old.get("rule"), 0
            for words in parts:
                word, value = words[0].lower(), "".join(words[1:])
                if word == "limit" and value:
                    limit = None if value.lower() in ("none", "off") else parse_limit(value)
                elif word == "rule" and value:
                    rule = parse_rule(value)
                    if limit is None:
                        raise ValueError("a rule needs a limit first: limit 20ms")
                elif word == "plot" and not value:
                    plots += 1
                elif word != "state" or value:
                    raise ValueError("%r is no command here. Known: %s" % (" ".join(words)[:60], self.COMMANDS))
            if (limit, rule) != (old.get("ms"), old.get("rule")):
                judged = self.report().judged(limit, rule).data["limit"]
                now = dict(self.item["meta"]["now"], data=dict(self.item["meta"]["now"]["data"], limit=judged))
                self.set_content(dict(self.item, meta=dict(self.item["meta"], now=now)), self.serial)
            for _ in range(plots):
                self.next_plot()
            return self.report().line()[6:]

        def data(self):
            """The single runs in milliseconds."""
            if self.item is None:
                return []
            samples = self.arrays["now"]["samples"]
            return [samples if samples.size else np.array([shown_ms(self.numbers["compute"])[0] or 0.0])]

        def marked(self):
            row = self._chosen_row()
            return None if row is None else {"value": "%s: %s" % (row["name"], text_ms(row["time"]))}

        def cells(self, only=None):
            """The table as rows of text, sorted as it is now; *only*: the key of one row."""
            model = self.table.model()
            return [[tr(c) for c in model.columns]] + [[model.text(r, c) for c in range(len(model.columns))]
                                                       for r in model.rows if only is None or r["key"] == only]

        # -- what lies over the bars -------------------------------------------------- #
        def present(self):
            chart = self.chart
            if self.item is None:
                return ()
            lines = chart.plot == "cycles" and (chart.limit or any(v is not None for v in chart.lines.values()))
            return [name for name, there in (("legend", self.head.legend and self.head.fits), ("limits", lines), ("selection", chart.chosen is not None)) if there]

        def overlays_changed(self):
            self.chart.hidden = self.head.hidden = self.hidden
            self.chart._kept = None, None
            self.chart.update()
            self.head.update()

        def image(self):
            """The whole pane without buttons and mouse."""
            tools = [w for w in self.findChildren(QtWidgets.QWidget, "view_tools") if not w.isHidden()]
            mouse, room = self.chart.mouse, self.head.room
            self.chart.mouse, self.head.room = None, 10
            try:
                for one in tools:
                    one.hide()
                return _grab_picture(self).toImage()
            finally:
                self.chart.mouse, self.head.room = mouse, room
                for one in tools:
                    one.show()

        def copy(self, what=None):
            from fullseye_view_widget import to_clipboard
            what = what or "table"
            if self.item is None:
                raise ValueError("the window is empty")
            if what not in self.COPIES:
                raise ValueError("copy takes table, step or picture, not %r" % (what,))
            if what == "step" and self.chart.chosen is None:
                raise ValueError(tr("no step is selected"))
            picture = self.image() if what == "picture" else None
            rows = self.cells(self.chart.chosen if what == "step" else None)

            def content():
                import html
                data = QtCore.QMimeData()
                if picture is not None:
                    data.setImageData(picture)
                else:                                            # what a table gives everywhere: tabs for a sheet, HTML for a document
                    data.setText("".join("\t".join(" ".join(c.split()) for c in row) + "\n" for row in rows))
                    data.setHtml("<table>%s</table>" % "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % html.escape(c) for c in row) for row in rows))
                return data
            to_clipboard(QtGui, content)
            return self.without(tr("copied")) if what == "picture" else tr("copied")

        def report(self):
            """The report as it came, for a file."""
            meta, now = self.item["meta"]["now"], self.arrays["now"]
            trace = {k: now[k].tolist() for k in ("start", "end", "name", "lane", "kind", "run", "computing", "step")}
            return Report(dict(meta["data"], fullseye_timing=FORMAT), {**trace, "names": meta["names"], "lanes": meta["lanes"]}, now["samples"].tolist())

        def save(self, path):
            if self.item is None:
                raise ValueError("the window is empty")
            path = os.path.abspath(os.fspath(path))
            end = os.path.splitext(path)[1].lower()
            if not os.path.isdir(os.path.dirname(path)):
                raise FileNotFoundError("no folder %s" % os.path.dirname(path))
            if end in (".png", ""):
                picture = self.image()

                def paint(temporary):
                    if not picture.save(temporary, "PNG"):
                        raise OSError("%s cannot be written" % path)
                write_output(path, paint)
                return
            if end == ".json":
                text = json.dumps(self.report().as_dict(True), ensure_ascii=False, allow_nan=False)
            elif end in (".csv", ".tsv"):
                import csv
                import io
                space = io.StringIO()
                csv.writer(space, delimiter="," if end == ".csv" else "\t", lineterminator="\n").writerows(self.cells())
                text = "\ufeff" + space.getvalue()               # the mark lets Excel read Japanese
            else:
                raise ValueError("%s is not a format for times: use .png, .csv, .tsv or .timing.json" % end)

            def write(temporary):
                with open(temporary, "wb") as file:
                    file.write(text.encode("utf-8"))
            write_output(path, write)

        def release(self):
            self.note.stop()
            self.item, self.arrays, self.chart.lanes, self.chart.samples = None, {}, {}, np.empty(0)

        def save_dialog(self):
            """Ask for a file name without blocking the viewer."""
            dialog = QtWidgets.QFileDialog(self.window(), tr("Save…").rstrip("…"), os.path.splitext(self.file_name)[0] + ".png",
                                           "PNG (*.png);;CSV (*.csv);;JSON (*.timing.json)")
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("png")
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.fileSelected.connect(lambda path: self._try(lambda: self.save(path) or self.saved(tr("saved: %s") % os.path.basename(path), path)))
            self.dialog = dialog
            dialog.open()

    return TimingPane
