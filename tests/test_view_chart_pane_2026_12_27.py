"""The pane with synthetic events of mouse and keyboard, off screen."""
import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6 import QtCore, QtGui, QtWidgets                     # noqa: E402

import _demo_chart as demo                                       # noqa: E402
import fullseye_view_chart_model as charts                       # noqa: E402
from _demo_chart import drag, hover, mouse, settle               # noqa: E402
from _view_desk import empty_clipboard                       # noqa: E402, F401


@pytest.fixture(autouse=True)
def english(monkeypatch):
    """The words of the window in English, for these tests only (set at import, it reached every other test of the process)."""
    monkeypatch.setenv("FULLSEYE_LANG", "en")


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication(["test"])


Qt, kinds = QtCore.Qt, QtCore.QEvent.Type
CTRL, SHIFT, NONE = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.NoModifier
rng = np.random.default_rng(3)
GREY = np.tile(np.linspace(0, 255, 300).astype(np.uint8), (200, 1))              # the column tells the value
RGB = rng.integers(0, 256, (200, 300, 3), np.uint8)


@pytest.fixture
def both(app):
    """``make(image, **options)`` -> (picture pane, chart pane), linked, shown and counted."""
    made = []

    def make(image=GREY, **options):
        picture, chart, left, right = demo.pair(image, "test", options)
        made.append((picture, chart, left, right))
        right.grab()
        left.grab()
        settle(app, chart)
        return picture, chart
    yield make
    for picture, chart, left, right in made:
        chart.release()
        picture.release()
        left.close()
        right.close()


def at(chart, value):
    """The place of a value on the axis of the histogram, in the middle of the plot."""
    chart.canvas.draw_still()
    frame = chart.model.frame
    return float(frame["px"](chart.model.levels.place(value))), frame["plot"][1] + frame["plot"][3] / 2


def press_key(chart, key, keys=NONE, text=""):
    for kind in (kinds.KeyPress, kinds.KeyRelease):
        QtWidgets.QApplication.sendEvent(chart.canvas, QtGui.QKeyEvent(kind, key, keys, text))


def violet(picture):
    """Which pixels of the window of the picture carry the colour of the selection."""
    image = picture.canvas.viewport().grab().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB888)
    a = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())[:, :image.width() * 3].reshape(image.height(), image.width(), 3).astype(int)
    return (a[..., 0] + a[..., 2]) / 2 - a[..., 1] > 25


