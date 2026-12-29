# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The inside of a video window: pictures side by side, curve and preview pictures on one time axis, buttons. PySide6 >= 6.5.

Qt is handed in by the caller (:func:`pane_class`), as for the pane of pictures; what a pane offers is written in ``fullseye_view_service.PANE``.
Everything that is known or decided is in ``fullseye_view_video_model.Model``; this file draws it and turns the mouse and the keys into its methods.
Nothing lies over the pictures: names stand in a line above them, the preview pictures are the time slider itself.

Mouse on the pictures: wheel = zoom at the mouse, drag = move, click = mark a point, Shift + drag = mark a part, double click = whole picture.
Mouse on the time axis: click or drag = go there, Shift + drag = loop, wheel = enlarge the time, double click = whole time.
Keys: Space play, Left / Right one frame (Shift: ten), Home / End, Page up / down speed, M mark, N / P next / previous mark, I / O loop from / to here,
L repeat, V view, + - 0 1 zoom.
"""
from __future__ import annotations

import math
import os
import threading
import time

import numpy as np

import studio_theme
import fullseye_view_guide as guide
import fullseye_view_tips as tips
from fullseye_view_video_model import CURVES, SHOWS, SPEEDS, Model, clock_text
from fullseye_view_video_source import eight_bit, _fitted, _part_under, resized, value_range
from fullseye_view_video_words import tr
from fullseye_view_overlays import Overlays
from fullseye_view_paint import _finer, _grab_picture, _guard_paint, _middle, _pixels_between

FULL_SECONDS = 60.0                                              # a frame that is to be saved may take this long to compute


def icon_paths(QtGui, name):
    """``(outline, filled)`` of an icon on a grid of 20 x 20."""
    line, solid = QtGui.QPainterPath(), QtGui.QPainterPath()

    def draw(path, *points):
        path.moveTo(*points[0])
        for p in points[1:]:
            path.lineTo(*p)

    def fill(*points):
        draw(solid, *points)
        solid.closeSubpath()
    if name == "play":
        fill((6, 4), (16, 10), (6, 16))
    elif name == "pause":
        solid.addRect(5.5, 4, 3.2, 12)
        solid.addRect(11.3, 4, 3.2, 12)
    elif name == "previous":
        fill((14, 5), (7, 10), (14, 15))
        solid.addRect(4.4, 5, 1.9, 10)
    elif name == "next":
        fill((6, 5), (13, 10), (6, 15))
        solid.addRect(13.7, 5, 1.9, 10)
    elif name == "loop":
        line.moveTo(7, 5.5)
        line.lineTo(12.5, 5.5)
        line.cubicTo(18, 5.5, 18, 14.5, 12.5, 14.5)
        line.lineTo(7.5, 14.5)
        line.cubicTo(3.6, 14.5, 2.4, 11.6, 3.2, 9)
        fill((6.6, 2.4), (6.6, 8.6), (2.6, 5.5))
    elif name == "whole_time":                                   # from end to end
        draw(line, (3, 5), (3, 15))
        draw(line, (17, 5), (17, 15))
        draw(line, (6, 10), (14, 10))
        fill((8, 6.8), (8, 13.2), (4.6, 10))
        fill((12, 6.8), (12, 13.2), (15.4, 10))
    elif name == "mark":
        fill((10, 3.5), (15, 10), (10, 16.5), (5, 10))
    elif name == "curve":
        draw(line, (3.5, 3.5), (3.5, 16.5), (17, 16.5))
        draw(line, (6, 13), (9, 7.5), (12, 10.5), (16, 4.5))
    elif name == "view":
        line.addRect(3, 4.5, 6.2, 11)
        line.addRect(10.8, 4.5, 6.2, 11)
    return line, solid


def pane_class(QtWidgets, QtGui, QtCore):
    """The class of the pane for moving pictures (built once per process)."""
    Qt = QtCore.Qt
    Rect, Point, Line = QtCore.QRectF, QtCore.QPointF, QtCore.QLineF
    LEFT, SHIFT, KEYPAD = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.KeypadModifier
    MIDDLE, TO_RIGHT = Qt.AlignmentFlag.AlignVCenter, Qt.AlignmentFlag.AlignRight
    CUT = Qt.TextElideMode.ElideRight

    def colour(role, alpha=255):
        value = QtGui.QColor(studio_theme.colour(role))
        value.setAlpha(alpha)
        return value

    def pen(role, width=1.0, alpha=255):
        one = QtGui.QPen(colour(role, alpha))
        one.setWidthF(width)
        return one

    def image_of(array):
        """A QImage that reads the numbers where they are, and the array: keep it as long as the image."""
        array = np.ascontiguousarray(array)
        kind = QtGui.QImage.Format.Format_Grayscale8 if array.ndim == 2 else QtGui.QImage.Format.Format_RGB888
        return QtGui.QImage(array.data, array.shape[1], array.shape[0], array.strides[0], kind), array

    def level_image(frame, what, width):
        array = frame.level(what, width)
        if array is None:
            return None
        key = (what, id(array))
        if key not in frame.cache:
            frame.cache[key] = image_of(array)
        return frame.cache[key][0]

    def icon(name):
        """In the colours of the scheme of this moment; drawn for 100, 200 and 300 %."""
        result, modes = QtGui.QIcon(), QtGui.QIcon.Mode
        line, solid = icon_paths(QtGui, name)
        for ratio in (1, 2, 3):
            for mode, role in ((modes.Normal, "text"), (modes.Disabled, "off")):
                picture = QtGui.QPixmap(20 * ratio, 20 * ratio)
                picture.fill(Qt.GlobalColor.transparent)
                with QtGui.QPainter(picture) as p:
                    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                    p.scale(ratio, ratio)
                    p.setPen(QtGui.QPen(colour(role), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                    p.drawPath(line)
                    p.fillPath(solid, colour(role))
                picture.setDevicePixelRatio(ratio)
                result.addPixmap(picture, mode)
        return result

    class Canvas(QtWidgets.QWidget):
        """The pictures side by side, each with a line above it that says what it is."""

        def __init__(self, pane):
            super().__init__(pane)
            self.pane, self.model = pane, pane.model
            self.cursor, self.meant = None, None                 # picture pixel under the mouse; of the right click whose menu is open
            self.exact = None                                    # the very point under the mouse: a result may have more pixels than the original
            self._press, self._last, self._corner, self._band, self._moved, self._before = None, None, None, None, False, None
            self.setMouseTracking(True)
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
            self.setAccessibleName(tr("Pictures"))

        def viewport(self):
            """The service photographs ``canvas.viewport()`` in its tests; here it is the same widget."""
            return self

        def caption(self):
            return 0 if "captions" in self.pane.hidden else self.caption_room()

        def caption_room(self):
            return self.fontMetrics().height() + 8

        def rooms(self):
            """``[(what, rectangle of the picture)]`` in the pixels of the widget."""
            names, top = self.model.panels(), self.caption()
            gap = 6 if len(names) > 1 else 0
            wide, tall = max(1, (self.width() - gap) // len(names)), max(1, self.height() - top)
            return [(name, QtCore.QRect(i * (wide + gap), top, wide, tall)) for i, name in enumerate(names)]

        def measure(self):
            room, ratio = self.rooms()[0][1], self.devicePixelRatioF()
            self.model.set_panel(room.width() * ratio, room.height() * ratio)

        def in_room(self, position, room):
            """The middle of the pixel of the screen under the mouse, in pixels of the screen from the corner of the panel."""
            ratio, (x, y) = self.devicePixelRatioF(), _middle(self, position)
            return (x - room.x()) * ratio, (y - room.y()) * ratio

        def room_at(self, position):
            return next((room for _what, room in self.rooms() if room.contains(math.floor(position.x()), math.floor(position.y()))), None) if self.model.count and not self.model.error else None

        def resizeEvent(self, _event):
            self.measure()
            self.pane.say_status()

        # -- drawing -------------------------------------------------------------------- #
        @_guard_paint
        def paintEvent(self, _event):
            model, frame = self.model, self.model.frame
            self.measure()
            with QtGui.QPainter(self) as p:
                p.fillRect(self.rect(), colour("surround"))
                p.fillRect(0, 0, self.width(), self.caption(), colour("chrome"))
                if model.error or frame is None or not model.count:
                    self._words(p, Rect(self.rect()), tr("The sequence cannot be shown" if model.error else "The window is empty"), model.error)
                else:
                    for i, (what, room) in enumerate(self.rooms()):
                        if i:
                            p.fillRect(room.x() - 6, 0, 6, self.height(), colour("line"))
                        if self.caption():
                            self._caption(p, what, room, frame)
                        self._picture(p, what, room, frame)
            self.pane.painted.emit(self.pane.serial)

        def _words(self, p, room, title, more=""):
            """A message in the middle of a panel."""
            room = room.adjusted(16, 8, -16, -8)
            flags = int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop) | int(Qt.TextFlag.TextWordWrap)
            p.save()
            try:
                p.setClipRect(room)
                p.setPen(QtGui.QColor("#f2f4f6" if colour("surround").lightnessF() < 0.45 else "#0e1318"))
                normal, bold = p.font(), p.font()
                bold.setBold(True)
                tall = QtGui.QFontMetricsF(bold).boundingRect(room, flags, title).height()
                rest = QtGui.QFontMetricsF(normal).boundingRect(room, flags, more).height() + 6 if more else 0
                top = room.y() + max(0.0, (room.height() - tall - rest) / 2)
                p.setFont(bold)
                p.drawText(Rect(room.x(), top, room.width(), tall + 2), flags, title)
                p.setFont(normal)
                if more:
                    p.drawText(Rect(room.x(), top + tall + 6, room.width(), max(0.0, room.bottom() - top - tall - 6)), flags, more)
            finally:
                p.restore()

        def _caption(self, p, what, room, frame):
            model, metrics, tall, notes = self.model, p.fontMetrics(), self.caption(), []
            if frame.approx or frame.n != model.n:               # the picture before a jump stays until the new one is read
                notes.append(tr("preview of frame %s", frame.n))
            if what == "result" and frame.pending:
                notes.append(tr("computing") + "…")
            if what == "result" and frame.reduced > 1:
                notes.append(tr("processed at 1/%s size", frame.reduced))
            note, title, left, space = " · ".join(notes), tr("Original" if what == "original" else "Result"), room.x() + 14, room.width() - 22
            used = metrics.horizontalAdvance(title) + 10
            more = min(metrics.horizontalAdvance(note) + 12, space - used) if note else 0
            p.setPen(colour("title"))
            p.drawText(Rect(left, 0, space, tall), int(MIDDLE), tips.elided(p, title, space, Rect(left, 0, space, tall)))
            if note and more > 30:
                p.setPen(colour("warn"))
                p.drawText(Rect(left + used, 0, space - used, tall), int(MIDDLE | TO_RIGHT), tips.elided(p, note, space - used, Rect(left + used, 0, space - used, tall)))
            if what == "result" and space - used - more > 30:
                p.setPen(colour("muted"))
                text = model.process_text() + (": " + frame.words if frame.words else "")
                p.drawText(Rect(left + used, 0, space - used - more, tall), int(MIDDLE), tips.elided(p, text, space - used - more, Rect(left + used, 0, space - used - more, tall)))

        def _picture(self, p, what, room, frame):
            model, ratio, scale = self.model, self.devicePixelRatioF(), self.model.pixel_scale()
            shape = frame.shape_result if what == "result" and frame.shape_result else model.size[::-1]
            box = _fitted(model.size, shape)                     # where the picture lies, in pixels of the original
            image = level_image(frame, what, box[2] * scale)
            if frame.failed and (what == "result" or image is None):
                return self._words(p, Rect(room), tr("This frame cannot be computed"), frame.failed)
            if image is None:
                if what == "result" and frame.number is not None:
                    return self._words(p, Rect(room), "%.6g" % frame.number, model.process_text())
                return self._words(p, Rect(room), tr("computing") + "…") if frame.pending else None
            (cx, cy), wide, high = model.middle(), room.width() * ratio, room.height() * ratio
            base = model.panel[0] / 2 - cx * scale, model.panel[1] / 2 - cy * scale   # as the mouse reads it: screen position of the corner of the original
            left, top = base[0] + box[0] * scale, base[1] + box[1] * scale
            fx, fy = image.width() / (box[2] * scale), image.height() / (box[3] * scale)      # image pixels per screen pixel
            a, b, c, d = max(0.0, left), max(0.0, top), min(wide, left + box[2] * scale), min(high, top + box[3] * scale)
            p.save()
            try:
                p.setClipRect(room)
                p.translate(room.x(), room.y())
                p.scale(1 / ratio, 1 / ratio)
                if abs(image.width() - box[2] * scale) < 1 and abs(image.height() - box[3] * scale) < 1:      # one to one: no interpolation
                    lies = p.deviceTransform()                       # on whole pixels of the screen, each with what lies under its middle
                    p.drawImage(Point(math.floor(lies.dx() + left + 0.5) - lies.dx(), math.floor(lies.dy() + top + 0.5) - lies.dy()), image)
                elif c > a and d > b:
                    p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, scale < 1 or frame.approx)
                    p.drawImage(Rect(a, b, c - a, d - b), image, Rect((a - left) * fx, (b - top) * fy, (c - a) * fx, (d - b) * fy))
                mark = self._band or (None if "mark" in self.pane.hidden else model.point)
                for thick, role in ((4 * ratio, "bg0"), (2 * ratio, "annot")) if mark else ():
                    p.setPen(pen(role, thick))
                    if len(mark) == 4:
                        p.drawRect(Rect(base[0] + mark[0] * scale, base[1] + mark[1] * scale, mark[2] * scale, mark[3] * scale))
                    else:
                        self._cross(p, base[0] + (mark[0] + 0.5) * scale, base[1] + (mark[1] + 0.5) * scale, 4 * ratio, 11 * ratio)
                if self.cursor is not None and len(model.panels()) > 1 and self._press is None:
                    p.setPen(pen("annot", ratio))                    # the same pixel in both pictures
                    self._cross(p, base[0] + (self.cursor[0] + 0.5) * scale, base[1] + (self.cursor[1] + 0.5) * scale, 5 * ratio, 12 * ratio)
            finally:
                p.restore()
            return None

        @staticmethod
        def _cross(p, x, y, near, far):
            p.drawLines([Line(x - far, y, x - near, y), Line(x + near, y, x + far, y), Line(x, y - far, x, y - near), Line(x, y + near, x, y + far)])

        # -- mouse ---------------------------------------------------------------------- #
        def point_at(self, position):
            """Remember the picture pixel under a position of the widget."""
            position, self.cursor = Point(_finer(position, self._down)), None
            room = self.room_at(position)
            if room is not None:
                x, y = self.in_room(position, room)
                self.exact = self.model.picture_point(x, y)
                x, y = map(math.floor, self.exact)
                if 0 <= x < self.model.size[0] and 0 <= y < self.model.size[1]:
                    self.cursor = (x, y)
            self.setCursor(Qt.CursorShape.ArrowCursor if self.cursor is None else Qt.CursorShape.CrossCursor)
            self.pane.say_status()
            self.update()

        _down = None                                             # where a button went down

        def mousePressEvent(self, event):
            self._down = event.position()
            room = self.room_at(event.position())
            if event.button() != LEFT or room is None:
                return event.ignore()
            self._press, self._last, self._moved, self._room = event.position(), event.position(), False, room
            self._corner = self.in_room(event.position(), room) if event.modifiers() & SHIFT else None
            return event.accept()

        def mouseMoveEvent(self, event):
            position = event.position()
            if self._press is None or not event.buttons() & LEFT:
                return self.point_at(position)
            self._moved = self._moved or (position - self._press).manhattanLength() > 4
            if self._corner is not None:
                self._band = self._box(self._corner, self.in_room(position, self._room))
            elif self._moved:
                ratio = self.devicePixelRatioF()
                self.model.drag((position.x() - self._last.x()) * ratio, (position.y() - self._last.y()) * ratio)
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                self._last = position
            return self.update()

        def _box(self, one, other):
            left, top, right, bottom = _pixels_between(self.model.picture_point, one, other, 1)
            left, top, right, bottom = max(0, left), max(0, top), min(self.model.size[0], right), min(self.model.size[1], bottom)
            return (left, top, right - left, bottom - top) if right - left > 1 and bottom - top > 1 else None

        def mouseReleaseEvent(self, event):
            if self._press is None or event.button() != LEFT:
                return event.ignore()
            band, corner, moved, self._press, self._band = self._band, self._corner, self._moved, None, None
            self.point_at(event.position())
            if corner is not None:
                self.pane.choose_point(band)                     # Shift + click removes the mark
            elif not moved and self.cursor is not None:
                self._before = self.model.point
                self.pane.choose_point(self.cursor)
            elif moved:
                self.pane.moved()
            return event.accept()

        def mouseDoubleClickEvent(self, event):
            if event.button() == LEFT and self.room_at(event.position()) is not None:
                self._press, self.model.point = None, self._before      # the first click of a double click was no mark
                self.pane.set_view("fit")

        def wheelEvent(self, event):
            step, room = event.angleDelta().y() or event.pixelDelta().y(), self.room_at(event.position())
            if step and room is not None:
                self.model.zoom(1.25 ** max(-4.0, min(4.0, step / 120)), self.in_room(event.position(), room))
                self.point_at(event.position())
                self.pane.moved()
            event.accept()

        def leaveEvent(self, _event):
            self.cursor = None
            self.pane.say_status()
            self.update()

    class Axis(QtWidgets.QWidget):
        """The curve and, on the same time, the preview pictures as the slider."""

        EDGE = 10

        def __init__(self, pane):
            super().__init__(pane)
            self.pane, self.model = pane, pane.model
            self.hover, self._grip, self._resume = None, None, False
            self._ground, self._key, self._drawn = None, None, 0.0
            self.setMouseTracking(True)
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
            self.setAccessibleName(tr("Position in time"))

        def lay_out(self, whole):
            """Heights of the parts for a pane that is *whole* pixels high; in a low one the curve goes first, the slider stays."""
            self.line_height = line = self.fontMetrics().height()
            self.low = whole < 18 * line                         # then the name of the curve and its number stand in the line of the window
            curve = 0 if self.model.curve is None or whole < 11 * line else max(26, min(170, int(whole * (0.11 if self.low else 0.15))))
            self.curve_height, self.curve_top = curve, line + 5 if curve and not self.low else 4
            self.strip_top = self.curve_top + curve + ((3 if self.low else 6) if curve else 0)
            self.strip_height = max(22, min(72, int(whole * 0.085)))
            return self.strip_top + self.strip_height + line + (10 if self.low else 14)

        def inner(self):
            left = self.EDGE + (self.fontMetrics().horizontalAdvance("0.00000") if self.curve_height else 0)
            return left, max(1, self.width() - left - self.EDGE)

        def x_of(self, seconds):
            (start, end), (left, wide) = self.model.axis(), self.inner()
            return left + (seconds - start) / (end - start) * wide

        def x_frame(self, n):
            return self.x_of(float(self.model.times[n]))

        def seconds_at(self, x):
            (start, end), (left, wide) = self.model.axis(), self.inner()
            return min(max(start + min(max((x - left) / wide, 0.0), 1.0) * (end - start), 0.0), self.model.duration)

        def frame_at(self, x):
            return self.model.at_time(self.seconds_at(x))

        # -- drawing -------------------------------------------------------------------- #
        @_guard_paint
        def paintEvent(self, _event):
            model, ratio, now = self.model, self.devicePixelRatioF(), time.perf_counter()
            key = (self.width(), self.height(), ratio, model.window, model.curve, model.count, model.duration, studio_theme.colour("bg0"), len(model.thumbs), model.version)
            if key != self._key and (self._key is None or key[:8] != self._key[:8] or not model.playing or now - self._drawn > 0.15):
                self._draw_ground(ratio)
                self._key, self._drawn = key, now                # while playing the curve need not be drawn anew for every frame
            with QtGui.QPainter(self) as p:
                p.drawPixmap(0, 0, self._ground)
                if model.count and not model.error:
                    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                    self._draw_moving(p)

        def _draw_ground(self, ratio):
            """What stays when the time goes on: curve, preview pictures, scale."""
            self._ground = QtGui.QPixmap(max(1, math.ceil(self.width() * ratio)), max(1, math.ceil(self.height() * ratio)))
            self._ground.setDevicePixelRatio(ratio)
            self._ground.fill(colour("bg0"))
            with QtGui.QPainter(self._ground) as p:
                p.setFont(self.font())
                p.setPen(pen("line"))
                p.drawLine(0, 0, self.width(), 0)
                if not self.model.count or self.model.error:
                    return
                p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                left, wide = self.inner()
                if self.curve_height:
                    self._draw_curve(p, left, wide)
                self._draw_strip(p, left, wide)
                self._draw_scale(p, left, wide)

        def _draw_curve(self, p, left, wide):
            top, tall, line = self.curve_top, self.curve_height, self.line_height
            p.fillRect(Rect(left, top, wide, tall), colour("bg2"))
            x, low, high, single = self.model.curve_columns(wide)
            if not len(x):
                return
            least, most = float(low.min()), float(high.max())
            same = most <= least
            span, base = (1.0, least - 0.5) if same else (most - least, least)

            def y_of(value):
                return top + tall - 4 - (value - base) / span * (tall - 8)
            p.setPen(colour("muted"))
            if tall < 2 * line:                                  # no room for two numbers one above the other
                p.drawText(Rect(0, top + (tall - line) / 2, left - 5, line), int(TO_RIGHT | MIDDLE), "≤ %.3g" % most if not same else "%.4g" % least)
            for value, y in () if tall < 2 * line else ((least, top + (tall - line) / 2),) if same else ((most, top - 2), (least, top + tall - line + 2)):
                p.drawText(Rect(0, y, left - 5, line), int(TO_RIGHT | MIDDLE), "%.4g" % value)
            thick = bool((high > low).any())                     # several frames per column: from the least to the greatest

            def way(rows):
                if thick:
                    return QtGui.QPolygonF([Point(float(x[i]) + left, float(y_of(v))) for i in rows for v in (low[i], high[i])])
                return QtGui.QPolygonF([Point(float(x[i]) + left, float(y_of(low[i]))) for i in rows])
            p.setClipRect(Rect(left, top, wide, tall))
            everything = np.arange(len(x))
            if single.any():                                     # samples: a thin line between them, because nobody knows what is there
                p.setPen(pen("accent", 1.0, 120))
                p.drawPolyline(way(everything))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(colour("accent"))
                for i in everything[single]:
                    p.drawEllipse(Point(float(x[i]) + left, float(y_of(low[i]))), 2.0, 2.0)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(pen("accent", 1.6))
                known = everything[~single]
                for run in np.split(known, np.flatnonzero(np.diff(known) > 1) + 1):
                    if len(run) > 1:
                        p.drawPolyline(way(run))
            else:
                p.setPen(pen("accent", 1.4))
                p.drawPolyline(way(everything))
            p.setClipping(False)

        def _draw_strip(self, p, left, wide):
            model, top, tall = self.model, self.strip_top, self.strip_height
            p.fillRect(Rect(left, top, wide, tall), colour("surround"))
            count = max(1, round(wide / max(18.0, tall * model.size[0] / max(1, model.size[1]))))
            cell = wide / count
            for i in range(count):
                n, spread = self.frame_at(left + (i + 0.5) * cell), self.frame_at(left + (i + 1) * cell) - self.frame_at(left + i * cell) + 1
                near, array = model.thumb_near(n)
                if array is not None:
                    self._draw_thumb(p, array, Rect(left + i * cell, top, cell, tall), 1.0 if abs(near - n) <= spread else 0.35)
            p.setPen(pen("bg0"))
            for i in range(1, count):
                p.drawLine(Line(left + i * cell, top, left + i * cell, top + tall))

        @staticmethod
        def _draw_thumb(p, array, room, strength):
            """The middle part of a preview picture that fills *room*; pale when it is from another time (the right one is still being read)."""
            image, _keep = image_of(array)
            scale = max(room.width() / image.width(), room.height() / image.height())
            wide, high = room.width() / scale, room.height() / scale
            p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            p.setOpacity(strength)
            p.drawImage(room, image, Rect((image.width() - wide) / 2, (image.height() - high) / 2, wide, high))
            p.setOpacity(1.0)

        def _draw_scale(self, p, left, wide):
            (start, end), metrics, y = self.model.axis(), p.fontMetrics(), self.strip_top + self.strip_height + 10
            length = end - start
            digits = 0 if length > 12 else 1 if length > 1.5 else 2 if length > 0.15 else 3
            space = metrics.horizontalAdvance(clock_text(end, digits)) + 26
            steps = [m * 10.0 ** e for e in range(-3, 1) for m in (1, 2, 5)] + [10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 18000, 36000]
            step = max(10.0 ** -digits, next((s for s in steps if s / length * wide >= space), steps[-1]))
            p.setPen(colour("muted"))
            edge, i = -99.0, math.ceil(start / step - 1e-9)
            while i * step <= end + 1e-9:
                x, text = self.x_of(i * step), clock_text(i * step, digits)
                p.drawLine(Point(x, y - 7), Point(x, y - 3))
                width = metrics.horizontalAdvance(text)
                at = min(max(2.0, x - width / 2), self.width() - width - 2.0)
                if at > edge + 8:
                    p.drawText(Point(at, y + metrics.ascent() - 2), text)
                    edge = at + width
                i += 1

        def _draw_moving(self, p):
            model, (left, wide), top, bottom = self.model, self.inner(), self.strip_top, self.strip_top + self.strip_height
            p.setClipRect(Rect(left - 7, 0, wide + 14, self.height()))
            if self.hover is not None and self.hover < model.count and self._grip is None:      # the preview for the mouse stands in the strip, at its place
                x, (near, array) = self.x_frame(self.hover), model.thumb_near(self.hover)
                if array is not None:
                    width = min(wide, max(24.0, self.strip_height * array.shape[1] / array.shape[0]))
                    room = Rect(min(max(left, x - width / 2), left + wide - width), top, width, self.strip_height)
                    p.fillRect(room, colour("surround"))
                    self._draw_thumb(p, array, room, 1.0 if near == self.hover else 0.6)
                    p.setPen(pen("accent", 2))
                    p.drawRect(room.adjusted(1, 1, -1, -1))
                p.setPen(pen("accent", 1))
                p.drawLine(Point(x, self.curve_top), Point(x, top))
            if model.loop:
                a, b = map(self.x_frame, model.loop)
                strong = 255 if model.looping else 120
                p.setPen(pen("accent", 3, strong))
                for x, way in ((a, 6), (b, -6)):
                    p.drawPolyline(QtGui.QPolygonF([Point(x + way, top + 1.5), Point(x, top + 1.5), Point(x, bottom - 1.5), Point(x + way, bottom - 1.5)]))
                p.fillRect(Rect(a, bottom + 1, b - a, 3), colour("accent", strong))
            for n in list(model.marks):
                x = self.x_frame(n)
                p.setPen(pen("bg0", 1))
                p.setBrush(colour("warn"))
                p.drawPolygon(QtGui.QPolygonF([Point(x, bottom - 6), Point(x + 6, bottom), Point(x, bottom + 6), Point(x - 6, bottom)]))
            p.setBrush(Qt.BrushStyle.NoBrush)
            x = self.x_frame(model.n)                            # the cursor goes through the curve and the pictures
            for role, width in (("bg0", 4), ("text", 2)):
                p.setPen(pen(role, width))
                p.drawLine(Point(x, self.curve_top), Point(x, bottom))
            p.setClipping(False)
            if self.curve_height and not self.low:
                self._draw_words(p, left, wide)

        def _draw_words(self, p, left, wide):
            """Above the curve: its name, the number at the shown frame (or under the mouse), the mark there."""
            model, metrics = self.model, p.fontMetrics()
            over = self.hover is not None and self.hover < model.count
            n = self.hover if over else model.n
            value = self.pane.curve_value(n)
            words = model.marks.get(n, "")
            text = "%s  %s  %s" % (tr("frame %s", n), clock_text(float(model.times[n])), words) if over else words
            text = tips.elided(p, text.strip(), int(wide * 0.5), Rect(left + wide * 0.5, 2, wide * 0.5, self.line_height))
            space = wide - metrics.horizontalAdvance(text) - metrics.horizontalAdvance("  " + value) - 14
            name, box = tips.elided(p, tr(CURVES[model.curve]), int(space), Rect(left, 2, space, self.line_height)), Rect(left, 2, wide, self.line_height)
            p.setPen(colour("muted"))
            p.drawText(box, int(MIDDLE), name)
            p.setPen(colour("accent" if over else "readout"))
            p.drawText(box.adjusted(metrics.horizontalAdvance(name + "  "), 0, 0, 0), int(MIDDLE), value)
            p.setPen(colour("accent" if over else "warn"))
            p.drawText(box, int(MIDDLE | TO_RIGHT), text)

        # -- mouse ---------------------------------------------------------------------- #
        def mousePressEvent(self, event):
            model, x, y = self.model, event.position().x(), event.position().y()
            if event.button() != LEFT or not model.count or model.error:
                return event.ignore()
            n, self._resume, self.hover = self.frame_at(x), model.playing or model.play_later, None
            marks = [m for m in model.marks if abs(self.x_frame(m) - x) <= 7] if y >= self.strip_top + self.strip_height - 7 else []
            ends = [i for i, k in enumerate(model.loop or ()) if abs(self.x_frame(k) - x) <= 5] if y >= self.strip_top else []
            if event.modifiers() & SHIFT:
                self._grip = ("loop", n)
            elif ends and not marks:
                self._grip = ("loop", model.loop[1 - ends[0]])   # the other end stays
            else:
                self._grip = ("go", None)
                model.pause()
                model.go(min(marks, key=lambda m: abs(self.x_frame(m) - x)) if marks else n)
            return self.pane.refresh()

        def mouseMoveEvent(self, event):
            model = self.model
            if not model.count or model.error:
                return
            n = self.frame_at(event.position().x())
            if self._grip is None:
                if n != self.hover:
                    self.hover = n
                    model.look(n)
                    self.pane.say_status()
                    self.update()
                return
            if self._grip[0] == "go":
                if n != model.n:
                    model.go(n)
            elif n != self._grip[1]:
                model.set_loop(self._grip[1], n)
            self.pane.refresh()

        def mouseReleaseEvent(self, event):
            if self._grip is None or event.button() != LEFT:
                return event.ignore()
            sort, self._grip = self._grip[0], None
            if self._resume and sort == "go":
                self.model.play()
            return self.pane.chosen(sort)

        def mouseDoubleClickEvent(self, _event):
            self.pane.axis_whole()

        def wheelEvent(self, event):
            step, side = event.angleDelta().y() or event.pixelDelta().y(), event.angleDelta().x()
            if self.model.count and not self.model.error:
                if step:
                    self.model.zoom_time(1.3 ** max(-4.0, min(4.0, step / 120)), self.seconds_at(event.position().x()))
                elif side:
                    start, end = self.model.axis()
                    self.model.move_time(-side / 1200 * (end - start))
                self.pane.show_whole()
                self.update()
            event.accept()

        def leaveEvent(self, _event):
            self.hover = None
            self.update()

    class Readout(QtWidgets.QWidget):
        """Time, frame and dropped frames; the narrower it is, the fewer words."""

        def __init__(self, pane):
            super().__init__(pane)
            self.model = pane.model
            self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
            self.setMinimumWidth(60)

        def texts(self):
            """From long to short: ``[(left, right)]``."""
            model = self.model
            if not model.count or model.error:
                return [("", "")]
            now, whole = clock_text(float(model.times[model.n])), clock_text(model.duration, 1)
            count = model.dropped_now()
            dropped = tr("%s dropped", count) if model.playing or count else ""
            rate = tr("%s per second", "%.1f" % model.rate_shown()) if model.playing else ""
            frame, tail = tr("frame %s of %s", model.n, model.count), "  ·  ".join(t for t in (rate, dropped) if t)
            return [("%s / %s    %s" % (now, whole, frame), tail), ("%s    %s" % (now, frame), tail), ("%s    %s" % (now, frame), dropped),
                    ("%s   %d / %d" % (now, model.n, model.count), dropped), ("%s   %d" % (now, model.n), dropped), (now, dropped),
                    (now, "−%d" % count if dropped else ""), (now, "")]

        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:
                metrics, room, left, right = p.fontMetrics(), Rect(self.rect()).adjusted(6, 0, -4, 0), "", ""
                for left, right in self.texts():
                    if metrics.horizontalAdvance(left) + metrics.horizontalAdvance(right) + (12 if right else 0) <= room.width():
                        break
                p.setPen(colour("text"))
                p.drawText(room, int(MIDDLE), left)
                p.setPen(colour("warn" if self.model.dropped_now() else "muted"))
                p.drawText(room, int(MIDDLE | TO_RIGHT), right)

    class VideoPane(Overlays, QtWidgets.QWidget):
        """The pane for moving pictures; the methods are those of ``fullseye_view_service.PANE``."""

        kind = "video"
        COPIES = ("picture", "visible", "value", "curve")
        COMMANDS = Model.COMMANDS
        painted = QtCore.Signal(int)
        status = QtCore.Signal(str)
        view_changed = QtCore.Signal()
        said = QtCore.Signal(str)
        time_changed = QtCore.Signal(float)
        selected = QtCore.Signal(object)                         # {"frame": n}, {"mark": n}, {"loop": [a, b]}, {"point": [x, y]} or {"area": [x, y, w, h]}
        _news = QtCore.Signal()                                  # from the threads of the model

        def __init__(self, parent=None, function=None):
            super().__init__(parent)
            self.model, self.serial, self._waiting, self._state, self._n = Model(self._changed, function), 0, False, None, None
            self.file_name, self._scheme, self.dialog = "frame.png", None, None
            self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)       # only a click gives it the keys; a new window never takes them
            self.canvas, self.axis, self.readout = Canvas(self), Axis(self), Readout(self)
            tips.watch(self.canvas)
            tips.watch(self.axis, hint=lambda _point: (self.axis.rect(), guide.hint("video", "on time", most=4)) if self.model.count else None)
            self._make_actions()
            self._make_bar()
            self.setMinimumSize(240, 150)
            self._news.connect(self._on_news, Qt.ConnectionType.QueuedConnection)
            self.clock = QtCore.QTimer(self)
            self.clock.setInterval(8)
            self.clock.setTimerType(Qt.TimerType.PreciseTimer)
            self.clock.timeout.connect(self._on_clock)
            self._place_parts()
            self.refresh()

        # -- actions, menus, looks -------------------------------------------------------- #
        def _make_actions(self):
            model, self.actions_by_name = self.model, {}

            def act(name, text, run, *keys, single=""):
                action = QtGui.QAction(tr(text), self)
                hint = keys[0] if keys else single
                action.setToolTip(tr(text) + (" (%s)" % hint if hint else ""))
                action.setShortcuts([QtGui.QKeySequence(k) for k in keys])
                action.triggered.connect(lambda _checked=False: self._try(run))
                self.addAction(action)
                self.actions_by_name[name] = action
            act("previous", "Previous frame", lambda: self._go(model.step, -1), single="←")
            act("play", "Play", model.toggle)
            act("next", "Next frame", lambda: self._go(model.step, 1), single="→")
            act("loop", "Repeat", lambda: model.set_loop(on=not model.looping), single="L")
            act("mark", "Mark this frame", self._mark)
            act("loop_from", "Loop starts here", model.loop_from, single="I")
            act("loop_to", "Loop ends here", model.loop_to, single="O")
            act("loop_none", "Remove the loop", model.clear_loop)
            act("whole_time", "Show all frames in the time line", self.axis_whole)
            act("mark_next", "Next mark", lambda: self._go(model.next_mark, 1), single="N")
            act("mark_previous", "Previous mark", lambda: self._go(model.next_mark, -1), single="P")
            act("fit", "Fit to window", lambda: self.set_view("fit"), "Ctrl+0")
            act("actual", "Actual size (1:1)", lambda: self.set_view("1:1"), "Ctrl+Alt+1")
            act("zoom_in", "Zoom in", lambda: self.set_view("in"), "Ctrl+=", "Ctrl++")
            act("zoom_out", "Zoom out", lambda: self.set_view("out"), "Ctrl+-")
            act("copy", "Copy as picture", lambda: self._copy_and_say("picture"), "Ctrl+C")
            act("copy_visible", "Copy as seen in the window", lambda: self._copy_and_say("visible"))
            act("copy_value", "Copy position and value", lambda: self._copy_and_say("value"), "Ctrl+Shift+C")
            act("copy_curve", "Copy the curve as a table", lambda: self._copy_and_say("curve"))
            act("save", "Save this frame…", lambda: self.save_dialog(False), "Ctrl+S")
            act("save_part", "Save the sequence or loop…", lambda: self.save_dialog(True), "Ctrl+Shift+S")
            act("scan", "Compute the whole curve", model.scan)
            self.actions_by_name["loop"].setCheckable(True)
            self.actions_by_name["mark"].setCheckable(True)
            self.menus, self.choices = {name: QtWidgets.QMenu(tr(name.capitalize()), self) for name in ("speed", "curve", "view")}, {}

            def choice(menu, name, value, text, run):
                action = self.menus[menu].addAction(text)
                action.setCheckable(True)
                action.triggered.connect(lambda _checked=False: self._try(lambda: run(value)))
                self.choices[name, value] = action
            for speed in SPEEDS:
                choice("speed", "speed", speed, "%g×" % speed, model.set_speed)
            choice("curve", "curve", None, tr("No curve"), model.set_curve)
            for name, text in CURVES.items():
                choice("curve", "curve", name, tr(text), model.set_curve)
            self.menus["curve"].addSeparator()
            self.menus["curve"].addAction(self.actions_by_name["scan"])
            for name, text in zip(SHOWS, ("Side by side", "Original", "Result")):
                choice("view", "show", name, tr(text), model.set_show)
            self.menus["view"].addSeparator()
            choice("view", "quality", "fast", tr("Faster processing while playing"), lambda _v: model.set_quality("full" if model.quality == "fast" else "fast"))

        def axis_whole(self):
            """The time line from the first to the last frame (also: two clicks on it)."""
            self.model.window = None
            self.axis.update()
            self.show_whole()

        def show_whole(self):
            """The button is there only while the time line shows a part."""
            self.buttons["whole_time"].setVisible(self.model.window is not None)

        def _make_bar(self):
            self.bar = QtWidgets.QWidget(self)
            self.bar.setObjectName("video_bar")
            self.bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            row = QtWidgets.QHBoxLayout(self.bar)
            row.setContentsMargins(6, 3, 6, 3)
            row.setSpacing(4)
            self.buttons, titles = {}, {"speed": "Speed", "curve": "Curve", "view": "View"}
            for name in ("previous", "play", "next", "loop", "mark", "whole_time", "speed", "curve", "view"):
                button = self.buttons[name] = QtWidgets.QToolButton(self.bar)
                if name in titles:
                    button.setMenu(self.menus[name])
                    button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
                    button.setToolTip(tr(titles[name]))
                    button.setAccessibleName(tr(titles[name]))
                else:
                    button.setDefaultAction(self.actions_by_name[name])
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly if name == "speed" else Qt.ToolButtonStyle.ToolButtonIconOnly)
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                button.setIconSize(QtCore.QSize(18, 18))
                button.setFixedSize(max(44, self.fontMetrics().horizontalAdvance("0.25×") + 14) if name == "speed" else 28, 26)
                row.addWidget(button)
            row.addWidget(self.readout, 1)
            self.buttons["whole_time"].hide()

        def _dress(self):
            """Colours of the scheme of this moment (it may change while the window is open)."""
            scheme = studio_theme.colour("bg0")
            if scheme == self._scheme:
                return
            self._scheme, self._state = scheme, None
            self.bar.setStyleSheet("#video_bar { background: %s; } #video_bar QToolButton { color: %s; background: transparent; border: 1px solid transparent; "
                                   "border-radius: 4px; padding: 1px; } #video_bar QToolButton:hover { background: %s; } #video_bar QToolButton:checked { background: %s; "
                                   "border-color: %s; } #video_bar QToolButton::menu-indicator { image: none; width: 0; }"
                                   % tuple(studio_theme.colour(r) for r in ("chrome", "text", "hover", "hover", "accent")))
            self.icons = {name: icon(name) for name in ("play", "pause", "previous", "next", "loop", "mark", "curve", "view", "whole_time")}
            for name in ("previous", "next", "loop", "mark", "whole_time"):
                self.actions_by_name[name].setIcon(self.icons[name])
            for name in ("curve", "view"):
                self.buttons[name].setIcon(self.icons[name])

        def _try(self, run):
            """What the person has asked for; a refusal is told in the window."""
            try:
                run()
            except (ValueError, OSError) as exc:
                self.said.emit(str(exc))
            self.refresh()

        def _go(self, run, *values):
            run(*values)
            self.chosen("go")

        def _mark(self):
            model = self.model
            model.unmark() if model.n in model.marks else model.mark()
            self.chosen("mark")

        # -- the model has news ------------------------------------------------------------ #
        def _changed(self):
            """From any thread."""
            if not self._waiting:
                self._waiting = True
                try:
                    self._news.emit()
                except RuntimeError:                             # the window is gone already
                    pass

        def _on_news(self):
            self._waiting = False
            while self.model.said:
                self.said.emit(tr(*self.model.said.pop(0)))
            self.refresh()

        def _on_clock(self):
            if self.model.tick() or not self.model.playing:
                self.refresh()

        def refresh(self):
            """Bring the widgets up to the state of the model (cheap: called for every frame)."""
            model = self.model
            self._dress()
            if model.playing != self.clock.isActive():
                self.clock.start() if model.playing else self.clock.stop()
            state = (model.playing or model.play_later, model.looping, model.n in model.marks, model.speed, model.curve, model.show, model.quality, model.busy(),
                     bool(model.count) and not model.error)
            if state != self._state:
                self._show_state(*state)
                if self._state is None or self._state[4] != model.curve:
                    self._place_parts()
                self._state = state
            if model.n != self._n and model.count:
                self._n = model.n
                model.follow()
                self.time_changed.emit(float(model.times[model.n]))
            self.canvas.update()
            self.axis.update()
            self.readout.update()
            self.say_status()

        def _show_state(self, playing, looping, marked, speed, curve, show, quality, busy, there):
            a = self.actions_by_name
            for name, text, key in (("play", "Pause" if playing else "Play", "Space"), ("mark", "Remove the mark" if marked else "Mark this frame", "M")):
                a[name].setText(tr(text))
                a[name].setToolTip("%s (%s)" % (tr(text), key))
            a["play"].setIcon(self.icons["pause" if playing else "play"])
            a["loop"].setChecked(looping)
            a["mark"].setChecked(marked)
            self.buttons["speed"].setText("%g×" % speed)
            now = {"speed": speed, "curve": curve, "show": show, "quality": quality}
            for (name, value), action in self.choices.items():
                action.setChecked(now[name] == value)
                action.setEnabled(there and (busy or name in ("speed", "curve") and value not in ("result", "value")))
            for action in a.values():
                action.setEnabled(there)
            for button in self.buttons.values():
                button.setEnabled(there)

        def curve_value(self, n):
            curve = self.model.curves.get(self.model.curve)
            return "%.5g" % curve[n] if curve is not None and n < len(curve) and not math.isnan(curve[n]) else ""

        def say_status(self):
            """The line at the bottom of the window: the pixel under the mouse first, a narrow window cuts the end."""
            model, parts = self.model, []
            if not model.count or model.error:
                return self.status.emit(model.error)
            if self.canvas.cursor is not None:
                values = model.values(*self.canvas.cursor, self.canvas.exact)
                parts.append("x=%d, y=%d" % self.canvas.cursor + (": " + " → ".join(values.values()) if values else ""))
            elif self.axis.low and self.axis.hover is not None:
                parts.append("%s: %s" % (tr("frame %s", self.axis.hover), clock_text(float(model.times[min(self.axis.hover, model.count - 1)]))))
            if self.axis.low and model.curve:
                parts.append("%s %s" % (tr(CURVES[model.curve]), self.curve_value(model.n)))
            if model.saving:
                parts.append(tr("saving %s", "%d / %d" % (model.saving["done"], model.saving["of"])))
            parts += ["%d × %d" % model.size, model.kind, "%.4g %%" % (model.pixel_scale() * 100), tr("%s per second", "%.4g" % (model.count / model.duration))]
            if model.variable():
                parts.append(tr("variable frame rate"))
            if model.kind not in ("uint8", "bool", "") and (model.low, model.high) != (0.0, 1.0):
                parts.append(tr("%s is black, %s is white", "%.5g" % model.low, "%.5g" % model.high))
            if model.scanning:
                parts.append(tr("curve %s", model.scanning))
            return self.status.emit("   ·   ".join(p for p in (*parts, model.note_file) if p))

        def moved(self):
            """Zoom or visible part have changed."""
            self.canvas.update()
            self.say_status()
            self.view_changed.emit()

        def chosen(self, sort):
            """The person has chosen a frame, a mark or a loop."""
            model = self.model
            self.selected.emit({"loop": list(model.loop)} if sort == "loop" and model.loop else {"mark" if sort == "mark" else "frame": model.n})
            self.refresh()

        def choose_point(self, point):
            self.model.set_point(point)
            if point is not None:
                self.selected.emit({"area" if len(point) == 4 else "point": list(point)})
            self.refresh()

        # -- what every pane offers ------------------------------------------------------- #
        def set_content(self, item, serial, keep=True):
            self.model.load(item, keep)
            self.serial, self._n = serial, None
            self.axis.hover = self.canvas.cursor = None
            self.refresh()
            self.view_changed.emit()

        def describe(self):
            return self.model.describe()

        def shown(self):
            """Width and height of the pictures side by side, and the pixels between and below them that this pane needs itself."""
            many, (width, height) = len(self.model.panels()), self.model.size
            return self.model.count and (many * width, height, 6 * (many - 1), self.canvas.caption_room() + self.height() - self.canvas.height())

        def view(self):
            return self.model.view()

        def set_view(self, zoom=None, at=None, area=None):
            self.canvas.measure()
            self.model.set_view(zoom, at, area)
            self.moved()

        @staticmethod
        def thumbnail(item, width, height):
            array = item["arrays"][0]
            if item["meta"]["sequence"]["sort"] == "array":
                array = array[0].astype(bool) if item["meta"].get("bool") else array[0]
                array = eight_bit(array, *value_range(array))
            part = min(width / array.shape[1], height / array.shape[0])
            image, _keep = image_of(resized(array, (max(1, round(array.shape[1] * part)), max(1, round(array.shape[0] * part)))))
            return image.copy()

        def tool_actions(self):
            """None: they would lie over the pictures. The buttons are in the bar below."""
            return []

        def menu_actions(self):
            choices = [self.menus[name].menuAction() for name in ("speed", "curve", "view")]
            names = ("play", "loop_from", "loop_to", "loop_none", "whole_time", "mark", None, "fit", "actual", None, "copy", "copy_visible", "copy_value", "copy_curve", None, "save",
                     "save_part")
            return [name and self.actions_by_name[name] for name in names] + [None] + choices

        def command(self, text):
            """A line such as ``frame 120``, ``play`` or ``op gaussian``; the answer is one sentence (see ``Model.command``)."""
            answer = self.model.command(text).rstrip(".")
            self.refresh()
            return answer

        def set_time(self, seconds):
            """The shared time cursor of several windows."""
            if self.model.count and not self.model.error:
                self.model.go_time(min(max(0.0, seconds), self.model.duration))
                self.refresh()

        def data(self):
            if not self.model.count:
                return []
            self._apart(self._exactly(lambda: None))
            frame = self.model.frame
            array = frame.original if frame.result is None or self.model.show == "original" else frame.result
            if array is None:
                raise ValueError(frame.failed or "this frame has no picture")
            return [np.ascontiguousarray(array)]

        def marked(self):
            point = self.model.point
            if point is None:
                return None
            if len(point) == 4:
                return {"area": list(point)}
            values = self.model.values(*point)
            return {"point": list(point), "value": values.get("result", values.get("original", ""))}

        # -- what lies over the picture ---------------------------------------------------- #
        def present(self):
            model = self.model
            return () if model.error or not model.count else ("captions", *["mark"] * (model.point is not None))

        def overlays_changed(self):
            self.canvas.update()
            self.say_status()                                    # without the captions the picture has more room

        def copy(self, what=None):
            """Write the clipboard and return the note for the person. Only called when somebody asks for it."""
            what, model, data, note = what or "picture", self.model, QtCore.QMimeData(), tr("copied")
            if what not in self.COPIES:
                raise ValueError("copy takes %s, not %r" % (", ".join(self.COPIES), what))
            model._need()
            if what != "curve" and not model.playing and not model.complete():
                self._apart(self._exactly(lambda: None))         # not the picture or the numbers of the frame before a jump
            if what == "value":
                point = self.canvas.cursor or self.canvas.meant or model.point
                if point is None or len(point) == 4:
                    raise ValueError("which value? Click on the point in the picture first")
                text = "frame=%d time=%.6f x=%d y=%d" % (model.n, model.times[model.n], *point) + "".join(
                    " %s=%s" % v for v in model.values(*point, self.canvas.exact if point == self.canvas.cursor else None).items())
                data.setText(text)
                note = "%s: %s" % (note, text)
            elif what == "curve":                                # what a spreadsheet takes
                data.setText(model.to_csv("\t"))
            else:
                if what == "visible":
                    self.canvas.cursor = None                    # the cross that follows the mouse is no part of it
                    image = _grab_picture(self.canvas).toImage()
                else:
                    image = level_image(model.frame, model._what(), 1e9) or level_image(model.frame, "original", 1e9)
                    if image is None:
                        raise ValueError("this frame has no picture")
                    if model._area():
                        rows, columns = _part_under(model.size, (image.height(), image.width()), model.point)
                        image = image.copy(columns.start, rows.start, columns.stop - columns.start, rows.stop - rows.start)
                data.setImageData(image.convertToFormat(QtGui.QImage.Format.Format_RGB32))
            board = QtGui.QGuiApplication.clipboard()
            board.setMimeData(data)
            if QtGui.QGuiApplication.platformName() not in ("offscreen", "minimal", "wayland") and not board.ownsClipboard():
                raise OSError("another program holds the clipboard; nothing was copied, try again")
            return note

        def save(self, path, report=False):
            """The shown frame (.csv: the curve, .svg: a sheet), written before this returns; the window goes on drawing meanwhile."""
            path = os.path.abspath(os.path.expanduser(os.fspath(path)))
            if self.model.is_part(path):                         # many frames: in the background, the window says when it is done
                self.model.save_part(path)
                return
            self._apart(self._exactly(lambda: self.model.report(path) if report else self.model.save(path)))

        def release(self):
            """The window closes: everything ends at once."""
            self.clock.stop()
            self._waiting = True                                 # no more news
            self.model.close()
            self.model._empty()
            self._waiting = False

        # -- work that would hold the window ------------------------------------------------ #
        def _exactly(self, run):
            """*run* when the frame of this moment is there at full quality; playing goes on afterwards."""
            model = self.model
            model._need()
            playing = model.playing
            model.pause()

            def work():
                try:
                    model.wait(FULL_SECONDS)
                    return run()
                finally:
                    if playing and not model.closing:
                        model.play()
            return work

        def _apart(self, run):
            """Let a thread do *run* and wait for it, while the window is still drawn. The mouse and the messages of other programs wait."""
            result = {}

            def work():
                try:
                    result["value"] = run()
                except Exception as exc:                         # noqa: BLE001 - raised again below
                    result["error"] = exc
            thread = threading.Thread(target=work, daemon=True, name="fullseye-video-apart")
            thread.start()
            flags = QtCore.QEventLoop.ProcessEventsFlag
            while thread.is_alive():
                QtCore.QCoreApplication.processEvents(flags.ExcludeUserInputEvents | flags.ExcludeSocketNotifiers, 5)
                thread.join(0.004)
            if "error" in result:
                raise result["error"]
            return result.get("value")

        def save_dialog(self, part):
            """Ask for a file name without blocking the viewer (no nested event loop)."""
            kinds = ("GIF (*.gif);;MP4 (*.mp4);;AVI (*.avi);;NumPy (*.npy)" if part else
                     "PNG (*.png);;TIFF (*.tif *.tiff);;JPEG (*.jpg *.jpeg);;BMP (*.bmp);;WebP (*.webp);;CSV (*.csv);;SVG (*.svg)")
            stem = os.path.splitext(self.file_name)[0]
            title = tr("Save the sequence or loop…" if part else "Save this frame…").rstrip("…")
            dialog = QtWidgets.QFileDialog(self.window(), title, "%s.gif" % stem if part else "%s_%d.png" % (stem, self.model.n), kinds)
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("gif" if part else "png")
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.filterSelected.connect(lambda kind: dialog.setDefaultSuffix(kind.split("*.")[1].split(")")[0].split()[0]))
            dialog.fileSelected.connect(lambda path: self._try(lambda: self.model.save_part(path)) if part else self._save_and_say(path))
            self.dialog = dialog
            dialog.open()

        def _save_and_say(self, path):
            """In the background: a large picture takes a second to be written."""
            model, run = self.model, self._exactly(lambda: self.model.save(path))

            def work():
                try:
                    run()
                    model.said.append(("saved: %s", os.path.basename(path)))
                except Exception as exc:                         # noqa: BLE001 - the person gets the reason
                    model.said.append(("not saved: %s", str(exc) or type(exc).__name__))
                self._changed()
            threading.Thread(target=work, daemon=True, name="fullseye-video-save").start()

        def _copy_and_say(self, what):
            try:
                self.said.emit(self.copy(what))
            except (ValueError, OSError) as exc:
                self.said.emit(tr("not copied: %s", exc))

        # -- keys, size -------------------------------------------------------------------- #
        def _faster(self, way):
            ahead = [s for s in SPEEDS if (s > self.model.speed + 1e-9 if way > 0 else s < self.model.speed - 1e-9)]
            if ahead:
                self.model.set_speed(ahead[0] if way > 0 else ahead[-1])

        def _keys(self):
            model, key, a = self.model, Qt.Key, {k: v.trigger for k, v in self.actions_by_name.items()}
            return {key.Key_Space: a["play"], key.Key_Left: a["previous"], key.Key_Right: a["next"], key.Key_Comma: a["previous"], key.Key_Period: a["next"],
                    key.Key_Home: lambda: self._go(model.go, 0), key.Key_End: lambda: self._go(model.go, -1), key.Key_PageUp: lambda: self._faster(1),
                    key.Key_PageDown: lambda: self._faster(-1), key.Key_M: a["mark"], key.Key_N: a["mark_next"], key.Key_P: a["mark_previous"], key.Key_I: a["loop_from"],
                    key.Key_O: a["loop_to"], key.Key_L: a["loop"], key.Key_Plus: a["zoom_in"], key.Key_Equal: a["zoom_in"], key.Key_Minus: a["zoom_out"],
                    key.Key_0: a["fit"], key.Key_1: a["actual"], key.Key_V: lambda: model.set_show(SHOWS[(SHOWS.index(model.show) + 1) % 3])}

        def event(self, event):
            """The window has shortcuts for Left and Right (earlier results; Alt+Left and Alt+Right do the same). Here they mean one frame."""
            if event.type() == QtCore.QEvent.Type.ShortcutOverride and not event.modifiers() & ~(SHIFT | KEYPAD) and event.key() in self._keys():
                event.accept()
                return True
            return super().event(event)

        def keyPressEvent(self, event):
            run = None if event.modifiers() & ~(SHIFT | KEYPAD) else self._keys().get(event.key())
            if run is None or not self.model.count or self.model.error:
                return super().keyPressEvent(event)
            if event.modifiers() & SHIFT and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                self._try(lambda: self._go(self.model.step, 10 if event.key() == Qt.Key.Key_Right else -10))
            elif not (event.isAutoRepeat() and event.key() == Qt.Key.Key_Space):
                self._try(run)
            return event.accept()

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self._place_parts()

        def _place_parts(self):
            """Pictures, time, buttons from top to bottom. By hand: a layout would not let the window become lower than its parts are now."""
            width, bar, axis = self.width(), 32, self.axis.lay_out(self.height())
            top = max(1, self.height() - bar - axis)
            room = width - 12 - 64                               # a narrow bar keeps what is needed most; the rest is in the menus and commands
            for name in ("play", "previous", "next", "speed", "mark", "loop", "view", "curve"):
                room -= self.buttons[name].width() + 4
                self.buttons[name].setVisible(room >= 0)
            self.canvas.setGeometry(0, 0, width, top)
            self.axis.setGeometry(0, top, width, axis)
            self.bar.setGeometry(0, top + axis, width, bar)
            self.axis.update()

        def closeEvent(self, event):
            self.release()
            super().closeEvent(event)

    return VideoPane
