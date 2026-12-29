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
    corners = tours.place_of(one, "range")
    assert len(corners) >= 1
    assert all(bars.contains(int(a - corner.x()), int(b - corner.y())) for a, b in corners)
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


def test_the_example_surrounds_something_that_is_there(pane, app):  # noqa: F811
    from PySide6 import QtCore
    assert tours.salient(np.full((90, 90), 7, np.uint8)) is None
    picture, _labels, _d = bores()
    x, y, w, h = tours.salient(picture)
    assert picture[y + h // 2, x + w // 2] < 60 and 20 < w < 60  # the largest hole, not the ground
    edge = np.zeros((90, 90), np.uint8)
    edge[:40, :40], edge[60:70, 50:64] = 255, 200
    x, y, w, h = tours.salient(edge)
    assert abs(x - 50) <= 1 and abs(y - 60) <= 1 and abs(w - 14) <= 1        # what leaves the picture is not taken
    pane.set_content(view.pack(picture), 1)
    settled(app)
    one, two = tours.place_of(pane, "area")
    thing = tours._thing(pane)
    assert QtCore.QRectF(QtCore.QPointF(*one), QtCore.QPointF(*two)).contains(thing)
    pane.set_content(view.pack(np.full((90, 90), 7, np.uint8)), 2)
    settled(app)
    one, two = tours.place_of(pane, "area")
    seen = tours._picture(pane)
    assert abs((one[0] + two[0]) / 2 - seen.center().x()) < 0.06 * seen.width()              # nothing there: the middle


def test_the_card_covers_neither_the_place_nor_the_numbers_of_a_chart(person):  # noqa: F811
    view.show(PICTURE, "a", kind="chart", place=(0, 0, 620, 520))
    person.does("[windows[1].show_tour('part'), %s] and None" % (WAIT % 60))
    free = ("(lambda w, t: [t.drawing.isVisible(), QtCore.QRectF(t.geometry()).intersected(t.label).isEmpty(), "
            "t.geometry().bottom() < t.field.top() + 20 or t.geometry().top() > t.field.bottom() + 30, t.field.contains(t.place[0])])(windows[1], windows[1].tour)")
    assert person.does(free) == [True] * 4
    assert person.does("windows[1].tour.how.text()") == "Drag sideways over the chart"
    assert person.does("windows[1].pane.model.range") is None    # the coloured part is only a drawing


def test_films_and_3d(app):  # noqa: F811
    import fullseye_view_video_model as film
    one = opened("video", film.pack(np.zeros((40, 60, 80), np.uint8), kind="video", rate=10), (600, 480))
    assert [s[0] for s in tours.steps(one)][:3] == ["frame at", "loop", "time"] and "all time" not in [s[0] for s in tours.steps(one)]
    one.model.zoom_time(3.0, 1.0)
    assert "all time" in [s[0] for s in tours.steps(one)]
    one.release()
    one.close()
    y, x = np.mgrid[:40, :50]
    solid = opened("3d", view.pack(5 * np.exp(-((x - 20) ** 2 + (y - 20) ** 2) / 60), kind="height"), (500, 420))
    assert [s[0] for s in tours.steps(solid)][:2] == ["turn", "from above"]
    (at,) = tours.place_of(solid, "from above")
    cube = solid._cube.geometry()
    assert cube.contains(int(at[0]), int(at[1]))
    solid.release()
    solid.close()
