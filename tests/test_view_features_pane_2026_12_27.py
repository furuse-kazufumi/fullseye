"""The window's content with synthetic events for mouse and keys."""
import json

import numpy as np
import pytest
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

from fullseye_view_features_model import pack
from _view_desk import empty_clipboard  # noqa: F401
from _view_features import app, pane, pane_type, scene  # noqa: F401
from clockkit import limit

Qt = QtCore.Qt
Left, No, Shift, Ctrl = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.ControlModifier


def chosen(pane):
    return pane.model.numbers[pane.model.selected].tolist()


def row_point(pane, number):
    table, place = pane.table, pane.model.numbers[pane.model.order].tolist().index(number)
    return QtCore.QPoint(20, table.head + place * table.row_height + table.row_height // 2 - table.verticalScrollBar().value())


def head_box(pane, key):
    x, wide = next((x, w) for k, x, w in pane.table.places() if k == key)
    return pane.table.bars_of(x, wide), x


def picture_point(pane, x, y):
    return QtCore.QPointF(*pane.canvas.to_widget(x + 0.5, y + 0.5)).toPoint()


def drag(widget, start, end, keys=No):
    """QTest.mouseMove tells no buttons: the events are made here."""
    def send(kind, at, button, buttons):
        event = QtGui.QMouseEvent(kind, QtCore.QPointF(at), QtCore.QPointF(widget.mapToGlobal(at)), button, buttons, keys)
        QtWidgets.QApplication.sendEvent(widget, event)
    kinds = QtCore.QEvent.Type
    send(kinds.MouseButtonPress, start, Left, Left)
    for i in range(1, 6):
        send(kinds.MouseMove, start + (end - start) * i / 5, Qt.MouseButton.NoButton, Left)
    send(kinds.MouseButtonRelease, end, Left, Qt.MouseButton.NoButton)


def test_click_on_row_marks_region_and_tells(pane):
    told = []
    pane.selected.connect(told.append)
    QTest.mouseClick(pane.table.viewport(), Left, No, row_point(pane, 7))
    assert chosen(pane) == [7] and told == [[7]]


def test_click_on_row_moves_the_picture(pane):
    pane.set_view(zoom=20, at=(120, 90))
    QTest.mouseClick(pane.table.viewport(), Left, No, row_point(pane, 9))
    x, y, width, height = pane.canvas.visible()
    assert x < 60 and x + width > 64 and y < 80 and y + height > 84


def test_several_rows(pane):
    view = pane.table.viewport()
    QTest.mouseClick(view, Left, No, row_point(pane, 3))
    QTest.mouseClick(view, Left, Ctrl, row_point(pane, 9))
    assert chosen(pane) == [3, 9]
    QTest.mouseClick(view, Left, Shift, row_point(pane, 12))
    assert chosen(pane) == [9, 12]


def test_drag_over_rows(pane):
    drag(pane.table.viewport(), row_point(pane, 3), row_point(pane, 9))
    assert chosen(pane) == [3, 7, 9]


def test_click_in_picture_marks_row(pane):
    QTest.mouseClick(pane.canvas, Left, No, picture_point(pane, 15, 50))
    assert chosen(pane) == [7]
    QTest.mouseClick(pane.canvas, Left, Ctrl, picture_point(pane, 20, 15))
    assert chosen(pane) == [3, 7]
    QTest.mouseClick(pane.canvas, Left, No, picture_point(pane, 130, 95))
    assert chosen(pane) == []


def test_click_in_picture_brings_row_into_view(app, pane_type):
    labels = np.arange(1, 401).reshape(20, 20).repeat(8, 0).repeat(8, 1)
    pane = pane_type()
    pane.resize(800, 400)
    pane.show()
    pane.set_content(pack(labels), 1)
    app.processEvents()
    QTest.mouseClick(pane.canvas, Left, No, picture_point(pane, 156, 156))
    assert chosen(pane) == [400]
    y = row_point(pane, 400).y()
    assert pane.table.head < y < pane.table.viewport().height() - pane.table.foot
    pane.release()


def test_rectangle_in_picture(pane):
    drag(pane.canvas, picture_point(pane, 2, 2), picture_point(pane, 40, 75), Shift)
    assert chosen(pane) == [3, 7]


def test_wheel_keeps_the_point_under_the_mouse(pane):
    at = QtCore.QPointF(200, 150)
    before, scale = pane.canvas.to_picture(at), pane.canvas.scale
    pane.set_view(zoom=8)
    before = pane.canvas.to_picture(at)
    event = QtGui.QWheelEvent(at, pane.canvas.mapToGlobal(at), QtCore.QPoint(), QtCore.QPoint(0, 120), Qt.MouseButton.NoButton, No, Qt.ScrollPhase.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(pane.canvas, event)
    assert pane.canvas.scale == pytest.approx(10) and scale < 10
    assert pane.canvas.to_picture(at) == pytest.approx(before, abs=0.01)


def test_drag_moves_and_double_click_fits(pane):
    pane.set_view(zoom=10, at=(70, 50))
    drag(pane.canvas, QtCore.QPoint(200, 200), QtCore.QPoint(150, 200))
    assert pane.canvas.middle[0] == pytest.approx(75) and chosen(pane) == []
    QTest.mouseDClick(pane.canvas, Left, No, QtCore.QPoint(200, 200))
    assert pane.canvas.mode == "fit"


def test_drag_in_histogram_makes_a_condition(pane):
    told = []
    pane.condition_changed.connect(told.append)
    box, _ = head_box(pane, "area")
    y = box.center().y()
    drag(pane.table.viewport(), QtCore.QPoint(box.left() + 8, y), QtCore.QPoint(box.right() + 30, y))
    low, high = pane.model.condition.span("area")
    assert low > 16 and high == np.inf and pane.field.text() == str(pane.model.condition) == told[-1]
    assert pane.count.text().startswith("%d of 4" % pane.model.counts()["passing"])


def test_edge_of_a_condition_is_moved(pane):
    pane.command("range area 100 900")
    box, _ = head_box(pane, "area")
    edge = box.left() + round(pane.model.part_of("area", 900) * (box.width() - 1))
    drag(pane.table.viewport(), QtCore.QPoint(edge, box.center().y()), QtCore.QPoint(edge - 20, box.center().y()))
    low, high = pane.model.condition.span("area")
    assert low == 100 and 100 < high < 900


def test_double_click_in_histogram_removes(pane):
    pane.command("range area 100 900")
    box, _ = head_box(pane, "area")
    QTest.mouseDClick(pane.table.viewport(), Left, No, box.center())
    assert not pane.model.condition


def test_shift_drag_sets_limits(pane):
    box, _ = head_box(pane, "area")
    drag(pane.table.viewport(), QtCore.QPoint(box.left() + 8, box.center().y()), QtCore.QPoint(box.right() + 30, box.center().y()), Shift)
    assert "area" in pane.model.limits and not pane.model.condition and "fail" in pane.count.text()


def test_click_on_name_sorts(pane):
    _, x = head_box(pane, "area")
    for order in (("area", True), ("area", False), ("number", False)):
        QTest.mouseClick(pane.table.viewport(), Left, No, QtCore.QPoint(x + 10, 8))
        assert pane.model.sorting == order


def test_typed_condition_works_at_once(pane):
    said = []
    pane.status.connect(said.append)
    pane.field.setFocus()
    pane.field.clear()
    QTest.keyClicks(pane.field, "area > 2")
    assert pane.model.counts()["passing"] == 4
    QTest.keyClicks(pane.field, "50")
    assert pane.model.counts()["passing"] == 2
    QTest.keyClicks(pane.field, " and")
    assert pane.model.counts()["passing"] == 2 and pane._error in said and pane.field.styleSheet()
    QTest.keyClick(pane.field, Qt.Key.Key_Escape)
    assert pane.field.text() == "area > 250" and not pane.field.styleSheet()


def test_regions_that_fail_turn_pale(pane, app):
    def colour_at(x, y):
        point = picture_point(pane, x, y)
        return pane.canvas.grab().toImage().pixelColor(point).red()
    before = colour_at(12, 12), colour_at(80, 30)
    pane.command("where area > 250")
    app.processEvents()
    after = colour_at(12, 12), colour_at(80, 30)
    assert after[0] != before[0] and after[1] == before[1]


def test_keys_in_the_table(pane):
    view = pane.table
    QTest.keyClick(view, Qt.Key.Key_Down)
    QTest.keyClick(view, Qt.Key.Key_Down)
    assert chosen(pane) == [7]
    QTest.keyClick(view, Qt.Key.Key_Down, Shift)
    assert chosen(pane) == [7, 9]
    QTest.keyClick(view, Qt.Key.Key_End)
    assert chosen(pane) == [12]
    QTest.keyClick(view, Qt.Key.Key_Escape)
    assert chosen(pane) == []
    QTest.keyClick(view, Qt.Key.Key_Right)
    QTest.keyClick(view, Qt.Key.Key_S)
    assert pane.model.sorting == (pane.model.columns[1], True)


def test_bracket_keys_take_the_value_of_the_row(pane):
    pane.command("select 7")
    QTest.keyClicks(pane.table, "[")
    assert str(pane.model.condition) == "area >= 300"
    QTest.keyClick(pane.table, Qt.Key.Key_Delete)
    assert not pane.model.condition


def test_copy_rows_picture_json_command(pane):
    board = QtGui.QGuiApplication.clipboard()
    pane.command("select 3,7")
    pane.copy()
    lines = board.text().splitlines()
    assert len(lines) == 3 and lines[1].split("\t")[:2] == ["3", "200"]
    pane.copy("json")
    assert [r["number"] for r in json.loads(board.text())["regions"]] == [3, 7]
    pane.command("where area > 100")
    pane.copy("command")
    assert '"where=area > 100"' in board.text()
    pane.copy("picture")
    assert board.image().size() == pane.grab().toImage().size()
    with pytest.raises(ValueError):
        pane.copy("smell")


def test_menu(pane):
    _, x = head_box(pane, "area")
    QTest.mousePress(pane.table.viewport(), Qt.MouseButton.RightButton, No, QtCore.QPoint(x + 10, 8))
    names = [a.text() for a in pane.menu_actions() if a]
    assert "Copy as picture" in names and "Copy rows" in names and any("largest first" in n for n in names)
    next(a for a in pane.menu_actions() if a and a.text() == "Only regions that meet the condition").trigger()
    assert pane.model.only


def test_new_content_keeps_view_and_choice(pane, scene):
    pane.set_view(zoom=6, at=(40, 40))
    pane.command("select 7")
    pane.command("sort area desc")
    pane.command("where area > 100")
    view = pane.canvas.scale, pane.canvas.middle
    pane.set_content(pack(np.where(scene[0] == 9, 0, scene[0]), image=scene[1]), 2)
    assert (pane.canvas.scale, pane.canvas.middle) == view and chosen(pane) == [7]
    assert pane.model.sorting == ("area", True) and pane.field.text() == "area > 100"


def test_older_result_does_not_bring_back_its_condition(pane, scene):
    first = pack(scene[0], image=scene[1], where="area > 250")
    pane.set_content(first, 2)
    assert pane.field.text() == "area > 250"
    pane.set_where("area > 50")
    pane.set_content(pack(scene[0]), 3)
    pane.set_content(first, 2)
    assert pane.field.text() == "area > 50"


def test_focus_starts_in_the_table_and_no_button_takes_it(pane):
    assert pane.focusWidget() is pane.table
    QTest.mouseClick(pane.buttons["only"], Left)
    assert pane.focusWidget() is pane.table


def test_view_and_wrong_view(pane):
    pane.command("zoom 4 70,50")
    assert pane.view()["zoom"] == 4 and pane.view()["mode"] == "free"
    pane.command("zoom fit")
    assert pane.view()["area"] == [0, 0, 140, 100]
    for wrong in ({"zoom": "huge"}, {"at": (999, 5)}, {"area": (500, 500, 5, 5)}):
        with pytest.raises(ValueError):
            pane.set_view(**wrong)


@pytest.mark.parametrize("size", [(100, 60), (480, 235), (300, 700), (1920, 1040)])
def test_nothing_covers_or_overlaps(pane, app, size):
    pane.command("limits area 100..")
    pane.resize(*size)
    app.processEvents()
    boxes = [w.geometry() for w in (*pane.buttons.values(), pane.field, pane.count) if w.isVisible()]
    assert len(boxes) >= 2
    assert not any(a.intersects(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])
    assert not pane.canvas.geometry().intersects(pane.table.geometry())
    assert not pane.grab().isNull()


def test_empty_window_and_released_window(app, pane_type):
    pane = pane_type()
    pane.resize(500, 300)
    pane.show()
    app.processEvents()
    for action in pane.actions_by_name.values():
        action.trigger()
    with pytest.raises(ValueError, match="empty"):
        pane.command("select 1")
    pane.set_content(pack(np.zeros((20, 30), np.uint8)), 1)
    app.processEvents()
    QTest.keyClick(pane.table, Qt.Key.Key_Down)
    QTest.mouseClick(pane.canvas, Left, No, QtCore.QPoint(50, 50))
    pane.release()
    app.processEvents()
    assert pane.describe() == {} and pane.data() == [] and pane.marked() is None


def test_thumbnail_and_data(pane, pane_type, scene):
    small = pane_type.thumbnail(pack(scene[0], image=scene[1]), 76, 46)
    assert 0 < small.width() <= 76 and 0 < small.height() <= 46
    np.testing.assert_array_equal(pane.data()[0], scene[0])


def test_everything_the_service_asks_for(pane_type):
    for name in ("painted", "status", "view_changed", "said", "set_content", "describe", "view", "set_view", "thumbnail", "tool_actions", "menu_actions", "copy", "COPIES",
                 "save", "data", "marked", "release", "kind"):
        assert hasattr(pane_type, name), name


def test_100_000_regions(app, pane_type):
    """Wide limits, so that a busy PC does not fail: the exact times stand in NOTES.md."""
    import time
    labels = np.zeros((4096, 4096), bool)
    y, x = np.mgrid[:4096, :4096]
    labels[(y % 13 < 5) & (x % 13 < 3 + (y // 13) % 6)] = True
    item = pack(labels)
    pane = pane_type()
    pane.resize(1400, 900)
    pane.show()
    start = time.perf_counter()
    pane.set_content(item, 1)
    app.processEvents()
    assert pane.model.count > 99_000 and time.perf_counter() - start < limit(1.0)
    times = []
    for i in range(10):
        start = time.perf_counter()
        pane.command("range area %d" % (15 + i))
        app.processEvents()
        times.append(time.perf_counter() - start)
    assert sorted(times)[5] < limit(0.1)
    pane.release()
