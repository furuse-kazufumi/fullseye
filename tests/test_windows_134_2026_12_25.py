# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What the author asked after trying the image windows of 1.3.3 (2026-12-25): "The cross stays where I clicked, what is it for?" and
"Where are the pins?".

* A pinned window takes new pictures, but no call moves or closes it; only the person takes the pin out or closes it.
* "Always in front" is a switch that never takes the keyboard.
* The mark says what it is, and goes away by a click on it, Esc or Shift + click, also on a picture that is shown reduced.
* A new window covers no other one, and a window that the person has placed is not moved for it.
* A number that was counted stands in the window.

The person is played by a timer inside the real viewer process: it clicks on the real buttons (platform "offscreen").
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from types import SimpleNamespace

import numpy as np
import pytest

import fullseye_view as view
import fullseye_view_owner as owners
import fullseye_view_place as places
import fullseye_view_service as service
import fullseye_view_source as source
import fullseye_view_widget as widget
from test_show_2026_12_25 import _FLAGS, Desk, mcp, picture, wait_until  # noqa: F401 - fixture
from test_show_review_2026_12_25 import _mouse, pane  # noqa: F401 - fixture

_VIEWER = """if 1:
    import json, os, signal, sys, tempfile, time
    import fullseye_view_service as service
    from PySide6 import QtCore, QtGui, QtTest, QtWidgets
    service.STAY_SECONDS = 4                                     # a slow PC: it must not end before the first window comes
    owner = json.loads(os.environ["FULLSEYE_TEST_OWNER"])
    note = os.path.join(tempfile.gettempdir(), "person.")
    run = QtWidgets.QApplication.exec
    def text(path):
        with open(path, encoding="utf-8") as file:
            return file.read()
    def insist(action, *paths):                                  # Windows refuses it for a moment while a virus scanner holds the file
        for _ in range(100):
            try:
                return action(*paths)
            except PermissionError:
                time.sleep(0.05)
        return action(*paths)
    def look():
        if os.path.exists(note + "do"):
            code = insist(text, note + "do")
            insist(os.unlink, note + "do")
            windows = {w.number: w for w in QtWidgets.QApplication.topLevelWidgets() if getattr(w, "number", 0)}
            def click(number, name):
                window = windows[number]
                button = next(b for b in window.switches.findChildren(QtWidgets.QToolButton) if b.defaultAction() is getattr(window, name))
                QtTest.QTest.mouseClick(button, QtCore.Qt.MouseButton.LeftButton)
            try:
                answer = eval(code, dict(globals(), windows=windows, click=click))
            except Exception as exc:
                answer = "%s: %s" % (type(exc).__name__, exc)
            with open(note + "new", "w", encoding="utf-8") as file:
                json.dump(answer, file)
            insist(os.replace, note + "new", note + "done")
    def main_loop(*_):
        timer = QtCore.QTimer(interval=20)
        timer.timeout.connect(look)
        timer.start()
        watch = QtCore.QTimer(interval=1000)                     # a test run that was killed leaves nothing behind, also no pinned window
        # not os._exit: on Windows that still runs the end of every library, and there Qt can wait for ever for a timer thread that is gone
        watch.timeout.connect(lambda: service.owners.alive(owner) or os.kill(os.getpid(), getattr(signal, "SIGKILL", signal.SIGTERM)))
        watch.start()
        return run()
    QtWidgets.QApplication.exec = main_loop
    sys.exit(service.main())"""


class Person(Desk):
    """A desk with somebody at it: ``does(expression)`` runs inside the viewer process."""

    def __init__(self):
        super().__init__()
        self.viewer = subprocess.Popen([sys.executable, "-c", _VIEWER, view.endpoint()],
                                       env={**view._environment(), "FULLSEYE_TEST_OWNER": json.dumps(owners.myself())},
                                       stderr=subprocess.DEVNULL, **_FLAGS)
        self.watched(self.viewer)
        assert wait_until(self.runs, 60)

    @staticmethod
    def renamed(old, new):
        """Windows refuses it for a moment while a virus scanner still holds the file before."""
        try:
            os.replace(old, new)
        except PermissionError:
            return False
        return True

    @staticmethod
    def removed(path):
        """The same for deleting."""
        try:
            os.unlink(path)
        except PermissionError:
            return False
        return True

    @staticmethod
    def read(path):
        """The same for reading: ``[answer]``, or ``None`` while it is refused."""
        try:
            with open(path, encoding="utf-8") as file:
                return [json.load(file)]
        except PermissionError:
            return None

    def does(self, code):
        done = os.path.join(self.folder, "person.done")
        with open(done[:-4] + "tmp", "w", encoding="utf-8") as file:
            file.write(code)
        assert wait_until(lambda: self.renamed(done[:-4] + "tmp", done[:-4] + "do"))
        assert wait_until(lambda: os.path.exists(done)), code
        found = []
        assert wait_until(lambda: found.extend(self.read(done) or []) or found), code
        answer = found[0]
        assert wait_until(lambda: self.removed(done))
        assert not (isinstance(answer, str) and "Error:" in answer), answer
        return answer


