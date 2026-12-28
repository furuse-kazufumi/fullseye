# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What a window can do is found without knowing it before: the question mark, its list, the one line of the first times, and buttons for hidden drags."""
import json

import numpy as np
import pytest

pytest.importorskip("PySide6.QtWidgets")

import fullseye_view as view  # noqa: E402
import fullseye_view_guide as guide  # noqa: E402
from test_view_insets_2026_12_28 import app, pane, settled  # noqa: E402, F401
from test_view_tips_2026_12_28 import opened  # noqa: E402
from _view_desk import desk, empty_clipboard  # noqa: E402, F401
from test_windows_134_2026_12_25 import person  # noqa: E402, F401

PICTURE = np.arange(12000, dtype=np.uint16).reshape(100, 120).astype(np.uint8)
ROWS = "[[i.text(0), i.text(1)] for g in range(w.sheet.list.topLevelItemCount()) for i in [w.sheet.list.topLevelItem(g).child(k) for k in range(w.sheet.list.topLevelItem(g).childCount())]]"


def drag(widget, start, end, keys=None):
    from PySide6 import QtCore, QtGui
    Qt, Event = QtCore.Qt, QtCore.QEvent.Type
    left, none, keys = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, keys or Qt.KeyboardModifier.NoModifier
    app_ = QtCore.QCoreApplication.instance()
    for sort, at, button, held in ((Event.MouseButtonPress, start, left, left), (Event.MouseMove, end, none, left), (Event.MouseButtonRelease, end, left, none)):
        point = QtCore.QPointF(*at)
        app_.sendEvent(widget, QtGui.QMouseEvent(sort, point, QtCore.QPointF(widget.mapToGlobal(point.toPoint())), button, held, keys))
    settled(app_)


def test_the_words():
    assert all(len(v) == len(guide.LANGUAGES) and all(v) for v in guide.WORDS.values())
    for kind, rows in guide.ROWS.items():
        assert len(guide.rows(kind, True, True, True)) == len(rows) + 1 + len(guide.INSETS) + len(guide.COLOURS)
        assert all(what in guide.WORDS and (place is None or place in guide.WORDS) for what, _how, place, _a in rows)
    assert guide.rows("picture")[0][:2] == ("Show the AI “here”: an area", "Shift + drag") and guide.rows("text") == []
    assert guide.found([("With", "Open it", "F1", None), ("x", "Close", "", None)], "OPEN f1") == [("With", "Open it", "F1", None)]


def test_every_named_action_exists(app, pane):  # noqa: F811
    import fullseye_plot as fp
    import fullseye_view_video_model as film
    import fullseye_view_video_pane  # noqa: F401
    pane.set_content(view.pack(PICTURE), 1)
    labels = np.zeros((60, 60), np.int32)
    labels[5:20, 5:20], labels[30:50, 30:50] = 1, 2
    panes = {"picture": pane, "features": opened("features", view.pack(labels, kind="features"), (800, 500)), "plot": opened("plot", fp.pack(fp.plot([1., 2, 3, 2, 1], "individuals")), (500, 400)),
             "chart": opened("chart", view.pack(PICTURE, kind="chart"), (500, 400)), "video": opened("video", film.pack(np.zeros((4, 20, 20), np.uint8), kind="video"), (500, 400))}
    panes["3d"] = opened("3d", view.pack(np.eye(20), kind="height"), (400, 400))
    assert set(panes) == set(guide.ROWS)
    for kind, one in panes.items():
        assert not [a for *_w, a in guide.rows(kind) if a is not None and a not in (one.actions if kind == "3d" else one.actions_by_name)], kind
    for kind in ("features", "plot", "chart", "video", "3d"):
        panes[kind].release()
        panes[kind].close()


def test_an_area_without_the_shift_key(pane, app):  # noqa: F811
    from PySide6 import QtCore, QtTest
    pane.set_content(view.pack(PICTURE), 1)
    settled(app)
    area, place = pane.actions_by_name["mark_area"], pane.canvas.viewport()
    assert area in pane.tool_actions() and pane.actions_by_name["mark_line"] not in pane.tool_actions()
    a, b = ([v for v in (p.x(), p.y())] for p in (pane.canvas.mapFromScene(20, 30), pane.canvas.mapFromScene(60, 70)))
    drag(place, a, b)
    assert pane.canvas.mark is None                              # a plain drag stays what it was
    area.trigger()
    assert area.isChecked() and place.cursor().shape() == QtCore.Qt.CursorShape.CrossCursor
    drag(place, a, b)
    armed = pane.canvas.mark
    assert len(armed) == 4 and not area.isChecked()              # for one drag
    pane.actions_by_name["clear_mark"].trigger()
    assert pane.canvas.mark is None
    drag(place, a, b, QtCore.Qt.KeyboardModifier.ShiftModifier)
    assert pane.canvas.mark == armed                             # the same as with the key
    area.trigger()
    QtTest.QTest.keyClick(pane.canvas, QtCore.Qt.Key.Key_Escape)
    assert not area.isChecked() and pane.canvas.mark == armed    # Esc first ends the tool


