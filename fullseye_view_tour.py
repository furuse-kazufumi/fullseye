# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Shows in the window itself what one can do there: a ring or an arrow at the real place, one thing at a time.

The steps are the rows of ``fullseye_view_guide`` (one table for the list, the tooltips and this). Here stands only where each of them is in a window now
(:data:`PLACES`, from the real parts; a step without a place is left out) and by what one sees that the person has done it (:data:`SIGNS`). The tour itself
changes nothing: no drag, no click and no choice comes from it. It lies over the content as a widget of its own, so no saved, copied or sent picture has it."""
import os
from functools import partial

import fullseye_view_guide as guide
from fullseye_view_paint import _guard_paint, _seen_at

ORANGE, WHITE = "#ff7a00", "#ffffff"
CYCLE = 2600                                                     # ms for one slow pull of the arrow, with a rest at its end
SMALL = (330, 230)                                               # smaller than this there is no room for the drawing: the words alone


def _part(rect, x, y):
    return rect.left() + rect.width() * x, rect.top() + rect.height() * y


def _in(widget, pane, rect=None):
    """A rectangle of a part of the pane, in coordinates of the pane."""
    from PySide6 import QtCore
    rect = widget.rect() if rect is None else rect
    corner = widget.mapTo(pane, QtCore.QPoint(0, 0))
    return QtCore.QRectF(rect).translated(corner.x(), corner.y())


def _picture(pane):
    """The part of the picture that is seen."""
    canvas = getattr(pane, "canvas", None)
    if not hasattr(canvas, "mapFromScene") or canvas.picture is None:
        return None
    seen = canvas.mapFromScene(canvas.sceneRect()).boundingRect().intersected(canvas.viewport().rect())
    return _in(canvas.viewport(), pane, seen) if not seen.isEmpty() else None


def _drawing(pane):
    """The field between the axes of a chart."""
    from PySide6 import QtCore
    if pane.kind == "plot":
        # クリックの判定と同じ作図領域を使う。 / Use the same plot panels as hit testing.
        panels = pane.seen.frame.get("panels", ()) if pane.seen is not None else ()
        panel = max(panels, key=lambda p: p["box"][2] * p["box"][3], default=None)
        return _in(pane.canvas, pane, QtCore.QRectF(*panel["box"])) if panel is not None else None
    scene = pane.canvas.scene
    scene = scene() if callable(scene) else scene
    fields = [s for s in scene or () if s[0] == "rect" and s[3] > 0.4 * pane.canvas.width()]
    if not fields:
        return None
    _name, x, y, w, h = max(fields, key=lambda s: (s[3] * s[4] < 0.97 * pane.canvas.width() * pane.canvas.height(), s[3] * s[4]))[:5]
    return _in(pane.canvas, pane, QtCore.QRectF(x, y, w, h))


def _column(pane):
    found = pane.table.places() if pane.model is not None else []
    return found[0] if found else None


def _bar_target(pane, filtered=False, drag=False, column=None):
    """見えていて操作できるヒストグラムを探す。 / Find a histogram with enough exposed space for the gesture."""
    from PySide6 import QtCore
    if pane.model is None:
        return None, None
    table = pane.table
    viewport = table.viewport()
    exposed = viewport.rect().intersected(QtCore.QRect(table.frozen, 0, viewport.width(), viewport.height()))
    for key, x, wide in table.places():
        if (column is not None and column != key) or (filtered and pane.model.condition.span(key) is None):
            continue
        bars = table.bars_of(x, wide).intersected(exposed)
        if not bars.isEmpty() and (not drag or bars.width() >= 8):
            return key, _in(viewport, pane, bars)
    return None, None


def _bars(pane):
    return _bar_target(pane, drag=True)[1]


def _row(pane, number=False):
    from PySide6 import QtCore
    table, found = pane.table, _column(pane)
    high = table.viewport().height() - table.foot - table.head
    if not found or not len(pane.model.order) or high < table.row_height:
        return None
    at = min(3, len(pane.model.order) - 1, int(high // table.row_height) - 1) * table.row_height + table.head
    left = max(table.frozen, found[1]) if number else 0
    right = min(table.viewport().width(), found[1] + found[2]) if number else table.viewport().width()
    return _in(table.viewport(), pane, QtCore.QRect(left, at, right - left, table.row_height))


def _inset(pane):
    from PySide6 import QtCore
    layer = getattr(pane, "layer", None)
    if layer is None or not layer.there():
        return None
    for _inset_, _made, box, _tip in layer.insets.laid(layer.view(), layer.look()):
        return _in(pane.canvas.viewport(), pane, QtCore.QRectF(box[0], box[1], box[2] - box[0], box[3] - box[1]))
    return None


def _colours(pane):
    strip = getattr(pane, "strip", None)
    return _in(strip, pane) if strip is not None and strip.isVisibleTo(pane) and getattr(strip, "how", None) else None


def salient(array):
    """``(x, y, width, height)`` of the largest thing in a picture that differs from its ground, or ``None``: an example that surrounds something says more
    than one on the empty ground. What touches the edge or fills a quarter of the picture is not taken."""
    import numpy as np
    if array is None or array.ndim not in (2, 3) or min(array.shape[:2]) < 16:
        return None
    k = max(1, -(-max(array.shape[:2]) // 160))
    small = array[k // 2::k, k // 2::k]
    small = np.nan_to_num((small[..., :3].mean(2) if small.ndim == 3 else small).astype(float), posinf=0.0, neginf=0.0)
    far = np.abs(small - np.median(small))
    if not far.max() > 0:
        return None
    left, best = far > 0.5 * np.percentile(far, 99.5), None
    left &= far > 3.0 * np.median(far)
    for y, x in zip(*np.nonzero(left)):
        if not left[y, x]:
            continue
        stack, count, box = [(y, x)], 0, [x, y, x, y]
        left[y, x] = False
        while stack:
            b, a = stack.pop()
            count += 1
            box = [min(box[0], a), min(box[1], b), max(box[2], a), max(box[3], b)]
            for d, c in ((b + 1, a), (b - 1, a), (b, a + 1), (b, a - 1)):
                if 0 <= d < left.shape[0] and 0 <= c < left.shape[1] and left[d, c]:
                    left[d, c] = False
                    stack.append((d, c))
        edge = box[0] == 0 or box[1] == 0 or box[2] == left.shape[1] - 1 or box[3] == left.shape[0] - 1
        if count >= 4 and not edge and count < left.size / 4 and (best is None or count > best[0]):
            best = count, box
    return None if best is None else tuple(int(v) * k for v in (best[1][0], best[1][1], best[1][2] - best[1][0] + 1, best[1][3] - best[1][1] + 1))


def _thing(pane):
    """The striking thing of the picture in the pane, when it is seen as a whole."""
    from PySide6 import QtCore
    seen, canvas = _picture(pane), pane.canvas
    if seen is None:
        return None
    if getattr(pane, "_salient", (None,))[0] is not canvas.picture:
        pane._salient = canvas.picture, salient(canvas.picture.array)
    if pane._salient[1] is None:
        return None
    rect = _in(canvas.viewport(), pane, canvas.mapFromScene(QtCore.QRectF(*pane._salient[1])).boundingRect())
    return rect if seen.contains(rect) else None


def _around(pane):
    """From one corner to the other around the striking thing, else in the middle of the picture."""
    rect, seen = _thing(pane), _picture(pane)
    if rect is None:
        return _slanted(seen)
    far = max(14.0, 0.35 * max(rect.width(), rect.height()))
    rect = rect.adjusted(-far, -far, far, far).intersected(seen)
    return _part(rect, 0, 0), _part(rect, 1, 1)


def _on(pane):
    return _spot(_thing(pane)) or _spot(_picture(pane))


def _frames(pane):
    """The row of frames under a film."""
    from PySide6 import QtCore
    axis = pane.axis
    left, wide = axis.inner()
    if pane.model.count < 2 or pane.model.error or not axis.isVisibleTo(pane):
        return None
    return _in(axis, pane, QtCore.QRectF(left, axis.strip_top, wide, axis.strip_height))


def _frame_drag(pane, loop=False):
    """左右の端点が異なるコマを指すドラッグ。 / Point the drag at two distinct frames."""
    rect = _frames(pane)
    if rect is None:
        return None
    left, wide = pane.axis.inner()
    for start, end in ((0.3, 0.7) if loop else (0.2, 0.6), (0.0, (wide - 1) / wide)):
        if pane.axis.frame_at(left + round(start * wide)) != pane.axis.frame_at(left + round(end * wide)):
            return _across(rect, 0.5, start, end)
    return None


def _time_zoom(pane):
    model = pane.model
    return _spot(_frames(pane)) if model.count and (model.window is not None or model.minimum_time_span() < model.duration * 0.999) else None


def _film(pane):
    if not pane.model.count or pane.model.error:
        return None
    return _in(pane.canvas, pane, pane.canvas.rooms()[-1][1])


def _above(pane):
    """The middle of the side "top" of the cube, while it is seen."""
    from fullseye_view_cube import faces
    cube = pane._cube
    if not cube.isVisibleTo(pane) or (0, 0, 1) not in list(cube._seen()):
        return None
    return _spot(_in(cube, pane, cube._polygon(faces()[(0, 0, 1)]).boundingRect()))


def _across(rect, y=0.5, x0=0.3, x1=0.7):
    return None if rect is None else (_part(rect, x0, y), _part(rect, x1, y))


def _slanted(rect, start=(0.3, 0.3), end=(0.62, 0.68)):
    return None if rect is None else (_part(rect, *start), _part(rect, *end))


def _spot(rect, x=0.5, y=0.5):
    return None if rect is None else (_part(rect, x, y),)


#: (kind, what): the place in the pane now: one point = a ring, two = an arrow from the first to the second, ``None`` = not there now.
PLACES = {
    ("picture", "area"): _around,
    ("picture", "line"): lambda p: _across(_picture(p), (lambda r, s: 0.4 if r is None else (r.center().y() - s.top()) / s.height())(_thing(p), _picture(p)), 0.12, 0.88),
    ("picture", "zoom"): _on,
    ("picture", "whole"): lambda p: _spot(_picture(p), 0.6, 0.6),
    ("picture", "point"): _on,
    ("picture", "own"): lambda p: _spot(_inset(p)),
    ("picture", "move"): lambda p: _across(_inset(p), 0.25, 0.3, 0.8),
    ("picture", "shown"): lambda p: (lambda r: r and (_part(r, 0.35, 0.03), _part(r, 0.35, 0.4)))(_colours(p)),
    ("picture", "full"): lambda p: _spot(_colours(p), 0.35),
    ("chart", "part"): lambda p: _across(_drawing(p)),
    ("chart", "zoom"): lambda p: _spot(_drawing(p)),
    ("chart", "all"): lambda p: _spot(_drawing(p)),
    ("plot", "points"): lambda p: _slanted(_drawing(p), (0.15, 0.15), (0.85, 0.85)),
    ("plot", "zoom"): lambda p: _spot(_drawing(p)),
    ("plot", "all"): lambda p: _spot(_drawing(p)),
    ("features", "range"): lambda p: _across(_bars(p), 0.5, 0.35, 0.95),
    ("features", "large"): lambda p: _spot(_bar_target(p)[1], 0.4),
    ("features", "unrange"): lambda p: _spot(_bar_target(p, filtered=True)[1], 0.4),
    ("features", "above"): lambda p: _spot(_row(p, True), 0.8),
    ("features", "region"): lambda p: _spot(_row(p), 0.35),
    ("video", "frame at"): _frame_drag,
    ("video", "loop"): lambda p: _frame_drag(p, loop=True),
    ("video", "time"): _time_zoom,
    ("video", "all time"): lambda p: _spot(_frames(p)) if p.model.window is not None else None,
    ("video", "area"): lambda p: _slanted(_film(p)),
    ("video", "zoom"): lambda p: _spot(_film(p)),
    ("video", "whole"): lambda p: _spot(_film(p), 0.6, 0.6),
    ("3d", "turn"): lambda p: _across(_in(p, p), 0.45, 0.35, 0.65),
    ("3d", "from above"): _above,
    ("3d", "zoom"): lambda p: _spot(_in(p, p)),
    ("3d", "shift"): lambda p: _across(_in(p, p), 0.45, 0.35, 0.65),
    ("3d", "whole"): lambda p: _spot(_in(p, p), 0.2, 0.3),
}


def _look(pane):
    view = pane.view()
    return repr({k: view[k] for k in sorted(view) if k in ("mode", "zoom", "scale", "range", "x", "y", "axis", "zoomed")}) if isinstance(view, dict) else repr(view)


def _available(pane):
    return pane is not None and getattr(pane, "detail", None) is None and not getattr(getattr(pane, "layer", None), "within", False)


#: what: the shadow of what happens, drawn beside the arrow: a rectangle that grows, a coloured part of a field, or a line with its small chart.
SHADOWS = {"area": "box", "points": "box", "part": "band", "range": "band", "loop": "band", "line": "line"}
FIELDS = {("chart", "part"): _drawing, ("features", "range"): _bars, ("video", "loop"): _frames}


def keep_free(pane):
    """Rectangles that the card should not cover: a chart with the numbers at its axes, the row of frames, the cube."""
    kind = pane.kind
    if kind in ("chart", "plot"):
        rect = _drawing(pane)
        return [rect.adjusted(-55, -6, 4, 42)] if rect is not None else []
    if kind == "features":
        rect = _bars(pane)
        return [rect.adjusted(-6, -44, 6, 4)] if rect is not None else []
    rect = _frames(pane) if kind == "video" else _thing(pane) if kind == "picture" else None
    return [rect] if rect is not None else []


def profile(pane, one, two):
    """The real grey values along a line that is only shown, 0 to 1: nothing is measured or chosen."""
    import numpy as np
    from PySide6 import QtCore
    canvas = pane.canvas
    ends = [_seen_at(canvas, canvas.viewport().mapFrom(pane, QtCore.QPoint(int(x), int(y)))) for x, y in (one, two)]
    array = canvas.picture.array
    xs = np.clip(np.linspace(ends[0][0], ends[1][0], 90).astype(int), 0, array.shape[1] - 1)
    ys = np.clip(np.linspace(ends[0][1], ends[1][1], 90).astype(int), 0, array.shape[0] - 1)
    values = np.nan_to_num((array[ys, xs, :3].mean(1) if array.ndim == 3 else array[ys, xs]).astype(float))
    low, high = values.min(), values.max()
    return ((values - low) / (high - low) if high > low else values * 0 + 0.5).tolist()


#: what: what changes when the person has done it. Without one here: ``_look``, how the content lies in the window.
SIGNS = {
    "area": lambda p: getattr(p.canvas, "mark", None) if len(getattr(p.canvas, "mark", None) or ()) == 4 else None,
    "point": lambda p: getattr(p.canvas, "mark", None) if len(getattr(p.canvas, "mark", None) or ()) == 2 else None,
    "range": lambda p: repr([p.model.condition.span(k) for k in p.model.columns]),
    "above": lambda p: repr([p.model.condition.span(k) for k in p.model.columns]),
    "large": lambda p: p.closer.isVisible(),
    "region": lambda p: repr(sorted(p.model.selected)) if hasattr(p.model, "selected") else repr(p.model.current),
    "part": lambda p: repr((p.model.range, p.model.hues, p.model.box)),
    "own": lambda p: repr(sorted(p.insets.views)),
    "move": lambda p: repr([i["at"] for i in p.insets.all]) if p.insets.all and "at" in p.insets.all[0] else repr([sorted(i.items(), key=str)[:3] for i in p.insets.all]),
    "shown": lambda p: repr(p.strip.how),
    "full": lambda p: repr(p.strip.how),
    "line": lambda p: p.canvas.arm,
    "time": lambda p: repr(p.model.window),
    "all time": lambda p: repr(p.model.window),
}

# 操作が確定した時の通知を使う。 / Use the completed gesture, including a repeat of the same selection.
SELECTIONS = {("plot", "points"): "rows", ("video", "area"): "area", ("video", "frame at"): "frame", ("video", "loop"): "loop"}


def steps(pane):
    """``[(what, title, sentence, short way)]`` of what this window can show now, in the order of the list."""
    if not _available(pane):
        return []                                                # a small window fills this one: other things are seen
    kind, insets, strip = pane.kind, getattr(pane, "insets", None), getattr(pane, "strip", None)
    table = guide.table(kind, getattr(pane, "lined", False), bool(insets is not None and insets.seen), _colours(pane) is not None if strip is not None else False)
    return [(what, guide.title(what, getattr(getattr(pane, "model", None), "view", "histogram") if kind == "chart" else "histogram"), guide.sentence(kind, what, how, place), guide.way(how)) for what, how, place, _a in table if place_of(pane, what) is not None]


def place_of(pane, what):
    if not _available(pane):
        return None
    find = PLACES.get((pane.kind, what))
    return find(pane) if find else None


def calm():
    """Has the person asked the system for less movement? Then the arrow stands still."""
    if os.environ.get("FULLSEYE_CALM"):
        return True
    if os.name != "nt":
        return False
    import ctypes
    on = ctypes.c_int(1)
    return bool(ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)) and not on.value      # SPI_GETCLIENTAREAANIMATION


def tour_class(QtWidgets, QtGui, QtCore):
    import studio_theme
    Qt = QtCore.Qt

    class Drawing(QtWidgets.QWidget):
        """The veil, the ring or the arrow, and the short word. The mouse goes through it."""

        def __init__(self, tour):
            super().__init__(tour.body)
            self.tour, self.phase = tour, 1.0
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

        @_guard_paint
        def paintEvent(self, _event):
            tour = self.tour
            if not tour.lay(redraw=False):
                return
            place = tour.place
            with QtGui.QPainter(self) as p:
                p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                if not tour.trying:
                    p.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 70))
                if place is None or tour.small:
                    return
                p.setOpacity(0.35 if tour.trying else 1.0)
                one = place[0]
                self.shadow(p, one, one + (place[-1] - one) * max(0.12, self.phase))
                if len(place) == 1:
                    for colour, wide in ((WHITE, 8), (ORANGE, 4.5)):
                        p.setPen(QtGui.QPen(QtGui.QColor(colour), wide))
                        p.drawEllipse(one, 15 + 3 * (1 - self.phase), 15 + 3 * (1 - self.phase))
                    tip = one
                else:
                    tip = one + (place[1] - one) * max(0.12, self.phase)
                    line = QtCore.QLineF(one, tip)
                    back = QtCore.QLineF(tip, one).unitVector()
                    along, side = QtCore.QPointF(back.dx(), back.dy()), QtCore.QPointF(-back.dy(), back.dx())
                    head = QtGui.QPolygonF([tip, tip + along * 17 + side * 9, tip + along * 17 - side * 9])
                    for colour, more in ((WHITE, 4), (ORANGE, 0)):
                        p.setPen(QtGui.QPen(QtGui.QColor(colour), 5 + more, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                        p.drawLine(line.p1(), tip + along * min(12, line.length()))
                        p.setPen(QtGui.QPen(QtGui.QColor(colour), more, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin) if more else Qt.PenStyle.NoPen)
                        p.setBrush(QtGui.QColor(colour))
                        p.drawPolygon(head)
                        p.drawEllipse(one, 7, 7)
                font = p.font()
                font.setBold(True)
                font.setPixelSize(15)
                p.setFont(font)
                label = tour.label
                p.setPen(QtGui.QPen(QtGui.QColor(WHITE), 2))
                p.setBrush(QtGui.QColor(ORANGE))
                p.drawRoundedRect(label, 6, 6)
                p.setPen(QtGui.QColor("#1a1000"))
                p.drawText(label, int(Qt.AlignmentFlag.AlignCenter), tour.short)

        def shadow(self, p, one, tip):
            """A faint drawing of what would happen. The content itself stays as it is."""
            tour = self.tour
            sort, pen = SHADOWS.get(tour.steps[tour.at][0]), QtGui.QPen(QtGui.QColor(255, 122, 0, 230), 1.6)
            if tour.trying or sort is None or len(tour.place) < 2:
                return
            p.setPen(pen)
            p.setBrush(QtGui.QColor(255, 150, 50, 70))
            if sort == "box":
                p.drawRect(QtCore.QRectF(one, tip).normalized())
            elif sort == "band" and tour.field is not None:
                band = QtCore.QRectF(QtCore.QPointF(one.x(), tour.field.top()), QtCore.QPointF(tip.x(), tour.field.bottom())).normalized()
                p.fillRect(band, QtGui.QColor(255, 150, 50, 90))
                p.drawLine(band.topLeft(), band.bottomLeft())
                p.drawLine(band.topRight(), band.bottomRight())
            elif sort == "line" and tour.curve:
                box = tour.chart
                p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 170), 1))
                p.setBrush(QtGui.QColor(20, 24, 30, 225))
                p.drawRoundedRect(box, 5, 5)
                box = box.adjusted(8, 8, -8, -8)
                seen = tour.curve[:max(2, round(len(tour.curve) * self.phase))]
                p.setPen(QtGui.QPen(QtGui.QColor(ORANGE), 1.8))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(box.left() + box.width() * i / (len(tour.curve) - 1), box.bottom() - box.height() * v) for i, v in enumerate(seen)]))

    class Tour(QtWidgets.QFrame):
        """The card with the words and the buttons; it owns the drawing."""
        gone = QtCore.Signal()

        def __init__(self, window, offered, what):
            self.body = window.centralWidget()
            super().__init__(self.body)
            self.host, self.trying, self.small, self.place, self.short, self.done = window, False, False, None, "", set()
            self.pane = window.pane
            self.serial = self.pane.serial
            self.closed, self.placement = False, None
            self.return_focus = window.focusWidget()
            self.label, self.chart, self.field, self.curve = QtCore.QRectF(), QtCore.QRectF(), None, []
            self.drawing = Drawing(self)
            self.setObjectName("tour")
            self.setStyleSheet(studio_theme.fill("#tour {{ background: {chrome}; border: 2px solid @; border-radius: 8px; }} #tour QLabel {{ background: transparent; color: {text}; }}"
                                                 " #tour QToolButton {{ padding: 3px 8px; }}").replace("@", ORANGE))
            box = QtWidgets.QVBoxLayout(self)
            box.setContentsMargins(12, 8, 10, 8)
            box.setSpacing(4)
            head = QtWidgets.QHBoxLayout()
            self.title, self.how, self.count = (QtWidgets.QLabel(self) for _ in range(3))
            for label in (self.title, self.how, self.count):
                label.setTextFormat(Qt.TextFormat.PlainText)
            self.title.setWordWrap(True)
            self.how.setWordWrap(True)
            font = self.title.font()
            font.setBold(True)
            font.setPixelSize(16)
            self.title.setFont(font)
            head.addWidget(self.title, 1)
            head.addWidget(self.count, 0, Qt.AlignmentFlag.AlignTop)
            box.addLayout(head)
            box.addWidget(self.how)
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(4)
            self.buttons = {}
            for name, run in (("before", lambda: self.go(-1)), ("after", lambda: self.go(1)), ("try", self.attempt), ("list", self.to_list), ("close", self.end)):
                button = self.buttons[name] = QtWidgets.QToolButton(self)
                button.setText(guide.word("tour " + name))
                button.clicked.connect(lambda _checked=False, run=run: run())
                row.addWidget(button)
            self.buttons["try"].setCheckable(True)
            row.addStretch(1)
            box.addLayout(row)
            self.clock = QtCore.QElapsedTimer()
            self.clock.start()
            self.timer = QtCore.QTimer(self, interval=40)
            self.timer.timeout.connect(self.tick)
            self.advance = QtCore.QTimer(self, singleShot=True, interval=900)
            self.advance.timeout.connect(lambda: self.go(1))
            self.still = calm()
            self.steps = offered
            self.at = next((n for n, s in enumerate(self.steps) if s[0] == what), 0)
            if self.pane.kind in ("plot", "video"):
                self.pane.selected.connect(self.selected)
            self.body.installEventFilter(self)
            self.host.installEventFilter(self)
            # ペインにキーのフォーカスを残す。 / Keep keyboard focus on the content until the user tabs into the guide.
            self.drawing.show()
            self.drawing.raise_()
            self.show()
            self.raise_()
            self.show_step()
            self.timer.start()

        def show_step(self):
            what, title, how, self.short = self.steps[self.at]
            self.advance.stop()
            self.trying, self.before = False, None
            self.title.setText(title)
            self.how.setText(how)
            self.count.setText("%d / %d%s" % (self.at + 1, len(self.steps), "  ✓" if what in self.done else ""))
            self.buttons["before"].setEnabled(self.at > 0)
            self.buttons["after"].setEnabled(self.at < len(self.steps) - 1)
            self.buttons["try"].setChecked(False)
            self.setAccessibleName("%s. %s" % (title, how))
            self.clock.restart()
            self.placement = None
            self.lay()

        def lay(self, redraw=True):
            """現在の場所を描画直前にも確認する。 / Resolve the target again before drawing."""
            if self.closed:
                return False
            pane, what = self.host.pane, self.steps[self.at][0]
            if pane is not self.pane or self.host.tidy:
                self.end()
                return False
            if self.serial != pane.serial:
                self.serial = pane.serial
                self.show_step()
                return not self.closed
            found = place_of(pane, what)
            if self.trying and (pane.kind, what) not in SELECTIONS:
                if what == "unrange":
                    if pane.model.condition.span(self.filtered) is None:
                        self.complete()
                    found = _spot(_bar_target(pane, filtered=True, column=self.filtered)[1], 0.4)
                elif found is not None or what == "all time":
                    after = self.sign()
                    if after != self.before and (after is not None or what not in ("area", "point")):
                        self.complete()
            if found is None:
                self.end()
                return False
            corner = pane.mapTo(self.body, QtCore.QPoint(0, 0))
            place = [QtCore.QPointF(x + corner.x(), y + corner.y()) for x, y in found]
            shift = QtCore.QPointF(corner)
            find = FIELDS.get((pane.kind, what))
            field = find(pane) if find else None
            field = field.translated(shift) if field is not None else None
            placement = self.body.size(), corner, place, field
            if self.placement == placement:
                return True
            self.placement, self.place, self.field = placement, place, field
            self.small = self.body.width() < SMALL[0] or self.body.height() < SMALL[1]
            self.drawing.setGeometry(self.body.rect())
            self.buttons["list"].setVisible(not self.small)      # room for the words of the others
            wide = min(self.body.width() - 12, max(300, self.minimumSizeHint().width()))
            self.setFixedWidth(wide)
            high = max(self.layout().heightForWidth(wide), self.layout().minimumSize().height())
            self.setFixedHeight(min(high, self.body.height() - 8))
            self.curve = profile(pane, *found) if what == "line" else []
            near = QtGui.QPolygonF(place).boundingRect().adjusted(-22, -22, 22, 22)
            self.label = self.beside(near)
            self.chart = QtCore.QRectF(near.center().x() - 95, near.top() - 82, 190, 76) if near.top() > 120 else QtCore.QRectF(near.center().x() - 95, self.label.bottom() + 6, 190, 76)
            free = [(r.translated(shift), 3) for r in keep_free(pane)]
            self.move(self.spot_for_card([(near, 12), (self.label, 12), (self.chart if self.curve else QtCore.QRectF(), 12), *free]))
            if redraw:
                self.drawing.update()
            return True

        def beside(self, near):
            """ラベルを描画領域の中に置く。 / Keep the marker label inside the drawing."""
            font = QtGui.QFont(self.font())
            font.setBold(True)
            font.setPixelSize(15)
            size = QtGui.QFontMetrics(font).size(0, self.short)
            wide, high = size.width() + 20, size.height() + 8
            low, right = self.body.height() - high - 4, self.body.width() - wide - 4
            x = min(max(4.0, near.center().x() - wide / 2), right)
            below, above = near.bottom() + 2, near.top() - 2 - high
            if below <= low or above >= 4:
                y = below if below <= low else above
            else:
                y = min(max(4.0, near.center().y() - high / 2), low)
                if near.right() + 2 <= right:
                    x = near.right() + 2
                elif near.left() - wide - 2 >= 4:
                    x = near.left() - wide - 2
            return QtCore.QRectF(x, y, wide, high)

        def spot_for_card(self, avoid):
            """Below, above or at a side: where the card covers least of what is pointed at, of a chart and of the numbers at its axes."""
            room, wide, high = self.body.rect(), self.width(), self.height()
            top = self.host.stage.mapTo(self.body, self.host.pane.pos()).y() + 4
            spots = [(x, min(max(0, y), room.height() - high)) for y in dict.fromkeys((room.height() - high - 4, top, (top + room.height() - high) // 2, top + 40, room.height() - high - 44))
                     for x in ((room.width() - wide) // 2, 6, room.width() - wide - 6)]

            def bad(spot):
                card = QtCore.QRectF(*spot, wide, high)
                return sum(weight * o.width() * o.height() for rect, weight in avoid for o in [card.intersected(rect)] if not o.isEmpty())
            return QtCore.QPoint(*min(spots, key=bad))

        def tick(self):
            if not self.lay() or not self.update_steps():
                return
            phase = 1.0 if self.still else min(1.0, (self.clock.elapsed() % CYCLE) / (CYCLE * 0.65))
            phase = phase * phase * (3 - 2 * phase)
            if phase != self.drawing.phase:
                self.drawing.phase = phase
                self.drawing.update()

        def complete(self):
            self.done.add(self.steps[self.at][0])
            self.trying = False
            self.count.setText("%d / %d  ✓" % (self.at + 1, len(self.steps)))
            self.buttons["try"].setChecked(False)
            self.drawing.update()
            self.advance.start()

        def selected(self, selection):
            key = SELECTIONS.get((self.pane.kind, self.steps[self.at][0]))
            if self.trying and not self.closed and self.serial == self.pane.serial and selection and key in selection:
                self.complete()

        def sign(self):
            return SIGNS.get(self.steps[self.at][0], _look)(self.host.pane)

        def attempt(self):
            """The person does it: the veil goes, the mouse reaches the content, and nothing is done for him."""
            if not self.lay():
                return
            self.advance.stop()
            what = self.steps[self.at][0]
            self.filtered = _bar_target(self.pane, filtered=True)[0] if what == "unrange" else None
            self.trying = True
            self.before = self.sign() if (self.pane.kind, what) not in SELECTIONS and what != "unrange" else None
            self.buttons["try"].setChecked(True)
            self.drawing.update()

        def go(self, by):
            if not self.lay() or not self.update_steps():
                return
            to = self.at + by
            if 0 <= to < len(self.steps):
                self.at = to
                self.show_step()

        def update_steps(self):
            current = self.steps[self.at][0]
            offered = steps(self.pane)
            if offered == self.steps:
                return True
            at = next((n for n, row in enumerate(offered) if row[0] == current), None)
            if at is None:
                self.end()
                return False
            self.steps, self.at = offered, at
            self.count.setText("%d / %d%s" % (at + 1, len(offered), "  ✓" if current in self.done else ""))
            self.buttons["before"].setEnabled(at > 0)
            self.buttons["after"].setEnabled(at < len(offered) - 1)
            self.title.setText(offered[at][1])
            return True

        def to_list(self):
            self.end()
            self.host.show_keys()

        def restore_focus(self):
            """案内のボタンから元の場所へ戻る。 / Return focus from the guide controls to the previous widget."""
            from shiboken6 import isValid
            focused, previous = self.host.focusWidget(), self.return_focus
            if focused in self.buttons.values() and previous is not None and isValid(previous) and previous.isVisibleTo(self.host):
                previous.setFocus()

        def end(self):
            if self.closed:
                return
            self.closed, self.trying = True, False
            self.timer.stop()
            self.advance.stop()
            self.body.removeEventFilter(self)
            self.host.removeEventFilter(self)
            self.restore_focus()
            for one in (self.drawing, self):
                one.hide()
                one.deleteLater()
            self.gone.emit()

        def eventFilter(self, thing, event):
            if thing is self.body and event.type() == QtCore.QEvent.Type.Resize:
                QtCore.QTimer.singleShot(0, self, self.lay)
            elif thing is self.host and event.type() == QtCore.QEvent.Type.WindowDeactivate:
                QtCore.QTimer.singleShot(0, self, self.end)      # a click outside of the window
            return False

        def take_key(self, event):
            """案内で使うキーだけを受け取る。 / Claim only guide navigation and focused guide button keys."""
            key = event.key()
            modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            plain = modifiers == Qt.KeyboardModifier.NoModifier
            step = {Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1, Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1}.get(key) if plain else None
            if plain and key == Qt.Key.Key_Escape:
                run = self.end
            elif step:
                run = partial(self.go, step)
            elif key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and (plain or modifiers == Qt.KeyboardModifier.ShiftModifier):
                run = partial(self.focus_button, key == Qt.Key.Key_Backtab or not plain)
            elif plain and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                focused = self.host.focusWidget()
                if focused not in self.buttons.values():
                    return False
                run = focused.click
            else:
                if event.type() == QtCore.QEvent.Type.ShortcutOverride and key not in (
                        Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta, Qt.Key.Key_AltGr):
                    self.restore_focus()
                return False
            if event.type() == QtCore.QEvent.Type.KeyPress:
                run()
            event.accept()
            return True

        def focus_button(self, backwards):
            """案内のボタン間でフォーカスを移す。 / Move focus among the guide buttons."""
            buttons = [b for b in self.buttons.values() if b.isVisible() and b.isEnabled()]
            if self.host.focusWidget() not in self.buttons.values():
                self.return_focus = self.host.focusWidget()
            current = next((n for n, b in enumerate(buttons) if b.hasFocus()), len(buttons) if backwards else -1)
            buttons[(current + (-1 if backwards else 1)) % len(buttons)].setFocus()

    return Tour
