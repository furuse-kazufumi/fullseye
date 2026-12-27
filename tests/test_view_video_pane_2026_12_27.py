"""The widget: mouse and keys by synthetic events, looks at different sizes, copying, closing. Off screen."""
import threading
import time

import numpy as np
import pytest
from clockkit import limit

pytest.importorskip("PySide6")
pytest.importorskip("studio_theme")                              # comes with fullseye
from PySide6 import QtCore, QtGui, QtWidgets                     # noqa: E402
from PySide6.QtTest import QTest                                 # noqa: E402

import fullseye_view_video_model as M                            # noqa: E402
import fullseye_view_video_pane as P                             # noqa: E402
import fullseye_view_video_words as W                            # noqa: E402
from _view_video import number, folder, stack, steady  # noqa: E402, F401
from _view_desk import empty_clipboard  # noqa: E402, F401

Qt = QtCore.Qt
LEFT, NONE, SHIFT = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier


@pytest.fixture(scope="module")
def app():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    yield app
    QtGui.QGuiApplication.clipboard().clear()                    # PySide6 6.12 off screen crashes at exit when Python data are still in it


def spin(app, ready=lambda: False, seconds=20.0):
    end = time.monotonic() + seconds
    while not ready() and time.monotonic() < end:
        app.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 5)
        time.sleep(0.001)
    return ready()


@pytest.fixture
def pane(app, stack):
    pane = P.pane_class(QtWidgets, QtGui, QtCore)()
    pane.resize(800, 560)
    pane.show()
    pane.heard = []
    pane.selected.connect(pane.heard.append)
    pane.told = []
    pane.said.connect(pane.told.append)
    pane.set_content(M.pack(stack, rate=10, curve="mean"), 1)
    assert spin(app, pane.model.complete)
    yield pane
    pane.release()
    pane.close()
    pane.deleteLater()
    app.processEvents()


def middle(widget):
    return QtCore.QPoint(widget.width() // 2, widget.height() // 2)


def wheel(widget, position, steps, side=0):
    position = QtCore.QPointF(position)
    event = QtGui.QWheelEvent(position, widget.mapToGlobal(position), QtCore.QPoint(), QtCore.QPoint(side, 120 * steps), Qt.MouseButton.NoButton, NONE,
                              Qt.ScrollPhase.NoScrollPhase, False)
    QtWidgets.QApplication.sendEvent(widget, event)


def drag(widget, start, end, keys=NONE):
    QTest.mousePress(widget, LEFT, keys, start)
    for i in (1, 2, 3):
        at = QtCore.QPointF(start + (end - start) * i / 3)
        QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, at, widget.mapToGlobal(at), Qt.MouseButton.NoButton, LEFT, keys))
    QTest.mouseRelease(widget, LEFT, keys, end)


def on_axis(pane, n, bottom=False):
    axis = pane.axis
    return QtCore.QPoint(round(axis.x_frame(n) + 1), int(axis.strip_top + (axis.strip_height if bottom else axis.strip_height / 2)))


def test_click_on_the_time_goes_to_the_frame(app, pane):
    QTest.mouseClick(pane.axis, LEFT, NONE, on_axis(pane, 33))
    assert pane.model.n == 33 and pane.heard == [{"frame": 33}]
    assert spin(app, pane.model.complete) and number(pane.model.frame.original) == 33


def test_drag_on_the_time(app, pane):
    drag(pane.axis, on_axis(pane, 10), on_axis(pane, 50))
    assert pane.model.n == 50 and spin(app, pane.model.complete)


def test_drag_with_shift_makes_a_loop_and_its_end_can_be_moved(pane):
    drag(pane.axis, on_axis(pane, 12), on_axis(pane, 40), SHIFT)
    assert pane.model.loop == (12, 40) and pane.model.looping and pane.heard == [{"loop": [12, 40]}]
    drag(pane.axis, on_axis(pane, 40), on_axis(pane, 25))
    assert pane.model.loop == (12, 25)


def test_playing_goes_on_after_a_click_on_the_time(app, pane):
    pane.model.play()
    QTest.mouseClick(pane.axis, LEFT, NONE, on_axis(pane, 20))
    assert pane.model.playing or pane.model.play_later
    assert spin(app, lambda: pane.model.n >= 22, 5)


def test_click_on_a_mark(pane):
    pane.model.mark(30, "event")
    QTest.mouseClick(pane.axis, LEFT, NONE, on_axis(pane, 30, True) + QtCore.QPoint(4, 0))
    assert pane.model.n == 30


