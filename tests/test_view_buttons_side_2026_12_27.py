"""The row of buttons of a window: on the side where the picture is seen larger, where the person wants it, and hidden when wished."""
import json

import numpy as np
import pytest
from test_windows_134_2026_12_25 import Person, person  # noqa: F401

import fullseye_view as view
import fullseye_view_kinds as kinds
import fullseye_view_tools as rows
import fullseye_view_widget as widget

WAIT = "QtTest.QTest.qWait(%d)"
STATE = "[windows[1].side, windows[1].hides, windows[1].bar.isVisible(), windows[1].row.trace.isVisible(), windows[1].signs.isVisible()]"
SEEN = ("(lambda c: [c.pixel_scale(), *c.mapToScene(c.viewport().mapFromGlobal(windows[1].mapToGlobal(QtCore.QPoint(260, 200)))).toTuple(), "
        "c.viewport().width(), c.viewport().height()])(windows[1].pane.canvas)")


def picture(height, width):
    return np.random.default_rng(0).integers(0, 255, (height, width), np.uint8)


def size(person, width, height):  # noqa: F811
    person.does("[windows[1].resize(%d, %d), %s] and None" % (width, height, WAIT % 30))


def pick(person, *names):  # noqa: F811
    person.does("[[windows[1].choices[tuple(n.split()) if ' ' in n else ('buttons', n)].trigger() for n in %r], %s] and None" % (names, WAIT % 30))


def mouse(person, x, y, wait=250):  # noqa: F811
    person.does("[QtGui.QCursor.setPos(windows[1].mapToGlobal(QtCore.QPoint(%d, %d))), %s] and None" % (x, y, WAIT % wait))


# --------------------------------------------------------------------------- #
# the rule
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("room, shown, side", [
    ((900, 400), (900, 300), "top"), ((900, 400), (300, 900), "left"), ((600, 600), (900, 300), "top"), ((600, 600), (300, 900), "left"),
    ((400, 800), (900, 300), "top"), ((400, 800), (300, 900), "left"), ((900, 200), (900, 300), "left"), ((200, 900), (300, 900), "top")])
def test_the_side_on_which_the_picture_is_larger(room, shown, side):
    scale = {"top": min(room[0] / shown[0], (room[1] - 30) / shown[1]), "left": min((room[0] - 34) / shown[0], room[1] / shown[1])}
    assert max(scale, key=scale.get) == side
    for now in ("top", "left", "bottom", "right"):
        assert rows.side("auto", "picture", room, (*shown, 0, 0), 30, 34, now) == side


def test_the_buttons_do_not_jump_at_the_limit():
    for shown in ((400, 300, 0, 0), (500, 600, 0, 0), (700, 400, 0, 0), (640, 480, 86, 40)):
        up, down, now = [], [], "top"
        for width in [*range(200, 1400), *range(1400, 199, -1)]:
            new = rows.side("auto", "picture", (width, 500), shown, 30, 34, now)
            if new != now:
                (up if new == "left" else down).append(width)
            now = new
        assert len(up) == len(down) == 1 and up[0] > down[0], (shown, up, down)
        for width in range(down[0] + 1, up[0]):                  # between them nothing changes, whatever it was
            assert [rows.side("auto", "picture", (width, 500), shown, 30, 34, now) for now in ("top", "left")] == ["top", "left"]


def test_other_kinds_follow_the_rule_of_studio():
    import studio_panels
    for kind in ("text", "3d", "features"):
        for width in range(100, 1500, 50):
            for now in ("top", "left"):
                assert rows.side("auto", kind, (width, 400), None, 30, 34, now) == studio_panels.strip_side(width, 400, now)


def test_every_kind_has_its_rule():
    from PySide6 import QtCore, QtGui, QtWidgets
    assert set(rows.RULES) == set(kinds.KINDS)
    for kind, rule in rows.RULES.items():
        module = __import__(kinds.KINDS[kind].pane)
        pane = (getattr(module, kind + "_pane", None) or module.pane_class)(QtWidgets, QtGui, QtCore)
        assert hasattr(pane, "shown") is (rule == "picture"), kind


