"""The cube of a 3-D window in every corner, hidden there, and beside what else stands over the content."""
from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("PySide6")

import fullseye_view as view  # noqa: E402
import fullseye_view_tools as rows  # noqa: E402
from test_view_buttons_side_2026_12_27 import WAIT, pick, picture, size  # noqa: E402
from test_windows_134_2026_12_25 import person  # noqa: E402,F401

SEEN = "[windows[1].pane._cube.isVisible(), windows[1].pane._cube.sign.isVisible()]"
CAMERA = "[windows[1].pane.view(), windows[1].pane._pan, windows[1].pane._zoom]"
MOVE = "QtTest.QTest.mouseMove(windows[1].windowHandle(), windows[1].pane.mapTo(windows[1], QtCore.QPoint(%d, %d))), "


def hills():
    y, x = np.mgrid[:60, :80]
    return (np.sin(x / 9.0) * np.cos(y / 7.0) * 5.0).astype(np.float32)


def show(person, wide=640, high=520):  # noqa: F811
    view.show(hills(), kind="height")
    size(person, wide, high)
    person.does("[" + MOVE % (wide // 2, high // 2) + "windows[1].choices['buttons', 'top'].trigger()] and None")


def middle(person):  # noqa: F811
    return person.does("windows[1].pane._cube.geometry().center().toTuple()")


@pytest.mark.parametrize("wide, high", [(640, 520), (400, 300)])
def test_every_corner_is_free_of_everything_else(person, wide, high):  # noqa: F811
    show(person, wide, high)
    for corner in rows.CORNERS:
        pick(person, "cube " + corner)
        x, y, a, b, w, h, scale = person.does("[*windows[1].pane._cube.geometry().getRect(), windows[1].pane.width(), windows[1].pane.height(), windows[1].pane._scaled()]")
        down, side = corner.split("_")
        assert 0 <= x and x + a <= w and 0 <= y and y + b <= h and scale
        assert (x + a / 2 < w / 2) == (side == "left") and (down == "top") == (y == (4 if side == "right" else 30))
        if down == "bottom":
            assert y + b <= h - 88                               # axes, scale and the words for the mouse
        if corner == "bottom_right":
            assert x + a <= w - 74                               # the colour scale


@pytest.mark.parametrize("corner", rows.CORNERS)
def test_a_hidden_cube_comes_in_its_corner_and_moves_nothing(person, corner):  # noqa: F811
    show(person)
    # Seen for a moment, so that one knows where it went. Chosen and looked at in one request: on a busy computer a second request came after the moment.
    chosen = "windows[1].choices[('cube', %r)].trigger(), windows[1].choices[('cube', 'near')].trigger(), " % corner
    assert person.does("[" + chosen + WAIT % 30 + ", " + SEEN + "][-1]") == [True, False]
    person.does(WAIT % 2700 + " and None")
    assert person.does(SEEN) == [False, True]
    # The solid as drawn, to the bit. Not the finished picture: Qt letters the axes on Linux up to 4 of 255 different after it has written other text.
    copy = "__import__('hashlib').sha1(windows[1].pane.draw(1.0, 2)[0].tobytes()).hexdigest()"
    before, look = person.does(copy), person.does(CAMERA)
    turn = "setattr(windows[1].pane, '_yaw', windows[1].pane._yaw + %r)"
    person.does(turn % 0.5)
    assert person.does(copy) != before                           # half a degree is seen
    person.does(turn % -0.5)
    x, y = middle(person)
    assert person.does("[" + MOVE % (x, y) + WAIT % 40 + ", " + MOVE % (320, 240) + WAIT % 300 + ", " + SEEN + "][-1]") == [False, True]      # only passing
    person.does("[" + MOVE % (x, y) + WAIT % 900 + "] and None")
    assert person.does(SEEN) == [True, False]
    assert person.does(copy) == before and person.does(CAMERA) == look
    person.does("[" + MOVE % (320, 240) + WAIT % 900 + "] and None")
    assert person.does(SEEN) == [False, True] and person.does(copy) == before


def test_it_stays_in_the_hand_and_does_not_come_while_the_solid_turns(person):  # noqa: F811
    show(person)
    pick(person, "cube near")
    person.does(WAIT % 2700 + " and None")
    x, y = middle(person)
    hand = "QtTest.QTest.%s(windows[1].windowHandle(), QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, windows[1].pane.mapTo(windows[1], QtCore.QPoint(%d, %d))), "
    yaw = person.does("windows[1].pane._yaw")
    person.does("[" + hand % ("mousePress", 320, 240) + MOVE % (400, 200) + MOVE % (x, y) + WAIT % 400 + "] and None")
    assert person.does(SEEN) == [False, True] and person.does("windows[1].pane._yaw") != yaw
    person.does("[" + hand % ("mouseRelease", x, y) + MOVE % (320, 240) + MOVE % (x, y) + WAIT % 400 + "] and None")
    assert person.does(SEEN) == [True, False]
    person.does("[" + hand % ("mousePress", x, y) + MOVE % (x - 20, y) + MOVE % (200, 300) + WAIT % 1500 + "] and None")
    assert person.does(SEEN) == [True, False]                    # held: it stays, also with the mouse outside
    person.does("[" + hand % ("mouseRelease", 200, 300) + MOVE % (202, 300) + WAIT % 1200 + "] and None")
    assert person.does(SEEN) == [False, True]


def test_its_own_button_the_menus_and_all_windows_have_one_choice(person):  # noqa: F811
    show(person)
    view.show(hills(), kind="height", window="second")
    sheet = ("[(lambda c, s: [c.tip('keep'), QtTest.QTest.mouseClick(c, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, s)][0])"
             "(windows[1].pane._cube, windows[1].pane._cube._arrows()['keep'].boundingRect().center().toPoint())][0]")
    yaw = person.does("windows[1].pane._yaw")
    assert person.does(sheet) == "Hide the cube (it comes in its corner)"
    assert person.does("[w.pane._nook.hides for w in windows.values()]") == [True, True]
    assert person.does(sheet) == "Always show the cube" and person.does("windows[1].pane._yaw") == yaw
    checked = "[a.objectName() for a in windows[1].row_actions('cube') if a.isChecked()]"
    assert person.does(checked) == ["cube_top_right", "cube_always"]
    texts = "[a.text() for a in windows[1].menu.actions()]"
    person.does("windows[1].menu_at(QtCore.QPoint(300, 200))")
    assert person.does(texts)[-1] == "Cube"
    person.does("[windows[1].menu.close(), windows[1].pane._cube.customContextMenuRequested.emit(QtCore.QPoint(40, 40))] and None")
    assert person.does(texts) == ["Cube: top right", "Cube: top left", "Cube: bottom right", "Cube: bottom left", "", "Always show the cube",
                                  "Hide the cube (it comes in its corner)"]
    person.does("windows[1].menu.close()")
    view.show(picture(300, 400), window="flat")
    person.does("windows[3].menu_at(QtCore.QPoint(100, 100))")
    assert "Cube" not in person.does("[a.text() for a in windows[3].menu.actions()]")
    person.does("windows[3].menu.close()")


def test_the_cube_keeps_clear_of_hidden_buttons(person):  # noqa: F811
    show(person)
    for side, corner in (("top", "top_right"), ("top", "top_left"), ("left", "top_left"), ("right", "top_right"), ("bottom", "bottom_left"), ("right", "bottom_right")):
        pick(person, side, "near", "cube " + corner)
        # Come, let the window lay itself out, look: in one request. Between two of them a busy computer can take longer than the buttons stay out (500 ms).
        seen, covers = person.does("[windows[1].row.come(), QtWidgets.QApplication.processEvents(), [windows[1].bar.isVisible(), windows[1].place_of(windows[1].row).intersects("
                                   "QtCore.QRect(windows[1].pane._cube.mapTo(windows[1], QtCore.QPoint(0, 0)), windows[1].pane._cube.size()))]][-1]")
        assert seen, ("the buttons did not come", side, corner)
        assert not covers, ("the buttons cover the cube", side, corner)


def test_the_small_sheet_takes_no_face_and_no_arrow(person):  # noqa: F811
    show(person)
    shapes = person.does("{n: s.boundingRect().getRect() for n, s in windows[1].pane._cube._arrows().items()}")
    x, y, w, h = shapes.pop("keep")
    assert len(shapes) == 7, shapes
    for name, (a, b, c, d) in shapes.items():
        assert x - 6 >= a + c or a - 6 >= x + w or y - 6 >= b + d or b - 6 >= y + h, name
    free = ("all(not windows[1].pane._cube._polygon(f).intersects(windows[1].pane._cube._arrows()['keep']) for d, f in __import__('fullseye_view_cube').faces().items() "
            "if d in windows[1].pane._cube._seen())")
    for yaw in range(0, 360, 15):
        for pitch in (-35, 0, 35, 60):
            assert person.does("[windows[1].pane.look(%d, %d), %s][1]" % (yaw, pitch, free)), (yaw, pitch)