def test_wheel_and_double_click_on_the_time(pane):
    wheel(pane.axis, on_axis(pane, 30), 3)
    assert pane.model.window and pane.model.axis()[0] < 3.0 < pane.model.axis()[1]
    start = pane.model.axis()[0]
    wheel(pane.axis, on_axis(pane, 30), 0, side=-120)
    assert pane.model.axis()[0] > start
    QTest.mouseDClick(pane.axis, LEFT, NONE, on_axis(pane, 30))
    assert pane.model.window is None


def test_mouse_over_the_time_shows_a_preview(app, pane):
    QTest.mouseMove(pane.axis, on_axis(pane, 44))
    app.processEvents()
    assert pane.axis.hover == 44 and spin(app, lambda: 44 in pane.model.thumbs)
    assert number(pane.model.thumbs[44]) == 44 and pane.model.n == 0


def test_wheel_keeps_the_point_under_the_mouse(pane):
    canvas, at = pane.canvas, QtCore.QPoint(360, 180)
    room = canvas.room_at(QtCore.QPointF(at))
    before = pane.model.picture_point(*canvas.in_room(QtCore.QPointF(at), room))
    wheel(canvas, at, 4)
    assert pane.model.mode == "free" and pane.model.picture_point(*canvas.in_room(QtCore.QPointF(at), room)) == pytest.approx(before)


def test_drag_moves_and_double_click_fits(pane):
    wheel(pane.canvas, middle(pane.canvas), 4)
    x = pane.model.visible()[0]
    drag(pane.canvas, middle(pane.canvas), middle(pane.canvas) - QtCore.QPoint(60, 0))
    assert pane.model.visible()[0] > x and pane.model.point is None
    QTest.mouseDClick(pane.canvas, LEFT, NONE, middle(pane.canvas))
    assert pane.model.mode == "fit"


def test_click_marks_a_point_and_shift_drag_an_area(pane):
    QTest.mouseClick(pane.canvas, LEFT, NONE, middle(pane.canvas))
    x, y = pane.model.point
    assert abs(x - 80) <= 1 and abs(y - 48) <= 5 and pane.marked()["value"].startswith("(")
    drag(pane.canvas, middle(pane.canvas), middle(pane.canvas) + QtCore.QPoint(100, 60), SHIFT)
    assert len(pane.model.point) == 4 and pane.heard[-1] == {"area": list(pane.model.point)}
    QTest.mouseClick(pane.canvas, LEFT, SHIFT, middle(pane.canvas))
    assert pane.model.point is None


def test_keys(app, pane):
    model, key = pane.model, Qt.Key
    for press, n in ((key.Key_Right, 1), (key.Key_Right, 2), (key.Key_Left, 1), (key.Key_End, 59), (key.Key_Home, 0)):
        QTest.keyClick(pane, press)
        assert model.n == n
    QTest.keyClick(pane, key.Key_Right, SHIFT)
    assert model.n == 10
    QTest.keyClick(pane, key.Key_M), QTest.keyClick(pane, key.Key_I), QTest.keyClick(pane, key.Key_Home), QTest.keyClick(pane, key.Key_N)
    assert list(model.marks) == [10] and model.n == 10 and model.loop == (10, 59)
    QTest.keyClick(pane, key.Key_PageUp)
    assert model.speed == 1.5
    QTest.keyClick(pane, key.Key_Space)
    assert model.playing or model.play_later
    QTest.keyClick(pane, key.Key_Space)
    assert not model.playing and spin(app, model.complete)


