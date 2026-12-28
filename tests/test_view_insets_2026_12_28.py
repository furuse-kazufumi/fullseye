"""Small windows over a picture: the line stays at its pixels, the enlarged pixels are those of the picture, and a large window shows the same inset.

What counts is read from the drawn image, not from the numbers of the model. Nothing appears on a screen."""
import json
import os
import subprocess
import sys

import numpy as np
import pytest

import fullseye_view as view
from fullseye_view_insets_model import Insets, Look, View, _crosses, _reduced, on_edge, read_all, read_target, wrap

SIZE = (640, 480)


def wide(text, size, bold=False):
    return len(text) * size * .55


LOOK = Look(wide, lambda x, y, w, h: np.zeros((h, w, 4), np.uint8), lambda role: "#808080", 12)


def seen(size=(900, 700), scale=1.0, dx=0.0, dy=0.0, ratio=1.0):
    return View(size, (scale, 0, 0, scale, dx, dy), ratio, SIZE)


# --------------------------------------------------------------------------- #
# the model
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("seed", range(6))
def test_places_hide_nothing_and_lines_do_not_cross(seed):
    rng = np.random.default_rng(seed)
    insets, now = Insets(SIZE), seen(scale=1.4)
    for i in range(5):
        insets.add(target=[int(rng.integers(10, 600)), int(rng.integers(10, 440)), 20, 20], title="Defect %d" % i, blocks=[{"table": [["length", "0.42", "mm"]]}])
    laid = insets.laid(now, LOOK)
    assert len(laid) == 5
    for i, (_a, _p, box, tip) in enumerate(laid):
        assert (box[:2] >= 0).all() and (box[2:] <= now.size).all()
        for j, (_b, _q, other, there) in enumerate(laid):
            assert not ((there > box[:2]) & (there < box[2:])).all(), "inset %d hides the end of line %d" % (i, j)
            if i != j:
                assert not (np.minimum(box[2:], other[2:]) - np.maximum(box[:2], other[:2]) > 0).all()
                assert not _crosses(tip, on_edge(box, tip), there, on_edge(other, there))
    assert insets.troubled(now, LOOK) == set()


def test_who_has_no_place_is_in_a_list_and_can_be_brought_out():
    insets, now = Insets(SIZE), seen((420, 300), .6)
    for i in range(14):
        insets.add(target=[40 * i + 5, 200], title="Pore %d" % i, blocks=[{"text": "some words about it"}, {"table": [["area", str(i), "px"]]}])
    insets.laid(now, LOOK)
    left = [i["number"] for i in insets.all if i["listed"]]
    assert left and len(left) < 14 and insets.list_at is not None
    assert {f["shown"] for f in insets.facts()} == {"open", "in the list"}
    insets.first(left[0])
    insets.laid(now, LOOK)
    assert not insets.all[insets.find(left[0])]["listed"]
    texts = " ".join(s[3] for s in insets.panels(now, LOOK) if s[0] == "text")
    assert "Pore" in texts and "area" not in texts.split("more places")[-1]


def test_place_and_size_come_back_with_the_size_of_the_window():
    insets = Insets(SIZE)
    for x in (50, 300, 550):
        insets.add(target=[x, 200, 30, 30], title="a", blocks=[{"text": "words"}])
    before = [box.tolist() for _i, _p, box, _t in insets.laid(seen(), LOOK)]
    insets.laid(seen((900, 660)), LOOK)
    assert [box.tolist() for _i, _p, box, _t in insets.laid(seen(), LOOK)] == before


def test_a_larger_window_brings_them_out_of_the_list():
    insets = Insets(SIZE)
    for x in (100, 400):
        insets.add(target=[x, 200, 40, 30], title="a", blocks=[{"zoom": {}}, {"text": "word\n" * 8}])
    insets.laid(seen((420, 330), .6), LOOK)
    assert any(i["listed"] for i in insets.all)
    insets.laid(seen((1200, 900)), LOOK)
    assert not any(i["listed"] for i in insets.all) and insets.list_at is None