def test_drag_selects_a_range_and_the_picture_shows_it_at_once(both, app):
    picture, chart = both()
    told = []
    chart.selected.connect(told.append)
    drag(chart.canvas, at(chart, 100), at(chart, 150), release=False)
    low, high = chart.model.selected_values()[:2]
    assert abs(low - 100) <= 2 and abs(high - 150) <= 2 and told and told[-1]["kind"] == "range"
    seen = violet(picture)                                       # while the button is still held
    row = seen[seen.shape[0] // 2]
    want = [demo.on_picture(picture, float(np.searchsorted(GREY[0], v)), 100)[0] for v in (low, high + 1)]
    assert abs(np.flatnonzero(row)[0] - want[0]) <= 3 and abs(np.flatnonzero(row)[-1] - want[1]) <= 3
    mouse(chart.canvas, kinds.MouseButtonRelease, *at(chart, 150))
    settle(app, chart)                                           # the regions follow when the hand rests
    assert told[-1]["share"] == pytest.approx(((GREY >= low) & (GREY <= high)).mean()) and told[-1]["regions"] == 1


def test_threshold_line_can_be_dragged(both):
    _picture, chart = both(range=(100, 200))
    x, y = at(chart, 100)
    drag(chart.canvas, (x, y), (at(chart, 60)[0], y))
    low, high = chart.model.selected_values()[:2]
    assert abs(low - 60) <= 2 and high == 200


def test_lines_that_cross_change_places(both):
    _picture, chart = both(range=(100, 120))
    x = float(chart.model.frame["px"](chart.model.range[0]))
    drag(chart.canvas, (x, at(chart, 100)[1]), at(chart, 180))
    low, high = chart.model.selected_values()[:2]
    assert abs(low - 120) <= 2 and abs(high - 180) <= 2


def test_click_beside_the_selection_clears_it(both):
    picture, chart = both(range=(100, 120))
    drag(chart.canvas, at(chart, 220), at(chart, 220), steps=1)
    assert chart.model.selection() is None and not violet(picture).any()


def test_hover_in_the_picture_marks_the_value_in_the_chart(both):
    picture, chart = both()
    before = chart.canvas.grab().toImage()
    hover(picture.canvas.viewport(), *demo.on_picture(picture, 150, 90))
    assert chart.model.probe is not None and str(GREY[90, 150]) in chart.model.hover_text()
    assert chart.canvas.grab().toImage() != before


def test_hover_in_the_chart_says_the_exact_number(both):
    _picture, chart = both()
    said = []
    chart.status.connect(said.append)
    chart.model.zoom_to(100, 110)
    chart.changed()
    hover(chart.canvas, *at(chart, 105))
    assert "105" in said[-1] and str(int((GREY == 105).sum())) in said[-1].replace(",", "").replace("\u202f", "")


def test_sector_of_the_hue_wheel(both):
    _picture, chart = both(RGB, view="hue")
    (cx, cy), r = chart.model.frame["centre"], chart.model.frame["inner"] * 0.7
    points = charts._arc(cx, cy, r, np.radians(np.linspace(40, 100, 9)))
    mouse(chart.canvas, kinds.MouseButtonPress, *points[0])
    for point in points[1:]:
        mouse(chart.canvas, kinds.MouseMove, *point)
    mouse(chart.canvas, kinds.MouseButtonRelease, *points[-1])
    facts = chart.model.selection()
    assert facts["kind"] == "hue" and abs(facts["start"] - 40) < 2 and abs(facts["stop"] - 100) < 2
    assert "chart hue" in facts["command"] or facts["pixels"] > 0


def test_box_in_the_joint_histogram_moves_and_grows(both):
    _picture, chart = both(RGB, view="joint")
    x, y, w, h = chart.model.frame["plot"]
    drag(chart.canvas, (x + 0.2 * w, y + 0.2 * h), (x + 0.4 * w, y + 0.5 * h))
    one = chart.model.selection()
    drag(chart.canvas, (x + 0.3 * w, y + 0.35 * h), (x + 0.5 * w, y + 0.35 * h))       # by its inside
    two = chart.model.selection()
    assert two["x_low"] - one["x_low"] == pytest.approx(51, abs=4) and two["x_high"] - two["x_low"] == pytest.approx(one["x_high"] - one["x_low"], abs=2)
    assert two["y_low"] == one["y_low"]
    drag(chart.canvas, (x + 0.6 * w, y + 0.35 * h), (x + 0.8 * w, y + 0.35 * h))       # by its right side
    three = chart.model.selection()
    assert three["x_low"] == two["x_low"] and three["x_high"] > two["x_high"] + 30


def test_wheel_zooms_at_the_mouse_and_double_click_shows_all(both):
    _picture, chart = both()
    x, y = at(chart, 200)
    place = QtCore.QPointF(x, y)
    event = QtGui.QWheelEvent(place, chart.canvas.mapToGlobal(place), QtCore.QPoint(), QtCore.QPoint(0, 240), Qt.MouseButton.NoButton, NONE, Qt.ScrollPhase.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(chart.canvas, event)
    a, b = chart.model.visible()
    assert b - a < 200 and a < 200 < b and abs(at(chart, 200)[0] - x) < 3
    mouse(chart.canvas, kinds.MouseButtonDblClick, x, y)
    assert chart.model.visible() == (0, 256)


@pytest.mark.parametrize("button,keys", [(Qt.MouseButton.LeftButton, SHIFT), (Qt.MouseButton.MiddleButton, NONE)])
def test_axis_is_moved_with_shift_or_the_middle_button(both, button, keys):
    _picture, chart = both()
    chart.model.zoom_to(100, 150)
    chart.changed()
    before = chart.model.visible()
    drag(chart.canvas, at(chart, 120), at(chart, 140), keys, button)
    after = chart.model.visible()
    assert after[0] < before[0] - 10 and after[1] - after[0] == pytest.approx(before[1] - before[0]) and chart.model.selection() is None


def test_line_is_drawn_in_the_picture_and_its_ends_can_be_dragged(both):
    picture, chart = both()
    view = picture.canvas.viewport()
    drag(view, demo.on_picture(picture, 20, 30), demo.on_picture(picture, 220, 30), CTRL)
    assert chart.model.view == "profile"
    (x0, y0), (x1, y1) = chart.model.line
    assert abs(x0 - 20) <= 1 and abs(x1 - 220) <= 1 and abs(y0 - 30) <= 1 and abs(y1 - 30) <= 1
    drag(view, demo.on_picture(picture, x1, y1), demo.on_picture(picture, 120, 150))
    assert chart.model.line[0] == (x0, y0) and abs(chart.model.line[1][0] - 120) <= 1 and abs(chart.model.line[1][1] - 150) <= 1


def test_shift_keeps_the_line_level(both):
    picture, chart = both()
    drag(picture.canvas.viewport(), demo.on_picture(picture, 20, 30), demo.on_picture(picture, 220, 41), CTRL | SHIFT)
    assert chart.model.line[1][1] == pytest.approx(chart.model.line[0][1], abs=0.01)


def test_drag_without_ctrl_still_belongs_to_the_picture(both):
    picture, chart = both()
    picture.canvas.zoom(6)
    before = picture.canvas.visible()
    drag(picture.canvas.viewport(), (300, 200), (200, 150))
    assert picture.canvas.visible() != before and chart.model.view == "histogram"


def test_part_of_the_profile_is_marked(both):
    _picture, chart = both(view="profile", line=(10, 50, 210, 50))
    frame = chart.model.frame
    y = frame["plot"][1] + frame["plot"][3] / 2
    drag(chart.canvas, (frame["px"](50), y), (frame["px"](90), y))
    assert chart.model.selection()["length"] == pytest.approx(40, abs=2)


def test_keyboard(both):
    _picture, chart = both(range=(100, 150))
    model = chart.model
    chart.canvas.setFocus()
    chart.model.grip = "low"
    press_key(chart, Qt.Key.Key_Right)
    press_key(chart, Qt.Key.Key_Right, SHIFT)
    assert model.selected_values()[:2] == (111, 150)
    press_key(chart, Qt.Key.Key_Space)
    press_key(chart, Qt.Key.Key_Left)
    assert model.selected_values()[:2] == (111, 149)
    press_key(chart, Qt.Key.Key_L)
    assert model.log
    press_key(chart, Qt.Key.Key_C)
    assert model.cumulative
    press_key(chart, Qt.Key.Key_Plus)
    assert model.zoom_factor() > 1
    press_key(chart, Qt.Key.Key_0)
    assert model.zoom_factor() == 1
    press_key(chart, Qt.Key.Key_Escape)
    assert model.selection() is None
    press_key(chart, Qt.Key.Key_T)
    assert model.selection()["kind"] == "range"
    press_key(chart, Qt.Key.Key_3)
    assert model.view == "profile"


def test_nothing_takes_the_focus_by_itself(app):
    """A person types in a field; the chart beside it opens, changes, is drawn and passed by the mouse: the field keeps the keyboard."""
    window = QtWidgets.QWidget()
    row, field = QtWidgets.QHBoxLayout(window), QtWidgets.QLineEdit()
    row.addWidget(field)
    window.show()
    window.activateWindow()
    field.setFocus()
    app.processEvents()
    assert field.hasFocus()
    chart = demo.panes.pane_class(QtWidgets, QtGui, QtCore)()
    chart.set_content(charts._packed(RGB, "one"), 1)
    row.addWidget(chart)
    window.grab()
    chart.set_content(charts._packed(GREY, "two"), 2)
    chart.command("range 5 50")
    hover(chart.canvas, 200, 200)
    settle(app, chart)
    assert field.hasFocus()
    chart.release()
    window.close()


def test_copy_numbers_picture_and_command(both, app):
    _picture, chart = both(range=(100, 150))
    clipboard = app.clipboard()
    chart.copy()
    lines = clipboard.text().splitlines()
    assert "\t" in lines[0] and any(line.split("\t")[0] == "100" for line in lines)
    chart.copy("picture")
    data = clipboard.mimeData()
    assert data.hasImage() and data.hasFormat("image/png") and data.imageData().width() >= 1000
    chart.copy("command")
    assert clipboard.text() == chart.model.command() and "--low 100 --high 150" in clipboard.text()
    with pytest.raises(ValueError, match="numbers"):
        chart.copy("everything")


def test_right_click_menu_has_the_ways_of_copying(both):
    _picture, chart = both(RGB)
    place = QtCore.QPoint(200, 200)
    QtWidgets.QApplication.sendEvent(chart, QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Reason.Mouse, place, chart.mapToGlobal(place)))
    actions = chart.menu.actions()
    assert {chart.actions_by_name[n] for n in ("copy", "copy_picture", "copy_command", "save")} <= set(actions)
    assert chart.actions_by_name["copy"].shortcut().matches(QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.Copy)) == QtGui.QKeySequence.SequenceMatch.ExactMatch
    chart.menu.close()


