"""The menu behind the three lines: everything a window can do, from the same actions as the buttons and the right mouse button."""
import numpy as np
import pytest
from test_windows_134_2026_12_25 import person, picture  # noqa: F401

import fullseye_view as view
import fullseye_view_widget as widget

OPEN = "(windows[1].open_menu(), [[a.text(), [b.text() for b in a.menu().actions() if not b.isSeparator()] if a.menu() else None] for a in windows[1].menu.actions() if not a.isSeparator()])[1]"
CHECK = """(lambda w: [[a.text() for a in [*w.pane.tool_actions(), *(w.pane.select_actions() if hasattr(w.pane, 'select_actions') else []), *w.pane.menu_actions()]
    if a is not None and not a.isSeparator() and a.text() not in [x.text() for _, part in w.sections() for x in part if x is not None]],
    max([1] + [2 if a.menu() else 1 for _, part in w.sections() for a in part if a is not None])])(windows[1])""".replace("\n", " ")


def label():
    labels = np.zeros((90, 120), np.int32)
    labels[10:40, 10:40], labels[50:80, 60:100] = 1, 2
    return labels


KINDS = {"picture": lambda: view.show(picture()), "features": lambda: view.show(label(), kind="features"), "chart": lambda: view.show(picture(), kind="histogram"),
         "text": lambda: view.show("# A text", kind="text"), "3d": lambda: view.show(np.random.default_rng(0).random((60, 3)), kind="points")}


@pytest.mark.parametrize("kind", list(KINDS))
def test_every_window_has_the_same_first_button_and_a_complete_menu(person, kind):
    KINDS[kind]()
    assert person.does("[windows[1].main.isVisible(), windows[1].main.x(), windows[1].main.findChildren(QtWidgets.QToolButton)[0].accessibleName()]") == [True, 3, "Menu"]
    missing, depth = person.does(CHECK)
    assert missing == [] and depth <= 2
    parts = person.does(OPEN)
    names = [name for name, _ in parts]
    assert "Copy and save" in names and names[-4:] == ["Window", "What you can do", "Ask an AI…", "Suggestion box…"]
    assert "Close" in dict(parts)["Window"] and all(inside is None or inside for _, inside in parts)
    assert ("Select" in names) == (kind in ("features", "picture"))                         # nothing that this window cannot do
    if kind == "features":
        assert {"Select", "Table", "View"} <= set(names) and any("Numbers in the picture" in a for a in dict(parts)["View"])


def test_f10_arrows_enter_and_escape(person):
    view.show(picture())
    person.does("(windows[1].activateWindow(), QtTest.QTest.keyClick(windows[1], QtCore.Qt.Key.Key_F10)) and None")
    assert person.does("[windows[1].menu.isVisible(), windows[1].menu.activeAction().text()]") == [True, "View"]
    person.does("QtTest.QTest.keyClick(windows[1].menu, QtCore.Qt.Key.Key_Down)")
    assert person.does("windows[1].menu.activeAction().text()") == "Select"
    person.does("QtTest.QTest.keyClick(windows[1].menu, QtCore.Qt.Key.Key_Escape)")
    assert person.does("[w.isVisible() for w in windows[1].findChildren(QtWidgets.QMenu)]") in ([], [False])
    person.does("windows[1].show_keys()")
    assert person.does("windows[1].sheet.isVisible() and any('F10' == entry[2] for entry in windows[1].sheet.entries)")


def test_a_narrow_window_keeps_the_menu_and_the_tool_in_use(person):
    view.show(label(), kind="features")
    person.does("windows[1].choices['buttons', 'top'].trigger()")
    view.windows("do", "W1", what="tool frame")
    seen = ("[windows[1].resize(%d, 400), QtWidgets.QApplication.processEvents(), windows[1].main.isVisible(), [b.defaultAction().text() for b in "
            "windows[1].selectors.findChildren(QtWidgets.QToolButton) if b.isVisible()]][2:]")
    assert len(person.does(seen % 900)[1]) == 5
    menu, tools = person.does(seen % 330)
    assert menu and tools == ["Select regions with a rectangle"]
    view.windows("do", "W1", what="tool pick")
    assert person.does(seen % 330)[1] == ["Select regions by a click"] == person.does(seen % 331)[1]


def test_the_words_exist_in_every_language():
    import fullseye_view_service as service
    for text in ("Menu", "Select", "Copy and save", "More", "Arrange the windows side by side", *service.OWN.values()):
        assert len(widget._WORDS[text]) == 6 and all(widget._WORDS[text])
