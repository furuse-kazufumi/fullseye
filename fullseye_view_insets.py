# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The small windows of ``fullseye_view_insets_model`` in the picture window: painting, mouse and keys, and the notes of an inset that has a large window.

Qt is handed in by the caller. An inset and its large window are two views of one model: what is changed in one is changed in both, while zoom, position and
size belong to each view. The insets are painted and are no widgets of Qt, so they are in every copy of the window, at whole pixels of the screen.
"""
from __future__ import annotations

import numpy as np

import studio_theme
import fullseye_view_guide as guide
import fullseye_view_tips as tips
from fullseye_view_chart_draw import Scene, paint, qt_width
from fullseye_view_insets_model import BUTTONS, Look, View, panel
from fullseye_view_insets_words import tr
from fullseye_view_paint import _guard_paint

LARGER = 1.25                                                    # the letters of the notes in a large window
_classes = {}


def parts(QtWidgets, QtGui, QtCore):
    """``(Layer, Notes)``, built once per process."""
    if _classes:
        return _classes["layer"], _classes["notes"]
    Qt, Type = QtCore.Qt, QtCore.QEvent.Type

    MORE = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier

    def draw(scene, painter, font):
        """``paint``, but enlarged pixels without smooth edges: with them the last row can differ by one grey level."""
        run = Scene(*scene.size)
        for shape in scene:
            if shape[0] != "image" or shape[6]:
                run.append(shape)
                continue
            paint(run, painter, QtGui, QtCore, font)
            run.clear()
            _kind, x, y, w, h, pixels, _smooth = shape
            image = QtGui.QImage(pixels.data, pixels.shape[1], pixels.shape[0], pixels.strides[0], QtGui.QImage.Format.Format_RGBA8888)
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, False)
            painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, False)
            painter.drawImage(QtCore.QRectF(x, y, w, h), image)
        paint(run, painter, QtGui, QtCore, font)

    class Letters:
        """Measures texts in the font of a widget."""

        def __init__(self, widget):
            self.widget, self.key, self.measure = widget, None, None

        def look(self, cut, scale=1.0):
            font = self.widget.font()
            if font.key() != self.key:
                self.key, self.measure, self.size = font.key(), qt_width(font, QtGui), QtGui.QFontInfo(font).pixelSize()
            return Look(self.measure, cut, studio_theme.colour, max(9, round(self.size * scale)))

    class Layer(QtCore.QObject):
        """Between a canvas and its insets: an event filter, and what the canvas calls at the end of its painting."""

        wanted = QtCore.Signal(int)                              # an inset shall have a window of its own

        full = QtCore.Signal(int)                                # an inset shall fill the window of the picture; 0: back to the picture

        used = QtCore.Signal()                                   # the person has taken the picture in hand

        def __init__(self, canvas):
            super().__init__(canvas)
            self.canvas, self.insets, self.only = canvas, None, None      # only: this window shows one inset (a dict), large
            self.letters = Letters(canvas)
            self.over, self.lit, self.focus, self.held = None, None, None, None
            self.quiet = QtCore.QTimer(self, singleShot=True, interval=350)
            self.quiet.timeout.connect(self.mend)
            canvas.viewport().installEventFilter(self)
            canvas.view_changed.connect(self.moved)
            tips.watch(canvas.viewport(), lambda _point: tips.in_scene(self.insets.draw(self.view(), self.look()), self.look().measure) if self.there() else [], hint=self.hint)

        def hint(self, point):
            """Over the title line of a small window: how to move and open it. Its content tells values and has no hint."""
            if not self.there() or self.over is None:
                return None
            for inset, _made, box, _tip in self.insets.laid(self.view(), self.look()):
                place = self.insets.bar(inset, box, self.view(), self.look())[0]
                if inset["number"] == self.over and self.lit is None and place[0] <= point.x() <= place[2] and place[1] <= point.y() <= place[3]:
                    return QtCore.QRectF(place[0], place[1], place[2] - place[0], place[3] - place[1]), guide.hint("insets", "on inset", None)
            return None

        # -- what there is ------------------------------------------------------------- #
        within = False                                           # the one that is shown alone fills the window of its own picture

        def use(self, insets, only=None):
            if insets is not self.insets:
                self.over = self.lit = self.focus = self.held = None
            self.insets, self.only = insets, only
            if only is None and insets is not None:
                insets.small_picture = self.small

        def there(self):
            return self.canvas.picture is not None and self.insets is not None and self.only is None and bool(self.insets.all) and "insets" not in self.canvas.hidden

        def view(self):
            canvas, m = self.canvas, self.canvas.viewportTransform()
            size = canvas.viewport().size()
            return View((size.width(), size.height()), (m.m11(), m.m12(), m.m21(), m.m22(), m.dx(), m.dy()), canvas.devicePixelRatioF(),
                        (canvas.picture.width, canvas.picture.height))

        def cut(self, x, y, w, h):
            """The pixels as the window shows them: with its brightness and its false colours."""
            image = self.canvas.picture.levels[0].copy(x, y, w, h).convertToFormat(QtGui.QImage.Format.Format_RGBA8888)
            return np.frombuffer(image.constBits(), np.uint8).reshape(h, image.bytesPerLine())[:, :4 * w].reshape(h, w, 4).copy()

        def small(self):
            """The whole picture as it is seen, with sides of some hundred pixels."""
            picture = self.canvas.picture
            if picture is None:                                  # the window with the whole picture is closed; one with a small window goes on
                return None
            image = picture.level(min(1.0, 300 / max(picture.width, picture.height))).convertToFormat(QtGui.QImage.Format.Format_RGBA8888)
            w, h = image.width(), image.height()
            return np.frombuffer(image.constBits(), np.uint8).reshape(h, image.bytesPerLine())[:, :4 * w].reshape(h, w, 4).copy()

        def look(self):
            return self.letters.look(self.cut)

        # -- painting ------------------------------------------------------------------ #
        def paint(self, painter):
            """With a painter in the coordinates of the viewport."""
            canvas = self.canvas
            if canvas.picture is None or "insets" in canvas.hidden:
                return
            if self.only is not None:
                draw(self.insets.lines(self.view(), self.look(), self.only), painter, canvas.font())
            elif self.there():
                view, look = self.view(), self.look()
                draw(self.insets.lines(view, look), painter, canvas.font())
                there = painter.deviceTransform()                # at 150 % a viewport may begin in the middle of a pixel of the screen
                painter.translate((round(there.dx()) - there.dx()) / view.ratio, (round(there.dy()) - there.dy()) / view.ratio)
                named = None if self.plain or self.held and self.held["part"] == "size" else self.over or self.focus
                draw(self.insets.panels(view, look, (named, self.lit) if named else None), painter, canvas.font())
                if not self.plain:
                    draw(self.insets.hidden_note(view, look), painter, canvas.font())

        plain = False                                            # while a copy is made: no title, no button

        # -- the view has moved ---------------------------------------------------------- #
        def moved(self):
            if self.there():
                self.quiet.start()

        def mend(self):
            """The picture has come to rest: who hides the place of a line now goes elsewhere, all others stay."""
            if self.there() and self.held is None and self.canvas._press is None:
                if self.insets.mend(self.view(), self.look()):
                    self.canvas.viewport().update()

        # -- the mouse ------------------------------------------------------------------- #
        def eventFilter(self, _thing, event):
            sort = event.type()
            if sort in (Type.MouseButtonPress, Type.Wheel):
                self.used.emit()
            if sort == Type.Leave:
                self.hover(None, None)
            self.region(sort, event)
            if sort not in (Type.MouseButtonPress, Type.MouseMove, Type.MouseButtonRelease, Type.MouseButtonDblClick, Type.Wheel) or not self.there():
                return False
            view, look, at = self.view(), self.look(), event.position()
            x, y = at.x(), at.y()
            if self.held is not None:
                if sort == Type.MouseMove:
                    self.drag(view, look, x, y)
                elif sort == Type.MouseButtonRelease:
                    if self.held["part"] == "body" and not self.held["went"]:          # a click, not a movement: on a point of a chart
                        self.pick(view, look, x, y, event.modifiers())
                    self.drop()
                return True
            if self.canvas._press is not None:                   # the picture itself is being dragged
                return False
            met = self.insets.touched(view, look, x, y, self.over or self.focus)
            if sort == Type.Wheel:
                return met is not None                           # over an inset the wheel does not change the picture below it
            aim = None if met else self.insets.hit(view, look, x, y)
            if sort == Type.MouseMove:
                self.hover(*(met or (None, None)))
                if met or aim is not None:
                    self.canvas._at = None                       # no value of a pixel that is hidden
                    self.canvas._find()
                    self.canvas.viewport().setCursor(Qt.CursorShape.SizeFDiagCursor if met and met[1] == "size" else Qt.CursorShape.PointingHandCursor
                                                     if aim or met and met[1] != "body" else Qt.CursorShape.SizeAllCursor)
                    self.canvas.viewport().setToolTip(self.tip(met) or "\n".join((self.chart_at(met, view, look, x, y) or ("", (), ()))[2]) if met else "")
                    return True
                self.canvas.viewport().setToolTip("")
                return False
            if sort == Type.MouseButtonPress:
                self.set_focus(met[0] if met else aim or None)
                if event.button() == Qt.MouseButton.LeftButton and met:
                    self.press(met, view, look, x, y)
                elif aim and event.button() == Qt.MouseButton.LeftButton:
                    self.aim(aim)
                return met is not None or aim is not None
            if sort == Type.MouseButtonDblClick and met and event.button() == Qt.MouseButton.LeftButton and met[1] == "body":
                self.held = None
                self.wanted.emit(met[0])
            return met is not None or aim is not None

        def chart_at(self, met, view, look, x, y):
            """What :meth:`Insets.chart_at` finds in the inset *met*, ``(number, part)``; ``None`` also under its title."""
            if met[1] != "body":
                return None
            made, box = next((p, box) for inset, p, box, _t in self.insets.laid(view, look) if inset["number"] == met[0])
            return self.insets.chart_at(made, x - box[0], y - box[1])

        def pick(self, view, look, x, y, keys):
            found = self.chart_at((self.held["number"], "body"), view, look, x, y)
            if found:
                self.insets.choose(found[0], found[1], "turn" if keys & MORE else "set")

        def region(self, sort, event):
            """A click without a movement on a region of the picture selects its point in the charts. The event goes on to the picture."""
            if self.insets is None or "insets" in self.canvas.hidden or self.canvas.picture is None or sort not in (Type.MouseButtonPress, Type.MouseButtonRelease):
                return
            at = event.position()
            if sort == Type.MouseButtonPress:
                over = self.there() and self.insets.touched(self.view(), self.look(), at.x(), at.y(), self.over or self.focus)
                self.down = at if event.button() == Qt.MouseButton.LeftButton and not over else None
            elif self.down is not None:
                way, self.down = at - self.down, None
                if abs(way.x()) + abs(way.y()) < 4:
                    spot = self.canvas.mapToScene(at.toPoint())
                    self.insets.region_at(int(np.floor(spot.x())), int(np.floor(spot.y())), "turn" if event.modifiers() & MORE else "set", self.only)

        down = None

        def tip(self, met):
            number, part = met
            if part == "window":
                return tr("Bring its window to the front" if number in self.insets.views else "Open in a window of its own")
            if part == "full":
                return tr("Fill this window")
            if part == "fold":
                return tr("Unfold" if self.insets.all[self.insets.find(number)]["folded"] else "Fold")
            return tr("Remove (Ctrl+Z brings it back)") if part == "close" else ""

        def hover(self, number, part):
            lit = part if part in BUTTONS else None
            if (number, lit) != (self.over, self.lit):
                self.over, self.lit = number, lit
                self.canvas.viewport().update()

        def set_focus(self, number):
            if number != self.focus:
                self.focus = number
                self.canvas.viewport().update()
            if number:
                self.canvas.setFocus(Qt.FocusReason.MouseFocusReason)

        def aim(self, number):
            """The number at a target, or a line of the list."""
            if self.insets.all[self.insets.find(number)]["listed"]:
                self.insets.first(number)
            elif number in self.insets.views:
                self.wanted.emit(number)

        def press(self, met, view, look, x, y):
            number, part = met
            if part in BUTTONS:
                self.do(part, number)
                return
            box = next(box for inset, _p, box, _t in self.insets.laid(view, look) if inset["number"] == number)
            self.held = {"number": number, "part": part, "from": (x, y), "box": box, "went": False}

        def drag(self, view, look, x, y):
            held = self.held
            dx, dy = x - held["from"][0], y - held["from"][1]
            if not held["went"]:
                if abs(dx) + abs(dy) <= 4:
                    return
                held["went"] = True
                self.insets.keep()
            box, number = held["box"], held["number"]
            inset = self.insets.all[self.insets.find(number)]
            if held["part"] == "size":
                self.insets.put(number, width=max(60.0, min(view.size[0] - 24.0, box[2] - box[0] + dx)), own=True, tip=None)
                corner = box[:2]
            else:
                corner = box[0] + dx, box[1] + dy
            inset = self.insets.all[self.insets.find(number)]
            size = self.insets.panel(inset, view, look).scene.size
            self.insets.put(number, spot=self.insets.spot(view, size, corner), own=True, tip=None)

        def drop(self):
            self.held = None

        def do(self, what, number):
            """What a button, a key and the menu do."""
            if what == "window":
                self.wanted.emit(number)
            elif what == "full":
                self.full.emit(number)
            elif what == "fold":
                self.insets.change(number, folded=not self.insets.all[self.insets.find(number)]["folded"])
            elif what == "close":
                self.over = self.focus = None
                self.insets.remove(number)
            elif what == "hide":
                self.over = self.focus = None
                self.insets.hide([number])
            elif what == "only":
                self.insets.alone(number)
            elif what == "undo":
                self.insets.undo()

        def key(self, event):
            """True when the key was meant for an inset."""
            if self.within and event.key() == Qt.Key.Key_Escape:
                self.full.emit(0)
                return True
            if self.insets is None or self.only is not None or "insets" in self.canvas.hidden:
                return False
            key, ctrl = event.key(), event.modifiers() & Qt.KeyboardModifier.ControlModifier
            if key == Qt.Key.Key_Z and ctrl:
                return self.insets.undo()
            focused = any(i["number"] == self.focus for i in self.insets.seen)
            if key == Qt.Key.Key_H and ctrl and event.modifiers() & Qt.KeyboardModifier.ShiftModifier:                     # all, and else only this one
                if len(self.insets.seen) < len(self.insets.all):
                    self.insets.show()
                elif focused:
                    self.do("only", self.focus)
                return bool(self.insets.all)
            if self.there() and key == Qt.Key.Key_F6:            # the next inset; after the last one the picture
                numbers = [None] + [i["number"] for i in self.insets.seen if not i["listed"]]
                self.set_focus(numbers[(numbers.index(self.focus) + 1) % len(numbers)] if self.focus in numbers else numbers[-1])
                return True
            if not focused:
                return False
            if key == Qt.Key.Key_H and ctrl:
                self.do("hide", self.focus)
                return True
            if key == Qt.Key.Key_Escape:
                self.set_focus(None)
                return True
            names = {Qt.Key.Key_Return: "window", Qt.Key.Key_Enter: "window", Qt.Key.Key_Space: "fold", Qt.Key.Key_Delete: "close"}
            if ctrl and names.get(key) == "window":
                self.do("full", self.focus)
                return True
            if key in names:
                self.do(names[key], self.focus)
                return True
            ways = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
            if key in ways and not self.insets.all[self.insets.find(self.focus)]["listed"]:
                view, look = self.view(), self.look()
                self.press((self.focus, "body"), view, look, 0, 0)
                self.drag(view, look, 10 * ways[key][0], 10 * ways[key][1])
                self.drop()
                return True
            return False

        def menu(self, parent):
            """Actions for the menu of the right mouse button: about the inset in focus, then about all."""
            if self.within:
                action = QtGui.QAction(tr("Back to the picture"), parent)
                action.setObjectName("inset_back")
                action.triggered.connect(lambda _on=False: self.full.emit(0))
                return [action]
            if self.insets is None or self.only is not None or not (self.insets.all or self.insets.past):
                return []
            done = []

            def add(name, text, run):
                action = QtGui.QAction(text, parent)
                action.setObjectName("inset_" + name)
                action.triggered.connect(lambda _on=False: run())
                done.append(action)
            number = self.focus if any(i["number"] == self.focus for i in self.insets.seen) else None
            if number is not None:
                for name in BUTTONS:
                    add(name, "%s: %s" % (tr("Small window %d") % number, self.tip((number, name))), lambda n=name: self.do(n, number))
                add("hide", "%s: %s (Ctrl+H)" % (tr("Small window %d") % number, tr("Hide")), lambda: self.do("hide", number))
                if len(self.insets.seen) > 1:
                    add("only", "%s: %s%s" % (tr("Small window %d") % number, tr("Hide all others"), " (Ctrl+Shift+H)" * (len(self.insets.seen) == len(self.insets.all))), lambda: self.do("only", number))
            if len(self.insets.seen) < len(self.insets.all):
                add("show_all", tr("Show all small windows") + " (Ctrl+Shift+H)", self.insets.show)
            if self.insets.past:
                add("undo", tr("Undo the last change of the small windows"), self.insets.undo)
            if self.insets.all:
                add("arrange", tr("Arrange the small windows"), self.insets.tidy)
            return done

    class Paper(QtWidgets.QWidget):
        """The blocks of an inset below each other, in a column that can be scrolled."""

        def __init__(self, notes):
            super().__init__(notes)
            self.notes, self.letters, self.made = notes, Letters(self), None
            tips.watch(self, lambda _point: tips.in_scene(self.made.scene, self.letters.look(None, LARGER).measure) if self.made else [])

        def lay(self, width):
            inset, ratio = self.notes.inset, self.devicePixelRatioF()
            high = (.8 * self.notes.viewport().height() + 40) / .55 if self.notes.alone else 4000        # an enlarged place and some lines below it
            view = View((width, high), (1, 0, 0, 1, 0, 0), ratio, (1, 1))
            self.made = panel(inset, view, self.letters.look(None, LARGER), titled=False, width=width) if inset is not None else None
            self.setFixedHeight(int(np.ceil(self.made.scene.size[1])) if self.made else 1)
            self.update()

        def mousePressEvent(self, event):
            """A click on a point of a chart, as in the small window."""
            insets = self.notes.parent().insets
            found = insets.chart_at(self.made, event.position().x(), event.position().y()) if self.made and insets is not None else None
            if found and event.button() == Qt.MouseButton.LeftButton:
                insets.choose(found[0], found[1], "turn" if event.modifiers() & MORE else "set")

        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self) as p:
                p.fillRect(self.rect(), QtGui.QColor(studio_theme.colour("bg1")))
                if self.made:
                    draw(self.made.scene, p, self.font())
                if self.notes.alone:                                 # the picture is hidden: this is the drawing that the window waits for
                    self.notes.parent().canvas.drawn.emit()

    class Notes(QtWidgets.QScrollArea):
        """Beside the picture in the large window of an inset: its numbers, texts and drawings."""

        def __init__(self, parent):
            super().__init__(parent)
            self.inset, self.alone, self.given = None, False, {}
            self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.setWidgetResizable(True)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setStyleSheet(studio_theme.fill("QScrollArea {{ background: {bg1}; border: none; border-left: 1px solid {line}; }}"))
            self.paper = Paper(self)
            self.setWidget(self.paper)
            self.hide()

        def show_inset(self, inset):
            """All but the enlarged pixels of the picture beside it. Those of another picture are here, with their name. When the inset shows only another
            picture, that one takes the whole window: the original beside it would pass for it. So does a chart that is about no single place."""
            self.given = inset or {}
            zooms = [b["zoom"] for b in inset["blocks"] if "zoom" in b] if inset else []
            self.alone = all(z.get("of") for z in zooms) if zooms else bool(inset) and inset["target"] is None and any("scene" in b or "image" in b for b in inset["blocks"])
            blocks = [{"zoom": dict(b["zoom"], factor=None)} if "zoom" in b else b for b in inset["blocks"] if "zoom" not in b or b["zoom"].get("of")] if inset else []
            self.inset = dict(inset, blocks=blocks) if blocks or inset and (inset.get("source") or inset.get("foreign")) else None
            self.parent().canvas.setVisible(not self.alone)
            self.setVisible(self.inset is not None)
            self.fit()

        def wish(self):
            """The width in which nothing has to be broken into lines."""
            if self.inset is None:
                return 0
            view = View((1000, 4000), (1, 0, 0, 1, 0, 0), self.devicePixelRatioF(), (1, 1))
            made = panel(dict(self.inset, width=None, folded=False), view, self.paper.letters.look(None, LARGER), titled=False)
            return int(np.ceil(made.scene.size[0])) + 4

        def fit(self):
            if self.inset is not None and self.alone:
                self.setMinimumWidth(0)
                self.setMaximumWidth(16777215)
                self.place()
            elif self.inset is not None:
                self.setFixedWidth(max(140, min(self.wish(), int(.45 * max(300, self.parent().width())))))
                self.place()

        placing = False

        def place(self):
            """Lay the paper, and decide here whether there is a scroll bar. Left to Qt, a paper that fits only beside the bar would bring the bar and
            lose it again without end: the narrow one is less high."""
            if self.placing:
                return
            self.placing = True
            try:
                bar, width = self.verticalScrollBar(), self.contentsRect().width()
                for policy, room in ((Qt.ScrollBarPolicy.ScrollBarAlwaysOff, width), (Qt.ScrollBarPolicy.ScrollBarAlwaysOn, width - bar.sizeHint().width())):
                    self.setVerticalScrollBarPolicy(policy)
                    self.paper.lay(max(100, room))
                    if self.paper.height() <= self.contentsRect().height():
                        break
            finally:
                self.placing = False

        def resizeEvent(self, event):
            super().resizeEvent(event)
            if self.inset is not None:
                self.place()

    _classes.update(layer=Layer, notes=Notes)
    return Layer, Notes
