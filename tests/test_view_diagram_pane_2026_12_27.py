"""The pane, with the mouse and the keys as synthetic events."""
import os
import sys
import time
import types

import numpy as np
import pytest
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

import _demo_diagram as demo
from _typeface import BOTH, typeface
from _view_desk import empty_clipboard  # noqa: F401
from fullseye_diagram_format import Drawing, Line, Shape, Text
from fullseye_diagram_model import pack, tr

Qt = QtCore.Qt
LEFT, SHIFT, CTRL, NO = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.NoModifier


@pytest.fixture(scope="module")
def studio():
    return demo.Studio()


@pytest.fixture(scope="module")
def big():
    return demo.imports()


@pytest.fixture
def pane(studio):
    frames = []

    def make(drawing, size=(900, 700), **options):
        frame = studio.window(drawing, size, **options)
        frames.append(frame)
        return frame.pane
    yield make
    for frame in frames:
        frame.pane.release()
        frame.close()
        frame.deleteLater()
    studio.module.language("en")
    studio.theme.set_current("instrument")


def spot(p, one):
    """The middle of an element on the canvas."""
    x, y, w, h = p.model.boxes[p.model.index[one]]
    return QtCore.QPointF(*p.model.view.to_screen(x + w / 2, y + h / 2)).toPoint()