def test_a_profile_line_without_the_ctrl_key(pane, app):  # noqa: F811
    pane.set_content(view.pack(PICTURE), 1)
    chart = opened("chart", view.pack(PICTURE, kind="chart"), (500, 400))
    line = pane.actions_by_name["mark_line"]
    chart.follow(pane)
    assert line in pane.tool_actions()
    a, b = ([v for v in (p.x(), p.y())] for p in (pane.canvas.mapFromScene(20, 30), pane.canvas.mapFromScene(60, 70)))
    line.trigger()
    drag(pane.canvas.viewport(), a, b)
    assert chart.model.view == "profile" and not line.isChecked()
    (x0, y0), (x1, y1) = chart.model.line
    assert abs(x0 - 19.5) < 2 and abs(y0 - 29.5) < 2 and abs(x1 - 59.5) < 2 and abs(y1 - 69.5) < 2
    chart.follow(None)
    assert line not in pane.tool_actions()
    chart.close()


def test_the_whole_time_line_has_a_button(app):  # noqa: F811
    import fullseye_view_video_model as film
    one = opened("video", film.pack(np.zeros((40, 20, 20), np.uint8), kind="video", rate=10), (600, 400))
    button = one.buttons["whole_time"]
    assert not button.isVisible()
    one.model.zoom_time(3.0, 1.0)
    one.show_whole()
    assert button.isVisible() and one.model.window is not None
    button.click()
    assert one.model.window is None and not button.isVisible()
    one.release()
    one.close()


def test_hints_come_where_no_values_are_read(app, pane):  # noqa: F811
    from PySide6 import QtCore
    import fullseye_plot as fp
    import fullseye_view_video_model as film
    assert guide.hint("video", "on time", most=2) == "Drag: Go to a frame\nShift + drag: Repeat a part of the film"
    plot = opened("plot", fp.pack(fp.plot([1., 2, 3, 2, 1], "individuals")), (500, 400))
    chart, video = opened("chart", view.pack(PICTURE, kind="chart"), (500, 400)), opened("video", film.pack(np.zeros((4, 20, 20), np.uint8), kind="video"), (500, 400))
    for one, says in ((plot, "Drag: Choose several points"), (chart, "Drag: Choose a range")):
        hint = one.canvas.cut_texts.hint
        assert hint(QtCore.QPoint(100, 8))[1].startswith(says) and hint(QtCore.QPoint(100, 200)) is None
    assert "Double click: Show all frames" in video.axis.cut_texts.hint(QtCore.QPoint(50, 10))[1]
    pane.set_content(view.pack(PICTURE), 1)
    pane.insets.add(title="t", blocks=[{"text": "a longer text of a small window"}])
    settled(app)
    layer = pane.layer
    inset, _made, box, _tip = layer.insets.laid(layer.view(), layer.look())[0]
    layer.hover(inset["number"], None)
    place = layer.insets.bar(inset, box, layer.view(), layer.look())[0]
    assert layer.hint(QtCore.QPoint(int(place[0]) + 5, int(place[1]) + 5))[1].startswith("Double click: Open a small window")
    assert layer.hint(QtCore.QPoint(int(place[0]) + 5, int(place[3]) + 6)) is None
    for one in (plot, chart, video):
        one.release()
        one.close()


def test_the_question_mark_is_always_at_the_same_place(person):  # noqa: F811
    view.show(PICTURE, "a", place=(0, 0, 900, 500))
    where = "[w.stage.width() - w.help.geometry().right(), w.help.y(), w.help.isVisible(), w.help.width() > 30]"
    look = "(lambda w: %s)(windows[1])" % where
    person.does("[windows[1].choices['buttons', 'top'].trigger(), QtTest.QTest.qWait(80)] and None")
    assert person.does(look) == [4, 3, True, True]
    assert person.does("windows[1].focusWidget() is windows[1].pane.canvas") is True       # it takes no keys from the picture
    for side in ("bottom", "left", "right", "top"):
        person.does("[windows[1].choices['buttons', %r].trigger(), QtTest.QTest.qWait(80)] and None" % side)
        assert person.does(look)[:3] == [4, 3, True]
        clash = "(lambda w: [b.objectName() for b in w.bar.findChildren(QtWidgets.QToolButton) if b.isVisible() and QtCore.QRect(b.mapTo(w.stage, QtCore.QPoint(0, 0)), b.size()).intersects(w.help.geometry())])(windows[1])"
        assert person.does(clash) == []
    person.does("[windows[1].resize(260, 260), QtTest.QTest.qWait(80)] and None")
    assert person.does(look) == [4, 3, True, False]              # no room for the words
    person.does("[windows[1].choices['buttons', 'near'].trigger(), QtTest.QTest.qWait(80)] and None")
    assert person.does(look)[:3] == [4, 3, True]
    person.does("[windows[1].set_tidy(True), QtTest.QTest.qWait(80)] and None")
    assert person.does("windows[1].help.isVisible()") is False
    person.does("[windows[1].set_tidy(False)] and None")


