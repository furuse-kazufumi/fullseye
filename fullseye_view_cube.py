# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The cube in a corner of a 3-D window: it shows from where one looks, and a click or a drag changes that.

Modelled on the navigation cube of FreeCAD.  Everything about the direction is in
one place: the cube turns with the view and its 26 faces (6 sides, 12 edges, 8 corners) are the views.  Four arrows and the
way home appear while the mouse is over it, and two curved arrows that turn the picture in its own plane.  The axes x, y, z of the data stay at the bottom left: they belong to the picture.
"""
import itertools
import math
from functools import lru_cache

import numpy as np
from fullseye_view_paint import _guard_paint

EDGE = 0.26                                              #: width of the slanted edges, half a side of the cube is 1
STEP = 45.0                                              #: degrees for one click on an arrow
#: outward direction of a side in the scene (x to the right, y away, z up in the front view) -> word of the view
SIDES = {(0, -1, 0): "front", (0, 1, 0): "back", (-1, 0, 0): "left", (1, 0, 0): "right", (0, 0, 1): "top", (0, 0, -1): "bottom"}


def view_of(d):
    """``(yaw, pitch)`` in degrees from which the face with the outward direction *d* is seen straight on."""
    x, y, z = d
    if not (x or y):
        return 0.0, math.copysign(90.0, z)
    return math.degrees(math.atan2(-x, -y)) % 360.0, math.degrees(math.asin(z / math.sqrt(x * x + y * y + z * z)))


def faces():
    """Outward direction -> corners (n, 3) in order, for all 26 faces of a cube whose edges and corners are cut off."""
    k = 1.0 - EDGE
    P = np.array([[s if i == j else t if j == (i + 1) % 3 else u for j in range(3)]
                  for i in range(3) for s in (-1.0, 1.0) for t in (-k, k) for u in (-k, k)])
    out = {}
    for d in itertools.product((-1, 0, 1), repeat=3):
        if any(d):
            along = P @ np.array(d, float)
            Q = P[along > along.max() - 1e-9]
            n = np.array(d, float) / np.linalg.norm(d)
            a = np.cross(n, (0, 0, 1) if abs(n[2]) < 0.9 else (1, 0, 0))
            a, m = a / np.linalg.norm(a), Q.mean(0)
            out[d] = Q[np.argsort(np.arctan2((Q - m) @ np.cross(n, a), (Q - m) @ a))]
    return out


@lru_cache(maxsize=1)
def _faces_for_paint():
    """描画で共用する面。 / Face geometry shared by the painters."""
    return faces()


def next_step(angle, sign):
    """The next multiple of STEP in that direction, so that the arrows lead to round numbers."""
    return (math.floor(angle / STEP + 1e-6) + 1) * STEP if sign > 0 else (math.ceil(angle / STEP - 1e-6) - 1) * STEP


def cube_class(QtWidgets, QtGui, QtCore, camera, colour, word, tip):
    """The widget. *camera(yaw, pitch)*: rows right, down, away; *colour(name)*: of the theme; *word(view)*: on a side;
    *tip(what)*: for the tool tip, *what* is a list of sides or the name of an arrow."""
    Qt = QtCore.Qt
    FACES = _faces_for_paint()

    class Sign(QtWidgets.QWidget):
        """What is left of a hidden cube: three edges of it that turn with the view."""

        def __init__(self, parent, cube):
            super().__init__(parent)
            self.cube = cube
            self.setFixedSize(26, 26)

        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:
                R = self.cube._camera()
                p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                corner = np.array([-1.0, -1.0, -1.0])
                ends = np.array([corner, *(corner + 2.0 * np.eye(3))]) @ R[:2].T * 6.5 + 13.0
                for ink, width in ((colour("bg0"), 4.0), (colour("muted"), 1.6)):
                    p.setPen(QtGui.QPen(QtGui.QColor(ink), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawLines([QtCore.QLineF(*ends[0], *end) for end in ends[1:]])

    class Cube(QtWidgets.QWidget):
        look = QtCore.Signal(float, float)                                 # from there
        turn = QtCore.Signal(float, float)                                 # by so many degrees (the mouse is still down)
        home = QtCore.Signal()
        rolled = QtCore.Signal(float)                                      # the picture in its own plane, clockwise, by so many degrees
        keep = QtCore.Signal()                                             # the small sheet with a corner: hide the cube, or show it always

        def __init__(self, parent):
            super().__init__(parent)
            self.setMouseTracking(True)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)                    # keys go on belonging to the window or the terminal
            self.yaw, self.pitch, self.roll = 0.0, 0.0, 0.0
            self.over = self._press = self._last = None
            self.corner, self.hides = "top_right", False                   # what the small sheet shows
            self.sign = Sign(parent, self)
            self.fit_into(1000, 1000)

        def fit_into(self, width, height):
            """Smaller in a small window: 76 to 116 pixels."""
            n = round(min(116, max(76, 0.27 * min(width, height))))
            self.setFixedSize(n, n)

        def _camera(self):
            return camera(self.yaw, -self.pitch, self.roll)

        def show_view(self, yaw, pitch, roll=0.0):
            self.yaw, self.pitch, self.roll = yaw, pitch, roll
            self.update()
            self.sign.update()

        def unit(self):
            """Pixels for half a side of the cube."""
            return self.width() * 0.255

        def _flat(self, P):
            R, c = self._camera(), self.width() / 2
            return np.asarray(P, float) @ R[:2].T * self.unit() + c

        def _seen(self):
            away = self._camera()[2]
            return [d for d in FACES if float(np.dot(d, away)) / math.sqrt(sum(v * v for v in d)) < -0.02]

        def _polygon(self, P):
            return QtGui.QPolygonF([QtCore.QPointF(*p) for p in self._flat(P)])

        def _arrows(self):
            """The four arrows and the way home: name -> polygon."""
            w, k = self.width(), self.width() / 116
            m, a, b = w / 2, 8.0 * k, 13.0 * k
            shapes = {"arrow_right": ((w - 2, m), (w - b, m - a), (w - b, m + a)), "arrow_left": ((2, m), (b, m - a), (b, m + a)),
                      "arrow_up": ((m, 2), (m - a, b), (m + a, b)), "arrow_down": ((m, w - 2), (m - a, w - b), (m + a, w - b)),
                      "home": tuple((x * k, y * k) for x, y in ((2, 12), (12, 2), (22, 12), (18.5, 12), (18.5, 21), (5.5, 21), (5.5, 12)))}
            for name, side in (("roll_right", 1), ("roll_left", -1)):          # an arc around the cube with a head, at the lower corners
                def on(angle, r):
                    a = math.radians(angle)
                    return m + side * r * math.cos(a), m + r * math.sin(a)
                r = m - 5.5 * k
                shapes[name] = (*(on(a, r + 1.7 * k) for a in range(24, 57, 4)), on(56, r + 5.2 * k), on(71, r), on(56, r - 5.2 * k),
                                *(on(a, r - 1.7 * k) for a in range(56, 23, -4)))
            shapes["keep"] = tuple((x * k, y * k) for x, y in ((96, 5), (112, 5), (112, 19), (96, 19)))
            return {name: QtGui.QPolygonF([QtCore.QPointF(*p) for p in v]) for name, v in shapes.items()}

        def at(self, position):
            """What is under the mouse: the direction of a face, the name of an arrow, or None."""
            for name, shape in self._arrows().items():
                if shape.boundingRect().adjusted(-3, -3, 3, 3).contains(position):
                    return name
            for d in self._seen():
                if self._polygon(FACES[d]).containsPoint(position, Qt.FillRule.OddEvenFill):
                    return d
            return None

        def tip(self, what):
            """The words of the tool tip: the side, or the two or three sides that an edge or a corner joins."""
            if what == "keep":
                return tip("show" if self.hides else "hide")
            if what is None or isinstance(what, str):
                return tip(what) if what else ""
            names = [SIDES[tuple(v if i == j else 0 for j in range(3))] for i, v in enumerate(what) if v]
            return tip(sorted(names, key=("front", "back", "left", "right", "top", "bottom").index))

        # -- drawing -------------------------------------------------------------------- #
        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:
                p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                busy = self.over is not None or self.underMouse()
                p.setOpacity(1.0 if busy else 0.88)
                R = self._camera()
                ink, accent, ground = QtGui.QColor(colour("text")), QtGui.QColor(colour("accent_hi")), QtGui.QColor(colour("bg0"))
                for d in self._seen():
                    shape, n = self._polygon(FACES[d]), np.array(d, float) / math.sqrt(sum(v * v for v in d))
                    light = 0.62 + 0.30 * max(0.0, -float(R[2] @ n)) + 0.14 * max(0.0, float(n[2]))
                    base = QtGui.QColor(*(min(255, round(v * light)) for v in (96, 108, 124)))
                    p.setBrush(accent if d == self.over else base)
                    p.setPen(QtGui.QPen(QtGui.QColor(20, 24, 29), 1.1))
                    p.drawPolygon(shape)
                for d, name in SIDES.items():
                    if d in self._seen() and -float(R[2] @ np.array(d, float)) > 0.17:
                        self._draw_word(p, d, word(name), QtGui.QColor(16, 20, 25) if d == self.over else ink)
                if busy:
                    for name, shape in self._arrows().items():
                        p.setPen(QtGui.QPen(ground, 1.0))
                        p.setBrush(accent if name == self.over else QtGui.QColor(168, 178, 190))
                        p.drawPolygon(shape)
                        if name == "keep":                                     # a sheet with the cube in its corner; an empty one: it hides
                            box = shape.boundingRect().adjusted(2, 2, -2, -2)
                            p.setPen(QtGui.QPen(ground, 1.4))
                            p.setBrush(Qt.BrushStyle.NoBrush if self.hides else ground)
                            size = QtCore.QSizeF(box.width() * 0.5, box.height() * 0.6)
                            down, side = self.corner.split("_")
                            p.drawRect(QtCore.QRectF(QtCore.QPointF(box.left() if side == "left" else box.right() - size.width(),
                                                                    box.top() if down == "top" else box.bottom() - size.height()), size))

        def _draw_word(self, p, d, text, ink):
            """The name lies on its side of the cube, turned with it; all six have the same size."""
            S = camera(*(lambda v: (v[0], -v[1]))(view_of(d)))             # right and down on this side
            font = QtGui.QFont(self.font())
            font.setPixelSize(100)
            font.setBold(True)
            metrics = QtGui.QFontMetricsF(font)
            widest = max(metrics.horizontalAdvance(word(n)) for n in SIDES.values())
            size = min(1.86 * (1.0 - EDGE) / widest, 0.0082)
            path = QtGui.QPainterPath()
            path.addText(0, 0, font, text)
            middle, box = self._flat(np.array(d, float)[None])[0], path.boundingRect()
            M = self._camera()[:2] * self.unit() * size
            right, down = M @ S[0], M @ S[1]
            p.save()
            try:
                p.setTransform(QtGui.QTransform(right[0], right[1], down[0], down[1], middle[0], middle[1]), True)
                p.translate(-box.center())
                p.fillPath(path, ink)
            finally:
                p.restore()

        # -- mouse ---------------------------------------------------------------------- #
        def mousePressEvent(self, e):
            if e.button() == Qt.MouseButton.LeftButton:
                self._press = self._last = e.position()
                e.accept()

        def mouseMoveEvent(self, e):
            if self._press is None:
                over = self.at(e.position())
                if over != self.over:
                    self.over = over
                    self.setToolTip(self.tip(over))
                    self.setCursor(Qt.CursorShape.ArrowCursor if over is None else Qt.CursorShape.PointingHandCursor)
                    self.update()
                return
            if (e.position() - self._press).manhattanLength() > 4 or self._last is not self._press:
                step, self._last, self.over = e.position() - self._last, e.position(), None
                degrees = math.degrees(1.0 / self.unit()) / 1.2            # the cube follows the hand
                self.turn.emit(step.x() * degrees, step.y() * degrees)

        def mouseReleaseEvent(self, e):
            press, dragged, self._press = self._press, self._last is not self._press, None
            self._last = None
            if press is None or dragged:
                return
            what = self.at(e.position())
            if what == "home":
                self.home.emit()
            elif what == "keep":
                self.keep.emit()
            elif what in ("roll_left", "roll_right"):
                self.rolled.emit(STEP if what == "roll_right" else -STEP)
            elif isinstance(what, str):
                yaw, pitch = self.yaw, self.pitch
                turns = ("arrow_up", "arrow_right", "arrow_down", "arrow_left")      # the picture may be turned: the nearest quarter
                what = turns[(turns.index(what) - round(self.roll / 90.0)) % 4]
                if what in ("arrow_left", "arrow_right"):
                    yaw = next_step(yaw, 1 if what == "arrow_left" else -1) % 360.0
                else:
                    pitch = min(max(next_step(pitch, 1 if what == "arrow_up" else -1), -90.0), 90.0)
                self.look.emit(yaw, pitch)
            elif what is not None:
                self.look.emit(*view_of(what))

        def leaveEvent(self, _event):
            self.over = None
            self.update()

        def enterEvent(self, _event):
            self.update()

    return Cube
