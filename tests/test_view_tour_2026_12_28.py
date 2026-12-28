# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The question mark shows in the window itself what one can do: at the real place, one thing at a time, and it changes nothing."""
import numpy as np
import pytest

pytest.importorskip("PySide6.QtWidgets")

import fullseye_view as view  # noqa: E402
import fullseye_view_guide as guide  # noqa: E402
import fullseye_view_tour as tours  # noqa: E402
from test_view_insets_2026_12_28 import app, bores, pane, settled  # noqa: E402, F401
from test_view_tips_2026_12_28 import opened  # noqa: E402
from _view_desk import desk, empty_clipboard  # noqa: E402, F401
from test_windows_134_2026_12_25 import person  # noqa: E402, F401

PICTURE = np.arange(12000, dtype=np.uint16).reshape(100, 120).astype(np.uint8)
WAIT = "QtTest.QTest.qWait(%d)"
CARD = "(lambda t: t and [t.steps[t.at][0], t.at + 1, len(t.steps), t.trying])(windows[1].tour)"


def test_every_place_and_sign_belongs_to_a_row_of_the_one_table():
    for kind, what in tours.PLACES:
        assert what in [row[0] for row in guide.table(kind, True, True, True)], (kind, what)
    assert set(tours.SIGNS) <= {row[0] for kind in guide.ROWS for row in guide.table(kind, True, True, True)}


def test_the_places_are_those_of_the_real_parts(app):  # noqa: F811
    labels = bores()[1]
    one = opened("features", view.pack(labels, kind="features"), (900, 600))
    names = [s[0] for s in tours.steps(one)]
    assert "range" in names and "unrange" not in names           # there is no range to remove
    from PySide6 import QtCore
    key, x, wide = one.table.places()[0]
    bars, corner = one.table.bars_of(x, wide), one.table.viewport().mapTo(one, QtCore.QPoint(0, 0))
    assert all(bars.contains(int(a - corner.x()), int(b - corner.y())) for a, b in tours.place_of(one, "range"))
    one._ranged(key, 1, 400, False)
    assert "unrange" in [s[0] for s in tours.steps(one)]
    one.release()
    one.close()
    chart = opened("chart", view.pack(PICTURE, kind="chart"), (500, 400))
    before = tours.place_of(chart, "part")
    chart.resize(900, 400)
    settled(app)
    after = tours.place_of(chart, "part")
    assert after[1][0] - after[0][0] > 1.5 * (before[1][0] - before[0][0])
    chart.close()


def test_only_what_is_there(pane, app):  # noqa: F811
    pane.set_content(view.pack(PICTURE), 1)
    settled(app)
    assert [s[0] for s in tours.steps(pane)] == ["area", "zoom", "whole", "point"]
    pane.insets.add(title="t", blocks=[{"text": "a text"}])
    settled(app)
    assert [s[0] for s in tours.steps(pane)][-2:] == ["own", "move"]
    pane.command("inset full 1")
    assert tours.steps(pane) == []


def test_the_tour_in_a_window(person, tmp_path):  # noqa: F811
    view.show(PICTURE, "a", place=(0, 0, 800, 500))
    data = "[str(windows[1].pane.view()), str(windows[1].pane.canvas.mark), str(sorted(windows[1].pane.hidden))]"
    before = person.does(data)

    def copied(name):
        person.does("windows[1].pane.canvas.viewport().grab().save(%r)" % str(tmp_path / name))
        return (tmp_path / name).read_bytes()
    clean = copied("a.png")
    person.does("[windows[1].help.click(), %s] and None" % (WAIT % 100))
    assert person.does(CARD) == ["area", 1, 4, False]
    for _ in range(3):
        person.does("windows[1].tour.buttons['after'].click()")
    assert person.does(CARD) == ["point", 4, 4, False] and person.does("windows[1].tour.buttons['after'].isEnabled()") is False
    assert person.does(data) == before and copied("b.png") == clean      # nothing is chosen, and no picture of the content has it
    person.does("windows[1].resize(600, 420)")
    person.does(WAIT % 100)
    inside = "(lambda w: w.centralWidget().rect().contains(w.tour.geometry()) and w.tour.drawing.size() == w.centralWidget().size())(windows[1])"
    assert person.does(inside) is True
    person.does("[QtTest.QTest.keyClick(windows[1].windowHandle(), QtCore.Qt.Key.Key_Escape), QtTest.QTest.qWait(50)] and None")
    assert person.does(CARD) is None and person.does(data)[1:] == before[1:]


def test_to_try_it_is_to_do_it_oneself(person):  # noqa: F811
    view.show(PICTURE, "a", place=(0, 0, 800, 500))
    person.does("[windows[1].show_tour('zoom'), %s] and None" % (WAIT % 60))
    assert person.does(CARD)[0] == "zoom"
    zoom = "windows[1].pane.canvas.zoom(1.25)"
    person.does("[%s, %s] and None" % (zoom, WAIT % 200))
    assert person.does(CARD)[0] == "zoom" and person.does("list(windows[1].tour.done)") == []                 # it counts only after "Try it"
    person.does("[windows[1].tour.buttons['try'].click(), %s] and None" % (WAIT % 200))
    assert person.does(CARD)[3] is True
    person.does("[%s, %s] and None" % (zoom, WAIT % 200))
    assert person.does("list(windows[1].tour.done)") == ["zoom"]
    person.does(WAIT % 1100)
    assert person.does(CARD)[0] == "whole"                       # and on to the next one


def test_a_small_window_has_the_words_alone_and_still_pictures_when_asked(person, monkeypatch):  # noqa: F811
    view.show(PICTURE, "a", place=(0, 0, 310, 300))
    person.does("[windows[1].resize(300, 280), windows[1].show_tour(), %s] and None" % (WAIT % 60))
    assert person.does("windows[1].tour.small") is True
    monkeypatch.setenv("FULLSEYE_CALM", "1")
    assert tours.calm() is True
