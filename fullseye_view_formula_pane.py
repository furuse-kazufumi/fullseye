# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The formula window: formulas as lines that stay smooth at every size, the table of their symbols, and where each value was measured.

:func:`pane_class` receives the Qt modules; what a pane offers is written in ``fullseye_view_service.PANE``. What is shown and where it stands comes
from ``fullseye_view_formula_model``. The parts that typeset are loaded with the first formula, not with the viewer.

数式の窓の Qt の半分。描くのとマウスだけ。値が変わった所は :data:`GLOW` ミリ秒だけ地の色を変える。
"""
from __future__ import annotations

import os

import studio_theme
import fullseye_view_tips as tips
from fullseye_view_overlays import Overlays
from fullseye_view_paint import _guard_paint

GLOW = 1500                                                      # ms that a changed value stays marked
SIZE = 30.0                                                      # pixels of the letters at zoom 1
LEAST, MOST = 0.3, 12.0
SIDE = 420                                                       # width of the table beside the formulas
_classes = {}


def pane_class(QtWidgets, QtGui, QtCore):
    if "pane" in _classes:
        return _classes["pane"]
    import fullseye_view_formula_model as model
    from fullseye_view_widget import language, to_clipboard
    Qt, Signal = QtCore.Qt, QtCore.Signal

    def colour(role, alpha=255):
        c = QtGui.QColor(studio_theme.colour(role))
        c.setAlpha(alpha)
        return c

    glyph_paths = {}

    def glyph(font, g):
        """The outline of a glyph, 1 em = 1, y downwards."""
        key = (id(font), g)
        path = glyph_paths.get(key)
        if path is None:
            path, i = QtGui.QPainterPath(), 0
            path.setFillRule(Qt.FillRule.WindingFill)
            ops, points = font.outline(g)
            p = [(float(x), -float(y)) for x, y in points]
            for op in ops.tolist():
                if op == 0:
                    path.moveTo(*p[i])
                elif op == 1:
                    path.lineTo(*p[i])
                elif op == 2:
                    path.quadTo(*p[i], *p[i + 1])
                elif op == 3:
                    path.cubicTo(*p[i], *p[i + 1], *p[i + 2])
                else:
                    path.closeSubpath()
                i += (1, 1, 2, 3, 0)[op]
            glyph_paths[key] = path
        return path

    def draw_box(painter, box, x, y, ink):
        """*box* with its baseline at (x, y)."""
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ink)
        for m in box.marks:
            if m[0] == "rule":
                painter.drawRect(QtCore.QRectF(x + m[1], y - m[2] - m[4], m[3], m[4]))
                continue
            painter.save()
            try:
                painter.translate(x + m[1], y - m[2])
                painter.scale(m[5], m[5])
                painter.drawPath(glyph(m[3], m[4]))
            finally:
                painter.restore()

    class Canvas(QtWidgets.QAbstractScrollArea):
        def __init__(self, pane):
            super().__init__(pane)
            self.pane = pane
            self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.viewport().setMouseTracking(True)
            self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)

        def resizeEvent(self, _event):
            self.pane.arrange()

        def offset(self):
            return self.horizontalScrollBar().value(), self.verticalScrollBar().value()

        @_guard_paint
        def paintEvent(self, _event):
            with QtGui.QPainter(self.viewport()) as painter:
                painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                dx, dy = self.offset()
                painter.fillRect(self.viewport().rect(), colour("bg1"))
                painter.translate(-dx, -dy)
                self.pane.draw(painter, QtCore.QRectF(dx, dy, self.viewport().width(), self.viewport().height()))
            self.pane.painted.emit(self.pane.serial)

        def _place(self, event):
            dx, dy = self.offset()
            p = event.position()
            return p.x() + dx, p.y() + dy

        def mousePressEvent(self, event):
            if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
                self.pane.click(*self._place(event), keep=event.button() == Qt.MouseButton.RightButton)

        def mouseMoveEvent(self, event):
            over = self.pane.symbol_at(*self._place(event))
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)

        def wheelEvent(self, event):
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.pane.scale(1.15 ** (event.angleDelta().y() / 120))
                event.accept()
                return
            super().wheelEvent(event)

        def keyPressEvent(self, event):
            key = event.key()
            if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus):
                self.pane.scale(1 / 1.15 if key == Qt.Key.Key_Minus else 1.15)
            elif key == Qt.Key.Key_0:
                self.pane.scale(None)
            elif key == Qt.Key.Key_Escape and (self.pane.line is not None or self.pane.key is not None):
                self.pane.choose(None)
            elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down) and len(self.pane.lines) > 1:
                at = self.pane.line if self.pane.line is not None else (-1 if key == Qt.Key.Key_Down else len(self.pane.lines))
                self.pane.choose(max(0, min(len(self.pane.lines) - 1, at + (1 if key == Qt.Key.Key_Down else -1))))
            else:
                super().keyPressEvent(event)

        def contextMenuEvent(self, event):
            event.ignore()                                       # the window has the menu

    class FormulaPane(Overlays, QtWidgets.QWidget):
        kind = "formula"
        COPIES = ("latex", "mathml", "picture", "svg", "text")
        COMMANDS = ("select 2 (the second formula), select none, symbol A (the symbol A of the selected formula), symbol none, larger, smaller, normal")
        painted, status, said, view_changed, selected = Signal(int), Signal(str), Signal(str), Signal(), Signal(object)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.lang = language()
            self.lines, self.serial, self.latest, self.zoom, self.title = [], 0, -1, 1.0, ""
            self.line = self.key = self.layout_ = None
            self.changed, self.spots, self.rows, self.owner = {}, [], [], []
            self.canvas = Canvas(self)
            tips.watch(self.canvas.viewport())
            box = QtWidgets.QVBoxLayout(self)
            box.setContentsMargins(0, 0, 0, 0)
            box.addWidget(self.canvas)
            self.setFocusProxy(self.canvas)
            self.timer = QtCore.QTimer(self, singleShot=True, interval=GLOW)
            self.timer.timeout.connect(self._glow_ends)
            self.glowing = False
            self.file_name = "formula.docx"
            self.actions_by_name = {}
            for name, text, run, keys in (
                    ("copy", "Copy LaTeX", lambda: self._copy_and_say("latex"), ("Ctrl+C",)), ("copy_mathml", "Copy for Word (trial)", lambda: self._copy_and_say("mathml"), ()),
                    ("copy_picture", "Copy as picture", lambda: self._copy_and_say("picture"), ("Ctrl+Shift+C",)), ("copy_svg", "Copy as SVG", lambda: self._copy_and_say("svg"), ()),
                    ("save", "Save…", self.save_dialog, ("Ctrl+S",)), ("larger", "Larger", lambda: self.scale(1.25), ()), ("smaller", "Smaller", lambda: self.scale(0.8), ()),
                    ("fit", "Normal size", lambda: self.scale(None), ()), ("unselect", "Select nothing", lambda: self.choose(None), ())):
                action = QtGui.QAction(model.word(text, self.lang), self)
                if keys:
                    action.setShortcuts([QtGui.QKeySequence(k) for k in keys])
                    self.addAction(action)
                action.triggered.connect(lambda _on=False, run=run: run())
                self.actions_by_name[name] = action
            trial = model.word("Not yet tried with Word itself. The sure way is to save as .docx.", self.lang)
            self.actions_by_name["copy_mathml"].setToolTip(trial)
            self.actions_by_name["copy_mathml"].setStatusTip(trial)

        # -- content ----------------------------------------------------------- #
        def set_content(self, item, serial, keep=True):
            lines = [model.Line(entry) for entry in item["meta"]["lines"]]
            layout = model.Layout(lines, SIZE * self.zoom, 700)       # a letter without a font is said here, before anything changes
            before = self.lines if keep and serial > self.latest else None
            self.changed = model.changes(before, lines)
            same = keep and len(lines) == len(self.lines) and all(a.entry["latex"] == b.entry["latex"] for a, b in zip(lines, self.lines))
            if not same:
                self.line = self.key = None
            self.lines, self.serial, self.latest = lines, serial, max(serial, self.latest)
            self.owner, self.title = [line.owner for line in lines], item["meta"].get("title", "")
            self.layout_ = layout
            self.glowing = bool(self.changed)
            if self.changed:
                self.timer.start()
            self.arrange()
            self._tell()

        def _glow_ends(self):
            self.glowing = False
            self.canvas.viewport().update()

        def _table_of(self):
            """The formula whose symbols the table shows: the selected one, else the first one with values."""
            if self.line is not None and self.lines[self.line].filled:
                return self.line
            return next((i for i, line in enumerate(self.lines) if line.filled), None) if self.line is None else None

        def arrange(self):
            if not self.lines:
                return
            have = any(line.filled for line in self.lines)
            wide = self.canvas.viewport().width()
            self.beside = have and wide >= 760
            room = wide - (SIDE + 14 if self.beside else 0)
            self.layout_ = model.Layout(self.lines, SIZE * self.zoom, room)
            self.spots = self.layout_.rects(self.owner)
            self._side(room if self.beside else 10, 14 if self.beside else self.layout_.height, SIDE if self.beside else min(SIDE, wide - 20))
            width = room + SIDE + 14 if self.beside else self.layout_.width
            if self.beside and self.layout_.width > room:             # a formula that cannot be broken: the table goes below
                self.beside = False
                self._side(10, self.layout_.height, SIDE)
                width = self.layout_.width
            height = max(self.layout_.height, self.side_end + 10)
            view = self.canvas.viewport()
            for bar, whole, part in ((self.canvas.horizontalScrollBar(), width, view.width()), (self.canvas.verticalScrollBar(), height, view.height())):
                bar.setRange(0, max(0, round(whole - part)))
                bar.setPageStep(part)
                bar.setSingleStep(24)
            view.update()

        def _side(self, x, y, width):
            """Where the table of the symbols and the facts about the selected symbol stand."""
            at = self._table_of()
            self.rows, self.side_end, self.panel, self.facts = [], y, None, None
            if at is None:
                return
            line = self.lines[at]
            table = [(row["symbol"], row["name"], row["value"], row["unit"]) for row in line.filled.table()]
            if line.filled.left or line.filled.name:
                import formula_tree
                left = formula_tree.latex(formula_tree.Node("row", line.filled.left)) if line.filled.left else ""
                number = line.filled.plain
                table.append(("=", line.filled.name, number, "", left))
            top = y + 34
            for row in table:
                self.rows.append((at, row, QtCore.QRectF(x + 1, top, width - 2, 34)))
                top += 34
            self.panel = QtCore.QRectF(x, y, width, top - y + 6)
            self.side_end = top + 6
            told = self._folded(self._said_of(at, self.key), width - 24)
            if told:
                self.facts = QtCore.QRectF(x, self.side_end + 12, width, 20 + 24 * len(told)), told
                self.side_end = self.facts[0].bottom()

        def _folded(self, lines, width):
            """The lines, each broken at its spaces so that nothing is cut off in a narrow window."""
            font = QtGui.QFont(self.font())
            font.setPixelSize(14)
            metrics, out = QtGui.QFontMetricsF(font), []
            for line in lines:
                row = ""
                for word in line.split(" "):
                    if row and metrics.horizontalAdvance(row + " " + word) > width:
                        out.append(row)
                        row = "    " + word
                    else:
                        row = row + " " + word if row else word
                out.append(row)
            return out

        def _said_of(self, at, key):
            """Lines about the selected symbol: value, former value, where it was measured."""
            if key is None or self.lines[at].filled is None:
                return []
            f, w = self.lines[at].filled, lambda t: model.word(t, self.lang)
            old = self.changed.get((at, key))
            if key == "=":
                out = ["%s = %s" % (f.name or w("answer"), f.plain)]
                if any("before rounding" in n for n in f.notes):
                    out.append(w("rounded"))
            else:
                row = next(r for r in f.table() if r["symbol"] == key)
                source = row["from"]
                out = ["%s = %s" % (row["name"] or key, " ".join(v for v in (row["value"], row["unit"]) if v))]
                if source.get("region") is not None or source.get("window"):
                    out.append(", ".join("%s %s" % (w(k), source[k]) for k in ("region", "window") if source.get(k) is not None))
                if source.get("op"):
                    out.append("%s: %s" % (w("measured by"), source["op"]))
                out += ["%s: %s" % (k, v) for k, v in source.items() if k not in ("op", "window", "region")]
            if old is not None:
                out.insert(1, "%s: %s" % (w("before"), old))
            return out

        # -- drawing ----------------------------------------------------------- #
        def draw(self, painter, area):
            layout = self.layout_
            if layout is None:
                return
            ink, glow = colour("text"), colour("warn_bg")
            font = QtGui.QFont(self.font())
            font.setPixelSize(12)
            if self.line is not None and self.line < len(layout.bands):
                a, b = layout.bands[self.line]
                right = self.panel.left() - 8 if self.beside and self.panel else max(area.right(), layout.width) - 4
                painter.setPen(QtGui.QPen(colour("accent"), 1.5))
                painter.setBrush(colour("bg2"))
                painter.drawRoundedRect(QtCore.QRectF(5, a, right - 5, b - a), 5, 5)
            accent = colour("accent")
            for key, line, step, (x, y, w, h) in self.spots:
                rect = QtCore.QRectF(x - 3, y - 3, w + 6, h + 6)
                if self.glowing and (line, key) in self.changed and step:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(glow)
                    painter.drawRoundedRect(rect, 3, 3)
                if key == self.key and line == self._table_of():
                    painter.setPen(QtGui.QPen(accent, 1.5))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(rect, 3, 3)
            for part in layout.parts:
                if part.y - part.box.h <= area.bottom() and part.y + part.box.d >= area.top():
                    draw_box(painter, part.box, part.x, part.y, ink)
            painter.setFont(font)
            for text, x, y, _line, what in layout.captions:
                painter.setPen(colour("muted") if what == "step" else ink)
                painter.drawText(QtCore.QPointF(x, y + 12), model.word(text, self.lang) if what == "step" else text)
            painter.setPen(colour("muted"))
            for text, x, y, _line in layout.numbers:
                painter.drawText(QtCore.QPointF(x, y), text)
            self._draw_table(painter, ink, glow, accent)

        def _draw_table(self, painter, ink, glow, accent):
            if self.panel is None:
                return
            import formula_set
            painter.setPen(QtGui.QPen(colour("line"), 1))
            painter.setBrush(colour("bg2"))
            painter.drawRoundedRect(self.panel, 5, 5)
            x, y, width = self.panel.left(), self.panel.top(), self.panel.width()
            columns = [x + 14, x + 0.18 * width, x + 0.48 * width, x + 0.84 * width]
            font = QtGui.QFont(self.font())
            font.setPixelSize(12)
            painter.setFont(font)
            painter.setPen(colour("muted"))
            for at, text in zip(columns, ("symbol", "name", "value", "unit")):
                painter.drawText(QtCore.QPointF(at, y + 21), model.word(text, self.lang))
            font.setPixelSize(14)
            painter.setFont(font)
            metrics = QtGui.QFontMetricsF(font)
            need = max((metrics.horizontalAdvance(row[2]) for _line, row, _rect in self.rows if row[3]), default=0.0)
            columns[2] = min(columns[2], max(columns[1], columns[3] - 10 - need))         # 狭い時は、値でなく名前の方を縮める
            for line, row, rect in self.rows:
                key, name, value, unit = row[:4]
                painter.setPen(Qt.PenStyle.NoPen)
                if key == self.key:
                    painter.setBrush(colour("hover"))
                    painter.drawRect(rect)
                    painter.setBrush(accent)
                    painter.drawRect(QtCore.QRectF(rect.left(), rect.top(), 3, rect.height()))
                ends = [columns[2] - 8, (columns[3] if unit else rect.right()) - 8, rect.right() - 4]
                if self.glowing and (line, key) in self.changed:
                    painter.setBrush(glow)
                    painter.drawRoundedRect(QtCore.QRectF(columns[2] - 5, rect.top() + 4, min(metrics.horizontalAdvance(value), ends[1] - columns[2]) + 10, rect.height() - 8), 3, 3)
                source = row[4] if len(row) > 4 else key
                if source:
                    box = formula_set.typeset(source, 21)
                    if box.w > columns[1] - columns[0] - 6:
                        box = formula_set.typeset(source, max(8, 21 * (columns[1] - columns[0] - 6) / box.w))
                    draw_box(painter, box, columns[0], rect.center().y() + 6, ink)
                painter.setPen(ink)
                for text, at, end in zip((name, value, unit), columns[1:], ends):
                    painter.drawText(QtCore.QPointF(at, rect.center().y() + 5), tips.elided(painter, text, end - at, QtCore.QRectF(at, rect.top(), end - at, rect.height()), metrics))
            if self.facts:
                rect, told = self.facts
                painter.setPen(QtGui.QPen(colour("line"), 1))
                painter.setBrush(colour("bg2"))
                painter.drawRoundedRect(rect, 5, 5)
                painter.setPen(ink)
                for i, text in enumerate(told):
                    painter.drawText(QtCore.QPointF(rect.left() + 14, rect.top() + 27 + 24 * i), tips.elided(painter, text, rect.width() - 24, QtCore.QRectF(rect.left() + 14, rect.top() + 10 + 24 * i, rect.width() - 24, 24), metrics))

        # -- selection ---------------------------------------------------------- #
        def symbol_at(self, x, y):
            """``(line, key)`` of the symbol at this place, in a formula or in the table; else ``None``."""
            for line, row, rect in self.rows:
                if rect.contains(QtCore.QPointF(x, y)):
                    return line, row[0]
            hit = [(w * h, line, key) for key, line, _step, (a, b, w, h) in self.spots if a - 4 <= x <= a + w + 4 and b - 4 <= y <= b + h + 4]
            return min(hit)[1:] if hit else None

        def click(self, x, y, keep=False):
            found = self.symbol_at(x, y)
            if found:
                self.choose(*found)
                return
            inside = self.panel is not None and self.panel.contains(QtCore.QPointF(x, y)) or self.facts and self.facts[0].contains(QtCore.QPointF(x, y))
            if inside or self.layout_ is None:
                return
            line = self.layout_.line_at(x, y)
            if line is None and keep:
                return
            self.choose(line)

        def choose(self, line, key=None):
            self.line, self.key = line, key
            self.arrange()
            self._tell()
            self.selected.emit(self.marked())
            self.view_changed.emit()

        def _tell(self):
            w = lambda t: model.word(t, self.lang)                # noqa: E731
            if self.line is None:
                self.status.emit("")
                return
            text = "%s %d %s" % (w("formula"), self.line + 1, w("selected"))
            told = self._said_of(self.line, self.key)
            self.status.emit(text + ("   " + told[0] if told else ""))

        def marked(self):
            if self.line is None:
                return None
            line = self.lines[self.line]
            out = {"formula": self.line + 1, "latex": line.latex}
            if self.key is not None:
                out["symbol"] = {"symbol": self.key, "text": line.filled.plain} if self.key == "=" else {"symbol": self.key, **line.filled.symbols[self.key]}
            return out

        # -- the window asks ------------------------------------------------------ #
        def describe(self):
            if not self.lines:
                return {}
            values = sum(line.filled is not None for line in self.lines)
            text = "%d formula%s" % (len(self.lines), "" if len(self.lines) == 1 else "s") + (", %d with values" % values if values else "")
            first = self.lines[0].text()
            return {"data": text + ": " + (first if len(first) <= 120 else first[:117] + "...")}

        def view(self):
            return {"zoom": round(self.zoom, 3), "mode": "fit" if self.zoom == 1.0 else "free"} if self.lines else {}

        def set_view(self, zoom=None, at=None, area=None):
            if at is not None or area is not None:
                raise ValueError("a window with formulas takes zoom only: fit or a factor such as 2")
            if zoom is None:
                return
            word = str(zoom).strip().lower()
            if word in ("fit", "1:1"):
                self.scale(None)
                return
            try:
                factor = float(word.rstrip("x"))
            except ValueError:
                raise ValueError("zoom is fit or a factor such as 2, not %r" % (zoom,)) from None
            if not LEAST <= factor <= MOST:
                raise ValueError("the zoom of formulas is %g to %g" % (LEAST, MOST))
            self.zoom = factor
            self.arrange()
            self.view_changed.emit()

        def scale(self, factor):
            self.zoom = 1.0 if factor is None else min(MOST, max(LEAST, self.zoom * factor))
            self.arrange()
            self.view_changed.emit()

        def wish(self):
            if not self.lines:
                return 640, 320
            have = any(line.filled for line in self.lines)
            layout = model.Layout(self.lines, SIZE * self.zoom, 1000)
            width = max(360, layout.width + 20) + (SIDE + 14 if have else 0)
            return round(min(1400, max(width, 760 if have else 0))), round(min(900, max(200, layout.height + 20, 90 + 34 * len(self.rows) + 110 if have else 0)))

        @staticmethod
        def thumbnail(item, width, height):
            image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(colour("bg1"))
            line = model.Line(item["meta"]["lines"][0])
            import formula_set
            _caption, left, sign, right = line.steps[0]
            box = formula_set.Setter(24).row([*left, *([sign] if sign else []), *right], 0)
            share = min(1.0, (width - 8) / max(1.0, box.w), (height - 8) / max(1.0, box.h + box.d))
            with QtGui.QPainter(image) as painter:
                painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                painter.translate((width - share * box.w) / 2, (height + share * (box.h - box.d)) / 2)
                painter.scale(share, share)
                draw_box(painter, box, 0, 0, colour("text"))
            return image

        def tool_actions(self):
            return []

        def menu_actions(self):
            a = self.actions_by_name
            a["unselect"].setEnabled(self.line is not None)
            return [a["copy"], a["copy_mathml"], a["copy_picture"], a["copy_svg"], a["save"], None, a["larger"], a["smaller"], a["fit"], None, a["unselect"]]

        def command(self, text):
            """What the mouse can do, as words."""
            words = text.split() if isinstance(text, str) else [str(w) for w in text]
            if not words or words == ["help"]:
                return self.COMMANDS
            first, rest = words[0].lower(), " ".join(words[1:])
            if first == "select" and rest:
                if rest.lower() == "none":
                    self.choose(None)
                    return "nothing is selected"
                if not rest.isdigit() or not 1 <= int(rest) <= len(self.lines):
                    raise ValueError("select takes the number of a formula from 1 to %d, or none" % len(self.lines))
                self.choose(int(rest) - 1)
                return "formula %s is selected: %s" % (rest, self.lines[self.line].latex)
            if first == "symbol" and rest:
                if rest.lower() == "none":
                    self.choose(self.line)
                    return "no symbol is selected"
                import formula_tree
                at = self._table_of()
                if at is None:
                    raise ValueError("this formula has no values")
                f = self.lines[at].filled
                key = formula_tree.latex(formula_tree.parse(rest))
                left = formula_tree.latex(formula_tree.Node("row", f.left)) if f.left else None
                if key not in f.symbols and key != left:
                    raise ValueError("no symbol %s; the symbols are %s" % (rest, ", ".join([*f.symbols, *([left] if left else [])])))
                self.choose(at, key if key in f.symbols else "=")
                return "; ".join(self._said_of(at, self.key))
            if first in ("larger", "smaller", "normal") and not rest:
                self.scale({"larger": 1.25, "smaller": 0.8, "normal": None}[first])
                return "zoom %g" % round(self.zoom, 2)
            raise ValueError("a window with formulas knows: " + self.COMMANDS)

        # -- out -------------------------------------------------------------------- #
        def data(self):
            import numpy as np
            return [np.array([line.filled.value if line.filled else np.nan for line in self.lines], dtype=np.float64)]

        def _chosen(self):
            if not self.lines:
                raise ValueError("the window is empty")
            return self.lines if self.line is None else [self.lines[self.line]]

        def content_for(self, what):
            """The clipboard content for *what* as a QMimeData; does not touch the clipboard."""
            import formula
            lines = self._chosen()
            data = QtCore.QMimeData()
            if what == "latex":
                data.setText("\n".join(line.latex for line in lines))
            elif what == "text":
                data.setText("\n".join(line.filled.plain if line.filled else line.latex for line in lines))
            elif what == "mathml":
                text = formula.formula_mathml(model.joined(lines))
                data.setText(text)
                for name in ("MathML", "MathML Presentation"):
                    data.setData('application/x-qt-windows-mime;value="%s"' % name, text.encode("utf-8"))
            elif what == "svg":
                text = formula.formula_svg(model.joined(lines))
                data.setText(text)
                data.setData("image/svg+xml", text.encode("utf-8"))
            elif what == "picture":
                import numpy as np
                rgb = np.round(255 * formula.formula_image(model.joined(lines), font_size=64, pad=8, background=(1.0, 1.0, 1.0))[..., :3]).astype(np.uint8).copy()
                image = QtGui.QImage(rgb.data, rgb.shape[1], rgb.shape[0], 3 * rgb.shape[1], QtGui.QImage.Format.Format_RGB888).copy()
                png = QtCore.QBuffer()
                png.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
                image.save(png, "PNG")
                data.setImageData(image)
                data.setData("image/png", png.data())
                data.setData('application/x-qt-windows-mime;value="PNG"', png.data())
            else:
                raise ValueError("copy takes %s, not %r" % (", ".join(self.COPIES), what))
            return data

        def copy(self, what=None):
            what = what or self.COPIES[0]
            self.content_for(what)                               # a mistake is said before the clipboard is touched
            to_clipboard(QtGui, lambda: self.content_for(what))
            if what == "mathml":
                return model.word("copied", self.lang) + ". " + model.word("Not yet tried with Word itself. The sure way is to save as .docx.", self.lang)
            return model.word("copied", self.lang) + (": " + self._chosen()[0].latex if what == "latex" and len(self._chosen()) == 1 else "")

        def save(self, path):
            model.write(path, self._chosen(), self.title)

        def release(self):
            self.timer.stop()
            self.lines, self.layout_, self.spots, self.rows, self.panel, self.facts = [], None, [], [], None, None

        def save_dialog(self):
            """Ask for a file name without blocking the viewer."""
            dialog = QtWidgets.QFileDialog(self.window(), model.word("Save…", self.lang).rstrip("…"), self.file_name,
                                           "Word (*.docx);;PowerPoint (*.pptx);;HTML (*.html);;LaTeX (*.tex);;SVG (*.svg);;PNG (*.png)")
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("docx")
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.filterSelected.connect(lambda name: dialog.setDefaultSuffix(name.partition("*.")[2].rstrip(")")))
            dialog.fileSelected.connect(self._save_and_say)
            self.dialog = dialog
            dialog.open()

        def _copy_and_say(self, what):
            try:
                self.said.emit(self.copy(what))
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(model.word("not copied: %s", self.lang) % (str(exc) or type(exc).__name__))

        def _save_and_say(self, path):
            try:
                self.save(path)
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(model.word("not saved: %s", self.lang) % (str(exc) or type(exc).__name__))
            else:
                self.said.emit(model.word("saved: %s", self.lang) % os.path.basename(path))

    _classes["pane"] = FormulaPane
    return FormulaPane