@pytest.fixture
def person():
    pytest.importorskip("PySide6.QtWidgets")
    one = Person()
    try:
        yield one
        for facts in view.windows()["windows"] if one.viewer.poll() is None else ():
            one.does("windows[%s].close()" % facts["window"][1:])
    finally:
        gone, left = one.close()
        if not gone:
            one.viewer.kill()
    assert gone and left == [], left


def rects(answer=None):
    return {w["name"]: w["place"] for w in (answer or view.windows())["windows"]}


def covered(places_by_name):
    """Pairs of windows of which one covers the other."""
    def overlap(a, b):
        return all(min(a[i] + a[i + 2], b[i] + b[i + 2]) > max(a[i], b[i]) for i in (0, 1))
    names = sorted(places_by_name)
    return [(a, b) for i, a in enumerate(names) for b in names[i + 1:] if overlap(places_by_name[a], places_by_name[b])]


# --------------------------------------------------------------------------- #
# 1. the pin
# --------------------------------------------------------------------------- #
def test_a_pinned_window_takes_pictures_but_is_neither_moved_nor_closed(person):
    view.show(picture(), "first", place=(0, 0, 380, 320))
    person.does("click(1, 'pin')")
    assert view.windows()["windows"][0]["pinned"] is True and "\nW1.pinned=yes" in str(view.windows())
    before = rects()["main"]

    answer = view.show(picture(1), "second", zoom=4)             # picture, title and zoom are new, the place is the same
    facts = answer["windows"][0]
    assert answer["window"] == "W1" and not answer["new_window"] and "left_pinned" not in answer
    assert (facts["shows"], facts["zoom"], facts["place"]) == ("second", 4, before) and np.array_equal(view.windows("W1"), picture(1))
    course = view.Steps("steps")
    course.add(picture(), "input")
    course.add(picture(2), "median a=0.2")
    course.add(3.0, "blob_count")
    answer = course.done()
    assert answer["window"] == "W1" and np.array_equal(view.windows("W1"), picture(2))
    assert answer["windows"][0]["number"] == "blob_count = 3" and rects(answer)["main"] == before
    view.windows("close", "number")                              # the number stands in a window of its own too

    for call in (lambda: view.show(picture(3), place="right"), lambda: view.windows("place", "main", "right"),
                 lambda: view.windows("place", "W1", (100, 100, 300, 300)), lambda: view.windows("tile"), lambda: view.windows("tile", ["W1"]),
                 lambda: view.windows("close", "W1"), lambda: view.windows("close", "all")):
        answer = call()
        assert rects(answer) == {"main": before} and answer["left_pinned"] == ["W1: main"], answer
        assert "Neither moved nor closed, because it is pinned: W1: main. Only the person can unpin or close it" in str(answer)
    assert np.array_equal(view.windows("W1"), picture(3))
    assert rects(view.windows("rename", "W1", name="kept")) == {"kept": before}

    person.does("windows[1].setGeometry(20, 30, 420, 340)")      # the person moves it as before
    mine = rects()["kept"]
    assert mine != before and rects(view.show(picture(), window="W1", place="left")) == {"kept": mine}
    person.does("click(1, 'pin')")                               # and takes the pin out: everything is as before
    assert rects(view.windows("place", "W1", "right"))["kept"] != mine
    assert view.windows("close", "all")["windows"] == []


