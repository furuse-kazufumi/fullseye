# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What the mouse reads is what is seen under it: in the window of the results and in Studio, at every zoom, on fine screens too.

The truth is the drawing. Each pixel of the test picture tells its own x, y by its colour; the window is drawn, and at places where a pixel of the
picture begins the mouse is moved there. A screen of 125 % needs a process of its own: this file started as a program.
"""
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

WIDE, HIGH, ZOOMS = 500, 400, (1, 1.25, 4 / 3, 1.5, 2, 2.5, 3, 3.7, 8, 33.3)
SMALL = (0.4, 0.75)                                              # Studio draws one pixel of the picture there; the result window a mean


def places():
    y, x = np.mgrid[:HIGH, :WIDE]
    return np.stack([x % 256, y % 256, (x // 256) * 60 + (y // 256) * 120], -1).astype(np.uint8)


CODE = places()


class Desk:
    """A widget in a window, not in its corner: at 125 % it begins between two pixels of the screen."""

    def __init__(self, thing, part, size=(523, 431)):
        from PySide6 import QtCore, QtGui, QtWidgets
        self.core, self.gui, self.app = QtCore, QtGui, QtWidgets.QApplication.instance()
        self.window, self.thing, self.part = QtWidgets.QWidget(), thing, part
        thing.setParent(self.window)
        thing.setGeometry(37, 23, *size)
        self.window.resize(size[0] + 60, size[1] + 60)
        self.window.show()
        self.app.processEvents()
        self.ratio = self.window.devicePixelRatioF()

    def corner(self):
        at = self.part.mapTo(self.window, self.core.QPoint(0, 0))
        return at.x(), at.y()

    def drawing(self):
        self.app.processEvents()
        image = self.window.grab().toImage().convertToFormat(self.gui.QImage.Format.Format_RGB888)
        data = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
        return data[:, :3 * image.width()].reshape(image.height(), image.width(), 3).astype(int)

    def seen(self):
        """``(x, y, there)`` for each pixel of the screen: the pixel of the picture that is drawn; *there*: is it the picture at all?"""
        seen = self.drawing()
        part = np.round(seen[..., 2] / 60).astype(int)
        x, y = np.minimum(seen[..., 0] + 256 * (part % 2), WIDE - 1), np.minimum(seen[..., 1] + 256 * (part // 2), HIGH - 1)
        there, (left, top) = (seen == CODE[y, x]).all(-1), self.corner()
        inside = np.zeros_like(there)
        inside[math.ceil((top + 45) * self.ratio):math.floor((top + self.part.height() - 45) * self.ratio),
               math.ceil((left + 1) * self.ratio):math.floor((left + self.part.width() - 60) * self.ratio)] = True      # buttons may stand elsewhere
        return x, y, there & inside

    def edges(self, count, random):
        """Places where another pixel of the picture begins, as ``(col, row, x, y)``."""
        x, y, there = self.seen()
        near = there.copy()
        near[1:-1, 1:-1] &= ((x[1:-1, 1:-1] != x[1:-1, :-2]) | (x[1:-1, 1:-1] != x[1:-1, 2:])) & ((y[1:-1, 1:-1] != y[:-2, 1:-1]) | (y[1:-1, 1:-1] != y[2:, 1:-1]))
        near[1:-1, 1:-1] &= there[1:-1, :-2] & there[1:-1, 2:] & there[:-2, 1:-1] & there[2:, 1:-1]
        spots = np.argwhere(near)
        return [(int(c), int(r), int(x[r, c]), int(y[r, c])) for r, c in spots[random.integers(0, len(spots), count)]] if len(spots) else []

    def send(self, kind, col, row, held=False, keys=None):
        """An event as the system sends it: a pixel of the screen, in the units of the widget."""
        Qt, kinds, (left, top) = self.core.Qt, self.core.QEvent.Type, self.corner()
        at = self.core.QPointF(col / self.ratio - left, row / self.ratio - top)
        button = Qt.MouseButton.NoButton if kind == "MouseMove" else Qt.MouseButton.LeftButton
        event = self.gui.QMouseEvent(getattr(kinds, kind), at, self.core.QPointF(self.part.mapToGlobal(at)), button,
                                     Qt.MouseButton.LeftButton if held else Qt.MouseButton.NoButton, keys or Qt.KeyboardModifier.NoModifier)
        self.app.sendEvent(self.part, event)

    def click(self, col, row):
        self.send("MouseMove", col, row)
        self.send("MouseButtonPress", col, row, True)
        self.send("MouseButtonRelease", col, row)

    def drag(self, one, other, keys=None):
        self.send("MouseButtonPress", *one[:2], True, keys)
        for i in range(1, 5):
            self.send("MouseMove", *(round(a + (b - a) * i / 4) for a, b in zip(one[:2], other[:2])), True, keys)
        self.send("MouseButtonRelease", *other[:2], False, keys)


def pixels(one, other):
    """x, y, width, height of a drag between two places."""
    left, top = min(one[2], other[2]), min(one[3], other[3])
    return [left, top, abs(one[2] - other[2]) + 1, abs(one[3] - other[3]) + 1]


class Tally:
    def __init__(self):
        self.count, self.wrong = {}, []

    def add(self, what, zoom, told, true, place):
        self.count[what] = self.count.get(what, 0) + 1
        told = None if told is None else [float(v) if isinstance(v, float) else int(v) for v in told]
        if told is None or len(told) != len(true) or max(abs(a - b) for a, b in zip([0, *told], [0, *true])) > 1e-3:
            self.wrong.append([what, round(zoom, 3), list(place), told, [v if isinstance(v, float) else int(v) for v in true]])


def corners():
    return (0, 0), (251.3, 199.7), (WIDE, HIGH)


def studio_views(tally, random):
    from PySide6 import QtCore, QtGui, QtWidgets
    import studio
    picture = QtGui.QPixmap.fromImage(QtGui.QImage(CODE.tobytes(), WIDE, HIGH, 3 * WIDE, QtGui.QImage.Format.Format_RGB888))
    shift = QtCore.Qt.KeyboardModifier.ShiftModifier

    def through(desk, view, name, move, click=None, frame=None):
        for zoom in (*SMALL, *ZOOMS):
            for at in corners():
                view.setTransform(QtGui.QTransform.fromScale(zoom, zoom))
                view.centerOn(*at)
                spots = desk.edges(5, random)
                for col, row, x, y in spots:
                    desk.send("MouseMove", col, row)
                    tally.add(name + ", moved", zoom, move(), (x, y), (col, row))
                    if click:
                        desk.click(col, row)
                        tally.add(name + ", clicked", zoom, click(), (x, y), (col, row))
                if frame and zoom * desk.ratio >= 1 and len(spots) > 1 and all(abs(spots[0][i] - spots[1][i]) > 5 * desk.ratio for i in (0, 1)) and all(
                        abs(spots[0][i] - spots[1][i]) > 1 for i in (2, 3)):
                    desk.drag(spots[0], spots[1], shift)
                    tally.add(name + ", area", zoom, frame(), pixels(spots[0], spots[1]), spots[0][:2] + spots[1][:2])
        desk.window.close()

    told = {}
    view = studio._image_view_class(QtWidgets, QtGui, QtCore)()
    view.set_pixmap(picture)
    view.set_data(CODE)
    view.hover_cb = lambda x, y, value: told.update(move=(x, y))
    view.click_cb = lambda x, y: told.update(click=(x, y))
    view.roi_cb = lambda r: told.update(area=r and (r[0], r[1], r[2] - r[0], r[3] - r[1]))
    through(Desk(view, view.viewport()), view, "Studio", lambda: told.pop("move", None), lambda: told.pop("click", None), lambda: told.pop("area", None))
    view = studio._zoom_view_class(QtWidgets, QtGui, QtCore)()
    view.set_pixmap(picture)
    view.on_hover = lambda x, y: told.update(move=(math.floor(x + 0.5), math.floor(y + 0.5)))
    through(Desk(view, view.viewport()), view, "Studio viewer", lambda: told.pop("move", None))
    view = studio._sync_view_class(QtWidgets, QtGui, QtCore)()
    view.set_source(picture)
    desk = Desk(view, view.viewport())

    class Group:
        def notify_cursor(self, _view, at):
            told.update(move=tuple(map(math.floor, at)))

        def notify_view(self, *_):
            pass
    view._sync_group = Group()
    through(desk, view, "Studio compare", lambda: told.pop("move", None))


def result_window(tally, random):
    """The picture, the regions over it, the sequence."""
    from PySide6 import QtCore, QtGui, QtWidgets
    import fullseye_view_features_model as regions
    import fullseye_view_features_pane
    import fullseye_view_video_model as video
    import fullseye_view_video_pane
    import fullseye_view_widget
    kit, shift = (QtWidgets, QtGui, QtCore), QtCore.Qt.KeyboardModifier.ShiftModifier

    pane = fullseye_view_widget.pane_class(*kit)()
    pane.set_content({"meta": {"type": "uint8", "low": 0, "high": 255}, "arrays": [CODE]}, 1)
    canvas = pane.canvas
    desk = Desk(pane, canvas.viewport())
    canvas.hidden = ("mark", "grid")
    for zoom in ZOOMS:
        for at in corners():
            canvas.setTransform(QtGui.QTransform.fromScale(zoom, zoom))
            canvas.mode = "free"
            canvas.centerOn(*at)
            spots = desk.edges(5, random)
            for col, row, x, y in spots:
                desk.send("MouseMove", col, row)
                tally.add("picture, moved", zoom, canvas.cursor, (x, y), (col, row))
                canvas.mark = None
                desk.click(col, row)
                tally.add("picture, marked", zoom, canvas.mark, (x, y), (col, row))
            for one, other in ((spots[0], spots[1]), (spots[1], spots[0])):
                if min(abs(one[i] - other[i]) for i in (2, 3)) > 0 and max(abs(one[i] - other[i]) for i in (0, 1)) > 6 * desk.ratio:
                    desk.drag(one, other, shift)
                    tally.add("picture, area", zoom, canvas.mark, pixels(one, other), one[:2] + other[:2])
    desk.window.close()
    pane.release()

    labels = np.zeros((HIGH, WIDE), np.int32)
    labels[180:220, 230:270] = np.arange(1, 1601).reshape(40, 40)      # each pixel a region of its own
    pane = fullseye_view_features_pane.pane_class(*kit)()
    pane.set_content(regions.pack(labels, image=CODE), 1)
    canvas, told = pane.canvas, {}
    desk = Desk(pane, canvas, (1150, 560))
    canvas.clicked.connect(lambda x, y, _how: told.update(click=(x, y)))
    canvas.framed.connect(lambda area, _how: told.update(area=area))
    canvas.sketched.connect(lambda kind, numbers: told.update({kind: numbers}))
    canvas.overlay = lambda: None                                # the picture alone
    canvas._draw_marks = lambda _pen: None
    for zoom in ZOOMS:
        for at in corners():
            canvas.middle = at
            canvas.set_scale(zoom)
            canvas._sharpen()
            spots = desk.edges(5, random)
            for col, row, x, y in spots:
                desk.click(col, row)
                tally.add("regions, moved", zoom, canvas.cursor, (x, y), (col, row))
                tally.add("regions, clicked", zoom, told.pop("click", None), (x, y), (col, row))
                number = int(labels[y, x])
                tally.add("regions, chosen", zoom, sorted(pane.model.numbers[pane.model.selected].tolist()), [number] if number else [], (col, row))
            one, other = spots[:2]
            if max(abs(one[i] - other[i]) for i in (0, 1)) > 6 * desk.ratio:
                desk.drag(one, other, shift)
                tally.add("regions, frame", zoom, told.pop("area", None), pixels(one, other), one[:2] + other[:2])
                for kind in ("rect", "circle"):
                    canvas.sketch = kind
                    desk.drag(one, other)
                    numbers = told.pop(kind, None)
                    if kind == "rect":
                        tally.add("regions, drawn rectangle", zoom, numbers, pixels(one, other), one[:2] + other[:2])
                    else:                                        # its middle lies in the pixel that is seen or on the border of it; 0 is the middle of the first
                        beside = [max(0.0, abs(v - true) - 0.5) for v, true in zip(numbers[:2], one[2:])] if numbers else None
                        tally.add("regions, drawn circle", zoom, beside, (0, 0), one[:2])
    desk.window.close()
    pane.release()

    pane = fullseye_view_video_pane.pane_class(*kit)()
    pane.set_content(video.pack(np.stack([CODE, CODE]), kind="video"), 1)
    canvas = pane.canvas
    desk = Desk(pane, canvas)
    pane.hidden = ("mark",)
    for _ in range(2000):
        if pane.model.complete():
            break
        desk.app.processEvents()
        QtCore.QThread.msleep(5)
    for zoom in ZOOMS:
        for at in corners():
            pane.model.set_view(zoom=zoom, at=at)
            canvas.update()
            for col, row, x, y in desk.edges(5, random):
                pane.model.point = None
                desk.click(col, row)
                tally.add("sequence, moved", zoom, canvas.cursor, (x, y), (col, row))
                tally.add("sequence, marked", zoom, pane.model.point, (x, y), (col, row))
    desk.window.close()
    pane.release()


def both_ways(tally, random):
    """The same two places, drawn to the lower right and to the upper left (and across): the same pixels, also for a part of one pixel, at the sides of the
    picture and with an end outside it."""
    from PySide6 import QtCore, QtGui, QtWidgets
    import fullseye_view_features_model as regions
    import fullseye_view_features_pane
    import fullseye_view_video_model as video
    import fullseye_view_video_pane
    import fullseye_view_widget
    import studio
    kit, shift = (QtWidgets, QtGui, QtCore), QtCore.Qt.KeyboardModifier.ShiftModifier

    def compare(name, desk, place, read, keys=shift, least=2, narrow=0):
        """*place(zoom, at)* sets the view, *read()* gives the area of the last drag; *least*: the smallest side that is taken for an area;
        *narrow*: a rubber band of fewer whole points of the window than this is a click."""
        for zoom in (0.4, 1, 1.25, 3.7, 8, 33.3):
            for at in corners():
                place(zoom, at)
                x, y, there = desk.seen()
                rows, cols = np.nonzero(there)
                if not len(rows):
                    continue
                spots = [(int(cols[k]), int(rows[k])) for k in random.integers(0, len(rows), 4)]
                spots += [(int(cols.min()), int(rows.min())), (int(cols.max()), int(rows.max()))]     # the sides of the picture or of the window
                pairs = [(spots[0], spots[1]), (spots[2], spots[3]), (spots[4], spots[5]), (spots[4], spots[0]), (spots[5], spots[1])]
                col, row = spots[2]
                same = np.argwhere(there & (x == x[row, col]) & (y == y[row, col]))
                pairs.append(((int(same[0, 1]), int(same[0, 0])), (int(same[-1, 1]), int(same[-1, 0]))))       # one pixel of the picture
                pairs.append(((col, row), (col, row)))
                if at == (0, 0) and spots[4][0] > (desk.corner()[0] + 12) * desk.ratio:
                    pairs.append(((spots[4][0] - 9, spots[4][1]), spots[0]))         # an end outside
                for one, other in pairs:
                    told = []
                    for a, b in ((one, other), (other, one), ((one[0], other[1]), (other[0], one[1])), ((other[0], one[1]), (one[0], other[1]))):
                        desk.drag(a, b, keys)
                        told.append(read())
                    tally.add(name + ", both ways", zoom, [v for t in told for v in (t or (-1,) * 4)], list(told[0] or (-1,) * 4) * 4, one + other)
                    ends = [(x[r, c], y[r, c]) for c, r in (one, other)]
                    far = max(abs(one[i] - other[i]) for i in (0, 1)) > 6 * desk.ratio
                    if zoom * desk.ratio >= 1 and far and all(there[r, c] for c, r in (one, other)):
                        true = pixels(one + ends[0], other + ends[1])
                        if min(abs(math.floor(one[i] / desk.ratio + 0.5) - math.floor(other[i] / desk.ratio + 0.5)) + 1 for i in (0, 1)) < narrow:
                            true = (-1,) * 4
                        tally.add(name + ", the pixels", zoom, told[0] or (-1,) * 4, true if min(true[2:]) >= least else (-1,) * 4, one + other)
        desk.window.close()

    told = {}
    view = studio._image_view_class(QtWidgets, QtGui, QtCore)()
    view.set_pixmap(QtGui.QPixmap.fromImage(QtGui.QImage(CODE.tobytes(), WIDE, HIGH, 3 * WIDE, QtGui.QImage.Format.Format_RGB888)))
    view.set_data(CODE)
    view.roi_cb = lambda r: told.update(area=r and (r[0], r[1], r[2] - r[0], r[3] - r[1]))

    def free(canvas):
        def place(zoom, at):
            canvas.setTransform(QtGui.QTransform.fromScale(zoom, zoom))
            canvas.mode = "free"
            canvas.centerOn(*at)
        return place
    compare("Studio", Desk(view, view.viewport()), free(view), lambda: told.pop("area", None), narrow=3)

    pane = fullseye_view_widget.pane_class(*kit)()
    pane.set_content({"meta": {"type": "uint8", "low": 0, "high": 255}, "arrays": [CODE]}, 1)
    pane.canvas.hidden = ("mark", "grid")
    compare("picture", Desk(pane, pane.canvas.viewport()), free(pane.canvas), lambda: pane.canvas.mark if len(pane.canvas.mark or ()) == 4 else None)
    pane.release()

    labels = np.zeros((HIGH, WIDE), np.int32)
    labels[180:220, 230:270] = 1
    pane = fullseye_view_features_pane.pane_class(*kit)()
    pane.set_content(regions.pack(labels, image=CODE), 1)
    canvas = pane.canvas
    canvas.framed.connect(lambda area, _how: told.update(area=area))
    canvas.sketched.connect(lambda kind, numbers: told.update(rect=numbers))
    canvas.overlay = lambda: None
    canvas._draw_marks = lambda _pen: None

    def scaled(zoom, at):
        canvas.middle = at
        canvas.set_scale(zoom)
        canvas._sharpen()
    desk = Desk(pane, canvas, (1150, 560))
    close, desk.window.close = desk.window.close, lambda: None
    compare("regions, frame", desk, scaled, lambda: told.pop("area", None), least=1)
    drag = desk.drag

    def drawn(one, other, keys=None):
        canvas.sketch = "rect"
        drag(one, other, keys)
        canvas.sketch = None
    desk.drag = drawn
    compare("regions, rectangle", desk, scaled, lambda: told.pop("rect", None), keys=None, least=1)
    close()
    pane.release()

    pane = fullseye_view_video_pane.pane_class(*kit)()
    pane.set_content(video.pack(np.stack([CODE, CODE]), kind="video"), 1)
    desk = Desk(pane, pane.canvas)
    pane.hidden = ("mark",)
    for _ in range(2000):
        if pane.model.complete():
            break
        desk.app.processEvents()
        QtCore.QThread.msleep(5)

    def moved(zoom, at):
        pane.model.set_view(zoom=zoom, at=at)
        pane.canvas.update()
    compare("sequence", desk, moved, lambda: pane.model.point if len(pane.model.point or ()) == 4 else None)
    pane.release()


def charts(tally, random):
    """The histogram of a picture without odd values: a bar stands where the value under the mouse is even. Then a line over the picture: the distance."""
    from PySide6 import QtCore, QtGui, QtWidgets
    import fullseye_view_chart_model as chart
    import fullseye_view_chart_pane
    values = (np.arange(256 * 200) % 128 * 2).astype(np.uint8).reshape(200, 256)
    pane = fullseye_view_chart_pane.pane_class(QtWidgets, QtGui, QtCore)()
    pane.set_content(chart._packed(values, "test"), 1)
    desk, model = Desk(pane, pane.canvas, (823, 431)), pane.model
    left = desk.corner()[0]
    for wide in (128, 61.3, 20.7):
        model._zoom_histogram(70.4, 70.4 + wide)
        pane.changed(static=True, selection=False)
        drawing = desk.drawing()
        px, py, pw, ph = model.frame["plot"]
        row = round((desk.corner()[1] + py + ph - 6) * desk.ratio)
        line = drawing[row]
        first, last = (math.ceil((left + px) * desk.ratio) + 3, math.floor((left + px + pw) * desk.ratio) - 3)
        colours, often = np.unique(line[first:last], axis=0, return_counts=True)
        inside, ground = colours[np.argsort(often)[-2:]]         # the two most frequent ones; a pixel that a side of a bar crosses has another
        if (ground != drawing[round((desk.corner()[1] + py + 3) * desk.ratio), first]).any():
            inside, ground = ground, inside
        bar, none = (line == inside).all(1), (line == ground).all(1)
        for col in random.integers(first, last, 60).tolist():
            if not bar[col] and not none[col]:
                continue
            desk.send("MouseMove", col, row)
            even = int(model.pointer[0]) % 2 == 0
            tally.add("histogram, read", round(pw / wide, 3), [int(even)], [int(bar[col])], (col, row))
            place = (col + 0.5 - math.floor(left * desk.ratio + 0.5)) / desk.ratio      # the sides of the bars are as wide as the error would be: the number, too
            true = model.frame["c0"] + (place - px) / pw * (model.frame["c1"] - model.frame["c0"])
            tally.add("histogram, the number", round(pw / wide, 3), [float(model.pointer[0])], [float(true)], (col, row))
        for col, true in ((px, model.frame["c0"]), (px + pw, model.frame["c1"])):
            desk.send("MouseMove", math.floor(math.floor(left * desk.ratio + 0.5) + col * desk.ratio), row)
            tally.add("histogram, the ends", round(pw / wide, 3), [float(model.pointer[0])], [float(true)], (col, row))
    desk.window.close()
    pane.release()


def space(tally, random):
    """A sloping plate: the point that is named lies under the middle of the pixel, before and after the edges are made smooth."""
    from PySide6 import QtCore, QtGui, QtWidgets
    import fullseye_view3d as v3
    corners_ = np.array([[x, y, 0.3 * x - 0.2 * y] for x, y in ((-10, -7.5), (10, -7.5), (10, 7.5), (-10, 7.5))])
    pane = v3.pane_class(QtWidgets, QtGui, QtCore)()
    pane.set_content(v3.pack((corners_, [[0, 1, 2], [0, 2, 3]]), kind="mesh"), 1)
    desk = Desk(pane, pane)
    corner = desk.corner()
    shift = [math.floor(o * desk.ratio + 0.5) for o in corner]    # the ready picture lies on whole pixels of the window
    for fine in (False, True):
        for _ in range(40):
            col, row = (int(o * desk.ratio + (0.42 + 0.16 * f) * n * desk.ratio) for o, f, n in zip(corner, random.random(2), (pane.width(), pane.height())))
            pane._fine_timer.stop()
            pane._frame, pane._fine = None, fine
            pane._now()
            pane.mark = None
            desk.click(col, row)
            wide, high = round(pane.width() * desk.ratio), round(pane.height() * desk.ratio)
            hit = pane.mark
            x, y = (float(v[0]) for v in pane.camera().project(pane.scene.place(hit["at"])[None], wide, high, desk.ratio)[:2]) if hit else (-9, -9)
            tally.add("space, %s" % ("smooth" if fine else "first"), 1, [x, y], [col - shift[0] + 0.5, row - shift[1] + 0.5], (col, row))
    desk.window.close()
    pane.release()


def program():
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication([])
    tally, random = Tally(), np.random.default_rng(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
    for part in (studio_views, result_window, both_ways, charts, space):
        part(tally, random)
    print(json.dumps({"ratio": app.primaryScreen().devicePixelRatio(), "count": tally.count, "wrong": tally.wrong}))
    sys.stdout.flush()
    os._exit(0)


@pytest.mark.parametrize("ratio", [1, 1.25, 1.5, 2])
def test_what_is_read_is_what_is_drawn_there(ratio):
    pytest.importorskip("PySide6")
    root = str(Path(__file__).resolve().parents[1])
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_SCALE_FACTOR": str(ratio), "FULLSEYE_VIEW_OFFSCREEN": "1", "PYTHONPATH": root, "PYTHONUTF8": "1"}
    done = subprocess.run([sys.executable, __file__], capture_output=True, text=True, encoding="utf-8", env=env, cwd=root, timeout=600)
    assert done.returncode == 0 and done.stdout.strip(), done.stderr[-3000:]
    found = json.loads(done.stdout.strip().splitlines()[-1])
    assert found["ratio"] == ratio
    assert found["count"].pop("histogram, the ends") == 6
    assert len(found["count"]) == 30 and min(found["count"].values()) >= 10, found["count"]
    # Qt draws an enlarged picture in steps of 1/65536 of its pixel. Over a line these add up to a hundredth of a pixel: where a border lies that near
    # to the middle of a pixel of the screen, the drawing itself is one beside. At whole zooms and simple fractions there is none.
    fine = [w for w in found["wrong"] if w[1] > 3 and not w[0].startswith("histogram") and not w[0].endswith("both ways") and ratio % 1 and w[3] and max(abs(a - b) for a, b in zip(w[3], w[4])) == 1]
    bad = [w for w in found["wrong"] if w not in fine]
    assert not bad and len(fine) <= 0.01 * sum(found["count"].values()), "%d of %d, the first: %s" % (
        len(found["wrong"]), sum(found["count"].values()), (bad or fine)[:8])


def test_a_cell_and_a_bar_are_what_is_seen_and_the_nearest_point_stays():
    pytest.importorskip("PySide6")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import fullseye_plot as plots
    import fullseye_plot_pane

    def shown(*args, **options):
        pane = fullseye_plot_pane.pane_class(QtWidgets, QtGui, QtCore)()
        pane.set_content(plots.pack(*args, **options), 1)
        desk = Desk(pane, pane.canvas, (703, 431))
        desk.drawing()
        return pane, desk
    assert app is not None
    random = np.random.default_rng(3)
    chess = (np.indices((31, 47)).sum(0) % 2).astype(float)
    pane, desk = shown(chess, "heatmap")
    view, (left, top) = pane.seen, desk.corner()
    x, y, w, h = view.frame["panels"][0]["box"]
    drawing, known = desk.drawing(), {}
    for col, row in zip(random.integers(left + x + 1, left + x + w - 1, 300).tolist(), random.integers(top + y + 1, top + y + h - 1, 300).tolist()):
        desk.send("MouseMove", col, row)
        cell = view.at(*view.pointer)[1]
        known.setdefault(tuple(drawing[row, col]), set()).add(int(chess.flat[cell]))
    plain = [v for v in known.values()]
    assert sorted(map(sorted, plain)) == [[0], [1]], known       # each colour of the drawing is one value
    desk.window.close()
    pane.release()

    pane, desk = shown(random.random(40), "individuals")
    view, (left, top) = pane.seen, desk.corner()
    x, y, w, h = view.frame["panels"][0]["box"]
    places = np.column_stack((random.integers(left + x, left + x + w, 200), random.integers(top + y, top + y + h, 200))).tolist()
    assert len(places) == 200
    for col, row in places:
        desk.send("MouseMove", col, row)
        assert view.at(*view.pointer) == view.at(col - left, row - top)      # measured from the same place as before
    desk.window.close()
    pane.release()


def test_the_ends_of_a_profile_line_are_the_middles_of_the_pixels_at_1_to_1():
    pytest.importorskip("PySide6")
    from PySide6 import QtCore, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    import _demo_chart as demo
    picture, chart, left, right = demo.pair(CODE[..., 0], "test", {})
    try:
        picture.set_view(zoom="1:1")
        demo.settle(app, chart)
        canvas = picture.canvas
        assert canvas.devicePixelRatioF() == 1
        ends = [canvas.viewportTransform().map(QtCore.QPointF(x, y)) for x, y in ((210, 150), (260, 190))]      # the corners of these pixels on the screen
        demo.drag(canvas.viewport(), *((p.x(), p.y()) for p in ends), keys=QtCore.Qt.KeyboardModifier.ControlModifier)
        assert np.ravel(chart.model.line).tolist() == pytest.approx([210, 150, 260, 190], abs=1e-9)
    finally:
        chart.release()
        picture.release()
        left.close()
        right.close()


if __name__ == "__main__":
    program()
