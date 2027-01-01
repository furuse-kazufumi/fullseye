"""Small windows over a picture: the line stays at its pixels, the enlarged pixels are those of the picture, and a large window shows the same inset.

What counts is read from the drawn image, not from the numbers of the model. Nothing appears on a screen."""
import json
import math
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


def test_numbers_at_the_same_place_do_not_cover_each_other():
    insets = Insets(SIZE)
    for title in "abc":
        insets.add(target=[200, 200, 40, 30], title=title)
    boxes = [insets.number_box(i, seen(), LOOK) for i in insets.all]
    assert boxes[1][2] <= boxes[0][0] and boxes[2][2] <= boxes[1][0]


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
    assert [i for i in insets.all if i["listed"]]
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
    pixels[..., 3] = 255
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
    ({"title": "a", "blocks": [{"image": "x"}]}, "not a picture"),
    ({"target": [5, 5], "blocks": [{"zoom": {"of": np.zeros((9, 9))}}]}, "same size"), ({"title": "a", "blocks": [{"scene": 3}]}, "a chart"),
    ({"title": "a", "number": True}, "whole number"), ({"title": "a", "spot": [0]}, "two shares")])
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
    for left in app.topLevelWidgets():                           # windows that other test files left open take the mouse away
        left.hide()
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
    for at in (9, 5):                                            # another test may have left the mouse where the inset is now
        QTest.mouseMove(port, QtCore.QPoint(at, at))
    assert pane.layer.over is None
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


# --------------------------------------------------------------------------- #
# files: kept and read again, and what a report takes
# --------------------------------------------------------------------------- #
def filled(pane):
    from fullseye_view_chart_draw import Scene
    height = np.random.default_rng(4).random((120, 160)).astype(np.float32) * 3 + 2
    after = height.copy()
    after[40:60, 50:80] = 9
    drawing = Scene(200, 90, "#ffffff")
    drawing.line([(5, 80), (100, 10), (190, 60)], "#c00000", 2, 1.0, [4, 2])
    drawing.rect(10, 10, 20, 20, "#00aa00", .5)
    drawing.text(100, 80, "curve <a>", "#000000", 11, "center")
    pane.set_content(view.pack(height, lut="viridis"), 1)
    pane.insets.add(target=[50, 40, 30, 20], title="Pore & co", blocks=[{"zoom": {}}, {"zoom": {"of": after, "name": "after"}}, {"table": [["area", .125, "mm²", "ng"], ["n", 3]]}],
                    source="object_table: area")
    pane.insets.add(target={"circle": [100, 60, 8]}, title="Curve", blocks=[{"scene": drawing}, {"text": "two\nlines"}, {"image": after[:9, :12]}])
    pane.insets.put(2, spot=(.25, .75), own=True)
    return height, after


def same(a, b):
    from fullseye_view_insets_files import plain
    return json.loads(json.dumps(plain(a))) == json.loads(json.dumps(plain(b)))


def test_a_file_brings_everything_back_and_only_to_its_picture(pane, tmp_path):
    from fullseye_view_insets_files import fingerprint, listed, read_file
    height, after = filled(pane)
    path = str(tmp_path / "part.insets.json")
    pane.save(path)
    text = open(path, encoding="utf-8").read()
    assert "Pore & co" in text and str(tmp_path).replace("\\", "/") not in text.replace("\\\\", "/")
    back = read_all(listed(read_file(path), height), (160, 120))
    assert same(back, pane.insets) and back.all[1]["own"] and back.all[1]["spot"] == (.25, .75) and back.count == 2
    place = back.all[0]["blocks"][1]["zoom"]["of"]
    assert place["pixels"].shape == (20, 30, 4) and (place["pixels"][..., :3] == 255).all() and place["range"][1] == 9
    with pytest.raises(ValueError, match="another picture"):
        listed(read_file(path), after)
    with pytest.raises(ValueError, match="160 x 120 pixels"):
        listed(read_file(path), height[:-1], anyway=True)
    noted = read_all(listed(read_file(path), after, anyway=True), (160, 120))
    remarks = [f["remark"] for f in noted.facts()]
    assert len(remarks) == 2 and all("made for" in r for r in remarks)
    assert "made for another picture" in " ".join(s[3] for s in noted.draw(View((900, 700), (3, 0, 0, 3, 0, 0), 1.0, (160, 120)), pane.layer.look()) if s[0] == "text")
    assert fingerprint(height) == fingerprint(height.astype(">f4")) == fingerprint(np.asfortranarray(height)) != fingerprint(height.astype(np.float64))
    pane.insets.remove()
    assert pane.open_insets(path) == 2 and len(pane.insets.all) == 2 and pane.insets.undo() and not pane.insets.all


@pytest.mark.parametrize("change, says", [
    (lambda d: d.update(version=2), "version"), (lambda d: d.pop("picture"), "not complete"), (lambda d: d["insets"][0].update(number=2), "number"),
    (lambda d: d["insets"][1]["blocks"][0]["scene"]["shapes"].append(["text", 0, 0, "a", "red;", 9, "left", 0, 0]), "drawing"),
    (lambda d: d["insets"][1]["blocks"][0]["scene"]["shapes"].append(["line", [[0, float("nan")]], "#000000", 1, 1, None]), "drawing"),
    (lambda d: d["insets"][1]["blocks"][2]["image"].update(png="AAAA"), "cannot be read"),
    (lambda d: d["insets"][0]["blocks"][1]["zoom"].update(area=[1, 1, 5, 5]), "not 5 x 5")])
def test_a_wrong_file_is_refused(pane, change, says):
    from fullseye_view_insets_files import document, listed
    height, _after = filled(pane)
    wrong = json.loads(json.dumps(document(pane.insets, height)))
    change(wrong)
    with pytest.raises(ValueError, match=says):
        read_all(listed(wrong, height), (160, 120))


def test_the_svg_is_what_is_seen(pane, tmp_path):
    from xml.etree import ElementTree
    filled(pane)
    pane.resize(1500, 1100)
    grabbed(pane)
    path = str(tmp_path / "part.seen.svg")
    pane.save(path)
    root = ElementTree.parse(path).getroot()
    assert (int(root.get("width")), int(root.get("height"))) == (pane.width(), pane.height())
    texts = [t.text for t in root.iter("{http://www.w3.org/2000/svg}text")]
    assert {"0.125 mm²", "curve <a>", "after"} <= set(texts)
    seen, drawn = _array(pane.seen()).astype(int), np.asarray(_painted(pane.scene())).astype(int)
    assert seen.shape == drawn.shape and (np.abs(seen - drawn).max(2)> 12).mean() < .005        # the edges of lines are rounded once more
    pane.hidden = {"insets"}
    pane.save(path)
    assert "0.125 mm²" not in open(path, encoding="utf-8").read()


def _painted(scene):
    from PySide6 import QtCore, QtGui, QtWidgets

    from fullseye_view_chart_draw import paint
    image = QtGui.QImage(*scene.size, QtGui.QImage.Format.Format_RGB888)
    painter = QtGui.QPainter(image)
    paint(scene, painter, QtGui, QtCore, QtWidgets.QApplication.font())
    painter.end()
    return _array(image)


@pytest.mark.parametrize("ending", ("html", "docx", "pptx"))
def test_a_report_has_all_values_as_text(pane, tmp_path, ending):
    import zipfile
    from xml.etree import ElementTree
    filled(pane)
    pane.insets.add(title="Many", blocks=[{"table": [["row %d" % i, i, "mm", "ok"] for i in range(60)]}, {"text": "word " * 900}])
    path = str(tmp_path / ("report." + ending))
    pane.save(path)
    if ending == "html":
        text = open(path, encoding="utf-8").read()
        assert "http" not in text.replace("http://www.w3.org/2000/svg", "") and text.count("<img") == 4
    else:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            assert len(names) == len(set(names))
            text = " ".join(z.read(n).decode("utf-8") for n in names if n.endswith((".xml", ".rels")))
            for name in names:
                if name.endswith((".xml", ".rels")):
                    ElementTree.fromstring(z.read(name))
            targets = {t for n in names if n.endswith(".rels") for t in __import__("re").findall('Target="[^"]*media/([^"]+)"', z.read(n).decode())}
            assert targets == {n.split("/")[-1] for n in names if "/media/" in n} and len(targets) == 5
        assert text.count("<w:tr>" if ending == "docx" else "<a:tr ") == 62
        if ending == "pptx":                                     # nothing beyond the edge of a slide
            boxes = __import__("re").findall('<a:off x="([0-9]+)" y="([0-9]+)"/><a:ext cx="([0-9]+)" cy="([0-9]+)"/>', text)
            assert len(boxes) > 12 and all(int(x) + int(w) <= 12192000 and int(y) + int(h) <= 6858000 for x, y, w, h in boxes)
    assert all(t in text for t in ("Pore &amp; co", "0.125 mm²", "\u2717", "row 59", "after", "object_table: area")) and str(tmp_path) not in text


# --------------------------------------------------------------------------- #
# findings of an independent review, 2026-12-28
# --------------------------------------------------------------------------- #
@pytest.fixture
def large_of(pane, app):
    """``large_of(picture, **inset)``: a picture with one inset and the large window of it."""
    opened = []

    def run(picture, **words):
        pane.set_content(view.pack(picture), 1)
        number = pane.insets.add(**words)
        one = a_pane((900, 600))
        opened.append(one)
        one.set_content(pane.large(number), 2)
        one.look_like(pane, number)
        app.processEvents()
        app.processEvents()
        return one
    yield run
    for one in opened:
        one.release()
        one.close()


