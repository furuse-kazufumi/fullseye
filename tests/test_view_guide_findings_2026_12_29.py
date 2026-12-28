# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""案内の操作と通常の操作を実際のウィンドウで確認する。 / Exercise guided and ordinary input in a real viewer window."""
import numpy as np
import pytest

pytest.importorskip("PySide6.QtWidgets")

import fullseye_view as view  # noqa: E402
from fullseye_plot import KINDS, MORE, plot  # noqa: E402
from test_plot_rev1312g import sample  # noqa: E402
from test_windows_134_2026_12_25 import person  # noqa: E402, F401


def picture(left=26):
    pixels = np.zeros((120, 160), np.uint8)
    pixels[44:68, left:left + 24] = 220
    return pixels


def features():
    labels = np.zeros((90, 100), np.int32)
    for n, (a, b, c, d) in enumerate(((5, 5, 15, 15), (5, 22, 18, 38), (10, 46, 30, 65), (55, 26, 79, 64)), 1):
        labels[b:d, a:c] = n
    return labels


def in_window(person, expression):
    return person.does("(lambda w, q, qt: " + expression + ")(windows[1], QtTest.QTest, QtCore.Qt)")


def key(person, name, modifiers="NoModifier"):
    in_window(person, f"[q.keyClick(w.windowHandle(), qt.Key.Key_{name}, qt.KeyboardModifier.{modifiers}), q.qWait(60)] and None")


def step(person, what):
    in_window(person, "[w.show_tour(%r), q.qWait(60)] and None" % what)


def feature_action(person, guided, what):
    if guided:
        points = in_window(person, "[w.pane.table.viewport().mapFrom(w.centralWidget(), p.toPoint()).toTuple() for p in w.tour.place]")
        in_window(person, "w.tour.buttons['try'].click()")
    else:
        points = in_window(person, """(lambda t: (lambda bar: [bar.center().toTuple(),
            (bar.topRight() + QtCore.QPoint(-3, bar.height() // 2)).toTuple()])(t.bars_of(*t.places()[1][1:])))(w.pane.table)""")
    a = "QtCore.QPoint(%d, %d)" % tuple(points[0])
    if what == "unrange":
        drag = "q.mouseDClick(v, qt.MouseButton.LeftButton, pos=" + a + ")"
        end = "None"
    else:
        b = "QtCore.QPoint(%d, %d)" % tuple(points[1])
        drag = "[q.mousePress(v, qt.MouseButton.LeftButton, pos=%s), q.mouseMove(v, %s), q.mouseRelease(v, qt.MouseButton.LeftButton, pos=%s)]" % (a, b, b)
        end = "t.column_at(%d)[0]" % points[1][0]
    return in_window(person, """(lambda t, v: (lambda column: [%s, q.qWait(100),
        [column, %s, str(w.pane.model.condition.span(column)), bool(w.tour and w.tour.trying)]][-1])(
            t.column_at(%d)[0]))(w.pane.table, w.pane.table.viewport())""" % (drag, end, points[0][0]))


def test_guide_arrows_have_priority_over_result_shortcuts(person):  # noqa: F811
    view.show(picture(), "first", place=(0, 0, 800, 520))
    view.show(picture(104), "second")
    key(person, "Left")
    assert in_window(person, "w.index") == 0
    key(person, "Right")
    assert in_window(person, "w.index") == 1
    key(person, "F1")
    key(person, "Right")
    assert in_window(person, "[w.index, w.tour.steps[w.tour.at][0]]") == [1, "zoom"]
    key(person, "Left")
    assert in_window(person, "[w.index, w.tour.steps[w.tour.at][0]]") == [1, "area"]
    key(person, "Escape")
    key(person, "Left")
    assert in_window(person, "[w.index, w.tour is None]") == [0, True]


def test_window_shortcuts_work_with_the_guide_open(person):
    view.show(picture(), "first", place=(0, 0, 800, 520))
    view.show(picture(104), "second")
    key(person, "F1")
    key(person, "Left", "AltModifier")
    assert in_window(person, "[w.index, w.tour.steps[w.tour.at][0]]") == [0, "area"]
    key(person, "Right", "AltModifier")
    assert in_window(person, "[w.index, w.tour.steps[w.tour.at][0]]") == [1, "area"]
    key(person, "Equal", "ControlModifier")
    assert in_window(person, "[w.pane.view()['mode'], w.tour is not None]") == ["free", True]
    key(person, "0")
    assert in_window(person, "w.pane.view()['mode']") == "fit"
    key(person, "F10")
    assert in_window(person, "w.menu.isVisible()")
    in_window(person, "[q.keyClick(w.menu, qt.Key.Key_Escape), q.qWait(60)] and None")
    if in_window(person, "w.tour is None"):
        key(person, "F1")
    key(person, "Tab")
    assert in_window(person, "w.focusWidget() is w.tour.buttons['after']")
    key(person, "Return")
    assert in_window(person, "w.tour.steps[w.tour.at][0]") == "zoom"
    key(person, "W", "ControlModifier")
    assert not view.windows()["windows"]


