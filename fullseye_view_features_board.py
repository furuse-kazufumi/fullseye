# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What the window of regions draws for conditions: histograms whose span can be taken with the mouse, the board of rows, the list of names, what is
offered while typing. All of it only draws ``fullseye_view_conditions`` and hands on what the person does; nothing is decided in here.

Qt is handed in by the caller. A pane gives: ``model``, ``put(text)`` (a new condition), ``insert(text)`` (into the field), ``said``.
"""
from __future__ import annotations

import html
import math
import re
from types import SimpleNamespace

import fullseye_view_tips as tips
import fullseye_view_conditions as conditions
import fullseye_view_mt as mt
import studio_theme
from fullseye_view_conditions import HIGH, LOW, MIDDLE, NEW, Grip
from fullseye_view_features_words import word
from fullseye_view_paint import _guard_paint

HOW_WORDS = {">=": "at least", "<=": "at most", "in": "between", "==": "equal to", ">": "more than", "<": "less than", "!=": "not equal to", "near": "about",
             "top": "the largest", "bottom": "the smallest"}


def read_number(text):
    """A number as a person types it, or ``None``: a comma counts as the decimal sign."""
    try:
        value = float(text.strip().translate(str.maketrans("，．－−", ",.--")).replace(",", "."))
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def parts(QtWidgets, QtGui, QtCore, colour):
    """The widgets, built once per process: ``draw_bars``, ``draw_span``, ``Bars``, ``Board``, ``Names``, ``Hints``, ``Closer``."""
    Qt = QtCore.Qt
    Key, Mod, Mouse, Cursor = Qt.Key, Qt.KeyboardModifier, Qt.MouseButton, Qt.CursorShape
    LEFT, RIGHT = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    CURSORS = {LOW: Cursor.SplitHCursor, HIGH: Cursor.SplitHCursor, MIDDLE: Cursor.OpenHandCursor, NEW: Cursor.CrossCursor}

    # -- a histogram, small or large ------------------------------------------------------------------------ #
    def draw_bars(pen, box, facts):
        """The bars: all regions grey, those that meet the condition in colour; as high as the root of the number, so single regions are seen."""
        pen.fillRect(box, colour("bg1"))
        count, top = len(facts["all"]), max(1, int(facts["all"].max()) if len(facts["all"]) else 1)
        for k, pair in enumerate(zip(facts["all"].tolist(), facts["passing"].tolist())):
            left, end = (box.left() + i * box.width() // count for i in (k, k + 1))
            for number, tone in zip(pair, (colour("off", 110), colour("accent"))):
                if number:
                    high = max(1, round(math.sqrt(number / top) * (box.height() - 1)))
                    pen.fillRect(left, box.bottom() + 1 - high, max(1, end - left - (end - left > 3)), high, tone)

    def place(model, key, box, value):
        return box.left() + round(model.part_of(key, value) * (box.width() - 1))

    def draw_samples(pen, box, model, key):
        """Where the samples lie: a good one is a tick from the top, a bad one a small cross at the foot, so that no colour is needed to tell them."""
        if not model.samples:
            return
        values, row = model.value(key), {n: i for i, n in enumerate(model.numbers.tolist())}
        pen.save()
        try:
            for keep in (True, False):
                pen.setPen(QtGui.QPen(colour("text"), 1))
                for x in sorted({place(model, key, box, float(values[row[n]])) for n, k in model.samples.items() if k is keep and n in row and math.isfinite(values[row[n]])}):
                    if keep:
                        pen.drawLine(x, box.top(), x, box.top() + 5)
                    else:
                        pen.drawLine(x - 2, box.bottom() - 4, x + 2, box.bottom())
                        pen.drawLine(x + 2, box.bottom() - 4, x - 2, box.bottom())
        finally:
            pen.restore()

    def draw_span(pen, box, model, key, span, hot="", limits=False):
        """The taken part of a histogram with its grips. The condition: a filled grip at the foot; the limits: a red dotted line with an open one on
        top. *hot*: the grip under the mouse is drawn thicker."""
        if span is None:
            return
        if not span:                                             # nothing is left, or several pieces: a veil over the rest, and no grip
            at = box.left()
            for low, high in model.condition.pieces(key):
                pen.fillRect(at, box.top(), place(model, key, box, low) - at, box.height(), colour("bg0", 150))
                at = place(model, key, box, high) + 1
            pen.fillRect(at, box.top(), box.right() + 1 - at, box.height(), colour("bg0", 150))
            return
        low, high = (place(model, key, box, v) for v in span)
        round_ = span[0] > span[1]
        if not limits:
            veil = colour("bg0", 150)
            if round_:
                pen.fillRect(high + 1, box.top(), low - high - 1, box.height(), veil)
            else:
                pen.fillRect(box.left(), box.top(), low - box.left(), box.height(), veil)
                pen.fillRect(high + 1, box.top(), box.right() - high, box.height(), veil)
            band = colour("accent_hi" if hot == MIDDLE else "accent", 255 if hot == MIDDLE else 150)
            thick = 3 if hot == MIDDLE else 2
            for a, b in ((box.left(), high), (low, box.right())) if round_ else ((low, high),):
                pen.fillRect(a, box.top() - thick, b - a + 1, thick, band)      # the bar on top: this can be moved
        size = 4 if box.height() > 24 else 3
        pen.save()
        try:
            pen.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
            for end, at, value in ((LOW, low, span[0]), (HIGH, high, span[1])):
                if math.isinf(value):
                    continue
                wide = size + 1.5 if hot == end else size
                x = min(max(at + 0.5, box.left() + 1), box.right())
                if limits:
                    pen.setPen(QtGui.QPen(colour("err"), 3 if hot == end else 2, Qt.PenStyle.DotLine))
                    pen.drawLine(QtCore.QPointF(x, box.top()), QtCore.QPointF(x, box.bottom()))
                    pen.setPen(QtGui.QPen(colour("err"), 1.6))
                    pen.setBrush(colour("chrome"))
                    y = box.top() + wide / 2 - 1
                    pen.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y - wide), QtCore.QPointF(x + wide, y), QtCore.QPointF(x, y + wide), QtCore.QPointF(x - wide, y)]))
                else:
                    pen.fillRect(QtCore.QRectF(x - (1.5 if hot == end else 1), box.top() - 1, 3 if hot == end else 2, box.height() + 2), colour("text"))
                    pen.setPen(QtGui.QPen(colour("chrome"), 1))
                    pen.setBrush(colour("accent_hi" if hot == end else "text"))
                    tall = min(box.height() * 0.62, 6 + 2.4 * size)
                    pen.drawRoundedRect(QtCore.QRectF(x - wide, box.center().y() + 0.5 - tall / 2, 2 * wide, tall), 2, 2)
        finally:
            pen.restore()

    def span_text(model, key, span):
        low, high = (None if math.isinf(v) else model.text(key, v) if abs(v) < 1e15 else str(v) for v in span)
        return "" if low is None and high is None else "≥ " + low if high is None else "≤ " + high if low is None else low + " – " + high

    class Bars(QtWidgets.QWidget):
        """The large histogram of one column. The same rules as in the heading of the table (``conditions.under`` and ``Grip``)."""

        ranged = QtCore.Signal(object, object)                   # low, high; None = open. None, None: no span
        restored = QtCore.Signal(object)                         # a drag was given up: what ``model.held()`` said before it
        let_go = QtCore.Signal()

        def __init__(self, parent, model_of, high=44):
            super().__init__(parent)
            self.model_of, self.key, self.span, self.limits = model_of, "", None, False
            self.grip, self.held, self.hot, self.active = None, None, "", LOW
            tips.watch(self, lambda _point: [], hint=lambda _point: (self.rect(), "\n".join([word("hint drag")] + [word("hint remove")] * (self.span is not None))))
            self.setMinimumSize(90, high)
            self.setFixedHeight(high)
            self.setMouseTracking(True)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        def show_column(self, key, span):
            if self.grip is None or self.key != key:
                self.key, self.span = key, span
            self.setAccessibleName("%s: %s" % (word("Distribution"), word(key)))
            self.update()

        def box(self):
            return QtCore.QRect(8, 5, max(10, self.width() - 16), self.height() - 9)

        @_guard_paint
        def paintEvent(self, event):
            model = self.model_of()
            if model is None or not self.key:
                return
            with QtGui.QPainter(self) as pen:
                box = self.box()
                draw_bars(pen, box, model.histogram(self.key))
                draw_span(pen, box, model, self.key, self.span, self.grip.what if self.grip else self.hot or (self.active if self.hasFocus() else ""), self.limits)
                if self.hasFocus():
                    pen.setPen(QtGui.QPen(colour("accent_hi"), 1, Qt.PenStyle.DotLine))
                    pen.drawRect(self.rect().adjusted(0, 0, -1, -1))
                if self.grip and self.grip.moved:
                    text = span_text(model, self.key, self.span)
                    wide = self.fontMetrics().horizontalAdvance(text) + 8
                    at = place(model, self.key, box, next((v for v in self.span if math.isfinite(v)), 0))
                    pen.fillRect(min(max(box.left(), at - wide // 2), box.right() - wide), box.top(), wide, self.fontMetrics().height(), colour("chrome", 225))
                    pen.setPen(colour("text"))
                    pen.drawText(min(max(box.left(), at - wide // 2), box.right() - wide) + 4, box.top(), wide, self.fontMetrics().height(), LEFT, text)

        def _hand_on(self):
            low, high = self.span or (-math.inf, math.inf)
            self.ranged.emit(None if math.isinf(low) else low, None if math.isinf(high) else high)

        def mousePressEvent(self, event):
            model, box, x = self.model_of(), self.box(), event.position().x() - self.box().left()
            if event.button() != Mouse.LeftButton or model is None:
                return
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            what = conditions.under(model, self.key, self.span, x, box.width())
            self.held = model.held()
            self.grip, self.active = Grip(model, self.key, box.width(), self.span, what, x, limits=self.limits), LOW if what == NEW else what
            if what == MIDDLE:
                self.setCursor(Cursor.ClosedHandCursor)
            self.update()

        def mouseMoveEvent(self, event):
            model, box, x = self.model_of(), self.box(), event.position().x() - self.box().left()
            if model is None:
                return
            if self.grip is None:
                hot = conditions.under(model, self.key, self.span, x, box.width())
                self.setCursor(CURSORS[hot])
                if hot != self.hot:
                    self.hot = hot
                    self.update()
            elif self.grip.moved or abs(x - self.grip.start) > 2:
                self.span = self.grip.to(x, bool(event.modifiers() & Mod.ControlModifier))
                self._hand_on()
                self.update()

        def mouseReleaseEvent(self, event):
            self.grip = None
            self.setCursor(CURSORS[self.hot or NEW])
            self.update()
            self.let_go.emit()

        def leaveEvent(self, event):
            self.hot = ""
            self.update()

        def mouseDoubleClickEvent(self, event):
            """As in the heading of the table: the range goes."""
            if event.button() == Mouse.LeftButton and self.span is not None:
                self.span, self.grip = None, None
                self.ranged.emit(None, None)
                self.update()
            else:
                self.mousePressEvent(event)

        def give_back(self):
            """Esc while dragging: the condition from before."""
            if self.grip is None:
                return False
            moved, self.span, self.grip = self.grip.moved, self.grip.before, None
            if moved:
                self.restored.emit(self.held)
            self.update()
            return True

        def event(self, event):
            if event.type() == QtCore.QEvent.Type.ShortcutOverride and (
                    event.key() in (Key.Key_Left, Key.Key_Right, Key.Key_Up, Key.Key_Down) or event.key() == Key.Key_Escape and self.grip):
                event.accept()
                return True
            return super().event(event)

        def keyPressEvent(self, event):
            key, model = event.key(), self.model_of()
            if key == Key.Key_Escape and self.give_back():
                return
            if key in (Key.Key_Up, Key.Key_Down) and model is not None:      # which grip the arrows mean
                order = [LOW, MIDDLE, HIGH]
                self.active = order[(order.index(self.active) + (1 if key == Key.Key_Down else -1)) % 3] if self.active in order else LOW
                self.update()
            elif key in (Key.Key_Left, Key.Key_Right) and model is not None:
                fine = 10 if event.modifiers() & Mod.ControlModifier else 1
                steps = (1 if key == Key.Key_Right else -1) * (10 if event.modifiers() & Mod.ShiftModifier else 1)
                self.span = conditions.nudged(model, self.key, self.span or (-math.inf, math.inf), self.active, steps, fine)
                self._hand_on()
                self.update()
            else:
                super().keyPressEvent(event)

    def tool(parent, text, tip, run, wide=False):
        one = QtWidgets.QToolButton(parent)
        one.setText(text)
        one.setToolTip(tip)
        one.setAccessibleName(tip)
        if wide:
            one.setMinimumWidth(24)                              # a narrow window cuts the words; the tool tip has them
        else:
            one.setFixedSize(24, 24)
        one.clicked.connect(lambda _=False: run())
        return one

    # -- one row of the board ----------------------------------------------------------------------------- #
    class RowOf(QtWidgets.QWidget):
        def __init__(self, board, i):
            super().__init__(board)
            self.board, self.i, self.kind, self.busy, self.narrow = board, i, None, False, None
            self.grid = QtWidgets.QGridLayout(self)
            self.grid.setContentsMargins(0, 0, 0, 0)
            self.grid.setHorizontalSpacing(6)
            self.grid.setVerticalSpacing(2)
            self.on, self.key, self.how = QtWidgets.QCheckBox(self), QtWidgets.QComboBox(self), QtWidgets.QComboBox(self)
            self.on.setToolTip(word("Row on or off"))
            self.on.setAccessibleName(word("Row on or off"))
            self.key.setAccessibleName(word("Feature"))
            self.key.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.key.setMinimumContentsLength(14)
            self.key.setMaxVisibleItems(24)
            self.how.setAccessibleName(word("Comparison"))
            for how in conditions.HOWS:
                self.how.addItem(word(HOW_WORDS[how]), how)
            self.key.setMinimumWidth(60)                         # a narrow window cuts the words, not the row
            self.how.setMinimumWidth(50)
            self.bars = Bars(self, lambda: board.model, 40)
            self.a, self.b, self.to = QtWidgets.QLineEdit(self), QtWidgets.QLineEdit(self), QtWidgets.QLabel("–", self)
            for edit in (self.a, self.b):
                edit.setAlignment(Qt.AlignmentFlag.AlignRight)
                edit.setAccessibleName(word("Value"))
                edit.textEdited.connect(lambda _, e=edit: self._typed(e))
                edit.installEventFilter(self)
            self.unit, self.lost, self.text, self.note = (QtWidgets.QLabel(self) for _ in range(4))
            self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.text.setTextFormat(Qt.TextFormat.PlainText)
            self.note.setWordWrap(True)
            self.lost.setToolTip(word("Regions that this row alone removes"))
            self.gone = tool(self, "×", word("Remove this row"), lambda: board.act(lambda b: b.remove(self.i)))
            self.on.toggled.connect(lambda on: self._set(on=on))
            self.key.activated.connect(lambda _: self._set(key=self.key.currentData()))
            self.how.activated.connect(lambda _: self._set(how=self.how.currentData()))
            self.bars.ranged.connect(self._ranged)
            self.bars.restored.connect(lambda held: board.pane._put_back(held))
            self.lay(False)

        def lay(self, narrow):
            if narrow == self.narrow:
                return
            self.narrow = narrow
            for one in (self.on, self.key, self.how, self.bars, self.a, self.to, self.b, self.unit, self.lost, self.gone, self.text, self.note):
                self.grid.removeWidget(one)
            if narrow:                                           # two lines: what is asked, and below it the histogram with the numbers
                places = ((self.on, 0, 0, 1), (self.key, 0, 1, 1), (self.how, 0, 2, 4), (self.lost, 0, 6, 1), (self.gone, 0, 7, 1),
                          (self.bars, 1, 1, 1), (self.a, 1, 2, 1), (self.to, 1, 3, 1), (self.b, 1, 4, 1), (self.unit, 1, 5, 2), (self.text, 0, 1, 5), (self.note, 2, 1, 6))
            else:
                places = ((self.on, 0, 0, 1), (self.key, 0, 1, 1), (self.how, 0, 2, 1), (self.bars, 0, 3, 1), (self.a, 0, 4, 1), (self.to, 0, 5, 1), (self.b, 0, 6, 1),
                          (self.unit, 0, 7, 1), (self.lost, 0, 8, 1), (self.gone, 0, 9, 1), (self.text, 0, 1, 7), (self.note, 2, 1, 8))
            for one, line, place, wide in places:
                self.grid.addWidget(one, line, place, 1, wide)
            for place in range(10):
                self.grid.setColumnStretch(place, 0)
            self.grid.setColumnStretch(1 if narrow else 3, 1)
            self.key.setMinimumContentsLength(8 if narrow else 14)
            for edit in (self.a, self.b):
                edit.setFixedWidth(max(50 if narrow else 62, edit.fontMetrics().horizontalAdvance("0000.0" if narrow else "00000.00") + 14))

        def _set(self, **new):
            if not self.busy:
                self.board.act(lambda b: b.change(self.board.model, self.i, **new))

        def _typed(self, edit):
            value = read_number(edit.text())
            if value is None or self.busy:
                return
            row = self.board.model.board.rows[self.i]
            if edit is self.a:
                self._set(a=value)
            else:
                self._set(b=(abs(value), row.b[1]) if row.how == "near" else value)

        def _ranged(self, low, high):
            row, new = self.board.model.board.rows[self.i], {}
            if low is not None and high is not None:
                new = {"how": "in", "a": low, "b": high}
                if row.how == "near" and self.bars.grip is not None and self.bars.grip.what == MIDDLE:
                    middle = (low + high) / 2 if low <= high else (low + high + 180) / 2      # a direction round the end of the axis
                    new = {"a": conditions._number(float("%.12g" % (middle if middle <= 90 or row.key not in conditions.PERIODS else middle - 180)))}
            elif low is not None:
                new = {"how": row.how if row.how in (">=", ">") else ">=", "a": low}
            elif high is not None:
                new = {"how": row.how if row.how in ("<=", "<") else "<=", "a": high}
            else:
                return
            self._set(**new)

        def eventFilter(self, thing, event):
            """Up and down in a number: one step of the histogram."""
            if event.type() == QtCore.QEvent.Type.KeyPress and thing in (self.a, self.b) and event.key() in (Key.Key_Up, Key.Key_Down):
                row, up = self.board.model.board.rows[self.i], 1 if event.key() == Key.Key_Up else -1
                if row.how in ("top", "bottom"):
                    self._set(a=max(1, row.a + up))
                elif row.how != "near" or thing is self.a:
                    what = HIGH if thing is self.b else LOW
                    span = (row.a, row.b) if row.how == "in" else (row.a, math.inf)
                    new = conditions.nudged(self.board.model, row.key, span, what, up, 10 if event.modifiers() & Mod.ControlModifier else 1)
                    self._set(**({"b": new[1]} if what == HIGH else {"a": new[0]}))
                else:
                    self._set(b=(max(0, row.b[0] + up), row.b[1]))
                self.show_row(row=self.board.model.board.rows[self.i], force=thing)
                return True
            return super().eventFilter(thing, event)

        def show_row(self, row, force=None):
            """Draw one row of the board. A number that is being typed is left alone."""
            model, plain = self.board.model, row.how == "text"
            self.busy = True
            if self.key.count() != len(model.keys):
                self.key.clear()
                for one in conditions.names(model):
                    if one["there"]:
                        self.key.addItem("%s   %s" % (one["title"], one["key"]), one["key"])
                        self.key.setItemData(self.key.count() - 1, "%s %s" % (one["meaning"], one["unit"]), Qt.ItemDataRole.ToolTipRole)
            self.on.setChecked(row.on)
            for one in (self.key, self.how, self.bars, self.a):
                one.setVisible(not plain)
            two = row.how in ("in", "near")
            self.b.setVisible(two)
            self.to.setVisible(two)
            self.unit.setVisible(not plain)
            self.text.setVisible(plain)
            hint = ""
            if plain:
                self.text.setText("%s   %s" % (word("As text:"), row.text() + (" then" if row.first else "")))
                self.text.setToolTip(word("This part has no form as a row; it stays as it is"))
            else:
                self.key.setCurrentIndex(self.key.findData(row.key))
                self.key.setToolTip(conditions.meaning(row.key, conditions_language()))
                self.how.setCurrentIndex(self.how.findData(row.how))
                self.bars.show_column(row.key, None if row.how in ("top", "bottom", "!=") else row.span())
                self.to.setText("±" if row.how == "near" else "–")
                for edit, value in ((self.a, row.a), (self.b, row.b[0] if row.how == "near" else row.b)):
                    if value is not None and (read_number(edit.text()) != float(value) or not edit.hasFocus()) and (not edit.hasFocus() or force is edit):
                        edit.setText(conditions.number_text(value))
                self.unit.setText("%" if row.how == "near" and row.b[1] else "" if row.how in ("top", "bottom") else self.board.unit(row.key))
                turns, hint = conditions.turning(row.key, conditions_language())
                hint = " ".join(filter(None, (word("turning note"), hint))) if turns == "turns" else ""
            self.note.setText(hint)
            self.note.setVisible(bool(hint))
            self.note.setStyleSheet(studio_theme.fill("color: {muted};"))
            try:
                self.lost.setText("−%d" % conditions.dropped_by(model, row) if row.on else word("off"))
            except ValueError:
                self.lost.setText("?")
            self.lost.setStyleSheet(studio_theme.fill("color: {muted};"))
            self.busy = False

    def conditions_language():
        from fullseye_view_features_words import language
        return language()

    def short(where, most=3):
        """The first ranges of a long condition with four digits; the whole is in the tip."""
        parts = where.split(" and ")
        first = " and ".join(re.sub(r"-?\d+\.\d{3,}(?:[eE][-+]?\d+)?", lambda m: "%.4g" % float(m[0]), p) for p in parts[:most])
        return first + (" · " + word("and more").format(n=len(parts) - most) if len(parts) > most else "")

    class Board(QtWidgets.QFrame):
        """The rows. It shows ``model.board`` and changes it; the pane puts the new condition everywhere."""

        def __init__(self, pane):
            super().__init__(pane)
            self.pane, self.rows, self.proposal = pane, [], None
            self.setObjectName("condition_board")
            self.setStyleSheet(studio_theme.fill("#condition_board {{ background: {chrome}; border-bottom: 1px solid {line}; }} #condition_board QLabel, "
                                                 "#condition_board QCheckBox, #condition_board QRadioButton {{ background: transparent; }}"))
            self.setMinimumWidth(200)                            # the rows find their form for every width
            outer = QtWidgets.QVBoxLayout(self)
            outer.setContentsMargins(8, 4, 8, 6)
            outer.setSpacing(4)
            head = QtWidgets.QHBoxLayout()
            self.all, self.any = QtWidgets.QRadioButton(word("Meet all rows"), self), QtWidgets.QRadioButton(word("Meet any row"), self)
            for button, mode in ((self.all, conditions.ALL), (self.any, conditions.ANY)):
                button.clicked.connect(lambda _=False, m=mode: self.act(lambda b: setattr(b, "mode", m)))
                head.addWidget(button)
            head.addStretch(1)
            self.left = QtWidgets.QLabel(self)
            for one in (self.all, self.any, self.left):
                one.setMinimumWidth(20)
            head.addWidget(self.left)
            head.addWidget(tool(self, "×", word("Close the board"), lambda: pane.show_board(False)))
            outer.addLayout(head)
            self.area = QtWidgets.QScrollArea(self)
            self.area.setWidgetResizable(True)
            self.area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.body = QtWidgets.QWidget()
            self.body.setObjectName("condition_rows")
            self.area.setStyleSheet("QScrollArea, #condition_rows { background: transparent; }")
            self.column = QtWidgets.QVBoxLayout(self.body)
            self.column.setContentsMargins(0, 0, 4, 0)
            self.column.setSpacing(5)
            self.column.addStretch(1)
            self.area.setWidget(self.body)
            outer.addWidget(self.area)
            foot = QtWidgets.QHBoxLayout()
            self.best = tool(self, word("Ranges from samples"), word("ranges tip"), self.optimize, True)
            self.cost = QtWidgets.QSpinBox(self)
            self.cost.setRange(1, 100)
            self.cost.setValue(5)
            self.cost.setPrefix(word("miss") + " × ")
            self.cost.setToolTip(word("cost tip"))
            self.cost.setAccessibleName(word("cost tip"))
            self.job, self.clock = None, QtCore.QTimer(self)
            self.clock.setInterval(100)
            self.clock.timeout.connect(self.look_at_job)
            self.more = tool(self, "＋ " + word("Add a row"), word("Add a row"), lambda: self.act(lambda b: b.add(self.model)), True)
            self.ask = tool(self, "", word("Mark regions with K (keep) and X (drop), then ask"), self.propose, True)
            self.copy = tool(self, word("Copy the condition"), word("Copy the condition"), lambda: pane._copy_and_say("condition"), True)
            for one in (self.more, self.ask, self.best, self.cost, self.copy):
                foot.addWidget(one)
            foot.addStretch(1)
            outer.addLayout(foot)
            self.offer = QtWidgets.QWidget(self)
            offer = QtWidgets.QHBoxLayout(self.offer)
            offer.setContentsMargins(0, 0, 0, 0)
            self.offered = QtWidgets.QLabel(self.offer)
            self.offered.setWordWrap(True)
            self.offered.setTextFormat(Qt.TextFormat.PlainText)
            offer.addWidget(self.offered, 1)
            self.take = tool(self, word("Use it"), word("Use it"), self.accept, True)
            offer.addWidget(self.take)
            offer.addWidget(tool(self, "×", word("Dismiss"), self.dismiss))
            outer.addWidget(self.offer)
            self.offer.hide()
            self.count = QtWidgets.QLabel(self)                  # what the condition does to the samples, at any time
            self.count.setWordWrap(True)
            outer.addWidget(self.count)
            self.told, self.told_of = QtWidgets.QLabel(self), None                       # what the calculation has to say about the samples
            self.told.setWordWrap(True)
            self.told.setTextFormat(Qt.TextFormat.RichText)
            self.told.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
            self.told.linkActivated.connect(lambda which: pane._do("select %s" % which))
            self.tells = QtWidgets.QScrollArea(self)             # a few lines high: the picture stays in sight, the rest is scrolled
            self.tells.setWidgetResizable(True)
            self.tells.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            self.tells.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.tells.setStyleSheet("QScrollArea { background: transparent; }")
            self.told.setStyleSheet("background: transparent;")
            self.told.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self.tells.setWidget(self.told)
            self.tells.viewport().setAutoFillBackground(False)
            self.tells.hide()
            outer.addWidget(self.tells)
            self.gate = QtWidgets.QWidget(self)                  # the ranges of the good samples, while they are used
            gate = QtWidgets.QHBoxLayout(self.gate)
            gate.setContentsMargins(0, 0, 0, 0)
            self.known = QtWidgets.QLabel(self.gate)
            self.known.setWordWrap(True)
            self.known.setTextFormat(Qt.TextFormat.PlainText)
            gate.addWidget(self.known, 1)
            gate.addWidget(tool(self, "×", word("known off"), lambda: pane._do("known off")))
            outer.addWidget(self.gate)
            self.gate.hide()
            self.hint = QtWidgets.QLabel(self)
            self.hint.setWordWrap(True)
            self.hint.setStyleSheet(studio_theme.fill("color: {muted};"))
            outer.addWidget(self.hint)

        @property
        def model(self):
            return self.pane.model

        def unit(self, key):
            return self.pane.table.unit(key).strip("[]")

        def act(self, change):
            """Change the rows and put the new condition into the window; when it is refused the rows are as before."""
            board = self.model.board
            old = list(board.rows), board.mode
            try:
                change(board)
                self.pane.put(board.text())
            except ValueError as exc:
                board.rows, board.mode = old
                self.pane.said.emit(str(exc))
                self.sync()

        def sync(self):
            """Draw the state of the model."""
            model = self.model
            if model is None or not self.isVisibleTo(self.pane):
                return
            rows = model.board.rows
            while len(self.rows) > len(rows):
                gone = self.rows.pop()
                gone.hide()
                self.column.removeWidget(gone)
                gone.deleteLater()
            while len(self.rows) < len(rows):
                made = RowOf(self, len(self.rows))
                self.rows.append(made)
                self.column.insertWidget(len(self.rows) - 1, made)
                made.show()
            narrow = self.width() < self.narrow_below()
            for shown, row in zip(self.rows, rows):
                shown.lay(narrow)
                shown.show_row(row)
            self.all.setChecked(model.board.mode == conditions.ALL)
            self.any.setChecked(model.board.mode == conditions.ANY)
            for button in (self.all, self.any):
                button.setEnabled(len(rows) > 1)
            self.left.setText(word("{n} of {all} regions stay").format(n=int(model.passing.sum()), all=model.count))
            lost = ", ".join("%s: %d" % (word(k), n) for k, n in model.without_value())
            self.hint.setText(" ".join(filter(None, (word("no value rule"), "(%s)" % lost if lost else ""))) if rows else word("empty board"))
            keep = sum(model.samples.values())
            self.ask.setText(word("From samples: {keep} to keep, {drop} to drop").format(keep=keep, drop=len(model.samples) - keep))
            there = bool(conditions.proposers())
            self.ask.setEnabled(there and 0 < keep < len(model.samples))
            counts = mt.sample_counts(model)
            self.gate.setVisible(bool(model.known))
            self.known.setText(word("known ranges").format(n=int(model.unknown.sum()), where=short(str(model.known))))
            self.known.setToolTip(str(model.known))
            if self.told_of is not model:
                self.tells.hide()
            self.best.setVisible(mt.able())
            self.cost.setVisible(mt.able())
            self.best.setEnabled(self.job is not None or keep >= mt.GOOD_AT_LEAST and keep < len(model.samples))
            self.count.setVisible(counts is not None)
            if counts is not None:
                self.count.setText(word("samples now").format(dropped=len(counts["dropped"]), good=counts["good"], missed=len(counts["missed"]), bad=counts["bad"])
                                   + (" · " + word("unknown samples").format(n=len(counts["unknown"])) if counts["unknown"] else "")
                                   + (" · " + word("bad outside").format(n=len(counts["outside"])) if counts["outside"] else ""))
            self.fit()

        def narrow_below(self):
            return max(620, 95 * self.fontMetrics().averageCharWidth())

        def fit(self):
            """As high as the rows, but never more than half of the window."""
            self.body.layout().activate()
            want = self.body.layout().sizeHint().height() + 2 if self.rows else 0
            self.area.setFixedHeight(max(0, min(want, max(48, self.pane.height() // 2 - 110))))

        def resizeEvent(self, event):
            super().resizeEvent(event)
            for shown in self.rows:
                shown.lay(self.width() < self.narrow_below())
            self.fit()

        def propose(self, by="samples"):
            """Ask a proposer (``conditions.PROPOSERS``); what it answers is shown before it is used."""
            try:
                self.show_proposal(conditions.propose(self.model, by))
            except (ValueError, ImportError) as exc:
                self.pane.said.emit(str(exc))

        def optimize(self):
            """Compute the ranges beside the window; a second press stops it."""
            if self.job is not None:
                self.end_job()
                self.pane.said.emit(word("stopped"))
                return
            try:
                self.job = mt.Job(self.model, self.cost.value())
            except ValueError as exc:
                self.pane.said.emit(str(exc))
                return
            self.dismiss()
            self.tells.hide()
            self.best.setText("■ " + word("Stop"))
            self.clock.start()

        def end_job(self):
            job, self.job = self.job, None
            self.clock.stop()
            if job is not None and not job.done:
                job.stop()
            self.best.setText(word("Ranges from samples"))

        def look_at_job(self):
            job = self.job
            if job is None or not job.done:
                if job is not None and not job.fits(self.model):  # other samples or another table: nobody waits for this any more
                    self.end_job()
                    self.pane.said.emit(word("samples changed"))
                return
            self.end_job()
            if not job.fits(self.model):
                self.pane.said.emit(word("samples changed"))
            elif job.error:
                self.pane.said.emit(job.error)
            else:
                self.show_ranges(job.answer)

        def tell(self, answer):
            """Samples to look at again, the farthest first: a number selects the region in the picture. Whether it goes is decided by the person."""
            lines, link = [], lambda numbers, text: '<a style="color: %s" href="%s">%s</a>' % (studio_theme.colour("accent_hi"), ",".join(map(str, numbers)), text)
            far = answer["suspects"]
            if far:
                more = len(far) - 5
                lines.append(word("look again") + " " + ", ".join(link([n], n) for n in far[:5])
                             + (" · " + link(far, word("and more").format(n=more)) if more > 0 else ""))
            for kind in ("good", "bad"):
                numbers = answer["unknown"][kind]
                if numbers:
                    lines.append(word("no answer " + kind).format(n=len(numbers)) + " " + ", ".join(link([n], n) for n in numbers[:5])
                                 + (" · " + link(numbers, word("and more").format(n=len(numbers) - 5)) if len(numbers) > 5 else ""))
            lines += ["⚠ " + html.escape(note) for note in answer["notes"]]
            self.told.setText("<br>".join(lines))
            self.tells.setFixedHeight(min(5, len(lines) + 1) * self.fontMetrics().lineSpacing() + 6)
            self.tells.setVisible(bool(lines))
            self.told_of = self.model

        def show_ranges(self, answer):
            self.tell(answer)
            self.explain(answer)

        def explain(self, answer):
            """The answer in words. How it does on parts that it has not seen comes first; when that is not known, this is said."""
            said = [word("held back").format(dropped=answer["held"][0], missed=answer["held"][1]) if answer["held"] else word("only the samples")]
            if answer["advice"] == "none" or not answer["where"]:
                said.append(word("cannot be told apart"))
            elif answer["advice"] == "md":
                said.append(word("distance is better"))
            if answer["order"]:
                said.append(word("useful order") + " " + ", ".join("%s %.1f dB" % (word(k), g) for k, g in answer["order"]))
            if not answer["where"]:
                self.proposal = None
                self.offered.setText(" · ".join(said))
                self.take.setEnabled(False)
                self.offer.show()
                return
            found = conditions.judged(self.model, conditions.Proposal(answer["where"], note=" · ".join(said), sure=answer["sure"], known=answer["known"]))
            self.show_proposal(found)

        def show_proposal(self, found):
            self.proposal = found
            self.take.setEnabled(True)
            wrong = word("all samples right") if not found.wrong else "; ".join(filter(None, (
                word("{n} to keep would go: {which}").format(n=len(found.lost), which=", ".join(map(str, found.lost[:8]))) if found.lost else "",
                word("{n} to drop would stay: {which}").format(n=len(found.kept), which=", ".join(map(str, found.kept[:8]))) if found.kept else "")))
            self.offered.setText("%s\n%s" % (found.where, " · ".join(filter(None, (wrong, "" if found.sure else word("few samples"), found.note)))))
            self.offer.show()

        def accept(self):
            found = self.proposal
            self.dismiss()
            if found is not None:
                try:
                    self.model.set_known(found.known)            # both: with the condition alone an unknown part would pass
                except ValueError as exc:
                    self.pane.said.emit(str(exc))
                    return
                self.pane.put(found.where)

        def dismiss(self):
            self.proposal = None
            self.offer.hide()

        def keyPressEvent(self, event):
            if event.key() == Key.Key_Escape:
                self.pane.show_board(False)
            else:
                super().keyPressEvent(event)

    # -- the list of names ------------------------------------------------------------------------------------- #
    class Names(QtWidgets.QFrame):
        """All names for conditions. A click writes one into the field."""

        def __init__(self, pane):
            super().__init__(pane)
            self.pane, self.pinned = pane, True
            self.setObjectName("condition_names")
            self.setStyleSheet(studio_theme.fill("#condition_names {{ background: {chrome}; border-left: 1px solid {line}; }}"))
            box = QtWidgets.QVBoxLayout(self)
            box.setContentsMargins(6, 6, 6, 6)
            box.setSpacing(4)
            line = QtWidgets.QHBoxLayout()
            line.setSpacing(4)
            self.search = QtWidgets.QLineEdit(self)
            self.search.setPlaceholderText(word("Search a feature"))
            self.search.setAccessibleName(word("Search a feature"))
            self.search.setClearButtonEnabled(True)
            self.search.textChanged.connect(lambda _: self.fill())
            line.addWidget(self.search, 1)
            self.turn = QtWidgets.QComboBox(self)
            self.turn.setAccessibleName(word("When the part is turned"))
            self.turn.setToolTip(word("When the part is turned"))
            for key in ("", *conditions.TURNING):
                self.turn.addItem(word("turning " + key) if key else word("all"), key)
            self.turn.currentIndexChanged.connect(lambda _: self.fill())
            line.addWidget(self.turn)
            self.pin = tool(self, "", word("Keep the list open"), self._pin)
            from fullseye_view_widget import icon
            self.pin.setIcon(icon(QtGui, QtCore, "pin"))
            self.pin.setCheckable(True)
            self.pin.setChecked(True)
            line.addWidget(self.pin)
            line.addWidget(tool(self, "×", word("Close the list"), lambda: pane.show_names(False)))
            box.addLayout(line)
            self.tree = QtWidgets.QTreeWidget(self)
            self.tree.setRootIsDecorated(False)
            self.tree.setIndentation(8)
            self.tree.setUniformRowHeights(True)
            self.tree.setAccessibleName(word("Names for conditions"))
            self.tree.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.tree.itemClicked.connect(lambda item, _: self.use(item))
            self.tree.itemActivated.connect(lambda item, _: self.use(item) if self.tree.hasFocus() and not self._clicked() else None)
            box.addWidget(self.tree, 1)
            foot = QtWidgets.QHBoxLayout()
            self.note = QtWidgets.QLabel(word("pale names"), self)
            self.note.setWordWrap(True)
            self.note.setStyleSheet(studio_theme.fill("color: {muted}; background: transparent;"))
            box.addWidget(self.note)
            foot.addWidget(tool(self, word("Copy the list"), word("Copy the list"), lambda: pane._copy_and_say("names"), True))
            foot.addWidget(tool(self, word("Save as a page to print…"), word("Save as a page to print…"), pane.names_dialog, True))
            foot.addStretch(1)
            box.addLayout(foot)
            self.stamp = None

        def _clicked(self):
            return QtWidgets.QApplication.mouseButtons() != Mouse.NoButton

        def _pin(self):
            self.pinned = self.pin.isChecked()

        def fill(self, force=True):
            """The rows, when something in them has changed."""
            model = self.pane.model
            if model is None or not self.isVisibleTo(self.pane):
                return
            stamp = id(model), tuple(model.columns)
            if not force and stamp == self.stamp:
                return
            self.stamp = stamp
            rows = conditions.names(model, self.search.text(), self.turn.currentData())
            turns = any(r["turning"] for r in rows) or bool(self.turn.currentData())
            self.turn.setVisible(turns)
            heads = ["Heading", "Name in a condition", "Range now", *(["When the part is turned"] if turns else []), "Meaning"]
            place = self.tree.verticalScrollBar().value()
            self.tree.clear()
            self.tree.setColumnCount(len(heads))
            self.tree.setHeaderLabels([word(h) for h in heads])
            last, bold = None, self.tree.font()
            bold.setBold(True)
            for row in rows:
                if row["group"] != last:
                    last = row["group"]
                    top = QtWidgets.QTreeWidgetItem(self.tree, [word("group " + last)])
                    top.setFirstColumnSpanned(True)
                    top.setFlags(Qt.ItemFlag.ItemIsEnabled)
                    top.setFont(0, bold)
                    top.setForeground(0, colour("title"))
                span = "%s – %s %s" % (row["low"], row["high"], row["unit"] if row["unit"] != "grey" else word("grey")) if row["low"] is not None else (
                    word("needs an area" if row["group"] == "pattern" else "needs a picture") if not row["there"] else "–")
                item = QtWidgets.QTreeWidgetItem(top, [row["title"], row["key"], span.strip(), *([word("turning " + row["turning"]) if row["turning"] else ""] if turns else []), row["meaning"]])
                item.setData(0, Qt.ItemDataRole.UserRole, row["key"])
                for k in range(len(heads)):
                    item.setToolTip(k, "%s\n%s" % (row["key"], row["meaning"]))
                    if not row["shown"]:
                        item.setForeground(k, colour("off"))
                if not row["there"]:
                    item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.tree.expandAll()
            for k in range(len(heads) - 1):
                self.tree.resizeColumnToContents(k)
            self.tree.verticalScrollBar().setValue(place)

        def use(self, item):
            key = item.data(0, Qt.ItemDataRole.UserRole)
            if key:
                self.pane.use_name(key)
                if not self.pinned:
                    self.pane.show_names(False)

        def keyPressEvent(self, event):
            if event.key() == Key.Key_Escape:
                self.pane.show_names(False)
            elif event.key() in (Key.Key_Return, Key.Key_Enter) and self.search.hasFocus():
                first = next((self.tree.topLevelItem(i).child(0) for i in range(self.tree.topLevelItemCount()) if self.tree.topLevelItem(i).childCount()), None)
                if first is not None:
                    self.use(first)
            elif event.key() == Key.Key_Down and self.search.hasFocus():
                self.tree.setFocus()
            else:
                super().keyPressEvent(event)

    # -- while typing ---------------------------------------------------------------------------------------------- #
    class Hints(QtWidgets.QTreeWidget):
        """What can stand at the cursor of the field. It never takes the keys: the field hands them on."""

        chosen = QtCore.Signal(int, int, str)                    # start, end, text to put there

        def __init__(self, pane):
            super().__init__(pane)
            self.start = self.end = 0
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setRootIsDecorated(False)
            self.setIndentation(0)
            self.setHeaderHidden(True)
            self.setUniformRowHeights(True)
            self.setColumnCount(4)
            self.setAccessibleName(word("Suggestions"))
            self.setStyleSheet(studio_theme.fill("QTreeWidget {{ background: {bg2}; color: {text}; border: 1px solid {accent}; }}"))
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.itemClicked.connect(lambda item, _: self.take(item))
            self.hide()

        def offer(self, field, start, end, rows):
            """Show *rows* (of ``conditions.complete``) below the field; none hides the list."""
            self.clear()
            self.start, self.end = start, end
            if not rows:
                self.hide()
                return
            for row in rows:
                span = "%s – %s" % (row["low"], row["high"]) if row["low"] is not None else ""
                item = QtWidgets.QTreeWidgetItem(self, [row["title"] or row["insert"].strip(), " ".join(filter(None, (row["insert"].strip() if row["title"] else "", row["unit"]))), span, row["meaning"]])
                item.setData(0, Qt.ItemDataRole.UserRole, row.get("whole") or row["insert"])
                item.setData(1, Qt.ItemDataRole.UserRole, bool(row.get("whole")))
                item.setToolTip(3, row["meaning"])
                item.setForeground(2, colour("muted"))
                item.setForeground(3, colour("muted"))
                if row["kind"] in ("example", "fix"):
                    item.setFirstColumnSpanned(True)
            wide = 0
            for k in range(3):
                self.resizeColumnToContents(k)
                wide += self.columnWidth(k)
            corner = field.mapTo(self.parentWidget(), QtCore.QPoint(0, field.height() + 1))
            room = self.parentWidget().width() - corner.x() - 6
            high = min(len(rows), 9) * max(16, self.sizeHintForRow(0)) + 4
            self.setGeometry(corner.x(), corner.y(), min(room, max(field.width(), wide + 260)), min(high, self.parentWidget().height() - corner.y() - 4))
            self.setCurrentItem(None)
            self.show()
            self.raise_()

        def take(self, item):
            text, whole = item.data(0, Qt.ItemDataRole.UserRole), item.data(1, Qt.ItemDataRole.UserRole)
            self.hide()
            self.chosen.emit(0 if whole else self.start, -1 if whole else self.end, text)

        def key(self, event):
            """Keys of the field that the list needs. True when it has used one."""
            if not self.isVisible():
                return False
            key, now = event.key(), self.currentItem()
            place = self.indexOfTopLevelItem(now) if now is not None else -1
            if key in (Key.Key_Down, Key.Key_Up):
                self.setCurrentItem(self.topLevelItem((place + (1 if key == Key.Key_Down else -1)) % self.topLevelItemCount() if place >= 0 or key == Key.Key_Down
                                                      else self.topLevelItemCount() - 1))
                return True
            if key == Key.Key_Tab or key in (Key.Key_Return, Key.Key_Enter) and now is not None:
                self.take(now if now is not None else self.topLevelItem(0))
                return True
            if key == Key.Key_Escape:
                self.hide()
                return True
            return False

    # -- one column, large --------------------------------------------------------------------------------------------- #
    class Closer(QtWidgets.QFrame):
        """The histogram of a heading, large, with its two numbers: a small one cannot be set finely."""

        def __init__(self, pane):
            super().__init__(pane)
            self.pane, self.key = pane, ""
            self.setObjectName("closer")
            self.setStyleSheet(studio_theme.fill("#closer {{ background: {chrome}; border: 1px solid {accent}; }} #closer QLabel {{ background: transparent; }}"))
            box = QtWidgets.QVBoxLayout(self)
            box.setContentsMargins(8, 6, 8, 6)
            box.setSpacing(4)
            line = QtWidgets.QHBoxLayout()
            self.title = QtWidgets.QLabel(self)
            line.addWidget(self.title, 1)
            line.addWidget(tool(self, "×", word("Dismiss"), self.hide))
            box.addLayout(line)
            self.bars = Bars(self, lambda: pane.model, 84)
            self.bars.ranged.connect(lambda low, high: pane._ranged(self.key, low, high, False))
            self.bars.restored.connect(lambda held: pane._put_back(held))
            box.addWidget(self.bars)
            line = QtWidgets.QHBoxLayout()
            self.low, self.high = QtWidgets.QLineEdit(self), QtWidgets.QLineEdit(self)
            for edit, text in ((self.low, "at least"), (self.high, "at most")):
                line.addWidget(QtWidgets.QLabel(word(text), self))
                edit.setFixedWidth(90)
                edit.setAccessibleName(word(text))
                edit.textEdited.connect(lambda _: self._typed())
                line.addWidget(edit)
            line.addStretch(1)
            self.left = QtWidgets.QLabel(self)
            line.addWidget(self.left)
            box.addLayout(line)
            self.hide()

        def open(self, key, x, y):
            self.key = key
            wide = min(460, self.pane.width() - 12)
            self.resize(wide, self.sizeHint().height())
            self.move(max(6, min(x, self.pane.width() - wide - 6)), min(y, max(0, self.pane.height() - self.height() - 4)))
            self.show()
            self.raise_()
            self.sync()
            self.bars.setFocus(Qt.FocusReason.PopupFocusReason)

        def sync(self):
            model = self.pane.model
            if not self.isVisible() or model is None or self.key not in model.keys:
                return
            span = model.condition.span(self.key)
            unit = self.pane.table.unit(self.key).strip("[]")
            self.title.setText("%s   %s%s" % (word(self.key), self.key, "   " + unit if unit else ""))
            self.bars.show_column(self.key, span)
            for edit, value in zip((self.low, self.high), span or (-math.inf, math.inf)):
                if not edit.hasFocus():
                    edit.setText("" if math.isinf(value) else conditions.number_text(value))
            self.left.setText(word("{n} of {all} regions stay").format(n=int(model.passing.sum()), all=model.count))

        def _typed(self):
            low, high = (read_number(e.text()) if e.text().strip() else None for e in (self.low, self.high))
            if any(e.text().strip() and read_number(e.text()) is None for e in (self.low, self.high)):
                return
            if low is not None and high is not None and low > high and self.key not in conditions.PERIODS:
                return                                           # not typed to the end yet
            self.pane._ranged(self.key, low, high, False)

        def keyPressEvent(self, event):
            if event.key() in (Key.Key_Escape, Key.Key_Return, Key.Key_Enter):
                self.hide()
                self.pane.table.setFocus(Qt.FocusReason.OtherFocusReason)
            else:
                super().keyPressEvent(event)

    return SimpleNamespace(draw_bars=draw_bars, draw_samples=draw_samples, draw_span=draw_span, span_text=span_text, Bars=Bars, Board=Board, Names=Names, Hints=Hints, Closer=Closer, CURSORS=CURSORS)
