# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The window for recorded waveforms: Qt around :class:`fullseye_view_waveform_model.Scope`. Qt is handed in by the caller.

The lines are drawn once for each change; cursors go on top. The values come from ``analog_waveforms.waveform_edges`` in a thread, so that a
long record can be looked at while it is measured.
"""
from __future__ import annotations

import math
import threading

import fullseye_view_tips as tips
import studio_theme
from fullseye_view_chart_draw import paint, qt_width, to_svg
from fullseye_view_overlays import Overlays
from fullseye_view_paint import _guard_paint
from fullseye_view_waveform_model import HELP, Scope, bands, dark_look, measure
from fullseye_view_waveform_words import word

_classes = {}


def _icon(QtGui, QtCore, name, px=40):
    """Line icons on the 20 x 20 grid of the picture window."""
    pm = QtGui.QPixmap(px * 2, px * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(QtCore.Qt.GlobalColor.transparent)
    with QtGui.QPainter(pm) as p:
        s = px / 20.0
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)

        def lines(*points, width=1.7):
            p.setPen(QtGui.QPen(QtGui.QColor(studio_theme.colour("text")), width * s, QtCore.Qt.PenStyle.SolidLine,
                                QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([QtCore.QPointF(x * s, y * s) for x, y in points])
        if name == "trigger":
            lines((3, 15), (9, 15), (11, 5), (17, 5))
            lines((3, 10), (17, 10), width=1.0)
        elif name == "times":
            lines((6.5, 3), (6.5, 17))
            lines((13.5, 3), (13.5, 17))
        elif name == "levels":
            lines((3, 6.5), (17, 6.5))
            lines((3, 13.5), (17, 13.5))
        else:                                                    # the whole record
            lines((3, 6), (3, 14), width=1.2)
            lines((17, 6), (17, 14), width=1.2)
            lines((5.5, 10), (14.5, 10))
    return QtGui.QIcon(pm)


def pane_class(QtWidgets, QtGui, QtCore):
    """The class of the pane (built once per process)."""
    if "pane" in _classes:
        return _classes["pane"]
    from fullseye_view_chart_pane import language
    from fullseye_view_widget import icon as window_icon, to_clipboard
    Qt = QtCore.Qt

    class Canvas(QtWidgets.QWidget):
        """The drawing area. Wheel: time; Ctrl + wheel: height; drag: move, or a cursor; click: the values of that line; double click: everything."""

        scene = ()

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
            return dark_look(self.pane.lang, size, qt_width(self.font(), QtGui))

        def cut_here(self, _point):
            """The texts of the drawing that are cut, for the tooltip."""
            return [] if self.pane.scope is None else tips.in_scene(self.scene, qt_width(self.font(), QtGui))

        def draw_still(self):
            """The lines and the values, once for each change, at the full resolution of the screen."""
            ratio = self.devicePixelRatioF()
            key = self.width(), self.height(), ratio, self.font().toString()
            if self.still is None or self.still_for != key:
                self.scene = self.pane.scope.draw(self.width(), self.height(), self.look(), fine=ratio, quick=self.pane.moving.isActive())
                self.still = QtGui.QPixmap(round(self.width() * ratio), round(self.height() * ratio))
                self.still.setDevicePixelRatio(ratio)
                with QtGui.QPainter(self.still) as painter:
                    paint(self.scene, painter, QtGui, QtCore, self.font())
                self.still_for = key
            return self.still

        @_guard_paint
        def paintEvent(self, _event):
            pane = self.pane
            with QtGui.QPainter(self) as painter:
                if pane.scope is None:
                    painter.fillRect(self.rect(), QtGui.QColor(self.look().ground))
                else:
                    painter.drawPixmap(0, 0, self.draw_still())
                    if "time" not in pane.hidden:
                        paint(pane.scope.draw_over(self.width(), self.height(), self.look()), painter, QtGui, QtCore, self.font())
            pane.painted.emit(pane.serial)

        def mousePressEvent(self, event):
            at = event.position()
            if self.pane.scope is not None and event.button() == Qt.MouseButton.LeftButton:
                self.draw_still()
                self.pane.scope.press(at.x(), at.y())
            event.accept()

        def mouseMoveEvent(self, event):
            scope, at = self.pane.scope, event.position()
            if scope is None:
                return
            if scope.grip is not None:
                if scope.drag(at.x(), at.y()):
                    self.pane.moves()
                    self.still = None
                self.update()
                return
            self.draw_still()
            found = (scope.grip_at(at.x(), at.y()) or ("",))[0]
            self.setCursor({"time": Qt.CursorShape.SizeHorCursor, "level": Qt.CursorShape.SizeVerCursor,
                            "trigger": Qt.CursorShape.SizeVerCursor}.get(found, Qt.CursorShape.ArrowCursor))

        def mouseReleaseEvent(self, event):
            if self.pane.scope is not None and self.pane.scope.grip is not None:
                self.pane.scope.release()
                self.pane.changed()
            event.accept()

        def mouseDoubleClickEvent(self, event):
            self.pane.fit()
            event.accept()

        def wheelEvent(self, event):
            scope, turn = self.pane.scope, event.angleDelta().y() or event.angleDelta().x() or event.pixelDelta().y()
            if scope is not None and turn:
                self.draw_still()
                factor, at = 1.25 ** max(-4.0, min(4.0, turn / 120)), event.position()
                if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                    channel = scope.channel_at(at.x(), at.y())
                    if channel is not None:
                        scope.zoom_height(factor, channel, scope.value_at(at.y(), channel))
                else:
                    scope.zoom(factor, min(max(scope.time_at(at.x()), scope.span[0]), scope.span[1]))
                self.pane.moves()
                self.pane.changed()
            event.accept()

        def keyPressEvent(self, event):
            pane, scope, key = self.pane, self.pane.scope, event.key()
            numbers = (Qt.Key.Key_1, Qt.Key.Key_2, Qt.Key.Key_3, Qt.Key.Key_4)
            if scope is None or event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
                super().keyPressEvent(event)
            elif key in numbers and numbers.index(key) < len(scope.traces):
                scope.choose(numbers.index(key))
                pane.changed()
            elif key == Qt.Key.Key_0:
                pane.fit()
            elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus):
                scope.zoom(0.8 if key == Qt.Key.Key_Minus else 1.25)
                pane.changed()
            elif key == Qt.Key.Key_Escape and (scope.times or scope.levels):
                scope.times = scope.levels = None
                pane.changed()
            else:
                super().keyPressEvent(event)

    class WaveformPane(Overlays, QtWidgets.QWidget):
        """The methods are those of ``fullseye_view_service.PANE``."""

        kind = "waveform"
        COPIES = ("values", "picture")
        COMMANDS = HELP
        painted = QtCore.Signal(int)
        status = QtCore.Signal(str)
        view_changed = QtCore.Signal()
        said = QtCore.Signal(str)
        measured = QtCore.Signal(object)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.scope, self.serial, self.lang, self.busy = None, 0, language(), False
            self.canvas = Canvas(self)
            tips.watch(self.canvas, self.canvas.cut_here)
            layout = QtWidgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(self.canvas)
            self.setFocusProxy(self.canvas)
            self.measured.connect(self._take)
            self.moving = QtCore.QTimer(self)                    # runs while a hand moves the picture; what takes longer is drawn after it
            self.moving.setSingleShot(True)
            self.moving.setInterval(150)
            self.moving.timeout.connect(self._rest)
            self.actions_by_name = {}
            for name, text, run, keys in (
                    ("trigger", "Trigger", self.next_trigger, "T"), ("times", "Time cursors", lambda: self._cursors("times"), "V"),
                    ("levels", "Level cursors", lambda: self._cursors("levels"), "H"), ("fit", "Whole record", self.fit, ""),
                    ("copy", "Copy values", lambda: self._say(lambda: self.copy("values")), "Ctrl+C"),
                    ("copy_picture", "Copy as picture", lambda: self._say(lambda: self.copy("picture")), "Ctrl+Shift+C"),
                    ("save", "Save", self.save_dialog, "Ctrl+S")):
                action = QtGui.QAction(window_icon(QtGui, QtCore, name) if name in ("copy", "save") else _icon(QtGui, QtCore, name)
                                       if name != "copy_picture" else QtGui.QIcon(), word(text, self.lang), self)
                hint = keys or "0"
                action.setToolTip("%s (%s)" % (word(text, self.lang).rstrip(" …"), hint))
                if keys:
                    action.setShortcut(QtGui.QKeySequence(keys))
                    action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
                    self.addAction(action)
                action.setCheckable(name in ("trigger", "times", "levels"))
                action.triggered.connect(lambda _checked=False, r=run: r())
                self.actions_by_name[name] = action

        # -- changes -------------------------------------------------------------------- #
        def changed(self):
            """The one way for every change: draw again, measure the chosen line if it is not yet, tell the window."""
            scope = self.scope
            if scope is None:
                return
            for name, on in (("trigger", scope.trigger), ("times", scope.times), ("levels", scope.levels)):
                self.actions_by_name[name].setChecked(bool(on))
            self._measure()
            self.canvas.still = None
            self.canvas.update()
            self.status.emit(word("hint", self.lang))
            self.view_changed.emit()

        def _measure(self):
            """Ask the operator for the chosen line, one line at a time and beside the window."""
            scope, channel = self.scope, self.scope.chosen
            scope.measuring = channel not in scope.found
            if self.busy or not scope.measuring:
                return
            self.busy = True

            def run(y=scope.traces[channel].given, rate=scope.rate, start=scope.start, lang=self.lang):
                try:
                    found = measure(y, rate, start, lang)
                except Exception as exc:                         # noqa: BLE001 - the person gets the reason, the window stays
                    found = {"refused": "%s: %s" % (type(exc).__name__, exc)}
                try:
                    self.measured.emit((scope, channel, found))
                except RuntimeError:                             # the window was closed meanwhile
                    pass
            threading.Thread(target=run, name="waveform values", daemon=True).start()

        def _take(self, message):
            scope, channel, found = message
            self.busy = False
            scope.found[channel] = found
            if self.scope is not None:                           # another line, or another record, may wait by now
                self.changed()

        def moves(self):
            """The picture is being moved: if there are earlier passes to look at, they wait until it rests."""
            if self.scope is not None and self.scope.aligned:
                self.moving.start()

        def _rest(self):
            self.canvas.still = None
            self.canvas.update()

        def next_trigger(self):
            if self.scope is not None:
                order = (None, "rising", "falling")
                self.scope.set_trigger(order[(order.index(self.scope.trigger) + 1) % 3])
                self.changed()

        def _cursors(self, name):
            scope = self.scope
            if scope is not None:
                if getattr(scope, name):
                    setattr(scope, name, None)
                else:
                    getattr(scope, "set_" + name)()
                self.changed()

        def fit(self):
            if self.scope is not None:
                self.scope.fit()
                self.changed()

        def command(self, text):
            """A line of text does what the hand can do (``HELP``)."""
            if self.scope is None:
                raise ValueError("the window is empty")
            answer = self.scope.do(text if isinstance(text, str) else " ".join(text))
            self.changed()
            return answer

        # -- what every pane offers ----------------------------------------------------- #
        def set_content(self, item, serial, keep=True):
            new, old = Scope(item), self.scope
            if keep and old is not None and new.names == old.names:
                new.take_over(old)
            self.scope, self.serial = new, serial
            self.moves()                                         # the lines first, the look at the earlier passes after them
            self.changed()

        def describe(self):
            scope = self.scope
            if scope is None:
                return {}
            rows, note = scope.rows("en")
            return {"data": "%d line%s, %s" % (len(scope.traces), "s" * (len(scope.traces) > 1), scope.foot("en")),
                    "note": "; ".join(["%s: %s" % (scope.names[scope.chosen], ", ".join(" ".join(filter(None, r)) for r in rows[:9]))] * bool(rows) + [note] * bool(note))}

        def view(self):
            if self.scope is None:
                return {}
            a, b = self.scope.span
            zoom = (self.scope.end - self.scope.start) / (b - a)
            return {"zoom": round(zoom, 3), "mode": "fit" if zoom <= 1.0001 else "free", "area": [float("%.9g" % a), float("%.9g" % b)]}

        def set_view(self, zoom=None, at=None, area=None):
            """*area*: the first and the last time in seconds; *zoom*: "fit" or a factor; *at*: the time for the middle."""
            from fullseye_view_widget import _zoom
            if self.scope is None:
                raise ValueError("the window is empty")

            def numbers(value, count):
                parts = value.replace(";", ",").replace(" ", ",").split(",") if isinstance(value, str) else [value] if not hasattr(value, "__len__") else list(value)
                try:
                    found = [float(v) for v in parts if v != ""]
                except (TypeError, ValueError):
                    found = []
                if len(found) < count or not all(map(math.isfinite, found)):
                    raise ValueError("for a waveform area is the first and the last time in seconds, at is one time")
                return found
            if area is not None:
                a, b = numbers(area, 2)[:2]
                if a >= b:
                    raise ValueError("for a waveform area is the first and the last time in seconds, at is one time")
                self.scope.show_span(a, b)
            if zoom is not None:
                scale = _zoom(zoom)
                if scale in ("fit", "1:1"):
                    self.scope.fit()
                else:
                    self.scope.zoom(scale[0] if isinstance(scale, tuple) else scale / self.view()["zoom"])
            if at is not None:
                (a, b), middle = self.scope.span, numbers(at, 1)[0]
                self.scope.show_span(middle - (b - a) / 2, middle + (b - a) / 2)
            self.changed()

        @staticmethod
        def thumbnail(item, width, height):
            """The lines, small, for the strip of results."""
            scope, ratio = Scope({**item, "meta": {**item["meta"], "trigger": None}}), 2
            look = dark_look()
            image = QtGui.QImage(width * ratio, height * ratio, QtGui.QImage.Format.Format_RGB32)
            image.fill(QtGui.QColor(look.ground))
            tall = image.height() / len(scope.traces)
            with QtGui.QPainter(image) as painter:
                painter.setPen(Qt.PenStyle.NoPen)
                for i, trace in enumerate(scope.traces):
                    lows, highs = trace.columns(0, (trace.y.size - 1) / image.width(), image.width())
                    column, upper, lower = bands(lows[None], highs[None], (0, i * tall, image.width(), tall), *scope.heights[i], 2.0)
                    painter.setBrush(QtGui.QColor(look.curves[i]))
                    painter.drawRects([QtCore.QRectF(x, y, 1, z - y) for x, y, z in zip(column.tolist(), upper.tolist(), lower.tolist(), strict=True)])
            return image

        def tool_actions(self):
            return [self.actions_by_name[n] for n in ("trigger", "times", "levels", "fit", "copy", "save")]

        def menu_actions(self):
            a = self.actions_by_name
            return [a["copy"], a["copy_picture"], None, a["trigger"], a["times"], a["levels"], a["fit"], None, a["save"]]

        def contextMenuEvent(self, event):
            """The menu when the pane is used without a viewer window."""
            menu = QtWidgets.QMenu(self)
            menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            for action in self.menu_actions():
                menu.addSeparator() if action is None else menu.addAction(action)
            menu.popup(event.globalPos())

        def wish(self):
            return 1180, 640

        def data(self):
            """The samples as they were given: ``window:NAME`` as a source hands them on."""
            return [] if self.scope is None else [t.given for t in self.scope.traces]

        def marked(self):
            """The chosen line and the places of the cursors."""
            scope = self.scope
            if scope is None or not (scope.times or scope.levels):
                return None
            return {"line": scope.names[scope.chosen], **({"times": list(scope.times)} if scope.times else {}),
                    **({"levels": list(scope.levels)} if scope.levels else {}),
                    "value": ", ".join("%s: %s" % row for row in scope.cursor_rows("en"))}

        def present(self):
            return ("time",) if self.scope is not None and (self.scope.times or self.scope.levels) else ()

        def overlays_changed(self):
            self.canvas.update()

        def whole(self, fine=1.0):
            """The drawing of the window in its size, as it is seen."""
            self.canvas.ensurePolished()
            size, look = (max(160, self.canvas.width()), max(120, self.canvas.height())), self.canvas.look()
            return self.scope.draw(*size, look, fine=fine) if "time" in self.hidden else self.scope.scene(*size, look, fine)

        def image(self, scale):
            scene = self.whole(scale)
            image = QtGui.QImage(round(scene.size[0] * scale), round(scene.size[1] * scale), QtGui.QImage.Format.Format_RGB32)
            image.setDevicePixelRatio(scale)
            with QtGui.QPainter(image) as painter:
                paint(scene, painter, QtGui, QtCore, self.canvas.font())
            return image

        def copy(self, what=None):
            what = what or self.COPIES[0]
            if self.scope is None:
                raise ValueError("the window is empty")
            if what not in self.COPIES:
                raise ValueError("copy takes %s, not %r" % (", ".join(self.COPIES), what))
            if what == "values" and self.scope.chosen not in self.scope.found:
                raise ValueError(word("measuring", self.lang))
            text, image, png = self.scope.text(self.lang), None, QtCore.QBuffer()
            if what == "picture":
                image = self.image(2.0)
                png.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
                image.save(png, "PNG")

            def content():
                data = QtCore.QMimeData()
                if image is None:
                    data.setText(text)
                else:
                    data.setImageData(image)
                    data.setData("image/png", png.data())
                return data
            to_clipboard(QtGui, content)
            return word("copied", self.lang)

        def save(self, path):
            """``.png`` and ``.svg``: what is seen; ``.csv``: the values of the chosen line."""
            if self.scope is None:
                raise ValueError("the window is empty")
            ending = str(path).lower().rpartition(".")[2]
            if ending == "png":
                if not self.image(2.0).save(str(path), "PNG"):
                    raise OSError("the picture could not be written: %s" % path)
            elif ending == "svg":
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(to_svg(self.whole(2.0), self.lang, title=", ".join(self.scope.names)))
            elif ending == "csv":
                import csv
                if self.scope.chosen not in self.scope.found:
                    raise ValueError(word("measuring", self.lang))
                with open(path, "w", encoding="utf-8-sig", newline="") as f:
                    csv.writer(f).writerows(line.split("\t") for line in self.scope.text(self.lang).splitlines())
            else:
                raise ValueError("a waveform is saved as .png, .svg or .csv, not %r" % str(path))

        def release(self):
            """The window closes."""
            self.moving.stop()
            self.scope = self.canvas.still = None

        # -- for the window ------------------------------------------------------------- #
        def save_dialog(self):
            """Ask for a file name without blocking the viewer (no nested event loop)."""
            if self.scope is None:
                return
            dialog = QtWidgets.QFileDialog(self.window(), word("Save", self.lang).rstrip(" …"), "waveform.png", "PNG (*.png);;SVG (*.svg);;CSV (*.csv)")
            dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("png")
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.filterSelected.connect(lambda name: dialog.setDefaultSuffix(name.partition("*.")[2].rstrip(")")))
            dialog.fileSelected.connect(self._save_and_say)
            self.dialog = dialog
            dialog.open()

        def _save_and_say(self, path):
            import os

            def run():
                self.save(path)
                return word("saved: %s", self.lang, os.path.basename(path))
            self._say(run)

        def _say(self, run):
            try:
                self.said.emit(run())
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason, the window stays
                self.said.emit(word("failed: %s", self.lang, str(exc) or type(exc).__name__))

    _classes["pane"] = WaveformPane
    return WaveformPane
