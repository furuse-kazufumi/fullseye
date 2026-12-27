"""The pane "timing", the row with the shares and the status line, used with synthetic mouse and key events."""
import csv
import json
import time

import numpy as np
import pytest
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

import fullseye_time as times
import fullseye_time_pane
import fullseye_time_widget as widget
import studio_theme
from _view_desk import desk, empty_clipboard, until  # noqa: F401
from _view_time import made
from clockkit import limit


@pytest.fixture(scope="module")
def app():
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtWidgets
    one = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["tests"])
    widget.state["language"] = "en"
    before = one.styleSheet()
    one.setStyleSheet(studio_theme.build_qss())
    yield one
    one.setStyleSheet(before)


@pytest.fixture(scope="module")
def picture():
    return np.random.default_rng(1).random((96, 128))


@pytest.fixture(scope="module")
def viewer(desk):
    import fullseye_view
    return fullseye_view

LEFT, NONE = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier


def new_pane(value=None, size=(800, 560)):
    pane = fullseye_time_pane.pane_class(QtWidgets, QtGui, QtCore)()
    pane.resize(*size)
    pane.show()
    pane.said_last = []
    pane.status.connect(pane.said_last.append)
    if value is not None:
        pane.set_content(times.pack(value), 1)
    QtWidgets.QApplication.processEvents()
    return pane


@pytest.fixture
def pane(app):
    one = new_pane(made(limit=20, waiting=0.25))
    yield one
    one.release()
    one.close()


