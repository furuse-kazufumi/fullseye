"""The small pictures of the last results: on every side, from two on, hidden like the task bar, together with hidden buttons."""
from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

import fullseye_view as view  # noqa: E402
import fullseye_view_tools as rows  # noqa: E402
from test_view_buttons_side_2026_12_27 import WAIT, mouse, pick, picture, size  # noqa: E402
from test_windows_134_2026_12_25 import person  # noqa: E402,F401

SEEN = "windows[1].shelf.isVisible()"
ROOM = "[windows[1].pane.width(), windows[1].pane.height(), windows[1].pane.view()['zoom']]"


def show(person, count, wide=640, high=560):  # noqa: F811
    for n in range(count):
        view.show(picture(300, 400), title="step %d" % n)
    size(person, wide, high)
    mouse(person, 300, 200)


def test_one_picture_needs_no_list(person):  # noqa: F811
    show(person, 1)
    assert person.does(SEEN) is False
    pick(person, "list always")
    assert person.does(SEEN) is True
    pick(person, "list auto")
    assert person.does(SEEN) is False
    view.show(picture(300, 400), title="another")
    assert person.does(SEEN) is True


def test_the_list_stands_on_every_side(person):  # noqa: F811
    show(person, 12)
    for side in rows.LIST_SIDES:
        pick(person, "list " + side)
        x, y, wide, high, hall_wide, hall_high = person.does(
            "[*windows[1].shelf.geometry().getRect(), windows[1].hall.width(), windows[1].hall.height()]")
        down = side in ("left", "right")
        assert (high if down else wide) == (hall_high if down else hall_wide), side
        assert {"top": y == 0, "bottom": y + high == hall_high, "left": x == 0, "right": x + wide == hall_wide}[side], side
        assert person.does("[windows[1].strip.verticalScrollBar().maximum() > 0, windows[1].strip.horizontalScrollBar().maximum() > 0]") == [down, not down]
        assert person.does("windows[1].strip.viewport().rect().intersects(windows[1].strip.visualItemRect(windows[1].strip.item(windows[1].index)))")
        assert person.does("windows[1].shelf.geometry().intersects(windows[1].core.geometry())") is False
        assert person.does("windows[1].line.isVisible()") is True      # the line at the foot stays