def flat(colour, size=(480, 640)):
    return np.full((*size, len(colour)), colour, np.uint8)


def share(image, colour):
    return (np.abs(image[..., :3].astype(int) - colour[:3]).max(2) <= 1).mean()


def words_of(scene):
    return " ".join(s[3] for s in scene if s[0] == "text")


A, B = (180, 20, 30), (10, 210, 50)


def test_the_large_window_of_another_picture_shows_that_picture(large_of, app):
    one = large_of(flat(A), target=[100, 80, 40, 30], title="r", blocks=[{"zoom": {"of": flat(B), "name": "after step 2"}}])
    painted = []
    one.painted.connect(painted.append)
    image = grabbed(one)
    assert share(image, B) > .4 and share(image, A) == 0 and "after step 2" in words_of(one.notes.paper.made.scene)
    one.notes.paper.update()
    app.processEvents()
    assert painted and share(np.asarray(_painted(one.scene())), B) > .4                 # the window knows that it is drawn, and an SVG shows the same
    one.set_content(view.pack(flat(A)), 3)                       # the window is used for a picture again
    assert not one.canvas.isHidden() and one.notes.isHidden() and share(grabbed(one), A) > .3


def test_the_large_window_shows_both_when_the_inset_has_both(large_of, pane):
    after = (np.random.default_rng(8).random((480, 640)) * 7).astype(np.float32)
    one = large_of(flat(A), target=[100, 80, 40, 30], title="r", blocks=[{"zoom": {}}, {"zoom": {"of": flat(B), "name": "green"}}, {"zoom": {"of": after, "name": "size of change"}}])
    image, text = grabbed(one), words_of(one.notes.paper.made.scene)
    assert share(image, A) > .2 and share(image, B) > .02 and "green" in text and "size of change" in text and "black = " in text
    width, scale = one.canvas.viewport().width(), one.canvas.pixel_scale()
    assert scale == int(scale) and 40 * scale <= width < 40 * (scale + 2)               # the place fits beside the column
    pane.insets.change(1, blocks=[{"zoom": {"of": flat(B), "name": "green"}}])
    assert one.canvas.isHidden() and share(grabbed(one), A) == 0


@pytest.mark.parametrize("blocks", ([{"zoom": {}}], [{"zoom": {}}, {"table": [["length", .4, "mm"]]}]))
def test_the_large_window_follows_the_source(large_of, pane, blocks):
    one = large_of(flat(A), target=[100, 80, 40, 30], title="r", blocks=blocks, source="operator A: length")
    assert "operator A" in words_of(one.notes.paper.made.scene) and not one.notes.isHidden()
    pane.insets.change(1, source="operator B: corrected length")
    assert "operator B" in words_of(one.notes.paper.made.scene) and "operator A" not in words_of(one.notes.paper.made.scene)
    pane.insets.undo()
    assert "operator A" in words_of(one.notes.paper.made.scene)


@pytest.mark.parametrize("wrong", ("\x0b", "\x00\x1f\ufffe\ud800"))
def test_no_letter_breaks_a_file(pane, tmp_path, wrong):
    import zipfile
    from xml.etree import ElementTree

    from fullseye_view_chart_draw import Scene
    drawing, bad = Scene(90, 40), "a%sb" % wrong
    drawing.text(5, 20, bad, "#ffffff", 11)
    pane.set_content(view.pack(flat(A)), 1)
    pane.insets.add(target=[5, 5, 9, 9], title=bad, source=bad, blocks=[{"text": bad}, {"table": [[bad, bad, bad, "ok"]]}, {"scene": drawing}, {"zoom": {"of": flat(B), "name": bad}}])
    pane.save(str(tmp_path / "a.svg"))
    ElementTree.parse(str(tmp_path / "a.svg"))
    for ending in ("docx", "pptx"):
        pane.save(str(tmp_path / ("a." + ending)))
        with zipfile.ZipFile(tmp_path / ("a." + ending)) as z:
            for name in z.namelist():
                if name.endswith(".xml"):
                    ElementTree.fromstring(z.read(name))
    pane.save(str(tmp_path / "a.html"))
    assert not any(c in open(tmp_path / "a.html", encoding="utf-8").read() for c in wrong)
    import formula_report
    ElementTree.fromstring("<a b='%s'>%s</a>" % (formula_report._esc(bad), formula_report._esc(bad)))


@pytest.mark.parametrize("text", ("\n".join("line %d of the note" % i for i in range(80)), "とても長い注の文です。" * 400))
def test_a_long_note_goes_on_with_the_next_slide(pane, tmp_path, text):
    import re
    import zipfile

    from fullseye_view_chart_draw import pillow_width
    pane.set_content(view.pack(flat(A)), 1)
    pane.insets.add(target=[5, 5, 9, 9], title="long", source="s" * 600, blocks=[{"zoom": {}}, {"text": text}, {"table": [["name " * 60, 1, "mm", "ok"]]}])
    pane.save(str(tmp_path / "a.pptx"))
    found = ""
    with zipfile.ZipFile(tmp_path / "a.pptx") as z:
        slides = sorted((n for n in z.namelist() if re.match("ppt/slides/slide", n)), key=lambda n: int(re.findall("[0-9]+", n)[0]))
        for page in (z.read(n).decode("utf-8") for n in slides):
            for shape in re.findall("<p:sp>.*?</p:sp>", page):
                (y, w, h), size = map(int, re.search('<a:off x="[0-9]+" y="([0-9]+)"/><a:ext cx="([0-9]+)" cy="([0-9]+)"/>', shape).groups()), int(re.search('sz="([0-9]+)"', shape).group(1))
                parts = re.findall("<a:p>(.*?)</a:p>", shape)
                parts = ["".join(re.findall("<a:t>(.*?)</a:t>", p)) for p in parts]
                lines = sum(len(wrap(p, w / 12700 - 8, size / 100, pillow_width("en"))) for p in parts)
                assert y + h <= 6858000 and lines * size / 100 * 1.2 <= h / 12700 + 1, (lines, size, h)
                if 'type="title"' not in shape and 'name="Title"' not in shape:            # it stands on every slide
                    found += "\n".join(parts) + "\n"
    assert len(slides) > 3 and text.replace("\n", "") in found.replace("\n", "")


@pytest.mark.parametrize("colour", ((255, 0, 0, 128), (20, 90, 200, 0)))
def test_transparent_pixels_have_the_same_ground(pane, colour):
    pane.set_content(view.pack(flat(colour)), 1)
    pane.insets.add(target=[300, 200, 30, 30], title="t", blocks=[{"zoom": {}}])
    pane.canvas._set_scale(1)
    image, made = grabbed(pane.canvas.viewport()), pane.insets.laid(pane.layer.view(), pane.layer.look())[0]
    x, y, w, h = made[1].facts["zooms"][0]["box"]
    x, y = round(x + made[2][0]), round(y + made[2][1])
    inside = {tuple(c) for c in image[y:y + int(h), x:x + int(w)].reshape(-1, 3).tolist()}
    corner = pane.canvas.mapFromScene(310, 260)                  # of the picture itself, outside the frame and the inset
    beside = {tuple(c) for c in image[corner.y():corner.y() + 40, corner.x():corner.x() + 40].reshape(-1, 3).tolist()}
    assert len(inside) == len(beside) == 2
    assert max(abs(np.array(sorted(inside)) - np.array(sorted(beside))).ravel()) <= 1