def test_no_text_is_wider_than_its_room():
    for text in ("a verylongwordwithoutanyblankinit x", "合成した面の欠陥の範囲で測定した値", "", "a\nb c"):
        for room in (30, 77, 200):
            lines = wrap(text, room, 12, wide)
            assert all(wide(t, 12) <= room for t in lines) and "".join(lines).replace(" ", "") == text.replace(" ", "").replace("\n", "")
    insets = Insets(SIZE)
    number = insets.add(target=[5, 5], title="t" * 90, blocks=[{"table": [["the name of a very long quantity indeed", "123456.789", "mm/m", "ng"]]}, {"text": "y" * 200}],
                        source="z" * 150)
    for size in ((900, 700), (260, 200), (130, 100)):
        for folded in (False, True):
            insets.change(number, folded=folded)
            made = insets.panel(insets.all[0], seen(size), LOOK)
            for shape in made.scene:
                if shape[0] == "text":
                    length = wide(shape[3], shape[5])
                    left = shape[1] - (length if shape[6] == "right" else 0)
                    assert left >= -.01 and left + length <= made.scene.size[0] + .01, (size, shape)


def test_numbers_are_not_used_again_and_undo_brings_all_back():
    insets = Insets(SIZE)
    a, b = insets.add(target=[1, 2]), insets.add(target=[3, 4])
    insets.remove(b)
    assert insets.add(target=[5, 6]) == 3
    insets.undo()
    insets.undo()
    assert [i["number"] for i in insets.all] == [a, b]
    insets.remove()
    assert not insets.all and insets.undo() and len(insets.all) == 2


def test_mean_of_a_reduced_place():
    pixels = np.random.default_rng(0).integers(0, 256, (7, 11, 4), np.uint8)
    small = _reduced(pixels, 3)
    assert small.shape == (3, 4, 4)
    for i in range(3):
        for j in range(4):
            part = pixels[3 * i:3 * i + 3, 3 * j:3 * j + 3].reshape(-1, 4).astype(float).mean(0)
            assert np.abs(small[i, j] - part).max() <= .5


@pytest.mark.parametrize("wrong, says", [
    ({"target": [700, 10]}, "outside"), ({"target": [1, 2, 3]}, "target is"), ({"target": [1, 2, 0, 5]}, "above 0"), ({"target": [float("nan"), 2]}, "x, y"),
    ({"target": {"star": 1}}, "one of point"), ({"colour": "red"}, "takes title"), ({}, "needs a title"), ({"title": "a", "blocks": [{"zoom": {}}]}, "needs an area"),
    ({"target": [5, 5], "blocks": [{"zoom": {"factor": 2.5}}]}, "whole number"), ({"target": [5, 5], "blocks": [{"table": [["a", 1, "mm", "bad"]]}]}, "state"),
    ({"title": "a", "blocks": [{"image": np.zeros((3, 3))}]}, "uint8")])
def test_a_wrong_inset_is_refused_and_nothing_changes(wrong, says):
    insets = Insets(SIZE)
    with pytest.raises(ValueError, match=says):
        insets.add(**wrong)
    assert not insets.all and not insets.past


def test_targets_are_read():
    assert read_target([3.7, 4], SIZE) == {"point": [3, 4]} and read_target((1, 2, 3, 4), SIZE) == {"area": [1, 2, 3, 4]}
    assert read_target([[1, 1], [5, 1], [3, 6]], SIZE) == {"outline": [[1, 1], [5, 1], [3, 6]]}
    with pytest.raises(ValueError, match="a list of dicts"):
        read_all(["x"], SIZE)


def test_every_word_has_six_languages():
    from fullseye_view_insets_words import WORDS
    for text, others in WORDS.items():
        assert len(others) == 6 and all(others) and all(o.count("%") == text.count("%") for o in others), text


# --------------------------------------------------------------------------- #
# what is drawn
# --------------------------------------------------------------------------- #
SPOT = (211, 137)


def marked_picture():
    """Grey, and one yellow pixel at SPOT."""
    picture = np.full((480, 640, 3), 90, np.uint8)
    picture[SPOT[1], SPOT[0]] = 255, 255, 0
    return picture


@pytest.fixture(scope="module")
def app():
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def pane(app):
    one = a_pane()
    yield one
    one.release()
    one.close()


def a_pane(size=(900, 700)):
    from PySide6 import QtCore, QtGui, QtWidgets

    import fullseye_view_widget
    one = fullseye_view_widget.pane_class(QtWidgets, QtGui, QtCore)()
    one.resize(*size)
    one.show()
    return one


