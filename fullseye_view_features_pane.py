# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The feature window: the picture with numbered outlines and the table of its regions, each following the other.

Qt is handed in by the caller, as in ``fullseye_view_widget``; :func:`pane_class` returns the pane, whose methods are those of
``fullseye_view_service.PANE``. All that is chosen lives in ``FeatureModel``; this module only draws it and turns the mouse and the keys
into calls of its methods. Table and picture are painted here and not built from items: with 100,000 regions only what is visible costs time.
"""
from __future__ import annotations

import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import fullseye_view_tips as tips
import fullseye_view_choice
import fullseye_view_conditions as conditions
import fullseye_view_features_board
import fullseye_view_spoken as spoken
from fullseye_view_pattern import text_of as pattern_text
import studio_theme
from fullseye_view_overlays import Overlays
from fullseye_view_features_model import DRAWN, HELP, KIND, NUMBERS, SELECTED_COLOUR, SETS, UNKNOWN_COLOUR, FeatureModel
from fullseye_view_features_words import language, word
from fullseye_view_widget import _numbers, _with_text, _zoom, cross, eight_bit, icon, qimage, to_clipboard
from fullseye_view_paint import _band, _drag_in_view, _finer, _grab_picture, _guard_paint, _middle, _pixels_between, _seen_at

LOOK_LEAST = 24                                                  # a region smaller than this on the screen is enlarged when it is looked at
NUMBERS_MOST, NUMBERS_ALL, NUMBERS_SURE = 400, 2000, 20          # numbers drawn in one picture: automatic, all; selected ones that are always there
ASKED = ("pattern", "where", "limits", "columns", "order", "only", "select", "numbers", "regions")      # wishes of a call: they count once

NUMBER_WORDS = {"auto": "numbers auto", "on": "numbers on", "off": "numbers off"}      # the words for each state
DRAWN_WORDS = {"outline": "regions outline", "fill": "regions fill", "off": "regions off"}


def percent(scale):
    """12800 % and 53.12 %, never 1.28e+04 %."""
    return ("%.0f %%" if scale >= 10 else "%.4g %%") % (scale * 100)


def _next(states, now):
    return states[(states.index(now) + 1) % len(states)]


def _argb(rgb, alpha):
    """One premultiplied pixel of a QImage."""
    r, g, b = (round(v * alpha / 255) for v in rgb)
    return alpha << 24 | r << 16 | g << 8 | b


def _palette(passes=(86, 182, 232)):
    """What each pixel of the overlay means: state (0..3) + 4 selected + 8 outline + 16 beside an outline + 32 region too small for an outline."""
    table = np.zeros(128, np.uint32)
    pale, fails = (176, 176, 176), (240, 100, 106)          # light colours: they are read on any picture
    for small in (0, 32):
        table[small + 1] = _argb(passes, 150) if small else 0
        table[small + 2] = _argb((128, 128, 128), 165)
        table[small + 3] = _argb(fails, 170 if small else 45)
        for state in range(4):
            table[small + 4 + state] = _argb(SELECTED_COLOUR, 220) if small and state else table[small + state]
            table[small + 8 + state] = _argb((passes, passes, pale, fails)[state], 150 if state == 2 else 255)
            table[small + 12 + state] = _argb(SELECTED_COLOUR, 255)
            table[small + 16 + state] = table[small + 20 + state] = _argb((0, 0, 0), 170)
    table[64:] = table[:64]                                      # + 64: neither good nor bad, because nothing is known of it
    for small in (0, 32):
        table[64 + small + 8:64 + small + 12] = _argb(UNKNOWN_COLOUR, 255)
        table[64 + small + 2] = _argb(UNKNOWN_COLOUR, 150 if small else 60)
    return table


def _halved(old):
    """Means of 2 x 2 pixels in 8 bit: at most one grey level off, and much quicker than with wider numbers. A last row or column without a
    partner is its own: the copy has half as many, rounded up, and its last ones reach beyond the picture."""
    if old.shape[0] % 2 or old.shape[1] % 2:
        old = np.pad(old, ((0, old.shape[0] % 2), (0, old.shape[1] % 2)) + ((0, 0),) * (old.ndim - 2), "edge")
    rows = (old[::2] >> 1) + (old[1::2] >> 1) + (old[::2] & old[1::2] & 1)
    return np.ascontiguousarray((rows[:, ::2] >> 1) + (rows[:, 1::2] >> 1) + (rows[:, ::2] & rows[:, 1::2] & 1))


def pane_class(QtWidgets, QtGui, QtCore):
    """The class of the pane for features (built once per process)."""
    Qt = QtCore.Qt
    Align, Key, Mod, Mouse = Qt.AlignmentFlag, Qt.Key, Qt.KeyboardModifier, Qt.MouseButton
    Smooth, Antialias = QtGui.QPainter.RenderHint.SmoothPixmapTransform, QtGui.QPainter.RenderHint.Antialiasing
    LEFT, RIGHT = int(Align.AlignLeft | Align.AlignVCenter), int(Align.AlignRight | Align.AlignVCenter)
    palettes = {}

    def colours_of(mark, stacked=False):
        """The table of colours for outlines of this colour."""
        if (mark, stacked) not in palettes:
            table = _palette(mark)
            if stacked:                                          # regions that overlap have a thin colour inside: where two lie it is stronger
                table[1], table[4:8] = _argb(mark, 40), _argb(SELECTED_COLOUR, 60)
            palettes[mark, stacked] = table
        return palettes[mark, stacked]

    magenta = QtGui.QColor(*SELECTED_COLOUR)
    shared = {}                                                  # the model shown last: the thumbnail needs not decode it again

    def colour(role, alpha=255):
        made = QtGui.QColor(studio_theme.colour(role))
        made.setAlpha(alpha)
        return made

    board_parts = fullseye_view_features_board.parts(QtWidgets, QtGui, QtCore, colour)

    def alive(thing):
        import shiboken6
        return shiboken6.isValid(thing)

    class Mark(QtWidgets.QGraphicsItem):
        """The selected regions on the picture of another window: a thin colour inside and the whole outline."""

        overlay = "selection"                                    # as the picture window calls it, which can hide it

        def there(self):
            model = self.link.pane.model
            return model is not None and self.link.fits() and bool(model.selected.any())

        def __init__(self, link):
            super().__init__()
            self.link, self.made, self.parts = link, None, []
            self.setZValue(50)

        def boundingRect(self):
            height, width = self.link.pane.model.shape if self.link.pane.model is not None else (1, 1)
            return QtCore.QRectF(0, 0, width, height)

        def paint(self, painter, option, widget=None):
            model = self.link.pane.model
            if not self.there() or self.overlay in self.link.other.hidden:
                return
            if self.made != (id(model), model.revision):
                self.made, self.parts = (id(model), model.revision), [outline(model, row) for row in np.flatnonzero(model.selected)[:200].tolist()]
            pen = QtGui.QPen(magenta, 2.5)
            pen.setCosmetic(True)
            painter.setPen(pen)
            for (x, y), lines, pixels in self.parts:
                image = QtGui.QImage(pixels.data, pixels.shape[1], pixels.shape[0], pixels.strides[0], QtGui.QImage.Format.Format_ARGB32_Premultiplied)
                painter.drawImage(QtCore.QPointF(x, y), image)
                painter.drawLines(lines)

    def outline(model, row):
        """``(place, lines, colours)`` of one region in pixels of the picture; a region below others counts whole."""
        x, y, wide, high = model.box(row)
        part = slice(y, y + high), slice(x, x + wide)
        mask = np.zeros((high + 2, wide + 2), bool)
        for layer in [model.index] if model.layers is None else model.layers:
            mask[1:-1, 1:-1] |= layer[part] == row + 1
        lines = []
        for edge, flat in ((mask[1:] != mask[:-1], True), (mask[:, 1:] != mask[:, :-1], False)):
            steps = np.diff(np.pad(edge if flat else edge.T, ((0, 0), (1, 1))).astype(np.int8), axis=1)      # neighbouring pieces become one line
            for (at, a), b in zip(np.argwhere(steps == 1).tolist(), np.argwhere(steps == -1)[:, 1].tolist()):
                a, b = a - 1, b - 1
                lines.append(QtCore.QLineF(x + a, y + at, x + b, y + at) if flat else QtCore.QLineF(x + at, y + a, x + at, y + b))
        return (x, y), lines, np.where(mask[1:-1, 1:-1], np.uint32(_argb(SELECTED_COLOUR, 60)), np.uint32(0)).astype(np.uint32)

    class Link(QtCore.QObject):
        """Between the table and the pane of a picture window: a click there selects here, what is selected here is outlined there.
        It rests while the other window shows a picture of another size. Nothing in the picture pane changes."""

        def __init__(self, pane, picture_pane):
            super().__init__(pane)
            self.pane, self.canvas, self.press = pane, picture_pane.canvas, None
            self.mark = Mark(self)
            self.canvas.scene().addItem(self.mark)
            self.canvas.viewport().installEventFilter(self)
            self.canvas.installEventFilter(self)                 # the keys
            self.band, self.other = None, picture_pane
            picture_pane.select_actions = lambda: pane.select_actions() if self.fits() else []      # the same tools as over the table, with one state
            for action in pane.select_actions():
                picture_pane.addAction(action)                   # and the same keys

        def fits(self):
            """Is the picture there as large as the one the regions belong to?"""
            picture, model = self.canvas.picture, self.pane.model
            return picture is not None and model is not None and (picture.height, picture.width) == tuple(model.shape)

        def unlink(self):
            self.drop_band()
            if alive(self.other):
                vars(self.other).pop("select_actions", None)
                for action in self.pane.select_actions():
                    self.other.removeAction(action)
            if alive(self.canvas):
                self.canvas.viewport().removeEventFilter(self)
                self.canvas.removeEventFilter(self)
                if self.mark.scene() is not None:
                    self.mark.scene().removeItem(self.mark)
                self.canvas.viewport().update()

        def update(self):
            if alive(self.canvas):
                self.mark.prepareGeometryChange()
                self.canvas.viewport().update()

        def drop_band(self):
            """The rectangle is given up."""
            if self.band is not None and alive(self.band):
                self.band.hide()
                self.band.deleteLater()
            self.band = None

        def _tool(self, kind, event):
            """What dragging does while a tool for regions is on. True: the picture window does not get the event."""
            kinds = QtCore.QEvent.Type
            if kind == kinds.KeyPress and event.key() == Key.Key_Escape:
                if self.band is not None:
                    self.drop_band()
                    self.press = None
                else:
                    self.pane.use_tool("move")
                return True
            if kind == kinds.MouseButtonPress and event.button() == Mouse.LeftButton:
                self.press = event.position()
                return True
            if kind == kinds.MouseMove and event.buttons() & Mouse.LeftButton:
                here = event.position()
                if self.press is not None and self.pane.canvas.tool == "frame" and (here - self.press).manhattanLength() > 4:
                    if self.band is None:
                        self.band = QtWidgets.QRubberBand(QtWidgets.QRubberBand.Shape.Rectangle, self.canvas.viewport())
                        self.band.show()
                    self.band.setGeometry(*_band(self.press, here))
                return True
            if kind == kinds.MouseButtonRelease and event.button() == Mouse.LeftButton and self.band is not None:
                left, top, right, bottom = _drag_in_view(self.canvas, self.press, event.position())
                self.drop_band()
                self.press = None
                self.pane.canvas.framed.emit((left, top, right - left, bottom - top),
                                             "add" if event.modifiers() & Mod.ControlModifier else "set")
                return True
            return False

        def eventFilter(self, thing, event):
            kind, kinds = event.type(), QtCore.QEvent.Type
            if self.pane.canvas.tool != "move" and self.fits() and (thing is not self.canvas or kind == kinds.KeyPress) and self._tool(kind, event):
                return True
            if thing is self.canvas:
                return False
            if kind == kinds.MouseButtonPress and event.button() == Mouse.LeftButton:
                self.press = event.position()
            elif kind == kinds.MouseButtonRelease and event.button() == Mouse.LeftButton and self.press is not None:
                here, start, self.press = event.position(), self.press, None
                if self.fits() and (here - start).manhattanLength() <= 4 and not event.modifiers() & (Mod.ShiftModifier | Mod.AltModifier):
                    x, y = _seen_at(self.canvas, here)
                    self.pane._picture_clicked(math.floor(x), math.floor(y), "toggle" if event.modifiers() & Mod.ControlModifier else "set",
                                               max(1e-9, self.canvas.transform().m11()))
            return False                                         # the picture window does with the click what it always does

    class Canvas(QtWidgets.QWidget):
        """The picture. Wheel: zoom at the mouse; drag: move; click: select a region; Shift + drag: all in a rectangle; double click: whole picture."""

        painted = QtCore.Signal()
        view_changed = QtCore.Signal()
        clicked = QtCore.Signal(int, int, str)                   # pixel, how: set or toggle; -1, -1 outside of the picture
        sketched = QtCore.Signal(str, object)                    # kind and numbers of a drawn area; empty when it is given up
        framed = QtCore.Signal(object, str)
        escaped = QtCore.Signal()                                # Esc: back to the tool that moves the picture
        tool = "move"                                            # move, pick or frame: what dragging does

        def __init__(self, parent=None):
            super().__init__(parent)
            self.model, self.mode, self.scale, self.middle = None, "fit", 1.0, (0.0, 0.0)
            self._hover = -1                                     # the row under the mouse
            self.dense, self._cells = False, None                # regions smaller than a point of the screen are drawn as a density
            self.cursor = self.meant = None                      # (x, y) under the mouse; of the right click whose menu is open
            self._press = self._from = self._band = None
            self.sketch, self._line = None, []                   # "rect", "circle" or "free" while the reference area is drawn; its points
            self._levels, self._cross = [], (0, None)
            self._rough = False                                  # while the picture moves on a dense screen, half of its pixels are enough
            self._still = QtCore.QTimer(self, singleShot=True, interval=120)
            self._still.timeout.connect(self._sharpen)
            self._forget()
            self.setMouseTracking(True)
            self.setMinimumSize(100, 60)
            self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

        def viewport(self):
            """The service photographs the drawing area of a pane under this name."""
            return self

        def _forget(self):
            """What was drawn for another place of the picture."""
            self._ground = self._sample = self._over = self._texts = None

        # -- content -------------------------------------------------------------------- #
        def set_model(self, model, keep):
            same = self.model is not None and self.model.shape == model.shape
            self.model, self.cursor, self._levels = model, None, [model.grey8()]
            self._forget()
            if not (same and keep) or self.mode == "fit":
                self.fit()
            self.update()

        def level(self, scale):
            """A copy with about one pixel for each pixel of the screen: fine structures do not flicker."""
            step = 0
            while scale < 0.5 and min(self._levels[step].shape[:2]) > 3:
                scale, step = scale * 2, step + 1
                if step == len(self._levels):
                    self._levels.append(_halved(self._levels[-1]))
            return self._levels[step], step

        # -- place ------------------------------------------------------------------------ #
        def pixel_scale(self):
            return self.scale * self.devicePixelRatioF()

        def fit(self):
            if self.model is None:
                return
            height, width = self.model.shape
            self.scale = max(1e-4, min((self.width() - 8) / width, (self.height() - 8) / height, 64.0))
            self.middle, self.mode = (width / 2, height / 2), "fit"
            self._moved()

        def set_scale(self, scale, mode="free", at=None):
            """*scale* in logical pixels per pixel of the picture; the point *at* of the widget stays where it is."""
            height, width = self.model.shape
            scale = min(256.0, max(min(0.02, 32.0 / max(width, height)), scale))
            if at is not None:
                x, y = self.to_picture(at)
                self.middle = x - (at.x() - self.width() / 2) / scale, y - (at.y() - self.height() / 2) / scale
            self.scale, self.mode = scale, mode
            self._moved()

        def zoom(self, factor, at=None):
            self.set_scale(self.scale * factor, at=at)

        def reset_zoom(self):
            self.set_scale(1 / self.devicePixelRatioF(), "1:1")

        def show_area(self, x, y, width, height):
            self.middle = x + width / 2, y + height / 2
            self.set_scale(min(self.width() / width, self.height() / height))

        def center(self, x, y):
            self.middle = x, y
            if self.mode == "fit":
                self.mode = "free"
            self._moved()

        def look(self, row):
            """Bring a region into the middle. When the whole picture is visible and the region large enough, it is only marked."""
            x, y, width, height = self.model.box(row)
            if max(width, height) * self.scale < LOOK_LEAST:
                self.middle = x + width / 2, y + height / 2
                self.set_scale(min(min(self.width(), self.height()) / 5 / max(width, height), 24.0))
            elif self.mode != "fit":
                if max(width * self.scale / self.width(), height * self.scale / self.height()) > 1:
                    self.scale = min(self.width() / width, self.height() / height) * 0.8
                self.center(x + width / 2, y + height / 2)

        def _moved(self):
            """The picture stays in sight: there is no empty border at a side where it is larger than the window."""
            height, width = self.model.shape
            half = self.width() / 2 / self.scale, self.height() / 2 / self.scale
            self.middle = tuple(size / 2 if 2 * h >= size else min(size - h, max(h, m)) for m, size, h in zip(self.middle, (width, height), half))
            self._forget()
            self._rough = self.devicePixelRatioF() >= 1.5 and self.width() * self.height() > 500_000
            if self._rough:
                self._still.start()
            self.update()
            self.view_changed.emit()

        def _sharpen(self):
            self._rough, self._ground = False, None
            self.update()

        def to_picture(self, point):
            return self.middle[0] + (point.x() - self.width() / 2) / self.scale, self.middle[1] + (point.y() - self.height() / 2) / self.scale

        def seen(self, position, short=1e-6):
            """The point of the picture that is seen under the mouse; *short* 0: to measure with, not to name a pixel."""
            return self.to_picture(QtCore.QPointF(*_middle(self, position, laid=True, short=short)))

        def taken(self, one, other):
            """The pixels of a drag, as x, y, width, height."""
            left, top, right, bottom = _pixels_between(lambda x, y: self.to_picture(QtCore.QPointF(x, y)), _middle(self, one, laid=True),
                                                       _middle(self, other, laid=True), 1 / self.devicePixelRatioF())
            return left, top, right - left, bottom - top

        def to_widget(self, x, y):
            return (x - self.middle[0]) * self.scale + self.width() / 2, (y - self.middle[1]) * self.scale + self.height() / 2

        def visible(self):
            height, width = self.model.shape
            x0, y0 = self.to_picture(QtCore.QPointF(0, 0))
            x1, y1 = self.to_picture(QtCore.QPointF(self.width(), self.height()))
            x0, y0 = max(0.0, x0), max(0.0, y0)
            return x0, y0, min(width, x1) - x0, min(height, y1) - y0

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if self.model is not None:
                self.fit() if self.mode == "fit" else self._moved()

        # -- drawing ------------------------------------------------------------------------ #
        def _regions(self):
            """The regions under each logical pixel of the widget, and what is an outline there. Made again only when the picture moves."""
            if self._sample is None:
                height, width = self.model.shape
                (left, top), (right, bottom) = self.to_widget(0, 0), self.to_widget(width, height)
                x0, y0 = max(0, math.floor(left)), max(0, math.floor(top))
                x1, y1 = min(self.width(), math.ceil(right)), min(self.height(), math.ceil(bottom))
                if x1 <= x0 or y1 <= y0:
                    return None
                cols = np.clip(np.floor((np.arange(x0, x1) + 0.5 - left) / self.scale).astype(np.int64), 0, width - 1)
                rows = np.clip(np.floor((np.arange(y0, y1) + 0.5 - top) / self.scale).astype(np.int64), 0, height - 1)
                model = self.model
                tiny = bool(model.count and model.usual_side() * self.scale < 5)
                self.dense, self._cover = tiny, None
                if tiny and self.scale < 1:                      # several pixels under one point of the screen: none may be lost
                    self._cells = (np.clip(np.floor((np.arange(x0, x1) - left) / self.scale).astype(np.int64), 0, width - 1),
                                   np.clip(np.floor((np.arange(y0, y1) - top) / self.scale).astype(np.int64), 0, height - 1))
                else:
                    self._cells = None
                layers = [model.index] if model.layers is None else model.layers
                ends = [np.floor((np.array([first - 1, last]) + 0.5 - start) / self.scale).astype(np.int64)      # what lies just outside of the window
                        for first, last, start in ((y0, y1, top), (x0, x1, left))]
                self._sample = x0, y0, [self._outlined(layer, rows, cols, ends, tiny) for layer in layers]
            return self._sample

        @staticmethod
        def _outlined(layer, rows, cols, ends, tiny):
            """The regions at *rows* and *cols* and what is an outline there. *ends*: the rows and the columns beside them, outside of the window:
            a region that goes on there has no outline at the edge of the window. Outside of the picture there is no region."""
            seen = layer[rows[:, None], cols]
            place = np.full(seen.shape, 32 if tiny else 0, np.uint8)
            if not tiny:
                wide = np.zeros((seen.shape[0] + 2, seen.shape[1] + 2), seen.dtype)
                wide[1:-1, 1:-1] = seen
                for at, row, col in zip((0, -1), *ends):
                    if 0 <= row < layer.shape[0]:
                        wide[at, 1:-1] = layer[row, cols]
                    if 0 <= col < layer.shape[1]:
                        wide[1:-1, at] = layer[rows, col]
                other = (wide[:-2, 1:-1] != seen) | (wide[2:, 1:-1] != seen) | (wide[1:-1, :-2] != seen) | (wide[1:-1, 2:] != seen)
                place[other] = np.where(seen[other] > 0, 8, 16)
            return seen, place

        def overlay(self):
            """The outlines with the state of the regions: pale, outside of the limits, selected."""
            model, sample = self.model, self._regions()
            if sample is None or not model.count:
                return None
            if self._over is None or self._over[0] != model.revision:
                x, y, layers = sample
                state = np.zeros(model.count + 1, np.uint8)
                state[1:] = model.states() + 4 * model.seen_selection()
                if self._cells is not None:
                    pixels = self._density(state)
                    image = QtGui.QImage(pixels.data, pixels.shape[1], pixels.shape[0], pixels.strides[0], QtGui.QImage.Format.Format_ARGB32_Premultiplied)
                    self._over = model.revision, x, y, image, pixels
                    return self._over
                if model.unknown.any():
                    state[1:] |= np.where(model.unknown, 64, 0).astype(np.uint8)
                if model.layers is not None:
                    image = self._stacked(layers, state)
                    self._over = model.revision, x, y, image, None
                    return self._over
                seen, place = layers[0]
                code = state[seen]
                code |= self._drawn(code, place)
                if model.seen_selection().any():                 # a selected region gets a thicker outline
                    edge = (code & 12) == 12
                    thick = self._thick(edge)
                    if model.usual_side() * self.scale < 24:     # a small region must stay visible inside its outline
                        thick &= edge | ((code & 4) == 0)
                    code[thick] = 13
                pixels = colours_of(model.mark)[code]
                image = QtGui.QImage(pixels.data, pixels.shape[1], pixels.shape[0], pixels.strides[0], QtGui.QImage.Format.Format_ARGB32_Premultiplied)
                self._over = model.revision, x, y, image, pixels             # the picture uses the memory of the array
            return self._over

        def _drawn(self, code, place):
            """The outline (or what else is wanted) as bits for the colours; regions that are not drawn lose their state here."""
            how = self.model.drawn
            if how == "outline":
                return place
            other = (code & 4) == 0
            if how == "off":
                code[other] = 0
                return np.where(other, 0, place).astype(np.uint8)
            return np.where(other, np.where(code > 0, 32, 0), place).astype(np.uint8)

        def _density(self, state):
            """The colours where regions are smaller than a point of the screen: the more of the point they cover, the stronger. Selected regions
            come first, then those that pass; not one single pixel is lost."""
            cols, rows = self._cells
            height, width = self.model.shape
            end_col, end_row = min(width, int(math.ceil(cols[-1] + 1 / self.scale))), min(height, int(math.ceil(rows[-1] + 1 / self.scale)))
            rank = np.array([0, 3, 1, 2, 0, 6, 4, 5], np.uint8)[state]      # the state in the order of what must be seen
            back = np.array([0, 2, 3, 1, 6, 7, 5], np.uint8)
            if self.model.drawn == "off":
                back[1:4] = 0
            across = cols - cols[0]
            ends = np.append(rows, end_row)
            fresh = self._cover is None                          # the cover is the same as long as the picture does not move

            def part(first):
                """Some lines of the screen."""
                last = min(first + 64, len(rows))
                down = rows[first:last] - rows[first]
                here = slice(rows[first], ends[last]), slice(cols[0], end_col)
                layers = [self.model.index] if self.model.layers is None else self.model.layers
                seen = rank[layers[0][here]]
                for layer in layers[1:]:
                    np.maximum(seen, rank[layer[here]], out=seen)
                top = np.maximum.reduceat(np.maximum.reduceat(seen, down, 0), across, 1)
                if not fresh:
                    return top, None
                cover = np.add.reduceat(np.add.reduceat((seen > 0).view(np.uint8), down, 0, dtype=np.uint16), across, 1, dtype=np.float32)
                cover /= np.outer(np.diff(np.append(down, seen.shape[0])).clip(1), np.diff(np.append(across, seen.shape[1])).clip(1))
                return top, np.where(cover > 0, 90 + 165 * np.minimum(cover, 1), 0).astype(np.uint8)
            with ThreadPoolExecutor(4) as pool:
                parts = list(pool.map(part, range(0, len(rows), 64)))
            most = np.concatenate([p[0] for p in parts])
            if fresh:
                self._cover = np.concatenate([p[1] for p in parts])
            strength = self._cover
            pixels = colours_of(self.model.mark)[back[most] | 32]
            parts = pixels.view(np.uint8).reshape(*pixels.shape, 4)
            np.copyto(parts, (parts.astype(np.uint16) * strength[..., None] // 255).astype(np.uint8))
            return pixels

        @staticmethod
        def _thick(chosen):
            thick = chosen.copy()
            thick[1:] |= chosen[:-1]
            thick[:-1] |= chosen[1:]
            thick[:, 1:] |= chosen[:, :-1]
            thick[:, :-1] |= chosen[:, 1:]
            return thick

        def _stacked(self, layers, state):
            """The overlay for regions that overlap: thin colours on top of each other, and last the selected ones with their whole outline."""
            shape = layers[0][0].shape
            image = QtGui.QImage(shape[1], shape[0], QtGui.QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            codes, chosen = [], []
            for seen, place in layers:
                code = state[seen]
                mine = (code & 4) > 0
                code |= self._drawn(code, place)
                codes.append(np.where(mine, 0, code))
                if mine.any():
                    top = np.where(mine, code, 0).astype(np.uint8)
                    top[self._thick((top & 12) == 12)] = 13
                    chosen.append(top)
            with QtGui.QPainter(image) as brush:
                for code in codes + chosen:
                    pixels = colours_of(self.model.mark, True)[code]
                    brush.drawImage(0, 0, QtGui.QImage(pixels.data, shape[1], shape[0], pixels.strides[0], image.format()))
            return image

        def numbers(self):
            """``[(row, x, y, text, width, line)]``: the numbers to draw, the ones that must be seen last. *line*: from the number to its region, when it
            stands beside it. ``self.left_out`` = (drawn, regions whose middle is in view)."""
            model, sample = self.model, self._regions()
            stamp = model.show_numbers, model.revision if model is not None else 0
            if self._texts is None or self._texts[0] != stamp:
                self._texts = stamp, ([] if sample is None or not model.count else self._place_numbers(sample))
            return self._texts[1]

        def _place_numbers(self, sample):
            model, how, selected = self.model, self.model.show_numbers, self.model.seen_selection()
            x0, y0, wide, high = self.visible()
            xs, ys = model.pixels("x"), model.pixels("y")
            here = (xs >= x0 - 0.5) & (xs <= x0 + wide - 0.5) & (ys >= y0 - 0.5) & (ys <= y0 + high - 0.5)
            total = int(np.count_nonzero(here))
            chosen = np.flatnonzero(here & selected)
            few = len(chosen) <= NUMBERS_SURE                    # so many are always shown; of more only those with room, from all over the picture
            chosen = chosen[np.linspace(0, len(chosen) - 1, min(len(chosen), NUMBERS_MOST)).astype(np.int64)]
            others = np.zeros(0, np.int64)
            if how != "off":
                most = NUMBERS_ALL if how == "on" else NUMBERS_MOST
                others = np.flatnonzero(here & ~selected)
                size = model.pixels("box_w")[others] * model.pixels("box_h")[others]
                if len(others) > most:                           # the largest ones, without looking at all pairs; equal ones from all over the picture
                    limit = np.partition(size, -most)[-most]
                    large, equal = others[size > limit], others[size == limit]
                    others = np.concatenate([large, equal[np.linspace(0, len(equal) - 1, most - len(large)).astype(np.int64)]])
                    size = model.pixels("box_w")[others] * model.pixels("box_h")[others]
                others = others[np.argsort(-size, kind="stable")]
            taken = np.zeros((self.height() // 4 + 2, self.width() // 4 + 2), bool)
            full = None
            if len(chosen) + len(others):                        # where regions are, in squares of 4 x 4 points: a number beside must not cover one
                full = np.zeros((taken.shape[0] * 4, taken.shape[1] * 4), bool)
                for seen, _ in sample[2]:
                    full[sample[1]:sample[1] + seen.shape[0], sample[0]:sample[0] + seen.shape[1]] |= seen > 0
                full = full.reshape(taken.shape[0], 4, taken.shape[1], 4).any((1, 3))
            beside = len(others) <= 300                          # many small regions: a forest of lines tells nothing
            all_ = how == "on" and total <= NUMBERS_ALL          # more numbers than that would only be a carpet
            first = [t for t in (self._tag(row, taken, full, few or all_, len(chosen) <= 300) for row in chosen.tolist()) if t]
            found = [t for t in (self._tag(row, taken, full, all_, beside or all_) for row in others.tolist()) if t]
            self.left_out = len(first) + len(found), total
            return found + first

        def _tag(self, row, taken, full, must, beside=True):
            """The place of one number: in its region, else beside it with a line, else (when it *must* be seen) on it."""
            model, metrics = self.model, self.fontMetrics()
            text, high = str(model.numbers[row]) + "?" * int(not model.in_known[row] and model.samples.get(int(model.numbers[row])) is not False), metrics.ascent() + 1
            wide = metrics.horizontalAdvance(text) + 4
            x, y = self.to_widget(model.pixels("x")[row] + 0.5, model.pixels("y")[row] + 0.5)
            left, top, box_w, box_h = model.box(row)
            left, top = self.to_widget(left, top)
            box_w, box_h = box_w * self.scale, box_h * self.scale

            def room(x, y, apart):
                if not (wide / 2 <= x <= self.width() - wide / 2 and high / 2 <= y <= self.height() - high / 2):
                    return None
                area = (slice(int(y - high / 2) // 4, int(y + high / 2) // 4 + 1), slice(int(x - wide / 2) // 4, int(x + wide / 2) // 4 + 1))
                return None if taken[area].any() or apart and full[area].any() else area
            if box_w >= wide + 6 and box_h >= high + 6 and (not beside or model.pixels("area")[row] * self.scale ** 2 >= 3 * wide * high):          # a rim of the region stays visible around it
                a = min(max(x, wide / 2), max(wide / 2, self.width() - wide / 2))      # at the edge of the window it moves inwards
                b = min(max(y, high / 2), max(high / 2, self.height() - high / 2))
                area = room(a, b, False)
                if area is not None:
                    taken[area] = True
                    return row, a, b, text, wide, None
            elif beside:
                gap, right, bottom, middle, centre = 7, left + box_w, top + box_h, top + box_h / 2, left + box_w / 2
                for a, b, line in ((right + gap + wide / 2, middle, (right + 1, middle, right + gap, middle)),
                                   (left - gap - wide / 2, middle, (left - 1, middle, left - gap, middle)),
                                   (centre, top - gap - high / 2, (centre, top - 1, centre, top - gap)),
                                   (centre, bottom + gap + high / 2, (centre, bottom + 1, centre, bottom + gap)),
                                   (right + gap + wide / 2, top - gap - high / 2, (right, top, right + gap, top - gap)),
                                   (left - gap - wide / 2, bottom + gap + high / 2, (left, bottom, left - gap, bottom + gap))):
                    area = room(a, b, True)
                    if area is not None:
                        taken[area] = True
                        return row, a, b, text, wide, line
            if not must:
                return None
            x, y = min(max(x, wide / 2), max(wide / 2, self.width() - wide / 2)), min(max(y, high / 2), max(high / 2, self.height() - high / 2))
            taken[int(y - high / 2) // 4:int(y + high / 2) // 4 + 1, int(x - wide / 2) // 4:int(x + wide / 2) // 4 + 1] = True
            return row, x, y, text, wide, None

        left_out = (0, 0)
        bare = False                                             # for a copy: without what follows the mouse

        def under(self):
            """The row under the mouse, or -1: its number is always shown."""
            hits = self.model.hits(*self.cursor) if self.model is not None and self.cursor is not None else ()
            return hits[0] if hits else -1

        def ground(self):
            """The picture as it lies on the screen: a new condition needs only a new overlay."""
            if self._ground is None:
                height, width = self.model.shape
                x0, y0, wide, high = self.visible()
                ratio, (left, top) = 1.0 if self._rough else self.devicePixelRatioF(), self.to_widget(0, 0)
                ground = QtGui.QImage(self.size() * ratio, QtGui.QImage.Format.Format_RGB32)
                ground.setDevicePixelRatio(ratio)
                ground.fill(colour("surround"))
                if wide > 0 and high > 0:
                    level, step = self.level(self.scale * ratio)
                    part = 2 ** step
                    size = part * self.scale
                    c0, r0 = min(int(x0 // part), level.shape[1] - 1), min(int(y0 // part), level.shape[0] - 1)
                    c1, r1 = min(level.shape[1], math.ceil((x0 + wide) / part) + 1), min(level.shape[0], math.ceil((y0 + high) / part) + 1)
                    image = qimage(QtGui, level[r0:r1, c0:c1])
                    with QtGui.QPainter(ground) as brush:
                        brush.setRenderHint(Smooth, self.scale * ratio < 1)
                        brush.setClipRect(QtCore.QRectF(left, top, width * self.scale, height * self.scale))
                        brush.drawImage(QtCore.QRectF(left + c0 * size, top + r0 * size, (c1 - c0) * size, (r1 - r0) * size), image)
                self._ground = ground
            return self._ground

        @_guard_paint
        def paintEvent(self, event):
            with QtGui.QPainter(self) as pen:
                if self.model is None:
                    pen.fillRect(self.rect(), colour("surround"))
                else:
                    pen.drawImage(0, 0, self.ground())
                    over = self.overlay()
                    if over is not None:
                        pen.drawImage(over[1], over[2], over[3])
                    self._draw_marks(pen)
            self.painted.emit()

        def _draw_marks(self, pen):
            model, selected = self.model, self.model.seen_selection()
            rows = np.flatnonzero(selected)
            if len(rows) <= 200:                                 # small regions need a ring to be found
                pen.setRenderHint(Antialias, True)
                pen.setPen(QtGui.QPen(magenta, 2))
                for row in rows.tolist():
                    x, y, width, height = model.box(row)
                    if max(width, height) * self.scale < 14:
                        pen.drawEllipse(QtCore.QPointF(*self.to_widget(x + width / 2, y + height / 2)), 9, 9)
                pen.setRenderHint(Antialias, False)
            high = self.fontMetrics().ascent() + 1
            tags, row = self.numbers(), -1 if self.bare or model.unmarked and model.show_numbers == "off" else self._hover
            if row >= 0 and all(t[0] != row for t in tags):
                nothing = np.zeros((self.height() // 4 + 2, self.width() // 4 + 2), bool)
                tags = [*tags, self._tag(row, nothing, nothing, True)]
            for row, x, y, text, wide, line in tags:
                if line is not None:
                    pen.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 150), 3))
                    pen.drawLine(QtCore.QLineF(*line))
                    pen.setPen(QtGui.QPen(magenta if selected[row] else QtGui.QColor(235, 235, 235), 1))
                    pen.drawLine(QtCore.QLineF(*line))
                box, passes, chosen = QtCore.QRectF(x - wide / 2, y - high / 2, wide, high), model.passing[row], selected[row]
                pen.fillRect(box, magenta if chosen else QtGui.QColor(0, 0, 0, 165 if passes else 90))
                pen.setPen(QtGui.QColor("black") if chosen else QtGui.QColor("white") if passes else QtGui.QColor(215, 215, 215))
                pen.drawText(box, int(Align.AlignCenter), text)
            if self._band is not None and not self.bare:
                pen.setPen(QtGui.QPen(magenta, 1, Qt.PenStyle.DashLine))
                pen.drawRect(QtCore.QRectF(self._press, self._band).normalized())
            if not self.bare:
                self._draw_pattern(pen)

        def _draw_pattern(self, pen):
            """The reference area: a dashed line in black and white, seen on every picture. While it is drawn, what is drawn so far."""
            path = QtGui.QPainterPath()
            if self._line:
                self._add_shape(path, *self._sketched())
            elif self.model.pattern is not None:
                for kind, v in self.model.pattern["shapes"]:
                    if kind != "regions":
                        self._add_shape(path, kind, v)
                    else:
                        for n in v:
                            x, y, wide, high = self.model.box(int(np.flatnonzero(self.model.numbers == n)[0]))
                            self._add_shape(path, "rect", (x - 2 / self.scale, y - 2 / self.scale, wide + 4 / self.scale, high + 4 / self.scale))
            if path.isEmpty():
                return
            pen.setRenderHint(Antialias, True)
            pen.setBrush(Qt.BrushStyle.NoBrush)
            pen.setPen(QtGui.QPen(QtGui.QColor("black"), 3))
            pen.drawPath(path)
            pen.setPen(QtGui.QPen(QtGui.QColor("white"), 1.6, Qt.PenStyle.DashLine))
            pen.drawPath(path)
            pen.setRenderHint(Antialias, False)

        def _add_shape(self, path, kind, v):
            if kind == "rect":
                path.addRect(QtCore.QRectF(QtCore.QPointF(*self.to_widget(v[0], v[1])), QtCore.QPointF(*self.to_widget(v[0] + v[2], v[1] + v[3]))))
            elif kind == "circle":                               # 0 is the middle of the first pixel, half a pixel from the edge of the picture
                path.addEllipse(QtCore.QPointF(*self.to_widget(v[0] + 0.5, v[1] + 0.5)), v[2] * self.scale, v[2] * self.scale)
            else:
                path.addPolygon(QtGui.QPolygonF([QtCore.QPointF(*self.to_widget(x + 0.5, y + 0.5)) for x, y in zip(v[::2], v[1::2])]))
                path.closeSubpath()

        def _sketched(self):
            """``(kind, numbers)`` of what the mouse has drawn, in pixels of the picture."""
            if self.sketch == "rect":
                return "rect", self.taken(self._line[0], self._line[-1])
            (x0, y0), (x1, y1) = (self.seen(p, 0) for p in (self._line[0], self._line[-1]))
            if self.sketch == "circle":                          # from the middle outwards
                return "circle", (x0 - 0.5, y0 - 0.5, math.hypot(x1 - x0, y1 - y0))
            return "polygon", tuple(c - 0.5 for p in self._line for c in self.seen(p, 0))

        # -- mouse and keys -------------------------------------------------------------------- #
        def point_at(self, position):
            """Remember the pixel of the picture under a position of the widget."""
            self.cursor = None
            position = None if position is None else QtCore.QPointF(_finer(position, self._down))
            if self.model is not None and position is not None and QtCore.QRectF(self.rect()).contains(position):
                x, y = map(math.floor, self.seen(position))
                if 0 <= x < self.model.shape[1] and 0 <= y < self.model.shape[0]:
                    self.cursor = (x, y)
            if self._from is not None:
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            elif self.cursor is not None:
                ratio = self.devicePixelRatioF()
                if self._cross[0] != ratio:
                    self._cross = ratio, cross(QtGui, QtCore, ratio)
                self.setCursor(self._cross[1])
            else:
                self.unsetCursor()

        _down = None                                             # where a button went down

        def mousePressEvent(self, event):
            self._down = event.position()
            if self.model is None or event.button() != Mouse.LeftButton:
                return
            if self.sketch:
                self._line = [event.position()]
                return
            self._press = event.position()
            if event.modifiers() & Mod.ShiftModifier or self.tool == "frame":
                self._band = self._press

        def mouseMoveEvent(self, event):
            if self.model is None:
                return
            here = event.position()
            if self._line:
                if self.sketch != "free":
                    self._line[1:] = [here]
                elif (here - self._line[-1]).manhattanLength() >= 3 and len(self._line) < 4000:
                    self._line.append(here)
                self.update()
                return
            if self._band is not None:
                self._band = here
                self.update()
            elif self._press is not None and event.buttons() & Mouse.LeftButton:
                if self._from is None and (here - self._press).manhattanLength() > 4:
                    self._from = self._press, self.middle
                if self._from is not None and self.mode != "fit" and self.tool == "move":
                    start, middle = self._from
                    self.middle = middle[0] - (here.x() - start.x()) / self.scale, middle[1] - (here.y() - start.y()) / self.scale
                    self.mode = "free"
                    self._moved()
            self.point_at(here)
            row = self.under()
            if row != self._hover:
                self._hover = row
                self.update()
            self.view_changed.emit()

        def mouseReleaseEvent(self, event):
            if self._line and event.button() == Mouse.LeftButton:
                box = QtGui.QPolygonF(self._line).boundingRect()
                drawn = self._sketched() if max(box.width(), box.height()) > 4 and len(self._line) > (2 if self.sketch == "free" else 1) else None
                self._line = []
                if drawn:                                        # a click alone draws nothing, and the tool stays
                    self.sketch = None
                    self.sketched.emit(*drawn)
                self.update()
                return
            here, press, band, dragged = event.position(), self._press, self._band, self._from is not None
            self._press = self._from = self._band = None
            if self.model is None or press is None or event.button() != Mouse.LeftButton:
                return
            more = bool(event.modifiers() & Mod.ControlModifier)
            self.point_at(here)
            if band is not None and (here - press).manhattanLength() > 4:
                self.framed.emit(self.taken(press, here), "add" if more else "set")
            elif not dragged:
                self.clicked.emit(*(self.cursor or (-1, -1)), "toggle" if more or event.modifiers() & Mod.ShiftModifier else "set")
            self.update()

        def mouseDoubleClickEvent(self, event):
            if self.model is not None and event.button() == Mouse.LeftButton:
                self.point_at(event.position())
                if self.cursor and len(self.model.hits(*self.cursor)) > 1:
                    self.mousePressEvent(event)                  # two quick clicks on regions that overlap: the second means the next one
                else:
                    self.fit()

        def leaveEvent(self, event):
            super().leaveEvent(event)
            self.cursor = None
            if self._hover >= 0:
                self._hover = -1
                self.update()
            self.view_changed.emit()

        def wheelEvent(self, event):
            step = event.angleDelta().y() or event.pixelDelta().y()
            if step and self.model is not None:
                self.zoom(1.25 ** max(-4.0, min(4.0, step / 120)), event.position())
            event.accept()

        def event(self, event):
            if (event.type() == QtCore.QEvent.Type.NativeGesture and self.model is not None
                    and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture):
                self.zoom(math.exp(event.value()), event.position())
                return True
            return super().event(event)

        def keyPressEvent(self, event):
            keys = {Key.Key_Plus: lambda: self.zoom(1.25), Key.Key_Equal: lambda: self.zoom(1.25), Key.Key_Minus: lambda: self.zoom(0.8),
                    Key.Key_0: self.fit, Key.Key_1: self.reset_zoom}
            if event.key() == Key.Key_Escape and self.sketch:
                self.sketch, self._line = None, []               # nothing is drawn, the area of before stays
                self.sketched.emit("", ())
                self.update()
            elif event.key() == Key.Key_Escape and self._band is not None:
                self._press = self._from = self._band = None     # the rectangle is given up, the selection stays
                self.update()
            elif event.key() == Key.Key_Escape and self.tool != "move":
                self.escaped.emit()
            elif self.model is not None and event.key() in keys:
                keys[event.key()]()
            else:
                super().keyPressEvent(event)

    class Table(QtWidgets.QAbstractScrollArea):
        """The table: head with name, unit and histogram, rows, foot with the statistics. Number and result stay when it is moved sideways."""

        clicked = QtCore.Signal(int, str)                        # row, how: set, toggle, span, span-add
        looked = QtCore.Signal(int)
        ranged = QtCore.Signal(str, object, object, bool)        # column, low, high, True for limits
        restored = QtCore.Signal(object)                         # a drag was given up: what ``model.held()`` said before it
        sorted_by = QtCore.Signal(str, bool)                     # column; True (Shift) = the second column
        key_used = QtCore.Signal(str)
        hovered = QtCore.Signal(str)
        opened = QtCore.Signal(str, int, int)                    # a click into a histogram: column, place in the viewport
        shut = QtCore.Signal(str)                                # it was the first click of two: not meant to open it

        def __init__(self, parent=None):
            super().__init__(parent)
            self.model, self.current, self.meant = None, "", ""   # current: the column that the keys mean; meant: that of the last right click
            self.meant_row = -1
            self.keys_shown = False                              # the names for conditions below the headings
            self._drag = self._hover = None
            self._hot = ("", "", False)                          # column, grip under the mouse, is it one of the limits
            self._end = -1                                       # the moving end of a selection made with Shift and the arrow keys
            self._widths, self._stretch = {}, 1.0
            self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.setMinimumSize(150, 90)
            self.viewport().setMouseTracking(True)
            self.viewport().setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
            self.horizontalScrollBar().valueChanged.connect(lambda _: self.viewport().update())
            self.verticalScrollBar().valueChanged.connect(lambda _: self.viewport().update())
            self.setAccessibleName(word("Columns"))

        # -- measures ------------------------------------------------------------------------- #
        def set_model(self, model):
            self.model, self._widths, self._drag, self._end = model, {}, None, -1
            self.refresh()

        def refresh(self):
            """The number of rows or columns may have changed."""
            if self.model is not None and self.current not in self.model.columns:
                self.current = self.model.columns[0]
            self._measure()
            self.viewport().update()

        def _measure(self):
            metrics = self.fontMetrics()
            self.line = metrics.height()
            self.row_height = studio_theme.row_height(self.line)
            self.small = self.viewport().height() < 15 * self.row_height
            self.bars = 16 if self.small else 30
            self.head = self.names_high + 2 * self.line + self.bars + 10
            self.foot = (2 if self.small else 4) * (self.line + 1) + 6
            self.words = not self.small and self.viewport().width() > 420      # the result as a word beside its sign
            if self.model is None:
                return
            texts = [str(self.model.numbers[-1]) if self.model.count else "0", word("number") + " ▲", *self._foot_names()]
            self.number_width = max(map(metrics.horizontalAdvance, texts)) + 14
            self.verdict_width = 0
            if self.model.limits:
                self.verdict_width = max(metrics.horizontalAdvance(word("verdict") + " ▲") + 12,
                                         *(metrics.horizontalAdvance(word(k)) + 30 if self.words else 24 for k in ("pass", "fail")))
            self.frozen = self.number_width + self.verdict_width
            page = max(1, self.viewport().width() - self.frozen)
            body = max(1, self.viewport().height() - self.head - self.foot)
            self._stretch, used = 1.0, 0                         # the columns that fit fill the width: none is cut before the table is moved
            widths = [self.column_width(k) for k in self.model.columns]
            for wide in widths:
                if used + wide > page:
                    self._stretch = page / used if used and page / used < 1.3 else 1.0
                    break
                used += wide
            for bar, total, part, step in ((self.horizontalScrollBar(), sum(map(self.column_width, self.model.columns)), page, 40),
                                           (self.verticalScrollBar(), len(self.model.order) * self.row_height, body, self.row_height)):
                bar.setPageStep(part)
                bar.setSingleStep(step)
                bar.setRange(0, max(0, total - part))

        @property
        def names_high(self):
            return self.line - 2 if self.keys_shown else 0

        def show_keys(self, on):
            self.keys_shown, self._widths = bool(on), {}
            self.refresh()

        def _foot_names(self):
            if self.small:
                return [word("foot_mean"), word("foot_min").rstrip(".") + "–" + word("foot_max").rstrip(".")]
            return [word(k) for k in ("foot_mean", "foot_deviation", "foot_min", "foot_max")]

        def column_width(self, key):
            stamp = key, self.small, self.keys_shown
            if stamp not in self._widths:
                facts, metrics = self.model.histogram(key), self.fontMetrics()
                low, high = (self.model.text(key, v) for v in (facts["low"], facts["high"]))
                texts = [low + "–" + high if self.small else max(low, high, key=len), word(key) + " ▲", self.unit(key) + (" log" if facts["log"] else ""), *([key] if self.keys_shown else [])]
                self._widths[stamp] = min(210, max(64, *map(metrics.horizontalAdvance, texts)) + 14)
            return int(self._widths[stamp] * self._stretch)

        def unit(self, key):
            unit = self.model.unit_of(key)
            unit = word(unit) if unit == "grey" else unit
            return "[%s]" % unit if unit else ""

        def places(self):
            """``[(column, x, width)]`` of the columns that are visible."""
            x, found = self.frozen - self.horizontalScrollBar().value(), []
            for key in self.model.columns:
                wide = self.column_width(key)
                if x + wide > self.frozen and x < self.viewport().width():
                    found.append((key, x, wide))
                x += wide
            return found

        def bars_of(self, x, wide):
            """The rectangle of the histogram in the head of a column."""
            return QtCore.QRect(x + 6, self.names_high + 2 * self.line + 5, wide - 12, self.bars)

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self._measure()

        def changeEvent(self, event):
            super().changeEvent(event)
            if event.type() in (QtCore.QEvent.Type.FontChange, QtCore.QEvent.Type.StyleChange):
                self._widths = {}
                self._measure()

        # -- drawing ------------------------------------------------------------------------------ #
        @_guard_paint
        def paintEvent(self, event):
            with QtGui.QPainter(self.viewport()) as pen:
                area = self.viewport().rect()
                pen.fillRect(area, colour("bg2"))
                if self.model is None:
                    return
                self._columns, bottom = self.places(), area.height() - self.foot
                body = QtCore.QRect(0, self.head, area.width(), bottom - self.head)
                right = QtCore.QRect(self.frozen, 0, max(0, area.width() - self.frozen), area.height())
                self._draw_rows(pen, body, right)
                pen.setClipping(False)
                pen.fillRect(0, 0, area.width(), self.head, colour("chrome"))
                pen.fillRect(0, bottom, area.width(), self.foot, colour("chrome"))
                pen.setClipRect(right)
                for key, x, wide in self._columns:
                    self._draw_head(pen, key, x, wide)
                    pen.setPen(colour("text"))
                    for k, text in enumerate(self.foot_texts(key)):
                        pen.drawText(x + 3, bottom + 4 + k * (self.line + 1), wide - 10, self.line, RIGHT, text)
                pen.setClipping(False)
                self._title(pen, "number", 0, self.number_width)
                if self.verdict_width:
                    self._title(pen, "verdict", self.number_width, self.verdict_width)
                pen.setPen(colour("muted"))
                for k, name in enumerate(self._foot_names()):
                    pen.drawText(6, bottom + 4 + k * (self.line + 1), self.frozen - 9, self.line, LEFT, name)
                pen.setPen(colour("line"))
                pen.drawLine(0, self.head - 1, area.width(), self.head - 1)
                pen.drawLine(0, bottom, area.width(), bottom)
                pen.drawLine(self.frozen - 1, 0, self.frozen - 1, area.height())

        def _draw_rows(self, pen, body, right):
            model, order, top = self.model, self.model.order, self.verticalScrollBar().value()
            pen.setClipRect(body)
            if not len(order):
                pen.setPen(colour("muted"))
                pen.drawText(body.adjusted(8, 6, -8, -6), int(Align.AlignHCenter | Align.AlignTop | Qt.TextFlag.TextWordWrap),
                             word("no regions" if not model.count else "nothing passes"))
                return
            high, wide = self.row_height, body.width()
            first, last = top // high, min(len(order), (top + body.height()) // high + 1)
            rows = order[first:last]
            passing, chosen, good = model.passing[rows].tolist(), model.selected[rows].tolist(), model.good[rows].tolist()
            ink = {(p, s): colour("accent_ink" if s and p else "text" if p else "off") for p in (True, False) for s in (True, False)}
            ys = [self.head + (first + k) * high - top for k in range(len(rows))]
            for k, y in enumerate(ys):
                if chosen[k]:                                    # selected, but it does not meet the condition: weaker, as its text is without the selection
                    pen.fillRect(0, y, wide, high, colour("accent", 255 if passing[k] else 70))
                elif (first + k) % 2:
                    pen.fillRect(0, y, wide, high, colour("bg1"))
            pen.setClipRect(right.intersected(body))
            for key, x, width in self._columns:
                limit = model.limits.get(key)
                for k, number in enumerate(model.shown(key)[rows].tolist()):
                    tone = ink[passing[k], chosen[k]]
                    if limit and not limit[0] <= number <= limit[1] and not chosen[k]:
                        pen.fillRect(x + 1, ys[k] + 1, width - 2, high - 2, colour("err", 45 if passing[k] else 20))
                        tone = colour("text") if passing[k] else tone
                    pen.setPen(tone)
                    pen.drawText(x, ys[k], width - 7, high, RIGHT, model.text(key, number))
            pen.setClipRect(body)
            for k, number in enumerate(model.numbers[rows].tolist()):
                pen.setPen(ink[passing[k], chosen[k]])
                pen.drawText(0, ys[k], self.number_width - 7, high, RIGHT, str(number))
                if number in model.samples:                      # a sample: + to keep, - to drop
                    keep = model.samples[number]
                    pen.fillRect(1, ys[k] + 1, 3, high - 2, colour("ok" if keep else "err"))
                    pen.drawText(5, ys[k], 12, high, LEFT, "+" if keep else "−")
                if self.verdict_width:
                    tone = ink[passing[k], chosen[k]] if chosen[k] or not passing[k] else colour("ok" if good[k] else "err")
                    self._draw_sign(pen, self.number_width + 6, ys[k] + high / 2, good[k], tone)
                    if self.words:
                        pen.setPen(tone)
                        pen.drawText(self.number_width + 22, ys[k], self.verdict_width - 24, high, LEFT, word("pass" if good[k] else "fail"))
                if rows[k] == model.anchor and self.hasFocus():
                    pen.setPen(QtGui.QPen(colour("accent_ink" if chosen[k] else "accent_hi"), 1, Qt.PenStyle.DotLine))
                    pen.drawRect(0, ys[k], wide - 1, high - 1)

        def _draw_sign(self, pen, x, y, good, tone):
            """A tick or a cross: the result is told by shape as well as by colour."""
            pen.setRenderHint(Antialias, True)
            pen.setPen(QtGui.QPen(tone, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for a, b, c, d in ((0, 0, 4, 4), (4, 4, 11, -5)) if good else ((1, -4, 9, 4), (9, -4, 1, 4)):
                pen.drawLine(QtCore.QPointF(x + a, y + b), QtCore.QPointF(x + c, y + d))
            pen.setRenderHint(Antialias, False)

        def _title(self, pen, key, x, wide):
            model = self.model
            place = [k and k[0] for k in (model.sorting, model.then)].index(key) if key in (model.sorting[0], model.then and model.then[0]) else -1
            sorted_ = place >= 0
            text = word(key) + (" ▼" if (model.sorting, model.then)[place][1] else " ▲") + ("²" if place else "") if sorted_ else word(key)
            pen.setPen(colour("accent_hi" if sorted_ else "text"))
            pen.drawText(x + 6, 2, wide - 7, self.line, LEFT, tips.elided(pen, text, wide - 8, QtCore.QRectF(x + 6, 2, wide - 7, self.line), self.fontMetrics()))

        def _draw_head(self, pen, key, x, wide):
            model = self.model
            self._title(pen, key, x, wide)
            box, facts, condition, limit = self.bars_of(x, wide), model.histogram(key), model.condition.span(key), model.limits.get(key)
            drag, line = self._drag if self._drag and self._drag.get("key") == key else None, self.names_high + 2 + self.line
            pen.setPen(colour("muted"))
            if self.keys_shown:
                pen.drawText(x + 6, self.line, wide - 7, self.line, LEFT, tips.elided(pen, key, wide - 8, QtCore.QRectF(x + 6, self.line, wide - 7, self.line), self.fontMetrics()))
            if drag and drag["grip"].moved:                      # the numbers of the ends while they are moved
                pen.setPen(colour("text"))
                text = board_parts.span_text(model, key, drag["grip"].span)
                pen.drawText(x + 4, line, wide - 6, self.line, LEFT, text if self.fontMetrics().horizontalAdvance(text) <= wide - 6 else text.replace(" – ", "–"))
            else:
                pen.drawText(x + 6, line, wide - 12, self.line, LEFT, self.unit(key))
                if facts["log"]:
                    pen.drawText(x + 6, line, wide - 12 - (36 if self._hover == key and not self._drag else 0), self.line, RIGHT, "log")
                if self._hover == key and not self._drag:
                    self._draw_buttons(pen, key, x, wide)
            board_parts.draw_bars(pen, box, facts)
            board_parts.draw_samples(pen, box, model, key)
            hot, over_limits = ("", False) if self._hot[0] != key else self._hot[1:]
            board_parts.draw_span(pen, box, model, key, condition, "" if over_limits else hot)
            board_parts.draw_span(pen, box, model, key, limit, hot if over_limits else "", True)
            if self._hot[0] == key and condition is None and not limit and not drag:      # nothing is chosen yet: two pale grips say that it can be
                pen.fillRect(box.left(), box.top(), 2, box.height(), colour("accent", 190))
                pen.fillRect(box.right() - 1, box.top(), 2, box.height(), colour("accent", 190))
            if key == self.current and self.hasFocus():
                pen.fillRect(x + 2, 0, wide - 4, 2, colour("accent_hi"))

        def foot_texts(self, key):
            model, facts = self.model, self.model.statistics(key)
            mean, deviation, low, high = (model.text(key, facts[k]) for k in ("mean", "deviation", "min", "max"))
            if facts["n"] and model.decimals(key) == 0:          # the mean of whole numbers is none
                mean, deviation = ("%.4g" % facts[k] if abs(facts[k]) < 1e4 else "%.0f" % facts[k] for k in ("mean", "deviation"))
            return [mean, low + "–" + high] if self.small else [mean, deviation, low, high]

        # -- places ----------------------------------------------------------------------------------- #
        def buttons(self, key, x, wide):
            """``{"open": rectangle, "clear": ...}``: the two small buttons over the histogram, in the line of the unit, where they cover no grip."""
            size = min(self.line, 15)
            top, right = self.names_high + 2 + self.line + (self.line - size) // 2, x + wide - 5
            done = {"open": QtCore.QRect(right - size, top, size, size)}
            if self.model.condition.span(key) is not None or self.model.limits.get(key):
                done["clear"] = QtCore.QRect(right - 2 * size - 3, top, size, size)
            return done

        def button_at(self, here):
            """``(column, "open" or "clear", rectangle)`` or ``None``."""
            key, x, wide = self.column_at(here.x()) if self.model is not None and here.y() < self.head else ("", 0, 0)
            for name, box in self.buttons(key, x, wide).items() if key in self.model.columns else ():
                if box.contains(here):
                    return key, name, box
            return None

        def _draw_buttons(self, pen, key, x, wide):
            pen.setRenderHint(Antialias, True)
            for name, box in self.buttons(key, x, wide).items():
                pen.fillRect(box, colour("hover" if self._button == (key, name) else "bg2"))
                pen.setPen(QtGui.QPen(colour("accent_hi" if self._button == (key, name) else "text"), 1.5))
                a, b, c, d = box.left() + 4, box.top() + 4, box.right() - 3, box.bottom() - 3
                if name == "clear":
                    pen.drawLine(a, b, c, d)
                    pen.drawLine(a, d, c, b)
                else:                                            # two arrows away from each other: larger
                    pen.drawLine(a, d, c, b)
                    pen.drawPolyline([QtCore.QPoint(c - 4, b), QtCore.QPoint(c, b), QtCore.QPoint(c, b + 4)])
                    pen.drawPolyline([QtCore.QPoint(a, d - 4), QtCore.QPoint(a, d), QtCore.QPoint(a + 4, d)])
            pen.setRenderHint(Antialias, False)

        def open_large(self, key):
            place = next(((a, w) for k, a, w in self.places() if k == key), None)
            self.opened.emit(key, (place[0] if place else self.frozen) + 6, self.head)

        def clear_range(self, key):
            """The range of the condition; when there is none, the limits for the judgement."""
            self.ranged.emit(key, None, None, self.model.condition.span(key) is None)

        _button = None                                           # (column, name) of the one under the mouse

        def hint(self, point):
            """What can be done here with the mouse, for the tooltip."""
            found = self.button_at(point) if self.model is not None else None
            if found:
                return found[2], word("Open a large histogram" if found[1] == "open" else "Remove the range")
            key, x, wide = self.column_at(point.x()) if self.model is not None and point.y() < self.head else ("", 0, 0)
            if key and key in self.model.columns and self.in_bars(point, x, wide):
                return self.bars_of(x, wide), "\n".join([word("hint range")] + [word("hint remove")] * (self.model.condition.span(key) is not None))
            return None

        def row_at(self, y):
            """The region in the row at a height of the widget, or -1."""
            if not self.head <= y < self.viewport().height() - self.foot:
                return -1
            place = (y - self.head + self.verticalScrollBar().value()) // self.row_height
            return int(self.model.order[place]) if place < len(self.model.order) else -1

        def column_at(self, x):
            if x < self.number_width:
                return "number", 0, self.number_width
            if x < self.frozen:
                return "verdict", self.number_width, self.verdict_width
            return next(((k, a, w) for k, a, w in self.places() if a <= x < a + w), ("", 0, 0))

        def in_bars(self, here, x, wide):
            return self.bars_of(x, wide).top() - 2 <= here.y() < self.head

        def reveal(self, row):
            """Bring a row into sight."""
            place = np.flatnonzero(self.model.order == row)
            if len(place):
                bar, y = self.verticalScrollBar(), int(place[0]) * self.row_height
                if y < bar.value() or y + self.row_height > bar.value() + bar.pageStep():
                    bar.setValue(y - (bar.pageStep() - self.row_height) // 2)

        def reveal_column(self, key):
            bar, x = self.horizontalScrollBar(), 0
            for other in self.model.columns:
                if other == key:
                    bar.setValue(min(max(bar.value(), x + self.column_width(key) - bar.pageStep()), x))
                x += self.column_width(other)

        # -- mouse --------------------------------------------------------------------------------------- #
        def mousePressEvent(self, event):
            if self.model is None:
                return
            here = event.position().toPoint()
            key, x, wide = self.column_at(here.x())
            if event.button() == Mouse.RightButton:
                self.meant = key if key in self.model.columns else ""
                self.meant_row = self.row_at(here.y())
                return
            if event.button() != Mouse.LeftButton:
                return
            shift, ctrl = bool(event.modifiers() & Mod.ShiftModifier), bool(event.modifiers() & Mod.ControlModifier)
            if here.y() < self.head:
                if key in self.model.columns:
                    self.current = key
                    pressed = self.button_at(here)
                    if pressed:
                        self.open_large(key) if pressed[1] == "open" else self.clear_range(key)
                        self.viewport().update()
                        return
                    if self.in_bars(here, x, wide):
                        self._begin_drag(key, self.bars_of(x, wide), here.x(), shift)
                        self.viewport().update()
                        return
                if key:
                    self.sorted_by.emit(key, shift)
                return
            row = self.row_at(here.y())
            if row >= 0:
                self._end = -1
                self._drag = {"rows": row} if not ctrl else None
                self.clicked.emit(row, "span-add" if shift and ctrl else "span" if shift else "toggle" if ctrl else "set")

        def _span(self, key, limits):
            return self.model.limits.get(key) if limits else self.model.condition.span(key)

        def _begin_drag(self, key, box, x, limits):
            """Take hold of an end, of the whole span or of nothing yet: ``conditions.under`` decides, for the large histogram as well."""
            span = self._span(key, limits)
            what = conditions.under(self.model, key, span, x - box.left(), box.width())
            self._drag = {"key": key, "box": box, "limits": limits, "held": self.model.held(), "grip": conditions.Grip(self.model, key, box.width(), span, what, x - box.left(), limits=limits)}
            if what == conditions.MIDDLE:
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)

        def _drag_to(self, x, fine=False):
            """Report the span for this place of the mouse. A side at the end of the histogram stays open."""
            drag = self._drag
            self._report(drag["grip"].to(x - drag["box"].left(), fine))

        def _report(self, span):
            low, high = span or (-math.inf, math.inf)
            self.ranged.emit(self._drag["key"], None if low == -math.inf else low, None if high == math.inf else high, self._drag["limits"])

        def give_back(self):
            """Esc while dragging: as it was before."""
            if not self._drag or "grip" not in self._drag:
                return False
            if self._drag["grip"].moved:
                self.restored.emit(self._drag["held"])
            self._drag = None
            self.viewport().update()
            return True

        def mouseMoveEvent(self, event):
            if self.model is None:
                return
            here = event.position().toPoint()
            if self._drag is not None and event.buttons() & Mouse.LeftButton:
                if "rows" in self._drag:
                    row = self.row_at(here.y())
                    if row >= 0 and row != self._drag["rows"]:
                        self._drag["rows"] = row
                        self.clicked.emit(row, "span")
                elif self._drag["grip"].moved or abs(here.x() - self._drag["box"].left() - self._drag["grip"].start) > 2:
                    self._drag_to(here.x(), bool(event.modifiers() & Mod.ControlModifier))
                return
            key, x, wide = self.column_at(here.x()) if here.y() < self.head else ("", 0, 0)
            over = key in self.model.columns and self.in_bars(here, x, wide)
            hot = ("", "", False)
            if over:
                limits, box = bool(event.modifiers() & Mod.ShiftModifier), self.bars_of(x, wide)
                hot = key, conditions.under(self.model, key, self._span(key, limits), here.x() - box.left(), box.width()), limits
            self.viewport().setCursor(board_parts.CURSORS[hot[1]] if over else Qt.CursorShape.ArrowCursor)
            if hot != self._hot:
                self._hot = hot
                self.viewport().update()
            button = self.button_at(here)
            button = button and button[:2]
            if button:
                self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
            if button != self._button:
                self._button = button
                self.viewport().update()
            if key != self._hover:
                self._hover = key
                self.viewport().update()
                self.hovered.emit(key)

        def mouseReleaseEvent(self, event):
            drag, self._drag = self._drag, None
            if drag and "grip" in drag:
                self.viewport().update()
                if not drag["grip"].moved and not drag["limits"] and event.button() == Mouse.LeftButton:
                    self.opened.emit(drag["key"], drag["box"].left(), self.head)

        def mouseDoubleClickEvent(self, event):
            if self.model is None or event.button() != Mouse.LeftButton:
                return
            here = event.position().toPoint()
            key, x, wide = self.column_at(here.x())
            if here.y() >= self.head:
                if self.row_at(here.y()) >= 0:
                    self.looked.emit(self.row_at(here.y()))
            elif self.button_at(here):
                return                                           # the first click has done it
            elif key in self.model.columns and self.in_bars(here, x, wide):
                limits = bool(event.modifiers() & Mod.ShiftModifier)
                if not limits and self._span(key, False) is not None:
                    self.shut.emit(key)                          # two clicks remove the range and do nothing else
                self.ranged.emit(key, None, None, limits)        # without a range the large histogram of the first click stays
            elif key:                                            # two quick clicks on a name sort twice
                self.sorted_by.emit(key, bool(event.modifiers() & Mod.ShiftModifier))

        def leaveEvent(self, event):
            super().leaveEvent(event)
            self._hover, self._hot, self._button = None, ("", "", False), None
            self.viewport().update()
            self.hovered.emit("")

        def wheelEvent(self, event):
            if event.modifiers() & Mod.ShiftModifier:
                bar = self.horizontalScrollBar()
                bar.setValue(bar.value() - (event.angleDelta().y() or event.angleDelta().x()) // 2)
                event.accept()
            else:
                super().wheelEvent(event)

        # -- keys ------------------------------------------------------------------------------------------- #
        def event(self, event):
            if event.type() == QtCore.QEvent.Type.ShortcutOverride and event.key() == Key.Key_Escape and self._drag and "grip" in self._drag:
                event.accept()                                   # Esc gives back what is being dragged; the window does nothing with it
                return True
            if (event.type() == QtCore.QEvent.Type.ShortcutOverride and event.key() in (Key.Key_Left, Key.Key_Right)
                    and not event.modifiers() & (Mod.AltModifier | Mod.ControlModifier)):
                event.accept()                                   # the window would turn to another result; Alt + arrow still does
                return True
            return super().event(event)

        def focusInEvent(self, event):
            super().focusInEvent(event)
            self.viewport().update()

        def focusOutEvent(self, event):
            super().focusOutEvent(event)
            self.viewport().update()

        def keyPressEvent(self, event):
            model, key = self.model, event.key()
            if model is None:
                super().keyPressEvent(event)
                return
            order = model.order
            shift, ctrl = bool(event.modifiers() & Mod.ShiftModifier), bool(event.modifiers() & Mod.ControlModifier)
            page = max(1, self.verticalScrollBar().pageStep() // self.row_height - 1)
            steps = {Key.Key_Up: -1, Key.Key_Down: 1, Key.Key_PageUp: -page, Key.Key_PageDown: page, Key.Key_Home: -len(order), Key.Key_End: len(order)}
            if key in steps and len(order):
                at = np.flatnonzero(order == (self._end if shift and self._end >= 0 else model.anchor))
                place = int(at[0]) + steps[key] if len(at) else len(order) - 1 if key == Key.Key_End else 0
                row = int(order[min(len(order) - 1, max(0, place))])
                self._end = row if shift else -1
                self.clicked.emit(row, "span" if shift else "set")
            elif key in (Key.Key_Left, Key.Key_Right):
                place = model.columns.index(self.current) + (1 if key == Key.Key_Right else -1)
                self.current = model.columns[min(len(model.columns) - 1, max(0, place))]
                self.reveal_column(self.current)
                self.viewport().update()
                self.hovered.emit(self.current)
            elif key == Key.Key_Space and model.anchor >= 0:
                self.clicked.emit(model.anchor, "toggle")
            elif key in (Key.Key_Return, Key.Key_Enter) and model.anchor >= 0:
                self.looked.emit(model.anchor)
            elif key == Key.Key_S and not ctrl:
                self.sorted_by.emit(self.current, bool(event.modifiers() & Mod.ShiftModifier))
            elif event.text() in ("[", "]") and model.anchor >= 0:       # at least, at most the value of this row
                low, high = model.condition.span(self.current) or (None, None)
                value = float(model.shown(self.current)[model.anchor])
                if not math.isnan(value):                       # "–" is no border
                    self.ranged.emit(self.current, *((value, high) if event.text() == "[" else (low, value)), False)
            elif key in (Key.Key_Delete, Key.Key_Backspace):
                self.ranged.emit(self.current, None, None, False)
            elif key == Key.Key_F2:
                here = next(((x, w) for k, x, w in self.places() if k == self.current), None)
                if here:
                    self.opened.emit(self.current, here[0] + 6, self.head)
            elif key == Key.Key_Escape:
                if not self.give_back():
                    self.key_used.emit("escape")
            else:
                super().keyPressEvent(event)

    class FeaturePane(Overlays, QtWidgets.QWidget):
        """Picture and table side by side or one below the other; the methods are those of ``fullseye_view_service.PANE``."""

        kind = KIND
        COMMANDS = HELP or ", ".join(FeatureModel.COMMANDS)
        COPIES = ("rows", "picture", "csv", "csv_all", "json", "command", "condition", "names")
        painted = QtCore.Signal(int)
        status = QtCore.Signal(str)
        view_changed = QtCore.Signal()
        said = QtCore.Signal(str)
        selected = QtCore.Signal(list)                           # the numbers of the regions that the person has selected
        condition_changed = QtCore.Signal(str)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.model, self.serial, self.newest, self.file_name = None, 0, -1, "features.csv"
            self._left = {}                                      # serial of a table -> what was chosen in it when it was left
            self.link = None                                     # with the window that shows the picture
            self._before_off = {}
            self._error, self._share = "", {}                    # part of the picture, as the person has set it for each direction
            self.canvas, self.table = Canvas(self), Table(self)
            tips.watch(self.table.viewport(), hint=self.table.hint)
            self.actions_by_name = {
                "fit": self._action("Fit to window", icon(QtGui, QtCore, "fit"), self.canvas.fit, "Ctrl+0"),
                "zoom_in": self._action("Zoom in", icon(QtGui, QtCore, "zin"), lambda: self.canvas.zoom(1.25), "Ctrl++"),
                "zoom_out": self._action("Zoom out", icon(QtGui, QtCore, "zout"), lambda: self.canvas.zoom(0.8), "Ctrl+-"),
                "actual_size": self._action("Actual size (1:1)", icon(QtGui, QtCore, "actual"), self.canvas.reset_zoom, "Ctrl+Alt+1"),
                "columns": self._action("Choose features", self._icon("columns"), self.choose_dialog, "Ctrl+K"),
                "only": self._action("Only regions that meet the condition", self._icon("only"), lambda: self._do("only off" if self.model.only is True else "only on"), "Ctrl+H"),
                "only_selected": self._action("Only selected regions", None, lambda: self._do("only off" if self.model.only == "selected" else "only selected"), "Ctrl+J"),
                "copy": self._action("Copy rows", icon(QtGui, QtCore, "copy"), lambda: self._copy_and_say("rows"), "Ctrl+C"),
                "copy_picture": self._action("Copy as picture", None, lambda: self._copy_and_say("picture"), "Ctrl+Shift+C"),
                "copy_csv": self._action("Copy as CSV", None, lambda: self._copy_and_say("csv")),
                "copy_csv_all": self._action("Copy as CSV, all features", None, lambda: self._copy_and_say("csv_all")),
                "copy_json": self._action("Copy as JSON", None, lambda: self._copy_and_say("json")),
                "copy_command": self._action("Copy as command", None, lambda: self._copy_and_say("command")),
                "save": self._action("Save…", icon(QtGui, QtCore, "save"), self.save_dialog, "Ctrl+S"),
                "hold": self._action("Hold the condition", None, lambda: self._do("hold off" if self.model.hold else "hold on")),
                "gather": self._action("Selected rows first", None, lambda: self._do("gather off" if self.model.gather else "gather on"), "Ctrl+G"),
                "numbers": self._action("Numbers in the picture", icon(QtGui, QtCore, "number"), lambda: self._do("numbers %s" % _next(NUMBERS, self.model.show_numbers)), "N"),
                "regions": self._action("Regions in the picture", icon(QtGui, QtCore, "layers"),
                                        lambda: self._do("regions %s" % _next(DRAWN, self.model.drawn)), "O"),
                "below": self._action("Table below the picture", None, lambda: self._do("layout side" if self._is_below() else "layout below")),
                "limits": self._action("Limits…", None, self.limits_dialog, "Ctrl+L"),
                "select": self._action("Select all that meet the condition", None, lambda: self._chosen(self.model.select_passing), "Ctrl+A"),
                "clear": self._action("Remove the condition", None, lambda: self.set_where("")),
                "find": self._action("Condition", None, self._to_field, "Ctrl+F"),
                "board": self._action("Build a condition", self._icon("board"), lambda: self.show_board(not self.board_open), "Ctrl+B"),
                "names": self._action("List of names", self._icon("names"), lambda: self.show_names(not self.names_open), "Ctrl+M"),
                "head_names": self._action("Names for conditions in the headings", None, lambda: self.table.show_keys(not self.table.keys_shown)),
                "keep_sample": self._action("Mark as: to keep", None, lambda: self.mark_samples(True), "K"),
                "drop_sample": self._action("Mark as: to drop", None, lambda: self.mark_samples(False), "X"),
                "no_samples": self._action("Remove the marks", None, lambda: self.mark_samples(None)),
            }
            for name in ("numbers", "regions"):
                self.actions_by_name[name].setObjectName(name)
            self.tools = QtGui.QActionGroup(self)
            for name, text, picture, key in (("move", "Move the picture", "move", "V"), ("pick", "Select regions by a click", "pick", "C"),
                                             ("frame", "Select regions with a rectangle", "frame", "R")):
                action = self.actions_by_name["tool_" + name] = self._action(text, self._two(picture), lambda n=name: self.use_tool(n), key)
                action.setCheckable(True)
                action.setChecked(name == "move")
                self.tools.addAction(action)
            self.actions_by_name["rule"] = self._action("Rectangle: whole regions only", icon(QtGui, QtCore, "whole"),
                                                        lambda: self._do("rule inside" if self.model.rule == "touch" else "rule touch"), "T")
            self.actions_by_name["rule"].setProperty("words", max(word("Whole"), word("Touching"), key=len))      # the button keeps one width
            self.actions_by_name["rule"].setIconText(word("Whole"))
            for name, words in (("numbers", NUMBER_WORDS), ("regions", DRAWN_WORDS)):
                self.actions_by_name[name].setProperty("words", max((word(w) for w in words.values()), key=len))
            self.actions_by_name["unselect"] = self._action("Remove the selection", icon(QtGui, QtCore, "clear"),
                                                            lambda: self._chosen(lambda: self.model.select_rows([])), "Ctrl+D")
            for name, text in (("tool_move", "Drag moves the picture; a click selects"), ("tool_pick", "Click again for the next region below; Ctrl adds"),
                               ("tool_frame", "Drag a rectangle; Ctrl adds; Esc goes back"), ("rule", "Changes what a rectangle takes"),
                               ("unselect", "No region is selected")):
                action = self.actions_by_name[name]
                action.setObjectName(name)                       # the window of a linked picture knows it by this
                action.setToolTip("%s\n%s" % (action.toolTip(), word(text)))
            for name in ("only", "only_selected", "gather", "hold", "below", "board", "names", "head_names"):
                self.actions_by_name[name].setCheckable(True)
            self.bar = QtWidgets.QWidget(self)
            self.bar.setObjectName("feature_bar")
            self.bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            self.bar.setStyleSheet(studio_theme.fill("#feature_bar {{ background: {chrome}; border-bottom: 1px solid {line}; }} QLabel {{ background: transparent; }}"))
            row = QtWidgets.QHBoxLayout(self.bar)
            row.setContentsMargins(6, 4, 8, 4)
            row.setSpacing(4)
            self.buttons = {}
            for name in ("columns", "only"):
                button = self.buttons[name] = QtWidgets.QToolButton(self.bar)
                button.setDefaultAction(self.actions_by_name[name])
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                button.setProperty("iconOnly", True)
                button.setIconSize(QtCore.QSize(16, 16))
                button.setFixedSize(26, 26)
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                button.setAccessibleName(self.actions_by_name[name].text())
                row.addWidget(button)
            self.field = QtWidgets.QLineEdit(self.bar)
            self.field.setPlaceholderText(word("field hint"))
            self.field.setAccessibleName(word("Condition"))
            self.field.setMinimumWidth(80)
            self.field.textEdited.connect(self._typed)
            self.field.installEventFilter(self)
            self.count = QtWidgets.QLabel(self.bar)
            self.count.setTextFormat(Qt.TextFormat.PlainText)
            row.addWidget(self.field, 1)
            for name in ("names", "board"):
                button = self.buttons[name] = QtWidgets.QToolButton(self.bar)
                button.setDefaultAction(self.actions_by_name[name])
                button.setIconSize(QtCore.QSize(16, 16))
                button.setFixedHeight(26)
                button.setMinimumWidth(26)                       # the words go away when the window becomes narrow
                button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
                button.setAccessibleName(self.actions_by_name[name].text())
                row.addWidget(button)
            row.addWidget(self.count)
            self.split = QtWidgets.QSplitter(Qt.Orientation.Horizontal, self)
            self.split.setHandleWidth(5)
            self.split.setChildrenCollapsible(False)
            self.split.addWidget(self.canvas)
            self.split.addWidget(self.table)
            self.split.splitterMoved.connect(self._split_moved)
            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            app = QtWidgets.QApplication.instance()
            if app is not None and not app.styleSheet():         # in a program without our colours: else the letters of the system, black on dark
                self.setStyleSheet(studio_theme.build_qss(lang=language(), text_px=self.fontMetrics().height()))
            self.board, self.names = board_parts.Board(self), board_parts.Names(self)
            self.hints, self.closer = board_parts.Hints(self), board_parts.Closer(self)
            self.board.hide()
            self.names.hide()
            self.beside = QtWidgets.QHBoxLayout()                # the list of names stands at the right of picture and table
            self.beside.setContentsMargins(0, 0, 0, 0)
            self.beside.setSpacing(0)
            self.beside.addWidget(self.split, 1)
            layout.addWidget(self.bar)
            layout.addWidget(self.board)
            layout.addLayout(self.beside, 1)
            self.field.cursorPositionChanged.connect(lambda *_: self._hint() if self.hints.isVisible() else None)
            self.hints.chosen.connect(self._take_hint)
            self.table.opened.connect(self._open_closer)
            self.table.shut.connect(self._shut_closer)
            self.setFocusProxy(self.table)
            self.table.setFocus()                                # inside of the window only; without it the field would have the keys
            self.canvas.painted.connect(lambda: self.painted.emit(self.serial))
            self.canvas.view_changed.connect(self._say_where)
            self.canvas.clicked.connect(self._picture_clicked)
            self.canvas.escaped.connect(lambda: self.use_tool("move"))
            self.canvas.sketched.connect(self._pattern_drawn)
            self.canvas.framed.connect(lambda area, how: self._chosen(lambda: self.model.select_area(*area, how)))
            self.table.clicked.connect(self._row_clicked)
            self.table.looked.connect(self.look)
            self.table.ranged.connect(self._ranged)
            self.table.restored.connect(self._put_back)
            self.table.sorted_by.connect(self.sort_step)
            self.table.hovered.connect(self._over_column)
            self.table.key_used.connect(lambda _name: self.use_tool("move") if self.canvas.tool != "move" else
                                        self._chosen(lambda: self.model.select_rows([])))

        def _action(self, text, picture, run, *keys):
            action = QtGui.QAction(word(text), self)
            action.setToolTip(word(text) + (" (%s)" % keys[0] if keys else ""))
            if picture is not None:
                action.setIcon(picture)
            if keys:
                action.setShortcuts([QtGui.QKeySequence(k) for k in keys])
                action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            action.triggered.connect(lambda _checked=False: self.model is not None and run())
            self.addAction(action)
            return action

        def _icon(self, name):
            """The signs that the viewer has not, on its grid of 20 x 20."""
            pixmap = QtGui.QPixmap(80, 80)
            pixmap.setDevicePixelRatio(2)
            pixmap.fill(Qt.GlobalColor.transparent)
            with QtGui.QPainter(pixmap) as pen:
                pen.setRenderHint(Antialias, True)
                pen.scale(2, 2)
                pen.setPen(QtGui.QPen(colour("text"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                if name == "columns":
                    pen.drawRoundedRect(QtCore.QRectF(4, 4, 12, 12), 1.2, 1.2)
                    for line in ((8, 8, 8, 16), (12, 8, 12, 16), (4, 8, 16, 8)):
                        pen.drawLine(*line)
                elif name == "board":                            # sliders
                    for y, x in ((5, 13), (10, 7), (15, 11)):
                        pen.drawLine(3, y, 17, y)
                        pen.setBrush(colour("text"))
                        pen.drawEllipse(QtCore.QPointF(x, y), 1.8, 1.8)
                elif name == "names":                            # a list with a letter
                    for y in (5, 10, 15):
                        pen.drawLine(10, y, 17, y)
                    pen.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(*p) for p in ((2.5, 14), (5, 6), (7.5, 14))]))
                    pen.drawLine(QtCore.QPointF(3.5, 11.5), QtCore.QPointF(6.5, 11.5))
                else:
                    pen.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*p) for p in ((4, 4.5), (16, 4.5), (11.5, 10), (11.5, 16), (8.5, 14), (8.5, 10))]))
            return QtGui.QIcon(pixmap)

        # -- what every pane offers -------------------------------------------------------------------- #
        def set_content(self, item, serial, keep=True):
            """Show a table. With *keep* zoom, selection, sorting, columns and condition stay where they still make sense. What the call has
            asked for counts once, for a new table; going back to an older one changes nothing that the person has chosen since."""
            fresh = serial > self.newest
            wanted = item if fresh else {**item, "meta": {k: v for k, v in item["meta"].items() if k not in ASKED}}
            kept = self.model if keep and self.model is not None and self.model.by_person and self.model.selected.any() else None
            if kept is not None and wanted["meta"].get("select") not in (None, ""):
                wanted = {**wanted, "meta": {k: v for k, v in wanted["meta"].items() if k != "select"}}
            if keep and self.model is not None and self.model.columns_by_person and wanted["meta"].get("columns"):
                wanted = {**wanted, "meta": {k: v for k, v in wanted["meta"].items() if k != "columns"}}
            wanted = {**wanted, "meta": {**wanted["meta"], "called": self.called}}
            old = self.model if keep else None
            if old is not None and self.serial != serial:
                self._left[self.serial] = old.remains()
                self._left = dict(list(self._left.items())[-50:])
            model = FeatureModel(wanted, old)
            if model.set_aside and serial in self._left:         # back to things seen before: with what was chosen for them
                self._left[serial].hold = old.hold
                model = FeatureModel(wanted, self._left[serial])
            if self.model is None and not wanted["meta"].get("columns"):           # a new window begins with what the person has chosen last
                mine = [k for k in fullseye_view_choice.choices()["columns"] if k in model.keys]
                if mine:
                    model.set_columns(mine)
                    model.columns_by_person = True
            if kept is not None and "select" in item["meta"] and "select" not in wanted["meta"] and fresh:
                model.dropped.append("the selection of the person stays: %s" % (model.selection_text() or "none of it is in the new picture"))
            model.by_person = model.by_person and bool(model.selected.any())
            self.model, self.serial, self.newest, self._error = model, serial, max(serial, self.newest), ""
            shared["model"] = item["arrays"][0], model
            self._direct()
            self.canvas.set_model(model, keep)
            self.table.set_model(model)
            self._show_condition()
            self._refresh()

        called = ""                                              # the name of what is shown, from the window

        def follow(self, picture_pane):
            """Link the table with the pane of a picture window; ``None`` ends the link."""
            if self.link is not None:
                self.link.unlink()
                self.link = None
            if picture_pane is not None and hasattr(getattr(picture_pane, "canvas", None), "scene") and hasattr(picture_pane.canvas, "picture"):
                self.link = Link(self, picture_pane)
                self.link.update()

        def describe(self):
            return self.model.describe() if self.model is not None else {}

        def wish(self):
            """The size in which the picture and the table are seen well, for a new window."""
            return self.describe().get("room")

        def view(self):
            if self.model is None:
                return {}
            x, y, width, height = self.canvas.visible()
            return {"zoom": round(self.canvas.pixel_scale(), 3), "mode": self.canvas.mode,
                    "area": [int(x), int(y), int(math.ceil(width)), int(math.ceil(height))]}

        def set_view(self, zoom=None, at=None, area=None):
            """As in the pane for pictures: "fit", "1:1", a factor, "in", "out"; the pixel that comes to the middle; the part to show."""
            model, canvas = self._need(), self.canvas
            size = (model.shape[1], model.shape[0])
            if area is not None:
                box = _numbers(area, 4, "area is x, y, width, height in pixels of the picture (%d x %d)" % size)
                if max(box) <= 1:
                    box = [v * size[i % 2] for i, v in enumerate(box)]
                x, y = max(0.0, box[0]), max(0.0, box[1])
                right, bottom = min(size[0], box[0] + box[2]), min(size[1], box[1] + box[3])
                if right - x <= 0 or bottom - y <= 0:
                    raise ValueError("this area is outside of the picture, which has %d x %d pixels" % size)
                canvas.show_area(x, y, right - x, bottom - y)
            if zoom is not None:
                scale = _zoom(zoom)
                if scale == "fit":
                    canvas.fit()
                elif scale == "1:1":
                    canvas.reset_zoom()
                elif isinstance(scale, tuple):
                    canvas.zoom(scale[0])
                else:
                    canvas.set_scale(scale / canvas.devicePixelRatioF())
            if at is not None:
                point = _numbers(at, 2, "at is x, y in pixels of the picture (%d x %d)" % size)
                if max(point) <= 1 and any(v != int(v) for v in point):
                    point = [point[0] * size[0], point[1] * size[1]]
                if not (0 <= point[0] <= size[0] and 0 <= point[1] <= size[1]):
                    raise ValueError("this position is outside of the picture, which has %d x %d pixels" % size)
                if zoom is None and area is None and canvas.mode == "fit":
                    canvas.zoom(4)
                canvas.center(*point)

        @staticmethod
        def thumbnail(item, width, height):
            known = shared.get("model")
            model = known[1] if known and known[0] is item["arrays"][0] else FeatureModel(
                {**item, "meta": {k: v for k, v in item["meta"].items() if k not in ASKED}})
            step = max(1, min(model.shape[0] // (3 * height), model.shape[1] // (3 * width)))
            inside = model.index[::step, ::step] > 0
            if model.picture is None:
                small = np.where(inside, np.uint8(190), np.uint8(50))
            else:
                small = eight_bit(np.ascontiguousarray(model.picture[::step, ::step]), {k: v for k, v in model.meta.items() if k != "labels"})
            small = np.repeat(small[:, :, None], 3, 2) if small.ndim == 2 else small[:, :, :3].copy()
            small[inside] = small[inside] // 2 + np.array([43, 91, 116], np.uint8)
            return qimage(QtGui, small).scaled(width, height, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)

        def tool_actions(self):
            """The same six as over a picture; those for the table stand in the bar of this pane."""
            return [self.actions_by_name[n] for n in ("fit", "actual_size", "zoom_in", "zoom_out", "copy", "save")]

        def select_actions(self):
            """The tools for regions: the window sets them behind a thin line, and folds them away first when it is narrow."""
            return [self.actions_by_name[n] for n in ("tool_move", "tool_pick", "tool_frame", "rule", "unselect", "numbers")]

        def use_tool(self, name):
            """What dragging in the picture does: move, pick or frame."""
            if name not in ("move", "pick", "frame"):
                raise ValueError("tool is move, pick or frame, not %r" % (name,))
            self.canvas.tool = name
            self.canvas.setCursor({"move": Qt.CursorShape.OpenHandCursor, "pick": Qt.CursorShape.PointingHandCursor, "frame": Qt.CursorShape.CrossCursor}[name])
            self.actions_by_name["tool_" + name].setChecked(True)

        # -- the reference area ------------------------------------------------------------------- #
        def _pattern_ways(self, menu, text=None):
            """The three things that can be asked, in *menu*, for the area *text* or the one that is there."""
            for way, words in (("overlap", "Only what overlaps it"), ("inside", "Only what lies completely in it"), ("apart", "Only what does not overlap it")):
                action = menu.addAction(word(words))
                action.setEnabled(text is not None or self.model.pattern is not None)
                action.triggered.connect(lambda _checked=False, w=way: self._by_pattern(text, w))

        def _pattern_menu(self):
            """Choose by overlap: with the selected regions, or with an area that is drawn."""
            menu, model = QtWidgets.QMenu(word("Choose by overlap"), self), self.model
            chosen = model.numbers[model.selected].tolist()
            if chosen:
                part = menu.addMenu(word("With the selected regions ({})").format(len(chosen)))
                self._pattern_ways(part, "regions " + ",".join(map(str, chosen)))
            for kind, words in (("rect", "Draw a rectangle"), ("circle", "Draw a circle from its middle"), ("free", "Draw an outline")):
                menu.addAction(word(words)).triggered.connect(lambda _checked=False, k=kind: self.draw_pattern(k))
            menu.addSeparator()
            self._pattern_ways(menu)
            off = menu.addAction(word("Remove the reference area"))
            off.setEnabled(model.pattern is not None)
            off.triggered.connect(lambda _checked=False: self._by_pattern("off"))
            action = QtGui.QAction(word("Choose by overlap"), self)
            action.setMenu(menu)
            return action

        def draw_pattern(self, kind):
            """The next drag in the picture draws the reference area: rect, circle or free. Esc gives up."""
            if kind not in ("rect", "circle", "free"):
                raise ValueError("the area is drawn as rect, circle or free, not %r" % (kind,))
            self.canvas.sketch = kind
            self.canvas.setFocus(Qt.FocusReason.OtherFocusReason)
            self.status.emit(word("Drag in the picture; Esc gives up"))

        def _pattern_drawn(self, kind, numbers):
            if not kind:
                self._say_where()
                return
            text = pattern_text([(kind, numbers)])
            if not self._by_pattern(text):
                return
            menu = QtWidgets.QMenu(self)                         # what to do with it; closing the menu leaves only the two columns
            menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self._pattern_ways(menu)
            menu.popup(QtGui.QCursor.pos())
            self.asked = menu

        def _by_pattern(self, text=None, way=None):
            try:
                self.model.run("pattern " + " ".join(filter(None, (text, way))))
            except ValueError as exc:
                self.said.emit(str(exc))
                return False
            self._show_condition()
            self._refresh()
            self.condition_changed.emit(str(self.model.condition))
            return True

        def _two(self, name):
            """The drawing of a tool, and the filled one, dark on the bright button, for when it is on."""
            look = icon(QtGui, QtCore, name)
            look.addPixmap(icon(QtGui, QtCore, name + "_on", studio_theme.colour("chrome")).pixmap(40, 40), QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.On)
            return look

        def menu_actions(self):
            a, model, key, found = self.actions_by_name, self.model, self._meant_column(), []
            if model is None:
                return []
            if key:
                def make(text, run):
                    action = QtGui.QAction("%s: %s" % (word(key), word(text)), self)
                    action.triggered.connect(lambda _checked=False: run())
                    found.append(action)
                make("Open a large histogram", lambda: self.table.open_large(key))
                make("Sort: smallest first", lambda: self.sort_by(key, False))
                make("Sort: largest first", lambda: self.sort_by(key, True))
                row = self.table.meant_row
                if row >= 0 and math.isfinite(float(model.shown(key)[row])):
                    text = model.text(key, float(model.shown(key)[row]))
                    for how, words in ((">=", "Only at least this value"), ("<=", "Only at most this value"), ("near", "Only about this value")):
                        make("%s (%s)" % (word(words), text), lambda h=how: self._only_like(key, row, h))
                make("Write into the condition", lambda: self.use_name(key))
                if model.condition.span(key) is not None:
                    make("Remove the condition on this column", lambda: self._ranged(key, None, None, False))
                if len(model.columns) > 1:
                    make("Hide this column", lambda: self._do("columns - %s" % key))
                found.append(None)
            columns = QtGui.QAction(word("Columns"), self)
            columns.setMenu(self.columns_menu())
            return [*found, a["copy"], a["copy_picture"], a["copy_csv"], a["copy_csv_all"], a["copy_json"], a["copy_command"], None, a["board"], a["names"], a["select"], a["limits"], a["hold"], a["clear"],
                    self._pattern_menu(), a["keep_sample"], a["drop_sample"], a["no_samples"],
                    None, columns, a["head_names"], a["only"], a["only_selected"], a["gather"], a["numbers"], a["regions"], a["below"], a["fit"], a["actual_size"], None, a["save"]]

        def data(self):
            """The label image, as it was given."""
            if self.model is None:
                return []
            labels = self.model.labels()
            return [labels.astype(np.int32) if labels.max(initial=0) < 2 ** 31 else labels]

        # -- what lies over the picture: numbers and regions have a switch of their own, which means the same ------ #
        _SWITCHES = {"numbers": ("show_numbers", "auto"), "regions": ("drawn", "outline")}

        def present(self):
            model = self.model
            if model is None or not model.count:
                return ()
            return ("regions", "numbers", *["selection"] * bool(model.selected.any()))

        @property
        def hidden(self):
            if self.model is None:
                return self._hidden
            return self._hidden - set(self._SWITCHES) | {name for name, (key, _) in self._SWITCHES.items() if getattr(self.model, key) == "off"}

        @hidden.setter
        def hidden(self, names):
            names = frozenset(names)
            if names == self.hidden:
                return
            self._hidden, model = names, self.model
            if model is None:
                return
            for name, (key, usual) in self._SWITCHES.items():
                now = getattr(model, key)
                if name in names and now != "off":
                    self._before_off[name] = now                 # "on" comes back as "on"
                    setattr(model, key, "off")
                elif name not in names and now == "off":
                    setattr(model, key, self._before_off.get(name, usual))
            model.unmarked = "selection" in names
            model.revision += 1
            self.canvas._texts = None
            self._refresh()

        def marked(self):
            return self.model.marked() if self.model is not None else None

        def copy(self, what=None):
            """Write the clipboard and return the note for the person. *what*: rows (for spreadsheets), picture, csv, json or command."""
            model, what = self._need(), what or "rows"
            if what == "picture":
                self.canvas.bare = True
                hovers = [(part, part._hover) for part in self.findChildren(QtWidgets.QWidget) if getattr(part, "_hover", None) not in (None, -1)]
                for part, over in hovers:                        # buttons that are there only under the mouse
                    part._hover = -1 if type(over) is int else None
                try:
                    image = _grab_picture(self).toImage().convertToFormat(QtGui.QImage.Format.Format_RGB32)
                finally:
                    self.canvas.bare = False
                    for part, over in hovers:
                        part._hover = over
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
                return self.without(word("copied"))
            self._to_clipboard(what, self._text_of(what, model))
            return word("copied")

        def _text_of(self, what, model):
            if what == "rows":                                   # a spreadsheet reads 1.5 as a date where the comma is the decimal sign
                return model.to_text("\t", "selected", decimal=QtCore.QLocale.system().decimalPoint())
            if what == "csv":
                return model.to_text(",", "selected")
            if what == "csv_all":
                return model.to_text(",", "selected", columns="all")
            if what == "json":
                return model.to_json("selected")
            if what == "command":
                return model.repeat()
            if what == "condition":
                return model.whole_condition()
            if what == "names":
                return conditions.names_table(model)
            raise ValueError("copy takes %s, not %r" % (", ".join(self.COPIES), what))

        def _to_clipboard(self, what, text):
            form = {"csv": "text/csv", "csv_all": "text/csv", "json": "application/json"}.get(what)

            def written():
                data = _with_text(QtCore, text)
                if form:
                    data.setData(form, text.encode("utf-8"))
                return data
            to_clipboard(QtGui, written)

        def save(self, path):
            """.csv, .tsv and .json: the regions that meet the condition; .png: the picture with the numbered outlines at full size."""
            self._need().save(path)

        def release(self):
            self.give_up()
            self.follow(None)
            self.model = self.canvas.model = self.table.model = None
            self.canvas._levels = []
            self.canvas._forget()
            shared.clear()

        def command(self, text):
            """One line of text as in ``FeatureModel.run``; the answer is one sentence. For a command or an AI model."""
            model, text = self._need(), text if isinstance(text, str) else " ".join(text)
            verb, _, rest = text.strip().partition(" ")
            verb = verb.casefold()
            if verb == "tool":
                self.use_tool(rest.strip().casefold())
                return "The tool is %s." % self.canvas.tool
            if verb in ("select", "look"):                       # what the person has selected is not changed without a word
                anyway = rest.casefold().split()[-1:] == ["anyway"]
                rest = rest.strip()[:-6].strip() if anyway else rest.strip()
                if model.by_person and model.selected.any() and not anyway:
                    raise ValueError("the person has selected %s in this window: ask before you change it, then say \"%s anyway\""
                                     % (model.selection_text(), " ".join(filter(None, (verb, rest)))))
                text = "%s %s" % (verb, rest)
            elif verb == "columns":                              # nor the features that the person has chosen
                anyway = rest.casefold().split()[-1:] == ["anyway"]
                rest = rest.strip()[:-6].strip() if anyway else rest.strip()
                if model.columns_by_person and not anyway:
                    raise ValueError("the person has chosen the features %s: ask before you change them, then say \"columns %s anyway\"" % (", ".join(model.columns), rest))
                text = "columns %s" % rest
            answer = model.run(text)
            if verb == "columns":
                model.columns_by_person = False
            if verb in ("select", "look"):
                model.by_person = False
            if verb == "look":
                self.canvas.look(model.anchor)
            elif verb == "zoom":
                self.set_view(*model.wanted_view)
            if verb in ("look", "select") and model.anchor >= 0 and model.selected[model.anchor]:
                self.table.reveal(model.anchor)
            if verb in ("where", "range", "pattern"):
                self._show_condition()
            elif verb in ("sort", "gather"):
                self._sorted()
            elif verb == "numbers":
                self.canvas._texts = None
            elif verb == "layout":
                self._direct()
            self._refresh()
            return answer

        # -- actions of the person ---------------------------------------------------------------------- #
        def _need(self):
            if self.model is None:
                raise ValueError("the window is empty")
            return self.model

        def _do(self, text):
            """What a button or a menu entry does: the person may always change what the person has chosen."""
            columns = text.startswith("columns")
            try:
                self.command(text + " anyway" if columns else text)
                self.model.columns_by_person = self.model.columns_by_person or columns
                if columns:
                    fullseye_view_choice.keep(columns=list(self.model.columns))
            except ValueError as exc:
                self.said.emit(str(exc))

        def sort_by(self, key, down):
            self.model.sort(key, down)
            self._sorted()

        def sort_step(self, key, second=False):
            self.model.sort_step(key, second)
            self._sorted()

        def _sorted(self):
            self._refresh()
            if self.model.anchor >= 0 and self.model.selected[self.model.anchor]:
                self.table.reveal(self.model.anchor)             # the selected row stays in sight

        def set_where(self, text):
            self.model.where(text)
            self._show_condition()
            self._refresh()
            self.condition_changed.emit(str(self.model.condition))

        def _typed(self, text):
            """The condition works while it is being typed. As long as it is not complete the last one stays, and the line below says why."""
            if self.model is None:
                return
            try:
                self.model.where(text)
            except ValueError as exc:
                self._error = str(exc)
                self._mark_field(True)
                self.status.emit(self._error)
                self._hint()
                return
            self._error = ""
            self._mark_field(False)
            self._refresh()
            self._hint()
            self.condition_changed.emit(str(self.model.condition))

        # -- the ways to a condition --------------------------------------------------------------------------- #
        put = set_where                                          # what the board and the lists call

        @property
        def board_open(self):
            return self.board.isVisibleTo(self)

        @property
        def names_open(self):
            return self.names.isVisibleTo(self)

        def show_board(self, on=True):
            self.board.setVisible(on)
            if on and self.model is not None:
                if not self.model.board.rows and not self.model.condition:
                    self.model.board.add(self.model)             # a first row to begin with; it is on, and takes effect when it is changed
                    self.model.board.rows[0].on, self.model.board.rows[0].draft = False, True
                self.board.sync()
                if self.board.rows:
                    self.board.rows[0].key.setFocus(Qt.FocusReason.OtherFocusReason)
            elif not on:
                self.table.setFocus(Qt.FocusReason.OtherFocusReason)
            self._refresh()

        def show_names(self, on=True):
            self.names.setVisible(on)
            self._place_names()
            if on:
                self.names.fill()
                self.names.search.setFocus(Qt.FocusReason.OtherFocusReason)
            self._refresh()

        def _place_names(self):
            """Beside the table where there is room, else over its right part."""
            beside = self.width() >= 900
            there = self.beside.indexOf(self.names) >= 0
            if beside and not there:
                self.beside.addWidget(self.names)
            elif not beside and there:
                self.beside.removeWidget(self.names)
            wide = min(440, max(240, self.width() * 2 // 5)) if beside else min(420, self.width() - 40)
            self.names.setFixedWidth(max(180, wide))
            if not beside and self.names_open:
                top = self.bar.height() + (self.board.height() if self.board_open else 0)
                self.names.setGeometry(self.width() - self.names.width(), top, self.names.width(), max(120, self.height() - top))
                self.names.raise_()

        def use_name(self, key):
            """Write a name into the field where the cursor is. Its column comes into the table, so that the numbers are seen."""
            if key not in self.model.columns:
                self._do("columns + %s" % key)
            text, at = self.field.text(), self.field.cursorPosition()
            before, after = text[:at], text[at:]
            join = "" if not before.strip() or conditions._state(before) == "name" else " and "
            new = before.rstrip() + (join or (" " if before.strip() and before.rstrip()[-1] not in "([" else "")) + key + " "
            self.field.setText(new + after.lstrip())
            self.field.setCursorPosition(len(new))
            self.field.setFocus(Qt.FocusReason.OtherFocusReason)
            self._typed(self.field.text())

        def _hint(self):
            """Offer what can stand at the cursor: names, signs, words; examples in an empty field; close names after a mistake."""
            if self.model is None or not self.field.hasFocus():
                self.hints.hide()
                return
            text = self.field.text()
            rows, start, end = self._spoken_rows(text) if self._error else [], 0, 0
            if self._error and not rows:
                for a, b, name, near in conditions.fixes(self.model, text):
                    if a < self.field.cursorPosition() <= b and conditions.complete(self.model, text, self.field.cursorPosition())[2]:
                        continue                                 # still being typed: names that begin like this are offered
                    rows += [{"title": "%s → %s" % (name, key), "insert": key, "whole": text[:a] + key + text[b:], "unit": "", "low": None, "high": None, "meaning": "",
                              "kind": "fix"} for key in near]
            start, end, found = conditions.complete(self.model, text, self.field.cursorPosition())
            if not rows and not (found and found[0]["kind"] == "between" and start == end and text[:start][-1:].strip()):      # "and" only after a space
                rows = found
            if not text.strip():
                rows = [{"title": e, "insert": e, "whole": e, "unit": "", "low": None, "high": None, "meaning": "", "kind": "example"}
                        for e in conditions.examples(self.model)] + rows
            self.hints.offer(self.field, start, end, rows)

        def _spoken_rows(self, text):
            """Plain words in the field: how they are read, and how many regions remain. Nothing is used before the person takes it."""
            if not spoken.looks_spoken(text):
                return []
            found, rows = spoken.read(self.model, text), []
            for where in [found.where] if found.sure else found.choices:
                try:
                    condition = conditions.Condition(where, self.model.names)
                    left = int(np.count_nonzero(condition.test(self.model.value, self.model.count, self.model.numbers)))
                except ValueError:
                    continue
                title = "%s:  %s    (%s)" % (word("read as"), where, word("remain short").format(left, self.model.count))
                rows.append({"title": title, "insert": where, "whole": where, "unit": "", "low": None, "high": None, "meaning": "", "kind": "example"})
            if found.sure and found.guesses:
                self.status.emit("%s: %s" % (", ".join(dict.fromkeys(word(k) for k, _, _ in found.guesses)), word("guessed border")))
            elif found.problems and (rows or found.problems[0][0] != "ask word"):
                self.status.emit(spoken.reason(found.problems[0]))
            return rows

        def _take_hint(self, start, end, text):
            old = self.field.text()
            new = old[:start] + text if end >= 0 else text
            self.field.setText(new + (old[end:] if end >= 0 else ""))
            self.field.setCursorPosition(len(new))
            self.field.setFocus(Qt.FocusReason.OtherFocusReason)
            self._typed(self.field.text())

        def _shut_closer(self, key):
            """One that was open before the two clicks stays."""
            if self._just_opened == key:
                self.closer.hide()
                self.table.setFocus()

        _just_opened = None

        def _open_closer(self, key, x, y):
            self._just_opened = key if self.closer.isHidden() or self.closer.key != key else None
            corner = self.table.mapTo(self, QtCore.QPoint(x, y))
            self.closer.open(key, corner.x(), corner.y())

        def _only_like(self, key, row, how):
            try:
                self.put(conditions.cell_text(self.model, key, row, how))
            except ValueError as exc:
                self.said.emit(str(exc))

        def mark_samples(self, keep):
            """Mark the selected regions as samples: ``True`` to keep, ``False`` to drop, ``None`` takes the marks away (of all, when none is selected).
            A second time the same mark takes it away."""
            model = self.model
            numbers = model.numbers[model.selected].tolist()
            if keep is None:
                for n in numbers or list(model.samples):
                    model.samples.pop(n, None)
            elif not numbers:
                self.said.emit(word("select first"))
                return
            elif all(model.samples.get(n) is keep for n in numbers):
                for n in numbers:
                    del model.samples[n]
            else:
                model.samples.update(dict.fromkeys(numbers, keep))
            model.revision += 1                                  # marked as bad: no longer unknown, so another colour
            self._refresh()

        def names_dialog(self):
            dialog = QtWidgets.QFileDialog(self.window(), word("Save as a page to print…").rstrip("…"), "names.html", "HTML (*.html)")
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("html")
            dialog.fileSelected.connect(self.save_names)
            self.dialog = dialog
            dialog.open()

        def save_names(self, path):
            """The list of names as a page to print."""
            try:
                with open(path, "w", encoding="utf-8") as file:
                    file.write(conditions.names_table(self._need(), "html"))
            except OSError as exc:
                self.said.emit(word("not saved: %s") % exc)
            else:
                self.said.emit(word("saved: %s") % os.path.basename(path))

        def _mark_field(self, wrong):
            style = studio_theme.fill("QLineEdit {{ border: 1px solid {err}; }}") if wrong else ""
            if self.field.styleSheet() != style:
                self.field.setStyleSheet(style)

        def _show_condition(self):
            text = str(self.model.condition)
            if self.field.text() != text:
                self.field.setText(text)
                self.field.setCursorPosition(0)
            self._error = ""
            self._mark_field(False)

        def _ranged(self, key, low, high, limits):
            try:
                if limits:
                    self.model.set_limit(key, low, high)
                else:
                    self.model.set_range(key, low, high)
                    self._show_condition()
            except ValueError as exc:
                self.said.emit(str(exc))
                return
            self._refresh()
            if not limits:
                self.condition_changed.emit(str(self.model.condition))

        def _put_back(self, held):
            """A drag was given up: the condition, the limits and the rows of the board as they were."""
            try:
                self.model.put_back(held)
            except ValueError as exc:                            # the table has other columns by now
                self.said.emit(str(exc))
                return
            self._show_condition()
            self._refresh()
            self.condition_changed.emit(str(self.model.condition))

        def _row_clicked(self, row, how):
            def act():
                if how.startswith("span"):
                    self.model.select_span(row, "add" if how == "span-add" else "set")
                else:
                    self.model.select_rows([row], how)
                self.table.reveal(row)
                if self.model.selected[row]:
                    self.canvas.look(row)
            self._chosen(act)

        def look(self, row):
            def act():
                self.model.select_rows([row])
                self.canvas.look(row)
                self.table.reveal(row)
            self._chosen(act)

        def _picture_clicked(self, x, y, how, scale=None):
            def act():
                row = self.model.pick(x, y, how=how, near=4 / (scale or max(self.canvas.scale, 1e-9)))      # the hand may move a little between two clicks
                if row >= 0:
                    self.table.reveal(row)
            self._chosen(act)

        def _chosen(self, act):
            act()
            self.model.by_person = bool(self.model.selected.any())
            self._refresh()
            self.selected.emit(self.model.numbers[self.model.selected].tolist())

        def _to_field(self):
            self.field.setFocus(Qt.FocusReason.ShortcutFocusReason)
            self.field.selectAll()

        def eventFilter(self, thing, event):
            if thing is self.field:
                if event.type() == QtCore.QEvent.Type.KeyPress and self.hints.key(event):
                    return True
                if event.type() == QtCore.QEvent.Type.KeyPress and event.key() == Key.Key_Down and not self.hints.isVisible():
                    self._hint()
                    return True
                if event.type() == QtCore.QEvent.Type.MouseButtonRelease and not self.field.text().strip():
                    self._hint()
                if event.type() == QtCore.QEvent.Type.FocusOut:
                    self.hints.hide()
                if event.type() == QtCore.QEvent.Type.ShortcutOverride and event.key() == Key.Key_Escape and self.hints.isVisible():
                    event.accept()
                    return True
                if event.type() == QtCore.QEvent.Type.ShortcutOverride and event.key() in (Key.Key_Left, Key.Key_Right):
                    event.accept()                               # the cursor in the text, not the next result of the window
                    return True
                if event.type() == QtCore.QEvent.Type.KeyPress and event.key() in (Key.Key_Escape, Key.Key_Return, Key.Key_Enter):
                    if self._error and event.key() != Key.Key_Escape and self.field.text().strip():
                        rows = self._spoken_rows(self.field.text())
                        if len(rows) == 1:                       # read in one way: Enter takes it, and the field shows the condition
                            self._take_hint(0, -1, rows[0]["whole"])
                        return True                              # not complete: the person stays in the field
                    if self.model is not None:
                        self._show_condition()
                        self._say_where()
                    self.table.setFocus(Qt.FocusReason.OtherFocusReason)
                    return True
            return super().eventFilter(thing, event)

        # -- columns and limits ----------------------------------------------------------------------------- #
        def _meant_column(self):
            key, self.table.meant = self.table.meant, ""
            return key if self.model is not None and key in self.model.columns else ""

        def columns_menu(self):
            menu, model = QtWidgets.QMenu(self), self.model
            sets = {n: [k for k in SETS[n] if k in model.keys] for n in SETS}
            for name, keys in sets.items():
                if keys:
                    action = menu.addAction(word("greys" if name == "grey" else name), lambda n=name: self._do("columns %s" % n))
                    action.setCheckable(True)
                    action.setChecked(model.columns == keys)
            menu.addSeparator()
            for name, keys in sorted(fullseye_view_choice.choices()["sets"].items()):          # those that the person has named
                keys = [k for k in keys if k in model.keys]
                if keys:
                    action = menu.addAction(name, lambda k=keys: self.choose_columns(k))
                    action.setCheckable(True)
                    action.setChecked(model.columns == keys)
            menu.addSeparator()
            for name in ("shape", "position", "grey", "moments"):
                if sets[name]:
                    part = menu.addMenu(word("greys" if name == "grey" else name) + "…")
                    for key in sets[name]:
                        action = part.addAction(" ".join(filter(None, (word(key), self.table.unit(key)))), lambda k=key: self._toggle_column(k))
                        action.setCheckable(True)
                        action.setChecked(key in model.columns)
            return menu

        def _toggle_column(self, key):
            self.model.toggle_column(key)
            self.choose_columns(self.model.columns)

        def choose_columns(self, keys):
            """The person wants these features, in this order: now, for the next result and in the next window."""
            self.model.set_columns(keys)
            self.model.columns_by_person = True
            fullseye_view_choice.keep(columns=list(self.model.columns))
            self._refresh()

        def first_columns(self):
            """Back to the initial form."""
            self.model.set_columns("overview")
            self.model.columns_by_person = False
            fullseye_view_choice.keep(columns=[])
            self._refresh()

        def choose_dialog(self):
            """The panel with all features. The window goes on beside it."""
            self.chooser = fullseye_view_choice.panel(QtWidgets, QtCore, self)
            self.chooser.show()

        def limits_dialog(self):
            """The limits as text. No nested event loop: the agent may close the window meanwhile."""
            dialog = QtWidgets.QInputDialog(self.window())
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.setWindowTitle(word("Limits…").rstrip("…"))
            dialog.setLabelText(word("limits help"))
            dialog.setTextValue(self.model.limits_text())
            dialog.textValueSelected.connect(lambda text: self.model is not None and self._do("limits %s" % text))
            self.dialog = dialog
            dialog.open()

        def save_dialog(self):
            """Ask for a file name without blocking the viewer."""
            dialog = QtWidgets.QFileDialog(self.window(), word("Save…").rstrip("…"), os.path.splitext(self.file_name)[0] + ".csv",
                                           "CSV (*.csv);;TSV (*.tsv);;JSON (*.json);;PNG (*.png)")
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("csv")
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.fileSelected.connect(self._save_and_say)
            self.dialog = dialog
            dialog.open()

        LONG = 50_000                                            # so many rows are written beside the window, which goes on

        def _apart(self, make, done, failed):
            """Do *make(model)* in another thread, then *done(result)* here. Esc gives it up."""
            self.give_up()
            state = {"share": 0.0, "stop": False}

            def stop(share):
                state["share"] = share
                time.sleep(0.001)                                # the window gets its turn
                if state["stop"]:
                    raise InterruptedError(word("given up"))

            def run():
                try:
                    state["result"] = make(model)
                except Exception as exc:                         # noqa: BLE001 - told below
                    state["error"] = exc

            def look():
                if thread.is_alive():
                    self.said.emit(word("working: %d %% (Esc gives up)") % (100 * state["share"]))
                    return
                clock.stop()
                clock.deleteLater()
                if self._job is state:
                    self._job = None
                self.failing = "error" in state                  # the window offers the suggestion box beside what failed
                try:
                    failed(state["error"]) if self.failing else done(state["result"])
                finally:
                    self.failing = False
            model, thread, clock = self.model.apart(stop), threading.Thread(target=run, daemon=True), QtCore.QTimer(self)
            clock.timeout.connect(look)
            self._job = state
            thread.start()
            clock.start(100)
            look()

        _job = None

        def keyPressEvent(self, event):
            if event.key() == Key.Key_Escape and self.give_up():
                return
            super().keyPressEvent(event)

        def give_up(self):
            """Stop writing a long table. False when nothing is being written."""
            job, self._job = self._job, None
            if job is not None:
                job["stop"] = True
            return job is not None

        def _copy_and_say(self, what):
            if what in ("rows", "csv", "csv_all", "json") and self.model is not None and self.model.count > self.LONG:
                self._apart(lambda model: self._text_of(what, model), lambda text: (self._to_clipboard(what, text), self.said.emit(word("copied"))),
                            lambda exc: self.said.emit(word("not copied: %s") % (str(exc) or type(exc).__name__)))
                return
            try:
                self.said.emit(self.copy(what))
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(word("not copied: %s") % (str(exc) or type(exc).__name__))

        def _save_and_say(self, path):
            if self.model is not None and self.model.count > self.LONG and not str(path).lower().endswith(".png"):
                self._apart(lambda model: model.save(path), lambda _: self.said.emit(word("saved: %s") % os.path.basename(path)),
                            lambda exc: self.said.emit(word("not saved: %s") % (str(exc) or type(exc).__name__)))
                return
            try:
                self.save(path)
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(word("not saved: %s") % (str(exc) or type(exc).__name__))
            else:
                self.said.emit(word("saved: %s") % os.path.basename(path))

        # -- layout and lines --------------------------------------------------------------------------------- #
        def _is_below(self):
            return self.split.orientation() == Qt.Orientation.Vertical

        def _direct(self):
            """Table beside the picture in a wide window, below it in a high one, or where it was asked to be."""
            wish = self.model.layout if self.model is not None else "auto"
            width, height = self.width(), self.height() - self.bar.sizeHint().height()
            side = wish == "side" or wish == "auto" and width >= 1.2 * height
            way = Qt.Orientation.Horizontal if side else Qt.Orientation.Vertical
            if self.split.orientation() != way:
                self.split.setOrientation(way)
            share, total = self._share.get(way, 0.40 if side and width < 600 else 0.45), max(2, width if side else height)
            self.split.setSizes([round(total * share), total - round(total * share)])

        def _split_moved(self, *_):
            sizes = self.split.sizes()
            self._share[self.split.orientation()] = sizes[0] / max(1, sum(sizes))

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self._direct()
            self.hints.hide()
            self.closer.hide()
            self._place_names()
            for name in ("names", "board"):                      # words on the buttons where there is room for them
                self.buttons[name].setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if self.width() >= 640 else Qt.ToolButtonStyle.ToolButtonIconOnly)
            if self.model is not None:
                self._show_counts()

        def leave_corner(self, width):
            """The window has something of this width at the top right: the count of the regions stood below it."""
            row, margins = self.bar.layout(), (6, 4, 8 + width, 4)
            if row.contentsMargins() != QtCore.QMargins(*margins):
                row.setContentsMargins(*margins)

        def _show_counts(self):
            model = self.model
            counts = model.counts()
            text = word("%s of %s") % (counts["passing"], counts["regions"])
            if model.known:
                text += "   ·   " + word("unknown regions").format(n=int(model.unknown.sum()))
            if model.limits and self.width() >= 720:
                text += "   ·   " + word("%s pass, %s fail") % (counts["regions"] - counts["failed_limits"], counts["failed_limits"])
            self.count.setText(text)

        def _refresh(self):
            """Draw what has changed in the model."""
            touch, rule = self.model.rule == "touch", self.actions_by_name["rule"]
            text = word("Rectangle: also regions that it touches" if touch else "Rectangle: whole regions only")
            if rule.text() != text or not rule.property("words"):
                rule.setText(text)
                rule.setIcon(icon(QtGui, QtCore, "touch" if touch else "whole"))
                rule.setToolTip("%s (T)\n%s" % (text, word("Changes what a rectangle takes")))
            rule.setIconText(word("Touching" if touch else "Whole"))
            for name, title, now, words in (("numbers", "Numbers in the picture", self.model.show_numbers, NUMBER_WORDS),
                                            ("regions", "Regions in the picture", self.model.drawn, DRAWN_WORDS)):
                action = self.actions_by_name[name]              # the state in words, on the button and in the menu
                action.setText("%s: %s" % (word(title), word(words[now])))
                action.setIconText(word(words[now]))
                action.setToolTip("%s (%s)\n%s" % (action.text(), action.shortcut().toString(), " → ".join(word(w) for w in words.values())))
            self.actions_by_name["unselect"].setEnabled(bool(self.model.selected.any()))
            for name, on in (("only", self.model.only is True), ("only_selected", self.model.only == "selected"), ("gather", self.model.gather), ("hold", self.model.hold), ("below", self._is_below()),
                             ("board", self.board_open), ("names", self.names_open), ("head_names", self.table.keys_shown)):
                self.actions_by_name[name].setChecked(on)
            self._show_counts()
            self.board.sync()
            self.names.fill(False)
            self.closer.sync()
            self.table.refresh()
            self.canvas.update()
            if self.link is not None:
                self.link.update()
            self._say_where()

        def _over_column(self, key):
            if self.model is None or self._error:
                return
            if key in self.model.keys:
                self.status.emit("%s   ·   %s" % (word("in a condition: {name}").format(name="%s (%s)" % (key, word(key))), word("head help")))
            else:
                self._say_where()

        def _say_where(self):
            """The line at the foot of the window: pixel and region under the mouse first, a narrow window cuts it at the end."""
            model, cursor, parts = self.model, self.canvas.cursor, []
            if model is None:
                return
            if self._error:
                self.status.emit(self._error)
                return
            if cursor is not None:
                parts.append("x=%d, y=%d%s" % (*cursor, ": " + self._pixel(*cursor) if model.picture is not None else ""))
                hits, last = model.hits(*cursor), model.picked
                row = hits[0] if hits else -1
                if hits and last is not None and hits == last["hits"]:
                    row = hits[last["place"]]
                if row >= 0:
                    name = "%s %d" % (word("region"), model.numbers[row])
                    if len(hits) > 1:
                        name = word("Region {number} ({place} of {all} here)").format(number=model.numbers[row], place=hits.index(row) + 1, all=len(hits))
                    key = model.columns[0]
                    parts.append(" ".join(filter(None, ("%s: %s" % (name, word(key)),
                                                        model.text(key, float(model.shown(key)[row])), self.table.unit(key).strip("[]")))))
            if self.canvas.dense and model.count:
                parts.append(word("outlines appear when zoomed in"))
            self.canvas.numbers()
            drawn, all_ = self.canvas.left_out
            parts += [word("{n} without {name}").format(n=n, name=word(k)) for k, n in model.without_value()]
            if model.show_numbers != "off" and drawn < all_:
                parts.append(word("numbers: {drawn} of {all}").format(drawn=drawn, all=all_))
            chosen = int(model.selected.sum())
            if chosen or model.frame is not None:                # "0 selected" after a rectangle that meets nothing
                parts.append(word("%s selected") % chosen)
            for key, down in filter(None, (model.sorting, model.then)):
                if key in model.keys and key not in model.columns:       # its arrow cannot be seen
                    parts.append(word("sorted by {name}, which is hidden").format(name=word(key) + (" ▼" if down else " ▲")))
            if model.hold:
                parts.append(word("condition held"))
            if model.set_aside:
                parts.append(word("other things than {name}, removed: {what}").format(name=model.set_aside[0], what=", ".join(word("lost " + k) for k in model.set_aside[1])))
            parts += ["%d × %d" % (model.shape[1], model.shape[0]), percent(self.canvas.pixel_scale()), *model.dropped]
            self.status.emit("   ·   ".join(parts))
            self.view_changed.emit()

        def _pixel(self, x, y):
            number = self.model.picture[y, x]
            whole = self.model.picture.dtype.kind in "ui"
            texts = ["%d" % v if whole else "%.5g" % float(v) for v in np.atleast_1d(number)]
            return texts[0] if len(texts) == 1 else "(%s)" % ", ".join(texts)

    return FeaturePane
