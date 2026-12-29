# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The window for charts of measured values (``fullseye.show(fullseye.plot(...))``): Qt around :class:`fullseye_plot_draw.View`.

A click on a point or a frame around several selects the rows of the data behind them. When the chart has pictures (one per row, or one picture
with its regions), those of the selected rows stand beside it, and a click on a region selects its point. Qt is handed in by the caller.
"""
from __future__ import annotations

import math

import numpy as np

import studio_theme
import fullseye_view_guide as guide
import fullseye_view_tips as tips
from fullseye_plot import FAMILIES, KINDS, MORE, from_item
from fullseye_plot_draw import View, _shown_labels, number_text
from fullseye_plot_words import word
from fullseye_view_chart_draw import paint, qt_width
from fullseye_view_chart_model import Look
from fullseye_view_overlays import Overlays
from fullseye_view_paint import _guard_paint, _on_axes, _seen_at

_classes = {}


def _alive(thing):
    """Is the Qt object behind *thing* still there?"""
    from shiboken6 import isValid
    return thing is not None and isValid(thing)


def icon(QtGui, QtCore, name, px=40):
    """Line icons on the 20 x 20 grid of the picture window, one for each kind of chart."""
    pm = QtGui.QPixmap(px * 2, px * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(QtCore.Qt.GlobalColor.transparent)
    with QtGui.QPainter(pm) as p:
        s = px / 20.0
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        ink = QtGui.QColor(studio_theme.colour("text"))

        def lines(*points, width=1.7):
            p.setPen(QtGui.QPen(ink, width * s, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([QtCore.QPointF(x * s, y * s) for x, y in points])

        def dashes(y):
            for x in (3.2, 8.4, 13.6):
                lines((x, y), (x + 3, y), width=1.1)
        if name == "individuals":
            dashes(4)
            dashes(16)
            lines((3.5, 11), (6.5, 8), (9.5, 12.5), (13, 7), (16.5, 10.5))
        elif name == "xbar_r":                                       # two charts, one above the other
            lines((3.5, 6), (7, 3.5), (10.5, 7.5), (14, 4), (16.5, 6))
            lines((3, 10), (17, 10), width=1.1)
            lines((3.5, 16), (7, 13), (10.5, 15.5), (14, 12.8), (16.5, 15))
        elif name == "ewma":                                         # limits that open
            lines((3.5, 8), (6, 5.5), (9, 4.3), (16.5, 4), width=1.1)
            lines((3.5, 12), (6, 14.5), (9, 15.7), (16.5, 16), width=1.1)
            lines((3.5, 10), (8, 10.8), (12, 9), (16.5, 7))
        elif name == "cusum":
            dashes(4)
            lines((3.5, 16), (8, 16), (10, 13.5), (12, 14), (16.5, 5.5))
        elif name == "capability":                                   # bars between two limits
            lines((3.6, 3.5), (3.6, 16.5), width=1.1)
            lines((16.4, 3.5), (16.4, 16.5), width=1.1)
            for x, y in ((6.6, 12.5), (10, 5.5), (13.4, 11.5)):
                lines((x, 16), (x, y), width=2.2)
        elif name == "box":
            for x, a, b, c, d in ((6, 3.5, 7, 12, 15), (14, 5, 9, 14, 17)):
                lines((x, a), (x, b), width=1.1)
                lines((x, c), (x, d), width=1.1)
                lines((x - 2.6, b), (x + 2.6, b), (x + 2.6, c), (x - 2.6, c), (x - 2.6, b))
        elif name == "errorbar":
            for x, a, b in ((5, 5, 13), (10, 3.5, 10), (15, 8, 16)):
                lines((x, a), (x, b), width=1.3)
                lines((x - 1.8, a), (x + 1.8, a), width=1.3)
                lines((x - 1.8, b), (x + 1.8, b), width=1.3)
                lines((x - 0.4, (a + b) / 2), (x + 0.4, (a + b) / 2), width=3.6)
        elif name == "pareto":
            for x, y in ((5, 8.5), (10, 12), (15, 14)):
                lines((x, 16.5), (x, y), width=2.4)
            lines((5, 7), (10, 4.5), (16, 3.5), width=1.1)
        elif name == "bar":
            for x, y in ((4.5, 10), (7.5, 6), (12.5, 12), (15.5, 4.5)):
                lines((x, 16), (x, y), width=2.2)
        elif name == "area":
            lines((3.5, 16.5), (3.5, 10), (8, 5.5), (12, 9), (16.5, 4), (16.5, 16.5), (3.5, 16.5))
            lines((3.5, 13.5), (8, 11), (12, 13), (16.5, 10), width=1.1)
        elif name == "radar":
            lines((10, 2.5), (17, 7.8), (14.4, 16.2), (5.6, 16.2), (3, 7.8), (10, 2.5), width=1.1)
            lines((10, 5.5), (13.4, 9), (12.6, 13.6), (7.6, 13), (6, 8.8), (10, 5.5))
        elif name == "pie":
            p.setPen(QtGui.QPen(ink, 1.5 * s))
            p.drawEllipse(QtCore.QPointF(10 * s, 10 * s), 7 * s, 7 * s)
            lines((10, 3), (10, 10), (16, 13.5), width=1.5)
            lines((10, 10), (4.2, 13.8), width=1.5)
        elif name == "treemap":
            lines((3, 3), (17, 3), (17, 17), (3, 17), (3, 3))
            lines((10.5, 3), (10.5, 17), width=1.4)
            lines((10.5, 10.5), (17, 10.5), width=1.4)
            lines((14, 10.5), (14, 17), width=1.4)
        elif name == "waterfall":
            for x, a, b in ((4, 16.5, 11), (8, 11, 5), (12, 5, 9), (16, 16.5, 9)):
                lines((x, a), (x, b), width=2.4)
        elif name == "combo":
            for x, y in ((5, 11), (10, 9), (15, 12)):
                lines((x, 16.5), (x, y), width=2.4)
            lines((4, 8), (10, 3.5), (16, 6), width=1.4)
        elif name == "bubble":
            p.setPen(QtGui.QPen(ink, 1.5 * s))
            for x, y, r in ((7, 12, 3.6), (14, 6.5, 2.5), (15, 15, 1.4)):
                p.drawEllipse(QtCore.QPointF(x * s, y * s), r * s, r * s)
        elif name == "heatmap":
            for i, strong in enumerate((1.0, 0.3, 0.6, 0.45, 0.8, 0.2, 0.15, 0.55, 1.0)):
                p.setOpacity(strong)
                p.fillRect(QtCore.QRectF((3 + i % 3 * 4.8) * s, (3 + i // 3 * 4.8) * s, 4.2 * s, 4.2 * s), ink)
            p.setOpacity(1.0)
        elif name == "contour":
            p.setPen(QtGui.QPen(ink, 1.4 * s))
            for r in (2.0, 4.5, 7.2):
                p.drawEllipse(QtCore.QPointF((10 + (7.2 - r) * 0.25) * s, 10 * s), r * s, r * 0.85 * s)
        elif name == "marked":
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(ink)
            p.drawPolygon([QtCore.QPointF(x * s, y * s) for x, y in ((10, 4), (15, 9), (10, 14), (5, 9))])
            lines((3.5, 17), (16.5, 17), width=1.1)
    return QtGui.QIcon(pm)


def _short_list(numbers):
    """"1..40,57": what ``select`` takes back, for up to 200 pieces."""
    from fullseye_plot import _some
    return _some(numbers, 200).partition(" …")[0].replace("–", "..").replace(" ", "")


def pane_class(QtWidgets, QtGui, QtCore):
    """The class of the pane (built once per process)."""
    if "pane" in _classes:
        return _classes["pane"]
    from fullseye_view_chart_pane import language
    from fullseye_view_widget import icon as window_icon, to_clipboard
    Qt = QtCore.Qt

    class Canvas(QtWidgets.QWidget):
        """The drawing area. Click or drag: select (Ctrl or Shift: add); wheel: zoom along the axis; double click: everything."""

        def __init__(self, pane):
            super().__init__(pane)
            self.pane, self.still, self.still_for = pane, None, None
            self.setMouseTracking(True)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setMinimumSize(160, 120)
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
            self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)

        def viewport(self):
            return self

        def look(self):
            self.ensurePolished()
            size = max(11, QtGui.QFontInfo(self.font()).pixelSize())
            return Look(studio_theme.current_name() == "instrument", self.pane.lang, size, qt_width(self.font(), QtGui))

        scene = ()

        def cut_here(self, _point):
            """The texts of the drawing that are cut, for the tooltip."""
            if (self.pane.seen) is None:
                return []
            self.draw_still()
            return tips.in_scene(self.scene, qt_width(self.font(), QtGui))

        def draw_still(self):
            """What does not move, once for each change, at the full resolution of the screen."""
            ratio = self.devicePixelRatioF()
            key = self.width(), self.height(), ratio, studio_theme.current_name(), self.font().toString()
            if self.still is None or self.still_for != key:
                self.pane.seen.hidden = self.pane.hidden
                scene = self.pane.seen.draw(self.width(), self.height(), self.look(), band=self.pane.band())
                self.still = QtGui.QPixmap(round(self.width() * ratio), round(self.height() * ratio))
                self.still.setDevicePixelRatio(ratio)
                self.scene = scene
                with QtGui.QPainter(self.still) as painter:
                    paint(scene, painter, QtGui, QtCore, self.font())
                self.still_for = key
            return self.still

        @_guard_paint
        def paintEvent(self, _event):
            pane = self.pane
            with QtGui.QPainter(self) as painter:
                if pane.seen is None:
                    painter.fillRect(self.rect(), QtGui.QColor(studio_theme.colour("bg0")))
                else:
                    painter.drawPixmap(0, 0, self.draw_still())
                    paint(pane.seen.draw_over(), painter, QtGui, QtCore, self.font())
            pane.painted.emit(pane.serial)

        def place(self, event):
            """The place under the mouse. Cells, bars and regions are what is seen there; the distance to points and lines, of which the nearest is taken,
            is measured from the place that Qt tells."""
            seen, at = self.pane.seen, event.position()
            if seen is None or not seen.frame:
                return at.x(), at.y()
            x, y = _on_axes(self, at, short=1e-6)
            if seen.region_at(x, y) is not None or seen.region_at(at.x(), at.y()) is not None:
                return x, y
            panel = seen.panel_at(at.x(), at.y())
            return _on_axes(self, at, panel["box"], short=1e-6) if panel and not seen.to_points() else (at.x(), at.y())

        def mousePressEvent(self, event):
            seen, at = self.pane.seen, self.place(event)
            if seen is not None and event.button() == Qt.MouseButton.LeftButton:
                more = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
                if seen.press(*at, bool(event.modifiers() & more)):
                    self.pane.changed(selection=not seen.dragging(), static=False)
            event.accept()

        def mouseMoveEvent(self, event):
            seen, at = self.pane.seen, self.place(event)
            if seen is None:
                return
            if seen.dragging():
                seen.drag(*at)
                self.update()
            elif seen.move(*at):
                over = seen.at(*at) is not None or seen.region_at(*at) is not None
                self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)
                self.pane.moved()

        def mouseReleaseEvent(self, event):
            seen = self.pane.seen
            if seen is not None and seen.dragging():
                seen.release()
                self.pane.changed(static=False)
            event.accept()

        def mouseDoubleClickEvent(self, event):
            self.pane.fit()
            event.accept()

        def wheelEvent(self, event):
            seen, step = self.pane.seen, event.angleDelta().y() or event.pixelDelta().y()
            if seen is not None and step and seen.zoom_by(1.25 ** max(-4.0, min(4.0, step / 120)), event.position().x()):
                self.pane.changed(selection=False)
            event.accept()

        def leaveEvent(self, event):
            super().leaveEvent(event)
            if self.pane.seen is not None and self.pane.seen.move():
                self.pane.moved()

        def event(self, event):
            # the window turns its results with Left and Right: with a selection here they go to the next point
            if event.type() == QtCore.QEvent.Type.ShortcutOverride and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right) \
                    and event.modifiers() == Qt.KeyboardModifier.NoModifier and self.pane.seen is not None and self.pane.seen.rows.size:
                event.accept()
                return True
            return super().event(event)

        def keyPressEvent(self, event):
            pane, seen, key = self.pane, self.pane.seen, event.key()
            keys = {Qt.Key.Key_1: 0, Qt.Key.Key_2: 1, Qt.Key.Key_3: 2, Qt.Key.Key_4: 3, Qt.Key.Key_5: 4, Qt.Key.Key_6: 5}
            if seen is None or event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
                super().keyPressEvent(event)
            elif key in keys and keys[key] < len(pane.family()):
                pane.show_kind(pane.family()[keys[key]])
            elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right) and seen.rows.size:
                items = seen.items()
                if items.size:
                    to = int(items[-1]) + 1 if key == Qt.Key.Key_Right else int(items[0]) - 1
                    seen.select(seen.rows_of_items([min(max(0, to), (seen.plot.values.size if seen.plot.kind in MORE else seen.plot.fig["count"]) - 1)]))
                    pane.changed(static=False)
            elif key == Qt.Key.Key_M:
                pane.select_marked()
            elif key == Qt.Key.Key_Escape and seen.rows.size:
                pane.clear()
            elif key == Qt.Key.Key_0:
                pane.fit()
            elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus):
                if seen.zoom_by(0.8 if key == Qt.Key.Key_Minus else 1.25):
                    pane.changed(selection=False)
            else:
                super().keyPressEvent(event)

    class Frames(QtWidgets.QGraphicsItem):
        """The regions of the selected points, over the picture of the linked window."""

        overlay = "selection"                                    # as the picture window calls it, which can hide it

        def __init__(self, link):
            super().__init__()
            self.link = link
            self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            self.setZValue(10)

        def there(self):
            return self.link.fits() and bool(self.link.pane.seen.rows.size)

        def boundingRect(self):
            return self.link.canvas.sceneRect()

        @_guard_paint
        def paint(self, painter, _option, _widget=None):
            if not self.there() or self.overlay in self.link.other.hidden:
                return
            pane, scale = self.link.pane, painter.worldTransform().m11() or 1.0
            pen = QtGui.QPen(QtGui.QColor(studio_theme.colour("annot")), 2)
            pen.setCosmetic(True)
            boxes, font = pane.seen.plot.pictures["arrays"][1], QtGui.QFont(pane.font())
            rows = pane.seen.plot.data_rows(pane.seen.rows)
            for row in rows[:500].tolist():
                x0, y0, x1, y1 = boxes[row].tolist()
                gap = 3 / scale
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(QtCore.QRectF(x0 - gap, y0 - gap, x1 - x0 + 2 * gap, y1 - y0 + 2 * gap))
                if rows.size <= 40:                    # the number of the point, at the size of the screen
                    painter.save()
                    try:
                        painter.translate(x0 - gap, y0 - gap)
                        painter.scale(1 / scale, 1 / scale)
                        painter.setFont(font)
                        size, text = QtGui.QFontMetricsF(font), str(row + 1)
                        plate = QtCore.QRectF(0, -size.height(), size.horizontalAdvance(text) + 6, size.height())
                        painter.fillRect(plate, QtGui.QColor(studio_theme.colour("bg0")))
                        painter.setPen(QtGui.QColor(studio_theme.colour("text")))
                        painter.drawText(plate, Qt.AlignmentFlag.AlignCenter, text)
                    finally:
                        painter.restore()

    class PictureLink(QtCore.QObject):
        """Between a chart and a picture window: an event filter and one item in its scene; the picture pane itself is not changed."""

        def __init__(self, pane, other):
            super().__init__(pane)
            self.pane, self.other, self.canvas, self.down = pane, other, other.canvas, None
            if not self.fits():
                shape = pane.seen.plot.pictures["arrays"][0].shape
                raise ValueError("the regions have %d x %d pixels, the picture of that window has another size" % (shape[1], shape[0]))
            self.item = Frames(self)
            self.canvas.scene().addItem(self.item)
            self.canvas.viewport().installEventFilter(self)
            other.destroyed.connect(self.gone)

        def fits(self):
            picture, seen = getattr(self.canvas, "picture", None), self.pane.seen
            return picture is not None and seen is not None and bool(seen.plot.pictures) and seen.plot.pictures["kind"] == "linked" \
                and len(seen.plot.pictures["arrays"]) == 2 and seen.plot.pictures["arrays"][0].shape == (picture.height, picture.width)

        def gone(self, *_):
            if _alive(self.pane) and self.pane.link is self:
                self.pane.link = None

        def unlink(self):
            if _alive(self.canvas):
                self.canvas.viewport().removeEventFilter(self)
                if self.item.scene() is not None:
                    self.item.scene().removeItem(self.item)
                self.canvas.viewport().update()

        def update(self):
            if _alive(self.canvas):
                self.canvas.viewport().update()

        def eventFilter(self, _thing, event):
            """A click without a movement on a region selects its point. The event goes on to the picture."""
            kind = event.type()
            if kind == QtCore.QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self.down = event.position()
            elif kind == QtCore.QEvent.Type.MouseButtonRelease and self.down is not None:
                way, self.down = event.position() - self.down, None
                if math.hypot(way.x(), way.y()) < 4 and self.fits():
                    (x, y), labels = map(math.floor, _seen_at(self.canvas, event.position())), self.pane.seen.plot.pictures["arrays"][0]
                    if 0 <= y < labels.shape[0] and 0 <= x < labels.shape[1] and labels[y, x]:
                        more = event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
                        self.pane.seen.select(self.pane.seen.plot.values_in([int(labels[y, x]) - 1]), "turn" if more else "set")
                        self.pane.changed(static=False)
            return False

    class TableLink(QtCore.QObject):
        """Between a chart and a window with the table of the regions: a row of the values is a region, in the order of their numbers."""

        def __init__(self, pane, other):
            super().__init__(pane)
            self.pane, self.other, self.busy = pane, other, False
            if not self.fits():
                raise ValueError("the table of that window has %d regions, the chart %d values" % (len(other.model.numbers), pane.seen.plot.row_count))
            other.selected.connect(self.told)
            other.destroyed.connect(self.gone)

        gone = PictureLink.gone

        def fits(self):
            return self.other.model is not None and self.pane.seen is not None and len(self.other.model.numbers) == self.pane.seen.plot.row_count

        def unlink(self):
            if _alive(self.other):
                self.other.selected.disconnect(self.told)

        def told(self, numbers):
            if not self.busy and _alive(self.pane) and self.fits():
                self.busy = True
                try:
                    self.pane.seen.select(self.pane.seen.plot.values_in(np.nonzero(np.isin(np.asarray(self.other.model.numbers), numbers))[0]))
                    self.pane.changed(static=False)
                finally:
                    self.busy = False

        def update(self):
            if self.busy or not _alive(self.other) or not self.fits():
                return
            rows = self.pane.seen.plot.data_rows(self.pane.seen.rows)
            if np.array_equal(np.nonzero(self.other.model.selected)[0], rows):
                return
            self.busy = True
            try:
                self.other._chosen(lambda: self.other.model.select_rows(rows.tolist()))
            finally:
                self.busy = False

    class PlotPane(Overlays, QtWidgets.QWidget):
        """The methods are those of ``fullseye_view_service.PANE``."""

        kind = "plot"
        COPIES = ("numbers", "picture")
        COMMANDS = View.HELP
        painted = QtCore.Signal(int)
        status = QtCore.Signal(str)
        view_changed = QtCore.Signal()
        said = QtCore.Signal(str)
        selected = QtCore.Signal(object)                         # facts about the selection (a dict), or None

        def __init__(self, parent=None):
            super().__init__(parent)
            self.seen, self.serial, self.lang, self.link = None, 0, language(), None
            self.canvas = Canvas(self)
            tips.watch(self.canvas, self.canvas.cut_here, hint=lambda point: (                      # only at the title: the rest of the drawing tells values
                QtCore.QRect(0, 0, self.canvas.width(), guide.HEAD), guide.hint("plot", None)) if point.y() < guide.HEAD else None)
            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(self.canvas)
            self.setFocusProxy(self.canvas)
            self.actions_by_name = {}
            for name in KINDS:
                self._action(name, name, lambda n=name: self.show_kind(n), str(next(f.index(name) for f in FAMILIES if name in f) + 1), check=True)
            self._action("marked", "Select marked", self.select_marked, "M")
            self._action("fit", "Whole range", self.fit, "0", picture=False)
            self._action("clear", "Clear", self.clear, "Esc", picture=False)
            self._action("copy", "Copy numbers", lambda: self._copy_and_say("numbers"), keys="Ctrl+C")
            self._action("copy_picture", "Copy as picture", lambda: self._copy_and_say("picture"), keys="Ctrl+Shift+C", picture=False)
            self._action("save", "Save", self.save_dialog, keys="Ctrl+S")

        def _action(self, name, text, run, hint="", keys="", check=False, picture=True):
            action = QtGui.QAction(word(text, self.lang), self)
            hint = keys or hint
            action.setToolTip(word(text, self.lang).rstrip("…") + (" (%s)" % hint if hint else ""))
            if picture:
                action.setIcon(window_icon(QtGui, QtCore, name) if name in ("copy", "save") else icon(QtGui, QtCore, name))
            action.setCheckable(check)
            if keys:
                action.setShortcut(QtGui.QKeySequence(keys))
                self.addAction(action)
            action.triggered.connect(lambda _checked=False: run())
            self.actions_by_name[name] = action

        def family(self):
            """The kinds of chart that show the values of this window."""
            return FAMILIES[0] if self.seen is None else self.seen.family()

        def band(self):
            """Height that the row of buttons covers when the pane stands alone; a viewer window has its row beside the pane."""
            return getattr(self, "covered", 0.0)

        # -- changes -------------------------------------------------------------------- #
        def moved(self):
            self.canvas.update()
            self._say_status()

        def changed(self, static=True, selection=True):
            """The one way for every change: draw again and tell the window."""
            if self.seen is None:
                return
            if static:
                self.canvas.still = None
            self.canvas.update()
            a = self.actions_by_name
            for name in KINDS:
                a[name].setChecked(self.seen.plot.kind == name)
                a[name].setVisible(name in self.family() and len(self.family()) > 1)
            a["marked"].setVisible(self.seen.plot.kind not in MORE)
            a["marked"].setEnabled(bool(len(self.seen.marked_rows())))
            a["clear"].setEnabled(bool(self.seen.rows.size))
            self._say_status()
            self.view_changed.emit()
            if self.link is not None and selection:
                self.link.update()
            if selection:
                self.selected.emit(self.seen.selection())

        def _say_status(self):
            seen = self.seen
            if seen is None:
                return
            found = seen.at(*seen.pointer) if seen.pointer and seen.frame.get("panels") else None
            if found is not None:
                self.status.emit("   ·   ".join(seen.tell(found, self.lang)))
                return
            chosen = seen.selection()
            if chosen:
                values = [v for v in chosen["values"] if v is not None]
                shown = ", ".join(map(str, chosen["numbers"][:10])) + (" … (%d)" % len(chosen["numbers"]) if len(chosen["numbers"]) > 10 else "")
                text = word("chosen: %s", self.lang, _shown_labels(chosen)) if "labels" in chosen else word("selected: %s", self.lang, shown)
                if values:
                    text += "   ·   " + (number_text(values[0], self.lang, 5) if len(values) == 1 else "%s … %s" % (
                        number_text(min(values), self.lang, 5), number_text(max(values), self.lang, 5))) + (" " + seen.plot.unit if seen.plot.unit else "")
                self.status.emit(text)
            else:
                self.status.emit(word("hint" if seen.plot.pictures and seen.plot.pictures["kind"] != "linked" else "hint no pictures", self.lang))

        def _try(self, run):
            try:
                run()
            except (ValueError, OSError) as exc:
                self.said.emit(str(exc))
            self.changed()

        def show_kind(self, kind):
            if self.seen is not None:
                self._try(lambda: self.seen.show_kind(kind))

        def select_marked(self):
            if self.seen is not None:
                self.seen.select(self.seen.marked_rows())
                self.changed(static=False)

        def clear(self):
            if self.seen is not None:
                self.seen.select([])
                self.changed(static=False)

        def fit(self):
            if self.seen is not None:
                self.seen.zoom_to()
                self.changed(selection=False)

        def command(self, text):
            """A line of text does what the mouse can do (``View.HELP``)."""
            if self.seen is None:
                raise ValueError("the window is empty")
            answer = self.seen.do(text if isinstance(text, str) else " ".join(text))
            self.changed()
            return answer

        def follow(self, other):
            """Link the chart with the pane of a picture window or of a table of regions; ``None`` ends the link."""
            if self.link is not None:
                self.link.unlink()
                self.link = None
            pictures = self.seen.plot.pictures if self.seen is not None else None
            if not pictures or pictures["kind"] != "linked":
                return
            if other is None:
                raise ValueError("there is no %s to link the chart with" % pictures["window"].replace("window:", "window "))
            if pictures["arrays"]:
                if not hasattr(getattr(other, "canvas", None), "scene") or getattr(other.canvas, "picture", None) is None:
                    raise ValueError("regions= links the chart with a picture, and that window shows none")
                self.link = PictureLink(self, other)
            elif hasattr(other, "_chosen") and getattr(getattr(other, "model", None), "numbers", None) is not None:
                self.link = TableLink(self, other)
            else:
                raise ValueError("without regions= the chart can only be linked with a window of regions (kind=\"features\")")
            self.link.update()

        # -- what every pane offers ----------------------------------------------------- #
        def set_content(self, item, serial, keep=True):
            new, old = View(from_item(item)), self.seen
            if keep and old is not None and np.array_equal(old.plot.values, new.plot.values, equal_nan=True):
                new.select(old.rows)                             # the same values again: the selection still means the same rows
            self.seen, self.serial = new, serial
            self.changed()

        def describe(self):
            if self.seen is None:
                return {}
            return {"data": "%d values" % self.seen.plot.values.size, "note": self.seen.sentence(), "view": self.seen.plot.kind}

        def view(self):
            if self.seen is None:
                return {}
            whole, part = self.seen.full(), self.seen.zoomed or self.seen.full()
            zoom = (whole[1] - whole[0]) / (part[1] - part[0])
            return {"zoom": round(zoom, 3), "mode": "fit" if zoom <= 1.0001 else "free", "area": [float("%.6g" % v) for v in part]}

        def set_view(self, zoom=None, at=None, area=None):
            """*area*: the first and the last value of the horizontal axis; *zoom*: "fit" or a factor; *at*: the place for the middle."""
            from fullseye_view_widget import _zoom
            if self.seen is None:
                raise ValueError("the window is empty")

            def numbers(value, count):
                parts = value.replace(";", ",").replace(" ", ",").split(",") if isinstance(value, str) else [value] if not hasattr(value, "__len__") else list(value)
                try:
                    found = [float(v) for v in parts if v != ""]
                except (TypeError, ValueError):
                    found = []
                if len(found) < count or not all(map(math.isfinite, found)):
                    raise ValueError("for a chart area is the first and the last value of the horizontal axis, at is one value")
                return found
            if area is not None:
                self.seen.zoom_to(*numbers(area, 2)[:2])
            if zoom is not None:
                scale = _zoom(zoom)
                if scale in ("fit", "1:1"):
                    self.seen.zoom_to()
                else:
                    self.seen.zoom_by(scale[0] if isinstance(scale, tuple) else scale / self.view()["zoom"])
            if at is not None:
                (a, b), middle = self.seen.zoomed or self.seen.full(), numbers(at, 1)[0]
                self.seen.zoom_to(middle - (b - a) / 2, middle + (b - a) / 2)
            self.changed(selection=False)

        @staticmethod
        def thumbnail(item, width, height):
            """The chart, small, for the strip of results."""
            ratio = 2
            image = QtGui.QImage(width * ratio, height * ratio, QtGui.QImage.Format.Format_RGB32)
            image.fill(QtGui.QColor(studio_theme.colour("bg1")))
            values = item["arrays"][0].ravel()
            values = values[values == values][:: max(1, values.size // 120)]
            with QtGui.QPainter(image) as painter:
                painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
                painter.setPen(QtGui.QPen(QtGui.QColor(studio_theme.colour("accent")), 2))
                if item["meta"].get("groups"):                       # bars: the share of each group
                    counts = {}
                    for name, v in zip(item["meta"]["groups"], item["arrays"][0].tolist()):
                        counts[name] = counts.get(name, 0) + (v if item["meta"]["plot"] == "pareto" else 1)
                    counts = sorted(counts.values(), reverse=True)[:12]
                    for i, v in enumerate(counts):
                        wide, high = image.width() * 0.92 / len(counts), image.height() * 0.85 * v / (max(counts) or 1)
                        painter.fillRect(QtCore.QRectF(image.width() * 0.04 + i * wide, image.height() * 0.95 - high, wide * 0.8, high), QtGui.QColor(studio_theme.colour("accent")))
                    return image
                low, span = float(values.min()), float(values.max() - values.min()) or 1.0
                painter.drawPolyline([QtCore.QPointF(image.width() * (0.04 + 0.92 * i / max(1, values.size - 1)), image.height() * (0.9 - 0.8 * (float(v) - low) / span))
                                      for i, v in enumerate(values)])
            return image

        def tool_actions(self):
            return [self.actions_by_name[n] for n in (*(KINDS if self.seen is None else self.family() if len(self.family()) > 1 else ()),
                                                   *(() if self.seen is not None and self.seen.plot.kind in MORE else ("marked",)), "copy", "save")]

        def menu_actions(self):
            a = self.actions_by_name
            return [a["copy"], a["copy_picture"], None, *(a[k] for k in KINDS), None, a["marked"], a["fit"], a["clear"], None, a["save"]]

        def contextMenuEvent(self, event):
            """The menu when the pane is used without a viewer window."""
            menu = QtWidgets.QMenu(self)
            menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            for action in self.menu_actions():
                menu.addSeparator() if action is None else menu.addAction(action)
            menu.popup(event.globalPos())

        def wish(self):
            return (1180, 640) if self.seen is not None and self.seen.plot.pictures and self.seen.plot.pictures["kind"] != "linked" else (900, 600)

        def data(self):
            """The measured values: ``window:NAME`` as a source hands them on."""
            return [] if self.seen is None else [self.seen.plot.values]

        def marked(self):
            """What the person has selected: rows (from 0), numbers (from 1), values, pictures."""
            chosen = self.seen.selection() if self.seen is not None else None
            return chosen and dict(chosen, value="select " + _short_list(chosen["numbers"]))

        def present(self):
            seen = self.seen
            if seen is None:
                return ()
            return (*["legend"] * (len(seen.plot.fig["panels"][0]["marks"]) > 1), *["selection"] * bool(seen.rows.size))

        def overlays_changed(self):
            self.canvas.still = None
            self.canvas.update()

        def copy(self, what=None):
            what = what or self.COPIES[0]
            if self.seen is None:
                raise ValueError("the window is empty")
            if what not in self.COPIES:
                raise ValueError("copy takes %s, not %r" % (", ".join(self.COPIES), what))
            if what == "numbers":
                import csv
                import io
                text = "\n".join("\t".join(row) for row in csv.reader(io.StringIO(self.seen.plot.csv()))) + "\n"

                def content():
                    data = QtCore.QMimeData()
                    data.setText(text)
                    return data
                to_clipboard(QtGui, content)
                return word("copied", self.lang)
            image = self.image(2.0)
            png = QtCore.QBuffer()
            png.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
            image.save(png, "PNG")

            def content():
                data = QtCore.QMimeData()
                data.setImageData(image)
                data.setData("image/png", png.data())
                return data
            to_clipboard(QtGui, content)
            return self.without(word("copied", self.lang))

        def image(self, scale):
            """The chart with the selection, without the pictures beside it, on the ground of the window."""
            size = max(160, self.canvas.width()), max(120, self.canvas.height())
            self.seen.hidden = self.hidden
            look = self.canvas.look()
            scene = self.seen.whole(*size, look.dark, self.lang, look.em)
            image = QtGui.QImage(round(size[0] * scale), round(size[1] * scale), QtGui.QImage.Format.Format_RGB32)
            image.setDevicePixelRatio(scale)
            with QtGui.QPainter(image) as painter:
                paint(scene, painter, QtGui, QtCore, self.canvas.font())
            return image

        def save(self, path):
            if self.seen is None:
                raise ValueError("the window is empty")
            self.seen.plot.save(path, max(480, self.canvas.width()), max(320, self.canvas.height()), False, self.lang, 2.0)

        def release(self):
            """The window closes."""
            if self.link is not None:
                self.link.unlink()
                self.link = None
            self.seen = self.canvas.still = None

        # -- for the window ------------------------------------------------------------- #
        def save_dialog(self):
            """Ask for a file name without blocking the viewer (no nested event loop)."""
            if self.seen is None:
                return
            kinds = ("PNG (*.png)", "SVG (*.svg)", "CSV (*.csv)", "Excel (*.xlsx)", "Word (*.docx)", "PowerPoint (*.pptx)", "JSON (*.json)")
            dialog = QtWidgets.QFileDialog(self.window(), word("Save", self.lang).rstrip("…"), self.seen.plot.kind + ".png", ";;".join(kinds))
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("png")
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.filterSelected.connect(lambda name: dialog.setDefaultSuffix(name.partition("*.")[2].rstrip(")")))
            dialog.fileSelected.connect(self._save_and_say)
            self.dialog = dialog
            dialog.open()

        def _copy_and_say(self, what):
            try:
                self.said.emit(self.copy(what))
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(word("not copied: %s", self.lang, str(exc) or type(exc).__name__))

        def _save_and_say(self, path):
            import os
            try:
                self.save(path)
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(word("not saved: %s", self.lang, str(exc) or type(exc).__name__))
            else:
                self.said.emit(word("saved: %s", self.lang, os.path.basename(path)))

    _classes["pane"] = PlotPane
    return PlotPane