def grabbed(widget):
    from PySide6 import QtWidgets
    QtWidgets.QApplication.processEvents()
    return _array(widget.grab().toImage())


def ringed(image, ratio):
    """Is the yellow pixel, found in the image, in the middle of the mark, and is it free? The mark is magenta."""
    r, g, b = (image[..., i].astype(int) for i in range(3))
    ys, xs = np.nonzero((r > 110) & (g > 110) & (b < 85) & (r - b > 40) & (abs(r - g) < 12))
    assert len(xs), "the pixel is not seen"
    x, y = xs.mean() + .5, ys.mean() + .5
    half = max(np.ptp(xs), np.ptp(ys)) / 2 + .5
    magenta = (r - g > 60) & (b - g > 60)
    if half * 2 / ratio >= 10:                                   # a square around the large pixel
        around = [(xs.min() - 1, y), (xs.max() + 1, y), (x, ys.min() - 1), (x, ys.max() + 1)]
        reach = 2 * ratio + 1
    else:
        turn = np.arange(36) * np.pi / 18
        around, reach = [(x + 6 * ratio * np.cos(t), y + 6 * ratio * np.sin(t)) for t in turn], .75 * ratio + .6
    yy, xx = np.mgrid[:image.shape[0], :image.shape[1]] + .5
    on = magenta[max(0, int(y - 60)):int(y + 60), max(0, int(x - 60)):int(x + 60)]
    cy, cx = yy[max(0, int(y - 60)):int(y + 60), 0][:, None], xx[0, max(0, int(x - 60)):int(x + 60)][None]
    assert all((on & (np.hypot(cx - a, cy - b) <= reach + .5)).any() for a, b in around), (x, y, half)
    if half * 2 / ratio < 10:
        assert not (on & (np.hypot(cx - x, cy - y) < 3.5 * ratio)).any()
        far = np.hypot(cx - x, cy - y)
        assert (on & (far > 9 * ratio) & (far < 11 * ratio)).any(), "no line comes to the mark"
    return x, y


def follow_the_pixel(ratio):
    one = a_pane()
    one.set_content(view.pack(marked_picture()), 1)
    one.command(["inset", "add", json.dumps({"target": list(SPOT), "blocks": [{"text": "here"}]})])
    canvas, places = one.canvas, set()
    for scale, dx, dy, turn in ((1, 0, 0, 0), (1, 60, -30, 0), (2.5, 0, 0, 0), (6, 0, 0, 0), (6, -90, 70, 0), (24, 0, 0, 0), (3, 0, 0, 30), (3, 40, 0, 90)):
        canvas.resetTransform()
        canvas._set_scale(scale)
        canvas.rotate(turn)
        canvas.centerOn(SPOT[0] + .5 + dx / scale, SPOT[1] + .5 + dy / scale)
        one.layer.mend()                                         # what the timer does when the picture rests
        where = canvas.mapFromScene(SPOT[0] + .5, SPOT[1] + .5)
        x, y = ringed(grabbed(canvas.viewport()), ratio)
        assert abs(x - where.x() * ratio) <= 2 * ratio and abs(y - where.y() * ratio) <= 2 * ratio
        places.add((round(x), round(y)))
    assert len(places) >= 3                                      # it has moved
    one.close()


def same_pixels(ratio):
    """Every pixel of the enlarged place is a square of whole screen pixels in its own colour, also in a part that begins between two pixels."""
    from PySide6 import QtWidgets
    rng = np.random.default_rng(1)
    picture = rng.integers(0, 256, (480, 640, 3), np.uint8)
    frame = QtWidgets.QWidget()
    frame.resize(931, 731)
    one = a_pane()
    one.setParent(frame)
    one.setGeometry(17, 31, 900, 700)
    one.show()
    frame.show()
    one.set_content(view.pack(picture), 1)
    one.command(["inset", "add", json.dumps({"target": [300, 200, 31, 23], "blocks": [{"text": "x"}, {"zoom": {}}]})])
    one.command(["inset", "add", json.dumps({"target": [30, 20, 9, 13], "blocks": [{"zoom": {"factor": 7}}]})])
    for scale in (1, 3.3):
        one.canvas._set_scale(scale)
        image = grabbed(frame)
        for inset, made, box, _tip in one.insets.laid(one.layer.view(), one.layer.look()):
            zoom = made.facts["zooms"][0]
            (x, y, w, h), k = zoom["area"], zoom["factor"]
            assert k >= 2 and zoom["mean_of"] == 1
            left, top = (17 + box[0] + zoom["box"][0]) * ratio, (31 + box[1] + zoom["box"][1]) * ratio
            wanted = np.repeat(np.repeat(picture[y:y + h, x:x + w], k, 0), k, 1)
            left, top = round(left + 1e-6), round(top + 1e-6)
            near = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                    if np.array_equal(image[top + dy:top + dy + wanted.shape[0], left + dx:left + dx + wanted.shape[1]], wanted)]
            assert near, (ratio, scale, inset["number"])
    frame.close()


