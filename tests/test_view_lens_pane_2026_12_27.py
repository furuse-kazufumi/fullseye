"""The pane: mouse and keys by synthetic events, tables, clipboard, speed. Off screen."""
import math
import os
import time

import numpy as np
import pytest
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

import fullseye_view_lens_draw as draw
import fullseye_view_lens_pane as panes
import _lens_tables as T
from fullseye_view_lens_model import LensModel, pack
from _view_desk import empty_clipboard, until  # noqa: F401
from clockkit import limit


@pytest.fixture(scope="module")
def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture(scope="module")
def pane_type(app):
    from PySide6 import QtCore, QtGui, QtWidgets

    import fullseye_view_lens_pane
    return fullseye_view_lens_pane.pane_class(QtWidgets, QtGui, QtCore)


@pytest.fixture
def pane(app, pane_type):
    """A window with the triplet of the package, large enough for every part."""
    from fullseye_view_lens_model import LensModel, pack
    pane = pane_type()
    pane.resize(1200, 800)
    pane.set_content(pack(LensModel()), 1)
    pane.show()
    app.processEvents()
    yield pane
    pane.release()
    pane.close()


Qt, Test = QtCore.Qt, QtTest.QTest
LEFT = Qt.MouseButton.LeftButton


def frame(pane):
    return draw.Frame(pane.model, *pane.canvas.size_now())


def pixel(pane, z, y):
    x, v = frame(pane).px(z, y)
    return QtCore.QPoint(round(float(x)), round(float(v)))


def send(widget, kind, point, button=LEFT, buttons=None):
    held = button if buttons is None else buttons
    if kind == QtCore.QEvent.Type.MouseButtonRelease:
        held = Qt.MouseButton.NoButton
    if kind == QtCore.QEvent.Type.MouseMove:
        button = Qt.MouseButton.NoButton
    at = QtCore.QPointF(point)
    QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(kind, at, QtCore.QPointF(widget.mapToGlobal(point)), button, held, Qt.KeyboardModifier.NoModifier))


def drag(pane, start, end, drop=True, steps=6):
    kinds = QtCore.QEvent.Type
    send(pane.canvas, kinds.MouseButtonPress, start)
    for i in range(1, steps + 1):
        send(pane.canvas, kinds.MouseMove, start + (end - start) * i / steps)
        QtWidgets.QApplication.processEvents()
    if drop:
        send(pane.canvas, kinds.MouseButtonRelease, end)
        QtWidgets.QApplication.processEvents()


def on_surface(pane, i, part=0.0):
    z, y = draw.profile(pane.model.result, i, 101)
    n = round(50 + 50 * part)
    return pixel(pane, z[n], y[n])


def test_drawn_with_its_serial(pane, app):
    got = []
    pane.painted.connect(got.append)
    pane.set_content(pane.item, 7)
    pane.canvas.repaint()
    assert got[-1] == 7


@pytest.mark.parametrize("clips, clipped", [
    ([("clip", 0, 0, 12, 12)], True),
    ([("end",)], False),
])
def test_picture_accepts_unbalanced_clip_commands(pane, monkeypatch, clips, clipped):
    ink, background = "#123456", "#ffffff"
    ops = [("rect", 0, 0, 32, 32, background, None), *clips, ("rect", 0, 0, 32, 32, ink, None)]
    monkeypatch.setattr(draw, "report", lambda *_args: ops)
    image, _ = pane.picture(scale=1)
    assert image.pixelColor(4, 4).name() == ink
    assert image.pixelColor(24, 24).name() == (background if clipped else ink)
    assert not image.paintingActive()


def test_click_selects_a_surface(pane):
    got = []
    pane.selected.connect(got.append)
    Test.mouseClick(pane.canvas, LEFT, pos=on_surface(pane, 2))
    assert pane.model.selection == ("surface", 2) and got[-1]["surface"] == "S3" and pane.marked()["point"] == ["S3"]
    assert pane.table.cells.chosen == 3
    texts = [r[0] for r in pane.values.cells.rows]
    assert "Radius" in texts and "Height" in texts and "Incidence" in texts


