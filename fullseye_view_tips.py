# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""One rule for texts that do not fit: only a text that was cut ("...") has a tooltip, and that is the whole text. What is seen in full has none.

A text that was cut is a :class:`Cut`, a str that knows the whole one. Drawings keep it in their shapes. Widgets that paint their texts use
:func:`elided`; when the mouse rests, :func:`watch` lets the widget paint once more into a small picture and learns what was cut and where, so the answer
always belongs to the present width, zoom and language, and painting costs nothing more. Qt is handed in by the caller.
"""
from __future__ import annotations

import html
import re
import unicodedata

from fullseye_view_paint import _grab_picture

COLUMNS, LINES = 80, 10                                          # of a tooltip; a letter of Chinese or Japanese takes two columns
_CONTROL = re.compile("[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]+")
_found = None                                                    # while a widget paints for watch(): [(rect, whole)]


class Cut(str):
    """What is seen of a text; ``whole`` is all of it."""

    def __new__(cls, seen, whole):
        made = super().__new__(cls, seen)
        made.whole = str.__str__(whole) if type(whole) is str else getattr(whole, "whole", whole)
        return made

    def __str__(self):                                           # str(text) in a drawing keeps what it knows
        return self


def cut(seen, whole):
    """*seen*, and when it is not all of *whole*, it knows that."""
    return seen if seen == whole else Cut(seen, whole)


def like(old, new):
    """*new* in the place of *old*."""
    return Cut(new, old.whole) if isinstance(old, Cut) else new


def _wrapped(text):
    """At most ten lines of 80 columns, without control characters."""
    lines = []
    for line in _CONTROL.sub(" ", str(text).replace("\r\n", "\n").replace("\r", "\n")).strip().split("\n"):
        while True:
            used = end = 0
            for end, letter in enumerate(line, 1):
                used += 2 if unicodedata.east_asian_width(letter) in "WF" else 0 if unicodedata.combining(letter) else 1
                if used > COLUMNS:
                    end -= 1
                    break
            if used <= COLUMNS:
                lines.append(line)
                break
            space = line.rfind(" ", COLUMNS // 4, end + 1)
            end = space if space > 0 else end
            lines.append(line[:end].rstrip())
            line = line[end:].lstrip()
        if len(lines) > LINES:
            break
    if len(lines) > LINES:
        lines = lines[:LINES]
        lines[-1] += " \u2026"
    return "\n".join(lines)


def compose(whole="", about="", hint=""):
    """The one place where a tooltip is made. From the top: the whole of a text that was cut, what is worth knowing about the place, how to work with it.
    Nothing is said twice, and nothing is read as HTML."""
    parts = [_wrapped(part) for part in (whole, about, hint) if part]
    kept = [part for i, part in enumerate(parts) if part and not any(part in other for j, other in enumerate(parts) if j < i or j > i and part != other)]
    done = "\n".join(kept)
    if done.count("\n") >= LINES:                                # all of it together too: the end of the text goes, how to work with the place stays
        last = kept[-1].split("\n")[:3] if hint and len(kept) > 1 and kept[-1] == parts[-1] else []
        done = "\n".join(done.split("\n")[:LINES - len(last)]).removesuffix(" \u2026") + " \u2026" + "".join("\n" + line for line in last)
    return "<p style=\"white-space:pre\">%s</p>" % html.escape(done).replace("\n", "<br>") if "<" in done else done


def plain(text):
    """For ``setToolTip`` of a single text."""
    return compose(text)


def tip(seen, whole):
    """The tooltip of a text of which *seen* is seen: nothing when that is all."""
    return "" if seen == whole else plain(whole)


def elided(p, text, room, rect, metrics=None, mode=None):
    """*text* for the painter *p*, cut at its end when it is wider than *room*; *rect*: where it stands, in the coordinates of *p*."""
    from PySide6 import QtCore
    seen = (metrics or p.fontMetrics()).elidedText(text, mode or QtCore.Qt.TextElideMode.ElideRight, room)
    if _found is not None and seen != text:
        _found.append((p.worldTransform().mapRect(QtCore.QRectF(rect)), text))
    return seen


def painted(widget, before=None):
    """``[(rect, whole)]`` of what is cut in the widget now."""
    global _found
    if before is not None:
        before()
    _found, done = [], []
    try:
        _grab_picture(widget)
        done = _found
    finally:
        _found = None
    return done


def in_scene(scene, measure):
    """The same for a drawing of ``fullseye_view_chart_draw``."""
    from PySide6 import QtCore
    done = []
    for shape in scene:
        if shape[0] == "text" and isinstance(shape[3], Cut):
            _kind, x, y, text, _ink, size, align, bold, turn = shape
            wide, high = measure(text, size, bold), 1.4 * size
            left = {"left": 0, "center": .5, "right": 1}[align]
            done.append((QtCore.QRectF(x - high / 2, y - wide * (1 - left), high, wide) if turn else QtCore.QRectF(x - left * wide, y - high / 2, wide, high), text.whole))
    return done


def in_cell(table, point):
    """The cell of a QTableView at *point*, when its text does not fit."""
    from PySide6 import QtCore, QtGui, QtWidgets
    index = table.indexAt(point)
    text = index.data() if index.isValid() else None
    if not isinstance(text, str):
        return []
    font, room = index.data(QtCore.Qt.ItemDataRole.FontRole) or table.font(), table.visualRect(index)
    edge = 2 * (table.style().pixelMetric(QtWidgets.QStyle.PixelMetric.PM_FocusFrameHMargin, None, table) + 1)
    return [(QtCore.QRectF(room), text)] if QtGui.QFontMetrics(font).horizontalAdvance(text) + edge > room.width() else []


def in_tabs(tabs):
    """The tabs of a QTabBar whose words are cut."""
    from PySide6 import QtCore, QtWidgets
    done = []
    for index in range(tabs.count()):
        option = QtWidgets.QStyleOptionTab()
        tabs.initStyleOption(option, index)
        if option.text != tabs.tabText(index):
            done.append((QtCore.QRectF(tabs.tabRect(index)), "\n".join(filter(None, (tabs.tabText(index).replace("&&", "&"), tabs.tabToolTip(index))))))
    return done


_kinds = []


LONGER = 600                                                     # ms that the mouse has to rest after the time of Qt until a hint comes
_on = None


def hints_on():
    """Does the person want to be told how to work with what is under the mouse? The choice is kept with those for the buttons."""
    global _on
    if _on is None:
        from fullseye_view_tools import read_part
        _on = read_part("hints").get("on") is not False
    return _on


def set_hints(on):
    global _on
    from fullseye_view_tools import write_part
    _on = bool(on)
    write_part("hints", {"on": _on})


def watch(widget, find=None, about=None, hint=None):
    """Show the whole of a text that is cut in *widget* when the mouse rests on it. *find(point)* gives ``[(rect, whole)]``; without it the widget paints.
    *about(point)*: what else is worth knowing there; without it the tooltip that the widget has. *hint(point)*: ``(rect, how to work with it)`` or
    ``None``; it comes when the mouse rests somewhat longer, below the rectangle, so that it covers nothing that one looks at."""
    from PySide6 import QtCore, QtGui, QtWidgets
    if not _kinds:
        class Watch(QtCore.QObject):
            def __init__(self, of, search, about, hint):
                super().__init__(of)
                self.hint, self.waits = hint, None
                self.timer = QtCore.QTimer(self, singleShot=True, interval=LONGER)
                self.timer.timeout.connect(self.later)
                self.of, self.search, self.about, self.mine = of, search, about, False
                of.installEventFilter(self)

            def at(self, point):
                """``(rect, text for the tooltip)`` at this place, or ``None``."""
                hits = [(rect, whole) for rect, whole in self.search(point) if rect.contains(QtCore.QPointF(point))]
                return (hits[-1][0], compose("\n".join(dict.fromkeys(whole for _r, whole in hits)), self.about(point))) if hits else None

            def later(self):
                """The mouse still rests: the same words again, and below them the hint."""
                if self.waits is None or self.waits[1] != QtGui.QCursor.pos() or not self.of.isVisible():
                    return
                (point, _place), self.waits = self.waits, None
                told = self.hint(point)
                if told:
                    rect = told[0].toAlignedRect() if isinstance(told[0], QtCore.QRectF) else told[0]
                    whole = "\n".join(dict.fromkeys(whole for r, whole in self.search(point) if r.contains(QtCore.QPointF(point))))
                    below = self.of.mapToGlobal(QtCore.QPoint(point.x(), rect.bottom() + 1)) - QtCore.QPoint(0, 14)                # Qt adds 16 pixels
                    QtWidgets.QToolTip.showText(below, compose(whole, self.about(point), told[1]), self.of, rect)
                    self.mine = True

            def eventFilter(self, thing, event):
                if thing is not self.of or event.type() != QtCore.QEvent.Type.ToolTip:
                    if event.type() in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.Leave, QtCore.QEvent.Type.Wheel):
                        self.waits = None
                    return False
                if self.hint is not None and hints_on():
                    self.waits = event.pos(), QtGui.QCursor.pos()
                    self.timer.start()
                hit = self.at(event.pos())
                if hit is not None:
                    QtWidgets.QToolTip.showText(event.globalPos(), hit[1], self.of, hit[0].toAlignedRect())
                elif self.mine:
                    QtWidgets.QToolTip.hideText()
                self.mine = hit is not None
                return self.mine
        _kinds.append(Watch)
    made = _kinds[0](widget, find or (lambda _point: painted(widget)), about or (lambda _point: widget.toolTip()), hint)
    widget.cut_texts = made
    return made