def test_the_line_ends_at_its_pixel(app):
    follow_the_pixel(1.0)


def test_the_enlarged_pixels_are_those_of_the_picture(app):
    same_pixels(1.0)


@pytest.mark.parametrize("ratio", (1.5, 2.0))
def test_the_same_on_a_fine_screen(ratio):
    """The scaling of the screen is fixed when Qt starts: a process of its own."""
    pytest.importorskip("PySide6.QtWidgets")
    code = ("import sys; sys.path[:0] = %r\nfrom PySide6 import QtWidgets\napp = QtWidgets.QApplication([])\nimport test_view_insets_2026_12_28 as t\n"
            "t.follow_the_pixel(%r); t.same_pixels(%r); print('good')" % ([os.path.dirname(__file__), os.path.dirname(os.path.dirname(__file__))], ratio, ratio))
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                          env=dict(os.environ, QT_SCALE_FACTOR=str(ratio), QT_QPA_PLATFORM="offscreen"))
    assert done.stdout.strip().endswith("good"), done.stderr[-3000:]


def test_out_of_view_an_arrow_at_the_edge(pane):
    pane.set_content(view.pack(marked_picture()), 1)
    pane.command("inset add 600,400 far")
    pane.canvas._set_scale(6)
    pane.canvas.centerOn(100, 80)
    image = grabbed(pane.canvas.viewport()).astype(int)
    magenta = (image[..., 0] - image[..., 1] > 60) & (image[..., 2] - image[..., 1] > 60)
    ys, xs = np.nonzero(magenta)
    height, width = magenta.shape
    assert xs.max() > width - 14 or ys.max() > height - 14
    pane.hidden = {"insets"}
    image = grabbed(pane.canvas.viewport()).astype(int)
    assert not ((image[..., 0] - image[..., 1] > 60) & (image[..., 2] - image[..., 1] > 60)).any() and not pane.overlays()["insets"]


def test_colours_are_the_same_in_the_inset(pane):
    height = np.random.default_rng(2).random((60, 80)).astype(np.float32)
    pane.set_content(view.pack(height), 1)
    pane.command("inset add 20,10,16,12 place")
    for line in ("lut viridis; range 0,1", "lut turbo", "range 0.2,0.5"):
        pane.command(line)
        made = pane.insets.laid(pane.layer.view(), pane.layer.look())[0][1]
        pixels = made.facts["zooms"][0]["pixels"]
        from fullseye_view_widget import eight_bit
        assert np.array_equal(pixels[..., :3], eight_bit(height, pane.canvas.picture.meta)[10:22, 20:36, :3])


# --------------------------------------------------------------------------- #
# the mouse and the keys
# --------------------------------------------------------------------------- #
def box_of(pane, number):
    return next(box for i, _p, box, _t in pane.insets.laid(pane.layer.view(), pane.layer.look()) if i["number"] == number)


