# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The lens window: the drawing with its rays, spots, aberration curves, surface table and values. Drawing and mouse only: every number and
every change comes from ``fullseye_view_lens_model``.

:func:`pane_class` receives the Qt modules and returns the pane; what a pane offers is written in ``fullseye_view_service.PANE``. Beside that:
``selected = Signal(object)`` (what the person has selected, a dictionary or None), ``edited = Signal(str)`` (the sentence of the model after a
change) and ``command(text)`` (everything the mouse can do, as text).
"""
from __future__ import annotations

import os
import struct
import time

import numpy as np

import fullseye_view_tips as tips
import fullseye_view_lens_draw as draw
import fullseye_view_lens_model as models
from fullseye_view_lens_data import LensError, show
from fullseye_view_lens_words import language, tr
from fullseye_view_overlays import Overlays
from fullseye_view_paint import guard_paint

GAP = 1


def reason(exc, code):
    """The text of an error in the language of the window, where there is one."""
    return exc.text(code) if isinstance(exc, LensError) else str(exc) or type(exc).__name__


def layout(width, height, rows=0):
    """Where the parts are: ``(name, {part: (x, y, w, h)})``. "wide": everything at once; "flat" and "tall": the drawing and one panel with tabs. *rows*: how many the
    surface table has."""
    top, w, h = draw.HEAD, width, max(1, height - draw.HEAD)
    if width >= 900 and height >= 540:
        side, below = max(320, min(480, round(0.33 * w))), max(170, min(420, round(0.32 * h)))
        left, half = w - side - GAP, (w - side - GAP) // 2
        table = min(round(0.46 * h), 22 + 20 * rows + 10) if rows else round(0.46 * h)
        return "wide", {"canvas": (0, top, left, h - below - GAP), "spots": (0, top + h - below, half, below), "curves": (half, top + h - below, left - half, below),
                        "table": (left + GAP, top, side, table), "values": (left + GAP, top + table, side, h - table)}
    if w >= 1.5 * h:
        side = max(min(230, w // 2), round(0.36 * w))
        x, y, bw, bh = w - side, top, side, h
        part = {"canvas": (0, top, w - side - GAP, h)}
        name = "flat"
    else:
        high = round(0.52 * h)
        x, y, bw, bh = 0, top + high + GAP, w, h - high - GAP
        part = {"canvas": (0, top, w, high)}
        name = "tall"
    part["tabs"] = (x, y, bw, 24)
    for panel in models.PANELS:
        part[panel] = (x, y + 24, bw, max(1, bh - 24))
    return name, part


def pane_class(QtWidgets, QtGui, QtCore):
    """The class of the pane for lenses (built once per process)."""
    Qt = QtCore.Qt
    try:                                                         # the viewer has these; without it the pane works, too
        from fullseye_view_widget import icon as studio_icon, to_clipboard
    except ImportError:
        studio_icon = None

        def to_clipboard(gui, content):
            gui.QGuiApplication.clipboard().setMimeData(content())
    import studio_theme

    def theme():
        return studio_theme.current_name()

    # -- shapes -> screen ------------------------------------------------------------- #
    fonts, metrics, colours = {}, {}, {}

    def font_of(size, bold):
        if (size, bold) not in fonts:
            font = QtGui.QFont(QtWidgets.QApplication.font())
            font.setPixelSize(size)
            font.setWeight(QtGui.QFont.Weight.DemiBold if bold else QtGui.QFont.Weight.Normal)
            fonts[size, bold] = font
            metrics[size, bold] = QtGui.QFontMetricsF(font)
        return fonts[size, bold]

    widths = {}

    def measure(text, size, bold=False):
        key = (text, size, bold)
        if key not in widths:
            if len(widths) > 5000:
                widths.clear()
            font_of(size, bold)
            widths[key] = metrics[size, bold].horizontalAdvance(text)
        return widths[key]

    def colour_of(text):
        if text not in colours:
            value = QtGui.QColor(text[:7])
            if len(text) == 9:
                value.setAlpha(int(text[7:], 16))
            colours[text] = value
        return colours[text]

    def path_of(lines, closed=False):
        """Many polylines (lines, n, 2) as one QPainterPath, handed over as bytes: ten times quicker than point by point."""
        lines = np.asarray(lines, float)
        count, n = lines.shape[:2]
        if count == 0 or n < 2:
            return QtGui.QPainterPath()
        cells = np.empty((count, n), dtype=[("kind", ">i4"), ("x", ">f8"), ("y", ">f8")])
        cells["kind"], cells["kind"][:, 0] = 1, 0                # 0 move to, 1 line to
        safe = np.nan_to_num(np.clip(lines, -4e6, 4e6))
        cells["x"], cells["y"] = safe[..., 0], safe[..., 1]
        data = struct.pack(">i", count * n) + cells.tobytes() + struct.pack(">ii", (count - 1) * n, 1)
        stream, path = QtCore.QDataStream(QtCore.QByteArray(data)), QtGui.QPainterPath()
        stream >> path
        if path.elementCount() != count * n:                     # another Qt with another format: the slow way
            path = QtGui.QPainterPath()
            for line in safe.tolist():
                path.addPolygon(QtGui.QPolygonF([QtCore.QPointF(*p) for p in line]))
        if closed:
            path.closeSubpath()
        return path

    def pen_of(colour, width, dash):
        pen = QtGui.QPen(colour_of(colour))
        pen.setWidthF(width)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        if width <= 1:
            pen.setCosmetic(True)
        if dash:
            pen.setDashPattern([d / max(1.0, width) for d in dash])
        return pen

    def paint(p, ops, ratio=1.0, quick=True):
        """Draw the shapes. Rays are one pixel of the screen wide, which is quick; on a screen with 150 % or more they are wider once nothing
        moves any more (not *quick*)."""
        smooth = QtGui.QPainter.RenderHint.Antialiasing
        p.setRenderHint(smooth, True)
        clips = 0
        try:
            for o in ops:
                kind = o[0]
                if kind == "line":
                    straight = o[1] == o[3] or o[2] == o[4]
                    p.setRenderHint(smooth, not straight)
                    p.setPen(pen_of(o[5], o[6], o[7]))
                    p.drawLine(QtCore.QPointF(o[1], o[2]), QtCore.QPointF(o[3], o[4]))
                    p.setRenderHint(smooth, True)
                elif kind == "rays":
                    lines, width = o[1], o[3]
                    if ratio >= 1.5 and width == 0 and not quick:
                        width = 1.0001
                    if width > 1 and len(lines) > 4:                 # one wide path would take seconds: Qt joins all of it to one outline
                        p.setPen(pen_of(o[2], width, o[4]))
                        p.setBrush(Qt.BrushStyle.NoBrush)
                        for line in lines:
                            p.drawPath(path_of(line[None]))
                        continue
                    rough = quick and ratio >= 1.5 and width <= 1    # small pixels in motion: smooth edges cannot be seen, but cost a third of the time
                    p.setRenderHint(smooth, not rough)
                    p.strokePath(path_of(lines), pen_of(o[2], width, o[4]))
                    p.setRenderHint(smooth, True)
                elif kind == "poly":
                    path = path_of(np.asarray(o[1], float)[None], o[6])
                    if o[5]:
                        p.fillPath(path, colour_of(o[5]))
                    if o[2]:
                        p.strokePath(path, pen_of(o[2], o[3], o[4]))
                elif kind == "marks":
                    points, shape, size, colour = np.asarray(o[1], float), o[2], o[3], colour_of(o[4])
                    if shape in ("dot", "disc"):
                        pen = QtGui.QPen(colour, size)
                        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                        p.setPen(pen)
                        p.drawPoints([QtCore.QPointF(x, y) for x, y in points.tolist()])
                        continue
                    for line, full in draw.mark(shape, 0.0, 0.0, size):
                        path = path_of(points[:, None, :] + np.asarray(line, float)[None])
                        p.fillPath(path, colour) if full else p.strokePath(path, QtGui.QPen(colour, 1.0 if size < 5 else 1.4))
                elif kind == "rect":
                    box = QtCore.QRectF(*o[1:5])
                    if o[5]:
                        p.fillRect(box, colour_of(o[5]))
                    if o[6]:
                        p.setRenderHint(smooth, False)
                        p.setPen(QtGui.QPen(colour_of(o[6]), 1))
                        p.setBrush(Qt.BrushStyle.NoBrush)
                        p.drawRect(box)
                        p.setRenderHint(smooth, True)
                elif kind == "text":
                    _, x, y, text, colour, size, align, bold = o
                    p.setFont(font_of(size, bold))
                    p.setPen(colour_of(colour))
                    m = metrics[size, bold]
                    x -= {"l": 0.0, "c": 0.5, "r": 1.0}[align[0]] * measure(text, size, bold)
                    y += {"t": m.ascent(), "m": (m.ascent() - m.descent()) / 2, "b": -m.descent()}[align[1]]
                    p.drawText(QtCore.QPointF(x, y), text)
                elif kind == "clip":
                    p.save()
                    clips += 1
                    p.setClipRect(QtCore.QRectF(*o[1:5]), Qt.ClipOperation.IntersectClip)
                elif kind == "end":
                    if clips == 0:
                        raise ValueError("unmatched end of lens drawing clip")
                    p.restore()
                    clips -= 1
            if clips:
                raise ValueError("unclosed lens drawing clip")
        finally:
            for _ in range(clips):
                p.restore()

    def image_of(ops, width, height, scale):
        image = QtGui.QImage(round(width * scale), round(height * scale), QtGui.QImage.Format.Format_RGB32)
        if image.isNull():
            raise MemoryError("not enough memory for a picture of %d x %d" % (width * scale, height * scale))
        image.setDevicePixelRatio(scale)
        with QtGui.QPainter(image) as p:
            paint(p, ops, scale, quick=False)
        return image

    def undo_icon(back):
        pixmap = QtGui.QPixmap(80, 80)
        pixmap.setDevicePixelRatio(2)
        pixmap.fill(Qt.GlobalColor.transparent)
        with QtGui.QPainter(pixmap) as p:
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
            if not back:
                p.translate(40, 0)
                p.scale(-1, 1)
            pen = QtGui.QPen(QtGui.QColor(studio_theme.colour("text")), 3.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            path = QtGui.QPainterPath(QtCore.QPointF(9, 15))
            path.lineTo(24, 15)
            path.cubicTo(35, 15, 35, 31, 24, 31)
            path.lineTo(15, 31)
            path.moveTo(15, 8)
            path.lineTo(8, 15)
            path.lineTo(15, 22)
            p.drawPath(path)
        faint = QtGui.QPixmap(pixmap.size())                     # Qt's own grey can hardly be told from the usual colour on a dark ground
        faint.setDevicePixelRatio(2)
        faint.fill(Qt.GlobalColor.transparent)
        with QtGui.QPainter(faint) as p:
            p.setOpacity(0.35)
            p.drawPixmap(0, 0, pixmap)
        sign = QtGui.QIcon(pixmap)
        sign.addPixmap(faint, QtGui.QIcon.Mode.Disabled)
        return sign

    # -- the parts -------------------------------------------------------------------- #
    class Part(QtWidgets.QWidget):
        """A drawing made of shapes: ``ops(width, height)`` says what."""

        def __init__(self, pane, make, name):
            super().__init__(pane)
            self.pane, self.make = pane, make
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
            self.setAccessibleName(name)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            tips.watch(self, self.cut_here)

        def cut_here(self, _point):
            done = []
            for kind, *rest in self.make(self.width(), self.height()) if self.pane.model else ():
                if kind == "text" and isinstance(rest[2], tips.Cut):
                    x, y, text, _ink, size, anchor, bold = rest
                    wide, high = measure(text, size, bold), 1.4 * size
                    done.append((QtCore.QRectF(x - wide * {"l": 0, "c": .5, "r": 1}[anchor[0]], y - high * {"t": 0, "m": .5}.get(anchor[1], 1), wide, high), text.whole))
            return done

        @guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:
                try:
                    ops = self.make(self.width(), self.height()) if self.pane.model else [("rect", 0, 0, self.width(), self.height(), draw.palette(theme())["ground"], None)]
                    paint(p, ops, self.devicePixelRatioF(), self.pane.moving())
                except Exception as exc:                         # noqa: BLE001 - a drawing that fails says why; the window stays
                    c = draw.palette(theme())
                    p.resetTransform()
                    p.setClipping(False)
                    p.fillRect(self.rect(), colour_of(c["ground"]))
                    p.setPen(colour_of(c["err"]))
                    p.drawText(self.rect().adjusted(8, 8, -8, -8), int(Qt.TextFlag.TextWordWrap), "%s: %s" % (type(exc).__name__, exc))

    class Head(Part):
        """Focal length and F-number; fields and wavelengths, which a click shows or hides."""

        def __init__(self, pane):
            super().__init__(pane, self._ops, "")
            self.places = []

        def _ops(self, width, _height):
            ops, self.places = draw.head(self.pane.model, width, theme(), measure, self.pane.head_left())
            return ops

        def mousePressEvent(self, event):
            for x, y, w, h, kind, number in self.places:
                if event.button() == Qt.MouseButton.LeftButton and x <= event.position().x() <= x + w and y <= event.position().y() <= y + h:
                    model = self.pane.model
                    (model.show_field if kind == "field" else model.show_wavelength)(number)
                    self.pane.refresh()
                    return
            super().mousePressEvent(event)

    class Canvas(Part):
        """The section. Wheel: zoom at the mouse; click: select; drag a surface: move it (near the axis) or bend it (further out); drag beside it:
        move the drawing; double click: the whole lens."""

        def __init__(self, pane):
            super().__init__(pane, self._ops, pane.t("Lens drawing"))
            self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
            self.setMouseTracking(True)
            self.cursor_at, self.cursor, self.meant = None, None, None
            self._press, self._mode, self._target, self._fit = None, None, None, False
            self._timer = QtCore.QTimer(self, singleShot=True, interval=0)
            self._timer.timeout.connect(self._follow)
            self.settled = QtCore.QTimer(self, singleShot=True, interval=150)
            self.settled.timeout.connect(self.update)
            self.steps = 0                                       # how often a drag was computed, for the tests

        def _ops(self, width, height):
            return draw.section(self.pane.model, width, height, theme(), measure, draft=self.pane.model.dragging)

        def paintEvent(self, event):
            super().paintEvent(event)
            self.pane.painted.emit(self.pane.serial)

        def viewport(self):
            return self

        def size_now(self):
            return self.width(), self.height()

        # what the service asks before it opens the menu
        def point_at(self, point):
            self.cursor_at = (point.x(), point.y()) if point is not None and self.rect().contains(point) else None
            self.cursor = self._mm()

        def _mm(self):
            if self.cursor_at is None or self.pane.model is None:
                return None
            return tuple(float(v) for v in draw.Frame(self.pane.model, *self.size_now()).mm(*self.cursor_at))

        def _surface_at(self, x, y):
            """(surface 0-based, "move" or "bend") under the mouse."""
            model, frame = self.pane.model, draw.Frame(self.pane.model, *self.size_now())
            for hx, hy, how in draw.handles(model, frame):       # the handles of the selected surface come first
                if abs(hx - x) <= 7 and abs(hy - y) <= 7:
                    return model.selection[1], how
            found = [e for e in model.pick(x, y, self.size_now()) if e[0] == "surface"][:1]
            if not found or found != model.pick(x, y, self.size_now())[:1]:
                return None
            i = found[0][1]
            ideal = model.now["system"]["surfaces"][i].get("f") is not None
            return i, "move" if ideal or abs(frame.mm(x, y)[1]) < 0.5 * model.result.semi[i] else "bend"

        def mousePressEvent(self, event):
            if self.pane.model is None or event.button() not in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
                return super().mousePressEvent(event)
            x, y = event.position().x(), event.position().y()
            self._press, self._mode, self._last = (x, y), None, (x, y)
            self._target = self._surface_at(x, y) if event.button() == Qt.MouseButton.LeftButton else None

        def mouseMoveEvent(self, event):
            self.cursor_at = (event.position().x(), event.position().y())
            if self._press and self._mode is None:
                away = abs(self.cursor_at[0] - self._press[0]) + abs(self.cursor_at[1] - self._press[1])
                if away >= max(3, QtWidgets.QApplication.startDragDistance() // 2):
                    self._begin()
            if not self._timer.isActive():
                self._timer.start()                              # several movements that wait become one

        def _begin(self):
            model = self.pane.model
            if self._target is None:
                self._mode = "pan"
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                return
            frame = draw.Frame(model, *self.size_now())
            i, how = self._target
            self._fit = model.view["mode"] == "fit"
            model.view.update(mode="free", scale=frame.scale, at=frame.at)           # the drawing must not grow or shrink under the mouse
            model.grab(i + 1, how, frame.mm(*self._press))
            self._mode = "surface"
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            self.pane.refresh()

        def _follow(self):
            """The mouse has moved: at most once per turn of the event loop."""
            model = self.pane.model
            if model is None or self.cursor_at is None:
                return
            self.cursor = self._mm()
            if self._mode == "pan":
                model.pan(self.cursor_at[0] - self._last[0], self.cursor_at[1] - self._last[1], self.size_now())
                self._last = self.cursor_at
                self.pane.view_moved()
            elif self._mode == "surface":
                self.steps += 1
                if model.drag_to(self.cursor[0]):
                    self.pane.refresh()
            elif self._press is None:
                under = self._surface_at(*self.cursor_at)
                self.setCursor(Qt.CursorShape.SizeHorCursor if under else Qt.CursorShape.ArrowCursor)
                self.pane.tell(under)

        def mouseReleaseEvent(self, event):
            if self._press is None:
                return super().mouseReleaseEvent(event)
            x, y = event.position().x(), event.position().y()
            mode, self._mode, self._press = self._mode, None, None
            self._timer.stop()
            self.cursor_at = (x, y)
            self.unsetCursor()
            if mode == "surface":
                self.pane.model.drag_to(self._mm()[0])
                self._end(self.pane.model.drop())
            elif mode is None and event.button() == Qt.MouseButton.LeftButton:
                self.pane.model.click(x, y, self.size_now())
                self.pane.selection_changed()

        def _end(self, changed):
            model = self.pane.model
            if self._fit:
                model.view["mode"] = "fit"
            self.pane.refresh()
            self.pane.selection_changed(changed)

        def cancel(self):
            """Escape during a drag."""
            held = self._mode == "surface" and self.pane.model.cancel()
            self._mode = self._press = None
            self.unsetCursor()
            if held:
                self._end(False)
            return held

        def mouseDoubleClickEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton and self.pane.model:
                self.pane.zoom("fit")

        def leaveEvent(self, event):
            self.cursor_at = self.cursor = None
            self.pane.tell()
            super().leaveEvent(event)

        def wheelEvent(self, event):
            turn = event.angleDelta().y() or event.pixelDelta().y()
            if turn and self.pane.model and self._mode is None:
                self.pane.model.zoom_at(1.25 ** (turn / 120.0), event.position().x(), event.position().y(), self.size_now())
                self.pane.view_moved()
            event.accept()

        def keyPressEvent(self, event):
            if not (self.pane.model and self.pane.key(event)):
                super().keyPressEvent(event)

        def focusInEvent(self, event):
            super().focusInEvent(event)
            self.update()

    class Cells(QtCore.QAbstractTableModel):
        """Surface table or values. A cell is text or ``(text, changed, editable)``."""

        def __init__(self, pane, columns, edit=None):
            super().__init__(pane)
            self.pane, self.columns, self.edit = pane, columns, edit
            self.top, self.rows, self.chosen, self.heads = [""] * columns, [], None, set()

        def put(self, top, rows, chosen=None):
            rows = [list(r) + [""] * (self.columns - len(r)) for r in rows]
            heads = {i for i, r in enumerate(rows) if isinstance(r[0], str) and r[0].startswith("§")}
            for i in heads:
                rows[i][0] = rows[i][0][1:]
            same, top = len(rows) == len(self.rows), list(top) + [""] * (self.columns - len(top))
            if not same:
                self.beginResetModel()
            old_top, self.top, self.rows, self.chosen, self.heads = self.top, top, rows, chosen, heads
            if not same:
                self.endResetModel()
            elif rows:
                self.dataChanged.emit(self.index(0, 0), self.index(len(rows) - 1, self.columns - 1))
            if old_top != top:
                self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, self.columns - 1)

        def rowCount(self, parent=QtCore.QModelIndex()):
            return 0 if parent.isValid() else len(self.rows)

        def columnCount(self, parent=QtCore.QModelIndex()):
            return 0 if parent.isValid() else self.columns

        def cell(self, index):
            cell = self.rows[index.row()][index.column()]
            return cell if isinstance(cell, tuple) else (cell, False, False)

        def data(self, index, role=Qt.ItemDataRole.DisplayRole):
            if not index.isValid() or index.row() >= len(self.rows):
                return None
            if role == Qt.ItemDataRole.DisplayRole:
                return self.cell(index)[0]
            if role == Qt.ItemDataRole.EditRole:
                return self.cell(index)[0]
            if role == Qt.ItemDataRole.TextAlignmentRole:
                left = index.column() == 0 or self.edit is None and index.column() == 1 and index.row() in self.pane.wide_rows
                return int((Qt.AlignmentFlag.AlignLeft if left else Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter)
            if role not in (Qt.ItemDataRole.ForegroundRole, Qt.ItemDataRole.BackgroundRole, Qt.ItemDataRole.FontRole):
                return None
            c = draw.palette(theme())
            if role == Qt.ItemDataRole.ForegroundRole:
                return colour_of(c["warn"] if self.cell(index)[1] else c["title"] if index.row() in self.heads else c["text"])
            if role == Qt.ItemDataRole.BackgroundRole and (index.row() == self.chosen or index.row() in self.heads):
                return colour_of(c["hover"] if index.row() == self.chosen else c["bg1"])
            if role == Qt.ItemDataRole.FontRole and (index.row() in self.heads or index.row() == self.chosen and index.column() == 0):
                return font_of(draw.TEXT, True)
            return None

        def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
            if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
                return self.top[section]
            if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.TextAlignmentRole:
                return int((Qt.AlignmentFlag.AlignLeft if section == 0 else Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter)
            return None

        def flags(self, index):
            flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
            return flags | Qt.ItemFlag.ItemIsEditable if index.isValid() and self.edit and self.cell(index)[2] else flags

        def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
            return role == Qt.ItemDataRole.EditRole and str(value) != self.cell(index)[0] and self.edit(index.row(), index.column(), value)

    class Table(QtWidgets.QTableView):
        """A quiet table: no numbers at the left, no focus unless the person clicks into it."""

        def __init__(self, pane, cells, name):
            super().__init__(pane)
            self.pane, self.cells, self.wide, self.sizes = pane, cells, (), []
            self.setModel(cells)
            self.setAccessibleName(name)
            self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
            self.setShowGrid(False)
            self.setWordWrap(False)
            self.setTabKeyNavigation(False)
            self.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked | QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed
                                 | QtWidgets.QAbstractItemView.EditTrigger.AnyKeyPressed)
            self.setFont(font_of(draw.TEXT, False))
            self.verticalHeader().hide()
            self.verticalHeader().setMinimumSectionSize(10)
            self.verticalHeader().setDefaultSectionSize(20)
            bar = self.horizontalHeader()
            bar.setFont(font_of(draw.TEXT, True))
            bar.setFixedHeight(22)
            bar.setMinimumSectionSize(0)
            bar.setHighlightSections(False)
            bar.setTextElideMode(Qt.TextElideMode.ElideRight)
            bar.setSectionsClickable(False)
            self.dress()

        def dress(self):
            c = draw.palette(theme())
            self.setStyleSheet(
                "QTableView { background: %s; color: %s; border: none; border-radius: 0; padding: 0; selection-background-color: %s; selection-color: %s; }"
                "QTableView::item { padding: 0 5px; border: none; }"
                "QHeaderView { background: %s; border: none; } QHeaderView::section { background: %s; color: %s; border: none; padding: 0 5px; font-weight: 600; }"
                "QLineEdit { background: %s; color: %s; border: 1px solid %s; border-radius: 0; padding: 0 3px; min-height: 0; }"
                % (c["ground"], c["text"], c["hover"], c["text"], c["bg1"], c["bg1"], c["title"], c["ground"], c["text"], c["accent"]))

        def columns(self, count, squeeze, grow=False):
            """Every column as wide as its longest text; the rest of the room is shared. When there is not enough, the columns in *squeeze* give
            way (their texts end in "…"); after that the table can be moved sideways. *grow*: not narrower than before, for a drag."""
            cells, sizes = self.cells, []
            for n in range(count):
                texts = [(measure(cells.top[n], draw.TEXT, True) if n or not squeeze else 0)]
                for i, row in enumerate(cells.rows):
                    cell = row[n][0] if isinstance(row[n], tuple) else row[n]
                    if cell and not (n and i in self.wide):
                        texts.append(measure(cell, draw.TEXT, i in cells.heads or i == cells.chosen))
                sizes.append(max(30, int(max(texts)) + 19))
            if grow and len(self.sizes) == count:
                sizes = [max(a, b) for a, b in zip(sizes, self.sizes)]
            self.sizes = list(sizes)
            bar = self.verticalScrollBar()
            long = self.cells.rowCount() * 20 + 22 > self.height()
            room = max(1, self.width() - (bar.sizeHint().width() if long else 0))
            if not squeeze and room < sum(sizes) <= room + 60:   # a few pixels: better two texts with "…" than a table that has to be moved
                squeeze = (2, 0)
            for n in squeeze:
                sizes[n] -= max(0, min(sum(sizes) - room, sizes[n] - 56))
            spare = room - sum(sizes)
            if spare > 0:
                sizes = [s + spare // count for s in sizes]
                sizes[-1] += spare - spare // count * count
            sizes += [0] * (cells.columns - count)
            for i, size in enumerate(sizes):
                if self.isColumnHidden(i) != (size == 0):
                    self.setColumnHidden(i, size == 0)
                if size and self.columnWidth(i) != size:
                    self.setColumnWidth(i, size)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.pane._shape_columns()

        def picked(self):
            """The selected cells as rows of text, or None."""
            cells = sorted((i.row(), i.column()) for i in self.selectedIndexes())
            if not cells:
                return None
            left, right = min(c for _, c in cells), max(c for _, c in cells)
            return [[self.cells.cell(self.cells.index(r, c))[0] if (r, c) in set(cells) else "" for c in range(left, right + 1)] for r in sorted({r for r, _ in cells})]

        def event(self, event):
            if event.type() == QtCore.QEvent.Type.ShortcutOverride and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right) and event.modifiers() in (
                    Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier):
                event.accept()                                   # inside of the table they walk through the cells, not through the results of the window
                return True
            return super().event(event)

        def keyPressEvent(self, event):
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.currentIndex().isValid() and self.cells.flags(self.currentIndex()) & Qt.ItemFlag.ItemIsEditable:
                self.edit(self.currentIndex())
            elif event.key() == Qt.Key.Key_Escape and self.pane.key(event):
                return
            else:
                super().keyPressEvent(event)

    class LensPane(Overlays, QtWidgets.QWidget):
        """The pane for lenses; the methods are those of ``fullseye_view_service.PANE``."""

        kind = "lens"
        COPIES = ("picture", "values", "surfaces", "cells")
        COMMANDS = models.LensModel.COMMANDS
        painted = QtCore.Signal(int)
        status = QtCore.Signal(str)
        view_changed = QtCore.Signal()
        said = QtCore.Signal(str)
        selected = QtCore.Signal(object)
        edited = QtCore.Signal(str)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.model, self.item, self.serial, self.code = None, None, 0, language()
            self.file_name, self.wide_rows, self._spans, self.form = "lens.png", (), None, ""
            self.setMinimumSize(200, 150)
            self.setAutoFillBackground(True)
            self.head = Head(self)
            self.canvas = Canvas(self)
            self.spots = Part(self, lambda w, h: draw.spots(self.model, w, h, theme(), measure), self.t("Spots"))
            self.curves = Part(self, lambda w, h: draw.curves(self.model, w, h, theme(), measure), self.t("Curves"))
            self.table = Table(self, Cells(self, 5, self.edit_cell), self.t("Surfaces"))
            self.values = Table(self, Cells(self, 5), self.t("Values"))
            self.table.selectionModel().currentRowChanged.connect(self._row_chosen)
            self.tabs = QtWidgets.QTabBar(self)
            self.tabs.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.tabs.setExpanding(True)
            self.tabs.setDrawBase(False)
            self.tabs.setUsesScrollButtons(False)
            self.tabs.setElideMode(Qt.TextElideMode.ElideRight)
            tips.watch(self.tabs, lambda _point: tips.in_tabs(self.tabs))
            for part in (self.table, self.values):
                tips.watch(part.viewport(), lambda point, t=part: tips.in_cell(t, point))
            for name in ("Values", "Surfaces", "Spots", "Curves"):
                self.tabs.addTab(self.t(name))
            self.tabs.currentChanged.connect(self._tab_chosen)
            self.setFocusProxy(self.canvas)
            self._quiet, self._turn, self._cycle, self._before = False, 0, 3, 0.0
            self._later = QtCore.QTimer(self, singleShot=True, interval=0)
            self._later.timeout.connect(self.refresh)
            self._make_actions()
            self.dress()

        def t(self, words):
            return tr(words, self.code)

        def dress(self):
            c = draw.palette(theme())
            colours = self.palette()
            colours.setColor(QtGui.QPalette.ColorRole.Window, colour_of(c["line"]))
            self.setPalette(colours)
            self.tabs.setStyleSheet(
                "QTabBar { background: %s; font-size: 12px; } QTabBar::tab { background: %s; color: %s; border: none; border-bottom: 2px solid %s; padding: 0 4px; margin: 0; "
                "min-width: 20px; height: 22px; } QTabBar::tab:selected { color: %s; border-bottom: 2px solid %s; }" % (c["bg1"], c["bg1"], c["muted"], c["bg1"], c["text"], c["accent"]))
            self.table.dress()
            self.values.dress()

        # -- actions -------------------------------------------------------------------- #
        def _action(self, text, sign, run, *keys):
            action = QtGui.QAction(self.t(text), self)
            action.setToolTip(self.t(text) + (" (%s)" % keys[0] if keys else ""))
            if sign in ("undo", "redo"):
                action.setIcon(undo_icon(sign == "undo"))
            elif sign and studio_icon:
                action.setIcon(studio_icon(QtGui, QtCore, sign))
            action.setShortcuts([QtGui.QKeySequence(k) for k in keys])
            action.triggered.connect(lambda _checked=False: run())
            self.addAction(action)
            return action

        def _make_actions(self):
            a = self._action
            self.actions_by_name = {
                "fit": a("Whole lens", "fit", lambda: self.zoom("fit"), "Ctrl+0"),
                "zoom_in": a("Zoom in", "zin", lambda: self.zoom("in"), "Ctrl+=", "Ctrl++"),
                "zoom_out": a("Zoom out", "zout", lambda: self.zoom("out"), "Ctrl+-"),
                "undo": a("Undo", "undo", lambda: self._do("undo"), "Ctrl+Z"),
                "redo": a("Redo", "redo", lambda: self._do("redo"), "Ctrl+Y", "Ctrl+Shift+Z"),
                "reset": a("Back to the start values", None, lambda: self._do("reset")),
                "side": a("Rays from the other side", None, lambda: self._do("side %s" % ("object" if self.model and self.model.side == "image" else "image"))),
                "colour": a("Colours by wavelength", None, lambda: self._do("colour %s" % ("field" if self.model and self.model.colour == "wavelength" else "wavelength"))),
                "lost": a("Show lost rays", None, lambda: self._do("lost %s" % ("off" if self.model and self.model.lost else "on"))),
                "stretch": a("Stretch the height", None, lambda: self._do("stretch %s" % (1 if self.model and self.model.view["stretch"] != 1 else 3))),
                "copy": a("Copy values", "copy", self._copy_native, "Ctrl+C"),
                "copy_picture": a("Copy as picture", None, lambda: self._copy_and_say("picture"), "Ctrl+Shift+C"),
                "copy_surfaces": a("Copy surface table", None, lambda: self._copy_and_say("surfaces")),
                "save": a("Save…", "save", self.save_dialog, "Ctrl+S"),
            }
            for name in ("side", "colour", "lost", "stretch"):
                self.actions_by_name[name].setCheckable(True)

        def tool_actions(self):
            return [self.actions_by_name[n] for n in ("fit", "zoom_in", "zoom_out", "undo", "redo", "copy", "save")]

        def menu_actions(self):
            a = self.actions_by_name
            return [a["fit"], a["zoom_in"], a["zoom_out"], None, a["undo"], a["redo"], a["reset"], None, a["side"], a["colour"], a["lost"], a["stretch"], None,
                    a["copy_picture"], a["copy"], a["copy_surfaces"], None, a["save"]]

        def _states(self):
            a, m = self.actions_by_name, self.model
            for name, on in (("undo", m and m.can_undo()), ("redo", m and m.can_redo()), ("reset", m and m.changed)):
                a[name].setEnabled(bool(on))
            for name, on in (("side", m and m.side == "image"), ("colour", m and m.colour == "wavelength"), ("lost", m and m.lost),
                             ("stretch", m and m.view["stretch"] != 1.0)):
                a[name].setChecked(bool(on))

        def _do(self, text):
            """A command from a button or a key: what goes wrong is said, not raised."""
            try:
                self.command(text)
            except ValueError as exc:
                self._failed(exc)
                self._states()

        def _failed(self, exc):
            self.said.emit(self.t("not changed: %s") % reason(exc, self.code))

        def command(self, text):
            """Everything the mouse can do, as text (see ``LensModel.command``); returns the sentence of the model."""
            if self.model is None:
                raise ValueError("the window is empty")
            before, chosen = self.model.now, self.model.selection
            self.canvas.cancel()
            try:
                return self.model.command(text)
            finally:
                self.refresh()
                if self.model.now is not before or self.model.selection != chosen:
                    self.selection_changed(self.model.now is not before)

        # -- content -------------------------------------------------------------------- #
        def set_content(self, item, serial, keep=True):
            """The lens of a message. Zoom, selection and panel stay where they make sense; the same lens again keeps its edits, too."""
            old = self.model
            if "_lens" not in item and self.item is not None and old is not None and models._same_lens(self.item, item):
                item["_lens"] = old
            model = models.unpack(item)                          # ValueError: the old lens stays
            model.code = self.code
            model.result                                         # noqa: B018 - what cannot be computed fails here, not while drawing
            self.canvas.cancel()
            if keep and old is not None and old is not model:
                model.keep_from(old)
            self.model, self.item, self.serial = model, item, serial
            model.hidden = self.hidden
            self.canvas.settled.start()                          # the first drawing comes quickly, the finest lines a moment later
            self.refresh()
            self.arrange()
            if old is not model and (old is None or old.selection != model.selection):
                self.selected.emit(self.marked())
            self.view_changed.emit()

        def refresh(self):
            """After any change: every part follows."""
            m = self.model
            if m is None:
                return
            if m.dragging:                                       # the drawing follows every movement; spots, curves and tables take turns
                now = time.perf_counter()
                step, self._before = now - self._before, now
                self._cycle = 6 if 0.031 < step < 0.3 else 3 if step < 0.022 else self._cycle          # a slow computer: every other time
                self._turn = (self._turn + 1) % self._cycle
                for part in (self.head, self.canvas, (self.spots, self.curves, None, None, None, None)[self._turn]):
                    if part is not None:
                        part.update()
                if self._turn != 2:
                    self.tell()
                    return
            self._quiet = True
            try:
                top, rows = m.surface_table()
                chosen = m.selection[1] + 1 if m.selection and m.selection[0] == "surface" else None
                self.table.cells.put(top, rows, chosen)
                values = m.values()
                self.wide_rows = set(values["wide"])
                self.values.cells.put([values["title"].split(" · ")[0], *values["head"][1:]], values["rows"])
                self._shape_values(values)
                if self.tabs.currentIndex() != models.PANELS.index(m.panel):
                    self.tabs.setCurrentIndex(models.PANELS.index(m.panel))
                    self.arrange()
            finally:
                self._quiet = False
            if not m.dragging:
                self._states()
                for part in (self.head, self.canvas, self.spots, self.curves):
                    part.update()
            self.tell()

        def _shape_values(self, values):
            count = len(values["head"])
            if count == 3 and not any(row[2] for row in values["rows"]):
                count = 2                                        # nothing has changed: the room is for the names
            spans = (count, tuple(values["wide"]), len(values["rows"]))
            if spans != self._spans:
                if self._spans is None or self._spans[0] != count or self.form == "wide":
                    self.values.sizes = []
                self._spans = spans
                self.values.wide = self.wide_rows
                self.values.clearSpans()
                for row in values["wide"] if count > 2 else ():
                    self.values.setSpan(row, 1, 1, count - 1)
            self._shape_columns()

        def _shape_columns(self):
            if self.model is not None:
                self.table.columns(5, (), self.model.dragging)
                self.values.columns(self._spans[0] if self._spans else 3, (0, 2) if self._spans and self._spans[0] == 3 else (0, 1) if self._spans and self._spans[0] == 2 else (0,), self.model.dragging)

        def _row_chosen(self, index, _old):
            if not self._quiet and self.model and 1 <= index.row() <= self.model.count:
                self.model.select_surface(index.row())
                self.selection_changed()

        def _tab_chosen(self, index):
            if not self._quiet and self.model:
                self.model.set_panel(models.PANELS[index])
                self.arrange()

        def edit_cell(self, row, column, text):
            """The person has typed into the surface table."""
            try:
                changed = self.model.edit_cell(row, column, text)
            except ValueError as exc:
                self._failed(exc)
                return False
            self._later.start()                                  # the table closes its editor first
            if changed:
                self.edited.emit(self.model.sentence())
            return True

        def selection_changed(self, edited=False):
            self.refresh()
            m = self.model
            if m.selection and m.selection[0] == "surface":
                self.table.scrollTo(self.table.cells.index(m.selection[1] + 1, 0))
            self.selected.emit(self.marked())
            if edited:
                self.edited.emit(m.sentence())

        # -- places --------------------------------------------------------------------- #
        def head_left(self):
            """The service lays its buttons over the left end of the head line: the text begins to their right."""
            tools = self.findChild(QtWidgets.QWidget, "view_tools", Qt.FindChildOption.FindDirectChildrenOnly)
            return tools.x() + tools.width() + 10 if tools is not None and not tools.isHidden() else 8

        def arrange(self):
            self.form, places = layout(self.width(), self.height(), len(self.table.cells.rows))
            self.head.setGeometry(0, 0, self.width(), draw.HEAD)
            for name in ("canvas", "tabs", *models.PANELS):
                part, on = getattr(self, name), name in places and (self.form == "wide" or name in ("canvas", "tabs") or self.model is None or name == self.model.panel)
                if name in places:
                    part.setGeometry(*places[name])
                part.setVisible(on)
            self._shape_columns()

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.arrange()

        def changeEvent(self, event):
            if event.type() == QtCore.QEvent.Type.StyleChange and hasattr(self, "table") and getattr(self, "_theme", None) != theme():
                self._theme = theme()
                self.dress()
            super().changeEvent(event)

        # -- view ------------------------------------------------------------------------ #
        def zoom(self, how):
            if self.model:
                self.model.set_zoom(how, size=self.canvas.size_now())
                self.view_moved()

        def moving(self):
            """Is somebody dragging or zooming at this moment?"""
            return self.canvas.settled.isActive() or bool(self.model and self.model.dragging)

        def view_moved(self):
            self.canvas.settled.start()
            self.canvas.update()
            self.tell()
            self.view_changed.emit()

        def view(self):
            if self.model is None:
                return {}
            frame = draw.Frame(self.model, *self.canvas.size_now())
            z, y = frame.mm(0, frame.y + frame.h)
            return {"zoom": round(frame.scale / draw.REAL, 3), "mode": self.model.view["mode"],
                    "area": [round(float(v), 4) for v in (z, y, frame.w / frame.scale, frame.h / (frame.scale * frame.stretch))]}

        def set_view(self, zoom=None, at=None, area=None):
            if self.model is None:
                raise ValueError("the window is empty")
            self.model.set_zoom(zoom, at, area, size=self.canvas.size_now())
            self.view_moved()

        def tell(self, under=None):
            """The line at the bottom of the window: what is under the mouse first, then what is shown."""
            m = self.model
            if m is None:
                return
            frame, parts = draw.Frame(m, *self.canvas.size_now()), []
            if m.dragging and m.selection:
                s = m.now["system"]["surfaces"][m.selection[1]]
                parts.append("S%d: R = %s mm, z = %s mm" % (m.selection[1] + 1, show(s["R"]), show(float(m.result.z[m.selection[1]]))))
            elif self.canvas.cursor is not None:
                parts.append("z = %.2f, y = %.2f mm" % self.canvas.cursor)
                if under:
                    parts.append(self.t("drag: move %s" if under[1] == "move" else "drag: bend %s") % ("S%d" % (under[0] + 1)))
            parts.append("%s: %d" % (self.t("Surfaces"), m.count))
            parts.append("× %s" % show(frame.scale / draw.REAL, 2))
            if m.note:
                parts.append(m.note)
            self.status.emit("   ·   ".join(parts))

        # -- keys ------------------------------------------------------------------------ #
        def key(self, event):
            """The keys of the drawing. Left and right belong to the window (its last results), so moving a surface needs Ctrl."""
            m, key, mods = self.model, event.key(), event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            control, shift = mods == Qt.KeyboardModifier.ControlModifier, mods == Qt.KeyboardModifier.ShiftModifier
            arrows = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
            surface = m.selection[1] + 1 if m.selection and m.selection[0] == "surface" else None
            if key == Qt.Key.Key_Escape:
                if self.canvas.cancel():
                    return True
                if m.selection:
                    m.clear_selection()
                    self.selection_changed()
                    return True
                return False
            if key in arrows and shift:
                m.pan(-40 * arrows[key][0], -40 * arrows[key][1], self.canvas.size_now())
                self.view_moved()
            elif key in arrows and control and surface:
                dz = arrows[key][0] * draw.nice(3.0 / draw.Frame(m, *self.canvas.size_now()).scale)
                rim = m.result.semi[surface - 1]
                try:
                    m.move(surface, dz) if dz else m.bend(surface, rim, -0.004 * arrows[key][1] * rim)
                except ValueError as exc:
                    self._failed(exc)
                self.selection_changed(True)
            elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down) and not mods:
                m.step(arrows[key][1])
                self.selection_changed()
            elif key in (Qt.Key.Key_F2, Qt.Key.Key_Return, Qt.Key.Key_Enter) and surface:
                m.set_panel("table")
                self.refresh()
                self.arrange()
                self.table.setFocus(Qt.FocusReason.ShortcutFocusReason)              # the person has asked for it
                index = self.table.cells.index(surface, 1)
                self.table.setCurrentIndex(index)
                self.table.edit(index)
            elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus, Qt.Key.Key_0):
                self.zoom({Qt.Key.Key_Minus: "out", Qt.Key.Key_0: "fit"}.get(key, "in"))
            elif key == Qt.Key.Key_P:
                m.set_panel(models.PANELS[(models.PANELS.index(m.panel) + 1) % len(models.PANELS)])
                self.refresh()
            else:
                return False
            return True

        # -- for the list of windows and the AI ------------------------------------------- #
        def describe(self):
            if self.model is None:
                return {}
            return {"type": "lens", "note": self.model.sentence() + (" " + self.model.note if self.model.note else "")}

        def marked(self):
            m = self.model
            s = m.selection if m else None
            if not s:
                return None
            if s[0] == "surface":                                # "point" and "value" are what the list of windows prints
                info = m.surface_info(s[1] + 1)
                return {"surface": info["surface"], "point": [info["surface"]], "value": "radius %s mm, thickness %s mm, %s, free diameter %s mm" % (
                    show(info["radius"]), show(info["thickness"]), info["glass"], show(info["diameter"], 3))}
            info = m.ray_info(*(v + 1 for v in s[1:])) if m.result.rays is not None else {"loss": {"reason": m.result.trouble}}
            told = "lost: %s" % info["loss"]["reason"] if info["loss"] else "path %s mm" % show(info["path"])
            return {"ray": [v + 1 for v in s[1:]], "point": ["ray", *(v + 1 for v in s[1:])],
                    "value": "field %s, %s um, %s" % (m.field_name(s[1]), show(m.now["waves"][s[2]]), told)}

        def data(self):
            """The table R, t, n, k, free radius as it is now."""
            return [models.table_of(self.model.now["system"])] if self.model else []

        @staticmethod
        def thumbnail(item, width, height):
            return image_of(draw.section(models.unpack(item), width, height, theme(), measure), width, height, 2.0)

        # -- what lies over the lens ------------------------------------------------------ #
        def present(self):
            if self.model is None:
                return ()
            frame = draw.Frame(self.model, *self.canvas.size_now())
            return [name for name, there in (("names", frame.names), ("dimensions", frame.rows), ("scale", frame.foot), ("selection", self.model.selection)) if there]

        def overlays_changed(self):
            if self.model is not None:
                self.model.hidden = self.hidden
            self.canvas.update()

        # -- copy and save ---------------------------------------------------------------- #
        def picture(self, scale=2.0):
            """The parts as they are on the screen, without buttons: QImage and SVG text from the same shapes."""
            width, height = max(640, self.width()), max(480, self.height())
            ops = draw.report(self.model, width, height, theme(), measure)
            return image_of(ops, width, height, min(scale, 7600 / max(width, height))), draw.svg(ops, width, height, self.model.name or "lens")

        def copy(self, what=None):
            """Write the clipboard and return the note for the person. Only called when somebody asks for it."""
            if self.model is None:
                raise ValueError("the window is empty")
            what = what or "picture"
            if what == "picture":
                image, svg = self.picture()
                space = QtCore.QBuffer()
                space.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
                image.save(space, "PNG", 80)

                def content():
                    data = QtCore.QMimeData()
                    data.setImageData(image)
                    data.setData("image/png", space.data())
                    data.setData('application/x-qt-windows-mime;value="PNG"', space.data())
                    data.setData("image/svg+xml", QtCore.QByteArray(svg.encode("utf-8")))
                    return data
                to_clipboard(QtGui, content)
                return self.without(self.t("copied"))
            if what not in self.COPIES:
                raise ValueError("copy takes %s, not %r" % (", ".join(self.COPIES), what))
            rows = None
            if what == "cells":
                rows = next((t.picked() for t in (self.table, self.values) if t.hasFocus() and t.picked()), None) or self.table.picked() or self.values.picked()
                if rows is None:
                    raise ValueError("no cell is selected")
            elif what == "surfaces":
                top, rows = self.model.surface_table()
                rows = [top, *[[cell[0] for cell in row] for row in rows]]
            else:
                values = self.model.values()
                rows = [[values["title"]], values["head"], *[[cell.lstrip("§") for cell in row] for row in values["rows"]]]
            text = "\n".join("\t".join(row).rstrip("\t") for row in rows)

            def words():
                data = QtCore.QMimeData()
                data.setText(text)
                return data
            to_clipboard(QtGui, words)
            return self.t("copied")

        def _copy_native(self):
            """Ctrl+C: the selected cells when the person is in a table, else the values of the panel."""
            inside = any(t.hasFocus() and t.picked() for t in (self.table, self.values))
            self._copy_and_say("cells" if inside else "values")

        def _copy_and_say(self, what):
            try:
                self.said.emit(self.copy(what))
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(self.t("not copied: %s") % reason(exc, self.code))

        def save(self, path):
            """``.png``, ``.svg``, ``.csv``, ``.lens.json`` or ``.zmx``; never over the file from which the lens was read."""
            if self.model is None:
                raise ValueError("the window is empty")
            self.model.save(path, size=(max(960, min(4000, self.width())), max(600, min(3000, self.height()))), theme=theme())

        def save_dialog(self):
            if self.model is None:
                return
            dialog = QtWidgets.QFileDialog(self.window(), self.t("Save…").rstrip("…"), os.path.splitext(self.file_name)[0] + ".png",
                                           "PNG (*.png);;SVG (*.svg);;CSV (*.csv);;Lens (*.lens.json);;ZMX (*.zmx)")
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("png")
            dialog.filterSelected.connect(lambda text: dialog.setDefaultSuffix(text.partition("*.")[2].rstrip(")")))
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.fileSelected.connect(self._save_and_say)
            self.dialog = dialog
            dialog.open()

        def _save_and_say(self, path):
            try:
                self.save(path)
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(self.t("not saved: %s") % reason(exc, self.code))
            else:
                self.said.emit(self.saved(self.t("saved: %s") % os.path.basename(path), path))

        def release(self):
            """The window closes, or another kind of content comes."""
            self.canvas._timer.stop()
            self.canvas.settled.stop()
            self._later.stop()
            self.canvas.cancel()
            self.model = self.item = None

    return LensPane