def test_new_content_under_the_same_name_keeps_selection_and_zoom(both, app):
    _picture, chart = both(range=(100, 150))
    chart.model.zoom_to(50, 200)
    chart.changed()
    seen = chart.model.visible()
    chart.set_content(charts._packed(GREY[::-1].copy(), "test"), 2, keep=True)
    settle(app, chart)
    assert chart.model.selected_values()[:2] == (100, 150) and chart.model.visible() == seen


def test_chart_follows_a_new_picture_in_the_linked_window(both, app):
    import fullseye_view_source
    picture, chart = both(range=(100, 150))
    flat = np.full_like(GREY, 120)
    picture.set_content(fullseye_view_source.pack(flat), 2)
    settle(app, chart)
    assert chart.model.selection()["share"] == 1.0
    picture.set_content(fullseye_view_source.pack(flat[:50, :60]), 3)
    settle(app, chart)
    assert chart.model.picture.width == 60 and violet(picture).any()


def test_picture_is_drawn_afresh_after_a_drag(both, app):
    import fullseye_view_source
    picture, chart = both()
    drag(chart.canvas, at(chart, 100), at(chart, 150), release=False)
    assert chart.link.held
    picture.set_content(fullseye_view_source.pack(np.zeros_like(GREY)), 2)          # it comes while the button is held
    settle(app, chart)
    assert not chart.link.held and picture.canvas.viewport().grab().toImage().pixelColor(picture.canvas.viewport().rect().center()).lightness() < 10
    mouse(chart.canvas, kinds.MouseButtonRelease, *at(chart, 150))