def middle_of(chart, name, run=3):
    """The place of a bar on the screen."""
    lanes = chart.lanes[chart.plot]
    index = next(i for i in range(len(lanes.start)) if lanes.names[lanes.name[i]] == name and (run is None or lanes.run[i] == run))
    row = chart.rows()[0][int(lanes.lane[index])]
    return QtCore.QPoint(round(chart.x((lanes.start[index] + lanes.end[index]) / 2)), row[1] + row[2] // 2)


def wheel(target, at, notches):
    event = QtGui.QWheelEvent(QtCore.QPointF(at), QtCore.QPointF(target.mapToGlobal(at)), QtCore.QPoint(), QtCore.QPoint(0, 120 * notches),
                              Qt.MouseButton.NoButton, NONE, Qt.ScrollPhase.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(target, event)


def names(pane):
    return [r["name"] for r in pane.table.model().rows]


# ---- the mouse in the drawing ---------------------------------------------------- #
def test_hover_tells_the_bar(pane):
    pane.chart.show_range()
    at = QtCore.QPointF(middle_of(pane.chart, "median"))         # sent to the chart itself: a window of an earlier test may lie above it
    QtWidgets.QApplication.sendEvent(pane.chart, QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, at, QtCore.QPointF(pane.chart.mapToGlobal(at)),
                                                                   QtCore.Qt.MouseButton.NoButton, QtCore.Qt.MouseButton.NoButton, NONE))
    assert pane.said_last[-1].startswith("median   ·   61.8 ms   ·   run 4") and "computing 75 %" in pane.said_last[-1]
    QtWidgets.QApplication.sendEvent(pane.chart, QtCore.QEvent(QtCore.QEvent.Type.Leave))
    assert "median of 7 runs" in pane.said_last[-1]


def test_click_selects_in_the_drawing_and_in_the_table(pane):
    pane.chart.show_range()
    QTest.mouseClick(pane.chart, LEFT, NONE, middle_of(pane.chart, "median"))
    assert pane.chart.chosen == ("step", "median", 0)
    assert pane.table.model().rows[pane.table.selectionModel().selectedRows()[0].row()]["name"] == "median"
    assert pane.marked()["value"].startswith("median: 62.4 ms")
    QTest.mouseClick(pane.chart, LEFT, NONE, QtCore.QPoint(pane.chart.width() // 2, pane.chart.height() - 3))
    assert pane.chart.chosen is None


def test_click_in_the_table_selects_in_the_drawing(pane):
    row = names(pane).index("otsu")
    QTest.mouseClick(pane.table.viewport(), LEFT, NONE, pane.table.visualRect(pane.table.model().index(row, 0)).center())
    assert pane.chart.chosen == ("step", "otsu", 0)


def test_wheel_zooms_at_the_mouse(pane):
    chart = pane.chart
    chart.show_range()
    at = QtCore.QPoint(chart.field().left() + chart.field().width() // 3, 40)
    before, (low, high) = chart.value(at.x()), chart.range()
    wheel(chart, at, 3)
    assert chart.value(at.x()) == pytest.approx(before) and chart.range()[1] - chart.range()[0] == pytest.approx((high - low) / 1.25 ** 3)
    assert chart.mode() == "free"
    for _ in range(30):
        wheel(chart, at, -4)
    assert chart.mode() == "fit"
    for _ in range(60):
        wheel(chart, at, 4)
    assert chart.range()[1] - chart.range()[0] >= 0.99e-4
    chart.grab()


def test_drag_moves_and_does_not_select(pane):
    chart = pane.chart
    chart.show_range()
    chart.zoom(4)
    low, high = chart.range()
    start = chart.field().center()
    QTest.mousePress(chart, LEFT, NONE, start)
    for dx in (20, 60, 100):
        QtWidgets.QApplication.sendEvent(chart, QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, QtCore.QPointF(start + QtCore.QPoint(dx, 0)),
                                         QtCore.QPointF(chart.mapToGlobal(start + QtCore.QPoint(dx, 0))), LEFT, LEFT, NONE))
    QTest.mouseRelease(chart, LEFT, NONE, start + QtCore.QPoint(100, 0))
    assert chart.range()[0] == pytest.approx(low - 100 / chart.field().width() * (high - low)) and chart.chosen is None


def test_double_click_shows_the_computation(pane):
    pane.chart.show_range()
    QTest.mouseDClick(pane.chart, LEFT, NONE, pane.chart.field().center())
    assert pane.chart.mode() == "1:1"


def test_keys(pane):
    chart = pane.chart
    for key, more, result in ((Qt.Key.Key_0, NONE, "fit"), (Qt.Key.Key_1, NONE, "1:1"), (Qt.Key.Key_Plus, NONE, "free")):
        QTest.keyClick(chart, key, more)
        assert chart.mode() == result
    low = chart.range()[0]
    QTest.keyClick(chart, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    assert chart.range()[0] > low
    QTest.keyClick(chart, Qt.Key.Key_Home)
    assert chart.range()[0] == pytest.approx(chart.whole()[0])
    pane.select(("step", "otsu", 0))
    QTest.keyClick(chart, Qt.Key.Key_Escape)
    assert chart.chosen is None


def test_a_click_on_the_header_sorts_and_the_third_one_ends_it(pane):
    head = pane.table.horizontalHeader()
    where = QtCore.QPoint(head.sectionViewportPosition(1) + 10, head.height() // 2)
    order = names(pane)
    QTest.mouseClick(head.viewport(), LEFT, NONE, where)
    ms = [r["time"] for r in pane.table.model().rows]
    assert ms == sorted(ms) and names(pane) != order
    QTest.mouseClick(head.viewport(), LEFT, NONE, where)
    ms = [r["time"] for r in pane.table.model().rows]
    assert ms == sorted(ms, reverse=True)
    QTest.mouseClick(head.viewport(), LEFT, NONE, where)
    assert names(pane) == order


# ---- new data --------------------------------------------------------------------- #
def test_new_data_keeps_zoom_selection_and_sorting(pane):
    chart = pane.chart
    chart.show_range(200, 300)
    pane.select(("step", "median", 0))
    pane.table.sortByColumn(1, Qt.SortOrder.DescendingOrder)
    pane.set_content(times.pack(made(limit=20)), 2)
    assert chart.range()[1] - chart.range()[0] == pytest.approx(100) and chart.mode() == "free"
    assert chart.chosen == ("step", "median", 0) and pane.table.selectionModel().selectedRows()
    assert pane.table.model().sorted_by == ("Time", True)
    pane.set_content(times.pack(made(steps=(("sobel", 3.0), ("fill", 4.0)))), 3)          # other steps: they make no sense any more
    assert chart.mode() == "1:1" and chart.chosen is None and pane.table.model().sorted_by == ("Time", True)


def test_sorting_goes_with_its_column_when_columns_are_added(pane):
    pane.table.sortByColumn(pane.table.model().columns.index("Share"), Qt.SortOrder.AscendingOrder)
    pane.set_content(times.pack(made(earlier=made())), 2)
    head = pane.table.horizontalHeader()
    assert pane.table.model().columns[head.sortIndicatorSection()] == "Share" and head.isSortIndicatorShown()


def test_wrong_data_leaves_the_old_ones(pane):
    before = names(pane)
    for spoil in (lambda i: i["arrays"].__setitem__(0, np.full_like(i["arrays"][0], np.nan)),
                  lambda i: i["arrays"].__setitem__(0, i["arrays"][0][:-1]),
                  lambda i: i["meta"]["now"].__setitem__("names", []),
                  lambda i: i["meta"]["now"]["data"].__setitem__("steps", 5)):
        item = times.pack(made())
        spoil(item)
        with pytest.raises(ValueError):
            pane.set_content(item, 9)
        assert names(pane) == before and pane.serial == 1
        pane.grab()


def test_an_empty_report_says_so():
    with pytest.raises(ValueError, match="nothing was measured"):
        times.pack(times.Clock().report(first=True))


def test_no_numbers_and_huge_numbers(app):
    clock = times.Clock(0)
    clock.spans = [("a", "compute", 0, 0, 1, 0, 0, 0), ("ages", "compute", 0, 10 ** 18, 1, 0, 0, 1), ("\x00<b>&" * 200, "compute", 5, 6, 1, None, 0, 1)]
    one = new_pane(clock.report(first=True))
    one.chart.show_range()
    one.grab()
    assert one.view()["zoom"] == 1
    cycles = times.Cycles()
    cycles.tick(0), cycles.tick(0), cycles.tick(0)
    one.set_content(times.pack(cycles), 2)
    one.grab()


# ---- two runs, cycles ---------------------------------------------------------------- #
def test_two_runs_side_by_side(app):
    now = made(steps=(("gaussian", 10.0), ("median", 20.0), ("otsu", 5.0)), earlier=made())
    pane = new_pane(now)
    assert pane.chart.plot == "compare" and len(pane.chart.rows()[0]) == 2 and pane.table.model().columns[1:4] == ["Time", "Before", "Change"]
    assert "2.14 × faster than before" in pane.head.how
    QTest.mouseClick(pane.chart, LEFT, NONE, middle_of(pane.chart, "median", None))
    assert pane.chart.chosen == ("step", "median", 0)
    pane.actions_by_name["next"].trigger()
    assert pane.chart.plot == "cycles"


def test_live_cycles(app):
    cycles = times.Cycles(limit="25ms")
    for number in range(200):
        cycles.tick(number * 20_000_000)
    pane = new_pane(cycles)
    assert pane.chart.plot == "cycles" and names(pane) == [widget.tr(k) for k in ("min", "median", "mean", "max", "p99", "jitter")]
    QTest.mouseMove(pane.chart, pane.chart.field().center())
    assert "20.0 ms" in pane.said_last[-1]
    assert pane.head.badge[1] is True


# ---- copy, save -------------------------------------------------------------------------- #
def test_copy_table_step_and_picture(pane):
    clip = QtWidgets.QApplication.clipboard()
    assert pane.copy() == "copied"
    rows = [line.split("\t") for line in clip.text().splitlines()]
    assert rows[0][:2] == ["Step", "Time"] and rows[2][:2] == ["median", "62.4 ms"] and "<td>median</td>" in clip.mimeData().html()
    with pytest.raises(ValueError, match="no step"):
        pane.copy("step")
    pane.select(("step", "otsu", 0))
    pane.copy("step")
    assert len(clip.text().splitlines()) == 2
    pane.copy("picture")
    assert clip.image().width() == pane.width()
    with pytest.raises(ValueError, match="table, step or picture"):
        pane.copy("sound")


def test_the_right_click_menu_has_both_ways_of_copying(pane):
    words = [a.text() for a in pane.menu_actions() if a]
    assert "Copy table" in words and "Copy as picture" in words
    pane.actions_by_name["copy_picture"].trigger()
    assert not QtWidgets.QApplication.clipboard().image().isNull() and pane.said_last[-1] == "copied"


def test_save(pane, tmp_path):
    for name in ("a.png", "a.csv", "a.timing.json"):
        pane.save(tmp_path / name)
    assert QtGui.QImage(str(tmp_path / "a.png")).width() == pane.width()
    with open(tmp_path / "a.csv", encoding="utf-8-sig", newline="") as file:
        assert len(list(csv.reader(file))) == pane.table.model().rowCount() + 1
    assert times.Report.load(tmp_path / "a.timing.json").data["compute"]["runs"] == 7
    with pytest.raises(ValueError, match="bmp"):
        pane.save(tmp_path / "a.bmp")
    with pytest.raises(FileNotFoundError):
        pane.save(tmp_path / "no" / "a.png")


def test_the_words_of_the_view(pane):
    pane.set_view(area=[100, 0, 50, 0])
    assert pane.view()["area"] == pytest.approx([100, 0, 50, 0], abs=0.01)
    pane.set_view(zoom="fit")
    assert pane.view()["mode"] == "fit"
    for wrong in ({"area": [1, 2]}, {"area": [0, 0, -5, 0]}, {"zoom": "big"}, {"at": "x"}):
        with pytest.raises(ValueError):
            pane.set_view(**wrong)


# ---- looks ---------------------------------------------------------------------------------- #
@pytest.mark.parametrize("size", [(480, 300), (800, 560), (3840, 2000)])
@pytest.mark.parametrize("theme", ["instrument", "panel"])
def test_sizes_and_themes(app, size, theme):
    old = studio_theme.current_name()
    studio_theme.set_current(theme)
    pane = new_pane(made(limit=20), size)
    parts = [pane.head.geometry(), pane.halves.geometry()]
    assert not parts[0].intersects(parts[1]) and pane.rect().contains(parts[0].united(parts[1]))
    app.processEvents()
    seen, line, count = pane.table.viewport().height(), pane.table.rowHeight(0), pane.table.model().rowCount()
    assert seen >= 2 * line and (seen >= count * line or seen % line <= 1)          # no row is cut in half
    assert pane.chart.height() >= pane.chart.least()
    shot = pane.grab().toImage()
    studio_theme.set_current(old)
    assert shot.width() == size[0] and (shot.pixelColor(2, 45).lightness() > 128) == (theme == "panel")


# ---- the row in the picture window ------------------------------------------------------------- #
@pytest.fixture
def row(app):
    one = widget.row_class(QtWidgets, QtGui, QtCore)()
    one.resize(600, one.height())
    yield one
    one._timer.stop()


def test_the_row_shows_shares_and_a_click_chooses_the_step(row):
    chosen = []
    row.chosen.connect(chosen.append)
    row.set(made().wire(0))
    assert "slowest: median 80 %" in row.text() and [i for _s, i in row._pieces()] == [0, 1, 2]
    QTest.mouseClick(row, LEFT, NONE, row._places()[1][1].center())
    assert chosen == [1] and row.focusPolicy() == Qt.FocusPolicy.NoFocus
    row.grab()


def test_the_row_hides_without_steps(row):
    for timing in (None, {}, "abc", {"ms": float("nan")}, 5.0, made(steps=(("one", 5.0),)).wire()):
        row.set(timing)
        assert row.isHidden(), timing


def test_long_work_runs_and_ends_with_its_program(row):
    row.busy({"elapsed": 65, "step": "median", "number": 2, "of": 4, "left": 30}, alive=lambda: False)
    assert "running 1:05" in row.text() and "step 2 of 4: median" in row.text() and "left" in row.text() and not row.isHidden()
    row.busy({"elapsed": 1.0, "step": "x"}, alive=lambda: False)
    assert "left" not in row.text()                              # not known: not said
    assert until(row.isHidden)


def test_status_text(app):
    timing = made(limit=20).wire()
    assert widget.time_text(12.4) == "12.4 ms" and widget.time_text(None) == ""
    assert widget.time_text(timing).startswith("78.0 ms   ·   limit 20 ms: fail") and "MP/s" not in widget.time_text(timing)
    assert "MP/s" in widget.time_text(dict(timing, rate=True))
    assert widget.time_text(made(runs=1).wire()).startswith("first run")


# ---- the viewer process --------------------------------------------------------------------------- #
def test_the_whole_way_through_the_viewer(viewer, picture):
    wire = made().wire
    steps = viewer.Steps("steps")
    steps.add(picture, "input")
    for index, name in enumerate(("gaussian", "median", "otsu")):
        steps.add(picture, name, timing=wire(index))
    assert "W1" in str(steps.done())
    assert "timing" in str(viewer.show(made(), "times", window="timing"))
    begin = time.perf_counter()
    viewer.show(made(), "times", window="timing")
    assert time.perf_counter() - begin < limit(0.5)
    viewer.windows("copy", "timing", what="picture")
    assert "timing" in json.dumps(viewer.windows("list"), default=str)


def test_wrong_times_do_not_stop_the_picture(viewer, picture):
    for timing in (12.4, "abc", {"steps": [1, 2]}, {"ms": -1}, float("nan"), [], {"ms": 1e300, "steps": [["x" * 5000, 1e300]] * 5000}):
        assert "W" in str(viewer.show(picture, "odd", window="odd", timing=timing))


def test_work_in_an_open_window(viewer, picture):
    viewer.show(picture, "long", window="long")
    send = times.window_sender("long")
    send({"elapsed": 3.0, "step": "median"})
    assert viewer.request({"do": "busy", "owner": viewer._owner(), "window": "long", "work": {"done": True}}, start=False)["ok"]
    times.window_sender("no-such-window")({"elapsed": 1.0})      # nothing happens, nothing opens


def test_the_rule_of_the_limit_is_written_and_can_be_changed(app):
    cycles = times.Cycles(limit="20ms")
    for at in range(201):
        cycles.tick(at * 10_000_000 + (12_000_000 if at == 200 else 0))
    pane = new_pane(cycles)
    try:
        assert "99 % of the runs must keep it (p99 10.0 ms)" in pane.head.facts and "1 of 200 over" in pane.head.facts
        assert pane.actions_by_name["every"] in pane.menu_actions() and not pane.actions_by_name["every"].isChecked()
        pane.actions_by_name["every"].trigger()
        assert "every run must keep it (longest 22.0 ms)" in pane.head.facts and "FAIL" in pane.command("state")
        assert "pass" in pane.command("limit 30ms") and pane.actions_by_name["every"].isChecked()
        assert "limit" not in pane.command("limit none")
        for wrong in ("limit 20", "rule none", "fly", "", 5, "save x.png"):
            with pytest.raises(ValueError):
                pane.command(wrong)
    finally:
        pane.release(), pane.close()


def test_the_window_through_the_service(viewer):
    cycles = times.Cycles(limit="20ms")
    for at in range(201):
        cycles.tick(at * 10_000_000 + (12_000_000 if at == 200 else 0))
    viewer.show(cycles, window="cycle", options={"rule": "every"})
    assert "FAIL" in str(viewer.windows("do", "cycle", what="state"))
    assert "pass" in str(viewer.windows("do", "cycle", what="rule p99"))
