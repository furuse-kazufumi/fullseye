"""The row of small pictures is as high as its longest label, not higher; nothing of a label is lost."""
import numpy as np
import pytest
from test_windows_134_2026_12_25 import Person, person  # noqa: F401

import fullseye_view as view
from test_view_buttons_side_2026_12_27 import pick

FACTS = ("(lambda s: [s.lines, s.gridSize().height(), s.height(), s.width(), s.fontMetrics().lineSpacing(), [s.item(i).text() for i in range(s.count())], "
         "[s.visualItemRect(s.item(i)).height() for i in range(s.count())]])(windows[1].strip)")
LONG = "a very long name of a step a=0.5 b=0.%d"


def show(label, n=0):
    view.show(np.full((200, 300), 40 * n % 255, np.uint8), label)


@pytest.mark.parametrize("side", ["bottom", "left"])
def test_as_high_as_the_longest_label(person, side):  # noqa: F811
    show("one", 1)
    person.does("[windows[1].resize(900, 700)] and None")
    pick(person, "list " + side)
    show("two", 2)
    lines, one, high, wide, line, texts, rects = person.does(FACTS)
    assert (lines, texts) == (1, ["one", "two"]) and one == 46 + line + 14 and (high == one + 4 if side == "bottom" else wide < high)
    show(LONG % 2, 3)
    show(LONG % 8, 4)
    lines, two, high, _, _, texts, rects = person.does(FACTS)
    assert lines == 2 and two == one + line and len(set(rects)) == 1 and (side == "left" or high == two + 4)
    assert texts[2] != texts[3] and [t[-5:] for t in texts[2:]] == ["b=0.2", "b=0.8"]              # the ends that tell them apart are there
    show("three", 5)
    assert person.does(FACTS)[:2] == [2, two]                    # it does not jump back
    person.does("[windows[1].strip.add_result(QtGui.QIcon(), 'timed', '12 ms'), windows[1].strip.add_result(QtGui.QIcon(), %r, '12 ms')] and None" % (LONG % 3))
    lines, three, *_, texts, _ = person.does(FACTS)
    assert lines == 3 and three == two + line and texts[-1].endswith("b=0.3\n12 ms")
    assert person.does("(lambda s: [s.clear(), s.add_result(QtGui.QIcon(), 'new'), s.lines, s.gridSize().height()][2:])(windows[1].strip)") == [1, one]


def test_without_a_label_there_is_no_room_for_one(person):  # noqa: F811
    view.show(np.zeros((32, 32)))
    view.show(np.ones((32, 32)) * np.linspace(0, 1, 32))
    lines, one, _, _, line, texts, rects = person.does(FACTS)
    assert texts == ["", ""] and (lines, one) == (0, 46 + 14), texts
    person.does("windows[1].strip.add_result(QtGui.QIcon(), '', '12 ms')")
    assert person.does(FACTS)[:2] == [1, 46 + 14 + line]


def test_a_small_picture_fits_before_and_after_the_list_comes(person):  # noqa: F811
    """32 x 32, much enlarged: whole in the window with one result (no list), when the second one brings the list, and on every side."""
    state = "(lambda c: [c.mode, round(c.scale_now() * 32, 1) if hasattr(c, 'scale_now') else round(c.transform().m11() * 32, 1), c.viewport().width(), c.viewport().height()])(windows[1].pane.canvas)"
    view.show(np.random.default_rng(0).random((32, 32)))
    assert person.does("windows[1].shelf.isVisible()") is False
    for step in ("one", "two", "top", "left", "bottom"):
        if step == "two":
            view.show(np.random.default_rng(1).random((32, 32)), LONG % 1)
            assert person.does("windows[1].shelf.isVisible()") is True
        elif step != "one":
            pick(person, "list " + step)
        for size in ((888, 794), (500, 700)):
            person.does("[windows[1].resize(%d, %d), QtWidgets.QApplication.processEvents()] and None" % size)
            mode, side, wide, high = person.does(state)
            assert mode == "fit" and side <= min(wide, high) + 1 and side >= 0.8 * min(wide, high), (step, size, side, wide, high)