def test_closing_leaves_the_picture_window_as_it_was(both):
    picture, chart = both(range=(100, 150))
    items = len(picture.canvas.scene().items())
    chart.release()
    assert len(picture.canvas.scene().items()) == items - 1 and not violet(picture).any()
    hover(picture.canvas.viewport(), 100, 100)


def test_closing_the_picture_first_is_no_problem(both, app):
    picture, chart = both(range=(100, 150))
    chart.follow(None)
    drag(chart.canvas, at(chart, 20), at(chart, 60))
    assert chart.model.selection()["kind"] == "range"


@pytest.mark.parametrize("size", [(480, 360), (200, 120), (60, 40)])
@pytest.mark.parametrize("view", charts.VIEWS)
def test_small_windows(both, size, view):
    _picture, chart = both(RGB, view=view)
    chart.window().resize(*size)
    assert not chart.window().grab().isNull()
    hover(chart.canvas, 30, 20)
    drag(chart.canvas, (20, 20), (40, 30))


@pytest.mark.parametrize("image", [np.full((9, 9), np.nan), np.array([[1e300, -1e300]]), np.zeros((1, 1), np.uint8)], ids=["nan", "huge", "one"])
def test_strange_pictures_in_the_pane(both, image):
    _picture, chart = both(image)
    for number in range(5):
        press_key(chart, Qt.Key(Qt.Key.Key_1.value + number))
        chart.canvas.grab()
        drag(chart.canvas, (150, 200), (300, 260))


def test_dense_curve_looks_like_the_line(app):
    """The quick way to draw a dense curve covers the same pixels as the pen."""
    import fullseye_view_chart_draw as draw
    points = np.column_stack([np.linspace(10, 390, 1500), 100 + 60 * np.sin(np.linspace(0, 40, 1500)) + rng.normal(0, 4, 1500)])
    results = []
    for quick in (False, True):
        scene = draw.Scene(400, 200, "#ffffff")
        [scene.area(p, "#000000") for p in charts._ribbon(points, 1.7)] if quick else scene.line(points, "#000000", 1.7)
        image = QtGui.QImage(400, 200, QtGui.QImage.Format.Format_Grayscale8)
        painter = QtGui.QPainter(image)
        draw.paint(scene, painter, QtGui, QtCore, app.font())
        painter.end()
        results.append(np.frombuffer(image.constBits(), np.uint8).reshape(200, image.bytesPerLine())[:, :400].astype(float))
    assert np.abs(results[0] - results[1]).mean() < 4 and abs(results[0].mean() - results[1].mean()) < 3