def test_a_choice_wins_and_nonsense_in_the_file_does_not(tmp_path, monkeypatch):
    for side in rows.SIDES[1:]:
        assert rows.side(side, "picture", (900, 300), (900, 300, 0, 0), 30, 34, "top") == side
    monkeypatch.setenv("FULLSEYE_WINDOWS", str(tmp_path / "windows.json"))
    assert rows.chosen()["buttons"] == {"side": "auto", "show": "always"}
    for text in ("{", "[]", '{"buttons": 3}', '{"buttons": {"side": "middle", "show": []}}'):
        (tmp_path / "windows.json").write_text(text)
        assert rows.chosen()["buttons"] == {"side": "auto", "show": "always"}


# --------------------------------------------------------------------------- #
# in the window
# --------------------------------------------------------------------------- #
def test_the_row_turns_with_the_window_and_with_the_picture(person):  # noqa: F811
    view.show(picture(300, 900))
    for width, height in ((900, 480), (600, 600), (420, 800)):
        size(person, width, height)
        assert person.does(STATE) == ["top", False, True, False, False]
    view.show(picture(900, 300))                                 # another picture in the same window
    assert person.does("windows[1].side") == "left"
    for width, height in ((900, 480), (600, 600), (420, 800)):
        size(person, width, height)
        assert person.does("windows[1].side") == "left"
        bar, pane = person.does("[windows[1].bar.geometry().getRect(), windows[1].pane.geometry().getRect()]")
        assert bar[:2] == [0, 0] and pane[0] == bar[2] and pane[1] == 0 and pane[3] == bar[3]
        boxes = person.does("[[b.mapTo(windows[1].bar, QtCore.QPoint(0, 0)).y(), b.height(), b.mapTo(windows[1].bar, QtCore.QPoint(0, 0)).x(), b.width()] "
                            "for b in windows[1].bar.findChildren(QtWidgets.QToolButton) if b.isVisible()]")
        boxes.sort()
        assert len(boxes) == 9 and boxes[0][0] <= 4              # the eye is there, too; the menu in the corner; nothing folded, nothing on top of another one
        assert all(a[0] + a[1] <= b[0] for a, b in zip(boxes, boxes[1:])) and boxes[-1][0] + boxes[-1][1] <= bar[3]
        assert len(boxes) == 9
        assert all(x >= 0 and x + wide <= bar[2] for _, _, x, wide in boxes)
    fits = "[[b.text(), b.fontMetrics().horizontalAdvance(b.text()) <= b.width() - 4] for b in windows[1].switches.findChildren(QtWidgets.QToolButton)]"
    assert person.does(fits)[1:] == [["Pin", True], ["Front", True]]
    size(person, 420, 200)                                       # too low for a column: buttons are folded away, the menu and the switches stay
    pick(person, "left")
    assert person.does("[windows[1].main.isVisible() or windows[1].bar.height() < 110, windows[1].switches.isVisible()]") == [True, True]


@pytest.mark.parametrize("side", ["top", "bottom", "left", "right"])
def test_the_person_chooses_a_side_for_all_windows(person, side):  # noqa: F811
    view.show(picture(300, 300))
    view.show(picture(300, 900), window="second")
    pick(person, side)
    assert person.does("[w.side for w in windows.values()]") == [side, side]
    bar, pane, stage = person.does("[w.geometry().getRect() for w in (windows[1].bar, windows[1].pane, windows[1].stage)]")
    ends = {"top": bar[1] == 0, "bottom": bar[1] + bar[3] == stage[3], "left": bar[0] == 0, "right": bar[0] + bar[2] == stage[2]}
    assert ends[side] and person.does("windows[1].bar.geometry().intersects(windows[1].pane.geometry())") is False
    assert person.does("windows[1].stage.geometry().bottom() < windows[1].line.parentWidget().geometry().top()")
    view.show(picture(900, 300), window="third")
    assert person.does("windows[3].side") == side
    pick(person, "auto")
    assert set(person.does("[w.side for w in windows.values()]")) <= {"top", "left"}


def test_a_closer_look_is_not_moved(person):  # noqa: F811
    view.show(picture(900, 900))
    size(person, 420, 800)
    assert person.does("windows[1].side") == "top"
    view.windows("zoom", "W1", zoom=3)
    before = person.does(SEEN)
    size(person, 900, 500)                                       # with the whole picture in sight the row would go to the left
    assert person.does("windows[1].side") == "top" and person.does(SEEN)[0] == before[0]
    before = person.does(SEEN)
    for side in ("left", "right", "bottom", "top"):              # a choice of the person: the same pixel stays at the same place of the screen
        pick(person, side)
        now = person.does(SEEN)
        assert person.does("windows[1].side") == side and now[0] == before[0] and np.allclose(now[1:3], before[1:3], atol=0.7), side
    pick(person, "auto")
    assert person.does("windows[1].side") == "top"
    view.windows("zoom", "W1", zoom="fit")
    assert person.does("windows[1].side") == "left"