def test_the_same_zoom_on_both_sides(app, pane, stack):
    def negative(picture):
        return 255 - picture
    pane.release()
    pane.model.function = negative
    pane.set_content(M.pack(stack, rate=10), 2)
    assert spin(app, pane.model.complete) and pane.model.panels() == ["original", "result"]
    (_a, one), (_b, two) = pane.canvas.rooms()
    assert one.size() == two.size()
    pane.set_view(area=(0, 0, 60, 40))
    shot = pane.canvas.grab().toImage()
    for x, y in ((one.width() // 4, 30), (one.width() // 2, one.height() // 2)):
        first, second = (shot.pixelColor(r.x() + x, r.y() + y).red() for r in (one, two))
        assert abs(first + second - 255) <= 2


def test_it_never_takes_the_focus(app, stack):
    other = QtWidgets.QLineEdit()
    other.show()
    other.activateWindow()
    other.setFocus()
    app.processEvents()
    pane = P.pane_class(QtWidgets, QtGui, QtCore)()
    pane.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    pane.show()
    pane.set_content(M.pack(stack, play=True), 1)
    spin(app, seconds=0.3)
    assert app.focusWidget() is not pane and not pane.canvas.hasFocus()
    assert len(pane.findChildren(QtWidgets.QToolButton)) >= 3
    assert all(b.focusPolicy() == Qt.FocusPolicy.NoFocus for b in pane.findChildren(QtWidgets.QToolButton))
    pane.release(), pane.close(), other.close()


@pytest.mark.parametrize("size", [(240, 150), (480, 242), (480, 360), (1000, 640), (1920, 1080)])
@pytest.mark.parametrize("language", ["en", "de", "ja"])
def test_nothing_covers_anything_at_any_size(app, stack, size, language):
    W.language(language)
    try:
        pane = P.pane_class(QtWidgets, QtGui, QtCore)()
        pane.resize(*size)
        pane.show()
        pane.set_content(M.pack(stack, kind="video"), 1)
        app.processEvents()
        assert (pane.width(), pane.height()) == size
        parts = [pane.canvas.geometry(), pane.axis.geometry(), pane.bar.geometry()]
        assert not any(a.intersects(b) for i, a in enumerate(parts) for b in parts[:i]) and parts[-1].bottom() == size[1] - 1
        assert pane.canvas.height() >= 0.25 * size[1]
        buttons = [b.geometry() for b in pane.buttons.values() if b.isVisible()]
        assert not any(a.intersects(b) for i, a in enumerate(buttons) for b in buttons[:i]) and all(b.right() < size[0] for b in buttons) and len(buttons) >= 3
        assert size[0] < 480 or len(buttons) == 8
        pane.release(), pane.close()
    finally:
        W.language("en")


def test_copy(app, pane):
    board = QtGui.QGuiApplication.clipboard()
    assert pane.copy("picture") and board.image().width() == 160
    pane.model.set_point((3, 4))
    assert "x=3 y=4" in pane.copy("value") and "x=3 y=4" in board.text()
    pane.copy("curve")
    assert board.text().startswith("frame\tseconds\tmean")
    with pytest.raises(ValueError):
        pane.copy("moon")
    assert {"copy", "save", "copy_value"} <= {n for n, a in pane.actions_by_name.items() if a in pane.menu_actions()}


def test_commands_and_saving_through_the_pane(app, pane, tmp_path):
    assert "Frame 21 " in pane.command("frame 21")
    pane.save(tmp_path / "x.png")               # waits for the exact frame, the window goes on
    from PIL import Image
    assert number(np.asarray(Image.open(tmp_path / "x.png"))) == 21
    assert number(pane.data()[0]) == 21
    pane.command("play")
    pane.save(str(tmp_path / "y.png"))
    assert pane.model.playing                                    # playing goes on after saving


def test_error_and_empty_are_drawn(app, pane, tmp_path):
    path = tmp_path / "gone.npy"
    np.save(path, np.zeros((5, 20, 20, 3), np.uint8))
    item = M.pack(str(path))
    path.unlink()
    pane.set_content(item, 5)
    assert spin(app, lambda: pane.model.error)
    pane.grab()
    QTest.keyClick(pane, Qt.Key.Key_Space), QTest.mouseClick(pane.axis, LEFT, NONE, middle(pane.axis)), wheel(pane.canvas, middle(pane.canvas), 1)
    assert "error" in pane.describe()
    pane.release()
    pane.grab()
    assert pane.describe() == {}


def test_a_slow_processing_does_not_hold_the_window(app, pane, stack):
    pane.release()
    go = threading.Event()                                       # the processing ends when the test says so: no race with a clock
    pane.model.function = lambda picture: go.wait(30) and picture
    pane.set_content(M.pack(stack, kind="video"), 3)
    spin(app, lambda: pane.model.ready_file)
    gaps, last, end = [], time.perf_counter(), time.perf_counter() + 1.2
    pane.model.play()
    while time.perf_counter() < end:
        app.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 5)
        now = time.perf_counter()
        gaps.append(now - last)
        last = now
    assert max(gaps) < 10 and float(np.median(gaps)) < limit(0.05)    # held by the processing, one gap would be 30 s
    assert pane.model.dropped_now() > 5
    start = time.perf_counter()
    pane.release()
    assert time.perf_counter() - start < limit(1.5) and not go.is_set()    # it gives the threads 1 s; the processing goes on for 30
    go.set()


def test_words_are_complete():
    import re
    text = open(P.__file__, encoding="utf-8").read()
    used = set(re.findall(r'\btr\("([^"]+)"', text)) | set(M.CURVES.values())
    assert used <= set(W.WORDS), used - set(W.WORDS)
    for english, others in W.WORDS.items():
        assert len(others) == len(W.LANGUAGES) - 1 and all(o.strip() and o.count("%s") == english.count("%s") for o in others), english
    assert not any(v for k, v in W.REVIEWED.items() if k != "en")
