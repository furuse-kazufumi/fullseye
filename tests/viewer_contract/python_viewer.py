# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Start the Python viewer of this tree for the contract tests: ``python python_viewer.py [--fault NAME] ENDPOINT``.

It is the viewer as it is shipped, with two things that only exist here and never in the package:

* the input for tests (docs/VIEWER_PROTOCOL.md): a click, a drag, the wheel or a key as if the person had done it. It is there only without a
  screen, and only for who knows the token in ``FULLSEYE_VIEW_TEST``;
* with ``--fault`` one deliberate mistake from ``faults.json``, to see whether the contract notices it.

The source is changed while it is loaded. No file is written, and each text that is replaced must occur exactly once.
"""
from __future__ import annotations

import hmac
import importlib.abc
import importlib.machinery
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DOOR = [{"file": "fullseye_view_service", "old": '            if action == "grab" and offscreen:\n',
         "new": '            if action == "input" and offscreen and __import__("python_viewer").known(header):\n'
                '                return __import__("python_viewer").person(self, conversation, header)\n'
                '            if action == "grab" and offscreen:\n'}]


class Changed(importlib.abc.MetaPathFinder, importlib.machinery.SourceFileLoader):
    """Loads the named modules with their changes; ``__file__`` stays that of the real file."""

    def __init__(self, changes):
        self.changes = {}
        for one in changes:
            self.changes.setdefault(one["file"], []).append(one)

    def find_spec(self, fullname, path=None, target=None):
        if fullname not in self.changes:
            return None
        file = str(ROOT / (fullname + ".py"))
        return importlib.machinery.ModuleSpec(fullname, self, origin=file) if self.locate(file) else None

    def locate(self, file):
        self.path = file
        return os.path.isfile(file)

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        file = str(ROOT / (module.__name__ + ".py"))
        text = Path(file).read_text("utf-8")
        for one in self.changes[module.__name__]:
            if text.count(one["old"]) != 1:
                raise SystemExit("%s: this text occurs %d times, not once: %r" % (module.__name__, text.count(one["old"]), one["old"]))
            text = text.replace(one["old"], one["new"])
        module.__file__ = file
        exec(compile(text, file, "exec"), module.__dict__)


def known(header):
    """Is this the program that has started the viewer for a test? Everybody else hears that there is no such request."""
    token = os.environ.get("FULLSEYE_VIEW_TEST", "")
    return len(token) >= 32 and hmac.compare_digest(str(header.get("token", "")).encode(), token.encode())


def person(service, conversation, header):
    """``input``: what a person does with the mouse and the keys. ``at`` and ``to`` are positions in the picture; the middle of that pixel is meant."""
    from PySide6 import QtCore, QtGui, QtWidgets
    from PySide6.QtTest import QTest
    Qt, app = QtCore.Qt, QtWidgets.QApplication.instance()
    window = service.pick(conversation, header.get("window") or "main", single=True)[0]
    pane, canvas = window.pane, window.pane.canvas
    keys = Qt.KeyboardModifier.NoModifier
    for name in header.get("keys", ()):
        keys |= {"shift": Qt.KeyboardModifier.ShiftModifier, "ctrl": Qt.KeyboardModifier.ControlModifier, "alt": Qt.KeyboardModifier.AltModifier}[name]
    on, what = canvas.viewport(), header.get("what", "click")

    def spot(at):
        x, y = at[0] + 0.5, at[1] + 0.5
        if hasattr(canvas, "to_widget"):
            return QtCore.QPointF(*canvas.to_widget(x, y)).toPoint()
        if not hasattr(canvas, "mapFromScene"):                  # a thing in space: positions in the drawing itself
            return QtCore.QPoint(int(at[0]), int(at[1]))
        return canvas.mapFromScene(QtCore.QPointF(x, y))
    place = spot(header["at"]) if "at" in header else on.rect().center()
    if "pixel" in header:                                        # this pixel of the drawing area, as ``grab`` shows it
        place = QtCore.QPoint(*header["pixel"])
    if "row" in header:                                          # the line of this region in the table
        table = pane.table
        line = pane.model.numbers[pane.model.order].tolist().index(header["row"])
        on, place = table.viewport(), QtCore.QPoint(20, table.head + line * table.row_height + table.row_height // 2 - table.verticalScrollBar().value())
    elif "head" in header:                                       # the title of this column
        table = pane.table
        x, wide = next((x, w) for key, x, w in table.places() if key == header["head"])
        on, place = table.viewport(), QtCore.QPoint(int(x + wide / 2), 8)
    left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton

    def mouse(kind, at, button, buttons):
        app.sendEvent(on, QtGui.QMouseEvent(kind, QtCore.QPointF(at), QtCore.QPointF(on.mapToGlobal(at)), button, buttons, keys))
    kinds = QtCore.QEvent.Type
    if what == "click":
        QTest.mouseClick(on, left, keys, place)
    elif what == "double":
        QTest.mouseClick(on, left, keys, place)
        QTest.mouseDClick(on, left, keys, place)
    elif what == "drag":
        end = spot(header["to"])
        mouse(kinds.MouseButtonPress, place, left, left)
        for i in range(1, 6):
            mouse(kinds.MouseMove, place + (end - place) * i / 5, none, left)
        mouse(kinds.MouseButtonRelease, end, left, none)
    elif what == "wheel":
        app.sendEvent(on, QtGui.QWheelEvent(QtCore.QPointF(place), QtCore.QPointF(on.mapToGlobal(place)), QtCore.QPoint(),
                                            QtCore.QPoint(0, round(120 * header.get("notches", 1))), none, keys, Qt.ScrollPhase.NoScrollPhase, False))
    elif what == "key":
        window.activateWindow()
        app.processEvents()
        QTest.keyClick(canvas, getattr(Qt.Key, "Key_" + header["key"]), keys)
    elif what == "close":                                        # the cross in the title bar
        window.close()
    elif what == "unpin":
        window.pin.setChecked(False)
    else:
        raise ValueError("input takes click, double, drag, wheel, key, close or unpin, not %r" % (what,))
    app.processEvents()
    return {"ok": True}


def faults():
    return {one["name"]: one for one in json.loads((HERE / "faults.json").read_text("utf-8"))}


def main(argv):
    changes = list(DOOR)
    if argv[0] == "--fault":
        one = faults()[argv[1]]
        changes += one["changes"] if "changes" in one else [one]
        argv = argv[2:]
    sys.path[:] = [str(ROOT), str(HERE), *[p for p in sys.path if p not in (str(HERE), "")]]
    sys.meta_path.insert(0, Changed(changes))
    sys.argv = ["fullseye_view_service", argv[0]]
    import fullseye_view_service
    return fullseye_view_service.main()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