def test_hidden_buttons_come_at_their_edge_and_move_nothing(person):  # noqa: F811
    view.show(picture(300, 400))
    size(person, 520, 500)
    mouse(person, 260, 200)
    pick(person, "top", "near")
    assert person.does(STATE) == ["top", True, True, True, False]        # seen for a moment
    mouse(person, 261, 200, 2700)
    assert person.does(STATE) == ["top", True, False, True, False]
    for side, at in (("top", (260, 5)), ("bottom", (260, None)), ("left", (5, 200)), ("right", (514, 200))):
        pick(person, side)
        person.does(WAIT % 700 + " and None")
        assert person.does(STATE)[:4] == [side, True, False, True]
        before, bottom = person.does("[%s, windows[1].stage.height()]" % SEEN)
        x, y = at[0], bottom - 5 if at[1] is None else at[1]
        mouse(person, x, y)
        assert person.does("windows[1].bar.isVisible()") is True, side
        assert person.does(SEEN) == before
        person.does(WAIT % 900 + " and None")                    # the mouse stays there, and so do they
        assert person.does("windows[1].bar.isVisible()") is True
        mouse(person, 260, 200, 200)
        assert person.does("windows[1].bar.isVisible()") is True          # they wait a little
        mouse(person, 261, 200, 700)
        assert person.does("windows[1].bar.isVisible()") is False and person.does(SEEN) == before
    pick(person, "always")
    assert person.does(STATE) == ["right", False, True, False, False]


def test_nothing_comes_out_while_the_mouse_is_held(person):  # noqa: F811
    view.show(picture(300, 400))
    size(person, 520, 500)
    mouse(person, 260, 200)
    pick(person, "top", "near")
    person.does(WAIT % 2700 + " and None")
    go = "[QtTest.QTest.%s(windows[1].windowHandle(), %sQtCore.QPoint(%d, %d)), QtTest.QTest.qWait(40), windows[1].bar.isVisible()][-1]"
    left = "QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.ShiftModifier, "
    assert person.does(go % ("mousePress", left, 200, 200)) is False
    for y in (150, 60, 20, 5):
        assert person.does(go % ("mouseMove", "", 100, y)) is False, y
    assert person.does(go % ("mouseRelease", left, 100, 5)) in (True, False)
    assert view.windows()["windows"][0]["marked"]["area"][2] > 2          # the rectangle was drawn to its end


def test_keyboard_touch_and_menus_keep_them_out(person):  # noqa: F811
    view.show(picture(300, 400))
    size(person, 520, 500)
    mouse(person, 260, 200)
    pick(person, "top", "near")
    person.does(WAIT % 2700 + " and None")
    person.does("[windows[1].activateWindow(), windows[1].pane.setFocus()] and None")
    key = "[QtTest.QTest.keyClick(windows[1].windowHandle(), QtCore.Qt.Key.%s%s), QtTest.QTest.qWait(%d), windows[1].bar.isVisible(), windows[1].bar.isAncestorOf(windows[1].focusWidget())][-2:]"
    for _ in range(4):
        there = person.does(key % ("Key_Tab", "", 900))
        if there == [True, True]:
            break
    assert there == [True, True]                                 # the keyboard is there: they stay
    names = [person.does("windows[1].focusWidget().accessibleName()")]
    for _ in range(4):
        person.does(key % ("Key_Tab", "", 10))
        names.append(person.does("windows[1].focusWidget().accessibleName()"))
    assert names == ["Menu", "Fit to window", "Actual size (1:1)", "Copy only the original picture", "Save only the original picture…"]
    assert person.does(key % ("Key_Escape", "", 900)) == [False, False]
    person.does("[windows[1].open_menu(), %s] and None" % (WAIT % 1200))
    assert person.does("[windows[1].menu.isVisible(), windows[1].bar.isVisible()]") == [True, True]
    person.does("[windows[1].menu.close(), %s] and None" % (WAIT % 1300))
    assert person.does("windows[1].bar.isVisible()") is False
    person.does("[(lambda t: [t.press(0, QtCore.QPoint(200, 200)), t.commit(), t.release(0, QtCore.QPoint(200, 200)), t.commit()])"
                "(QtTest.QTest.touchEvent(windows[1].windowHandle(), QtTest.QTest.createTouchDevice(), False)), %s] and None" % (WAIT % 900))
    assert person.does("windows[1].bar.isVisible()") is True     # one touch brings them, for longer than the mouse