def test_the_buttons_stand_in_a_row_above_the_picture(person):
    """Tools of the picture at the left, switches of the window at the right; nothing covers the picture."""
    view.show(picture(), place=(0, 0, 500, 400))
    person.does("windows[1].choices['buttons', 'top'].trigger()")
    rows = ("[[w.bar.geometry().getRect(), w.pane.geometry().getRect(), [[b.mapTo(w.bar, b.rect().topLeft()).x(), b.width()] for b in "
            "w.tools.findChildren(QtWidgets.QToolButton) if b.isVisible()], [[b.mapTo(w.bar, b.rect().topLeft()).x(), b.width(), b.isVisible()] "
            "for b in w.switches.findChildren(QtWidgets.QToolButton)[1:]]] for w in [windows[1]]][0]")
    bar, pane, tools, switches = person.does(rows)
    assert bar == [0, 0, pane[2], 30] and pane[1] == 30 and len(tools) == 5
    alone, room, width, words = person.does("[windows[1].help.toolButtonStyle() == QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly, windows[1].help_room, "
                                            "windows[1].help.width(), windows[1].help.fontMetrics().horizontalAdvance(windows[1].help.text())]")
    assert room == width + 2 and (width == 26 if alone else width >= words + 26)      # "?" has its words where the font leaves room for them
    assert [bar[2] - x - width // 2 for x, width, _ in switches] == pytest.approx([119 + room, 59 + room], abs=1)      # then the button of the row itself and "?"
    assert person.does("[b.toolTip() for b in windows[1].switches.findChildren(QtWidgets.QToolButton)]") == [
        "Nothing is laid over this content", "Pin: it stays here until you close it", "Always in front"]
    assert person.does("windows[1].pane.findChildren(QtWidgets.QToolButton) == []") is True
    counts = []
    for size in range(420, 119, -20):                            # narrow: the last tools go, the switches stay
        person.does("[windows[1].setMinimumSize(1, 1), windows[1].resize(%d, 200)] and None" % size)
        bar, pane, tools, switches = person.does(rows)
        assert all(shown and x >= 0 and x + width <= bar[2] for x, width, shown in switches), size
        assert all(x + width < switches[0][0] for x, width in tools) and pane[3] >= 90, size
        counts.append(len(tools))
    assert counts == sorted(counts, reverse=True) and counts[0] == 5 and counts[-1] < 2
    person.does("windows[1].resize(500, 400)")
    assert len(person.does(rows)[2]) == 5


def test_a_switch_says_whether_it_is_on(person):
    """Not by its colour alone: the word ON or OFF, uncut, and another drawing. The button keeps its place and size."""
    view.show(picture(), place=(0, 0, 500, 400))
    person.does("windows[1].choices['buttons', 'top'].trigger()")
    look = ("[[b.text(), list(b.mapTo(windows[1], b.rect().topLeft()).toTuple()), b.width(), b.fontMetrics().horizontalAdvance(b.text()) + 16 + 8 "
            "<= b.width()] for b in windows[1].switches.findChildren(QtWidgets.QToolButton)[1:]]")    # the eye before them has no word
    ink = ("[[[x, y] for x in range(20) for y in range(20) if a.icon().pixmap(QtCore.QSize(20, 20), QtGui.QIcon.Mode.Normal, "
           "QtGui.QIcon.State.%s).toImage().pixelColor(x, y).alpha() > 128] for a in (windows[1].pin, windows[1].always_front)]")
    off = person.does(look)
    assert [b[0] for b in off] == ["Pin", "Top"] and all(b[3] for b in off)
    for on, empty in zip(person.does(ink % "On"), person.does(ink % "Off")):                                   # 20 x 20: another shape
        on, empty = {tuple(p) for p in on}, {tuple(p) for p in empty}
        assert len(on ^ empty) > 0.3 * len(on | empty) > 10
    person.does("click(1, 'pin')")
    assert [b[0] for b in person.does(look)] == ["Pin", "Top"]
    person.does("click(1, 'always_front')")
    on = person.does(look)
    assert [b[0] for b in on] == ["Pin", "Top"] and [b[1:] for b in on] == [b[1:] for b in off]
    assert person.does("[a.text() for a in (windows[1].pin, windows[1].always_front)]") == ["Pin: it stays here until you close it", "Always in front"]
    person.does("click(1, 'pin')")
    assert [b[0] for b in person.does(look)] == ["Pin", "Top"]


def test_the_row_takes_nothing_from_the_picture():
    """A window with room is higher by the row: the picture is as large as in 1.3.3 (which had 140 for everything around it)."""
    screen = {"free": [0, 0, 1920, 1040], "scaling": 1.0}
    for content in ((640, 480), (4000, 3000), (300, 900)):
        room = [v - c for v, c in zip(places.wanted_size(content, screen), (22, 140 + service.BAR))]
        old = min((1920 * 0.46 - 22) / content[0], (1040 * 0.76 - 140) / content[1], 3.0)
        assert min(room[0] / content[0], room[1] / content[1]) == pytest.approx(old, rel=0.01), content
    assert places.CHROME[1] == 140 + service.BAR


def test_a_call_can_pin_but_never_unpin(person, capsys):
    view.show(picture())
    answer = view.windows("pin", "W1")
    assert answer["windows"][0]["pinned"] is True and person.does("windows[1].pin.isChecked()") is True
    assert answer["done"] == "pinned W1: main; only the person can unpin or close it"
    for call in (lambda: view.windows("unpin", "W1"), lambda: view.windows("pin", "W1", on=False)):
        with pytest.raises(ValueError, match="only the person can take the pin out"):
            call()
    assert view.cli_windows(["unpin", "W1"]) != 0 and view.cli_windows(["close", "all"]) == 0
    assert "only the person can take the pin out" in "".join(capsys.readouterr())
    assert view.windows()["windows"][0]["pinned"] is True
    with pytest.raises(ValueError, match="on belongs to"):
        view.windows("close", "W1", on=True)


def test_the_mcp_tool_pins_and_keeps_in_front(person, mcp):  # noqa: F811
    def call(**values):
        return mcp.call("fullseye_windows", **values)[1]
    server = mcp.server
    view.show(picture(), server=server._myself())
    assert "W1.pinned=yes" in call(action="pin", window="W1")
    assert "W1.front=yes" in call(action="front", window="W1", on=True)
    text = call(action="front", window="W1", on=False)
    assert "W1.front" not in text and "W1.pinned=yes" in text
    with pytest.raises(server.ArgError, match="only the person"):
        call(action="pin", window="W1", on=False)
    assert "Only the person can unpin or close it" in call(action="close", window="all")
    view.bye(server._myself())                                   # the server ends (here it is this process): the pinned window stays
    assert not wait_until(lambda: person.does("sorted(windows)") != [1], 2.5)


def test_new_windows_avoid_a_pinned_one(person):
    view.show(picture(), place="right")
    view.windows("pin")
    before = rects()["main"]
    for name, place in (("b", "right"), ("c", None)):            # "right" is taken by the pinned one
        answer = view.show(picture(1), window=name, place=place)
        assert rects(answer)["main"] == before and not covered(rects(answer)), answer
    words = {w["name"]: w.get("word") for w in answer["windows"]}
    assert set(words) == {"main", "b", "c"} and "right" not in (words["b"], words["c"])


def test_the_rest_is_tiled_beside_a_pinned_window(person):
    view.show(picture(), place=(0, 0, 400, 640))
    person.does("click(1, 'pin')")
    for name in ("b", "c"):
        view.show(picture(1), window=name)
    answer = view.windows("tile")
    assert answer["done"] == "2 windows side by side" and rects(answer)["main"] == [0, 0, 400, 640]
    assert not covered(rects(answer)) and min(r[2] * r[3] for r in rects(answer).values()) >= 280 * 200


def test_a_window_does_not_cover_a_pinned_one_that_fills_the_side_of_the_terminal(person, monkeypatch):
    """It then stands over older lines of the terminal, never over the last ones, where the person types."""
    owner = dict(view._owner(), inside=[{"rect": [0, 0, 400, 640]}])
    monkeypatch.setattr(view, "_owner", lambda: owner)
    screens = view.windows()["screens"]
    assert places.with_terminal(screens, (0, 0, 400, 640))[0]["side"] == "over"      # this small screen has no side with room
    monkeypatch.undo()
    screens[0].update(width=3840, height=2064, free=[0, 0, 3840, 2064])
    one = places.with_terminal(screens, (0, 0, 1700, 2064))[0]
    assert (one["side"], one["alone"], one["spare"]) == ("right", [1700, 0, 2140, 2064], [0, 0, 3840, 1651])
    assert places._beside(1, [one["alone"], one["words"], one["spare"]], [one["alone"]]) == [(0, 0, 1700, 1651)]


def test_a_pinned_window_outlives_its_conversation_until_the_person_closes_it(person):
    view.show(picture())
    view.show(picture(1), window="b")
    person.does("click(1, 'pin')")
    person.end(person.owners[0])
    assert wait_until(lambda: person.does("sorted(windows)") == [1])
    person.does("click(1, 'pin')")                               # without the pin it does not vanish under the mouse
    assert not wait_until(lambda: person.does("sorted(windows)") != [1], 2.5)
    person.does("windows[1].close()")
    assert wait_until(lambda: person.viewer.poll() is not None)


def test_the_next_conversation_of_the_same_client_goes_on_with_it(person, monkeypatch):
    view.show(picture(), window="result")
    view.show(picture(1), window="b")
    person.does("click(1, 'pin')")
    title = person.does("windows[1].windowTitle()")
    person.use(person.client())                                  # both run: the second has windows of its own
    assert view.windows()["windows"] == []
    person.end(person.owners[0])
    assert wait_until(lambda: person.does("sorted(windows)") == [1])

    person.use(person.client())
    owner = dict(view._owner(), client="Another program")        # another client does not get it
    with monkeypatch.context() as other:
        other.setattr(view, "_owner", lambda: owner)
        assert view.windows()["windows"] == []
    person.use(person.client())
    assert [(w["window"], w["name"], w.get("pinned")) for w in view.windows()["windows"]] == [("W1", "result", True)]
    assert person.does("windows[1].windowTitle()") == title
    assert view.show(picture(2), window="c")["window"] == "W3"   # the numbers go on
    assert view.show(picture(3), window="result")["window"] == "W1" and np.array_equal(view.windows("W1"), picture(3))
    assert view.windows("close", "all")["left_pinned"] == ["W1: result"]


# --------------------------------------------------------------------------- #
# 2. always in front
# --------------------------------------------------------------------------- #
def test_always_in_front_is_a_switch_of_the_person_and_of_a_call(person):
    view.show(picture())
    flag = "bool(windows[1].windowHandle().flags() & QtCore.Qt.WindowType.WindowStaysOnTopHint)"
    assert person.does(flag) is False and "front" not in view.windows()["windows"][0]
    person.does("click(1, 'always_front')")
    assert person.does(flag) is True and "\nW1.front=yes" in str(view.windows())
    assert view.show(picture(1))["windows"][0]["front"] is True and person.does(flag) is True
    assert view.windows("front")["windows"][0]["front"] is True  # brought to the front once: the switch stays
    assert person.does("windows[1].isVisible()") is True
    person.does("click(1, 'always_front')")
    assert person.does(flag) is False
    answer = view.windows("front", "W1", on=True)
    assert answer["done"] == "W1: main stays always in front" and answer["windows"][0]["front"] is True and person.does(flag) is True
    assert view.cli_windows(["front", "W1", "off"]) == 0 and person.does(flag) is False


def test_in_front_never_takes_the_keyboard_and_no_call_ends_it():
    calls = []
    desktop = object.__new__(service.WindowsDesktop)
    desktop.w = SimpleNamespace(HWND=int)
    desktop.user = SimpleNamespace(SetWindowPos=lambda *a: calls.append((a[1], a[-1])))
    window = SimpleNamespace(winId=lambda: 7, always_front=SimpleNamespace(isChecked=lambda: True))
    desktop.keep_front(window, True)
    desktop.front(window)
    assert [after for after, _ in calls] == [-1, -1]             # still in front of all after "front"
    window.always_front.isChecked = lambda: False
    desktop.keep_front(window, False)
    desktop.front(window)
    assert [after for after, _ in calls[2:]] == [-2, -1, -2]
    assert all(flags & 0x0013 == 0x0013 for _, flags in calls)   # neither moved nor resized nor activated


def _title_desktop(**facts):
    """The Windows side of the title bar with an invented system: what it answers and what it is told."""
    import ctypes
    if os.name != "nt":
        pytest.skip("the title bar is used on Windows only")
    from ctypes import wintypes
    facts = dict(dict(contrast=0, visible=True, iconic=False, refused=0, zoomed=False, dpi=192, before=None, topmost=False), **facts)
    calls = []

    def settings(_, size, space, __):
        ctypes.cast(space, ctypes.POINTER(ctypes.c_uint32))[1] = facts["contrast"]

    def attribute(handle, number, space, size):                  # the buttons of the system: 292 wide, 57 high, at the right
        ctypes.cast(space, ctypes.POINTER(wintypes.RECT))[0] = wintypes.RECT(facts["width"] - 304, 0, facts["width"] - 12, 57)
        return 0
    desktop = object.__new__(service.WindowsDesktop)
    from PySide6 import QtGui
    desktop.QtGui, desktop.c, desktop.w = QtGui, ctypes, wintypes
    desktop._frame = lambda handle: (SimpleNamespace(left=1000, top=100),) * 2
    desktop.user = SimpleNamespace(
        SystemParametersInfoW=settings, IsWindowVisible=lambda h: facts["visible"], IsIconic=lambda h: facts["iconic"],
        IsZoomed=lambda h: facts["zoomed"], GetDpiForWindow=lambda h: facts["dpi"], GetSystemMetricsForDpi=lambda n, dpi: {33: 8, 92: 5}[n],
        GetWindow=SimpleNamespace(), GetWindowLongW=lambda h, n: 8 if facts["topmost"] else 0,
        SetWindowPos=lambda *a: calls.append((a[0], getattr(a[1], "value", a[1]), a[-1])))

    class Before:                                                # GetWindow gets argtypes, so a lambda in a namespace does as well
        def __call__(self, handle, which):
            assert which == 3
            return facts["before"]
    desktop.user.GetWindow = Before()
    desktop.dwm = SimpleNamespace(DwmSetWindowAttribute=lambda *a: facts["refused"], DwmGetWindowAttribute=attribute)
    return desktop, calls


def test_the_title_bar_has_room_or_the_switches_stay_in_the_row():
    pytest.importorskip("PySide6.QtWidgets")
    window = SimpleNamespace(winId=lambda: 7)
    assert _title_desktop(width=1426)[0].title_room(window, 120) == (1000 + 1122 - 240, 100, 240, 57)
    assert _title_desktop(width=1426, zoomed=True)[0].title_room(window, 120) == (1882, 113, 240, 44)       # 13 are off the screen
    assert _title_desktop(width=1426, dpi=96)[0].title_room(window, 120)[2] == 120
    for why in (dict(contrast=1), dict(visible=False), dict(iconic=True), dict(refused=-1), dict(width=700)):
        assert _title_desktop(**dict(dict(width=1426), **why))[0].title_room(window, 120) is None, why


def test_the_switches_in_the_title_bar_change_no_order_and_take_no_keyboard():
    pytest.importorskip("PySide6.QtWidgets")
    over, window, rect = SimpleNamespace(winId=lambda: 8), SimpleNamespace(winId=lambda: 7), (1, 2, 3, 4)
    for facts, after in ((dict(before=8), None), (dict(before=5), 5), (dict(before=None, topmost=True), -1), (dict(before=None), 0)):
        desktop, calls = _title_desktop(width=1426, **facts)
        desktop.lay(over, rect, window)
        (handle, place, flags), = calls
        assert handle == 8 and (place or 0) & 0xFFFFFFFF == (after or 0) & 0xFFFFFFFF, facts
        assert flags & 0x0210 == 0x0210 and bool(flags & 0x0004) is (facts["before"] == 8)       # not activated, owner order as it was


def test_the_same_switches_stand_in_the_title_bar_or_in_the_row(person):
    view.show(picture(), place=(0, 0, 500, 400))
    state = ("(lambda w: [w.over.isVisible(), w.switches.isVisible(), [b.text() for b in w.over.findChildren(QtWidgets.QToolButton)[1:]], "
             "sum(b.isVisible() for b in w.tools.findChildren(QtWidgets.QToolButton))])(windows[1])")
    room = "[setattr(service.QtDesktop, 'title_room', lambda *a: %s), setattr(service.QtDesktop, 'lay', lambda *a: None, ), windows[1].use_title()] and None"
    assert person.does(state) == [False, True, ["Pin", "Top"], 5]
    person.does(room % "(300, 0, 120, 30)")
    assert person.does(state) == [True, False, ["Pin", "Top"], 5]
    person.does("QtTest.QTest.mouseClick(windows[1].over.findChildren(QtWidgets.QToolButton)[1], QtCore.Qt.MouseButton.LeftButton)")
    facts = view.windows()["windows"][0]
    assert facts["pinned"] is True and facts["clicked_last"] is True and person.does(state)[2] == ["Pin", "Top"]
    assert view.windows("close", "all")["left_pinned"] == ["W1: main"]
    person.does("windows[1].resize(200, 300)")
    narrow = person.does(state)[3]
    person.does(room % "None")
    assert person.does(state)[:3] == [False, True, ["Pin", "Top"]] and person.does(state)[3] < narrow
    person.does(room % "(300, 0, 120, 30)")
    person.does("windows[1].close()")
    assert person.does("[w for w in QtWidgets.QApplication.topLevelWidgets() if w.isVisible()] == []") is True


# --------------------------------------------------------------------------- #
# 3. the mark
# --------------------------------------------------------------------------- #
def _click(p, x, y, shift=False):
    _mouse(p, "MouseButtonPress", x, y, shift=shift)
    _mouse(p, "MouseButtonRelease", x, y, buttons="NoButton", shift=shift)


def test_shift_and_click_removes_the_mark_of_a_reduced_picture(pane):  # noqa: F811
    canvas = pane.canvas
    pane.pane.set_content(source.pack(np.zeros((3000, 4000), np.uint8)), 2)
    assert canvas.pixel_scale() < 0.2
    x, y = canvas.viewport().width() // 2, canvas.viewport().height() // 2
    _click(pane, x, y)
    assert len(canvas.mark) == 2
    _click(pane, x + 40, y + 20, shift=True)
    assert canvas.mark is None                                   # 1.3.3 drew a rectangle of 10 x 10 pixels
    _mouse(pane, "MouseButtonPress", x, y, shift=True)
    _mouse(pane, "MouseMove", x + 40, y + 20, button="NoButton", buttons="LeftButton", shift=True)
    _mouse(pane, "MouseButtonRelease", x + 40, y + 20, buttons="NoButton", shift=True)
    assert len(canvas.mark) == 4


def test_a_click_on_the_mark_or_esc_removes_it(pane):  # noqa: F811
    canvas, key = pane.canvas, pane.QtCore.Qt.Key.Key_Escape
    x, y = canvas.viewport().width() // 2, canvas.viewport().height() // 2
    for zoom, aside, stays in ((4, 3, False), (4, 30, True), (60, 0, False)):
        pane.pane.set_view(zoom=zoom)
        canvas.mark = None
        _click(pane, x, y)
        assert len(canvas.mark) == 2
        _click(pane, x + aside, y)
        assert (canvas.mark is not None) is stays, (zoom, aside)
    canvas.mark = (3, 3)
    press = pane.QtGui.QKeyEvent(pane.QtCore.QEvent.Type.KeyPress, key, pane.QtCore.Qt.KeyboardModifier.NoModifier)
    pane.app.sendEvent(canvas, press)
    assert canvas.mark is None and pane.pane.marked() is None


def test_the_window_says_what_the_mark_is_and_here_means_it(person):
    view.show(picture(), zoom=4, place=(0, 0, 600, 600))
    line = "[windows[1].mark_line.isVisible(), windows[1].mark_line.text()]"
    assert person.does(line)[0] is False
    with pytest.raises(ValueError, match="nothing is marked"):
        view.windows("zoom", zoom=8, at="here")
    size = person.does("[windows[1].pane.width(), windows[1].pane.height()]")
    port = "windows[1].pane.canvas.viewport()"
    click = "QtTest.QTest.mouseClick(%s, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(%s))"
    person.does(click % (port, "%s.width() // 2, %s.height() // 2" % (port, port)))
    mark = view.windows()["windows"][0]["marked"]["point"]
    assert person.does(line) == [True, 'mark: %d, %d. The AI knows it as "here" (Esc removes it)' % tuple(mark)]
    assert person.does("[windows[1].pane.width(), windows[1].pane.height()]") == size       # the picture does not move under the mouse
    assert "\nW1.marked=%d,%d" % tuple(mark) in str(view.windows())
    x, y, width, height = view.windows("zoom", zoom=20, at="here")["windows"][0]["area"]
    assert x <= mark[0] <= x + width and y <= mark[1] <= y + height and width < 64
    person.does("QtTest.QTest.keyClick(windows[1].pane.canvas, QtCore.Qt.Key.Key_Escape)")
    assert person.does(line)[0] is False and "marked" not in view.windows()["windows"][0]
    # a mark at the lower left edge is not hidden by its own line
    person.does("windows[1].pane.canvas.fit()")
    person.does("[setattr(windows[1].pane.canvas, 'mark', (1, 46)), windows[1].pane.canvas._changed()] and None")
    where = person.does("(lambda w, c: [w.mark_line.y(), w.mark_line.height(), c.viewport().mapTo(w.centralWidget(), "
                        "c.mapFromScene(1.5, 46.5)).y()])(windows[1], windows[1].pane.canvas)")
    assert not where[0] <= where[2] <= where[0] + where[1], where


REGIONS = ("move", "move_on", "pick", "pick_on", "frame", "frame_on", "whole", "touch", "clear", "number", "layers", "menu")


def test_no_two_buttons_look_alike_at_100_percent(pane):  # noqa: F811
    """In 1.3.4 "always in front" was two sheets, like "copy". Compared at 16 x 16 pixels; a shift of one pixel makes no difference."""
    QtGui, QtCore, marks = pane.QtGui, pane.QtCore, {}
    for name in ("fit", "actual", "zin", "zout", "copy", "save", "pin", "pin_off", "front", "front_off", *REGIONS):
        image = widget.icon(QtGui, QtCore, name).pixmap(16, 16).toImage().convertToFormat(QtGui.QImage.Format.Format_ARGB32)
        marks[name] = np.array([[image.pixelColor(x, y).alphaF() for x in range(image.width())] for y in range(image.height())])

    def alike(a, b):
        moved = [np.roll(b, (y, x), (0, 1)) for y in (-1, 0, 1) for x in (-1, 0, 1)]
        return max(np.minimum(a, m).sum() / np.maximum(a, m).sum() for m in moved)
    for switch in ("pin", "pin_off", "front", "front_off", *REGIONS):
        assert marks[switch].sum() > 10
        for other in marks:
            if other.split("_")[0] != switch.split("_")[0]:
                assert alike(marks[switch], marks[other]) < 0.6, (switch, other)


def test_the_new_words_exist_in_every_language():
    new = [w for w in widget._WORDS if w.startswith(("Pin:", "Always in front", "mark:"))]
    assert len(new) == 3
    for word in new:
        done = widget._WORDS[word]
        assert len(done) == len(set(done)) == len(widget.LANGUAGES) - 1 and word not in done
        assert {t.count("%s") for t in done} == {word.count("%s")}


# --------------------------------------------------------------------------- #
# 4. a new window covers no other one
# --------------------------------------------------------------------------- #
def test_a_new_window_covers_no_other_one(person, tmp_path, capsys):
    from PIL import Image
    view.show(picture(), window="a")
    answer = view.show(picture(1), window="b", place="right")    # what is asked for is done, and "a" goes beside it
    assert not covered(rects(answer)) and rects(answer)["b"][0] == 400 and all(w["changed"] for w in answer["windows"])
    view.windows("close", "all")

    view.show(picture(), window="a", place="full")
    assert not covered(rects(view.show(picture(1), window="b")))
    view.windows("close", "all")

    view.show(picture(), window="old", place="left")
    files = [str(tmp_path / name) for name in ("one.png", "two.png")]
    for file in files:
        Image.fromarray(picture()).save(file)
    assert view.cli_show([files[0]]) == 0                        # "main"
    assert view.cli_show(["--place", "top", files[1]]) == 0 and len(rects()) == 2
    view.windows("close", "main")
    view.windows("place", "old", (0, 0, 380, 300))
    assert view.cli_show(files) == 0
    capsys.readouterr()
    found = rects()
    assert sorted(found) == ["old", "one", "two"] and not covered(found), found
    assert found["old"] == [0, 0, 380, 300]


def test_a_window_that_the_person_has_placed_is_not_moved(person):
    view.show(picture(), window="a")
    person.does("windows[1].setGeometry(420, 30, 300, 260)")
    mine = rects()["a"]
    for call in (lambda: view.show(picture(1), window="b", place="right"), lambda: view.show(picture(2), window="c")):
        answer = call()
        assert rects(answer)["a"] == mine and answer["windows"][0]["moved_by_person"], answer


def test_places_beside_others():
    area = [0, 0, 1800, 900]
    assert places._beside(2, [area], []) == [(0, 0, 900, 900), (900, 0, 900, 900)]
    assert places._beside(2, [area], [(0, 0, 800, 900)]) == [(800, 0, 500, 900), (1300, 0, 500, 900)]
    assert places._beside(2, [area], [(0, 0, 1700, 900)]) is None
    assert places._beside(1, [[0, 0, 300, 100], area], []) == [(0, 0, 1800, 900)]


# --------------------------------------------------------------------------- #
# 5. the number
# --------------------------------------------------------------------------- #
def test_a_counted_number_stands_in_the_window(person, tmp_path, monkeypatch, capsys):
    from PIL import Image

    import imgevolve
    spots = np.zeros((60, 90), np.uint8)
    for x in (10, 30, 50, 70):
        spots[20:28, x:x + 8] = 255
    Image.fromarray(spots).save(tmp_path / "spots.png")
    line = "[windows[1].number_line.isVisible(), windows[1].number_line.text()]"
    view.show(tmp_path / "spots.png")
    assert person.does(line)[0] is False
    monkeypatch.setattr(sys, "argv", ["fullseye", "apply", "blob_count", "window:main", "--show"])
    assert not imgevolve.main()
    assert "The result is in window W2: main number - blob_count (4)" in capsys.readouterr().out      # and in large figures beside it
    assert person.does(line) == [True, "blob_count = 4"]
    assert view.windows()["windows"][0]["number"] == "blob_count = 4" and "\nW1.number=blob_count = 4" in str(view.windows())
    person.does("windows[1].turn_to(0)")                         # it belongs to the picture in which it was counted
    assert person.does(line)[0] is False

    course = view.Steps("steps")
    course.add(picture(), "input")
    course.add(picture(2), "median a=0.2")
    course.add(3.0, "blob_count")
    course.add(np.float64(0.123456789), "mean_value a=0.5")
    answer = course.done()
    assert answer["steps"] == 1 and person.does(line) == [True, "blob_count = 3, mean_value = 0.12346"]
    assert [view._number_text(v) for v in (17.0, np.array([5]), float("nan"), 1e20, True, "4", np.zeros(3), None)] == [
        "17", "5", "nan", "1e+20", "", "", "", ""]


def test_without_a_screen_no_window_is_promised(monkeypatch):
    monkeypatch.setenv("FULLSEYE_SHOW", "off")
    course = view.Steps(True)
    course.add(picture(), "input")
    course.add(3.0, "blob_count")
    assert "gives a number, no picture" in str(course.done())


# --------------------------------------------------------------------------- #
# what is left behind (2026-12-28: viewers of killed test runs were found three days later)
# --------------------------------------------------------------------------- #
def test_a_pinned_window_without_a_screen_does_not_stay_for_ever(person):
    """On a desktop it stays until the person closes it. Without a screen nobody can: it ends some time after its conversation."""
    view.show(picture(), place=(0, 0, 420, 380))
    person.does("click(1, 'pin')")
    person.end(person.owners[-1])                                # the conversation is over
    assert wait_until(lambda: person.does("windows[1].outlived") is True)
    time.sleep(service.STAY_SECONDS + 2)
    assert person.does("[windows[1].isVisible(), windows[1].outlived]") == [True, True]
    person.does("setattr(windows[1], 'alone', time.monotonic() - service.IDLE_SECONDS + 60)")
    time.sleep(2)
    assert person.does("windows[1].isVisible()") is True
    person.does("setattr(windows[1], 'alone', time.monotonic() - service.IDLE_SECONDS - 1)")
    assert wait_until(lambda: view._connect(False) is None and person.viewer.poll() is not None)


@pytest.mark.parametrize("pinned", [False, True])
def test_a_killed_run_leaves_no_viewer(tmp_path, pinned):
    """A test run that is killed cannot tidy up: its viewer ends by itself."""
    pytest.importorskip("PySide6.QtWidgets")
    ready = tmp_path / "ready"
    code = """if 1:
        import os, sys, time
        sys.path.insert(0, %r)
        import test_windows_134_2026_12_25 as tests
        person = tests.Person()
        tests.view.show(tests.picture(), "a")
        if %r:
            person.does("click(1, 'pin')")
        viewer = person.does("service.owners.myself()")
        with open(%r, "w") as file:
            tests.json.dump([os.getpid(), viewer, person.folder], file)
        os.replace(%r, %r)
        time.sleep(300)""" % (os.path.dirname(os.path.abspath(__file__)), pinned, str(ready) + ".new", str(ready) + ".new", str(ready))
    run = subprocess.Popen([sys.executable, "-c", code], **_FLAGS)
    assert wait_until(ready.exists, 90) and run.poll() is None
    pid, viewer, folder = json.loads(ready.read_text())
    assert owners.alive(viewer)
    os.kill(pid, signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
    run.wait(20)
    assert wait_until(lambda: not owners.alive(viewer), 40)
    shutil.rmtree(folder, ignore_errors=True)
