# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Times in the picture window: the text for the status line and the row with the shares of the steps. Qt is handed in by the caller.

The row is one text line high. It shows the shares of the steps as a thin bar (the slowest one marked and named), or the numbers of live
processing, or, while something long is running, the time that has passed, the step and - only when it is known - the time left.
"""
from __future__ import annotations

import os

import studio_theme
import fullseye_view_tips as tips

from fullseye_time import number, text_limit, text_ms, wire
from fullseye_time_words import LANGUAGES, tr as _tr
from fullseye_view_paint import _guard_paint

#: "on request": megapixels per second in the status line (menu, ``--mps`` or ``FULLSEYE_TIME=mps``)
state = {"rate": os.environ.get("FULLSEYE_TIME", "").strip().lower() == "mps", "language": None}


def language():
    """That of the windows; French, which their table does not have, is taken from ``FULLSEYE_LANG`` or the system."""
    if state["language"] is None:
        code = os.environ.get("FULLSEYE_LANG", "").strip().lower().replace("-", "_").split("_")[0]
        if code != "fr":
            from fullseye_view_widget import language as of_windows
            code = of_windows()
            if code == "en" and not os.environ.get("FULLSEYE_LANG"):
                from PySide6 import QtCore
                code = "fr" if QtCore.QLocale.system().name().startswith("fr") else code
        state["language"] = code if code in LANGUAGES else "en"
    return state["language"]


def tr(text):
    return _tr(text, language())


def time_text(timing):
    """``12.4 ms`` for the status line; with the rate, the pictures per second and the limit where there are any."""
    t = wire(timing)
    if t is None:
        return ""
    parts = []
    if t["ms"] is not None:
        parts.append(tr("first run %s") % text_ms(t["ms"]) if t["first"] else text_ms(t["ms"]))
        if (t["rate"] or state["rate"]) and t["megapixels"] and t["ms"] and not t["first"]:
            parts.append(tr("%s MP/s") % ("%.3g" % (t["megapixels"] / t["ms"] * 1000)))
    cycle = t.get("cycle")
    if cycle and cycle["pictures_per_second"]:
        parts.append(tr("%s pictures/s") % ("%.3g" % cycle["pictures_per_second"]))
    limit = t.get("limit")
    if limit:
        parts.append(tr("limit %s: pass" if limit["pass"] else "limit %s: fail") % text_limit(limit["ms"]))
    return "   ·   ".join(parts)


def step_text(timing):
    """The own time of a step, for the line under its small picture."""
    t = wire(timing)
    return text_ms(t["ms"]) if t and t["ms"] is not None else ""


def rate_action(pane, QtGui):
    """The entry "Show megapixels per second" for the right-click menu of a picture."""
    action = QtGui.QAction(tr("Show megapixels per second"), pane, checkable=True, checked=state["rate"])

    def turn(on):
        state["rate"] = on
        pane._view_changed()
    action.toggled.connect(turn)
    return action


_classes = {}


def row_class(QtWidgets, QtGui, QtCore):
    """The class of the row (built once per process)."""
    if "row" in _classes:
        return _classes["row"]
    Qt = QtCore.Qt

    class TimeRow(QtWidgets.QWidget):
        chosen = QtCore.Signal(int)                              # a click on a step: its index

        def __init__(self, parent=None):
            super().__init__(parent)
            self.timing, self.step, self.work, self.alive = None, None, None, None
            self._since = QtCore.QElapsedTimer()
            self._timer = QtCore.QTimer(self, interval=100)
            self._timer.timeout.connect(self._tick)
            self._ticks = 0
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setMouseTracking(True)
            self.ensurePolished()
            self.setFixedHeight(self.fontMetrics().height() + 8)
            self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
            self.hide()

        # -- content ------------------------------------------------------------ #
        def set(self, timing, step=None):
            self.timing = wire(timing) if timing else None
            self.step = step
            self._look()

        def busy(self, facts, alive=None):
            """``{"elapsed": seconds, "step": name, "number": 2, "of": 5, "left": seconds}``; ``{"done": True}`` ends it. *alive()* is asked
            every second: a program that has died counts no more."""
            if facts.get("done") or number(facts.get("elapsed")) is None:
                self.work = None
                self._timer.stop()
            else:
                self.work = {"elapsed": number(facts["elapsed"]), "step": str(facts.get("step") or "")[:80], "left": number(facts.get("left")),
                             "number": int(number(facts.get("number")) or 0), "of": int(number(facts.get("of")) or 0)}
                self.alive = alive
                self._since.start()
                self._timer.start()
            self._look()

        def _look(self):
            t = self.timing
            self.setVisible(bool(self.work or t and (len(t["steps"]) > 1 or "cycle" in t)))
            self.setAccessibleName(self.text())
            self.setToolTip("")
            self.update()

        def _tick(self):
            self._ticks += 1
            if self._ticks % 10 == 0 and self.alive is not None and not self.alive():
                self.busy({"done": True})
            self.update()

        def text(self):
            if self.work:
                w, passed = self.work, self._since.elapsed() / 1000
                parts = [tr("running %s") % _seconds(w["elapsed"] + passed)]
                if w["number"] and w["of"]:
                    parts.append(tr("step %s of %s: %s") % (w["number"], w["of"], w["step"]))
                elif w["step"]:
                    parts.append(w["step"])
                if w["left"] is not None:
                    parts.append(tr("about %s left") % _seconds(max(0.0, w["left"] - passed)))
                return "   ·   ".join(parts)
            t = self.timing
            if not t:
                return ""
            if "cycle" in t:
                c = t["cycle"]
                return "   ".join("%s %s" % (tr(k), text_ms(c[k])) for k in ("min", "mean", "max", "p99", "jitter") if c[k] is not None)
            known = [(ms, name) for name, ms in t["steps"] if ms is not None]
            if not known:
                return ""
            total, (most, name) = sum(ms for ms, _ in known), max(known)
            words = tr("all steps %s") % text_ms(total)
            if t["first"]:
                words = tr("first run %s") % text_ms(total)
            return "%s   ·   %s" % (words, tr("slowest: %s %s %%") % (name, round(100 * most / total) if total else 0))

        # -- drawing ------------------------------------------------------------ #
        def _layout(self):
            """``(rectangle of the bar, rectangle of the text)``: the text gets what it needs, at most 70 % of a row with a bar."""
            area = QtCore.QRect(8, 0, max(0, self.width() - 16), self.height())
            bars = self._pieces()
            need = self.fontMetrics().horizontalAdvance(self.text()) + 2
            if not bars:
                return QtCore.QRect(), area
            need = min(need, area.width() * 7 // 10)
            bar = QtCore.QRect(area.left(), self.height() // 2 - 4, area.width() - need - 10, 8)
            return bar, QtCore.QRect(area.right() - need + 1, 0, need, area.height())

        def _pieces(self):
            """``[(share, index), ...]``"""
            if self.work:
                return [(1 / self.work["of"], i) for i in range(self.work["of"])] if 0 < self.work["of"] <= 64 else []
            t = self.timing
            if not t or "cycle" in t:
                return []
            total = sum(ms or 0 for _, ms in t["steps"])
            return [((ms or 0) / total, i) for i, (_, ms) in enumerate(t["steps"])] if total else []

        def _places(self):
            bar, at, result = self._layout()[0], 0.0, []
            for share, index in self._pieces():
                left, at = round(at * bar.width()), at + share
                result.append((index, QtCore.QRect(bar.left() + left, bar.top(), max(1, round(at * bar.width()) - left), bar.height())))
            return result

        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:
                p.fillRect(self.rect(), QtGui.QColor(studio_theme.colour("chrome")))
                p.fillRect(0, 0, self.width(), 1, QtGui.QColor(studio_theme.colour("line")))
                places, (_bar, words) = self._places(), self._layout()
                accent, warn = QtGui.QColor(studio_theme.colour("accent")), QtGui.QColor(studio_theme.colour("warn"))
                slow = None
                if not self.work and places:
                    slow = max(range(len(self.timing["steps"])), key=lambda i: self.timing["steps"][i][1] or 0)
                for index, place in places:
                    colour = QtGui.QColor(warn if index == slow else accent)
                    if self.work:
                        colour.setAlpha(255 if index < self.work["number"] - 1 else 140 if index == self.work["number"] - 1 else 40)
                    elif index != slow and index % 2:
                        colour.setAlpha(130)
                    gap = 1 if place.width() > 3 else 0
                    p.fillRect(place.adjusted(0, 0, -gap, 0), colour)
                    if index == self.step and not self.work:         # the step whose picture is in the window
                        p.fillRect(place.adjusted(0, place.height() + 1, -gap, 3), QtGui.QColor(studio_theme.colour("text")))
                p.setPen(QtGui.QColor(studio_theme.colour("text" if self.work else "muted")))
                text = tips.elided(p, self.text(), words.width(), words)
                self.tip = tips.tip(text, self.text())
                p.drawText(words, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)

        tip = ""                                                 # all of the words, when they do not fit

        # -- mouse -------------------------------------------------------------- #
        def at(self, x):
            """The step under a position; a very thin one is found within 2 pixels."""
            near = [(max(r.left() - x, x - r.right(), 0), r.width(), i) for i, r in self._places()]
            best = min(near, default=None)
            return best[2] if best and best[0] <= 2 else None

        def mousePressEvent(self, event):
            index = self.at(event.position().toPoint().x())
            if event.button() == Qt.MouseButton.LeftButton and index is not None and not self.work:
                self.chosen.emit(index)

        def event(self, event):
            if event.type() == QtCore.QEvent.Type.ToolTip:
                index = self.at(event.pos().x()) if not self.work and self.timing and "cycle" not in self.timing else None
                words = self.tip
                if index is not None:
                    total = sum(ms or 0 for _, ms in self.timing["steps"])
                    name, ms = self.timing["steps"][index]
                    words = "%d  %s   %s   %.1f %%" % (index + 1, name, text_ms(ms), 100 * (ms or 0) / total)
                QtWidgets.QToolTip.showText(event.globalPos(), words, self)
                return True
            return super().event(event)

    _classes["row"] = TimeRow
    return TimeRow


def _seconds(value):
    """A time that is running, without digits that nobody can read."""
    return "%.1f s" % value if value < 60 else "%d:%02d" % divmod(int(value), 60) if value < 3600 else "%d:%02d:%02d" % (
        int(value) // 3600, int(value) // 60 % 60, int(value) % 60)