def wheel(p, at, steps, mods=NO):
    at = QtCore.QPointF(at)
    event = QtGui.QWheelEvent(at, p.canvas.mapToGlobal(at), QtCore.QPoint(), QtCore.QPoint(0, 120 * steps), Qt.MouseButton.NoButton, mods, Qt.ScrollPhase.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(p.canvas, event)


def drag(p, start, end, mods=NO):
    canvas, here = p.canvas, QtCore.QPointF
    for kind, at, button, buttons in ((QtCore.QEvent.Type.MouseButtonPress, start, LEFT, LEFT), (QtCore.QEvent.Type.MouseMove, (start + end) / 2, Qt.MouseButton.NoButton, LEFT),
                                      (QtCore.QEvent.Type.MouseMove, end, Qt.MouseButton.NoButton, LEFT), (QtCore.QEvent.Type.MouseButtonRelease, end, LEFT, Qt.MouseButton.NoButton)):
        QtWidgets.QApplication.sendEvent(canvas, QtGui.QMouseEvent(kind, here(at), canvas.mapToGlobal(here(at)), button, buttons, mods))


def test_click_marks_and_says_the_identifier(pane):
    p, seen, lines = pane(demo.flow(demo.FLOW)), [], []
    p.selected.connect(seen.append)
    p.status.connect(lines.append)
    QTest.mouseClick(p.canvas, LEFT, NO, spot(p, "kind"))
    assert seen == ["kind"] and p.marked()["id"] == "kind" and "read, pack, picture" in lines[-1]
    QTest.mouseClick(p.canvas, LEFT, NO, QtCore.QPoint(5, 5))
    assert seen == ["kind", ""] and p.marked() is None


def test_marks_are_seen(pane):
    p = pane(demo.flow(demo.FLOW))
    before = p.canvas.grab().toImage()
    p.command("select kind")
    assert p.canvas.grab().toImage() != before
    p.command("clear")
    assert p.canvas.grab().toImage() == before


def test_drag_moves_and_does_not_select(pane):
    p = pane(demo.flow(demo.FLOW))
    p.command("zoom 2")
    x, y = p.model.view.x, p.model.view.y
    drag(p, spot(p, "kind"), spot(p, "kind") + QtCore.QPoint(60, 30))
    assert (x - p.model.view.x, y - p.model.view.y) == pytest.approx((30, 15)) and p.model.selected is None


def test_wheel_zooms_at_the_mouse(pane):
    p = pane(demo.flow(demo.FLOW))
    at = spot(p, "screen")
    before = p.model.view.to_drawing(at.x(), at.y())
    wheel(p, at, 3)
    assert p.model.view.scale > 1.5 and p.model.view.to_drawing(at.x(), at.y()) == pytest.approx(before)


def test_double_click_shows_everything(pane):
    p = pane(demo.flow(demo.FLOW))
    wheel(p, QtCore.QPoint(200, 200), 4)
    QTest.mouseDClick(p.canvas, LEFT, NO, QtCore.QPoint(50, 50))
    assert p.view()["mode"] == "fit" and p.model.view.whole()


def test_a_moved_picture_is_as_sharp_as_a_new_one(pane):
    p = pane(demo.blocks())
    p.command("zoom 1.37")
    p.command("select grab")
    p.canvas.grab()
    for dx, dy in ((13, -7), (-40.3, 22.8), (3, 0)):
        p.command(["pan", dx, dy])
        p.canvas.grab()
    moved = p.canvas.grab().toImage()
    p.canvas._layers = [[None, None, None], [None, None, None]]
    fresh = p.canvas.grab().toImage()
    a, b = (np.frombuffer(i.convertToFormat(QtGui.QImage.Format.Format_RGB32).constBits(), np.uint8).astype(int) for i in (moved, fresh))
    assert (np.abs(a - b) > 40).mean() < 0.002


def test_hover_only_looks(pane):
    p = pane(demo.flow(demo.FLOW))
    QTest.mouseMove(p.canvas, spot(p, "pack"))
    p.canvas.point_at(QtCore.QPointF(spot(p, "pack")))
    assert p.canvas.cursor == "pack" and p.model.selected is None


def test_time_cursors_by_click_shift_and_drag(pane):
    p, times = pane(demo.spi(), (1000, 420)), []
    p.time_changed.connect(times.append)

    def at(t, y=100):
        return QtCore.QPointF(*p.model.view.to_screen(p.model.x_of(t), y)).toPoint()
    QTest.mouseClick(p.canvas, LEFT, NO, at(9.5))
    QTest.mouseClick(p.canvas, LEFT, SHIFT, at(25))
    assert p.model.cursors == [9.5, 25.0] and times == [9.5]     # both went to an edge near by
    assert "0xEF" in p.marked()["value"] and "15.5 µs" in p.times.text()
    drag(p, at(9.5), at(12.5))
    assert p.model.cursors[0] == 12.5 and p.model.view.mode == "fit"


def test_keys(pane):
    p = pane(demo.sequence(demo.TALK))
    for key, mods in ((Qt.Key.Key_PageDown, NO), (Qt.Key.Key_Space, NO), (Qt.Key.Key_PageDown, NO), (Qt.Key.Key_PageUp, NO)):
        QTest.keyClick(p.canvas, key, mods)
    assert p.model.step == 1 and p.count.text() == "2 / 11"
    QTest.keyClick(p.canvas, Qt.Key.Key_Plus)
    assert p.view()["mode"] == "free"
    QTest.keyClick(p.canvas, Qt.Key.Key_1)
    assert p.view()["mode"] == "1:1" and p.view()["zoom"] == 1
    QTest.keyClick(p.canvas, Qt.Key.Key_0)
    assert p.view()["mode"] == "fit"
    QTest.keyClick(p.canvas, Qt.Key.Key_Left, CTRL)
    assert p.model.selected
    QTest.keyClick(p.canvas, Qt.Key.Key_Escape)
    assert p.model.selected is None and p.model.step is None


def test_page_keys_go_from_edge_to_edge(pane):
    p = pane(demo.spi(), (1000, 420))
    QTest.keyClick(p.canvas, Qt.Key.Key_PageDown)
    QTest.keyClick(p.canvas, Qt.Key.Key_PageDown)
    QTest.keyClick(p.canvas, Qt.Key.Key_PageDown, SHIFT)
    assert p.model.cursors == [0.5, 0.0]


def test_left_and_right_are_left_to_the_window(pane):
    p = pane(demo.flow(demo.FLOW))
    event = QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, Qt.Key.Key_Left, NO)
    p.canvas.keyPressEvent(event)
    assert not event.isAccepted()


def test_search_while_typing(pane):
    p = pane(demo.flow(demo.FLOW))
    QTest.keyClicks(p.find, "viewer")
    assert p.hits.text() == "1 / 2"
    QTest.keyClick(p.find, Qt.Key.Key_Return)
    assert p.hits.text() == "2 / 2"
    QTest.keyClick(p.find, Qt.Key.Key_Return, SHIFT)
    assert p.hits.text() == "1 / 2"
    QTest.keyClicks(p.find, "xx")
    assert p.hits.text() == "not found"
    QTest.keyClick(p.find, Qt.Key.Key_Escape)
    assert p.model.query == "" and p.find.text() == "" and p.hits.isHidden()