def test_the_pin_of_the_window_is_still_seen(person):  # noqa: F811
    view.show(picture(300, 400))
    mouse(person, 260, 200)
    pick(person, "top", "near")
    person.does("windows[1].pin.setChecked(True)")
    assert person.does(STATE)[-1] is False                       # the buttons themselves are out
    person.does(WAIT % 2700 + " and None")
    one = person.does("windows[1].signs.isVisible() and windows[1].signs.width()")
    person.does("windows[1].always_front.setChecked(True)")
    assert one and person.does("windows[1].signs.width()") > one
    person.does("[windows[1].pin.setChecked(False), windows[1].always_front.setChecked(False)] and None")
    assert person.does(STATE)[-1] is False


def test_one_choice_in_all_menus(person, tmp_path):  # noqa: F811
    view.show(picture(300, 400))
    names = ["Buttons: automatic side", "Buttons: on top", "Buttons: at the bottom", "Buttons: at the left", "Buttons: at the right",
             "Always show the buttons", "Hide the buttons (they come at the edge)"]
    texts = "[a.text() for a in %s if not a.isSeparator()]"
    person.does("windows[1].open_menu()")
    assert person.does(texts % "windows[1].menu.actions()[0].menu().actions()")[-14:-7] == names
    person.does("[windows[1].menu.close(), windows[1].menu_at(QtCore.QPoint(50, 50))] and None")
    assert person.does(texts % "windows[1].menu.actions()")[-2:] == ["Buttons", "Small pictures"]
    assert person.does(texts % "windows[1].menu.actions()[-2].menu().actions()") == names
    person.does("windows[1].menu.close()")
    ask = ("[windows[1].main.setFocus(), QtWidgets.QApplication.sendEvent(%s, QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Reason.%s, QtCore.QPoint(2, 2), "
           "windows[1].mapToGlobal(QtCore.QPoint(2, 2)))), windows[1].menu.isVisible()][-1]")
    for part, why in (("windows[1].bar", "Mouse"), ("windows[1].tools.findChildren(QtWidgets.QToolButton)[0]", "Keyboard"), ("windows[1].row.trace", "Mouse")):
        assert person.does(ask % (part, why)) is True
        assert person.does(texts % "windows[1].menu.actions()") == names
        person.does("windows[1].menu.close()")
    pick(person, "bottom")
    assert person.does("[a.text() for a in windows[1].row_actions() if a.isChecked()]") == [names[2], names[5]]
    tip = "[windows[1].keep_row.toolTip(), QtTest.QTest.mouseClick(windows[1].keeper.findChildren(QtWidgets.QToolButton)[0], QtCore.Qt.MouseButton.LeftButton)][0]"
    assert person.does(tip) == names[6]                          # the small button says what it will do
    assert person.does("[a.text() for a in windows[1].row_actions() if a.isChecked()]") == [names[2], names[6]]
    assert person.does(tip) == names[5] and person.does("windows[1].hides") is False


def test_hidden_buttons_cover_no_bar_of_the_pane(person):  # noqa: F811
    view.show(picture(900, 900))
    size(person, 520, 500)
    view.windows("zoom", "W1", zoom=4)
    for side in ("right", "bottom"):
        pick(person, side, "near")
        person.does("windows[1].row.come()")
        assert person.does("[windows[1].bar.isVisible(), [windows[1].bar.geometry().intersects(QtCore.QRect(b.mapTo(windows[1].stage, QtCore.QPoint(0, 0)), b.size())) "
                           "for b in windows[1].pane.findChildren(QtWidgets.QScrollBar) if b.isVisible()]]") == [True, [False, False]]
    label = np.zeros((90, 120), np.int32)
    label[10:40, 10:40] = 1
    view.show(label, kind="features", window="W1")
    for side in rows.SIDES[1:]:
        pick(person, side)
        person.does("windows[1].row.come()")
        assert person.does("windows[1].bar.geometry().intersects(QtCore.QRect(windows[1].pane.bar.mapTo(windows[1].stage, QtCore.QPoint(0, 0)), windows[1].pane.bar.size()))") is False


