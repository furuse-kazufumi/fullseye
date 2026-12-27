"""The tools for regions in the window of the picture that a table belongs to."""
import numpy as np
from PIL import Image
from test_windows_134_2026_12_25 import person  # noqa: F401

import fullseye_view as view

ROW = "[b.defaultAction().objectName() for b in windows[1].selectors.findChildren(QtWidgets.QToolButton) if b.isVisibleTo(windows[1].bar)]"
PRESS = """(lambda c: [QtTest.QTest.mousePress(c.viewport(), QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, c.mapFromScene(QtCore.QPointF(*%r))),
    [QtWidgets.QApplication.sendEvent(c.viewport(), QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, QtCore.QPointF(c.mapFromScene(QtCore.QPointF(*p))),
    c.viewport().mapToGlobal(QtCore.QPointF(c.mapFromScene(QtCore.QPointF(*p)))), QtCore.Qt.MouseButton.NoButton, QtCore.Qt.MouseButton.LeftButton,
    QtCore.Qt.KeyboardModifier.NoModifier)) for p in %r], windows[2].pane.link.band is not None][-1])(windows[1].pane.canvas)""".replace("\n", " ")
RELEASE = "QtTest.QTest.mouseRelease(windows[1].pane.canvas.viewport(), QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, windows[1].pane.canvas.mapFromScene(QtCore.QPointF(*%r)))"
CHOSEN = "windows[2].pane.model.numbers[windows[2].pane.model.selected].tolist()"


def test_tools_and_rectangle_in_the_linked_picture(person, tmp_path):
    labels = np.zeros((90, 120), np.int32)
    labels[10:30, 10:30], labels[10:30, 60:90], labels[60:80, 60:90] = 1, 2, 3
    path = str(tmp_path / "grey.png")
    Image.fromarray((labels * 60).astype(np.uint8)).save(path)
    view.show(path, window="photo", place=(0, 0, 700, 500))
    assert person.does(ROW) == []
    view.show(labels, kind="features", image=path, window="table", place=(700, 0, 700, 500))
    assert person.does(ROW) == ["tool_move", "tool_pick", "tool_frame", "rule", "numbers"]
    assert "Select" in [name for name, _ in person.does("[[n, 0] for n, _ in windows[1].sections()]")]
    person.does("windows[2].pane.actions_by_name['tool_frame'].trigger()")       # one state for both windows
    before = person.does("windows[1].pane.canvas.horizontalScrollBar().value()")
    assert person.does(PRESS % ((50, 5), [(70, 20), (100, 85)])) is True
    person.does(RELEASE % ((100, 85),))
    assert person.does(CHOSEN) == [2, 3] and person.does("windows[1].pane.canvas.horizontalScrollBar().value()") == before
    assert person.does(PRESS % ((1, 1), [(20, 20), (50, 50)])) is True           # Esc gives the rectangle up, then the tool
    escape = "QtTest.QTest.keyClick(windows[1].pane.canvas, QtCore.Qt.Key.Key_Escape)"
    person.does(escape)
    person.does(RELEASE % ((50, 50),))
    assert person.does(CHOSEN) == [2, 3] and person.does("windows[2].pane.canvas.tool") == "frame"
    person.does(escape)
    assert person.does("windows[2].pane.canvas.tool") == "move"
    view.windows("close", "table")
    assert person.does(ROW) == [] and person.does("hasattr(windows[1].pane, 'select_actions')") is False