def test_move_size_fold_remove_undo(pane):
    from PySide6 import QtCore
    from PySide6.QtTest import QTest
    Left, No = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier
    pane.set_content(view.pack(marked_picture()), 1)
    pane.command("inset add 100,100,40,30 one")
    port, look = pane.canvas.viewport(), pane.canvas.visible()
    box = box_of(pane, 1)

    def at(x, y):
        return QtCore.QPoint(round(float(x)), round(float(y)))

    def drag(start, by):
        QTest.mousePress(port, Left, No, start)
        for part in (.3, 1):
            QTest.mouseMove(port, start + QtCore.QPoint(round(by[0] * part), round(by[1] * part)))
        QTest.mouseRelease(port, Left, No, start + QtCore.QPoint(*by))
    before = grabbed(port)
    drag(at(box[0] + 30, box[3] - 40), (-60, 25) if box[0] > 100 else (60, 25))
    moved = box_of(pane, 1)
    assert abs(abs(moved[0] - box[0]) - 60) <= 1 and pane.canvas.mark is None and pane.canvas.visible() == look
    assert (moved[2:] - moved[:2] == box[2:] - box[:2]).all() and (grabbed(port) != before).any()
    drag(at(moved[2] - 4, moved[3] - 4), (-70, 0))
    assert box_of(pane, 1)[2] - box_of(pane, 1)[0] < moved[2] - moved[0]
    pane.insets.undo()
    assert (box_of(pane, 1) == moved).all()
    pane.insets.undo()
    assert (box_of(pane, 1) == box).all()
    pane.canvas.setFocus()
    pane.layer.set_focus(1)
    QTest.keyClick(pane.canvas, QtCore.Qt.Key.Key_Space)
    assert pane.insets.all[0]["folded"] and box_of(pane, 1)[3] - box_of(pane, 1)[1] < 40
    QTest.keyClick(pane.canvas, QtCore.Qt.Key.Key_Delete)
    assert not pane.insets.all
    QTest.keyClick(pane.canvas, QtCore.Qt.Key.Key_Z, QtCore.Qt.KeyboardModifier.ControlModifier)
    assert len(pane.insets.all) == 1


def test_the_menu_is_about_the_inset_under_the_mouse(pane):
    from PySide6 import QtCore
    from PySide6.QtTest import QTest
    pane.set_content(view.pack(marked_picture()), 1)
    assert not [a for a in pane.menu_actions() if a is not None and a.objectName().startswith("inset_")]
    pane.command("inset add 100,100,40,30 one")
    box = box_of(pane, 1)
    QTest.mouseClick(pane.canvas.viewport(), QtCore.Qt.MouseButton.RightButton, QtCore.Qt.KeyboardModifier.NoModifier, QtCore.QPoint(int(box[0]) + 20, int(box[3]) - 30))
    actions = {a.objectName(): a for a in pane.menu_actions() if a is not None and a.objectName()}
    assert {"inset_window", "inset_fold", "inset_close", "inset_undo", "inset_arrange"} <= set(actions)
    actions["inset_close"].trigger()
    assert not pane.insets.all


def test_the_title_comes_over_it_and_nothing_moves(pane):
    from PySide6 import QtCore
    from PySide6.QtTest import QTest
    pane.set_content(view.pack(marked_picture()), 1)
    pane.command(["inset", "add", json.dumps({"target": [100, 100, 40, 30], "title": "Title", "blocks": [{"zoom": {}}]})])
    port, box = pane.canvas.viewport(), box_of(pane, 1)
    before = grabbed(port)
    QTest.mouseMove(port, QtCore.QPoint(int(box[0]) + 40, int(box[3]) - 40))
    after = grabbed(port)
    (_x0, _y0, _x1, low), _t, places = pane.layer.insets.bar(pane.insets.all[0], box, pane.layer.view(), pane.layer.look())
    assert (after[int(box[1]):int(low)] != before[int(box[1]):int(low)]).any() and np.array_equal(after[int(low) + 3:], before[int(low) + 3:])
    assert (box_of(pane, 1) == box).all()
    said = []
    pane.inset_wanted.connect(said.append)
    QTest.mouseClick(port, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, QtCore.QPoint(*(round(float(v)) for v in places["window"])))
    assert said == [1]
    pane.canvas.setFocus()
    QTest.keyClick(pane.canvas, QtCore.Qt.Key.Key_Return)
    assert said == [1, 1]
    seen_plain = pane.seen()                                     # a copy has neither title nor buttons
    assert seen_plain.width() == before.shape[1] and np.array_equal(before, _array(seen_plain))


def _array(image):
    from PySide6 import QtGui
    image = image.convertToFormat(QtGui.QImage.Format.Format_RGB888)
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())[:, :3 * image.width()].reshape(image.height(), image.width(), 3).copy()


