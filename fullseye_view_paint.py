# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Qt の描画エラーを呼び出し元か通知先へ渡す。 / Deliver Qt paint errors to the caller or reporter."""

from contextlib import contextmanager
from contextvars import ContextVar
import functools
import math
import sys


def _middle(widget, position, laid=False, short=1e-6):
    """``(x, y)`` of the middle of the pixel of the screen whose corner Qt tells as the place of the mouse. What is drawn there is what lies under the
    middle: whoever asks "what is seen under the mouse" must ask for this place, on a fine screen as well. *laid*: the widget draws one ready picture
    of itself, which Qt lays on whole pixels of the window. *short*: where a border lies exactly in the middle, Qt draws what is before it."""
    ratio, x, y = widget.devicePixelRatioF(), position.x(), position.y()
    if laid and ratio != int(ratio):
        corner = widget.mapTo(widget.window(), widget.rect().topLeft())
        x, y = (v + (o * ratio - math.floor(o * ratio + 0.5)) / ratio for v, o in ((x, corner.x()), (y, corner.y())))
    return x + (0.5 - short) / ratio, y + (0.5 - short) / ratio


def _seen_at(view, position, short=1e-6):
    """``(x, y)`` in the scene of a ``QGraphicsView`` of what is seen under the mouse. *short* 0: a place to measure with, not to name a pixel."""
    return view.viewportTransform().inverted()[0].map(*_middle(view.viewport(), position, short=short))


def _on_axes(widget, position, box=None, short=0):
    """:func:`_middle` for a widget that draws a chart, whose axes fill *box* ``(x, y, width, height)``. The pixel of the screen that holds an end of an
    axis gives that end, so that both ends can be read and chosen."""
    place, ends = _middle(widget, position, laid=True, short=short), () if box is None else ((box[0], box[0] + box[2]), (box[1], box[1] + box[3]))
    half = 0.5 / widget.devicePixelRatioF()
    return tuple(next((end for end in both if middle - half <= end < middle + half), middle) for middle, both in zip(place, ends or ((), ())))


def _pixels_between(place, one, other, step):
    """``(left, top, right, bottom)``, right and bottom outside: the pixels of the picture that a drag of the mouse takes in, from the pixel of the
    screen with its middle at *one* to that at *other*, both included. *place(x, y)*: the point of the picture at a place; *step*: the width of a pixel
    of the screen. Of an enlarged picture each end is the pixel that is seen there; of a reduced one all pixels that are drawn into it."""
    (left, right), (top, bottom) = sorted((one[0], other[0])), sorted((one[1], other[1]))
    if place(step, 0)[0] - place(0, 0)[0] <= 1 + 1e-9:
        first, last = place(left, top), place(right, bottom)
        return math.floor(first[0]), math.floor(first[1]), math.floor(last[0]) + 1, math.floor(last[1]) + 1
    first, last = place(left - step / 2, top - step / 2), place(right + step / 2, bottom + step / 2)
    return math.floor(first[0] + 1e-4), math.floor(first[1] + 1e-4), math.ceil(last[0] - 1e-4), math.ceil(last[1] - 1e-4)


def _drag_in_view(view, one, other):
    """:func:`_pixels_between` for a ``QGraphicsView`` whose scene is a picture; *one*, *other*: places of the mouse."""
    part = view.viewport()
    return _pixels_between(view.viewportTransform().inverted()[0].map, _middle(part, one), _middle(part, other), 1 / part.devicePixelRatioF())


class _Picture:
    """The picture of an image view of Studio, in *scene*. ``QGraphicsPixmapItem`` moves an enlarged picture by up to half a pixel of the screen, so that
    its sides lie on whole ones. A rectangle filled with the picture shows at each pixel of the screen what lies under its middle, as the mouse reads
    it. (Not a class of our own that draws: Qt would call it when the scene goes away.)"""

    def __init__(self, scene):
        from PySide6 import QtCore, QtGui
        self._empty, self._brush, self._place = QtGui.QPixmap(), QtGui.QBrush, QtCore.QRectF
        self._shown, self.item = self._empty, scene.addRect(QtCore.QRectF(), QtGui.QPen(QtCore.Qt.PenStyle.NoPen))

    def pixmap(self):
        return self._shown

    def setPixmap(self, pixmap):                                 # noqa: N802 - as in Qt
        self._shown = pixmap
        self.item.setRect(self._place(pixmap.rect()))
        self.item.setBrush(self._brush() if pixmap.isNull() else self._brush(pixmap))


def _band(one, other):
    """``(x, y, width, height)`` of the rubber band between two places of the mouse, in whichever direction it is drawn."""
    one, other = one.toPoint(), other.toPoint()
    return min(one.x(), other.x()), min(one.y(), other.y()), abs(one.x() - other.x()) + 1, abs(one.y() - other.y()) + 1


def _finer(position, last):
    """The menu of the right button is told a place in whole numbers; on a screen with 125 % or 150 % that can be the next pixel. *last* is where the
    button went down, when it is the same place."""
    return last if last is not None and last.toPoint() == position else position


_capture_errors = ContextVar("capture_errors", default=None)
_reporter = ContextVar("paint_error_reporter", default=None)


@contextmanager
def _paint_error_reporter(report):
    """すべての描画エラーとログの要否を通知する。 / Observe every uncaught paint error and whether to log it."""
    token = _reporter.set(report)
    try:
        yield
    finally:
        _reporter.reset(token)


def _grab_picture(widget, *args):
    """Qt の描画終了後に失敗を送出する。 / Raise paint failures after Qt finishes drawing."""
    errors = []
    token = _capture_errors.set(errors)
    try:
        picture = widget.grab(*args)
    finally:
        _capture_errors.reset(token)
    if errors:
        raise errors.pop()
    return picture


def _guard_paint(paint):
    """成功まで同じ描画失敗のログを抑える。 / Log each paint failure once until a successful paint."""
    return _wrap_paint(paint)


def _guard_item_paint(paint):
    """行の成功で記録を消さない。 / Log each item paint failure once per view, across rows and repaints."""
    def view(delegate, painter, option, index):
        return option.widget or delegate

    return _wrap_paint(paint, item_view=view)


def _wrap_paint(paint, item_view=None):
    failed = "_paint_failed_" + paint.__qualname__

    @functools.wraps(paint)
    def draw(self, *args, **kwargs):
        try:
            result = paint(self, *args, **kwargs)
        except Exception as exc:
            errors = _capture_errors.get()
            if errors is not None:
                # Qt が借りた描画器を片付けてから返す。 / Let Qt release its painters first.
                if not errors:
                    errors.append(exc)
                return None
            view = self if item_view is None else item_view(self, *args, **kwargs)
            marks = getattr(view, failed, None)
            if marks is None:
                marks = set()
                setattr(view, failed, marks)
            mark = type(exc), str(exc)
            fresh = mark not in marks
            marks.add(mark)
            reporter = _reporter.get()
            if reporter is not None:
                reporter(*sys.exc_info(), report=fresh)
            elif fresh:
                sys.excepthook(*sys.exc_info())
            return None
        if item_view is None and hasattr(self, failed):
            delattr(self, failed)
        return result

    return draw
