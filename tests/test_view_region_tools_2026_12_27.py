"""The tools for regions in the row above the picture."""
import numpy as np
import pytest
from _view_desk import ai, desk  # noqa: F401
from _view_features import app, pane, pane_type, scene  # noqa: F401
from PySide6 import QtCore, QtGui
from PySide6.QtTest import QTest

import fullseye_view as view
import fullseye_view_features_words as words

Left, No = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier


def drag(app, canvas, start, end):
    kinds = QtCore.QEvent.Type
    for kind, (x, y) in ((kinds.MouseButtonPress, start), (kinds.MouseMove, end), (kinds.MouseButtonRelease, end)):
        at = QtCore.QPointF(*canvas.to_widget(x, y))
        app.sendEvent(canvas, QtGui.QMouseEvent(kind, at, QtCore.QPointF(canvas.mapToGlobal(at)), Left, Left, No))


def test_one_tool_at_a_time_and_what_dragging_does(pane, app):
    a, canvas = pane.actions_by_name, pane.canvas
    names = ("tool_move", "tool_pick", "tool_frame")
    assert [a[n].isChecked() for n in names] == [True, False, False]
    canvas.zoom(2.0)
    middle = canvas.middle
    drag(app, canvas, (66, 15), (112, 62))
    assert canvas.middle != middle and not pane.model.selected.any()      # as before
    shapes = set()
    for name in ("pick", "frame"):
        a["tool_" + name].trigger()
        assert [a[n].isChecked() for n in names].count(True) == 1 and a["tool_" + name].isChecked()
        shapes.add(mouse_shape(canvas))
        middle = canvas.middle
        drag(app, canvas, (66, 15), (112, 62))
        assert canvas.middle == middle
        assert pane.model.numbers[pane.model.selected].tolist() == ([12] if name == "frame" else [])
    assert len(shapes) == 2
    pane.set_content(pane_item(), 5)
    assert canvas.tool == "frame"                                # a new result keeps it
    QTest.keyClick(canvas, QtCore.Qt.Key.Key_Escape)
    assert canvas.tool == "move" and a["tool_move"].isChecked()


def mouse_shape(canvas):
    from PySide6 import QtWidgets
    return QtWidgets.QWidget.cursor(canvas).shape()              # the canvas uses the name cursor for the pixel under the mouse


def pane_item():
    from fullseye_view_features_model import pack
    labels = np.zeros((100, 140), np.int32)
    labels[5:9, 5:9] = 1
    return pack(labels, kind="features")


def test_rule_button_says_its_state(pane):
    rule = pane.actions_by_name["rule"]
    assert rule.iconText() == words.word("Whole")
    rule.trigger()
    assert pane.model.rule == "touch" and rule.iconText() == words.word("Touching") and words.word("Rectangle: also regions that it touches") in rule.toolTip()


def test_keys_do_not_collide_and_words_exist(pane):
    keys = [k.toString() for a in pane.actions_by_name.values() for k in a.shortcuts()]
    assert len(keys) == len(set(keys)) and not set(keys) & {"Left", "Right", "Alt+Left", "Alt+Right", "Ctrl+W", "S", "[", "]", "+", "-", "0", "1"}
    for action in pane.select_actions():
        assert action.toolTip().count("\n") == 1 and action.text()
    for key in ("Move the picture", "Whole", "Touching", "Remove the selection", "No region is selected"):
        assert len(words.WORDS[key]) == 7


def test_only_windows_with_regions_have_the_tools(desk):
    import importlib.util

    from fullseye_view_kinds import KINDS
    labels = np.zeros((90, 120), np.int32)
    labels[10:30, 10:40] = 1
    view.show(labels, kind="features", window="r", place=(0, 0, 700, 500))
    assert desk.look("r")[1]
    for name, kind in KINDS.items():
        text = open(importlib.util.find_spec(kind.pane).origin, encoding="utf-8").read()
        assert ("def select_actions" in text) == (name == "features"), name