def test_the_list_finds_and_does(person):  # noqa: F811
    view.show(PICTURE, "a", place=(0, 0, 900, 500))
    seen = person.does("(lambda w: [w.show_keys(), %s][1])(windows[1])" % ROWS)
    assert seen[0] == ["Show the AI “here”: an area", "Shift + drag   ▶ show me"] and ["All actions for this place", "Right button"] in seen
    assert any(row[0].startswith("Copy as seen") for row in seen) and any(row[1] == "F10" for row in seen)
    few = person.does("(lambda w: [w.sheet.field.setText('AI area'), %s][1])(windows[1])" % ROWS)
    assert 0 < len(few) < 4 and all("AI" in row[0] for row in few)
    done = "(lambda w: [QtTest.QTest.keyClick(w.sheet.field, QtCore.Qt.Key.Key_Return), QtTest.QTest.qWait(60), w.tour.steps[w.tour.at][0]][2])(windows[1])"
    assert person.does(done) == "area"                           # "show me": at its place in the window


def test_the_line_of_the_first_times(tmp_path, monkeypatch):
    path = tmp_path / "windows.json"
    monkeypatch.setenv("FULLSEYE_WINDOWS", str(path))
    for number in range(guide.TIMES):
        assert guide.to_tell()
        guide.told()
    assert not guide.to_tell() and json.loads(path.read_text(encoding="utf-8"))["guide"]["told"] == guide.TIMES
    path.unlink()
    guide.told(off=True)
    assert not guide.to_tell()
    monkeypatch.delenv("FULLSEYE_WINDOWS")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    assert not guide.to_tell()                                   # without a screen nothing is told and nothing is kept


def test_only_a_window_that_the_person_touches_tells(person, tmp_path):  # noqa: F811
    view.show(PICTURE, "a", window="a")
    view.show(PICTURE, "b", window="b")
    keep = "[__import__('os').environ.__setitem__('FULLSEYE_WINDOWS', %r)] and None" % str(tmp_path / "w.json")
    person.does(keep)
    assert person.does("[windows[n].teller.isVisible() for n in (1, 2)]") == [False, False]
    click = "[QtTest.QTest.mouseClick(windows[%d].pane.canvas.viewport(), QtCore.Qt.MouseButton.LeftButton), QtTest.QTest.qWait(900)] and None"
    person.does(click % 1)
    person.does(click % 2)
    assert person.does("[windows[n].teller.isVisible() for n in (1, 2)]") == [True, False]
    said = person.does("windows[1].telling_words.text()")
    assert said.startswith("Shift + drag: Show the AI") and "What you can do" in said
    person.does("[windows[1].no_more.click(), setattr(windows[2], 'has_told', False)] and None")
    person.does(click % 2)
    assert person.does("[windows[n].teller.isVisible() for n in (1, 2)]") == [False, False]


def test_a_key_that_is_held_says_what_a_drag_does(pane, app, monkeypatch):  # noqa: F811
    from PySide6 import QtCore, QtWidgets
    Key, Shape = QtCore.Qt.KeyboardModifier, QtCore.Qt.CursorShape
    pane.set_content(view.pack(PICTURE), 1)
    settled(app)
    canvas = pane.canvas
    place = canvas.viewport()
    monkeypatch.setattr(type(place), "underMouse", lambda _self: True)
    canvas.hold(Key.ShiftModifier)
    assert place.cursor().shape() == Shape.CrossCursor and QtWidgets.QToolTip.text() == "drag: Show the AI “here”: an area"
    canvas.hold(Key.NoModifier)
    assert place.cursor().shape() != Shape.CrossCursor and canvas.held is None and canvas.mark is None
    canvas.hold(Key.ControlModifier)
    assert canvas.held is None                                   # no chart: Ctrl + drag draws nothing
    pane.set_lined(1, True)
    canvas.hold(Key.ControlModifier)
    assert canvas.held == "line"
    canvas.hold(Key.NoModifier)
    pane.set_lined(1, False)