def test_click_selects_a_ray(pane):
    line = draw.fans(pane.model.result, frame(pane), 2, 1)[20]
    p = line[-1] * 0.6 + line[-2] * 0.4
    Test.mouseClick(pane.canvas, LEFT, pos=QtCore.QPoint(round(p[0]), round(p[1])))
    assert pane.model.selection[0] == "ray" and pane.model.selection[1] == 2
    assert any("path" in r[0].lower() for r in pane.values.cells.rows)
    Test.mouseClick(pane.canvas, LEFT, pos=QtCore.QPoint(5, 60))
    assert pane.model.selection is None and pane.marked() is None


def test_drag_moves_a_surface(pane):
    before, view = pane.model.result.z.copy(), frame(pane).scale
    start = on_surface(pane, 4)
    drag(pane, start, start + QtCore.QPoint(-12, 3))
    m = pane.model
    assert m.result.z[4] - before[4] == pytest.approx(-12 / view, rel=1e-6)
    assert not m.dragging and m.can_undo() and m.view["mode"] == "fit"
    Test.keyClick(pane.canvas, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    pane.actions_by_name["undo"].trigger() if m.changed else None
    assert not m.changed


def test_drag_at_the_rim_bends(pane):
    start, r = on_surface(pane, 0, 0.8), pane.model.now["system"]["surfaces"][0]["R"]
    drag(pane, start, start + QtCore.QPoint(6, 0))
    s = pane.model.now["system"]["surfaces"][0]
    assert 0 < s["R"] < r and pane.model.changes()[0][:2] == ("S1", "R") and len(pane.model.changes()) == 1


def test_escape_ends_a_drag(pane):
    before, start = pane.model.now, on_surface(pane, 4)
    drag(pane, start, start + QtCore.QPoint(-15, 0), drop=False)
    assert pane.model.changed and pane.model.dragging
    Test.keyClick(pane.canvas, Qt.Key.Key_Escape)
    assert pane.model.now is before and not pane.model.dragging and pane.model.view["mode"] == "fit"


def test_new_data_during_a_drag(pane):
    start = on_surface(pane, 4)
    drag(pane, start, start + QtCore.QPoint(-15, 0), drop=False)
    pane.set_content(pack(LensModel(T.DOUBLET)), 2)
    send(pane.canvas, QtCore.QEvent.Type.MouseMove, start + QtCore.QPoint(30, 0))
    send(pane.canvas, QtCore.QEvent.Type.MouseButtonRelease, start)
    assert pane.model.count == 3 and not pane.model.changed


def test_drag_beside_the_lens_moves_the_drawing(pane):
    at = frame(pane).mm(300, 200)
    drag(pane, QtCore.QPoint(20, 70), QtCore.QPoint(60, 90))
    assert pane.model.view["mode"] == "free" and not pane.model.changed
    assert frame(pane).mm(340, 220) == pytest.approx(at)
    Test.mouseDClick(pane.canvas, LEFT, pos=QtCore.QPoint(20, 70))
    assert pane.model.view["mode"] == "fit"


def test_wheel(pane):
    before = frame(pane).mm(400, 200)
    event = QtGui.QWheelEvent(QtCore.QPointF(400, 200), QtCore.QPointF(400, 200), QtCore.QPoint(), QtCore.QPoint(0, 240), Qt.MouseButton.NoButton,
                              Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    scale = frame(pane).scale
    QtWidgets.QApplication.sendEvent(pane.canvas, event)
    assert frame(pane).scale == pytest.approx(scale * 1.25 ** 2) and frame(pane).mm(400, 200) == pytest.approx(before)


def test_keys(pane):
    c, m = pane.canvas, pane.model
    for _ in range(3):
        Test.keyClick(c, Qt.Key.Key_Down)
    assert m.selection == ("surface", 2)
    z = m.result.z[2]
    Test.keyClick(c, Qt.Key.Key_Right, Qt.KeyboardModifier.ControlModifier)
    assert m.result.z[2] > z
    r = m.now["system"]["surfaces"][2]["R"]
    Test.keyClick(c, Qt.Key.Key_Up, Qt.KeyboardModifier.ControlModifier)
    assert m.now["system"]["surfaces"][2]["R"] != r
    Test.keyClick(c, Qt.Key.Key_Plus)
    assert m.view["mode"] == "free"
    Test.keyClick(c, Qt.Key.Key_0)
    assert m.view["mode"] == "fit"
    Test.keyClick(c, Qt.Key.Key_P)
    assert m.panel == "table"
    Test.keyClick(c, Qt.Key.Key_Escape)
    assert m.selection is None


def test_typing_into_the_table(pane, app):
    index = pane.table.cells.index(1, 1)
    pane.table.setCurrentIndex(index)
    pane.table.edit(index)
    editor = pane.table.findChild(QtWidgets.QLineEdit)
    editor.selectAll()
    Test.keyClicks(editor, "23.5")
    Test.keyClick(editor, Qt.Key.Key_Return)
    assert until(lambda: pane.table.cells.cell(index) == ("23.5", True, True))
    assert pane.model.now["system"]["surfaces"][0]["R"] == 23.5


def test_wrong_text_in_the_table_says_why(pane):
    said = []
    pane.said.connect(said.append)
    assert not pane.table.cells.setData(pane.table.cells.index(1, 1), "abc")
    assert said and "number" in said[0] and not pane.model.changed
    assert not pane.table.cells.flags(pane.table.cells.index(0, 1)) & Qt.ItemFlag.ItemIsEditable


def test_click_in_the_table_selects(pane):
    pane.table.setCurrentIndex(pane.table.cells.index(5, 2))
    assert pane.model.selection == ("surface", 4)


def test_legend_hides_a_field(pane):
    pane.head.repaint()
    x, y, w, h, kind, number = pane.head.places[1]
    Test.mouseClick(pane.head, LEFT, pos=QtCore.QPoint(round(x + w / 2), round(y + h / 2)))
    assert (kind, number) == ("field", 2) and pane.model.hidden_fields == {1}


def test_never_takes_the_focus(app, pane_type):
    window = QtWidgets.QWidget()
    line, pane = QtWidgets.QLineEdit(window), pane_type(window)
    window.show()
    window.activateWindow()
    line.setFocus()
    app.processEvents()
    pane.set_content(pack(LensModel()), 1)
    pane.show()
    pane.command("select S3; set S1 radius 23; panel spots")
    app.processEvents()
    assert app.focusWidget() is line
    pane.release()


def test_same_data_again_keeps_the_edits_and_new_data_the_view(pane):
    pane.command("set S1 radius 23; select S3; zoom 5")
    pane.set_content(pack(LensModel()), 2)
    assert pane.model.changed and pane.model.selection == ("surface", 2)
    pane.set_content(pack({**LensModel().state(), "wavelengths": [0.55], "primary": 0}), 3)
    assert not pane.model.changed and pane.model.selection == ("surface", 2) and pane.model.view["mode"] == "free"


def test_back_to_an_earlier_result(pane):
    first = pane.item
    pane.command("set S1 radius 23")
    pane.set_content(pack(LensModel(T.DOUBLET)), 2)
    pane.set_content(first, 1)
    assert pane.model.changed and pane.model.now["system"]["surfaces"][0]["R"] == 23


def test_wrong_message_leaves_the_old_lens(pane):
    before = pane.model
    for item in ({"kind": "lens", "label": "", "meta": {}, "arrays": []}, {"kind": "lens", "label": "", "meta": {"lens": 5}, "arrays": []}):
        with pytest.raises(ValueError):
            pane.set_content(item, 9)
    assert pane.model is before
    pane.canvas.repaint()


def test_copy(pane, app):
    board = QtGui.QGuiApplication.clipboard()
    assert pane.copy() == "copied"
    data = board.mimeData()
    assert data.hasImage() and data.hasFormat("image/svg+xml") and board.image().width() >= 1200
    pane.copy("surfaces")
    assert board.text().splitlines()[1].split("\t")[:3] == ["Object", "", "∞"] and "22.0136" in board.text()
    pane.copy("values")
    assert "Focal length" in board.text()
    pane.table.selectRow(1)
    pane.copy("cells")
    assert board.text().startswith("S1\t")
    with pytest.raises(ValueError):
        pane.copy("sound")
    names = [a.text() for a in pane.menu_actions() if a]
    assert "Copy as picture" in names and "Copy values" in names


@pytest.mark.parametrize("size", [(480, 244), (480, 360), (560, 900), (900, 540), (1920, 1000), (200, 150)])
def test_nothing_covers_anything(pane, app, size):
    pane.resize(*size)
    app.processEvents()
    parts = [p for p in (pane.head, pane.canvas, pane.tabs, pane.spots, pane.curves, pane.table, pane.values) if p.isVisible()]
    assert pane.canvas in parts and pane.head in parts
    assert len(parts) >= 2
    for i, a in enumerate(parts):
        assert pane.rect().contains(a.geometry()) or size == (200, 150)
        for b in parts[i + 1:]:
            assert not a.geometry().intersects(b.geometry())


def test_view_for_the_list(pane):
    pane.set_view(4, (20, 0))
    view = pane.view()
    assert view["zoom"] == 4 and view["mode"] == "free" and view["area"][0] + view["area"][2] / 2 == pytest.approx(20, abs=1e-3)
    pane.set_view(area=(0, -5, 20, 10))
    with pytest.raises(ValueError):
        pane.set_view("banana")
    assert "f' = " in pane.describe()["note"]


def test_thumbnail_both_themes(pane_type, app):
    import studio_theme
    try:
        for theme in ("instrument", "panel"):
            studio_theme.set_current(theme)
            image = pane_type.thumbnail(pack(LensModel(T.GAUSS_1)), 76, 46)
            assert image.width() == 152 and len({image.pixel(x, 40) for x in range(152)}) > 5
    finally:
        studio_theme.set_current("instrument")


def test_empty_window(pane_type, app):
    pane = pane_type()
    pane.resize(500, 400)
    pane.show()
    app.processEvents()
    assert pane.describe() == {} and pane.view() == {} and pane.data() == []
    for action in pane.actions_by_name.values():
        if "save" not in action.text().lower():
            action.trigger()
    with pytest.raises(ValueError):
        pane.command("undo")
    pane.close()


def test_huge_zoom_stays_quick(pane, app):
    pane.command("set S2 diameter 9")                            # broken lines, too
    pane.set_view(2000, (3.0, 4.6))
    start = time.perf_counter()
    pane.canvas.repaint()
    assert time.perf_counter() - start < limit(0.5)


def test_opens_and_follows_with_the_largest_lens(pane_type, app):
    """Goal: 300 ms and 33 ms. The limits here are wider, for slow and busy test computers; the numbers of the notes come from demo/lens_times.py."""
    item, start = pack(T.largest()), time.perf_counter()
    pane = pane_type()
    pane.resize(1400, 900)
    pane.set_content(item, 1)
    pane.show()
    app.processEvents()
    opened, times = time.perf_counter() - start, []
    assert np.count_nonzero(pane.model.result.why == 0) == 315
    pane.model.grab(11, "move", (0.0, 0.0))
    for z in np.linspace(0, 1, 30):
        start = time.perf_counter()
        pane.model.drag_to(z)
        pane.refresh()
        app.processEvents()
        times.append(time.perf_counter() - start)
    pane.release()
    slack = 4.0 if os.environ.get("CI") else 1.0        # shared runners that also measure coverage are slower
    assert opened < 1.0 * slack and float(np.median(times)) < 0.1 * slack and not math.isnan(opened)


def test_moves_are_joined(pane):
    """Twenty movements that arrive together are computed once."""
    start = on_surface(pane, 4)
    send(pane.canvas, QtCore.QEvent.Type.MouseButtonPress, start)
    for i in range(20):
        send(pane.canvas, QtCore.QEvent.Type.MouseMove, start + QtCore.QPoint(-5 - i % 7, 0))
    QtWidgets.QApplication.processEvents()
    assert pane.canvas.steps <= 2
    send(pane.canvas, QtCore.QEvent.Type.MouseButtonRelease, start)


def test_layout_has_a_drawing_everywhere():
    for w in range(200, 2600, 200):
        for h in range(150, 1500, 150):
            _, parts = panes.layout(w, h, 14)
            assert all(p[2] > 0 and p[3] > 0 for p in parts.values()) and parts["canvas"][3] >= 0.35 * (h - draw.HEAD)