def test_content_takes_no_focus(studio):
    frame = QtWidgets.QWidget()
    box = QtWidgets.QVBoxLayout(frame)
    editor = QtWidgets.QLineEdit()
    box.addWidget(editor)
    frame.show()
    frame.activateWindow()
    editor.setFocus()
    p = studio.make(frame)
    box.addWidget(p)
    p.set_content(pack(demo.flow(demo.FLOW)), 1)
    p.command("find viewer")
    p.command("step off") if p.model.drawing.steps else None
    studio.app.processEvents()
    assert QtWidgets.QApplication.focusWidget() is editor
    frame.close()


def test_what_stays_glides_there(pane, studio, monkeypatch):
    clock = [100.0]                                              # the test turns the clock: a busy machine does not end the glide
    monkeypatch.setattr(sys.modules["fullseye_diagram_pane"], "time", types.SimpleNamespace(perf_counter=lambda: clock[0], monotonic=time.monotonic, sleep=time.sleep))
    a = Drawing(elements=[Shape("s", 0, 0, 100, 50), Text("s.t", 50, 25, "x", of="s"), Shape("r", 300, 0, 100, 50), Line("l", [[100, 25], [300, 25]], "s", "r", "arrow")])
    b = Drawing(elements=[Shape("s", 0, 200, 100, 50), Text("s.t", 50, 225, "x", of="s"), Shape("r", 300, 0, 100, 50), Line("l", [[100, 225], [300, 25]], "s", "r", "arrow"),
                          Shape("new", 0, 0, 50, 50)])
    p = pane(a)
    p.set_content(pack(b), 2)
    assert set(p.canvas._glide["moved"]) == {0, 1, 3, 4}         # r keeps its place
    clock[0] += 0.05
    y = p.canvas.shown()["s"][1]
    assert 0 < y < 200
    p.canvas.grab()
    p.set_content(pack(a), 3)                                    # changed again on the way: it goes on from where it is seen
    assert p.canvas.shown()["s"][1] == pytest.approx(y, abs=1)
    clock[0] += 1
    end = time.monotonic() + 20
    while p.canvas._glide is not None and time.monotonic() < end:
        studio.app.processEvents()
        time.sleep(0.005)
    assert p.canvas._glide is None and p.canvas.shown()["s"][1] == 0


def test_new_data_keeps_zoom_and_selection(pane):
    p = pane(demo.sequence(demo.TALK))
    p.command("zoom 1.4")
    p.command("select viewer")
    p.command("step 3")
    p.set_content(pack(demo.sequence(demo.TALK + "Person > window: close")), 2)
    assert p.view()["zoom"] == 1.4 and p.marked()["id"] == "viewer" and p.count.text() == "3 / 12"


def test_wrong_content_leaves_the_old(pane):
    p = pane(demo.flow(demo.FLOW))
    bad = {"kind": "diagram", "label": "", "meta": {}, "arrays": [np.frombuffer(b'{"format": "fullseye-diagram"}', np.uint8)]}
    with pytest.raises(ValueError):
        p.set_content(bad, 2)
    with pytest.raises(ValueError):
        p.set_content({"kind": "picture"}, 2)
    assert p.serial == 1 and len(p.model.elements) == 37


def test_empty_drawing_is_shown(pane):
    p = pane(Drawing())
    assert p.describe()["size"] == [320, 200]
    p.canvas.grab()
    wheel(p, QtCore.QPoint(9, 9), 1)
    QTest.mouseClick(p.canvas, LEFT, NO, QtCore.QPoint(50, 50))


def test_small_map(pane):
    p = pane(demo.flow(demo.FLOW))
    assert p.map.isHidden()                                      # a small drawing needs none
    p.toggle_map()
    p.command("zoom 3")
    area, _f = p.map._where()
    QTest.mouseClick(p.map, LEFT, NO, QtCore.QPointF(area.center().x(), area.bottom() - 2).toPoint())
    assert p.model.view.y > p.model.bounds[1] + p.model.bounds[3] * 0.9