KINDS = {"features": lambda: view.show(np.eye(60, dtype=np.int32), kind="features"), "chart": lambda: view.show(picture(60, 60), kind="histogram"),
         "text": lambda: view.show("# A text", kind="text"), "table": lambda: view.show([["a", "b"], [1, 2]], kind="table"),
         "3d": lambda: view.show(np.random.default_rng(0).random((60, 3)), kind="points"),
         "video": lambda: view.show(np.zeros((4, 60, 300, 3), np.uint8), kind="video")}


@pytest.mark.parametrize("kind", list(KINDS))
def test_every_kind_turns_and_hides_in_the_same_way(person, kind):  # noqa: F811
    KINDS[kind]()
    for width, height, side in ((560, 620, "top"), (1300, 460, "left")):
        size(person, width, height)
        assert person.does("windows[1].side") == side, kind
    if kind == "video":
        view.show(np.zeros((4, 60, 500, 3), np.uint8), kind="video")
        size(person, 700, 700)
        assert person.does("windows[1].side") == "top"
    mouse(person, 500, 200)
    pick(person, "top", "near")
    before = person.does("[QtTest.QTest.qWait(2700), windows[1].pane.geometry().getRect(), windows[1].bar.isVisible()][1:]")
    mouse(person, 500, 3)
    assert before[1] is False and person.does("[windows[1].pane.geometry().getRect(), windows[1].bar.isVisible()]") == [before[0], True]


def test_the_choice_is_remembered(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtWidgets")
    file = tmp_path / "windows.json"
    file.write_text('{"features": {"columns": ["area"]}}')
    monkeypatch.setenv("FULLSEYE_WINDOWS", str(file))
    for expected in ("auto", "right"):
        one = Person()
        try:
            view.show(picture(300, 900))
            if expected == "auto":
                pick(one, "right", "near")
            else:
                assert one.does(STATE)[:3] == ["right", True, True]       # seen for a moment in a new window
        finally:
            one.does("windows[1].close()")
            one.close()
    assert json.loads(file.read_text("utf-8")) == {"features": {"columns": ["area"]}, "buttons": {"side": "right", "show": "near"}}


def test_the_words_exist_in_every_language():
    for text in ("View", "Window", "Buttons", "Buttons: automatic side", "Buttons: on top", "Buttons: at the bottom", "Buttons: at the left", "Buttons: at the right",
                 "Always show the buttons", "Hide the buttons (they come at the edge)", "Go to the buttons"):
        assert len(widget._WORDS[text]) == 6 and all(widget._WORDS[text])


def test_picking_at_the_edge_is_not_disturbed(person):  # noqa: F811
    view.show(picture(300, 400))
    size(person, 520, 500)
    mouse(person, 260, 200)
    pick(person, "top", "near")
    person.does(WAIT % 2700 + " and None")
    seen = "windows[1].bar.isVisible()"
    step = "QtTest.QTest.mouseMove(windows[1].windowHandle(), QtCore.QPoint(260, %d)), QtTest.QTest.qWait(%d), "
    assert person.does("[" + step % (8, 40) + step % (200, 300) + seen + "][-1]") is False      # only passing
    move = ("[QtWidgets.QApplication.sendEvent(windows[1].windowHandle(), QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, QtCore.QPointF(200, 8), QtCore.QPointF(200, 8), "
            "QtCore.Qt.MouseButton.NoButton, QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.%s)), QtTest.QTest.qWait(300), " + seen + "][-1]")
    assert person.does(move % "ControlModifier") is False and person.does(move % "ShiftModifier") is False
    click = "[QtTest.QTest.mouseClick(windows[1].windowHandle(), QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, QtCore.QPoint(200, 9)), QtTest.QTest.qWait(300)] and None"
    person.does(click)
    assert person.does(seen) is False and person.does(move % "NoModifier") is False      # the next region at the edge
    person.does("[" + step % (200, 60) + "None][-1]")
    assert person.does(move % "NoModifier") is True              # the mouse was away: the edge works again
