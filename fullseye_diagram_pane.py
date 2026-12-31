# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The diagram inside a viewer window: sharp at any zoom, with search, small map, marks, steps and time cursors.

Qt is handed in by the caller, as for the pane of pictures: :func:`pane_class` returns the widget; what it offers is written in
``fullseye_view_service.PANE``. All state and every action live in ``fullseye_diagram_model``; this file draws and listens.
QtCore, QtGui and QtWidgets only.
"""
from __future__ import annotations

import math
import os
import re
import time

import numpy as np

import fullseye_diagram_format as fmt
import studio_theme
from fullseye_diagram_format import Line, Shape, Text
from fullseye_diagram_model import KIND, LANGUAGES, LARGE, DiagramModel, level_word, tr as word, unpack, write
from fullseye_view_overlays import Overlays
from fullseye_view_paint import _grab_picture, _guard_paint

GLIDE = 0.2                                                      # seconds in which an element goes to its new place
QUICK = 0.022                                                    # a full drawing that takes longer is not repeated while the wheel turns
MANY = 1500                                                      # elements from which on a glide shows only boxes and lines
_language = None


def language(code=None):
    """The language of the words: asked for, ``FULLSEYE_LANG``, the one chosen in Studio, or that of the system. (The pane of pictures has
    no French and falls back to English there, so this one asks for itself.)"""
    global _language
    if code is not None:
        _language = code if code in LANGUAGES else "en"
    if _language is None:
        asked = os.environ.get("FULLSEYE_LANG", "").strip()
        if not asked:
            try:
                from studio_settings import open_settings
                asked = str(open_settings().value("lang") or "")
            except Exception:                                    # noqa: BLE001 - no settings: the system decides
                asked = ""
        if not asked:
            from PySide6 import QtCore
            asked = QtCore.QLocale.system().name()
        parts = asked.replace("-", "_").lower().split("_")
        base = parts[0]
        if base == "zh":
            base = "tw" if set(parts[1:]) & {"tw", "hk", "mo", "hant"} else "zh"
        _language = base if base in LANGUAGES else "en"
    return _language


def tr(text):
    return word(text, language())


def theme_name():
    """ "light" or "dark", by the colours that Studio and the windows use."""
    return "light" if studio_theme.current_name() == "panel" else "dark"


def _html(text):
    return text.replace("&", "&amp;").replace("<", "&lt;")


def _numbers(value, count, right):
    if isinstance(value, str):
        value = [p for p in re.split(r"[\s,;()\[\]]+", value) if p]
    try:
        numbers = [float(v) for v in value]
    except (TypeError, ValueError):
        numbers = []
    if len(numbers) != count or not all(map(math.isfinite, numbers)):
        raise ValueError(right)
    return numbers


def _icon(QtGui, QtCore, name, colour):
    """Line icons on a grid of 20 x 20, like the other windows."""
    image = QtGui.QPixmap(80, 80)
    image.setDevicePixelRatio(4)
    image.fill(QtCore.Qt.GlobalColor.transparent)
    with QtGui.QPainter(image) as p:
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        pen = QtGui.QPen(QtGui.QColor(colour), 1.7)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        lines = {
            "fit": ((4, 7, 4, 4, 7, 4), (13, 4, 16, 4, 16, 7), (16, 13, 16, 16, 13, 16), (7, 16, 4, 16, 4, 13)),
            "actual": ((6, 6, 14, 6, 14, 14, 6, 14, 6, 6), (10, 9.8, 10, 10.2)),
            "zin": ((12, 12, 16.5, 16.5), (6, 8.5, 11, 8.5), (8.5, 6, 8.5, 11)), "zout": ((12, 12, 16.5, 16.5), (6, 8.5, 11, 8.5)),
            "copy": ((8, 8, 16, 8, 16, 16, 8, 16, 8, 8), (12, 4, 4, 4, 4, 12)),
            "save": ((4, 4, 14, 4, 16, 6, 16, 16, 4, 16, 4, 4), (7, 4, 7, 8, 12, 8, 12, 4), (6.5, 16, 6.5, 11, 13.5, 11, 13.5, 16)),
            "left": ((12.5, 5, 7, 10, 12.5, 15),), "right": ((7.5, 5, 13, 10, 7.5, 15),),
            "map": ((3, 4, 17, 4, 17, 16, 3, 16, 3, 4), (10, 9, 17, 9), (10, 9, 10, 16)),
        }[name]
        if name in ("zin", "zout"):
            p.drawEllipse(QtCore.QRectF(4, 4, 9, 9))
        for c in lines:
            p.drawPolyline([QtCore.QPointF(c[i], c[i + 1]) for i in range(0, len(c), 2)])
    return QtGui.QIcon(image)


def _to_clipboard(QtGui, content, pauses=(0.05, 0.1, 0.2, 0.3, 0)):
    """Give ``content()`` to the clipboard and look whether it is there: another program may hold it for a moment."""
    board = QtGui.QGuiApplication.clipboard()
    for pause in pauses:
        board.setMimeData(content())
        if QtGui.QGuiApplication.platformName() in ("offscreen", "minimal") or board.ownsClipboard():
            return
        time.sleep(pause)
    raise OSError("another program holds the clipboard; nothing was copied, try again")


# --------------------------------------------------------------------------- #
# the elements as Qt draws them
# --------------------------------------------------------------------------- #
def _scene_class(QtGui, QtCore):
    """(class Scene, function that measures a text) for :func:`pane_class`."""
    Qt, QPointF, QRectF = QtCore.Qt, QtCore.QPointF, QtCore.QRectF
    NONE, EMPTY = QtGui.QPen(Qt.PenStyle.NoPen), QtGui.QBrush(Qt.BrushStyle.NoBrush)
    fonts = {}

    def path_of(commands):
        path = QtGui.QPainterPath()
        for c in commands:
            if c[0] == "L":
                path.lineTo(c[1], c[2])
            elif c[0] == "M":
                path.moveTo(c[1], c[2])
            elif c[0] == "C":
                path.cubicTo(c[1], c[2], c[3], c[4], c[5], c[6])
            else:
                path.closeSubpath()
        return path

    def font_of(e, size=None):
        """(font, its metrics, factor): letters of 16 pixels and a factor where the size is no whole number of pixels."""
        size = e.size if size is None else size
        pixels = round(size) if size >= 8 and abs(size - round(size)) < 0.01 else 16
        key = (pixels, e.bold, e.mono)
        if key not in fonts:
            font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont) if e.mono else QtGui.QFont()
            font.setPixelSize(pixels)
            if e.bold:
                font.setWeight(QtGui.QFont.Weight.DemiBold)
            font.setHintingPreference(QtGui.QFont.HintingPreference.PreferNoHinting)   # the same widths at every zoom
            fonts[key] = font, QtGui.QFontMetricsF(font)
        return (*fonts[key], size / pixels)

    def measure(e):
        _font, metrics, factor = font_of(e)
        return max(metrics.horizontalAdvance(line) for line in e.text.split("\n")) * factor

    class Scene:
        """The elements as Qt draws them. Built once per drawing; the colours again when marks change."""

        def __init__(self, model, theme):
            self.model, self.theme, self.styled = model, theme, None
            self.colours = fmt.LOOKS[theme]
            self._items = [None] * len(model.elements)
            # lines that run only across and upright: very thin ones need no smooth edges, and drawing them so takes a tenth of the time
            self.square = [type(e) is Line and e.curve == "straight" and e.dash == "solid" and all(a[0] == b[0] or a[1] == b[1] for a, b in zip(e.points, e.points[1:]))
                           for e in model.elements]
            self.corners, self.pictures = {}, {}                 # index -> polygon of such a line; index -> picture in a shape
            b = model.boxes                                      # for "what is in this part": with thick lines, arrow heads and marks
            more = model.ink.reshape(-1, 1) + 12
            self.low, self.high = b[:, :2] - more, b[:, :2] + b[:, 2:] + more

        def item(self, i):
            """Paths, or laid out words, of an element: made when it is first large enough to be seen."""
            if self._items[i] is None:
                e = self.model.elements[i]
                self._items[i] = self._words(e, fmt.text_level(e, measure(e))) if type(e) is Text else [
                    (sort, path_of(c)) for sort, c in (fmt.shape_paths(e) if type(e) is Shape else fmt.line_paths(e))]
            return self._items[i]

        def inside_picture(self, i):
            """The picture in a shape, read once."""
            if i not in self.pictures:
                self.pictures[i] = QtGui.QImage.fromData(QtCore.QByteArray.fromBase64(self.model.elements[i].image.encode("ascii")), "PNG")
            return self.pictures[i]

        @staticmethod
        def _words(e, b):
            font, metrics, factor = font_of(e, fmt.text_fit(e, measure(e)))
            letters, lines = [], e.text.split("\n")
            step = b[3] / len(lines)
            for i, line in enumerate(lines):
                if line.strip():
                    static = QtGui.QStaticText(line)
                    static.setTextFormat(Qt.TextFormat.PlainText)
                    wide = metrics.horizontalAdvance(line) * factor
                    left = e.x - (0 if e.anchor == "start" else wide / 2 if e.anchor == "middle" else wide)
                    base = b[1] + (i + 0.5) * step + metrics.capHeight() * factor / 2      # the middle of the capital letters is at y
                    letters.append((static, left, base - metrics.ascent() * factor, line, base, wide))
            return font, factor, letters, QRectF(b[0] - 3, b[1], b[2] + 6, b[3])

        def style(self):
            """Colours of all elements as the marks say now: (fill, line, mark)."""
            if self.styled != self.model.rendered:
                look = self.model.look(self.theme)
                self.styles = []
                for e in self.model.elements:
                    grey, mark = look(e.id)
                    self.styles.append((*fmt.colors(e, self.colours, grey), mark))
                self.styled = self.model.rendered

        def inside(self, x, y, w, h):
            return np.nonzero((self.high[:, 0] >= x) & (self.high[:, 1] >= y) & (self.low[:, 0] <= x + w) & (self.low[:, 1] <= y + h))[0].tolist()

        def draw(self, p, which, scale, exact=False, moved=None):
            """Draw the elements *which*. *scale*: device pixels per unit, for what is too small to be seen. *exact*: on paper everything is
            drawn as it is. *moved*: index -> how it is drawn while it glides."""
            self.style()
            elements, styles, get, pens, brushes, tiny = self.model.elements, self.styles, self.item, {}, {"none": EMPTY}, {}
            boxes, thin = self.model.boxes, 0.0 if exact else 0.75 / scale
            now_pen = now_brush = None
            for i in which:
                e = elements[i]
                one, two, mark = styles[i]
                if moved is not None and i in moved:
                    self._moving(p, e, get(i), moved[i], one, two, scale)
                    now_pen = now_brush = None
                    continue
                if type(e) is Text:
                    if not exact and e.size * scale < 3.2:       # smaller than letters can be: a line where the words are
                        x, y, w, h = boxes[i].tolist()
                        if one != "none":
                            p.fillRect(QRectF(x - 3, y, w + 6, h), QtGui.QColor(one))
                        if e.text.strip():
                            tiny.setdefault(two, []).append(QRectF(x + w * 0.38, y, w * 0.24, h) if e.turn else QRectF(x, y + h * 0.38, w, h * 0.24))
                        continue
                    font, factor, letters, area = get(i)
                    turned = e.turn
                    if turned:
                        p.save()
                    try:
                        if turned:
                            self._upwards(p, e)
                        if one != "none":
                            p.fillRect(area, QtGui.QColor(one))
                        if two not in pens:
                            pens[two] = QtGui.QPen(QtGui.QColor(two))
                        p.setPen(pens[two])
                        p.setFont(font)
                        now_pen = None
                        for static, left, top, line, base, _wide in letters:
                            if factor != 1.0:
                                p.save()
                                try:
                                    p.translate(left, base)
                                    p.scale(factor, factor)
                                    p.drawText(QPointF(0, 0), line)
                                finally:
                                    p.restore()
                            elif exact:
                                p.drawText(QPointF(left, base), line)
                            else:
                                p.drawStaticText(QPointF(left, top), static)
                    finally:
                        if turned:
                            p.restore()
                    if turned:
                        now_brush = None
                    continue
                if mark:
                    color = QtGui.QColor(mark)
                    color.setAlphaF(0.55)
                    p.strokePath(get(i)[0][1], QtGui.QPen(color, max(e.width + 7, 3 * thin), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                skip = 0
                if self.square[i] and not exact and e.width * scale < 1.0 and two != "none" and e.width:
                    if i not in self.corners:
                        self.corners[i] = QtGui.QPolygonF([QPointF(x, y) for x, y in e.points])
                    if (two, 0) not in pens:
                        color = QtGui.QColor(two)
                        color.setAlphaF(max(0.35, min(1.0, 0.45 + 0.55 * e.width * scale)))
                        pens[two, 0] = QtGui.QPen(color, 0)      # one pixel wide
                    if pens[two, 0] is not now_pen:
                        now_pen = pens[two, 0]
                        p.setPen(now_pen)
                    p.setRenderHint(p.RenderHint.Antialiasing, False)
                    p.drawPolyline(self.corners[i])
                    p.setRenderHint(p.RenderHint.Antialiasing, True)
                    if e.width * scale < 0.3:                    # the arrow heads are smaller than a pixel or two
                        continue
                    skip = 1                                     # only the signs at its ends are left to draw
                translucent = e.alpha < 1
                if translucent:
                    now_pen = now_brush = None
                    p.save()
                try:
                    if translucent and type(e) is Line:
                        p.setOpacity(p.opacity() * e.alpha)
                    key = (two, e.width, e.dash)
                    if key not in pens:
                        pens[key] = pens[key, 0] = NONE
                        if two != "none" and e.width:
                            wide = max(e.width, thin)
                            pens[key, 0] = QtGui.QPen(QtGui.QColor(two), wide, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin)
                            pens[key] = QtGui.QPen(pens[key, 0])
                            if e.dash != "solid" and (exact or 6 * scale > 2.5):
                                pens[key].setDashPattern([v / wide for v in fmt.DASH[e.dash]])
                    for n, (sort, path) in enumerate(get(i)):
                        if n < skip:
                            continue
                        pen = NONE if sort == "solid" else pens[key] if n == 0 else pens[key, 0]
                        paint = one if sort in ("both", "ground") else two if sort == "solid" else "none"
                        if translucent and type(e) is Shape and paint != "none":
                            paint = paint, e.alpha
                        if paint not in brushes:
                            color = QtGui.QColor(paint if isinstance(paint, str) else paint[0])
                            if not isinstance(paint, str):
                                color.setAlphaF(e.alpha)
                            brushes[paint] = QtGui.QBrush(color)
                        if pen is not now_pen:
                            p.setPen(pen)
                            now_pen = pen
                        if brushes[paint] is not now_brush:
                            now_brush = brushes[paint]
                            p.setBrush(now_brush)
                        p.drawPath(path)
                finally:
                    if translucent:
                        p.restore()
                if translucent:
                    now_pen = now_brush = None
                if type(e) is Shape and e.image:
                    p.save()
                    try:
                        p.setRenderHint(p.RenderHint.SmoothPixmapTransform, True)
                        p.setOpacity(p.opacity() * (0.3 if one != (e.fill or self.colours[e.role][0]) else 1.0))
                        p.drawImage(QRectF(e.x, e.y, e.w, e.h), self.inside_picture(i))
                    finally:
                        p.restore()
            p.setPen(NONE)
            for color, areas in tiny.items():
                color = QtGui.QColor(color)
                color.setAlphaF(0.5)
                p.setBrush(color)
                p.drawRects(areas)

        def bundles(self, moved):
            """For a glide of very many elements: boxes and lines that go the same way together, made once. *moved*: index -> (sort, from, to)."""
            self.style()
            out, bent = {}, []
            for i, e in enumerate(self.model.elements):
                sort, a, b = moved.get(i, ("", None, None))
                one, two, _mark = self.styles[i]
                if sort == "line":
                    bent.append((two, a, b))
                    continue
                way = (0.0, 0.0) if a is None else (round(float(a[0] - b[0]), 3), round(float(a[1] - b[1]), 3))
                x, y, w, h = self.model.boxes[i].tolist()
                if type(e) is Line:
                    out.setdefault(("line", two, "", way), []).extend(QtCore.QLineF(*q, *r) for q, r in zip(e.points, e.points[1:]))
                elif type(e) is Shape:
                    out.setdefault(("shape", two, one, way), []).append(QRectF(x, y, w, h))
                else:
                    out.setdefault(("text", two, "", way), []).append(QRectF(x, y + h * 0.35, w, h * 0.25))
            order = {"line": 0, "shape": 1, "text": 2}
            return sorted(out.items(), key=lambda one: order[one[0][0]]), bent

        def draft(self, p, bundles, back):
            """The bundles when *back* (1..0) of the way is still to go: boxes and lines only, so that the movement stays a movement."""
            groups, bent = bundles
            p.setRenderHint(p.RenderHint.Antialiasing, False)
            for two, a, b in bent if len(bent) <= MANY else ():
                p.setPen(QtGui.QPen(QtGui.QColor(two), 0) if two != "none" else NONE)
                p.drawPolyline([QPointF(x, y) for x, y in (b + (a - b) * back).tolist()])
            for (sort, two, one, (dx, dy)), some in groups:
                p.translate(dx * back, dy * back)
                p.setPen(QtGui.QPen(QtGui.QColor(two), 0) if two != "none" and sort != "text" else NONE)
                if sort == "line":
                    p.drawLines(some)
                else:
                    color = QtGui.QColor(two if sort == "text" else one)
                    if sort == "text":
                        color.setAlphaF(0.5)
                    p.setBrush(EMPTY if sort == "shape" and one == "none" else color)
                    p.drawRects(some)
                p.translate(-dx * back, -dy * back)

        @staticmethod
        def _upwards(p, e):
            """From here on *p* writes upwards from the place of the text *e*."""
            p.translate(e.x, e.y)
            p.rotate(-90)
            p.translate(-e.x, -e.y)

        @staticmethod
        def _moving(p, e, item, how, one, two, scale):
            sort, value = how
            pen = QtGui.QPen(QtGui.QColor(two), max(1 if type(e) is Text else e.width, 0.75 / scale)) if two != "none" else NONE
            if sort == "line":                                   # both ends go different ways: the line without its arrow
                p.setPen(pen)
                p.setBrush(EMPTY)
                p.drawPolyline([QPointF(x, y) for x, y in value])
                return
            p.save()
            try:
                p.setOpacity(value) if sort == "new" else p.setTransform(value, True)
                if type(e) is Text:
                    font, factor, letters, area = item
                    if e.turn:
                        p.translate(e.x, e.y)
                        p.rotate(-90)
                        p.translate(-e.x, -e.y)
                    if one != "none":
                        p.fillRect(area, QtGui.QColor(one))
                    p.setPen(pen)
                    p.setFont(font)
                    for _s, left, _t, line, base, _wide in letters if e.size * scale >= 3.2 else ():
                        p.save()
                        try:
                            p.translate(left, base)
                            p.scale(factor, factor)
                            p.drawText(QPointF(0, 0), line)
                        finally:
                            p.restore()
                else:
                    for kind, path in item:
                        p.setPen(NONE if kind == "solid" else pen)
                        paint = one if kind in ("both", "ground") else two if kind == "solid" else "none"
                        p.setBrush(EMPTY if paint == "none" else QtGui.QColor(paint))
                        p.drawPath(path)
            finally:
                p.restore()

        def cursors(self, p, thick, letters=11.0, words=False):
            """The time cursors with their names above the chart; *words*: with their times, too (in the window these are above it)."""
            a, font = self.model.drawing.axis, QtGui.QFont()
            font.setPixelSize(20)
            font.setWeight(QtGui.QFont.Weight.DemiBold)
            for x, text, side in self.model.cursor_labels():
                pen = QtGui.QPen(QtGui.QColor(self.colours["cursor2" if text[0] == "B" else "cursor"]), thick)
                if text[0] == "B":                                # told apart without colours, too
                    pen.setDashPattern([5, 3])
                p.setPen(pen)
                p.drawLine(QPointF(x, a.y0), QPointF(x, a.y1))
                p.setFont(font)
                p.save()
                try:
                    p.translate(x, a.y0)
                    p.scale(letters / 20, letters / 20)
                    wide = p.fontMetrics().horizontalAdvance(text)
                    p.drawText(QPointF({"start": 0, "middle": -wide / 2, "end": -wide}[side], -9) if words
                               else QPointF(-p.fontMetrics().horizontalAdvance(text[0]) / 2, -9), text if words else text[0])
                finally:
                    p.restore()

        def whole(self, p, width, exact=False):
            """The whole drawing on a painter, *width* pixels wide."""
            x, y, w, h = self.model.bounds
            scale = width / w
            p.setRenderHints(p.RenderHint.Antialiasing | p.RenderHint.TextAntialiasing)
            p.save()
            try:
                p.scale(scale, scale)
                p.translate(-x, -y)
                p.fillRect(QRectF(x, y, w, h), QtGui.QColor(self.colours["ground"]))
                self.draw(p, range(len(self._items)), scale, exact)
            finally:
                p.restore()

        def image(self, width, height, exact=False):
            image = QtGui.QImage(max(1, round(width)), max(1, round(height)), QtGui.QImage.Format.Format_RGB32)
            if image.isNull():
                raise MemoryError("not enough memory for a picture of %d x %d" % (width, height))
            image.fill(QtGui.QColor(self.colours["ground"]))
            with QtGui.QPainter(image) as p:
                self.whole(p, image.width(), exact)
            return image

    return Scene, measure


# --------------------------------------------------------------------------- #
# the drawing area
# --------------------------------------------------------------------------- #
def _canvas_class(QtWidgets, QtGui, QtCore, Scene, measure):
    Qt, QPointF, QRectF = QtCore.Qt, QtCore.QPointF, QtCore.QRectF
    Format = QtGui.QImage.Format.Format_RGB32
    EMPTY = QtGui.QBrush(Qt.BrushStyle.NoBrush)

    class Canvas(QtWidgets.QWidget):
        """The drawing area. Wheel: zoom at the mouse; drag: move; click: mark; double click: whole drawing."""

        drawn = QtCore.Signal()
        changed = QtCore.Signal()                                # the visible part, or the element under the mouse
        chosen = QtCore.Signal()                                 # selection or cursor, by the person
        stepped = QtCore.Signal(int)

        def __init__(self, pane):
            super().__init__(pane)
            self.model, self.scene = DiagramModel(measure=measure), None
            self.cursor = self.meant = None                      # the element under the mouse / of the right click (names as in the pane of pictures)
            self._press = self._last = self._grabbed = None
            self._dragged = False
            # what is seen, kept as pictures: the drawing, and the same with the marks of selection and search on it.
            # Each: the picture, room for the next one, (scale, x, y of the origin in device pixels, state of what is in it)
            self._layers = [[None, None, None], [None, None, None]]
            self._overview = self._overview_key = self._glide = None
            self.full_seconds = self._turned = 0.0
            self._sharp = QtCore.QTimer(self, singleShot=True, interval=70)
            self._sharp.timeout.connect(self._sharpen)
            self._ticks = QtCore.QTimer(self, interval=12)
            self._ticks.timeout.connect(self._tick)
            self.setMouseTracking(True)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setMinimumSize(80, 60)
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

        def viewport(self):
            """The service asks for the part that is drawn on (the pane of pictures is a scroll area)."""
            return self

        def sizeHint(self):
            return QtCore.QSize(640, 420)

        # -- drawing ----------------------------------------------------------------------- #
        def _place(self):
            """(scale in device pixels, x, y of the origin): whole device pixels, so that a moved picture stays sharp."""
            view, ratio = self.model.view, self.devicePixelRatioF()
            return (view.scale * ratio, round((view.width / 2 - view.x * view.scale) * ratio), round((view.height / 2 - view.y * view.scale) * ratio))

        def overview_fresh(self):
            return self._overview_key == (id(self.scene), self.model.rendered)

        def overview(self):
            """The whole drawing at the size of the small map."""
            key = (id(self.scene), self.model.rendered)
            if self._overview_key != key:
                _x, _y, w, h = self.model.bounds
                factor = min(700 / w, 700 / h, 2.0)
                self._overview, self._overview_key = self.scene.image(w * factor, h * factor), key
            return self._overview

        def _begin_part(self, p, area, scale, x, y):
            p.setClipRect(area)
            p.setRenderHints(p.RenderHint.Antialiasing | p.RenderHint.TextAntialiasing)
            p.translate(x, y)
            p.scale(scale, scale)
            return self.scene.inside((area.x() - x) / scale, (area.y() - y) / scale, area.width() / scale, area.height() / scale)

        def _paint_part(self, p, area, scale, x, y):
            """Draw what lies in *area* (device pixels) anew."""
            p.fillRect(area, QtGui.QColor(self.scene.colours["ground"]))
            p.save()
            try:
                which = self._begin_part(p, area, scale, x, y)
                self.scene.draw(p, which, scale)
            finally:
                p.restore()

        def _paint_marks(self, p, area, scale, x, y):
            """The same part with the marks on it."""
            p.drawImage(area, self._layers[0][0], area)
            p.save()
            try:
                which = self._begin_part(p, area, scale, x, y)
                self._marks(p, set(which), scale)
            finally:
                p.restore()

        def _keep(self, layer, state, paint, patient=True):
            """Bring one kept picture up to date. False: it would take too long now (*patient*: it is done all the same)."""
            ratio = self.devicePixelRatioF()
            size = QtCore.QSize(max(1, round(self.width() * ratio)), max(1, round(self.height() * ratio)))
            scale, x, y = self._place()
            key = (scale, x, y, state)
            if layer[0] is None or layer[0].size() != size:
                layer[:] = QtGui.QImage(size, Format), QtGui.QImage(size, Format), None
            if layer[2] == key:
                return True
            same = layer[2] is not None and layer[2][3] == state
            if same and layer[2][0] == scale:
                dx, dy = x - layer[2][1], y - layer[2][2]
                if abs(dx) < size.width() * 0.7 and abs(dy) < size.height() * 0.7:         # moved: only the new edges are drawn
                    with QtGui.QPainter(layer[1]) as p:
                        p.drawImage(dx, dy, layer[0])
                        if dx:
                            paint(p, QtCore.QRect(0 if dx > 0 else size.width() + dx, 0, abs(dx), size.height()), scale, x, y)
                        if dy:
                            paint(p, QtCore.QRect(0, 0 if dy > 0 else size.height() + dy, size.width(), abs(dy)), scale, x, y)
                    layer[:] = layer[1], layer[0], key
                    return True
            if not patient and same and self.full_seconds > QUICK and time.perf_counter() - self._turned < 0.065:
                self._sharp.start()
                return False
            start = time.perf_counter()
            with QtGui.QPainter(layer[0]) as p:
                paint(p, QtCore.QRect(QtCore.QPoint(0, 0), size), scale, x, y)
            layer[2] = key
            if layer is self._layers[0]:
                self.full_seconds = time.perf_counter() - start
            return True

        def _seen(self):
            """The kept picture to show, and whether it is up to date."""
            model, base, more = self.model, *self._layers
            state = (id(self.scene), model.rendered)
            marks = (*state, model.selected, model.query, model.at_found) if (model.selected is not None or model.found) and "selection" not in model.hidden else None
            if not self._keep(base, state, self._paint_part, patient=False):
                return (more if marks and more[2] and more[2][3] == marks else base), False
            if marks is None:
                return base, True
            self._keep(more, marks, self._paint_marks)
            return more, True

        def _sharpen(self):
            self._turned = 0.0
            self.update()

        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:
                if self.scene is None or not self.model.elements:
                    look = fmt.LOOKS[theme_name()]
                    p.fillRect(self.rect(), QtGui.QColor(look["ground"]))
                    if self.scene is not None:
                        p.setPen(QtGui.QColor(look["muted"][2]))
                        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, tr("The drawing is empty"))
                elif self._glide is not None:
                    self._paint_glide(p)
                else:
                    ratio, (layer, good) = self.devicePixelRatioF(), self._seen()
                    p.save()
                    try:
                        p.scale(1 / ratio, 1 / ratio)
                        p.drawImage(0, 0, layer[0]) if good else self._stretched(p, ratio, layer)
                    finally:
                        p.restore()
                    self._overlay(p)
            self.drawn.emit()

        def _stretched(self, p, ratio, layer):
            """While the wheel turns over a very large drawing: the last picture at the new size, the overview around it."""
            scale, x, y = self._place()
            p.fillRect(QRectF(0, 0, self.width() * ratio, self.height() * ratio), QtGui.QColor(self.scene.colours["ground"]))
            bx, by, bw, bh = self.model.bounds
            old, ox, oy, _state = layer[2]
            f = scale / old
            if f < 1:                                            # further out: there is something around the last picture
                p.drawImage(QRectF(x + bx * scale, y + by * scale, bw * scale, bh * scale), self.overview())
            p.drawImage(QRectF(x - ox * f, y - oy * f, layer[0].width() * f, layer[0].height() * f), layer[0])

        def _outline(self, p, one, wide, color, dashed=False, inside=None):
            """A line of *wide* units around an element (*inside*: only the parts with these indexes)."""
            model, item = self.model, self.scene.item
            pen = QtGui.QPen(QtGui.QColor(color), wide, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            if dashed:
                pen.setDashPattern([2.2, 2.2])
            p.setPen(pen)
            for i in model.parts.get(one, ()):
                e = model.elements[i]
                if inside is not None and i not in inside:
                    continue
                if type(e) is Text:
                    if e.id == one:
                        p.drawRoundedRect(QRectF(*model.boxes[i]).adjusted(-3, -1, 3, 1), 3, 3)
                elif type(e) is Shape:
                    p.drawPath(item(i)[0][1])
                elif not dashed:
                    for sort, path in item(i):
                        p.setBrush(QtGui.QColor(color) if sort == "solid" else EMPTY)
                        p.drawPath(path)
                    p.setBrush(EMPTY)

        def _marks(self, p, inside, scale):
            """Selection and search: on the drawing, which need not be drawn again for a click."""
            model, colours, unit = self.model, self.scene.colours, self.devicePixelRatioF() / scale
            unit *= max(0.5, min(1.0, 1.7 / unit))               # finer where the boxes are only a few pixels high
            p.setBrush(EMPTY)
            for n, one in enumerate(model.found):
                i, wide = model.index[one], (3.0 if n == model.at_found else 1.4) * unit
                if type(model.elements[i]) is Line:
                    self._outline(p, one, wide, colours["found"], inside=inside)
                elif i in inside:
                    gap = 4 * unit
                    p.setPen(QtGui.QPen(QtGui.QColor(colours["found"]), wide))
                    p.drawRoundedRect(QRectF(*model.boxes[i]).adjusted(-gap, -gap, gap, gap), 2 * gap, 2 * gap)
            if model.selected is not None:
                near = model.connections()
                for one in near["neighbours"]:
                    self._outline(p, one, 1.8 * unit, colours["select"], True, inside)
                for one in near["lines"]:
                    self._outline(p, one, 2.2 * unit, colours["select"], False, inside)
                self._outline(p, model.selected, 3.2 * unit, colours["select"], False, inside)
                over = [i for one in {*near["lines"], model.selected} for i in model.parts[one]
                        if type(model.elements[i]) is Text and i in inside and type(model.elements[model.index[one]]) is Line]
                self.scene.draw(p, over, scale)                  # the marks may not cross out the words on a line

        def _overlay(self, p):
            """What changes with every movement of the mouse: the element under it, and the time cursors."""
            model, view, ratio = self.model, self.model.view, self.devicePixelRatioF()
            _scale, x, y = self._place()
            p.setRenderHints(p.RenderHint.Antialiasing | p.RenderHint.TextAntialiasing)
            p.translate(x / ratio, y / ratio)
            p.scale(view.scale, view.scale)
            p.setBrush(EMPTY)
            if self.cursor is not None and self._press is None and self.cursor in model.index and self.cursor != model.selected:
                self._outline(p, self.cursor, 1.2 / view.scale, self.scene.colours["select"])
            if model.drawing.axis is not None:
                self.scene.cursors(p, 1.6 / view.scale, 12 / view.scale)

        # -- glide -------------------------------------------------------------------------- #
        def _part(self):
            t = min(1.0, (time.perf_counter() - self._glide["start"]) / GLIDE)
            return 1 - (1 - t) ** 3

        def _on_the_way(self, part):
            """index -> how it is drawn when *part* (0..1) of the way is done."""
            back, out = 1 - part, {}
            for i, (sort, a, b) in self._glide["moved"].items():
                if sort == "new":
                    out[i] = ("new", part)
                elif sort == "line":
                    out[i] = ("line", (b + (a - b) * back).tolist())
                else:                                            # from box a to box b
                    x, y, w, h = b + (a - b) * back
                    move = QtGui.QTransform.fromTranslate(x, y)
                    if sort == "size" and b[2] > 0 and b[3] > 0:
                        move.scale(w / b[2], h / b[3])
                    out[i] = ("at", move.translate(-b[0], -b[1]))
            return out

        def shown(self):
            """Where every element is seen at this moment: id -> box, or the points of a line."""
            places, moved = {}, self._on_the_way(self._part()) if self._glide else {}
            for i, e in enumerate(self.model.elements):
                sort, value = moved.get(i, ("", None))
                if type(e) is Line:
                    places[e.id] = value if sort == "line" else [value.map(QPointF(*q)).toTuple() for q in e.points] if sort == "at" else e.points
                else:
                    b = QRectF(*self.model.boxes[i])
                    places[e.id] = (value.mapRect(b) if sort == "at" else b).getRect()
            return places

        def show_drawing(self, drawing, keep):
            """Put another drawing here; what stays glides to its new place. The answer is that of ``DiagramModel.set_drawing``."""
            model, theme, first = self.model, theme_name(), self.scene is None
            if not first and drawing is model.drawing and self.scene.theme == theme and keep:
                return {"same": True}
            before = self.shown() if keep and not first and self.isVisible() else None
            seen = (model.view.scale, model.view.x, model.view.y)
            change = model.set_drawing(drawing, keep and not first, checked=True)
            self.scene = Scene(model, theme)
            self.scene.style()
            self.cursor = self.meant = self._grabbed = self._glide = None
            self._ticks.stop()
            if before and change["same"]:
                moved = self._ways(before)
                if moved or seen != (model.view.scale, model.view.x, model.view.y):
                    self._glide = {"moved": moved, "from": seen, "bundles": self.scene.bundles(moved) if len(model.elements) > MANY else None}
                    self._glide["start"] = time.perf_counter()
                    self._ticks.start()
            self.update()
            return change

        def _ways(self, before):
            """What is not where it was: index -> (sort, from, to)."""
            moved = {}
            for i, e in enumerate(self.model.elements):
                old, line = before.get(e.id), type(e) is Line
                if old is None or line != isinstance(old, list) or line and len(old) != len(e.points):
                    moved[i] = ("new", None, None)
                elif line:
                    if [list(q) for q in old] != e.points:
                        a, b = np.array(old, float), np.array(e.points, float)
                        if np.abs((a - b) - (a - b)[0]).max() < 1e-6:                      # as a whole
                            moved[i] = ("place", np.array([*a[0], 0, 0]), np.array([*b[0], 0, 0]))
                        else:
                            moved[i] = ("line", a, b)
                else:
                    a, b = np.array(old, float), self.model.boxes[i]
                    if np.abs(a - b).max() > 1e-6:
                        if type(e) is Text:                      # words are not stretched: their middle goes from place to place
                            a = np.array([a[0] + (a[2] - b[2]) / 2, a[1] + (a[3] - b[3]) / 2, b[2], b[3]])
                        moved[i] = ("size" if type(e) is Shape else "place", a, b)
            return moved

        def _paint_glide(self, p):
            part, view = self._part(), self.model.view
            s0, x0, y0 = self._glide["from"]
            scale = s0 * (view.scale / s0) ** part
            x, y = x0 + (view.x - x0) * part, y0 + (view.y - y0) * part
            w, h = view.width / scale, view.height / scale
            p.fillRect(self.rect(), QtGui.QColor(self.scene.colours["ground"]))
            p.setRenderHints(p.RenderHint.Antialiasing | p.RenderHint.TextAntialiasing)
            p.translate(view.width / 2, view.height / 2)
            p.scale(scale, scale)
            p.translate(-x, -y)
            if len(self.model.elements) > MANY:
                self.scene.draft(p, self._glide["bundles"], 1 - part)
                return
            moved = self._on_the_way(part)
            self.scene.draw(p, sorted({*self.scene.inside(x - w / 2, y - h / 2, w, h), *moved}), scale * self.devicePixelRatioF(), moved=moved)

        def _tick(self):
            if self._glide is None or time.perf_counter() - self._glide["start"] >= GLIDE:
                self._glide = None
                self._ticks.stop()
            self.update()

        # -- the visible part ------------------------------------------------------------------ #
        def moved(self):
            self._glide = None
            self.update()
            self.changed.emit()

        def zoom(self, factor, at=None):
            self._turned = time.perf_counter()
            self.model.view.zoom(factor, at)
            self.moved()

        def fit(self):
            self.model.view.fit()
            self.moved()

        def resizeEvent(self, _event):
            self.model.view.resize(self.width(), self.height())
            self.changed.emit()

        # -- mouse --------------------------------------------------------------------------------- #
        def point_at(self, position):
            """Remember the element under a position of the canvas."""
            view, old = self.model.view, self.cursor
            self.cursor = self.model.hit(*view.to_drawing(position.x(), position.y()), 5 / view.scale)
            if old != self.cursor:
                self.update()
                self.changed.emit()

        def _near_cursor(self, position):
            """The time cursor (0 or 1) that can be taken here, or ``None``."""
            model, a = self.model, self.model.drawing.axis
            for which in (1, 0) if a is not None else ():
                if model.cursors[which] is not None:
                    x, y = model.view.to_screen(model.x_of(model.cursors[which]), a.y0)
                    if abs(position.x() - x) <= 5 and y - 18 <= position.y() <= model.view.to_screen(0, a.y1)[1] + 4:
                        return which
            return None

        def _cursor_to(self, which, position):
            view = self.model.view
            self.model.set_cursor(self.model.time_at(view.to_drawing(position.x(), 0)[0], 6 / view.scale), which)
            self.update()
            self.chosen.emit()

        def mousePressEvent(self, event):
            if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
                self._press = self._last = event.position()
                self._dragged = False
                self._grabbed = self._near_cursor(event.position()) if event.button() == Qt.MouseButton.LeftButton else None
                event.accept()
            else:
                super().mousePressEvent(event)                   # right: the menu, made by the window

        def mouseMoveEvent(self, event):
            here = event.position()
            if self._press is not None and event.buttons() & (Qt.MouseButton.LeftButton | Qt.MouseButton.MiddleButton):
                if not self._dragged and (here - self._press).manhattanLength() > 4:
                    self._dragged = True
                    self.setCursor(Qt.CursorShape.SplitHCursor if self._grabbed is not None else Qt.CursorShape.ClosedHandCursor)
                if self._dragged and self._grabbed is not None:
                    self._cursor_to(self._grabbed, here)
                elif self._dragged:
                    move, self._last = here - self._last, here
                    self.model.view.pan(move.x(), move.y())
                    self.moved()
                return
            self.setCursor(Qt.CursorShape.SplitHCursor if self._near_cursor(here) is not None else Qt.CursorShape.ArrowCursor)
            self.point_at(here)

        def mouseReleaseEvent(self, event):
            press, self._press = self._press, None
            if press is None:
                return super().mouseReleaseEvent(event)
            self.setCursor(Qt.CursorShape.ArrowCursor)
            if not self._dragged and event.button() == Qt.MouseButton.LeftButton:
                self.click(event.position(), bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            self._dragged, self._grabbed = False, None

        def click(self, position, second=False):
            """A click marks the element there (an empty place: none). In a timing chart it also puts the time cursor, with Shift the second."""
            self.point_at(position)
            model, a = self.model, self.model.drawing.axis
            if not second or a is None:
                model.select(self.cursor)
            if a is not None and model.drawing.signals:
                x, y = model.view.to_drawing(position.x(), position.y())
                if a.x0 <= x <= a.x1 and a.y0 <= y <= a.y1:
                    self._cursor_to(1 if second else 0, position)
                    return
            self.update()
            self.chosen.emit()

        def mouseDoubleClickEvent(self, event):
            self._press = None
            self.fit()
            event.accept()

        def wheelEvent(self, event):
            step, at = event.angleDelta().y() or event.pixelDelta().y(), event.position()
            if step:
                self.zoom(1.25 ** max(-4.0, min(4.0, step / 120)), (at.x(), at.y()))
            event.accept()

        def event(self, event):
            if event.type() == QtCore.QEvent.Type.NativeGesture and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
                at = event.position()
                self.zoom(math.exp(event.value()), (at.x(), at.y()))
                return True
            return super().event(event)

        def leaveEvent(self, event):
            super().leaveEvent(event)
            if self.cursor is not None:
                self.cursor = None
                self.update()
                self.changed.emit()

        def keyPressEvent(self, event):
            key, mods, K, view = event.key(), event.modifiers(), Qt.Key, self.model.view
            shift, ctrl = bool(mods & Qt.KeyboardModifier.ShiftModifier), bool(mods & Qt.KeyboardModifier.ControlModifier)
            ways = {K.Key_Left: ("left", 1, 0), K.Key_Right: ("right", -1, 0), K.Key_Up: ("up", 0, 1), K.Key_Down: ("down", 0, -1)}
            if key in ways and ctrl:
                self.model.walk(ways[key][0])
                self.moved()
                self.chosen.emit()
            elif key in ways and (shift or key in (K.Key_Up, K.Key_Down)):      # left and right alone go through the results of the window
                view.pan(ways[key][1] * view.width / 8, ways[key][2] * view.height / 8)
                self.moved()
            elif ctrl:
                super().keyPressEvent(event)
            elif key in (K.Key_Plus, K.Key_Equal, K.Key_Minus):
                self.zoom(0.8 if key == K.Key_Minus else 1.25)
            elif key == K.Key_0:
                self.fit()
            elif key == K.Key_1:
                view.set_scale(1.0, mode="1:1")
                self.moved()
            elif key in (K.Key_PageDown, K.Key_PageUp, K.Key_Space):
                self.stepped.emit((-1 if key == K.Key_PageUp else 1) * (2 if shift else 1))
            elif key == K.Key_Escape:
                self.model.select(None)
                if self.model.step is not None:
                    self.model.go("off")
                self.update()
                self.chosen.emit()
            else:
                super().keyPressEvent(event)

    return Canvas


# --------------------------------------------------------------------------- #
# the pane
# --------------------------------------------------------------------------- #
def pane_class(QtWidgets, QtGui, QtCore):
    """The class of the pane for diagrams (built once per process)."""
    Qt, QRectF = QtCore.Qt, QtCore.QRectF
    Scene, measure = _scene_class(QtGui, QtCore)
    Canvas = _canvas_class(QtWidgets, QtGui, QtCore, Scene, measure)
    last = [None, None]                                          # (drawing, scene) of the last content: the small picture needs it again

    class Map(QtWidgets.QWidget):
        """The whole drawing in small beside the canvas; the frame is what the canvas shows. Click or drag goes there."""

        def __init__(self, pane, canvas):
            super().__init__(pane)
            self.canvas = canvas
            self.late = QtCore.QTimer(self, singleShot=True, interval=60)
            self.late.timeout.connect(self._fresh)

        def _fresh(self):
            if self.canvas.scene is not None and self.isVisible():
                self.canvas.overview()
                self.update()

        def _where(self):
            _x, _y, w, h = self.canvas.model.bounds
            f = min((self.width() - 12) / w, (self.height() - 12) / h)
            return QRectF((self.width() - w * f) / 2, 6, w * f, h * f), f

        @_guard_paint
        def paintEvent(self, _event):
            canvas, ground = self.canvas, QtGui.QColor(studio_theme.colour("chrome"))
            with QtGui.QPainter(self) as p:
                p.fillRect(self.rect(), ground)
                if canvas.scene is None or not canvas.model.elements:
                    return
                area, f = self._where()
                p.setRenderHint(p.RenderHint.SmoothPixmapTransform)
                if len(canvas.model.elements) <= MANY:
                    canvas.overview()
                elif not canvas.overview_fresh():
                    self.late.start()                            # the drawing itself comes first
                if canvas._overview is not None:
                    p.drawImage(area, canvas._overview)
                x, y, w, h = canvas.model.view.area()
                bx, by, _w, _h = canvas.model.bounds
                seen = QRectF(area.x() + (x - bx) * f, area.y() + (y - by) * f, w * f, h * f).intersected(area)
                outside, hole = QtGui.QPainterPath(), QtGui.QPainterPath()
                outside.addRect(area)
                hole.addRect(seen)
                ground.setAlphaF(0.5)
                p.fillPath(outside.subtracted(hole), ground)
                p.setPen(QtGui.QPen(QtGui.QColor(canvas.scene.colours["select"]), 2))
                p.drawRect(seen.adjusted(1, 1, -1, -1))

        def _go(self, event):
            area, f = self._where()
            bx, by, _w, _h = self.canvas.model.bounds
            self.canvas.model.view.center((event.position().x() - area.x()) / f + bx, (event.position().y() - area.y()) / f + by)
            self.canvas.moved()

        def mousePressEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton:
                self._go(event)

        def mouseMoveEvent(self, event):
            if event.buttons() & Qt.MouseButton.LeftButton:
                self._go(event)

        def wheelEvent(self, event):
            self.canvas.zoom(1.25 ** max(-4.0, min(4.0, (event.angleDelta().y() or event.pixelDelta().y()) / 120)))
            event.accept()

    class Levels(QtWidgets.QWidget):
        """Beside a timing chart: the level of every signal at the cursors, at the height of its line."""

        def __init__(self, pane, canvas):
            super().__init__(pane)
            self.canvas = canvas

        def wanted(self, room):
            metrics, signals = self.fontMetrics(), self.canvas.model.drawing.signals
            name = max((metrics.horizontalAdvance(s.name or s.id) for s in signals), default=0)
            value = max((metrics.horizontalAdvance(level_word(v)) for s in signals for v in set(s.levels[:500])), default=0)
            return int(max(90, min(room, min(name, 130) + 2 * (min(value, 90) + 10) + 22)))

        @_guard_paint
        def paintEvent(self, _event):
            model, colours = self.canvas.model, fmt.LOOKS[theme_name()]
            with QtGui.QPainter(self) as p:
                p.fillRect(self.rect(), QtGui.QColor(studio_theme.colour("chrome")))
                if model.drawing.axis is None:
                    return
                metrics, high = self.fontMetrics(), self.fontMetrics().height()
                columns = [(key, [v for _n, v in model.levels(t)]) for t, key in zip(model.cursors, ("cursor", "cursor2")) if t is not None]
                wide = [min(90, max((metrics.horizontalAdvance(level_word(v)) for v in values), default=0)) + 10 for _k, values in columns]
                free, below = self.width() - 16 - sum(wide), -1.0
                left, right = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                for n, s in enumerate(model.drawing.signals):
                    b = model.boxes[model.index[s.id]]
                    top = model.view.to_screen(0, b[1] + b[3] / 2)[1] - high / 2
                    if top < below or top < 0 or top + high > self.height():
                        continue
                    below = top + high
                    p.setPen(QtGui.QColor(colours["select"] if model.selected == model.root(s.id) else studio_theme.colour("text")))
                    p.drawText(QRectF(8, top, free, high), left, metrics.elidedText(s.name or s.id, Qt.TextElideMode.ElideRight, int(free)))
                    x = 8 + free
                    for (key, values), w in zip(columns, wide):
                        p.setPen(QtGui.QColor(colours[key]))
                        p.drawText(QRectF(x, top, w, high), right, metrics.elidedText(level_word(values[n]), Qt.TextElideMode.ElideRight, int(w)))
                        x += w

    class Find(QtWidgets.QLineEdit):
        """Finds while one types; Enter goes on, Shift+Enter back, Esc returns to the drawing."""

        def __init__(self, pane):
            super().__init__(pane)
            self.pane = pane
            self.setPlaceholderText(tr("Find"))
            self.setAccessibleName(tr("Find"))
            self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)       # never by itself
            self.setMaxLength(200)
            self.textEdited.connect(lambda text: pane.search(text))

        def keyPressEvent(self, event):
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.pane.search(self.text(), -1 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1)
            elif event.key() == Qt.Key.Key_Escape:
                self.pane.search("")
                self.clear()
                self.pane.canvas.setFocus()
            else:
                super().keyPressEvent(event)

    class DiagramPane(Overlays, QtWidgets.QWidget):
        """The pane for diagrams; the methods are those of ``fullseye_view_service.PANE``, and :meth:`command`."""

        kind = KIND
        COPIES = ("picture", "svg", "id", "visible")
        COMMANDS = DiagramModel.COMMANDS
        painted = QtCore.Signal(int)
        status = QtCore.Signal(str)
        view_changed = QtCore.Signal()
        said = QtCore.Signal(str)
        selected = QtCore.Signal(str)                            # the person has clicked on this element ("" = on none)
        time_changed = QtCore.Signal(float)                      # the first time cursor has moved

        def __init__(self, parent=None):
            super().__init__(parent)
            self.serial, self.file_name, self.map_wanted, self.dialog = 0, "diagram.png", False, None
            self._told = ("", None)
            self.canvas = canvas = Canvas(self)
            self.model = canvas.model
            self.map, self.levels = Map(self, canvas), Levels(self, canvas)
            self.setFocusProxy(canvas)
            self.actions_by_name = {
                "fit": self._action("Fit to window", "fit", canvas.fit, "Ctrl+0"),
                "actual_size": self._action("Actual size (1:1)", "actual", lambda: self.set_view("1:1"), "Ctrl+Alt+1"),
                "zoom_in": self._action("Zoom in", "zin", lambda: canvas.zoom(1.25), "Ctrl+=", "Ctrl++"),
                "zoom_out": self._action("Zoom out", "zout", lambda: canvas.zoom(0.8), "Ctrl+-"),
                "copy": self._action("Copy as picture", "copy", lambda: self._copy_and_say("picture"), "Ctrl+C"),
                "save": self._action("Save…", "save", self.save_dialog, "Ctrl+S"),
                "back": self._action("Previous step", "left", lambda: self.step(-1)),
                "next": self._action("Next step", "right", lambda: self.step(1)),
                "map": self._action("Small map", "map", self.toggle_map, "Ctrl+M"),
                "copy_svg": self._action("Copy as SVG", None, lambda: self._copy_and_say("svg"), "Ctrl+Shift+C"),
                "copy_id": self._action("Copy identifier", None, lambda: self._copy_and_say("id")),
                "highlight": self._action("Highlight", None, lambda: self._mark("highlight")),
                "only": self._action("Grey out the others", None, lambda: self._mark("only")),
                "clear": self._action("Clear all marks", None, lambda: self.command("clear")),
                "all_steps": self._action("Show all steps", None, lambda: self.command("step off")),
                "pdf": self._action("Export PDF…", None, lambda: self.save_dialog("pdf")),
                "find": self._action("Find", None, self._to_find, "Ctrl+F"),
                "found_next": self._action("Find", None, lambda: self.search(self.find.text(), 1), "F3"),
                "found_back": self._action("Find", None, lambda: self.search(self.find.text(), -1), "Shift+F3"),
            }
            self._build_bar()
            self.times = QtWidgets.QLabel(self)
            self.times.setTextFormat(Qt.TextFormat.RichText)
            self.times.setMinimumWidth(1)
            self.times.setContentsMargins(10, 2, 6, 3)
            middle = QtWidgets.QHBoxLayout()
            middle.setSpacing(0)
            for part, more in ((canvas, 1), (self.levels, 0), (self.map, 0)):
                middle.addWidget(part, more)
            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            layout.addWidget(self.bar)
            layout.addWidget(self.times)
            layout.addLayout(middle, 1)
            canvas.drawn.connect(lambda: self.painted.emit(self.serial))
            canvas.changed.connect(self._view_changed)
            canvas.chosen.connect(self._chosen)
            canvas.stepped.connect(lambda n: self.step(1 if n > 0 else -1, abs(n) == 2))
            self.setMinimumSize(240, 120)                        # the window may not grow by itself when a number appears in the bar
            self._look()
            self._arrange()

        # -- looks --------------------------------------------------------------------------- #
        def _action(self, text, picture, run, *keys):
            action = QtGui.QAction(tr(text), self)
            action.setToolTip(tr(text).rstrip("…") + (" (%s)" % keys[0] if keys else ""))
            action.picture = picture
            action.setShortcuts([QtGui.QKeySequence(k) for k in keys])
            action.triggered.connect(lambda _checked=False: run())
            self.addAction(action)
            return action

        def _build_bar(self):
            """The buttons above the drawing: nothing lies on it."""
            self.corner = 0                                      # what the window has over the right end of this row
            self.bar = QtWidgets.QWidget(self)
            self.bar.setObjectName("diagram_bar")
            self.bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            row = QtWidgets.QHBoxLayout(self.bar)
            row.setContentsMargins(12, 3, 6, 3)                  # left: the window puts its own (empty) row of buttons there
            row.setSpacing(2)
            self.buttons, self.count, self.hits, self.find = {}, QtWidgets.QLabel(self.bar), QtWidgets.QLabel(self.bar), Find(self)
            self.count.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.hits.setContentsMargins(5, 0, 5, 0)
            self.hits.hide()
            self.find.setFixedHeight(24)
            self.find.setMinimumWidth(48)
            self.find.setMaximumWidth(220)
            for name in ("fit", "actual_size", "zoom_in", "zoom_out", "copy", "save", "", "back", "count", "next", "-", "find", "hits", "map"):
                if name == "":
                    row.addSpacing(8)
                elif name == "-":
                    row.addStretch(1)
                elif name in ("count", "find", "hits"):
                    row.addWidget(getattr(self, name), 3 if name == "find" else 0)
                else:
                    button = self.buttons[name] = QtWidgets.QToolButton(self.bar)
                    button.setDefaultAction(self.actions_by_name[name])
                    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                    button.setProperty("iconOnly", True)
                    button.setIconSize(QtCore.QSize(16, 16))
                    button.setFixedSize(24, 24)
                    button.setAccessibleName(self.actions_by_name[name].text())
                    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                    row.addWidget(button)

        def _look(self):
            c = studio_theme.colour
            for action in self.actions_by_name.values():
                if action.picture:
                    action.setIcon(_icon(QtGui, QtCore, action.picture, c("text")))
            self.setStyleSheet(
                "#diagram_bar { background: %s; } QLabel { background: %s; color: %s; border: none; } "
                "#diagram_bar QToolButton { background: transparent; border: none; border-radius: 4px; padding: 0; } "
                "#diagram_bar QToolButton:hover { background: %s; } "
                "#diagram_bar QLineEdit { background: %s; color: %s; border: 1px solid %s; border-radius: 4px; padding: 0 6px; min-height: 0; } "
                "#diagram_bar QLineEdit:focus { border-color: %s; }"
                % (c("chrome"), c("chrome"), c("text"), c("hover"), c("bg2"), c("text"), c("line"), c("accent")))

        def leave_corner(self, width):
            """The window has something of this width at the top right: the last button of this row stood below it."""
            if width != self.corner:
                self.corner = width
                self.bar.layout().setContentsMargins(12, 3, 6 + width, 3)
                self._arrange()

        def _arrange(self):
            """What stands beside the canvas: levels for a timing chart, the small map for a large drawing where there is room."""
            drawing = self.model.drawing
            timing, steps = drawing.axis is not None and bool(drawing.signals), bool(drawing.steps)
            room = self.width() >= 640 and self.height() >= 300
            self.map.setVisible("map" not in self.hidden and (self.map_wanted or room and len(drawing.elements) >= LARGE))
            self.map.setFixedWidth(max(90, min(180, self.width() // 5)))
            self.levels.setVisible(timing)
            if timing:
                self.levels.setFixedWidth(self.levels.wanted(max(110, self.width() * 0.34)))
            self.times.setVisible(timing and not self.tidy)
            for name, text, key in (("back", "Previous step" if steps else "Previous edge", "PgUp"), ("next", "Next step" if steps else "Next edge", "PgDn")):
                self.actions_by_name[name].setText(tr(text))
                self.actions_by_name[name].setToolTip("%s (%s)" % (tr(text), key))
            self.count.setVisible(steps)
            if steps:
                self.count.setFixedWidth(self.count.fontMetrics().horizontalAdvance("%d / %d" % ((len(drawing.steps),) * 2)) + 10)

            shown = [n for n in self.buttons if n not in ("back", "next") or steps or timing]
            need = self.corner + 46 + 26 * len(shown) + 48 + (self.count.width() if steps else 0) + (self.hits.sizeHint().width() if self.model.query else 0)
            for name in ("actual_size", "map", "save", "copy", "zoom_out", "zoom_in", "fit"):       # a narrow window: these are in the menu and on keys, too
                if need > self.width():
                    shown.remove(name)
                    need -= 26
            if steps and need > self.width():                    # the line of the window says the number of the step, too
                self.count.hide()
            for name, button in self.buttons.items():
                button.setVisible(name in shown)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self._arrange()

        def toggle_map(self):
            """Ctrl+M: the same as its entry among the things over the content."""
            on = self.map.isHidden()
            self.map_wanted = self.map_wanted or on
            self.hidden = self.hidden - {"map"} if on else self.hidden | {"map"}
            self._arrange()

        def present(self):
            model = self.model
            if self.canvas.scene is None or not model.elements:
                return ()
            large = self.width() >= 640 and self.height() >= 300 and len(model.elements) >= LARGE
            return [name for name, there in (("selection", model.selected is not None or model.found), ("time", model.cursors != [None, None]),
                                             ("map", self.map_wanted or large)) if there]

        def overlays_changed(self):
            self.model.hidden = self.hidden
            self._arrange()
            self.canvas.update()

        # -- what every pane offers ------------------------------------------------------------ #
        def set_content(self, item, serial, keep=True):
            if item.get("kind") != KIND:
                raise ValueError("this window shows diagrams, not %s" % item.get("kind"))
            drawing = unpack(item)                               # ValueError before anything has changed
            self.serial = serial
            self.canvas.show_drawing(drawing, keep)
            last[:] = drawing, self.canvas.scene
            if self.find.text() != self.model.query:
                self.find.setText(self.model.query)
            self._arrange()
            self._refresh()

        def describe(self):
            return self.model.describe() if self.canvas.scene is not None else {}

        def view(self):
            if self.canvas.scene is None:
                return {}
            view = self.model.view
            return {"zoom": round(view.scale, 3), "mode": view.mode, "area": [int(round(v)) for v in view.area()]}

        def set_view(self, zoom=None, at=None, area=None):
            """As for pictures, in units of the drawing; *at* may also be the identifier of an element."""
            model, view = self.model, self.model.view
            x, y, w, h = model.bounds
            size = "the drawing reaches from %d, %d to %d, %d" % (x, y, x + w, y + h)
            point = None
            if at is not None:                                   # everything is checked before anything moves
                try:
                    point = _numbers(at, 2, "at is x, y or the identifier of an element; " + size)
                except ValueError:
                    if not isinstance(at, str):
                        raise
                    b = model.boxes[model.index[model.resolve(at)[0]]]
                    point = b[0] + b[2] / 2, b[1] + b[3] / 2
            if area is not None:
                box = _numbers(area, 4, "area is x, y, width, height; " + size)
                if box[2] <= 0 or box[3] <= 0:
                    raise ValueError("area is x, y, width, height with a width and height above 0; " + size)
            if zoom is not None:
                model.set_zoom(zoom)
            if area is not None:
                view.show_area(*box)
            if point is not None:
                view.center(*point)
            self.canvas.moved()

        @staticmethod
        def thumbnail(item, width, height):
            drawing, theme = unpack(item), theme_name()
            if last[0] is not drawing or last[1].theme != theme:
                last[:] = drawing, Scene(DiagramModel(drawing, measure), theme)
            _x, _y, w, h = last[1].model.bounds
            factor = min(2 * width / w, 2 * height / h)
            return last[1].image(w * factor, h * factor).scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)

        def tool_actions(self):
            """None: the window lays such buttons over the pane, and here nothing may cover the drawing. They are in the bar above it."""
            return []

        def menu_actions(self):
            a = self.actions_by_name
            for name in ("highlight", "only", "copy_id"):
                a[name].setEnabled(self._meant() is not None)
            return [a["copy"], a["copy_svg"], a["copy_id"], None, a["highlight"], a["only"], a["clear"], *([a["all_steps"]] if self.model.step is not None else []),
                    None, a["fit"], a["actual_size"], a["map"], a["find"], None, a["save"], a["pdf"]]

        def data(self):
            """The JSON of the drawing as bytes (uint8): ``window:NAME`` hands it on, and ``fullseye.show`` takes it as a drawing."""
            return [np.frombuffer(self.model.drawing.to_json().encode("utf-8"), np.uint8)]

        def marked(self):
            return self.model.marked()

        def copy(self, what=None):
            """Write the clipboard and return the note for the person. Only called when somebody asks for it."""
            what = what or "picture"
            scene = self._scene(None)
            if what == "id":
                one = self._meant()
                if one is None:
                    raise ValueError(tr("Click on an element first"))
                _to_clipboard(QtGui, lambda: self._mime(text=one))
                return "%s: %s" % (tr("copied"), one)
            if what == "svg":
                text = self.model.svg(scene.theme)
                _to_clipboard(QtGui, lambda: self._mime(text=text, svg=text))
                return tr("copied")
            if what not in ("picture", "visible"):
                raise ValueError("copy takes %s, not %r" % (", ".join(self.COPIES), what))
            if what == "visible":
                self.canvas.cursor = None                        # the outline that follows the mouse is no part of it
            image = _grab_picture(self.canvas).toImage().convertToFormat(QtGui.QImage.Format.Format_RGB32) if what == "visible" else self.image()
            png = self._png(image)
            _to_clipboard(QtGui, lambda: self._mime(image=image, png=png))
            return tr("copied")

        @staticmethod
        def _png(image):
            space = QtCore.QBuffer()
            space.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
            image.save(space, "PNG", 80)
            return space.data()

        @staticmethod
        def _mime(text=None, svg=None, image=None, png=None):
            data = QtCore.QMimeData()
            if text is not None:
                data.setText(text)
            if svg is not None:
                data.setData("image/svg+xml", svg.encode("utf-8"))
            if image is not None:
                data.setImageData(image)
                data.setData("image/png", png)
                data.setData('application/x-qt-windows-mime;value="PNG"', png)
            return data

        def _scene(self, theme):
            scene = self.canvas.scene
            if scene is None:
                raise ValueError("the window is empty")
            return scene if theme in (None, scene.theme) else Scene(self.model, theme)

        def _cursors_on(self, p, scene, scale):
            if self.model.drawing.axis is not None:
                p.setRenderHints(p.RenderHint.Antialiasing | p.RenderHint.TextAntialiasing)
                p.scale(scale, scale)
                p.translate(-self.model.bounds[0], -self.model.bounds[1])
                scene.cursors(p, 1.5, words=True)

        def image(self, scale=2.0, theme=None, most=16_000_000):
            """The whole drawing with its marks as a QImage; made smaller when more than *most* pixels came out."""
            scene = self._scene(theme)
            _x, _y, w, h = self.model.bounds
            scale = min(scale, math.sqrt(most / (w * h)), 30000 / w, 30000 / h)
            image = scene.image(w * scale, h * scale)
            with QtGui.QPainter(image) as p:
                self._cursors_on(p, scene, scale)
            return image

        def pdf(self):
            """The whole drawing as one page of its own size, on white paper: lines and letters, not pixels."""
            scene = self._scene("light")
            _x, _y, w, h = self.model.bounds
            points = min(0.75, 14000 / w, 14000 / h)             # 96 units are an inch; a page has at most 14400 points
            space = QtCore.QBuffer()
            space.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
            writer = QtGui.QPdfWriter(space)
            writer.setResolution(1200 if max(w, h) * points < 7000 else 300)
            writer.setPageSize(QtGui.QPageSize(QtCore.QSizeF(w * points, h * points), QtGui.QPageSize.Unit.Point, "", QtGui.QPageSize.SizeMatchPolicy.ExactMatch))
            writer.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0))
            writer.setTitle(self.model.drawing.title or "diagram")
            writer.setCreator("Fullseye")
            with QtGui.QPainter(writer) as p:
                scene.whole(p, writer.width(), exact=True)
                self._cursors_on(p, scene, writer.width() / w)
            space.close()
            return space.data().data()

        def save(self, path):
            """PNG and SVG as seen, PDF on white paper, CSV and JSON; by the ending of *path*."""
            path = os.path.abspath(os.path.expanduser(os.fspath(path)))
            theme, ext = self._scene(None).theme, os.path.splitext(path)[1].lower()
            if ext == ".pdf":
                write(path, self.pdf())
            elif ext == ".png":
                write(path, self._png(self.image()).data())
            else:
                self.model.save(path, theme)

        def release(self):
            canvas = self.canvas
            canvas._ticks.stop()
            canvas._sharp.stop()
            self.map.late.stop()
            if last[1] is canvas.scene:
                last[:] = None, None
            canvas.scene = canvas._overview = canvas._overview_key = canvas._glide = None
            canvas._layers = [[None, None, None], [None, None, None]]

        def set_time(self, t):
            """Put the first time cursor (windows that share one time)."""
            axis = self.model.drawing.axis
            if axis is not None:
                self.model.set_cursor(max(axis.t0, min(axis.t1, float(t))))
                self._refresh()

        # -- commands ------------------------------------------------------------------------------ #
        def command(self, words):
            """What :meth:`DiagramModel.command` does, seen at once. Returns facts with one sentence in ``done``."""
            self._scene(None)
            answer = self.model.command(words)
            if self.find.text() != self.model.query:
                self.find.setText(self.model.query)
            self.canvas._glide = None
            self._refresh()
            return answer

        def step(self, direction, second=False):
            """One step on or back; in a timing chart without steps the cursor goes to the next change."""
            if self.model.drawing.steps:
                self.model.go("next" if direction > 0 else "previous")
                self._refresh()
            elif self.model.drawing.axis is not None:
                self.model.edge(direction, 1 if second else 0)
                self._chosen()

        def search(self, text, step=0):
            self.model.find(text, step)
            self._refresh()

        def _to_find(self):
            self.find.setFocus(Qt.FocusReason.ShortcutFocusReason)
            self.find.selectAll()

        def _meant(self):
            """The element of the right click, else the selected one."""
            return self.canvas.meant or self.model.selected

        def _mark(self, name):
            one = self._meant()
            if one is not None:
                getattr(self.model, name)([one])
                self._refresh()

        # -- for the window ---------------------------------------------------------------------------- #
        def contextMenuEvent(self, event):
            """Only where no window makes the menu (a program of its own that uses the pane)."""
            self.canvas.point_at(self.canvas.mapFrom(self, event.pos()))
            self.canvas.meant = self.canvas.cursor
            self.menu = menu = QtWidgets.QMenu(self)
            menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            for action in self.menu_actions():
                menu.addSeparator() if action is None else menu.addAction(action)
            menu.aboutToHide.connect(lambda: QtCore.QTimer.singleShot(0, lambda: setattr(self.canvas, "meant", None)))
            menu.popup(event.globalPos())

        def save_dialog(self, ending="png"):
            """Ask for a file name without blocking the viewer (no nested event loop)."""
            order = [ending] + [k for k in ("png", "svg", "pdf", "csv", "json") if k != ending]
            self.dialog = dialog = QtWidgets.QFileDialog(self.window(), tr("Save…").rstrip("…"), os.path.splitext(self.file_name)[0] + "." + ending,
                                                         ";;".join("%s (*.%s)" % (k.upper(), k) for k in order))
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix(ending)
            dialog.filterSelected.connect(lambda text: dialog.setDefaultSuffix(text.split(" ")[0].lower()))
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.fileSelected.connect(self._save_and_say)
            dialog.open()

        def _copy_and_say(self, what=None):
            try:
                self.said.emit(self.copy(what))
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(tr("not copied: %s") % (str(exc) or type(exc).__name__))

        def _save_and_say(self, path):
            try:
                self.save(path)
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(tr("not saved: %s") % (str(exc) or type(exc).__name__))
            else:
                self.said.emit(tr("saved: %s") % os.path.basename(path))

        def _chosen(self):
            self._refresh()
            selected, t = self.model.selected or "", self.model.cursors[0]
            before, self._told = self._told, (selected, t)
            if selected != before[0]:
                self.selected.emit(selected)
            if t is not None and t != before[1]:
                self.time_changed.emit(t)

        def _refresh(self):
            """Everything beside the drawing says what is true now."""
            model, colours = self.model, fmt.LOOKS[theme_name()]
            if model.drawing.steps:
                self.count.setText("%s / %d" % ("–" if model.step is None else model.step + 1, len(model.drawing.steps)))
            before = self.hits.text()
            self.hits.setText(("%d / %d" % (model.at_found + 1, len(model.found)) if model.found else tr("not found")) if model.query else "")
            if self.hits.text() != before:
                self.hits.setVisible(bool(model.query))
                self._arrange()
            if model.drawing.axis is not None:
                parts = ["<span style='color:%s'><b>%s</b> %s</span>" % (colours[key], name, _html(model.time_words(t)))
                         for name, key, t in zip("AB", ("cursor", "cursor2"), model.cursors) if t is not None]
                parts += ["<b>Δ</b> " + _html(model.distance_words())] if model.distance() is not None else []
                hint = "Click: time cursor" if model.cursors[0] is None else "Shift + click: second" if model.cursors[1] is None else ""
                parts += ["<span style='color:%s'>%s</span>" % (studio_theme.colour("muted"), _html(tr(hint)))] if hint else []
                self.times.setText("&nbsp;&nbsp;&nbsp; ".join(parts))
            self.canvas.update()
            self._view_changed()

        def _view_changed(self):
            if self.canvas.scene is not None:
                self.status.emit(self.model.status(language(), self.canvas.cursor))
                self.levels.update()
                self.map.update()
                self.view_changed.emit()

    return DiagramPane