def test_video_shortcuts_keep_their_modifiers_and_focus(person):
    view.show(np.stack([picture()] * 24), "film", kind="video", rate=2, place=(0, 0, 800, 520))
    in_window(person, "w.pane.setFocus()")
    key(person, "Right", "ShiftModifier")
    key(person, "Period")
    assert in_window(person, "w.pane.model.n") == 11
    key(person, "Home")
    key(person, "F1")
    assert in_window(person, "w.tour.steps[w.tour.at][0]") == "frame at"
    key(person, "Right", "ShiftModifier")
    key(person, "Period")
    assert in_window(person, "[w.pane.model.n, w.tour.steps[w.tour.at][0]]") == [11, "frame at"]
    key(person, "Space")
    assert in_window(person, "[w.pane.model.playing, w.tour is not None]") == [True, True]
    key(person, "Space")
    assert not in_window(person, "w.pane.model.playing")
    key(person, "Tab")
    assert in_window(person, "w.focusWidget() is w.tour.buttons['after']")
    before = in_window(person, "w.pane.model.n")
    key(person, "Period")
    assert in_window(person, "[w.pane.model.n, w.focusWidget() is w.pane]") == [before + 1, True]
    key(person, "F1")
    assert in_window(person, "w.tour is None")


CHART_SELECTION_ENTRY = "any(row[1] == service.guide.title('points') for row in w.sheet.entries)"


@pytest.mark.parametrize("kind", ["pie", "heatmap", "contour"])
def test_f1_offers_selection_on_charts_without_a_background_rectangle(person, kind):
    view.show(sample(kind), kind, place=(0, 0, 480, 320))
    key(person, "F1")
    in_window(person, "[w.tour.to_list() if w.tour else None, q.qWait(60)] and None")
    assert in_window(person, f"w.sheet.isVisible() and {CHART_SELECTION_ENTRY}")


def test_every_plot_kind_lists_the_selection_that_clicking_performs(person):
    numbers = np.array([19, 21, 20, 17, 28, 22, 21, 25, 21, 23, 22, 24, 19, 26, 30, 20])
    groups = {"A": numbers[:7], "B": numbers[7:]}
    data = {"xbar_r": numbers.reshape(4, 4), "box": groups, "errorbar": groups,
            "pareto": ["trim", "warp", "trim", "burr", "trim", "warp"]}
    for kind in KINDS:
        chart = sample(kind) if kind in MORE else plot(data.get(kind, numbers), kind)
        view.show(chart, kind, window="plots", place=(0, 0, 800, 520))
        current, offered = in_window(person, f"[w.pane.clear(), w.show_keys(), w.pane.seen.plot.kind, {CHART_SELECTION_ENTRY}, w.sheet.close()][2:4]")
        assert current == kind
        points = in_window(person, """(lambda seen: next(
            ((px, py) for panel in seen.frame['panels'] for x, y, width, height in [panel['box']]
             for i in range(1, 20) for j in range(1, 20)
             for px, py in [(round(x + width * i / 20), round(y + height * j / 20))]
             if seen.at(px, py) is not None), None))(w.pane.seen)""")
        assert points is not None, kind
        in_window(person, "q.mouseClick(w.pane.canvas, qt.MouseButton.LeftButton, pos=QtCore.QPoint(%d, %d))" % tuple(points))
        rows = in_window(person, "w.pane.seen.rows.tolist()")
        assert rows and offered == bool(rows), (kind, offered, rows)


def test_remove_range_targets_the_filtered_column(person):  # noqa: F811
    view.show(features(), "regions", kind="features", place=(0, 0, 1200, 700))
    second = in_window(person, "w.pane.table.places()[1][0]")
    assert second == "rect_length"
    assert feature_action(person, False, "range")[2] != "None"
    assert feature_action(person, False, "unrange")[:3] == [second, None, "None"]
    assert feature_action(person, False, "range")[2] != "None"
    step(person, "unrange")
    assert feature_action(person, True, "unrange") == [second, None, "None", False]


def test_scrolled_range_drag_stays_in_one_visible_histogram(person):  # noqa: F811
    view.show(features(), "regions", kind="features", place=(0, 0, 640, 480))
    assert feature_action(person, False, "range")[2] != "None"
    assert feature_action(person, False, "unrange")[2] == "None"
    in_window(person, "[w.pane.table.horizontalScrollBar().setValue(w.pane.table.places()[0][2] - 9), q.qWait(80)] and None")
    step(person, "range")
    start, end, span, trying = feature_action(person, True, "range")
    assert start in in_window(person, "w.pane.model.columns") and start == end
    assert span != "None" and not trying


def test_guide_follows_picture_replacement(person):  # noqa: F811
    view.show(picture(), "first", place=(0, 0, 960, 600))
    view.show(picture(104), "second")
    assert in_window(person, "[w.tour is None, int(w.pane.canvas.picture.array[51, 110])]") == [True, 220]
    key(person, "Left")
    key(person, "F1")
    before = in_window(person, "[p.x() for p in w.tour.place]")
    view.show(picture(104), "third")
    in_window(person, "q.qWait(100)")
    lo, hi, centre = in_window(person, """[*[p.x() for p in w.tour.place],
        w.pane.canvas.viewport().mapTo(w.centralWidget(), w.pane.canvas.mapFromScene(116, 56)).x()]""")
    assert before[-1] < centre and lo < centre < hi


