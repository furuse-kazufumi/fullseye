# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What was cut off in the picture windows (1.4.4, 2026-12-31): the column of buttons, the words below the switches, the count of the regions.

The windows are those of a real viewer process (platform "offscreen").
"""
import numpy as np
import pytest

import fullseye_view as view
import test_show_2026_12_25 as shows
from test_show_2026_12_25 import wait_until
from test_windows_134_2026_12_25 import Person

RECT = "(lambda w, t: [*t.mapTo(w, QtCore.QPoint(0, 0)).toTuple(), *t.size().toTuple()])"


@pytest.fixture(params=["en", "ja"])
def person(request, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    monkeypatch.setitem(shows.ON, "FULLSEYE_LANG", request.param)
    one = Person()
    try:
        yield one
        for facts in view.windows()["windows"] if one.viewer.poll() is None else ():
            one.does("windows[%s].close()" % facts["window"][1:])
    finally:
        gone, _left = one.close()
        if not gone:
            one.viewer.kill()


def _apart(a, b):
    return a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]


def test_the_column_of_buttons_is_as_high_as_the_window(person):
    picture = np.tile(np.linspace(0, 1, 960), (720, 1))
    view.show(picture, "part", insets=[{"target": [100, 100, 100, 100], "title": "A", "blocks": [{"zoom": {}}]},
                                       {"target": [400, 280, 170, 170], "title": "B", "blocks": [{"zoom": {}}]}])
    person.does("windows[1].resize(1600, 1000)")
    assert wait_until(lambda: person.does("windows[1].side") == "left")
    person.does("QtTest.QTest.qWait(300)")
    bar, stage, pane, canvas = (person.does("[w.%s.width(), w.%s.height()] if (w := windows[1]) else 0" % (n, n))
                                for n in ("bar", "stage", "pane", "pane.canvas"))
    assert bar[1] == stage[1] and bar[0] + pane[0] == stage[0]
    assert canvas == pane                                        # else the small windows stand partly outside
    shown = person.does("[b.isVisible() for b in windows[1].tools.findChildren(QtWidgets.QToolButton)]")
    assert shown and all(shown)


def test_the_words_below_the_switches_have_room(person):
    view.show(np.zeros((40, 60)), "x")
    person.does("windows[1].put_row('left', False)")
    for advance, width in person.does("[[b.fontMetrics().horizontalAdvance(b.text()), b.width()] for b in windows[1].switches.findChildren("
                                      "QtWidgets.QToolButton) if b.toolButtonStyle() != QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly]"):
        assert width >= advance + 10                             # its frame and padding take 6, the drawing leaves 2 at each side


def test_nothing_stands_below_the_question_mark(person):
    labels = np.zeros((60, 90), np.int32)
    labels[10:20, 10:30], labels[30:50, 40:60] = 1, 2
    view.show(labels, "holes", kind="features")
    person.does("windows[1].resize(1200, 600)")
    for side in ("left", "top", "right"):
        person.does("windows[1].put_row(%r, False)" % side)
        person.does("QtTest.QTest.qWait(100)")
        count, mark = (person.does("%s(windows[1], windows[1].%s)" % (RECT, name)) for name in ("pane.count", "help"))
        assert _apart(count, mark), (side, count, mark)