def test_set_view(pane):
    p = pane(demo.blocks())
    p.set_view(2, "camera")
    b = p.model.boxes[p.model.index["camera"]]
    assert (p.model.view.x, p.model.view.y) == pytest.approx((b[0] + b[2] / 2, b[1] + b[3] / 2))
    p.set_view(area="0,0,300,200")
    assert p.view()["area"][2] >= 300
    for wrong in ({"zoom": "wide"}, {"at": "1"}, {"at": (1, 2, 3)}, {"area": (0, 0, 0, 0)}, {"zoom": 0}):
        with pytest.raises(ValueError):
            p.set_view(**wrong)


def test_copy(pane):
    p, said = pane(demo.flow(demo.FLOW)), []
    p.said.connect(said.append)
    board = QtWidgets.QApplication.clipboard()
    p.copy()
    image = board.mimeData().imageData()
    assert image.width() == pytest.approx(2 * p.model.bounds[2], abs=1) and board.mimeData().hasFormat("image/png")
    p.copy("svg")
    assert board.mimeData().hasFormat("image/svg+xml") and board.text().startswith("<svg")
    p._copy_and_say("id")
    assert "Click on an element first" in said[-1]
    p.command("select kind")
    p.copy("id")
    assert board.text() == "kind"
    with pytest.raises(ValueError, match="picture, svg, id, visible"):
        p.copy("cells")


def test_menu(pane):
    p = pane(demo.flow(demo.FLOW))
    p.canvas.point_at(QtCore.QPointF(spot(p, "pack")))
    p.canvas.meant = p.canvas.cursor                             # as the window does for a right click
    actions = {a.text(): a for a in p.menu_actions() if a}
    assert {"Copy as picture", "Copy as SVG"} <= set(actions) and actions["Highlight"].isEnabled()
    actions["Grey out the others"].trigger()
    assert p.model.is_grey("start") and not p.model.is_grey("kind")


@pytest.mark.parametrize("ending, start", [("png", b"\x89PNG"), ("svg", b"<svg"), ("pdf", b"%PDF-"), ("json", b"{"), ("csv", b"\xef\xbb\xbfid,")])
def test_save(pane, tmp_path, ending, start):
    p = pane(demo.flow(demo.FLOW))
    p.save(tmp_path / ("a." + ending))
    assert (tmp_path / ("a." + ending)).read_bytes().startswith(start)
    with pytest.raises(ValueError):
        p.save(tmp_path / "a.gif")


def test_no_button_lies_on_the_drawing(pane):
    p = pane(demo.spi(), (480, 360))
    assert p.tool_actions() == []
    canvas = QtCore.QRect(p.canvas.pos(), p.canvas.size())
    for other in (p.bar, p.times, p.levels):
        assert not canvas.intersects(QtCore.QRect(other.pos(), other.size()))
    assert canvas.width() >= 240 and canvas.height() >= 240


@pytest.mark.parametrize("width", [240, 300, 480, 1900])
def test_bar_fits_at_every_width(pane, studio, width):
    p = pane(demo.sequence(demo.TALK), (width, 360))
    p.search("viewer")
    studio.app.processEvents()
    seen = [w for w in (*p.buttons.values(), p.find, p.hits, p.count) if not w.isHidden()]
    boxes = sorted((w.x(), w.x() + w.width()) for w in seen)
    assert boxes[-1][1] <= p.bar.width() and all(a[1] <= b[0] for a, b in zip(boxes, boxes[1:]))
    assert p.minimumWidth() <= 240


@pytest.mark.parametrize("code", ["ja", "zh", "tw", "ko", "de", "fr"])
def test_languages(pane, studio, code):
    p = pane(demo.flow(demo.FLOW), language=code)
    assert p.actions_by_name["copy"].text() == tr("Copy as picture", code) != "Copy as picture" and p.find.placeholderText() == tr("Find", code)


def test_light_and_dark_ground(pane):
    colours = [pane(demo.flow(demo.FLOW), theme=t).canvas.grab().toImage().pixelColor(3, 3).lightness() for t in ("panel", "instrument")]
    assert colours[0] > 240 and colours[1] < 50


def test_painted_and_thumbnail(pane, studio):
    p, seen = pane(demo.flow(demo.FLOW)), []
    p.painted.connect(seen.append)
    item = pack(demo.states())
    p.set_content(item, 7)
    p.canvas.repaint()
    assert seen[-1] == 7
    small = p.thumbnail(item, 76, 46)
    assert small.width() <= 76 and small.height() <= 46
    assert p.thumbnail(pack(demo.spi()), 76, 46).width() == 76   # an older result, not the one in the window