def test_guide_ends_on_kind_change_during_try(person):  # noqa: F811
    view.show(picture(), "picture", place=(0, 0, 960, 600))
    step(person, "area")
    in_window(person, "w.tour.buttons['try'].click()")
    view.show("plain text", "fourth", kind="text", window="main")
    in_window(person, "q.qWait(100)")
    assert in_window(person, "[w.pane.kind, w.tour is None]") == ["text", True]
    key(person, "Left")
    assert in_window(person, "[w.pane.kind, w.tour is None]") == ["picture", True]


def test_small_f10_menu_opens_shortcut_list(person):  # noqa: F811
    view.show(picture(), "picture", place=(0, 0, 320, 240))
    key(person, "F10")
    assert in_window(person, "w.menu.isVisible()")
    in_window(person, """[w.menu.setActiveAction(next(a for a in w.menu.actions() if a.text() == 'What you can do')),
        q.keyClick(w.menu, qt.Key.Key_Return), q.qWait(60)] and None""")
    assert in_window(person, "[bool(getattr(w, 'sheet', None) and w.sheet.isVisible()), w.tour is None]") == [True, True]
    in_window(person, "q.keyClick(w.sheet, qt.Key.Key_Escape)")
    assert in_window(person, "not w.findChildren(QtCore.QObject, 'keys')")


@pytest.mark.parametrize("kind", ["video", "plot"])
def test_try_completes_when_drag_selects(person, kind):  # noqa: F811
    if kind == "video":
        view.show(np.stack([picture()] * 10), "film", kind="video", place=(0, 0, 960, 650))
        canvas, corners, modifier, selected = "w.pane.canvas", "v.width()//3, v.height()//3, v.width()*2//3, v.height()*2//3", "ShiftModifier", "len(w.pane.model.point or ())"
        what = "area"
    else:
        view.show(plot([4, 2, 3, 2, 5, 3, 2, 4, 3], "individuals"), "SPC", place=(0, 0, 960, 650))
        canvas, corners = "w.pane.canvas", "(lambda x, y, a, b: (x + 12, y + 3, x + a - 12, y + b - 3))(*w.pane.seen.frame['panels'][0]['box'])"
        modifier, selected, what = "NoModifier", "int(w.pane.seen.rows.size)", "points"
    draw = """(lambda v: (lambda x, y, a, b:
        (lambda p, r, mod: [q.mousePress(v, qt.MouseButton.LeftButton, mod, p), q.mouseMove(v, r),
            q.mouseRelease(v, qt.MouseButton.LeftButton, mod, r), q.qWait(100), %s][-1])(
            QtCore.QPoint(int(x), int(y)), QtCore.QPoint(int(a), int(b)), qt.KeyboardModifier.%s)
        )(*(%s)))(%s)""" % (selected, modifier, corners, canvas)
    chosen = in_window(person, draw)
    assert chosen == (4 if kind == "video" else 9)
    in_window(person, "w.pane.choose_point(None)" if kind == "video" else "w.pane.clear()")
    step(person, what)
    in_window(person, "w.tour.buttons['try'].click()")
    assert in_window(person, draw) == chosen
    assert in_window(person, "[sorted(w.tour.done), w.tour.trying]") == [[what], False]


def test_tall_feature_marker_label_fits_in_window(person):  # noqa: F811
    pixels = np.zeros((120, 160), dtype=np.uint8)
    pixels[4:116, 68:79] = 230
    view.show(pixels, "picture", place=(0, 0, 480, 320))
    before = in_window(person, "w.pane.view()")
    key(person, "F1")
    assert in_window(person, "[not w.tour.small, QtCore.QRectF(w.tour.drawing.rect()).contains(w.tour.label)]") == [True, True]
    key(person, "Escape")
    assert in_window(person, "w.pane.view()") == before


def test_one_frame_offers_only_available_video_steps(person):  # noqa: F811
    view.show(picture()[None], "one", kind="video", place=(0, 0, 700, 500))
    assert in_window(person, "[w.pane.model.count, w.pane.model.n, w.tour is None]") == [1, 0, True]
    key(person, "F1")
    names = in_window(person, "[s[0] for s in w.tour.steps]")
    assert "area" in names and not set(names).intersection(("frame at", "loop", "time", "all time"))
    key(person, "Escape")
    in_window(person, "q.mouseClick(w.pane.axis, qt.MouseButton.LeftButton)")
    assert in_window(person, "[w.pane.model.n, w.tour is None]") == [0, True]
    view.show(np.stack([picture()] * 12), "many", kind="video")
    assert in_window(person, "[w.pane.model.count, w.tour is None]") == [12, True]
    step(person, "frame at")
    assert in_window(person, "w.tour.steps[w.tour.at][0]") == "frame at"