# --------------------------------------------------------------------------- #
# the large window
# --------------------------------------------------------------------------- #
def test_two_views_of_one_inset(pane, app):
    height = np.random.default_rng(3).random((300, 400)).astype(np.float32)
    pane.set_content(view.pack(height, lut="viridis"), 1)
    pane.command(["inset", "add", json.dumps({"target": [100, 80, 40, 30], "title": "Pore", "blocks": [{"zoom": {}}, {"table": [["area", "12", "px"]]}]})])
    large = a_pane((800, 500))
    try:
        large.set_content(pane.large(1), 2)
        large.look_like(pane, 1)
        app.processEvents()
        factor = pane.insets.laid(pane.layer.view(), pane.layer.look())[0][1].facts["zooms"][0]["factor"]
        x, y, w, h = large.canvas.visible()
        scale, port = large.canvas.pixel_scale(), large.canvas.viewport()       # whole pixels, all of the place, and one step more would not fit
        assert scale >= factor and scale == pytest.approx(round(scale)) and abs(x + w / 2 - 120) < 1.5 and abs(y + h / 2 - 95) < 1.5
        assert 40 * scale <= port.width() and 30 * scale <= port.height() and (40 * (scale + 1) > port.width() - 8 or 30 * (scale + 1) > port.height() - 8)
        large.resize(500, 300)
        app.processEvents()
        app.processEvents()
        assert large.canvas.pixel_scale() < scale and 30 * large.canvas.pixel_scale() <= large.canvas.viewport().height()
        assert large.data()[0] is pane.data()[0] and not large.notes.isHidden() and pane.insets.facts()[0]["own_window"]
        place = pane.view()
        large.canvas.zoom(2)                                     # each view has its own zoom
        assert pane.view() == place
        large.command("lut turbo")                               # colours, texts and targets are common
        assert pane.canvas.picture.meta["colours"]["lut"] == "turbo"
        pane.command('inset change 1 {"title": "Large pore", "blocks": [{"table": [["area", "13", "px"]]}]}')
        assert large.layer.only["title"] == "Large pore" and any("13 px" in s[3] for s in large.notes.paper.made.scene if s[0] == "text")
        pane.command("inset remove 1")
        assert "removed" in large.title_note() and large.canvas.picture is not None and large.layer.only["title"] == "Large pore"
        pane.command("inset undo")
        assert "removed" not in large.title_note()
        pane.insets.close()
        assert "original picture is closed" in large.title_note()
    finally:
        large.release()
        large.close()
    assert not pane.insets.views and len(pane.insets.watchers) == 1


def test_insets_stay_with_their_picture(pane):
    first, second = view.pack(marked_picture()), view.pack(marked_picture()[::-1].copy())
    pane.set_content(first, 1)
    pane.command("inset add 10,10 a")
    pane.set_content(second, 2)
    assert not pane.insets.all
    pane.set_content(first, 1)
    assert len(pane.insets.all) == 1


from _view_desk import desk, empty_clipboard  # noqa: E402,F401


def test_a_window_of_its_own_in_the_viewer(desk):  # noqa: F811
    show, windows = view.show, view.windows
    with pytest.raises(ValueError, match="outside"):
        show(marked_picture(), insets=[{"target": [9999, 1]}])
    assert show(marked_picture(), "plate", insets=[{"target": [200, 130, 24, 16], "title": "Scratch", "blocks": [{"zoom": {}}, {"table": [["length", .42, "mm", "ng"]]}]}])
    answer = windows("do", "main", what="inset list")["answer"]
    assert answer["insets"][0]["blocks"][1] == {"table": [["length", "0.42", "mm", "ng"]]}

    def there():
        return {w["name"]: w for w in windows()["windows"]}
    windows("do", "main", what="inset window 1")
    now = there()
    assert set(now) == {"main", "inset 1"} and now["inset 1"]["shows"] == "Scratch" and now["inset 1"]["shows_inset"] == 1 and now["main"]["insets"] == 1
    assert "front" in str(windows("do", "main", what="inset window 1")) and set(there()) == {"main", "inset 1"}
    image, _facts = desk.look("inset 1")
    assert image.shape[0] > 300
    windows("close", "inset 1")                                  # the small one stays
    assert there()["main"]["insets"] == 1
    windows("do", "main", what="inset window 1")
    windows("close", "main")
    assert set(there()) == {"inset 1"} and there()["inset 1"]["remark"] == "the original picture is closed"
    windows("close", "all")