def test_shared_time(pane):
    p = pane(demo.spi(), (900, 400))
    p.set_time(99)
    assert p.model.cursors[0] == 34


def test_five_thousand_elements_follow_the_mouse(pane, studio, big):
    slack = 4.0 if os.environ.get("CI") else 1.0        # a shared runner that also measures coverage took 1.93 s
    item = pack(big)
    start = time.perf_counter()
    p = pane(big, (1280, 800))
    opened = time.perf_counter() - start
    assert item["arrays"][0].nbytes < 3e6 and opened < 1.5 * slack       # generous: the measured times are in NOTES.md
    times = []
    for i in range(25):
        start = time.perf_counter()
        wheel(p, QtCore.QPoint(500, 300), 0.25)
        p.canvas.repaint()
        times.append(time.perf_counter() - start)
    assert sorted(times)[12] < 0.033 * slack
    p.command("fit")
    p.canvas.repaint()
    x = p.model.view.x
    p.command("zoom 0.4")
    drag(p, QtCore.QPoint(300, 300), QtCore.QPoint(380, 340))
    assert p.model.view.x != x


def test_released_pane_is_quiet(pane):
    p = pane(demo.flow(demo.FLOW))
    p.release()
    assert p.view() == {} and p.describe() == {}
    p.canvas.repaint()
    with pytest.raises(ValueError, match="empty"):
        p.command("fit")


@pytest.fixture(params=BOTH)
def letters(request, studio):
    """The boxes of a platform without fonts, then Segoe UI."""
    with typeface(QtWidgets.QApplication.instance(), request.param):
        yield request.param


def test_clear_colours_upright_words_and_pictures_look_the_same_everywhere(letters, pane):
    """Alpha, turned words and a picture in a shape: the window (Qt) and the file (Pillow) agree, and SVG names them."""
    import base64
    import io

    from PIL import Image

    from fullseye_diagram_model import DiagramModel
    space = io.BytesIO()
    Image.fromarray(np.dstack([np.full((8, 8), v, np.uint8) for v in (200, 30, 40)])).save(space, "PNG")
    d = Drawing(elements=[
        Shape("below", 0, 0, 200, 100, fill="#ffffff", stroke="none", width=0),
        Shape("half", 20, 20, 60, 60, fill="#0000ff", alpha=0.5, stroke="none", width=0),
        Line("thin", [[0, 90], [200, 90]], stroke="#000000", width=6, alpha=0.25),
        Shape("photo", 120, 20, 40, 40, fill="none", stroke="none", width=0, image=base64.b64encode(space.getvalue()).decode("ascii")),
        Text("up", 185, 50, "IIIIIIII", 16, turn=True, color="#000000")])
    p = pane(d)
    qt = p.image(1.0, "light").convertToFormat(QtGui.QImage.Format.Format_RGB888)
    seen = np.frombuffer(qt.constBits(), np.uint8).reshape(qt.height(), qt.bytesPerLine())[:, :qt.width() * 3].reshape(qt.height(), qt.width(), 3).astype(int)
    file = np.asarray(DiagramModel(d).picture(1.0).convert("RGB")).astype(int)
    for name, image, one in (("window", seen, p.model), ("file", file, DiagramModel(d))):
        x, y = (round(-v) for v in one.bounds[:2])
        assert np.abs(image[y + 50, x + 50] - (128, 128, 255)).max() <= 2, name
        assert np.abs(image[y + 90, x + 100] - (191, 191, 191)).max() <= 2, name
        assert np.abs(image[y + 40, x + 140] - (200, 30, 40)).max() <= 2
        dark = np.argwhere(image[y + 5:y + 80, x + 165:x + 200].max(axis=2) < 140)
        assert len(dark) and np.ptp(dark[:, 0]) > 2 * np.ptp(dark[:, 1])       # the word is higher than wide
    text = d.to_svg()
    assert 'fill-opacity="0.5"' in text and "rotate(-90 185 50)" in text and "data:image/png;base64," in text
    with pytest.raises(ValueError, match="alpha must be"):
        Drawing(elements=[Shape("a", alpha=2.0)]).to_json()
    with pytest.raises(ValueError, match="image must be a PNG"):
        Drawing(elements=[Shape("a", image="file:///etc/passwd")]).to_json()
