# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Shows in the window itself what one can do there: a ring or an arrow at the real place, one thing at a time.

The steps are the rows of ``fullseye_view_guide`` (one table for the list, the tooltips and this). Here stands only where each of them is in a window now
(:data:`PLACES`, from the real parts; a step without a place is left out) and by what one sees that the person has done it (:data:`SIGNS`). The tour itself
changes nothing: no drag, no click and no choice comes from it. It lies over the content as a widget of its own, so no saved, copied or sent picture has it."""
import os

import fullseye_view_guide as guide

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
    return _in(canvas.viewport(), pane, seen)


def _drawing(pane):
    """The field between the axes of a chart."""
    scene = pane.canvas.scene
    scene = scene() if callable(scene) else scene
    fields = [s for s in scene or () if s[0] == "rect" and s[3] > 0.4 * pane.canvas.width()]
    if not fields:
        return None
    from PySide6 import QtCore
    _name, x, y, w, h = max(fields, key=lambda s: (s[3] * s[4] < 0.97 * pane.canvas.width() * pane.canvas.height(), s[3] * s[4]))[:5]
    return _in(pane.canvas, pane, QtCore.QRectF(x, y, w, h))


def _column(pane):
    found = pane.table.places()
    return found[0] if found else None


def _bars(pane):
    found = _column(pane)
    return _in(pane.table.viewport(), pane, pane.table.bars_of(*found[1:])) if found else None


def _row(pane, number=False):
    from PySide6 import QtCore
    table, found = pane.table, _column(pane)
    high = table.viewport().height() - table.foot - table.head
    if not found or not len(pane.model.order) or high < table.row_height:
        return None
    at = min(3, len(pane.model.order) - 1, int(high // table.row_height) - 1) * table.row_height + table.head
    return _in(table.viewport(), pane, QtCore.QRect(found[1] if number else 0, at, found[2] if number else table.viewport().width(), table.row_height))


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


def _across(rect, y=0.5, x0=0.3, x1=0.7):
    return None if rect is None else (_part(rect, x0, y), _part(rect, x1, y))


def _slanted(rect):
    return None if rect is None else (_part(rect, 0.3, 0.3), _part(rect, 0.62, 0.68))


def _spot(rect, x=0.5, y=0.5):
    return None if rect is None else (_part(rect, x, y),)


#: (kind, what): the place in the pane now: one point = a ring, two = an arrow from the first to the second, ``None`` = not there now.
PLACES = {
    ("picture", "area"): lambda p: _slanted(_picture(p)),
    ("picture", "line"): lambda p: _across(_picture(p), 0.35, 0.15, 0.8),
    ("picture", "zoom"): lambda p: _spot(_picture(p)),
    ("picture", "whole"): lambda p: _spot(_picture(p), 0.6, 0.6),
    ("picture", "point"): lambda p: _spot(_picture(p), 0.4, 0.4),
    ("picture", "own"): lambda p: _spot(_inset(p)),
    ("picture", "move"): lambda p: _across(_inset(p), 0.25, 0.3, 0.8),
    ("picture", "shown"): lambda p: (lambda r: r and (_part(r, 0.35, 0.03), _part(r, 0.35, 0.4)))(_colours(p)),
    ("picture", "full"): lambda p: _spot(_colours(p), 0.35),
    ("chart", "part"): lambda p: _across(_drawing(p)),
    ("chart", "zoom"): lambda p: _spot(_drawing(p)),
    ("chart", "all"): lambda p: _spot(_drawing(p)),
    ("plot", "points"): lambda p: _slanted(_drawing(p)),
    ("plot", "zoom"): lambda p: _spot(_drawing(p)),
    ("plot", "all"): lambda p: _spot(_drawing(p)),
    ("features", "range"): lambda p: _across(_bars(p), 0.5, 0.35, 0.95),
    ("features", "large"): lambda p: _spot(_bars(p), 0.4),
    ("features", "unrange"): lambda p: _spot(_bars(p), 0.4) if any(p.model.condition.span(k) is not None for k in p.model.columns) else None,
    ("features", "above"): lambda p: _spot(_row(p, True), 0.8),
    ("features", "region"): lambda p: _spot(_row(p), 0.35),
}


def _look(pane):
    view = pane.view()
    return repr({k: view[k] for k in sorted(view) if k in ("mode", "zoom", "scale", "range", "x", "y", "axis", "zoomed")}) if isinstance(view, dict) else repr(view)


#: what: what changes when the person has done it. Without one here: ``_look``, how the content lies in the window.
SIGNS = {
    "area": lambda p: getattr(p.canvas, "mark", None) if len(getattr(p.canvas, "mark", None) or ()) == 4 else None,
    "point": lambda p: getattr(p.canvas, "mark", None) if len(getattr(p.canvas, "mark", None) or ()) == 2 else None,
    "range": lambda p: repr([p.model.condition.span(k) for k in p.model.columns]),
    "unrange": lambda p: repr([p.model.condition.span(k) for k in p.model.columns]),
    "above": lambda p: repr([p.model.condition.span(k) for k in p.model.columns]),
    "large": lambda p: p.closer.isVisible(),
    "region": lambda p: repr(sorted(p.model.selected)) if hasattr(p.model, "selected") else repr(p.model.current),
    "part": lambda p: repr((p.model.range, p.model.hues, p.model.box)),
    "points": lambda p: repr(p.seen.chosen) if hasattr(p.seen, "chosen") else repr(getattr(p.seen, "selected", None)),
    "own": lambda p: repr(sorted(p.insets.views)),
    "move": lambda p: repr([i["at"] for i in p.insets.all]) if p.insets.all and "at" in p.insets.all[0] else repr([sorted(i.items(), key=str)[:3] for i in p.insets.all]),
    "shown": lambda p: repr(p.strip.how),
    "full": lambda p: repr(p.strip.how),
    "line": lambda p: None,
}


def steps(pane):
    """``[(what, title, how)]`` of what this window can show now, in the order of the list."""
    if pane is None or getattr(pane, "detail", None) is not None or getattr(getattr(pane, "layer", None), "within", False):
        return []                                                # a small window fills this one: other things are seen
    kind, insets, strip = pane.kind, getattr(pane, "insets", None), getattr(pane, "strip", None)
    table = guide.table(kind, getattr(pane, "lined", False), bool(insets is not None and insets.seen), _colours(pane) is not None if strip is not None else False)
    return [(what, guide.word(what), guide.way(how, place)) for what, how, place, _a in table if place_of(pane, what) is not None]


def place_of(pane, what):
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

        def paintEvent(self, _event):
            tour, place = self.tour, self.tour.place
            p = QtGui.QPainter(self)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            if not tour.trying:
                p.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 70))
            if place is None or tour.small:
                return
            p.setOpacity(0.35 if tour.trying else 1.0)
            one = place[0]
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
            size = p.fontMetrics().size(0, tour.short).toSizeF() + QtCore.QSizeF(18, 8)
            middle = one if len(place) == 1 else (place[0] + place[1]) / 2
            x, y = middle.x() - size.width() / 2, max(o.y() for o in place) + 24
            if y + size.height() > self.height() - 4:
                y = min(o.y() for o in place) - 24 - size.height()
            label = QtCore.QRectF(min(max(4.0, x), self.width() - size.width() - 4), y, size.width(), size.height())
            p.setPen(QtGui.QPen(QtGui.QColor(WHITE), 2))
            p.setBrush(QtGui.QColor(ORANGE))
            p.drawRoundedRect(label, 6, 6)
            p.setPen(QtGui.QColor("#1a1000"))
            p.drawText(label, int(Qt.AlignmentFlag.AlignCenter), tour.short)
            self.label = label

    class Tour(QtWidgets.QFrame):
        """The card with the words and the buttons; it owns the drawing."""
        gone = QtCore.Signal()

        def __init__(self, window, what=None):
            self.body = window.centralWidget()
            super().__init__(self.body)
            self.host, self.trying, self.small, self.place, self.short, self.done = window, False, False, None, "", set()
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
            row.addStretch(1)
            box.addLayout(row)
            self.clock = QtCore.QElapsedTimer()
            self.clock.start()
            self.timer = QtCore.QTimer(self, interval=40)
            self.timer.timeout.connect(self.tick)
            self.still = calm()
            self.steps = steps(window.pane)
            self.at = next((n for n, s in enumerate(self.steps) if s[0] == what), 0)
            self.body.installEventFilter(self)
            self.host.installEventFilter(self)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.drawing.show()
            self.drawing.raise_()
            self.show()
            self.raise_()
            self.setFocus()
            self.show_step()
            self.timer.start()

        def show_step(self):
            what, title, how = self.steps[self.at]
            self.trying, self.before = False, None
            self.title.setText(title)
            self.how.setText(how)
            self.short = how.split("(")[0].strip()
            self.count.setText("%d / %d%s" % (self.at + 1, len(self.steps), "  ✓" if what in self.done else ""))
            self.buttons["before"].setEnabled(self.at > 0)
            self.buttons["after"].setEnabled(self.at < len(self.steps) - 1)
            self.buttons["try"].setChecked(False)
            self.setAccessibleName("%s. %s" % (title, how))
            self.clock.restart()
            self.lay()

        def lay(self):
            """The place from the real parts, now; then the card where it covers it least."""
            pane = self.host.pane
            found = place_of(pane, self.steps[self.at][0])
            corner = pane.mapTo(self.body, QtCore.QPoint(0, 0))
            self.place = [QtCore.QPointF(x + corner.x(), y + corner.y()) for x, y in found] if found else None
            self.small = self.body.width() < SMALL[0] or self.body.height() < SMALL[1]
            self.drawing.setGeometry(self.body.rect())
            self.buttons["list"].setVisible(not self.small)      # room for the words of the others
            wide = min(self.body.width() - 12, max(300, self.minimumSizeHint().width()))
            self.setFixedWidth(wide)
            high = max(self.layout().heightForWidth(wide), self.layout().minimumSize().height())
            self.setFixedHeight(min(high, self.body.height() - 8))
            room, points = self.body.rect(), self.place or []
            spots = [QtCore.QRect(x, y, wide, self.height()) for y in (room.height() - self.height() - 8, 38) for x in ((room.width() - wide) // 2, 8, room.width() - wide - 8)]
            near = QtGui.QPolygonF(points).boundingRect().adjusted(-60, -26, 60, 60) if points else QtCore.QRectF()
            best = min(spots, key=lambda s: (lambda o: o.width() * o.height())(QtCore.QRectF(s).intersected(near)))
            self.move(best.topLeft())
            self.drawing.update()

        def tick(self):
            phase = 1.0 if self.still else min(1.0, (self.clock.elapsed() % CYCLE) / (CYCLE * 0.65))
            phase = phase * phase * (3 - 2 * phase)
            if phase != self.drawing.phase:
                self.drawing.phase = phase
                self.drawing.update()
            if self.host.pane is None or place_of(self.host.pane, self.steps[self.at][0]) is None and not self.trying:
                return self.end()
            if self.trying and self.sign() != self.before:
                self.done.add(self.steps[self.at][0])
                self.trying = False
                self.count.setText("%d / %d  ✓" % (self.at + 1, len(self.steps)))
                self.buttons["try"].setChecked(False)
                QtCore.QTimer.singleShot(900, self, lambda at=self.at: self.go(1) if self.at == at and not self.trying else None)

        def sign(self):
            return SIGNS.get(self.steps[self.at][0], _look)(self.host.pane)

        def attempt(self):
            """The person does it: the veil goes, the mouse reaches the content, and nothing is done for him."""
            self.trying, self.before = True, self.sign()
            self.host.pane.setFocus()
            self.drawing.update()

        def go(self, by):
            to = self.at + by
            if 0 <= to < len(self.steps):
                self.at = to
                self.show_step()
            elif by > 0:
                self.lay()

        def to_list(self):
            self.end()
            self.host.show_keys()

        def end(self):
            self.timer.stop()
            self.body.removeEventFilter(self)
            self.host.removeEventFilter(self)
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

        def keyPressEvent(self, event):
            step = {Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1, Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1}.get(event.key())
            if event.key() == Qt.Key.Key_Escape:
                self.end()
            elif step:
                self.go(step)
            else:
                super().keyPressEvent(event)

    return Tour