def test_all_ways_out_show_the_same(large_of, pane, tmp_path):
    """Side by side: the small window, the large one and every file have the same pixels of the place and the same words."""
    import base64
    import io
    import re
    import zipfile

    from PIL import Image
    after = np.random.default_rng(9).integers(0, 256, (480, 640, 3), np.uint8)
    one = large_of(flat(A), target=[100, 80, 12, 9], title="Pore", source="object_table: area",
                   blocks=[{"zoom": {"of": after, "name": "after"}}, {"table": [["area", .125, "mm²", "ng"]]}, {"text": "see note 7"}])
    place = after[80:89, 100:112]
    words = ("after", "area", "0.125 mm²", "see note 7", "object_table: area")

    def holds(image):
        """Is the place in the picture, each pixel a square of whole pixels?"""
        h, w = image.shape[:2]
        for k in range(1, min(h // 9, w // 12) + 1):
            if (h, w) == (9 * k, 12 * k):
                return np.array_equal(image, np.repeat(np.repeat(place, k, 0), k, 1))
        return False
    for scene in (pane.insets.panel(pane.insets.all[0], pane.layer.view(), pane.layer.look()).scene, one.notes.paper.made.scene):
        assert all(w in words_of(scene) for w in words) and any(holds(s[5][..., :3]) for s in scene if s[0] == "image")
    for ending in ("svg", "html", "docx", "pptx"):
        path = tmp_path / ("a." + ending)
        pane.save(str(path))
        if ending in ("svg", "html"):
            text = path.read_text(encoding="utf-8")
            images = [base64.b64decode(d) for d in re.findall("base64,([A-Za-z0-9+/=]+)", text)]
        else:
            with zipfile.ZipFile(path) as z:
                text = " ".join(z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".xml"))
                images = [z.read(n) for n in z.namelist() if n.endswith(".png")]
        assert all(w in text for w in words), ending
        assert [d for d in images if holds(np.asarray(Image.open(io.BytesIO(d)).convert("RGB")))], ending


# --------------------------------------------------------------------------- #
# charts of measured values (fullseye.plot) in a small window
# --------------------------------------------------------------------------- #
KIND_WORDS = {"individuals": {}, "xbar_r": {}, "ewma": {}, "cusum": {"target": 10}, "capability": {"lsl": 9.9, "usl": 10.1}, "box": {}, "errorbar": {}, "pareto": {}}


def a_plot(kind):
    import fullseye_plot as fp
    rng = np.random.default_rng(3)
    v = 10 + .02 * rng.standard_normal(40)
    v[17] += .12
    v[31] -= .1
    if kind == "xbar_r":
        v = v.reshape(8, 5)
        v[5] += .08
    if kind in fp.GROUPED:
        return fp.plot({"d": v, "line": np.repeat(["line A", "line B", "line C", "line D"], 10)}, kind, value="d", by="line", unit="mm", title="Bores")
    return fp.plot(v, kind, quantity="diameter", unit="mm", title="Bores", **KIND_WORDS[kind])


def letters(scene):
    """``(text, box)`` of all texts of a drawing."""
    from fullseye_view_chart_draw import pillow_width
    measure = pillow_width("en")
    for kind, *s in scene:
        if kind == "text":
            x, y, text, _ink, size, align, bold, turn = s
            w, h = measure(text, size, bold), .7 * size
            part = {"left": 0, "center": .5, "right": 1}[align]
            yield text, (x - h / 2, y - w * (1 - part), x + h / 2, y + w * part) if turn else (x - w * part, y - h / 2, x + w * (1 - part), y + h / 2)


@pytest.mark.parametrize("kind", KIND_WORDS)
def test_a_measured_chart_is_the_same_everywhere(large_of, pane, tmp_path, kind):
    import base64
    import io
    import re
    import zipfile

    from PIL import Image

    from fullseye_view_chart_draw import to_pillow
    from fullseye_view_insets_plot import Measured
    plot = a_plot(kind)
    one = large_of(flat(A), title="Bores", blocks=[{"scene": {"plot": plot, "select": "marked"}}])
    chart = pane.insets.charts()[0]
    small = pane.insets.panel(pane.insets.all[0], pane.layer.view(), pane.layer.look()).scene
    marked = [str(o["number"]) for o in plot.outside]
    limits = [t for t, _b in letters(chart.scene()) if re.match(r"(UCL|LCL|LSL|USL|\+h|−h) ", t)]
    assert chart.rows.size == len(set(chart.view.marked_rows().tolist())) and (kind in ("ewma", "cusum", "pareto", "errorbar") or marked) and (limits or kind in ("box", "errorbar", "pareto"))

    def signs(scene):                                            # the marks of what is outside: diamonds in the drawing and in the lines below it
        return sum(s[0] == "area" and s[2] == "#FF7A33" for s in scene)
    pane.save(str(tmp_path / "a.svg"))
    svg = (tmp_path / "a.svg").read_text(encoding="utf-8")
    for scene in (small, one.notes.paper.made.scene):
        assert all(w in words_of(scene) for w in limits) and signs(scene) == signs(chart.scene())
    assert [w for w in limits if w not in svg] == []
    want = to_pillow(chart.scene(), 2.0)
    for ending in ("html", "docx", "pptx"):
        path = tmp_path / ("a." + ending)
        pane.save(str(path))
        if ending == "html":
            found = [base64.b64decode(d) for d in re.findall("base64,([A-Za-z0-9+/=]+)", path.read_text(encoding="utf-8"))]
        else:
            with zipfile.ZipFile(path) as z:
                found = [z.read(n) for n in z.namelist() if n.endswith(".png")]
        assert [d for d in found if np.array_equal(np.asarray(Image.open(io.BytesIO(d)).convert("RGB")), np.asarray(want.convert("RGB")))], ending
    for width in (260, 300, 380, 520):                           # in every width: a chart, and no letters over others or outside
        size, share = chart.fitted(width, 400)
        boxes = list(letters(chart.scene(size)))
        assert share == 1 and chart._made(size, 11.0)[1]["panels"]
        assert len(boxes) > 2, width
        for i, (_text, a) in enumerate(boxes):
            assert -1 <= a[0] and -1 <= a[1] and a[2] <= size[0] + 1 and a[3] <= size[1] + 1, boxes[i]
            assert not any(min(a[2], b[2]) - max(a[0], b[0]) > 1 and min(a[3], b[3]) - max(a[1], b[1]) > 1 for _t, b in boxes[:i]), (width, boxes[i])
    import json

    from fullseye_view_insets_files import as_scene, plain
    again = as_scene(json.loads(json.dumps(plain(pane.insets)))[0]["blocks"][0]["scene"])
    assert isinstance(again, Measured) and list(again.scene())[:3] and words_of(again.scene()) == words_of(chart.scene())


def bores():
    """A plate with six holes, the fifth too large: picture, label image with gaps in its numbers, diameters."""
    y, x = np.mgrid[:480, :640]
    labels = np.zeros((480, 640), np.int32)
    for i in range(24):
        labels[np.hypot(x - 40 - 50 * (i % 12), y - 60 - 60 * (i // 12)) < (14 if i == 16 else 10)] = 3 * i + 2
    counts = np.bincount(labels.ravel())[2::3].astype(float)
    return np.where(labels > 0, 20, 170).astype(np.uint8), labels, 2 * np.sqrt(counts / np.pi) + .01 * np.arange(24) % .03


def press(widget, x, y, keys=None):
    import _demo_chart as demo
    from PySide6 import QtCore
    for kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
        demo.mouse(widget, kind, x, y)


def test_a_point_of_the_chart_and_its_region_belong_together(large_of, pane):
    picture, labels, d = bores()
    one = large_of(picture, title="Bore diameter", blocks=[{"scene": {"plot": d, "kind": "individuals", "unit": "px", "regions": labels}}])
    chart, view, look = pane.insets.charts()[0], pane.layer.view(), pane.layer.look()
    (_inset, made, box, _tip), = pane.insets.laid(view, look)
    fact, before = made.facts["charts"][0], grabbed(pane.canvas.viewport())

    def place(row):
        at = chart.spot(row, *fact["how"])
        return box[0] + fact["box"][0] + at[0] * fact["scale"], box[1] + fact["box"][1] + at[1] * fact["scale"]
    press(pane.canvas.viewport(), *place(16))                    # the point in the small window
    assert chart.rows.tolist() == [16] and chart.view.selection()["pictures"] == [50]                 # the number in the label image
    frame = pane.insets._region_box(chart, 16, view)
    change = np.abs(grabbed(pane.canvas.viewport()).astype(int) - before).sum(2) > 60
    x0, y0, x1, y1 = frame.round().astype(int)
    assert change[y0 - 1:y0 + 2, x0:x1].any(0).all()             # a frame around the hole
    (tip, end), = pane.insets._links(_inset, made, box, view)    # a line from the hole to the point, seen all the way
    assert frame[0] <= tip[0] <= frame[2] and frame[1] <= tip[1] <= frame[3] and math.hypot(*(end - place(16))) < 12
    on = np.array([tip + (end - tip) * t for t in np.linspace(.03, .97, 25)]).round().astype(int)
    assert np.mean([change[y - 1:y + 2, x - 1:x + 2].any() for x, y in on]) > .95
    assert chart in one.insets.charts() and share(grabbed(one.notes.paper), (0, 0, 0)) < 1
    marks = sum(s[0] == "dot" and s[4] is None for s in one.notes.paper.made.scene)
    assert marks                                                 # the large window has the ring, too
    spot = pane.canvas.mapFromScene(40 + 50 * 3, 60)             # the other way: a hole in the picture
    press(pane.canvas.viewport(), spot.x(), spot.y())
    assert chart.rows.tolist() == [3]
    large = one.notes.paper.made.facts["charts"][0]              # and from the large window
    at = chart.spot(7, *large["how"])
    press(one.notes.paper, large["box"][0] + at[0] * large["scale"], large["box"][1] + at[1] * large["scale"])
    assert chart.rows.tolist() == [7] and not pane.insets.undo.__self__.past[1:]


def test_select_by_words(pane):
    picture, labels, d = bores()
    pane.set_content(view.pack(picture), 1)
    pane.insets.add(title="d", blocks=[{"scene": {"plot": d, "kind": "individuals", "regions": labels}}])
    pane.insets.add(title="no chart", blocks=[{"text": "x"}])
    answer = pane.command("inset select 1 17")
    assert answer["selected"]["rows"] == [16] and "selected no. 17" in answer["done"] and "regions=" not in answer["done"]
    listed = pane.command("inset list")["insets"][0]["blocks"][0]["scene"]
    assert listed["selected"]["numbers"] == [17] and "UCL" in listed["plot"]
    pane.command("inset select 1 none")
    assert not pane.insets.charts()[0].rows.size
    for words, text in (("inset select 2 1", "no chart"), ("inset select 1 99", "from 1 to 24")):
        with pytest.raises(ValueError, match=text):
            pane.command(words)
    pane.insets.add(title="d", blocks=[{"scene": {"plot": d, "kind": "individuals"}}])
    assert "regions=" in pane.command("inset select 3 17")["done"]                          # said, not silently without a mark
    for block, text in (({"plot": d, "kind": "individuals", "select": [24]}, "from 0 to 23"), ({"plot": {"meta": {}}}, "cannot be read"), ({"plot": d, "kind": "gantt"}, "gantt")):
        with pytest.raises(ValueError, match=text):
            pane.insets.add(blocks=[{"scene": block}])


def test_a_chart_comes_back_from_a_file(pane, tmp_path):
    picture, labels, d = bores()
    pane.set_content(view.pack(picture), 1)
    pane.insets.add(title="d", blocks=[{"scene": {"plot": d, "kind": "individuals", "regions": labels, "select": [16]}}])
    pane.save(str(tmp_path / "a.insets.json"))
    pane.insets.remove()
    pane.open_insets(str(tmp_path / "a.insets.json"))
    chart = pane.insets.charts()[0]
    assert chart.rows.tolist() == [16] and np.array_equal(chart.plot.values, d) and np.array_equal(chart.regions[0] > 0, labels > 0)
    assert chart.view.selection()["pictures"] == [50]


def test_a_chart_goes_through_show(desk):  # noqa: F811
    import fullseye
    picture, labels, d = bores()
    plot = fullseye.plot(d, "individuals", image=picture, regions=labels)                    # as it was made for a window of its own
    assert view.show(picture, window="plate", insets=[{"title": "d", "blocks": [{"scene": plot}]}])
    before = desk.look("plate")[0].astype(int)
    assert "selected no. 17" in str(view.windows("do", "plate", what="inset select 1 marked"))
    assert (np.abs(desk.look("plate")[0].astype(int) - before).sum(2) > 60).any()


@pytest.mark.parametrize("below", (True, False))
def test_a_small_window_does_not_hide_an_edge(pane, app, below):
    """A part in one half of the picture, an even ground in the other: there is room, so the edge of the part stays free, also when that is farther away."""
    picture = np.full((480, 640), 38, np.uint8)
    part = slice(30, 270) if below else slice(210, 450)
    picture[part, 30:610] = 170
    picture = np.clip(picture + np.random.default_rng(1).normal(0, 2, picture.shape), 0, 255).astype(np.uint8)
    pane.set_content(view.pack(picture), 1)
    pane.insets.add(target=[300, 220 if below else 240, 20, 20], title="a", blocks=[{"table": [["a long name of a value", 1, "mm"]] * 14}])
    settled(app)
    (_inset, _made, box, _tip), = pane.insets.laid(pane.layer.view(), pane.layer.look())
    top, low = (pane.canvas.mapToScene(20, round(y)).y() for y in (box[1], box[3]))
    edges = [y for y in (270, 30) if top + 3 < y < low - 3] if below else [y for y in (210, 450) if top + 3 < y < low - 3]
    assert not edges and low - top > 100


def test_axis_names_are_not_cut_in_a_small_window():
    from fullseye_view_insets_plot import Measured
    for kind, short in (("individuals", "MR"), ("xbar_r", "R")):
        chart = Measured(a_plot(kind))
        for width in (260, 380):
            size, _share = chart.fitted(width, 400)
            names = [s[3] for s in chart.scene(size) if s[0] == "text" and s[8]]
            assert len(names) == 2 and not any(n.endswith("…") for n in names), (kind, width, names)
            assert width > 260 or any(n.startswith(short) or n == "range" for n in names), names
        turned = [s[3] for s in chart.scene((900, 640)) if s[0] == "text" and s[8]]
        assert len(turned) == 2 and not any(n.startswith(short + " ") for n in turned), turned      # with room the whole name


@pytest.mark.parametrize("spot, target", (((.95, .02), [40, 420, 8, 8]), ((.02, .02), [600, 440, 8, 8])))
def test_the_number_of_a_small_window_stands_beside_the_lines(pane, spot, target):
    """The line of the first goes under the left upper corner of the second: there its number would be read as that of the line."""
    pane.set_content(view.pack(flat(A)), 1)
    pane.insets.add(target=target, title="one", blocks=[{"text": "some words"}])
    pane.insets.add(target=[300, 460, 8, 8], title="two", blocks=[{"text": "some words"}])
    view_, look = pane.layer.view(), pane.layer.look()
    pane.insets.laid(view_, look)
    pane.insets.put(1, spot=spot, own=True)
    (_i, _p, box, tip), (_j, second, _box, _tip) = pane.insets.laid(view_, look)
    begin = on_edge(box, tip)
    pane.insets.put(2, spot=pane.insets.spot(view_, second.scene.size, (begin + tip) / 2 + 3), own=True)
    label = next(s for s in pane.insets.panels(view_, look) if s[0] == "text" and s[3] == "2" and s[7])
    where = np.clip(((label[1] - begin[0]) * (tip - begin)[0] + (label[2] - begin[1]) * (tip - begin)[1]) / ((tip - begin) ** 2).sum(), 0, 1)
    assert math.hypot(*(begin + where * (tip - begin) - label[1:3])) > 9


# --------------------------------------------------------------------------- #
# a small window that fills the window of its picture
# --------------------------------------------------------------------------- #
def key(widget, name, keys=None):
    from PySide6 import QtCore, QtGui, QtWidgets
    for kind in (QtCore.QEvent.Type.KeyPress, QtCore.QEvent.Type.KeyRelease):
        QtWidgets.QApplication.sendEvent(widget, QtGui.QKeyEvent(kind, getattr(QtCore.Qt.Key, name), keys or QtCore.Qt.KeyboardModifier.NoModifier))


def settled(app):
    for _ in range(4):
        app.processEvents()


def test_fill_by_the_button_and_back(pane, app):
    picture = np.random.default_rng(4).integers(0, 256, (480, 640, 3), np.uint8)
    pane.set_content(view.pack(picture), 1)
    number = pane.insets.add(target=[300, 200, 30, 20], title="Scratch & dent", blocks=[{"zoom": {}}, {"table": [["length", .42, "mm", "ng"]]}])
    pane.canvas._set_scale(2)
    pane.canvas.centerOn(320, 210)
    settled(app)
    before, area, layer = grabbed(pane), pane.view(), pane.layer
    (inset, _made, box, _tip), = pane.insets.laid(layer.view(), layer.look())
    layer.set_focus(number)
    _place, _texts, buttons = pane.insets.bar(inset, box, layer.view(), layer.look())
    press(pane.canvas.viewport(), *buttons["full"])
    settled(app)
    assert pane.within == number and pane.detail is None and not pane.tabs.isHidden() and pane.tabs.tabText(1) == "Scratch && dent"
    assert pane.describe()["filled_by_inset"] == number and pane.insets.all[0]["number"] == number and not pane.insets.views
    scale = pane.canvas.pixel_scale()
    assert scale == int(scale) > 4 and 30 * scale <= pane.canvas.viewport().width() and "length" in words_of(pane.notes.paper.made.scene)
    seen = pane._seen_array()                                    # a copy has no tabs, and its drawing the same place of every pixel
    assert seen.shape[0] == pane.height() - pane.tabs.height()
    assert (np.abs(np.asarray(_painted(pane.scene()))[..., :3].astype(int) - seen).max(2) <= 60).mean() > .97
    key(pane.canvas, "Key_Escape")
    settled(app)
    assert pane.within is None and pane.tabs.isHidden() and pane.notes.isHidden() and pane.view() == area
    layer.hover(None, None)
    layer.set_focus(None)
    pane.canvas.viewport().update()
    layer.set_focus(number)
    assert np.array_equal(grabbed(pane)[-40:], before[-40:])     # the picture and the small window are where they were


def test_fill_with_another_picture_and_back_by_the_tab(pane, app):
    pane.set_content(view.pack(flat(A)), 1)
    number = pane.insets.add(target=[100, 80, 40, 30], blocks=[{"zoom": {"of": flat(B), "name": "after"}}])
    assert "fills the window" in pane.command("inset full %d" % number)
    settled(app)
    assert pane.canvas.isHidden() and share(grabbed(pane), B) > .3 and share(grabbed(pane), A) == 0
    key(pane.tabs, "Key_Escape")                                 # the picture is hidden, the keys go on
    settled(app)
    assert pane.within is None and not pane.canvas.isHidden() and share(grabbed(pane), A) > .3 and pane.view()["mode"] == "fit"
    pane.layer.set_focus(number)
    from PySide6 import QtCore
    key(pane.canvas, "Key_Return", QtCore.Qt.KeyboardModifier.ControlModifier)
    assert pane.within == number
    middle = pane.tabs.tabRect(0).center()
    press(pane.tabs, middle.x(), middle.y())
    settled(app)
    assert pane.within is None and pane.tabs.isHidden()
    pane.command("inset full %d" % number)
    pane.insets.remove(number)                                   # it is removed: the picture
    settled(app)
    assert pane.within is None and share(grabbed(pane), A) > .3
    pane.insets.undo()
    assert pane.within is None
    for words, text in (("inset full 9", "no inset 9"), ("inset full", "which inset")):
        with pytest.raises(ValueError, match=text):
            pane.command(words)


def test_fill_with_a_chart(pane, large_of, app):
    picture, labels, d = bores()
    one = large_of(picture, title="Bore diameter", blocks=[{"scene": {"plot": d, "kind": "individuals", "regions": labels, "select": [16]}}])
    pane.fill(1)
    settled(app)
    for shown in (pane, one):                                    # it takes the window, and its letters are not blown up
        (x, y, w, h), scale = shown.notes.paper.made.facts["charts"][0]["box"], shown.notes.paper.made.facts["charts"][0]["scale"]
        assert shown.canvas.isHidden() and w > .9 * shown.width() and .5 * shown.height() < h < shown.height() and scale == 1
    from PySide6 import QtWidgets
    assert QtWidgets.QApplication.focusWidget() in (None, pane.tabs)
    fact = pane.notes.paper.made.facts["charts"][0]
    at = pane.insets.charts()[0].spot(3, *fact["how"])
    press(pane.notes.paper, fact["box"][0] + at[0], fact["box"][1] + at[1])
    key(pane.tabs, "Key_Escape")
    settled(app)
    assert pane.insets.charts()[0].rows.tolist() == [3] and share(grabbed(pane), (170, 170, 170)) > .3


def test_fill_and_other_pictures(pane, app):
    """The next picture is shown as a picture; the same one again, as a camera or a script sends it, stays covered."""
    first = view.pack(flat(A))
    pane.set_content(first, 1)
    number = pane.insets.add(target=[100, 80, 40, 30], title="r", blocks=[{"zoom": {}}])
    pane.fill(number)
    settled(app)
    insets, scale = pane.insets, pane.canvas.pixel_scale()
    again = view.pack(flat(A))
    pane.set_content(again, 2)
    again["insets"] = insets                                     # as the window does it
    pane.use_insets(again)
    settled(app)
    assert pane.within == number and pane.canvas.pixel_scale() == scale
    pane.set_content(view.pack(flat(B)), 3)
    settled(app)
    assert pane.within is None and pane.tabs.isHidden() and pane.view()["mode"] == "fit" and share(grabbed(pane), B) > .5
    pane.canvas._set_scale(3)
    pane.set_content(view.pack(flat(A)), 4)
    settled(app)
    assert pane.canvas.pixel_scale() == pytest.approx(3, rel=2.3e-10)                        # and what the person does then stays


def test_fill_through_windows(desk):  # noqa: F811
    view.show(flat(A), window="plate", insets=[{"target": [100, 80, 40, 30], "title": "after", "blocks": [{"zoom": {"of": flat(B)}}]}])
    view.windows("do", "plate", what="inset full 1")
    assert share(desk.look("plate")[0], B) > .3
    view.windows("do", "plate", what="inset back")
    assert share(desk.look("plate")[0], A) > .3


# --------------------------------------------------------------------------- #
# findings of the review of charts and small windows together
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("wrong", ("false", 0, None, "true", 1))
def test_anyway_is_true_or_false(pane, tmp_path, wrong):
    picture, labels, d = bores()
    pane.set_content(view.pack(picture), 1)
    pane.insets.add(title="d", blocks=[{"scene": {"plot": d, "kind": "individuals", "regions": labels}}])
    path = str(tmp_path / "a.insets.json")
    pane.save(path)
    with pytest.raises(ValueError, match="anyway is true or false"):
        view._inset_words({"file": path, "anyway": wrong}, np.roll(picture, 9, 0))
    with pytest.raises(ValueError, match="another picture"):
        view._inset_words({"file": path, "anyway": False}, np.roll(picture, 9, 0))
    assert b"foreign" in view._inset_words({"file": path, "anyway": True}, np.roll(picture, 9, 0)).tobytes()


def shown_rows(window):
    facts = view.windows("do", window, what="inset list")["answer"]["insets"]
    return [b["scene"].get("selected", {}).get("rows", []) for f in facts for b in f["blocks"] if "scene" in b]


def test_the_same_picture_with_the_same_insets_again(desk):  # noqa: F811
    picture, labels, d = bores()
    insets = [{"title": "First", "blocks": [{"scene": {"plot": d, "kind": "individuals", "regions": labels}}]}, {"title": "note", "blocks": [{"text": "one"}]}]
    view.show(picture, window="plate", insets=insets)
    view.windows("do", "plate", what="inset select 1 5")
    view.windows("do", "plate", what="inset window 1")
    view.windows("do", "plate", what='inset add {"title": "mine", "blocks": [{"text": "added"}]}')
    view.windows("do", "plate", what="inset full 1")
    count, large, full = len(view.windows()["windows"]), desk.look("inset 1")[0], desk.look("plate")[0]
    view.show(picture, window="plate", insets=insets)
    assert (desk.look("plate")[0] == full).all()                 # the chart fills the window still
    assert shown_rows("plate") == [[4]]
    assert [f["title"] for f in view.windows("do", "plate", what="inset list")["answer"]["insets"]] == ["First", "note", "mine"]
    insets[0] = {"title": "Second", "blocks": [{"scene": {"plot": d + 100, "kind": "individuals", "regions": labels}}]}        # the same place, other values
    view.show(picture, window="plate", insets=insets)
    assert shown_rows("plate") == [[]] and [f["title"] for f in view.windows("do", "plate", what="inset list")["answer"]["insets"]] == ["Second", "note", "mine"]
    assert (desk.look("inset 1")[0] != large).any()              # the large window has the new values
    view.windows("do", "plate", what="inset window 1")
    assert len(view.windows()["windows"]) == count               # and it is still the only one
    view.windows("close", "all")


def test_insets_that_come_again():
    def given(*words):
        return read_all([dict(w) for w in words], (640, 480))
    one, two, other = {"title": "a", "blocks": [{"text": "x"}]}, {"title": "b", "blocks": [{"text": "y"}]}, {"title": "b", "blocks": [{"text": "z"}]}
    old, told = given(one, two), []
    old.watchers.append(lambda: told.append(1))
    old.change(1, title="by hand")
    kept = list(old.all)
    told.clear()
    old.renew(given(one, two))
    assert all(a is b for a, b in zip(old.all, kept)) and not told
    old.renew(given(one, other))
    assert old.all[0] is kept[0] and old.all[1]["blocks"] == [{"text": "z"}] and told
    assert old.undo() and old.all[1]["blocks"] == [{"text": "y"}]
    old.renew(given(one))                                        # one is not wanted any more
    assert [i["number"] for i in old.all] == [1]
    old.renew(given())
    assert len(old.all) == 1


@pytest.mark.parametrize("kind", ("individuals", "capability", "box", "xbar_r"))
def test_a_limit_is_written_on_the_right_side_of_its_values(pane, tmp_path, kind):
    """A value just above the limit: whatever the size, the number of the limit is below it."""
    import re
    import zipfile

    import fullseye_plot as fp
    from fullseye_view_insets_plot import Measured
    v = np.r_[-20.0, np.tile([6.9, 7.1, 7.0, 6.8, 7.2], 4), 7.974]                                 # the first makes the axis long: few digits there
    if kind == "individuals":
        plot = fp.plot(v, kind, target=7.0, sigma=.3213)         # 7.9639
        limit, high = plot.facts["UCL"], 7.974
    elif kind == "xbar_r":
        groups = np.tile([6.94, 7.14, 7.04, 6.84, 7.24], (9, 1)) + np.array([0, 0, 0, 0, 0, 0, 0, -27, .2326])[:, None]
        plot = fp.plot(groups, kind, baseline=7)                 # 7.2707, and a mean of 7.2726
        limit, high = plot.facts["UCL"], 7.2726
    else:
        plot = fp.plot(v, kind, usl=7.9639, lsl=6.0)
        limit, high = 7.9639, 7.974
    name = "USL" if kind in ("box", "capability") else "UCL"
    assert limit < high and plot.outside
    chart, seen = Measured(plot), set()
    for size in ((260, 200), (380, 250), (900, 640)):
        seen |= {s[3] for s in chart.scene(size) if s[0] == "text" and s[3].startswith(name + " ")}
    plot.save(tmp_path / "a.xlsx")
    with zipfile.ZipFile(tmp_path / "a.xlsx") as z:
        office = set(re.findall(name + " [0-9.]+", " ".join(z.read(n).decode("utf-8") for n in z.namelist() if "/charts/chart" in n)))
    texts = {t for t in seen if limit - .3 < float(t.split()[1]) < high + .3} | {t for t in office if limit - .3 < float(t.split()[1]) < high + .3}
    assert len(texts) == 1 and float(texts.pop().split()[1]) < high, (seen, office)
    if name == "UCL":
        assert next(iter({t for t in seen if float(t.split()[1]) > 5})) in chart.view.sentence()


@pytest.mark.parametrize("subgroup", (None, 3))
def test_the_empty_place_above_a_bar_is_no_bar(pane, subgroup):
    picture, labels, d = bores()
    pane.set_content(view.pack(picture), 1)
    pane.insets.add(title="d", blocks=[{"scene": {"plot": d, "kind": "capability", "usl": 24, "lsl": 15, "subgroup": subgroup, "regions": labels}}])
    pane.layer.view()
    chart, look = pane.insets.charts()[0], pane.layer.look()
    (_inset, made, box, _tip), = pane.insets.laid(pane.layer.view(), look)
    fact = made.facts["charts"][0]
    x, y = chart.spot(16, *fact["how"])                          # the bar with the one large hole, low beside the others
    left, top = box[0] + fact["box"][0], box[1] + fact["box"][1]
    assert chart.at(x, y - 12, *fact["how"]) is None and chart.at(x, y + 1, *fact["how"])[0] == [16]
    press(pane.canvas.viewport(), left + x * fact["scale"], top + (y - 12) * fact["scale"])
    assert not chart.rows.size
    press(pane.canvas.viewport(), left + x * fact["scale"], top + (y + 1) * fact["scale"])
    assert chart.rows.tolist() == [16]


@pytest.mark.parametrize("how", ("half", "turned"))
def test_regions_of_another_size_are_refused(pane, how):
    import fullseye_plot as fp
    picture, labels, d = bores()
    wrong = labels[::2, ::2] if how == "half" else labels.T
    pane.set_content(view.pack(picture), 1)
    for scene in ({"plot": d, "kind": "individuals", "regions": wrong}, fp.plot(d, "individuals", image=np.zeros(wrong.shape, np.uint8), regions=wrong)):
        with pytest.raises(ValueError, match="regions of the chart have %d x %d pixels" % wrong.shape[::-1]):
            pane.insets.add(title="d", blocks=[{"scene": scene}])
    assert not pane.insets.all


def test_one_fingerprint_for_a_picture_and_its_handle():
    from fullseye_view_insets_files import fingerprint
    eight = np.random.default_rng(0).integers(0, 256, (60, 80), np.uint8)
    sixteen = np.random.default_rng(0).integers(0, 65536, (60, 80), np.uint16)
    for given, most in ((eight, 255), (sixteen, 65535), (np.where(eight > 9, 255, 0).astype(np.uint8), 255)):
        for kind in (np.float32, np.float64):
            assert fingerprint((given / most).astype(kind)) == fingerprint(given) == fingerprint(given.astype(kind) / kind(most))
    assert fingerprint(eight.astype(np.uint16) * 257) == fingerprint(eight) and fingerprint(eight > 9) == fingerprint(np.where(eight > 9, 255, 0).astype(np.uint8))
    other = eight.copy()
    other[3, 4] ^= 1
    measured = eight / 255 + 1e-9
    assert len({fingerprint(a) for a in (eight, other, sixteen, eight.astype(np.float64), eight.T, measured, np.where(eight > 9, 1, 0).astype(np.uint8))}) == 7


@pytest.mark.parametrize("first", ("handle", "path"))
def test_insets_of_a_handle_and_of_its_file(ai, first):  # noqa: F811
    from PIL import Image
    picture, _labels, _d = bores()
    Image.fromarray(picture).save(ai.root / "p.png")
    handle = ai.call("fullseye_load_image", path="p.png")[0]["structuredContent"]["handle"]
    ways = {"handle": {"handle": handle}, "path": {"path": "p.png"}}
    second = "path" if first == "handle" else "handle"
    ai.call("fullseye_show", window="one", insets=[{"target": [40, 60, 9, 9], "title": "hole"}], **ways[first])
    ai.call("fullseye_windows", action="save", window="one", path="a.insets.json")
    with pytest.raises(ai.server.ArgError, match="anyway is true or false"):
        ai.call("fullseye_show", window="two", insets={"file": "a.insets.json", "anyway": "false"}, **ways[second])
    result, text = ai.call("fullseye_show", window="two", insets="a.insets.json", **ways[second])
    assert not result.get("isError"), text
    assert ai.call("fullseye_windows", action="do", window="two", what="inset list")[1].count("hole") >= 1
    ai.call("fullseye_windows", action="close", window="all")


@pytest.mark.parametrize("middle", ((300, 200), (330, 260)))
def test_a_small_window_makes_room_for_the_places_of_its_chart(pane, app, middle):
    """The picture was moved, and now regions of the chart lie below the small window: it goes, as for a target, when there is a better place."""
    labels = np.zeros((480, 640), np.int32)
    y, x = np.mgrid[:480, :640]
    for i in range(8):
        labels[(x - 285 - 22 * (i % 4)) ** 2 + (y - 217 - 28 * (i // 4)) ** 2 <= 49] = i + 1
    pane.set_content(view.pack(np.where(labels > 0, 50, 178).astype(np.uint8)), 1)
    pane.insets.add(title="d", blocks=[{"scene": {"plot": np.arange(8.0), "kind": "individuals", "regions": labels}}])
    pane.canvas._set_scale(2)
    pane.canvas.centerOn(*middle)
    settled(app)
    layer = pane.layer

    def hidden():
        return sum(pane.insets.hiding(layer.view(), layer.look()).values())
    pane.insets.tidy()
    settled(app)
    assert hidden() == 0
    (_i, made, _box, _t), = pane.insets.laid(layer.view(), layer.look())
    spot = pane.insets.spot(layer.view(), made.scene.size, np.array([pane.canvas.mapFromScene(280, 205).x(), pane.canvas.mapFromScene(280, 205).y()]))
    pane.insets.put(1, spot=spot)                                # as after a movement of the picture
    assert hidden() > 0
    layer.mend()
    assert hidden() == 0
    stands = pane.insets.all[0]["spot"]
    layer.mend()
    assert pane.insets.all[0]["spot"] == stands                  # and there it stays
    pane.insets.put(1, spot=spot, own=True)                      # a person has put it there: it is not touched
    layer.mend()
    assert pane.insets.all[0]["spot"] == spot


@pytest.mark.parametrize("places", ("two windows", "one window"))
def test_numbers_of_two_charts_at_one_region(pane, places):
    picture, labels, d = bores()
    pane.set_content(view.pack(picture), 1)
    block = {"scene": {"plot": d, "kind": "individuals", "regions": labels, "select": [16]}}
    second = {"scene": {"plot": d, "kind": "box", "regions": labels, "select": [16, 17]}}
    if places == "two windows":
        pane.insets.add(title="a", blocks=[block])
        pane.insets.add(title="b", blocks=[second])
        names = {("1", "17"), ("2", "17"), ("2", "18")}
    else:
        pane.insets.add(title="a", blocks=[block, second])
        names = {("1.1", "17"), ("1.2", "17"), ("1.2", "18")}
    view_, look = pane.layer.view(), pane.layer.look()
    scene = pane.insets.lines(view_, look)
    texts, boxes = [s for s in scene if s[0] == "text"], [s for s in scene if s[0] == "rect" and s[5] == "#000000"]
    found = {(a[3], b[3]) for a, b in zip(texts, texts[1:]) if a[2] == b[2] and a[4] == look.colour("bg1")}
    assert found == names
    assert len(boxes) == 3 and not any(min(a[1] + a[3], b[1] + b[3]) > max(a[1], b[1]) and min(a[2] + a[4], b[2] + b[4]) > max(a[2], b[2])
                                       for i, a in enumerate(boxes) for b in boxes[:i])
    if places == "two windows":                                  # the numbers of the small windows stand on their corners
        assert {s[3] for s in pane.insets.panels(view_, look) if s[0] == "text" and s[4] == look.colour("bg1")} >= {"1", "2"}


# --------------------------------------------------------------------------- #
# one small window out of sight
# --------------------------------------------------------------------------- #
def three(pane):
    picture, labels, d = bores()
    pane.set_content(view.pack(picture), 1)
    pane.insets.add(title="Diameter", blocks=[{"scene": {"plot": d, "kind": "individuals", "regions": labels, "select": [16]}}])
    pane.insets.add(target=[40, 60, 30, 30], title="Hole", blocks=[{"table": [["d", 70707.3, "mm", "ok"]]}])
    pane.insets.add(target=[300, 60, 30, 30], title="Edge", blocks=[{"text": "burr"}])


def drawn(pane):
    """What a copy of the window has."""
    return np.array(pane._seen_array())


def numbers_seen(pane):
    return [i["number"] for i in pane.insets.seen]


@pytest.mark.parametrize("gone", (1, 2))
def test_hide_one_and_bring_it_back(pane, gone):
    three(pane)
    before = drawn(pane)
    places = {i["number"]: i["spot"] for i in pane.insets.all}
    assert "inset %d hidden; 1 of 3 hidden" % gone in pane.command("inset hide %d" % gone)
    away = drawn(pane)
    assert (away != before).any() and numbers_seen(pane) == [n for n in (1, 2, 3) if n != gone]
    view_, look = pane.layer.view(), pane.layer.look()
    words = " ".join(s[3] for s in pane.insets.draw(view_, look) if s[0] == "text")
    assert {1: "Individuals", 2: "70707.3"}[gone] not in words
    assert {i["number"]: i["spot"] for i in pane.insets.all} == places                     # nobody else has moved
    if gone == 1:
        assert pane.insets.charts()[0].rows.tolist() == [16]     # the selection stays, and a click on a region does not change what nobody sees
        assert not pane.insets.region_at(50, 70) and pane.insets.charts()[0].rows.tolist() == [16]
    facts = pane.command("inset list")
    assert facts["insets"][gone - 1]["shown"] == "hidden" and "(hidden)" in facts["done"]
    assert pane.describe()["insets_hidden"] == [gone]
    pane.command("inset show %d" % gone)
    assert (drawn(pane) == before).all() and "insets_hidden" not in pane.describe()
    pane.command("inset hide %d" % gone)
    assert pane.insets.undo() and (drawn(pane) == before).all()  # Ctrl+Z
    assert "no change" in pane.command("inset show %d" % gone)
    for wrong in ("inset hide 9", "inset hide", "inset only all"):
        with pytest.raises(ValueError):
            pane.command(wrong)


def test_only_one_and_all_again(pane):
    three(pane)
    before = drawn(pane)
    assert "2 of 3 hidden" in pane.command("inset only 2") and numbers_seen(pane) == [2]
    assert pane.insets.undo() and numbers_seen(pane) == [1, 2, 3]                          # one step
    pane.command("inset only 2")
    pane.command("inset only 3")                                 # another one: it comes, the first one goes
    assert numbers_seen(pane) == [3]
    assert "none is hidden" in pane.command("inset show all") and (drawn(pane) == before).all()
    pane.command("inset hide 1,3")
    pane.command("inset hide all")
    assert numbers_seen(pane) == [] and drawn(pane).shape == before.shape
    pane.command("inset show all")
    assert (drawn(pane) == before).all()


def test_the_place_was_taken_in_the_meantime(pane, app):
    three(pane)
    view_, look = pane.layer.view(), pane.layer.look()

    def boxes():
        return {i["number"]: b for i, _p, b, _t in pane.insets.laid(view_, look)}

    def apart():
        b = list(boxes().values())
        return not any((np.minimum(p[2:], q[2:]) - np.maximum(p[:2], q[:2]) > 0).all() for i, p in enumerate(b) for q in b[:i])
    spot = boxes() and pane.insets.all[0]["spot"]
    pane.command("inset hide 1")
    pane.insets.keep()
    pane.insets.put(2, spot=spot, own=True, tip=None)            # the person puts another one there
    pane.command("inset show 1")
    assert len(boxes()) == 3 and apart() and pane.insets.all[1]["spot"] == spot and pane.insets.all[0]["spot"] != spot
    pane.command("inset hide 3")
    pane.insets.add(title="new", blocks=[{"text": "one more"}])
    pane.command("inset show all")
    assert len(boxes()) == 4 and apart()


def test_one_of_the_list_alone(pane):
    pane.set_content(view.pack(flat(A)), 1)
    for i in range(90):
        pane.insets.add(target=[20 + 6 * i, 40, 5, 5], title="Place %d" % i, blocks=[{"table": [["a", i, "mm", ""]] * 6}])
    pane.insets.laid(pane.layer.view(), pane.layer.look())
    last = next(i["number"] for i in pane.insets.all if i["listed"])
    pane.command("inset only %d" % last)
    assert [i["number"] for i, *_ in pane.insets.laid(pane.layer.view(), pane.layer.look())] == [last]
    pane.command("inset show all")
    laid = pane.insets.laid(pane.layer.view(), pane.layer.look())
    assert len(laid) + sum(i["listed"] for i in pane.insets.all) == 90 and pane.insets.list_at is not None
    b = [box for _i, _p, box, _t in laid]
    assert not any((np.minimum(p[2:], q[2:]) - np.maximum(p[:2], q[:2]) > 0).all() for i, p in enumerate(b) for q in b[:i])


def test_hidden_one_by_one_is_not_the_eye(pane):
    three(pane)
    pane.command("inset hide 2")
    one = drawn(pane)
    pane.hidden = {"insets"}
    assert (drawn(pane) != one).any() and pane._left() == 0
    pane.hidden = frozenset()
    assert numbers_seen(pane) == [1, 3] and (drawn(pane) == one).all()


def test_hide_with_the_mouse_and_the_keys(pane, app):
    from PySide6 import QtCore, QtTest
    three(pane)
    pane.insets.laid(pane.layer.view(), pane.layer.look())
    ctrl, shift = QtCore.Qt.KeyboardModifier.ControlModifier, QtCore.Qt.KeyboardModifier.ShiftModifier

    def strike(keys):
        QtTest.QTest.keyClick(pane.canvas, QtCore.Qt.Key.Key_H, keys)

    def menu():
        return {a.objectName(): a for a in pane.layer.menu(pane)}
    assert not {"inset_hide", "inset_only", "inset_show_all"} & set(menu())
    pane.layer.set_focus(2)
    menu()["inset_hide"].trigger()
    assert numbers_seen(pane) == [1, 3] and pane.layer.focus is None and "inset_hide" not in menu()
    menu()["inset_show_all"].trigger()
    assert numbers_seen(pane) == [1, 2, 3]
    pane.layer.set_focus(3)
    menu()["inset_only"].trigger()
    assert numbers_seen(pane) == [3] and "inset_only" not in menu()
    strike(ctrl | shift)
    assert numbers_seen(pane) == [1, 2, 3]
    pane.layer.set_focus(1)
    strike(ctrl | shift)
    assert numbers_seen(pane) == [1]
    strike(ctrl)
    assert numbers_seen(pane) == []
    QtTest.QTest.keyClick(pane.canvas, QtCore.Qt.Key.Key_Z, ctrl)
    assert numbers_seen(pane) == [1]
    strike(ctrl | shift)
    assert numbers_seen(pane) == [1, 2, 3]


def test_the_list_in_the_menu_of_the_eye(pane, app):
    from PySide6 import QtCore, QtTest
    three(pane)
    pane.insets.add(title="A & B " + "x" * 90, blocks=[{"text": "t"}])
    menu = pane.each_inset()
    checks = [a for a in menu.actions() if a.isCheckable()]
    assert [a.text()[:7] for a in checks] == ["1  Diam", "2  Hole", "3  Edge", "4  A &&"] and all(a.isChecked() for a in checks) and len(checks[3].text()) < 70
    menu.popup(QtCore.QPoint(0, 0))
    app.processEvents()
    for index in (1, 2):                                         # it stays open for the next one
        QtTest.QTest.mouseClick(menu, QtCore.Qt.MouseButton.LeftButton, pos=menu.actionGeometry(checks[index]).center())
        assert menu.isVisible() and not checks[index].isChecked()
    assert numbers_seen(pane) == [1, 4]
    menu.close()
    assert [a.isChecked() for a in pane.each_inset().actions() if a.isCheckable()] == [True, False, False, True]
    next(a for a in menu.actions() if a.objectName() == "show_all_insets").trigger()
    assert numbers_seen(pane) == [1, 2, 3, 4]
    for i in range(80):
        pane.insets.add(title="more %d" % i)
    menu = pane.each_inset()
    menu.popup(QtCore.QPoint(0, 0))
    app.processEvents()
    assert menu.height() <= menu.screen().geometry().height()    # it scrolls and does not become several columns
    assert len({menu.actionGeometry(a).x() for a in menu.actions()}) == 1
    menu.close()


@pytest.mark.parametrize("lang", ("en", "ja", "zh", "tw", "ko", "de", "hi"))
def test_the_window_says_that_some_are_hidden(pane, lang, monkeypatch):
    import fullseye_view_insets_words as words
    import fullseye_view_widget as widget
    monkeypatch.setattr(widget, "_language", lang)
    three(pane)
    assert not list(pane.insets.hidden_note(pane.layer.view(), pane.layer.look()))
    pane.insets.hide([1])
    texts = [pane.insets.hidden_note(pane.layer.view(), pane.layer.look())[-1][3]]
    pane.insets.hide([2])
    note = pane.insets.hidden_note(pane.layer.view(), pane.layer.look())
    texts.append(note[-1][3])
    assert "1" in texts[0] and "2" in texts[1]
    if lang == "ja":
        assert texts[1] == "小窓 2 つを隠している"
    for name in ("Hide", "Hide all others", "Show all small windows", "Each small window"):
        assert (words.tr(name) == name) == (lang == "en")
    _k, x, y, w, h, *_ = note[0]
    for _i, _p, box, _t in pane.insets.laid(pane.layer.view(), pane.layer.look()):
        assert x + w <= box[0] or x >= box[2] or y + h <= box[1] or y >= box[3]
    live, copy = grabbed(pane.canvas.viewport()), drawn(pane)
    assert (live[int(y) + 1, int(x) + 2, :3] != copy[int(y) + 1, int(x) + 2, :3]).any()          # in the window, not in a copy or a file
    assert texts[1] not in words_of(pane.scene())


def test_files_hold_what_is_seen_and_the_note_says_the_rest(pane, tmp_path):
    import zipfile
    three(pane)
    pane.command("inset hide 2")
    said = []
    pane.said.connect(said.append)
    for ending in ("svg", "html", "docx", "pptx", "seen.png"):
        path = tmp_path / ("a." + ending)
        said.clear()
        pane._save_and_say(str(path))
        assert "1 small window is hidden" in said[0], said
        if ending in ("svg", "html"):
            text = path.read_text(encoding="utf-8")
        elif ending != "seen.png":
            with zipfile.ZipFile(path) as z:
                text = " ".join(z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".xml"))
        else:
            continue
        assert "burr" in text and "70707.3" not in text and "small window is hidden" not in text, ending
    assert "without 1 small window (hidden one by one)" in pane.missed()
    path = str(tmp_path / "a.insets.json")
    pane.save(path)
    assert [i.get("hidden", False) for i in json.loads(open(path, encoding="utf-8").read())["insets"]] == [False, True, False]
    pane.insets.remove()
    pane.open_insets(path)
    assert [i["hidden"] for i in pane.insets.all] == [False, True, False]
    pane.insets.show()
    assert len(pane.insets.laid(pane.layer.view(), pane.layer.look())) == 3
    with pytest.raises(ValueError, match="hidden is true or false"):
        pane.insets.add(title="x", hidden="false")
    with pytest.raises(ValueError, match="inset hide N"):
        pane.command('inset change 1 {"hidden": true}')


def test_hide_what_fills_the_window(pane, app):
    three(pane)
    pane.command("inset full 1")
    assert pane.within == 1
    pane.command("inset hide 2")
    assert pane.within == 1                                      # another one: this one still fills the window
    pane.command("inset hide 1")
    settled(app)
    assert pane.within is None and numbers_seen(pane) == [3] and pane.canvas.isVisibleTo(pane)          # back to the picture
    pane.command("inset full 1")
    assert pane.within == 1 and numbers_seen(pane) == [1, 3]     # what fills the window is not hidden
    pane.command("inset only 1")
    assert pane.within == 1
    pane.command("inset only 3")
    assert pane.within is None


def test_the_scroll_bar_of_a_large_window_does_not_come_and_go(pane, app):
    """At some sizes the drawing fits only when it is as narrow as beside the bar: the bar came and went without end."""
    picture, labels, d = bores()
    pane.set_content(view.pack(picture), 1)
    number = pane.insets.add(title="First", blocks=[{"scene": {"plot": d, "kind": "individuals", "regions": labels}}])
    one = a_pane((385, 270))
    one.set_content(pane.large(number), 2)
    laid = []
    lay = one.notes.paper.lay
    one.notes.paper.lay = lambda width: (laid.append(width), lay(width))[1]
    for height in range(250, 300, 2):
        one.resize(385, height)
        settled(app)
        laid.clear()
        first = grabbed(one)
        for _ in range(3):
            assert (grabbed(one) == first).all(), height
        assert not laid, height                                  # it has come to rest
        paper, room, bar = one.notes.paper, one.notes.viewport(), one.notes.verticalScrollBar()
        assert paper.height() <= room.height() or bar.isVisible()
    one.release()
    one.close()


def test_hide_through_windows_and_mcp(ai, desk):  # noqa: F811
    picture, labels, d = bores()
    insets = [{"title": "First", "blocks": [{"scene": {"plot": d, "kind": "individuals", "regions": labels}}]}, {"title": "note", "blocks": [{"text": "one"}]}]
    view.show(picture, window="plate", insets=insets)
    view.windows("do", "plate", what="inset window 1")
    large = desk.look("inset 1")[0]
    view.windows("do", "plate", what="inset hide 1")
    assert (desk.look("inset 1")[0] == large).all()              # its window of its own is another view and stays
    view.show(picture, window="plate", insets=insets)            # the same again: what is hidden stays hidden
    assert [i["shown"] for i in view.windows("do", "plate", what="inset list")["answer"]["insets"]] == ["hidden", "open"]
    assert next(w for w in view.windows()["windows"] if w["name"] == "plate")["insets_hidden"] == [1]
    view.windows("close", "all")
    from PIL import Image
    Image.fromarray(picture).save(ai.root / "h.png")
    ai.call("fullseye_show", window="m", path="h.png", insets=[{"title": "a", "blocks": [{"text": "x"}], "hidden": True}, {"title": "b", "blocks": [{"text": "y"}]}])
    assert "(hidden)" in ai.call("fullseye_windows", action="do", window="m", what="inset list")[1]
    assert "none is hidden" in ai.call("fullseye_windows", action="do", window="m", what="inset show all")[1]
    assert "only inset 2 is shown; 1 of 2 hidden" in ai.call("fullseye_windows", action="do", window="m", what="inset only 2")[1]
    assert "hidden one by one" in ai.call("fullseye_windows", action="save", window="m", path="m.svg")[1]
    ai.call("fullseye_windows", action="close", window="all")


from _view_desk import ai, desk, empty_clipboard  # noqa: E402,F401


def test_an_ai_gives_handles_and_reads_only_open_folders(ai, tmp_path):  # noqa: F811
    from PIL import Image
    other = marked_picture()
    other[130:146, 200:224] = 7
    Image.fromarray(marked_picture()).save(ai.root / "a.png")
    Image.fromarray(other).save(ai.root / "b.png")
    first, second = (ai.call("fullseye_load_image", path=n)[0]["structuredContent"]["handle"] for n in ("a.png", "b.png"))
    given = [{"target": [200, 130, 24, 16], "title": "Scratch", "source": "object_table: feret_max", "blocks": [
        {"zoom": {"of": second, "name": "after"}}, {"scene": {"chart": first, "view": "histogram"}}, {"table": [["length", .42, "mm", "ng"]]}]}]
    result, text = ai.call("fullseye_show", handle=first, window="ai", insets=given)
    assert not result["isError"], text
    result, text = ai.call("fullseye_windows", action="do", window="ai", what="inset list")
    assert '1 "Scratch" at area 200,130,24,16 (open)' in text and "after" in json.dumps(result["structuredContent"])
    for name in ("part.insets.json", "part.html", "part.docx"):
        result, text = ai.call("fullseye_windows", action="save", window="ai", path=name)
        assert not result["isError"] and (ai.root / name).stat().st_size > 300, text
    assert not ai.call("fullseye_show", handle=first, window="ai", insets="part.insets.json")[0]["isError"]
    with pytest.raises(ValueError, match="another picture"):
        ai.call("fullseye_show", handle=second, window="ai", insets="part.insets.json")
    outside = tmp_path / "x.insets.json"
    outside.write_text((ai.root / "part.insets.json").read_text(encoding="utf-8"), encoding="utf-8")
    for wrong in (str(outside), {"file": str(outside), "anyway": True}, {"file": ["a"]}, [{"target": [1, 1], "blocks": [{"image": str(outside)}]}], 5):
        with pytest.raises(ValueError) as said:
            ai.call("fullseye_show", handle=first, window="ai", insets=wrong)
        assert "Scratch" not in str(said.value)
    with pytest.raises(ValueError, match="over a picture"):
        ai.call("fullseye_show", text="a", insets=given)
    ai.call("fullseye_windows", action="close", window="all")


def test_a_window_of_its_own_in_the_viewer(desk, tmp_path):  # noqa: F811
    show, windows = view.show, view.windows
    with pytest.raises(ValueError, match="outside"):
        show(marked_picture(), insets=[{"target": [9999, 1]}])
    assert show(marked_picture(), "plate", insets=[{"target": [200, 130, 24, 16], "title": "Scratch", "blocks": [{"zoom": {}}, {"table": [["length", .42, "mm", "ng"]]}]}])
    answer = windows("do", "main", what="inset list")["answer"]
    assert answer["insets"][0]["blocks"][1] == {"table": [["length", "0.42", "mm", "ng"]]}

    def there():
        return {w["name"]: w for w in windows()["windows"]}
    from fullseye_view_chart_draw import Scene
    from fullseye_view_chart_model import chart
    path, other = str(tmp_path / "p.insets.json"), marked_picture()
    other[130:146, 200:224] = 7
    big = np.random.default_rng(0).integers(0, 256, (900, 900, 3), np.uint8)                       # more than fits into the header of a message
    assert show(marked_picture(), "more", window="more", insets=[{"target": [200, 130, 24, 16], "title": "b", "blocks": [
        {"zoom": {"of": other, "name": "after"}}, {"scene": Scene(50, 40)}, {"scene": chart(marked_picture(), view="histogram")}, {"image": big}]}])
    assert windows("do", "more", what="inset list")["answer"]["insets"][0]["blocks"][0]["zoom"]["of"] == "after"
    windows("save", "more", path=path)
    windows("close", "more")
    assert show(marked_picture(), "again", window="more", insets=path)
    with pytest.raises(ValueError, match="another picture"):
        show(other, insets=path)
    assert show(other, "other", window="more", insets={"file": path, "anyway": True})
    assert windows("do", "more", what="inset list")["answer"]["insets"][0]["remark"] == "made for another picture"
    windows("close", "more")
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


@pytest.mark.parametrize("judged", (False, True))
def test_a_table_without_a_judgement_has_two_columns_in_a_report(pane, tmp_path, judged):
    import re
    import zipfile
    rows = [["diameter", 18.41, "mm"], ["limits", "18.35 - 18.45", "mm", "ok"] if judged else ["limits", "18.35 - 18.45", "mm"], ["result", "good"]]
    pane.set_content(view.pack(flat(A)), 1)
    pane.insets.add(target=[5, 5, 9, 9], title="Hole", blocks=[{"table": rows}])
    for ending in ("html", "docx", "pptx"):
        pane.save(str(tmp_path / ("a." + ending)))
    page = open(tmp_path / "a.html", encoding="utf-8").read()
    lines = [len(re.findall("<t[hd]", line)) for line in re.findall("<tr>.*?</tr>", page)]
    with zipfile.ZipFile(tmp_path / "a.docx") as z:
        word = z.read("word/document.xml").decode("utf-8")
    with zipfile.ZipFile(tmp_path / "a.pptx") as z:
        slides = "".join(z.read(n).decode("utf-8") for n in z.namelist() if n.startswith("ppt/slides/slide"))
    count = 3 if judged else 2
    assert lines == [count] * 3
    assert word.count("<w:tc>") == 3 * count and word.count("<w:gridCol ") == count
    assert slides.count("<a:tc>") == 3 * count and slides.count("<a:gridCol ") == count
    widths = [int(w) for w in re.findall('<w:gridCol w:w="([0-9]+)"', word)]
    assert sum(widths) == 9000                                   # as wide as before
