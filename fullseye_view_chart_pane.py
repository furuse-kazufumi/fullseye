# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The chart inside a viewer window, and its link with a picture window. Qt is handed in by the caller, as for the picture pane.

:func:`pane_class` returns the pane (``fullseye_view_service.PANE`` says what a window needs from it). ``pane.follow(picture_pane)`` links it
with a picture: a :class:`Link` lays the selected pixels over the picture, tells the chart where the mouse is, and lets the person draw the
line of the profile with Ctrl + drag. The picture pane itself is not changed for that.
"""
from __future__ import annotations

import math
import os
import threading

import numpy as np

import studio_theme
import fullseye_view_guide as guide
import fullseye_view_tips as tips
from fullseye_view_chart_draw import paint, qt_width
from fullseye_view_chart_model import CHANNELS, DRAWINGS, VIEWS, Look, Model, from_item
from fullseye_view_chart_words import LANGUAGES, word
from fullseye_view_overlays import Overlays
from fullseye_view_paint import _guard_paint, _on_axes, _seen_at

COUNT_AFTER = 90                                                 # milliseconds without a movement until everything is counted exactly


def language():
    """The language of the windows; French is known here, though not yet to the picture window."""
    from fullseye_view_widget import language as of_windows
    code = os.environ.get("FULLSEYE_LANG", "").strip().lower()
    if not code and of_windows() == "en":
        try:
            from studio_settings import open_settings
            code = str(open_settings().value("lang") or "")
        except Exception:                                        # noqa: BLE001 - no settings: the system decides
            code = ""
        if not code:
            from PySide6 import QtCore
            code = QtCore.QLocale.system().name().lower()
    if code[:2] == "fr":
        return "fr"
    code = of_windows()
    return code if code in LANGUAGES else "en"


def icon(QtGui, QtCore, name, px=40):
    """Line icons on the 20 x 20 grid of the picture window, for what only charts have."""
    pm = QtGui.QPixmap(px * 2, px * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(QtCore.Qt.GlobalColor.transparent)
    with QtGui.QPainter(pm) as p:
        s = px / 20.0
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        ink = QtGui.QColor(studio_theme.colour("text"))
        pen = QtGui.QPen(ink, 1.8 * s, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)

        def lines(*points):
            p.drawPolyline([QtCore.QPointF(x * s, y * s) for x, y in points])

        def dot(x, y, r):
            p.save()
            try:
                p.setPen(QtCore.Qt.PenStyle.NoPen)
                p.setBrush(ink)
                p.drawEllipse(QtCore.QPointF(x * s, y * s), r * s, r * s)
            finally:
                p.restore()
        if name == "histogram":
            for x, y in ((4.5, 11), (8.2, 5), (11.9, 8), (15.6, 13)):
                lines((x, 16), (x, y))
        elif name == "hue":
            p.drawEllipse(QtCore.QRectF(4 * s, 4 * s, 12 * s, 12 * s))
            for angle in (90, 210, 330):
                a = math.radians(angle)
                lines((10, 10), (10 + 6 * math.cos(a), 10 - 6 * math.sin(a)))
        elif name == "profile":
            lines((3.5, 14), (7, 14), (8.5, 6), (12, 6), (13.5, 12), (16.5, 12))
        elif name == "joint":
            p.drawRect(QtCore.QRectF(4 * s, 4 * s, 12 * s, 12 * s))
            for x, y in ((6.2, 11.2), (9, 11.2), (9, 8.4), (11.8, 8.4)):
                p.fillRect(QtCore.QRectF(x * s, y * s, 2.4 * s, 2.4 * s), ink)
        elif name == "scatter":
            for x, y in ((5, 14.5), (8, 11.5), (9.5, 14), (11.5, 8.5), (13.5, 11), (15, 5.5)):
                dot(x, y, 1.35)
        elif name == "log":
            for y in (4.5, 11, 14.2, 15.8):
                lines((4, y), (16, y))
        elif name == "cumulative":
            lines((4, 15.5), (7, 14.5), (9.5, 10), (12, 5.5), (16, 4.5))
        elif name == "threshold":
            lines((10, 3.5), (10, 16.5))
            p.setPen(QtGui.QPen(ink, 1.3 * s))
            lines((3.5, 15), (7, 9), (10, 13), (13.5, 7), (16.5, 15))
    return QtGui.QIcon(pm)


_classes = {}


def pane_class(QtWidgets, QtGui, QtCore):
    """The class of the pane for charts (built once per process)."""
    if "pane" in _classes:
        return _classes["pane"]
    from fullseye_view_widget import icon as window_icon, to_clipboard
    Qt = QtCore.Qt

    def alive(thing):
        import shiboken6
        return thing is not None and shiboken6.isValid(thing)

    class Overlay(QtWidgets.QGraphicsItem):
        """The selected pixels and the line of the profile, over the picture. It paints only what is visible, at the resolution of the screen."""

        overlay = "selection"                                    # as the picture window calls it, which can hide it

        def there(self):
            model = self.link.pane.model
            return model is not None and self.link.fits() and (model.view == "profile" or model.selection_table() is not None)

        def __init__(self, link):
            super().__init__()
            self.link, self.key, self.image, self.place = link, None, None, None
            self.fine = None                                     # (key, image, place): made in the background after a drag
            self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            self.setZValue(10)

        def boundingRect(self):
            return self.link.canvas.sceneRect()

        def wanted(self):
            """``(key, step, area)`` of the picture of the selection that the screen needs now."""
            canvas, picture = self.link.canvas, self.link.pane.model.picture
            x, y, w, h = canvas.visible()
            step = max(1, int(1 / max(1e-6, canvas.pixel_scale())))
            while self.link.pane.model.dragging() and w * h / step ** 2 > 700_000:       # coarser on a large screen while the hand moves
                step *= 2
            x0, y0 = int(x) // step * step, int(y) // step * step
            area = x0, y0, min(picture.width, int(math.ceil((x + w) / step)) * step), min(picture.height, int(math.ceil((y + h) / step)) * step)
            return (self.link.pane.state, step, area), step, area

        def ink(self):
            """The colour of the selection, premultiplied with its opacity."""
            colour, share = QtGui.QColor(studio_theme.colour("annot")), 0x8C / 255
            return 0x8C << 24 | round(colour.red() * share) << 16 | round(colour.green() * share) << 8 | round(colour.blue() * share)

        def as_image(self, mask, step, area):
            if mask.dtype == np.uint32:
                image = QtGui.QImage(mask.data, mask.shape[1], mask.shape[0], mask.strides[0], QtGui.QImage.Format.Format_ARGB32_Premultiplied)
                image.samples = mask                             # QImage does not keep the memory alive
                return image, QtCore.QRectF(area[0], area[1], mask.shape[1] * step, mask.shape[0] * step)
            samples = np.ascontiguousarray(mask.view(np.uint8))
            image = QtGui.QImage(samples.data, samples.shape[1], samples.shape[0], samples.strides[0], QtGui.QImage.Format.Format_Indexed8)
            image.setColorTable([0, QtGui.QColor(studio_theme.colour("annot")).rgb() & 0xFFFFFF | 0x8C000000])
            image = image.convertToFormat(QtGui.QImage.Format.Format_ARGB32_Premultiplied)       # its own memory
            own = max(step, 1)
            return image, QtCore.QRectF(area[0], area[1], samples.shape[1] * own, samples.shape[0] * own)

        @_guard_paint
        def paint(self, painter, _option, _widget=None):
            link = self.link
            model = link.pane.model
            if model is None or not link.fits() or self.overlay in link.other.hidden:
                return
            if model.view != "profile" and model.selection_table() is not None:
                key, step, area = self.wanted()
                if self.fine is not None and self.fine[0] == key:
                    image, place = self.fine[1:]
                else:
                    if key != self.key:
                        codes = model.picture.get("level:" + (model.channel if model.picture.colour else "grey")
                                                  if model.view == "histogram" else model._key())
                        jump = codes.step * max(1, round(step / codes.step)) if step % codes.step else step
                        self.key, (self.image, self.place) = key, self.as_image(model.mask(step=step, area=area, ink=self.ink()), jump, area)
                    image, place = self.image, self.place
                painter.save()
                try:
                    painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, step > 1 and not model.dragging())
                    painter.setClipRect(self.boundingRect())
                    painter.drawImage(place, image)
                finally:
                    painter.restore()
            elif model.view == "profile":
                self.paint_line(painter, model)

        def paint_line(self, painter, model):
            scale = painter.worldTransform().m11() or 1.0
            (x0, y0), (x1, y1) = ((x + 0.5, y + 0.5) for x, y in model.line)
            colour = QtGui.QColor(studio_theme.colour("annot"))
            painter.save()
            try:
                painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
                for ink, width in ((QtGui.QColor(0, 0, 0, 150), 4), (colour, 2)):
                    pen = QtGui.QPen(ink, width)
                    pen.setCosmetic(True)
                    if not model.own_line:
                        pen.setStyle(Qt.PenStyle.DashLine)
                    painter.setPen(pen)
                    painter.drawLine(QtCore.QPointF(x0, y0), QtCore.QPointF(x1, y1))
                length = math.hypot(x1 - x0, y1 - y0)
                ux, uy = (x1 - x0) / length, (y1 - y0) / length
                profile = model.profile()
                unit = model.units.get("per_pixel", 1.0)
                pen = QtGui.QPen(colour, 2)
                pen.setCosmetic(True)
                painter.setPen(pen)
                for edge in profile["edges"][:400]:                  # a short stroke across the line at each edge
                    x, y, arm = edge["x"] + 0.5, edge["y"] + 0.5, 5 / scale
                    painter.drawLine(QtCore.QPointF(x - uy * arm, y + ux * arm), QtCore.QPointF(x + uy * arm, y - ux * arm))
                if model.along:
                    pen.setWidth(6)
                    painter.setPen(pen)
                    a, b = (v / unit for v in model.along)
                    painter.drawLine(QtCore.QPointF(x0 + ux * a, y0 + uy * a), QtCore.QPointF(x0 + ux * b, y0 + uy * b))
                    pen.setWidth(2)
                painter.setBrush(QtGui.QColor("white"))
                painter.setPen(pen)
                for x, y in ((x0, y0), (x1, y1)):
                    painter.drawEllipse(QtCore.QPointF(x, y), 4.5 / scale, 4.5 / scale)
                if model.pointer is not None and model.probe is None:
                    at = model.pointer[0] / unit
                    painter.setBrush(colour)
                    painter.drawEllipse(QtCore.QPointF(x0 + ux * at, y0 + uy * at), 5 / scale, 5 / scale)
            finally:
                painter.restore()

    class Link(QtCore.QObject):
        """Between a chart and the pane of a picture window. It is an event filter and one item in the scene: nothing in the picture pane changes."""

        def __init__(self, pane, picture_pane):
            super().__init__(pane)
            self.pane, self.other, self.canvas = pane, picture_pane, picture_pane.canvas
            self.shown, self.part, self.held = self.canvas.picture, None, False
            self.overlay = Overlay(self)
            self.canvas.scene().addItem(self.overlay)
            own = pane.model.picture if pane.model is not None else None
            if self.fits() and not own.path:                     # the numbers came from the window: its file belongs into the command
                own.path = str(self.shown.meta.get("path") or "")
                own.name = own.name or os.path.basename(own.path)
                self.pane.canvas.still = None
            self.canvas.viewport().installEventFilter(self)
            if hasattr(picture_pane, "set_lined"):
                picture_pane.set_lined(id(self), True)
            self.canvas.view_changed.connect(self.looked)
            picture_pane.destroyed.connect(self.gone)

        def fits(self):
            """Does the picture window show a picture of the size of the chart's picture?"""
            picture, own = self.canvas.picture, self.pane.model.picture if self.pane.model else None
            return picture is not None and own is not None and (picture.width, picture.height) == (own.width, own.height)

        def gone(self, *_):
            if self.pane is not None and alive(self.pane) and self.pane.link is self:
                self.pane.link = None

        def hold(self, on):
            """While something is dragged the picture itself stays: Qt keeps its background instead of scaling it again for each movement."""
            if on != self.held and alive(self.canvas):
                mode = QtWidgets.QGraphicsView.CacheModeFlag
                self.canvas.setCacheMode(mode.CacheBackground if on else mode.CacheNone)
                self.held = on

        def unlink(self):
            self.hold(False)
            if alive(self.canvas):
                self.canvas.viewport().removeEventFilter(self)
                self.canvas.view_changed.disconnect(self.looked)
                if hasattr(self.other, "set_lined"):
                    self.other.set_lined(id(self), False)
                if self.overlay.scene() is not None:
                    self.overlay.scene().removeItem(self.overlay)
                self.canvas.viewport().update()

        def update(self):
            if alive(self.canvas):
                self.canvas.viewport().update()

        def looked(self):
            """The mouse has moved in the picture, or the window shows another picture."""
            model, picture = self.pane.model, self.canvas.picture
            if model is None or picture is None:
                return
            if picture is not self.shown:
                self.hold(False)
                self.shown = picture
                QtCore.QTimer.singleShot(0, self.take_over)
                return
            spot = self.canvas.cursor if self.fits() else None
            if model.point_at(*(spot or (None, None))):
                self.pane.moved()

        def take_over(self):
            """The picture window has a new picture: the chart of one picture goes with it."""
            pane = self.pane
            if not alive(pane) or not alive(self.canvas) or self.canvas.picture is None or pane.model is None or len(pane.model.pictures) != 1:
                return
            picture, model = self.canvas.picture, pane.model
            if picture.array is model.picture.array:
                return
            path = picture.meta.get("path", "")
            array = picture.array.astype(bool) if picture.meta.get("bool") else picture.array
            try:
                model.replace([array], [os.path.basename(path)], [path], units=model.units, keep=True)
            except ValueError as exc:
                pane.said.emit(str(exc))
                return
            pane.changed(static=True, selection=True)

        def spot(self, event):
            """The place of the mouse in pixels of the picture; (0, 0) is the middle of the first one."""
            x, y = _seen_at(self.canvas, event.position(), short=0)
            return x - 0.5, y - 0.5

        def end_at(self, event):
            """The end of the line under the mouse: 0, 1 or ``None``."""
            model = self.pane.model
            if model.view != "profile" or not self.fits():
                return None
            here = event.position()
            for index, (x, y) in enumerate(model.line):
                point = self.canvas.mapFromScene(QtCore.QPointF(x + 0.5, y + 0.5))
                if math.hypot(point.x() - here.x(), point.y() - here.y()) <= 9:
                    return index
            return None

        def eventFilter(self, thing, event):
            kind, kinds = event.type(), QtCore.QEvent.Type
            if self.pane.model is None or kind not in (kinds.MouseButtonPress, kinds.MouseMove, kinds.MouseButtonRelease, kinds.MouseButtonDblClick):
                return False
            model = self.pane.model
            if kind == kinds.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton and self.fits():
                x, y = self.spot(event)
                if event.modifiers() & Qt.KeyboardModifier.ControlModifier or getattr(self.canvas, "arm", None) == "line":
                    self.part = (x, y), None
                    return True
                end = self.end_at(event)
                if end is not None:
                    self.part = model.line[1 - end], end
                    return True
            elif kind == kinds.MouseMove and self.part is not None:
                fixed, end = self.part
                here = self.spot(event)
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:        # level, upright or 45 degrees
                    dx, dy = here[0] - fixed[0], here[1] - fixed[1]
                    angle = round(math.atan2(dy, dx) / (math.pi / 4)) * math.pi / 4
                    size = dx * math.cos(angle) + dy * math.sin(angle)
                    here = fixed[0] + size * math.cos(angle), fixed[1] + size * math.sin(angle)
                line = (*here, *fixed) if end == 0 else (*fixed, *here)
                try:
                    model.set_line(*line)
                except ValueError:                               # both ends in one pixel: not yet a line
                    return True
                if model.view != "profile":
                    model.set(view="profile")
                self.pane.changed(static=True, selection=False)
                return True
            elif kind in (kinds.MouseButtonRelease, kinds.MouseButtonDblClick) and self.part is not None:
                self.part = None
                if getattr(self.canvas, "arm", None) == "line":
                    self.canvas.armed(None)
                self.pane.changed(static=False, selection=True)
                return True
            return False

    class ChartCanvas(QtWidgets.QWidget):
        """The drawing area. Drag: select, or move what is selected; wheel: zoom at the mouse; Shift + drag or middle button: move the
        axis; double click: whole range."""

        def __init__(self, pane):
            super().__init__(pane)
            self.pane, self.still, self.still_for, self.meant = pane, None, None, None
            self.setMouseTracking(True)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)      # by click or Tab, never by itself
            self.setMinimumSize(120, 80)
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
            self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)

        def viewport(self):
            """The window asks its panes for the part that draws; here it is the canvas itself."""
            return self

        def point_at(self, position):
            """The right click: the numbers under it are meant."""
            if self.pane.model is not None:
                self.pane.model.move(position.x(), position.y())

        def look(self):
            pane = self.pane
            self.ensurePolished()
            size = max(11, QtGui.QFontInfo(self.font()).pixelSize())
            dark = studio_theme.current_name() == "instrument"
            if pane.look_for != (size, dark, pane.lang, self.font().family()):
                pane.look_for = size, dark, pane.lang, self.font().family()
                pane.look = Look(dark, pane.lang, size, qt_width(self.font(), QtGui))
                self.still = None
            return pane.look

        scene = ()

        def cut_here(self, _point):
            """The texts of the drawing that are cut, for the tooltip."""
            if (self.pane.model) is None:
                return []
            self.draw_still()
            return tips.in_scene(self.scene, qt_width(self.font(), QtGui))

        def draw_still(self):
            """What does not move, once for each change, at the full resolution of the screen."""
            ratio, look = self.devicePixelRatioF(), self.look()
            key = self.width(), self.height(), ratio
            if self.still is None or self.still_for != key:
                scene = self.pane.model.draw(self.width(), self.height(), look, 36.0, self.pane.tools_width(), ratio)
                pixmap = QtGui.QPixmap(max(1, math.ceil(self.width() * ratio)), max(1, math.ceil(self.height() * ratio)))
                pixmap.setDevicePixelRatio(ratio)
                self.scene = scene
                painter = QtGui.QPainter(pixmap)
                try:
                    paint(scene, painter, QtGui, QtCore, self.font())
                finally:
                    painter.end()
                self.still, self.still_for = pixmap, key
            return self.still

        @_guard_paint
        def paintEvent(self, _event):
            pane, painter = self.pane, QtGui.QPainter(self)
            try:
                if pane.model is None:
                    painter.fillRect(self.rect(), QtGui.QColor(self.look().ground))
                    painter.setPen(QtGui.QColor(self.look().muted))
                    painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, word("empty", pane.lang))
                else:
                    pane.model.hidden = pane.hidden
                    painter.drawPixmap(0, 0, self.draw_still())
                    paint(pane.model.draw_over(), painter, QtGui, QtCore, self.font())
            finally:
                painter.end()
            pane.painted.emit(pane.serial)

        # -- mouse ---------------------------------------------------------------------- #
        def place(self, event):
            """The place of the chart that is seen under the mouse."""
            frame = getattr(self.pane.model, "frame", None) or {}
            return _on_axes(self, event.position(), frame.get("plot") or frame.get("bars"))

        def mousePressEvent(self, event):
            model, at = self.pane.model, self.place(event)
            if model is None:
                return
            if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
                pan = event.button() == Qt.MouseButton.MiddleButton or bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                if model.press(*at, pan):
                    self.pane.moved()
                event.accept()
            else:
                event.ignore()

        def mouseMoveEvent(self, event):
            model, at = self.pane.model, self.place(event)
            if model is None:
                return
            if model.dragging():
                if model.drag(*at):
                    pan = model._drag["part"] == "pan"
                    self.pane.changed(static=pan, selection=not pan)
            else:
                changed = model.move(*at)
                self.sign(at)
                if model.probe is not None:                      # the mouse is here, not in the picture
                    changed = model.point_at() or changed
                if changed:
                    self.pane.moved()
                    if model.view == "profile" and self.pane.link is not None:
                        self.pane.link.update()

        def sign(self, at):
            part = self.pane.model.hit(*at)
            shapes = {"low": Qt.CursorShape.SplitHCursor, "high": Qt.CursorShape.SplitHCursor, "left": Qt.CursorShape.SizeHorCursor,
                      "right": Qt.CursorShape.SizeHorCursor, "top": Qt.CursorShape.SizeVerCursor, "bottom": Qt.CursorShape.SizeVerCursor,
                      "move": Qt.CursorShape.SizeAllCursor, "start": Qt.CursorShape.PointingHandCursor, "stop": Qt.CursorShape.PointingHandCursor,
                      "inner": Qt.CursorShape.PointingHandCursor, "outer": Qt.CursorShape.PointingHandCursor, "plot": Qt.CursorShape.CrossCursor}
            self.setCursor(shapes.get(part, Qt.CursorShape.ArrowCursor))

        def mouseReleaseEvent(self, event):
            model = self.pane.model
            if model is not None and model.dragging():
                model.release()
                self.pane.changed(static=False, selection=True)
            event.accept()

        def mouseDoubleClickEvent(self, event):
            if self.pane.model is not None and event.button() == Qt.MouseButton.LeftButton:
                self.pane.fit()
            event.accept()

        def wheelEvent(self, event):
            model, step = self.pane.model, event.angleDelta().y() or event.pixelDelta().y()
            if model is not None and step and model.zoom_by(1.25 ** max(-4.0, min(4.0, step / 120)), *self.place(event)):
                self.pane.changed(static=True, selection=False)
            event.accept()

        def leaveEvent(self, event):
            super().leaveEvent(event)
            if self.pane.model is not None and self.pane.model.move():
                self.pane.moved()

        # -- keyboard ------------------------------------------------------------------- #
        def event(self, event):
            # the window turns its results with Left and Right: with a selection here they move the threshold line
            if event.type() == QtCore.QEvent.Type.ShortcutOverride and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right) \
                    and not event.modifiers() & Qt.KeyboardModifier.AltModifier and self.pane.model is not None and self.pane.model.selection():
                event.accept()
                return True
            return super().event(event)

        def keyPressEvent(self, event):
            pane, model, key = self.pane, self.pane.model, event.key()
            if model is None or event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
                super().keyPressEvent(event)
                return
            wide = 10 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            views = {Qt.Key.Key_1: 0, Qt.Key.Key_2: 1, Qt.Key.Key_3: 2, Qt.Key.Key_4: 3, Qt.Key.Key_5: 4}
            if key in (Qt.Key.Key_Left, Qt.Key.Key_Right) and model.nudge(wide if key == Qt.Key.Key_Right else -wide):
                pane.changed(static=False, selection=True)
            elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus):
                if model.zoom_by(0.8 if key == Qt.Key.Key_Minus else 1.25):
                    pane.changed(static=True, selection=False)
            elif key == Qt.Key.Key_0:
                pane.fit()
            elif key == Qt.Key.Key_Space and model.view == "histogram" and model.range:
                model.grip = "high" if model.grip == "low" else "low"
                pane.moved()
            elif key == Qt.Key.Key_Escape and model.selection():
                pane.clear()
            elif key in views:
                pane.show_view(VIEWS[views[key]])
            elif key == Qt.Key.Key_L:
                pane.actions_by_name["log"].trigger()
            elif key == Qt.Key.Key_C:
                pane.actions_by_name["cumulative"].trigger()
            elif key == Qt.Key.Key_T:
                pane.actions_by_name["threshold"].trigger()
            else:
                super().keyPressEvent(event)

    class ChartPane(Overlays, QtWidgets.QWidget):
        """The pane for charts; the methods are those of ``fullseye_view_service.PANE``."""

        kind = "chart"
        COPIES = ("numbers", "picture", "command")
        COMMANDS = Model.HELP
        painted = QtCore.Signal(int)
        status = QtCore.Signal(str)
        view_changed = QtCore.Signal()
        said = QtCore.Signal(str)
        selected = QtCore.Signal(object)                         # facts about the selection (a dict), or None
        _ready = QtCore.Signal(object)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.told = None                                     # what was last sent through ``selected``
            self.model, self.link, self.serial, self.latest = None, None, 0, -1
            self.lang, self.look, self.look_for = language(), None, None
            self.state, self.busy, self.closed = 0, False, False # state: grows with each change of the selection
            self.canvas = ChartCanvas(self)
            tips.watch(self.canvas, self.canvas.cut_here, hint=lambda point: (                      # only at the title: the rest of the drawing tells values
                QtCore.QRect(0, 0, self.canvas.width(), guide.HEAD), guide.hint("chart", None)) if point.y() < guide.HEAD else None)
            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(self.canvas)
            self.setFocusProxy(self.canvas)
            self.file_name = "chart.png"
            self.timer = QtCore.QTimer(self, singleShot=True, interval=COUNT_AFTER)
            self.timer.timeout.connect(self.work)
            self._ready.connect(self._take)
            self.actions_by_name = {}
            for index, view in enumerate(VIEWS):
                self._action(view, view, lambda v=view: self.show_view(v), str(index + 1), check=True)
            self._action("log", "Logarithmic", lambda: self.switch("log"), "L", check=True)
            self._action("cumulative", "Cumulative", lambda: self.switch("cumulative"), "C", check=True)
            self._action("threshold", "Threshold", self.start_threshold, "T")
            self._action("channels", "Channels", lambda: self.switch("channels"), check=True, picture=None)
            self._action("fit", "Whole range", self.fit, "0", picture=None)
            self._action("clear", "Clear", self.clear, "Esc", picture=None)
            self._action("copy", "Copy numbers", lambda: self._copy_and_say("numbers"), keys=("Ctrl+C",))
            self._action("copy_picture", "Copy as picture", lambda: self._copy_and_say("picture"), keys=("Ctrl+Shift+C",), picture=None)
            self._action("copy_command", "Copy command", lambda: self._copy_and_say("command"), picture=None)
            self._action("save", "Save", self.save_dialog, keys=("Ctrl+S",))
            self._menus = {}

        def _action(self, name, text, run, hint="", keys=(), check=False, picture=""):
            action = QtGui.QAction(word(text, self.lang), self)
            hint = keys[0] if keys else hint
            action.setToolTip(word(text, self.lang).rstrip("…") + (" (%s)" % hint if hint else ""))
            if picture is not None:
                action.setIcon(window_icon(QtGui, QtCore, name) if name in ("copy", "save") else icon(QtGui, QtCore, name))
            action.setCheckable(check)
            if keys:
                action.setShortcuts([QtGui.QKeySequence(k) for k in keys])
                self.addAction(action)
            action.triggered.connect(lambda _checked=False: run())
            self.actions_by_name[name] = action
            return action

        # -- changes -------------------------------------------------------------------- #
        def moved(self):
            """Only the marks have moved."""
            self.canvas.update()
            self._say_status()

        def changed(self, static=True, selection=True):
            """The one way for every change: draw again, tell the window and the linked picture."""
            if self.model is None:
                return
            if static:
                self.canvas.still = None
            self.state += 1
            self.canvas.update()
            self._sync()
            self._say_status()
            if self.link is not None:
                self.link.hold(self.model.dragging() or self.link.part is not None)
                self.link.update()
            self.view_changed.emit()
            if selection:
                self.tell()
            self.timer.start()

        def tell(self):
            """Send the facts about the selection: at each movement those that need no counting, all of them when the hand rests."""
            model = self.model
            self.told = model._choice() and dict(model._choice(), view=model.view) if model.dragging() else model.selection()
            self.selected.emit(self.told)

        def _sync(self):
            """The buttons say what is on, and are only there where they do something."""
            a, model = self.actions_by_name, self.model
            for view in VIEWS:
                a[view].setChecked(model.view == view)
            histogram = model.view == "histogram"
            for name, on, use in (("log", model.log, histogram and not model.cumulative), ("cumulative", model.cumulative, histogram),
                                  ("channels", model.channels, model.view in ("histogram", "profile") and model.picture.colour)):
                a[name].setChecked(on)
                a[name].setEnabled(use)
            a["threshold"].setEnabled(model.levels is not None)
            chosen = model._choice() is not None or model.view == "profile" and model.along is not None
            a["clear"].setEnabled(chosen)
            a["copy_command"].setEnabled(bool(model.levels is not None and model.command()))

        def _say_status(self):
            if self.model is None:
                return
            look = self.look or self.canvas.look()
            parts = [self.model.hover_text(look)]
            command = "" if self.model.dragging() or self.model.levels is None else self.model.command()
            if self.model.view != "profile":
                parts.append(command)
            self.status.emit("   ·   ".join(p for p in parts if p) or "%d × %d   ·   %s" % (
                self.model.picture.width, self.model.picture.height, self.model.picture.array.dtype))

        def work(self):
            """When the hand rests: count all pixels of a large picture, then the regions, then the selection for the reduced picture. One
            thing after the other in a thread; what comes too late is thrown away."""
            if self.busy or self.closed or self.model is None or self.model.dragging():
                return
            model, job = self.model, None
            wanted = model.wanted()
            if wanted:
                job = "codes", wanted[0], lambda: model.compute(wanted[0])
            elif self.link is not None and self.link.fits() and model.view != "profile" and model.selection_table() is not None:
                overlay = self.link.overlay
                key, step, area = overlay.wanted()
                if step > 1 and (overlay.fine is None or overlay.fine[0] != key):
                    make = model.mask_job(step, area)
                    if make:
                        job = "mask", (key, step, area), make
            if job is None:
                count = model.count_job() if model.view != "profile" else None
                if count:
                    job = "regions", count[0], count[1]
            if job is None:
                if self.told is not None and self.told.get("regions", 0) is None:       # the drawing has counted them meanwhile
                    self.tell()
                return
            self.busy = True

            def run():
                try:
                    result = job[2]()
                except Exception as exc:                         # noqa: BLE001 - told to the person, the window stays
                    result = exc
                try:
                    self._ready.emit((job[0], job[1], result, model))
                except RuntimeError:                             # the window was closed meanwhile
                    pass
            threading.Thread(target=run, name="chart count", daemon=True).start()

        def _take(self, message):
            what, key, result, model = message
            self.busy = False
            if self.closed or model is not self.model:
                self.work()
                return
            if isinstance(result, Exception):
                self.said.emit(str(result) or type(result).__name__)
                return
            if what == "codes":
                if model.adopt(key, result):
                    self.changed(static=True, selection=True)
            elif what == "mask":
                if self.link is not None:
                    image, place = self.link.overlay.as_image(result, key[1], key[2])
                    self.link.overlay.fine = key[0], image, place
                    self.link.update()
            else:
                model.store_count(key, result)
                self.canvas.update()
                self._say_status()
                self.tell()
            self.work()

        def quiet(self):
            """Is nothing left to be counted? (for tests and the demo)"""
            return not self.busy and not self.timer.isActive()

        # -- what the buttons, the menu and a command do ---------------------------------- #
        def show_view(self, view):
            if self.model is not None:
                self.model.set(view=view)
                self.changed()

        def switch(self, name):
            if self.model is not None:
                self._try(lambda: self.model.set(**{name: not getattr(self.model, name)}))

        def start_threshold(self):
            if self.model is not None:
                self._try(self.model.start_threshold)

        def fit(self):
            if self.model is not None:
                self.model.zoom_to()
                self.changed(selection=False)

        def clear(self):
            if self.model is not None:
                self.model.clear()
                self.changed(static=False)

        def _try(self, run):
            try:
                run()
            except (ValueError, OSError) as exc:
                self.said.emit(str(exc))
            self.changed()

        def command(self, text):
            """A line of text does what the mouse can do (``Model.HELP``). Returns a sentence; ``ValueError`` says what was expected."""
            if self.model is None:
                raise ValueError("the window is empty")
            answer = self.model.do(text if isinstance(text, str) else " ".join(text))
            self.changed()
            return answer

        def follow(self, picture_pane):
            """Link the chart with the pane of a picture window; ``None`` ends the link."""
            if self.link is not None:
                if picture_pane is self.link.other:
                    self.link.update()
                    return
                self.link.unlink()
                self.link = None
            if picture_pane is not None and hasattr(picture_pane, "canvas") and hasattr(picture_pane.canvas, "scene"):
                self.link = Link(self, picture_pane)
                self.link.update()
                self.timer.start()

        # -- what every pane offers ----------------------------------------------------- #
        def set_content(self, item, serial, keep=True):
            fresh = serial > self.latest                         # an older result (arrow keys) does not bring back its first settings
            before = self.model if keep else None
            if before is not None and before.dragging():
                before.release()
            self.model = from_item(item, before, keep=True, options=fresh or before is None)
            self.serial, self.latest = serial, max(serial, self.latest)
            self.changed()

        def describe(self):
            if self.model is None:
                return {}
            picture = self.model.picture
            return {"type": "%dx%d %s" % (picture.width, picture.height, picture.array.dtype), "note": self.model.sentence(), "view": self.model.view}

        def view(self):
            model = self.model
            if model is None or model.levels is None or model.view not in ("histogram", "profile", "joint", "scatter"):
                return {}
            zoom, area = model.zoom_factor(), model.visible()
            if model.view == "histogram":
                area = [float(model.levels.value(v)) for v in area]
            elif model.view != "profile":
                x, y = model.picture.get(model._key()).axes
                area = [x.value(area[0]), x.value(area[1]), y.value(area[2]), y.value(area[3])]
            return {"zoom": round(zoom, 3), "mode": "fit" if zoom <= 1.0001 else "free", "area": [float("%.6g" % v) for v in area]}

        def set_view(self, zoom=None, at=None, area=None):
            """*area*: the first and the last value of the axis (four numbers for both axes); *zoom*: "fit" or a factor; *at*: a value for the middle."""
            from fullseye_view_widget import _zoom
            model = self.model
            if model is None or model.levels is None:
                raise ValueError("the window is empty")

            def numbers(value, counts):
                parts = value.replace(";", ",").replace(" ", ",").split(",") if isinstance(value, str) else list(np.ravel(value))
                try:
                    found = [float(v) for v in parts if v != ""]
                except (TypeError, ValueError):
                    found = []
                if len(found) not in counts:
                    raise ValueError("for a chart area is the first and the last value of the axis (four numbers for two axes), at is one value")
                return found
            if area is not None:
                found = numbers(area, (2, 4))
                model.zoom_to(*found)
            if zoom is not None:
                scale = _zoom(zoom)
                if scale in ("fit", "1:1"):
                    model.zoom_to()
                else:
                    if model.frame is None:
                        self.canvas.draw_still()
                    model.zoom_by(scale[0] if isinstance(scale, tuple) else scale / model.zoom_factor())
            if at is not None:
                value = numbers(at, (1, 2))[0]
                if model.view in ("histogram", "profile"):
                    a, b = model.visible()
                    middle = model.levels.place(value) if model.view == "histogram" else value
                    (model._zoom_histogram if model.view == "histogram" else model._set_profile_zoom)(middle - (b - a) / 2, middle + (b - a) / 2)
            self.changed(selection=False)

        @staticmethod
        def thumbnail(item, width, height):
            """A small chart for the strip of results: the grey values of a few pixels."""
            ratio = 2
            image = QtGui.QImage(width * ratio, height * ratio, QtGui.QImage.Format.Format_RGB32)
            image.fill(QtGui.QColor(studio_theme.colour("bg1")))
            array = item["arrays"][0]
            step = max(1, int(math.sqrt(array.shape[0] * array.shape[1] / 40000)))
            try:
                model = Model([np.array(array[::step, ::step])])
                counts = model.picture.get("level:grey").counts[:model.levels.count].astype(np.float64)
                bars = counts[:counts.size // 32 * 32].reshape(32, -1).sum(1) if counts.size >= 32 else counts
                bars = np.sqrt(bars / (bars.max() or 1.0))
            except ValueError:
                return image
            with QtGui.QPainter(image) as painter:
                colour, wide = QtGui.QColor(studio_theme.colour("accent")), image.width() / bars.size
                for index, bar in enumerate(bars.tolist()):
                    painter.fillRect(QtCore.QRectF(index * wide, image.height() * (1 - 0.92 * bar), wide - 0.6, image.height() * 0.92 * bar), colour)
            return image

        def tool_actions(self):
            a = self.actions_by_name
            return [a[n] for n in (*VIEWS, "log", "cumulative", "threshold", "copy", "save")]

        def tools_width(self):
            """The width that the buttons of the window need at the top left: the drawing leaves it free."""
            return 6 + (len(self.tool_actions()) + 1) * 26 + 6

        def _choices(self, name, title, entries, current, run):
            """A submenu in which one of several things is chosen."""
            menu = self._menus.get(name)
            if menu is None:
                menu = self._menus[name] = QtWidgets.QMenu(word(title, self.lang), self)
            menu.clear()
            for key, text in entries:
                action = menu.addAction(text)
                action.setCheckable(True)
                action.setChecked(key == current)
                action.triggered.connect(lambda _c=False, k=key: self._try(lambda: run(k)))
            return menu.menuAction()

        def menu_actions(self):
            a, model = self.actions_by_name, self.model
            entries = [a["copy"], a["copy_picture"], a["copy_command"], None]
            if model is not None:
                entries += [a[v] for v in VIEWS]
                if DRAWINGS:
                    entries.append(self._choices("more", "More charts", [(n, word(n, self.lang)) for n in DRAWINGS], model.view,
                                                 lambda k: model.set(view=k)))
                entries.append(None)
                if model.view == "histogram":
                    entries += [a["log"], a["cumulative"]]
                if model.view in ("histogram", "profile") and model.picture.colour:
                    entries += [a["channels"], self._choices("channel", "Selected channel", [(c, word(c, self.lang)) for c in CHANNELS], model.channel,
                                                             lambda k: model.set(channel=k))]
                if model.view in ("joint", "scatter"):
                    names = [(f, word({"hue": "hue_axis"}.get(f, f), self.lang)) for f in model.feature_names()]
                    entries += [self._choices("x", "Horizontal axis", names, model.pair[0], lambda k: model.set(features=(k, model.pair[1]))),
                                self._choices("y", "Vertical axis", names, model.pair[1], lambda k: model.set(features=(model.pair[0], k)))]
                if len(model.pictures) > 1 and model.view not in ("histogram", "profile"):
                    entries.append(self._choices("picture", "Picture", [(i + 1, p.name) for i, p in enumerate(model.pictures)], model.active + 1,
                                                 lambda k: model.set(active=k)))
                if model.view == "histogram":
                    entries.append(a["threshold"])
                entries += [a["fit"], a["clear"], None]
            return entries + [a["save"]]

        def contextMenuEvent(self, event):
            """The menu when the pane is used without a viewer window (that one builds its own from :meth:`menu_actions`)."""
            menu = QtWidgets.QMenu(self)
            menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            for action in self.menu_actions():
                menu.addSeparator() if action is None else menu.addAction(action)
            self.menu = menu
            menu.popup(event.globalPos())

        def data(self):
            """The numbers of the picture: ``window:NAME`` as a source hands them on."""
            if self.model is None:
                return []
            return [p.array.view(np.uint8) if p.array.dtype == bool else p.array for p in self.model.pictures]

        def marked(self):
            """What the person has selected, with the command that repeats it. The list of the windows prints ``value``."""
            facts = self.model.selection() if self.model is not None else None
            if facts is None:
                return None
            text = self.model.command() if facts.get("command") else self.model.readout(self.canvas.look())[0]
            return dict(facts, value=text)

        # -- what lies over the chart ----------------------------------------------------- #
        def present(self):
            model = self.model
            if model is None:
                return ()
            return (*["legend"] * bool((model.frame or {}).get("legend")), *["selection"] * model.is_selected())

        def overlays_changed(self):
            self.canvas.still = None
            self.canvas.update()

        def copy(self, what=None):
            what = what or self.COPIES[0]
            if self.model is None:
                raise ValueError("the window is empty")
            self.model.hidden = self.hidden
            if what == "picture":
                size = max(120, self.canvas.width()), max(80, self.canvas.height())
                scale = max(2.0, self.devicePixelRatioF())
                scene, _look = self.model._whole_scene(*size, self.canvas.look().dark, self.lang, self.canvas.look().em, scale)
                image = QtGui.QImage(round(size[0] * scale), round(size[1] * scale), QtGui.QImage.Format.Format_RGB32)
                image.setDevicePixelRatio(scale)
                with QtGui.QPainter(image) as painter:
                    paint(scene, painter, QtGui, QtCore, self.canvas.font())
                png = QtCore.QBuffer()
                png.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
                image.save(png, "PNG")

                def content():
                    data = QtCore.QMimeData()
                    data.setImageData(image)
                    data.setData("image/png", png.data())
                    data.setData('application/x-qt-windows-mime;value="PNG"', png.data())
                    return data
                to_clipboard(QtGui, content)
                self.canvas.still = None
                return self.without(word("copied", self.lang))
            if what == "numbers":
                text = self.model.finish().text_table()
            elif what == "command":
                text = self.model.command()
                if not text:
                    raise ValueError("nothing is selected")
            else:
                raise ValueError("copy takes %s, not %r" % (", ".join(self.COPIES), what))

            def plain():
                data = QtCore.QMimeData()
                data.setText(text)
                return data
            to_clipboard(QtGui, plain)
            return word("copied", self.lang) + (": " + text if what == "command" else "")

        def save(self, path):
            if self.model is None:
                raise ValueError("the window is empty")
            look, self.model.hidden = self.canvas.look(), self.hidden
            self.model.save(path, max(480, self.canvas.width()), max(300, self.canvas.height()), look.dark, self.lang, 2.0)

        def release(self):
            """The window closes."""
            self.closed = True
            self.timer.stop()
            if self.link is not None:
                self.link.unlink()
                self.link = None
            self.model = None
            self.canvas.still = None

        # -- for the window ------------------------------------------------------------- #
        def save_dialog(self):
            """Ask for a file name without blocking the viewer (no nested event loop)."""
            dialog = QtWidgets.QFileDialog(self.window(), word("Save", self.lang).rstrip("…"), self.file_name, "PNG (*.png);;SVG (*.svg);;CSV (*.csv);;JSON (*.json)")
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("png")
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.filterSelected.connect(lambda name: dialog.setDefaultSuffix(name[:3].lower()))
            dialog.fileSelected.connect(self._save_and_say)
            self.dialog = dialog
            dialog.open()

        def _copy_and_say(self, what):
            try:
                self.said.emit(self.copy(what))
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(word("not copied: %s", self.lang) % (str(exc) or type(exc).__name__))

        def _save_and_say(self, path):
            try:
                self.save(path)
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(word("not saved: %s", self.lang) % (str(exc) or type(exc).__name__))
            else:
                self.said.emit(self.saved(word("saved: %s", self.lang) % os.path.basename(path), path))

    _classes["pane"] = ChartPane
    return ChartPane