@pytest.mark.parametrize("side", rows.LIST_SIDES)
def test_a_hidden_list_comes_at_its_edge_and_moves_nothing(person, side):  # noqa: F811
    show(person, 3)
    pick(person, "top", "always", "list " + side, "list near")
    person.does(WAIT % 2700 + " and None")
    assert person.does("[%s, windows[1].list.trace.isVisible()]" % SEEN) == [False, True]
    before = person.does(ROOM)
    wide, high = person.does("[windows[1].hall.width(), windows[1].hall.height()]")
    mouse(person, *{"bottom": (300, high - 2), "top": (300, 2), "left": (2, 200), "right": (wide - 3, 200)}[side])
    assert person.does(SEEN) is True
    assert person.does(ROOM) == before
    mouse(person, wide // 2, high // 2 + 30)
    person.does(WAIT % 900 + " and None")
    assert person.does(SEEN) is False and person.does(ROOM) == before


@pytest.mark.parametrize("side", rows.LIST_SIDES)
def test_both_hidden_at_one_edge_come_side_by_side(person, side):  # noqa: F811
    show(person, 3)
    pick(person, side, "near", "list " + side, "list near")
    person.does(WAIT % 2700 + " and None")
    lines = "[[t.trace.isVisible(), *QtCore.QRect(t.trace.mapTo(windows[1], QtCore.QPoint(0, 0)), t.trace.size()).getRect()] for t in windows[1].slides]"
    outer, inner = person.does(lines)
    assert outer[0] and inner[0] and outer[1:] != inner[1:]
    wide, high = person.does("[windows[1].hall.width(), windows[1].hall.height()]")
    mouse(person, *{"bottom": (300, high - 2), "top": (300, 2), "left": (2, 200), "right": (wide - 3, 200)}[side])
    shelf, bar = person.does("[[*windows[1].place_of(s).getRect(), s.thing.isVisible()] for s in windows[1].slides]")
    assert shelf[4] and bar[4]
    place = side in ("top", "bottom")
    if side in ("top", "left"):
        assert shelf[place] + shelf[2 + place] == bar[place]     # the small pictures outside, the buttons inside of them
    else:
        assert bar[place] + bar[2 + place] == shelf[place]
    mouse(person, bar[0] + bar[2] // 2, bar[1] + bar[3] // 2)
    person.does(WAIT % 900 + " and None")
    assert person.does("[s.thing.isVisible() for s in windows[1].slides]") == [True, True]      # they stay together


def test_a_new_result_only_lights_the_line(person):  # noqa: F811
    show(person, 2)
    pick(person, "list near")
    person.does(WAIT % 2700 + " and None")
    look, focus = "windows[1].list.trace.styleSheet()", "str(windows[1].focusWidget())"
    dark, there = person.does(look), person.does(focus)
    view.show(picture(300, 400), title="new")
    assert person.does(look) != dark
    assert person.does(SEEN) is False and person.does(focus) == there
    person.does(WAIT % (rows.NEWS + 300) + " and None")
    assert person.does(look) == dark


def test_keys_go_to_the_next_result_and_bring_the_list(person):  # noqa: F811
    show(person, 3)
    pick(person, "list near")
    person.does(WAIT % 2700 + " and None")
    person.does("[windows[1].activateWindow(), windows[1].pane.setFocus()] and None")
    key = "[QtTest.QTest.keyClick(windows[1].windowHandle(), QtCore.Qt.Key.Key_%s, QtCore.Qt.KeyboardModifier.AltModifier), QtTest.QTest.qWait(60), windows[1].index, " + SEEN + "][-2:]"
    assert person.does(key % "Left") == [1, True]
    assert person.does(key % "Right") == [2, True]
    person.does(WAIT % 2800 + " and None")
    assert person.does(SEEN) is False


def test_its_button_the_menus_and_the_windows_have_one_choice(person):  # noqa: F811
    show(person, 2)
    view.show(picture(300, 400), window="other")
    view.show(picture(300, 400), window="other", title="again")
    pick(person, "list always")
    person.does("windows[1].keep_list.click()")
    assert person.does("[w.list.hides for w in windows.values()]") == [True, True]
    checked = "[a.objectName() for a in windows[%d].row_actions('list') if a.isChecked()]"
    assert person.does(checked % 1) == person.does(checked % 2) == ["list_bottom", "list_near"]
    person.does("windows[1].keep_list.click()")
    assert person.does(checked % 2) == ["list_bottom", "list_always"]      # what it was before it was hidden


def test_a_picture_that_is_looked_at_closely_stays(person):  # noqa: F811
    show(person, 2)
    view.windows("zoom", "W1", zoom=4)
    at = "(lambda v, c: [c.x(), c.y()])(windows[1].pane.canvas.viewport(), windows[1].pane.canvas.mapToScene(windows[1].pane.canvas.viewport().mapFrom(windows[1], QtCore.QPoint(320, 250))))"
    before = person.does(at)
    for side in rows.LIST_SIDES:
        pick(person, "list " + side)
        assert person.does(at) == pytest.approx(before, abs=1), side


def test_only_the_picture_that_is_shown_is_filled(person):  # noqa: F811
    show(person, 3)
    colours = ("[windows[1].strip.viewport().grab().toImage().pixelColor(windows[1].strip.visualItemRect(windows[1].strip.item(i)).topLeft() "
               "+ QtCore.QPoint(6, 60)).name() for i in range(3)]")
    first, second, shown = person.does(colours)
    assert first == second != shown
