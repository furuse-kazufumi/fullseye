# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A text that was cut has the whole of it as its tooltip; a text that is seen in full has none."""
import numpy as np
import pytest

pytest.importorskip("PySide6.QtWidgets")

import fullseye_plot as fp  # noqa: E402
import fullseye_view as view  # noqa: E402
import fullseye_view_tips as tips  # noqa: E402
from test_view_insets_2026_12_28 import app, bores, pane, settled  # noqa: E402, F401
from _view_desk import empty_clipboard  # noqa: E402, F401

LONG = "Diameter of the cooling bores of the housing <A & B>, measured on the second fixture after the tool change"


def opened(kind, item, size):
    from PySide6 import QtCore, QtGui, QtWidgets
    module = __import__(view.KINDS[kind][1])
    make = getattr(module, kind + "_pane", None) or module.pane_class
    one = make(QtWidgets, QtGui, QtCore)()
    one.resize(*size)
    one.show()
    one.set_content(item, 1)
    settled(QtWidgets.QApplication.instance())
    return one


def rest(watcher, point):
    """The mouse rests there: the text of the tooltip that is then on the screen, or None."""
    from PySide6 import QtCore, QtGui, QtWidgets
    QtWidgets.QToolTip.hideText()
    event = QtGui.QHelpEvent(QtCore.QEvent.Type.ToolTip, point, watcher.of.mapToGlobal(point))
    return QtWidgets.QToolTip.text() if watcher.eventFilter(watcher.of, event) else None


def middle(rect):
    from PySide6 import QtCore
    return QtCore.QPoint(int(rect.center().x()), int(rect.center().y()))


def test_the_words_of_a_tooltip():
    assert tips.tip("abc", "abc") == "" and tips.tip("ab…", "abc") == "abc"
    assert tips.plain("a < b & c") == '<p style="white-space:pre">a &lt; b &amp; c</p>' and tips.plain("R & D") == "R & D"
    assert tips.plain("one\r\ntwo\x00\x1b[0m\tthree\u202e") == "one\ntwo [0m three"
    long = tips.plain("word " * 400).split("\n")
    assert len(long) == 10 and long[-1].endswith("…") and max(map(len, long)) <= 82
    wide = tips.plain("寸法" * 60).split("\n")
    assert [len(line) for line in wide] == [40, 40, 40]
    assert tips.plain("x" * 200).replace("\n", "") == "x" * 200  # without a blank, too, nothing is lost
    assert tips.compose("whole", "value 3", "drag: a range") == "whole\nvalue 3\ndrag: a range"
    assert tips.compose("whole", "whole: value 3") == "whole: value 3" and tips.compose("a", "a") == "a" and tips.compose() == ""


def test_a_cut_text_knows_the_whole():
    from fullseye_view_chart_draw import Scene, pillow_width, to_svg
    seen = tips.cut("Dia…", "Diameter")
    assert seen == "Dia…" and seen.whole == "Diameter" and str(seen).whole == "Diameter" and tips.cut("a", "a") == "a" and not hasattr(tips.cut("a", "a"), "whole")
    scene = Scene(200, 50)
    scene.text(100, 20, seen, "#ffffff", 12, "center")
    scene.text(100, 40, "all", "#ffffff", 12, "center")
    (rect, whole), = tips.in_scene(scene, pillow_width("en"))
    assert whole == "Diameter" and rect.contains(100, 20) and not rect.contains(100, 40)
    assert "Dia…" in to_svg(scene, "en") and "Diameter" not in to_svg(scene, "en")


def test_the_title_and_the_names_of_a_chart(app):  # noqa: F811
    from PySide6 import QtCore
    plot = fp.plot(np.r_[np.linspace(9, 10, 20), 12.0], "individuals", title=LONG, quantity="diameter", unit="mm")
    one = opened("plot", fp.pack(plot), (420, 400))
    watcher = one.canvas.cut_texts
    found = watcher.search(None)
    title = next(r for r, whole in found if LONG in whole)
    assert LONG.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")[:60] in rest(watcher, middle(title)).replace("<br>", " ")
    assert rest(watcher, QtCore.QPoint(200, 200)) is None        # beside it there is none
    one.resize(3200, 700)
    settled(app)
    assert not any(LONG in whole for _r, whole in watcher.search(None)) and rest(watcher, middle(title)) is None               # all of it is seen now
    one.resize(420, 400)
    settled(app)
    assert any(LONG in whole for _r, whole in watcher.search(None))
    one.close()


@pytest.mark.parametrize("words", (LONG, "冷却穴の直径" * 12))
def test_a_table_and_its_headings(app, words):  # noqa: F811
    one = opened("table", view.pack({words: ["short", words], "n": [1.5, 2.5]}, kind="table"), (380, 300))
    cells, heads = one.canvas.viewport().cut_texts, one.canvas.horizontalHeader().viewport().cut_texts
    one.canvas.setColumnWidth(one.model.shift, 120)
    settled(app)
    first, second = (one.canvas.visualRect(one.model.index(row, one.model.shift)) for row in (0, 1))
    texts = [rest(cells, middle(r)) for r in (first, second)]
    assert texts.count(None) == 1 and tips.plain(words)[:30] in next(t for t in texts if t)
    assert rest(heads, middle(first)) is not None or heads.search(None)
    one.canvas.setColumnWidth(one.model.shift, 3000)
    settled(app)
    assert not cells.search(None) and not heads.search(None)
    one.close()


def test_a_chart_in_a_small_window_and_in_its_large_one(pane, app):  # noqa: F811
    picture, labels, d = bores()
    pane.set_content(view.pack(picture), 1)
    pane.insets.add(title="t", blocks=[{"scene": {"plot": d, "kind": "individuals", "regions": labels, "title": LONG}}])
    settled(app)
    watcher = pane.canvas.viewport().cut_texts
    rect, whole = next((r, w) for r, w in watcher.search(None) if LONG in w)
    assert "cooling bores" in rest(watcher, middle(rect))
    pane.hidden = {"insets"}
    assert rest(watcher, middle(rect)) is None                   # what is hidden says nothing
    pane.hidden = frozenset()
    pane.command("inset full 1")
    settled(app)
    paper = pane.notes.paper.cut_texts
    pane.resize(420, 600)
    settled(app)
    assert any(LONG in w for _r, w in paper.search(None))
    pane.resize(3200, 700)
    settled(app)
    assert not any(LONG in w for _r, w in paper.search(None))


def of_video():
    import fullseye_view_video_model as model
    return "video", model.pack(np.random.default_rng(0).integers(0, 99, (6, 60, 80), np.uint8), kind="video", curve="mean"), "axis"


def of_features():
    _picture, labels, _d = bores()
    return "features", view.pack(labels, kind="features"), "table.viewport()"


def of_formula():
    from test_view_formula_2026_12_27 import CIRCLE, values
    return "formula", view.pack(CIRCLE, kind="formula", values=values()), "canvas.viewport()"


def of_lens():
    from fullseye_view_lens_model import LensModel, pack
    return "lens", pack(LensModel()), "head"


@pytest.mark.parametrize("make", (of_video, of_features, of_formula, of_lens))
def test_every_kind_of_window(app, make):  # noqa: F811
    """Narrow: something is cut, and its tooltip begins with the whole of it. Very wide: nothing is cut."""
    kind, item, path = make()
    one = opened(kind, item, (500 if kind == "lens" else 260, 420))
    if kind == "features":                                       # a heading is as wide as its words until somebody makes it narrow
        one.table.column_width = lambda _key: 24 if one.width() < 1000 else 300
    place = eval("one." + path, {"one": one})
    watcher = place.cut_texts
    one.setMinimumSize(0, 0)
    found = []
    for width in range(one.width(), 60, -20):                    # where something is cut depends on the font of the system
        one.resize(width, 420)
        settled(app)
        found = [(r, w) for r, w in watcher.search(None) if place.rect().contains(middle(r))]
        if found:
            break
    assert found, kind
    told = rest(watcher, middle(found[0][0]))
    assert told and any(tips.plain(w)[:20] in told for _r, w in found)
    one.resize(4000, 900)
    settled(app)
    wide = {w for r, w in watcher.search(None)}
    assert len(wide) < len({w for _r, w in found}) or not wide, wide
    if hasattr(one, "release"):
        one.release()
    one.close()


@pytest.fixture
def table(app, monkeypatch):  # noqa: F811
    """A feature window with the histograms of its columns; the choices of the person are not touched."""
    import fullseye_view_tools as tools
    kept = {}
    monkeypatch.setattr(tools, "read_part", lambda name: kept.get(name, {}))
    monkeypatch.setattr(tools, "write_part", lambda name, part: kept.update({name: part}) or True)
    monkeypatch.setattr(tips, "_on", None)
    _kind, item, _path = of_features()
    one = opened("features", item, (900, 760))
    one.kept = kept
    yield one
    one.close()


def bars_of(one, key="area"):
    x, wide = next((a, w) for k, a, w in one.table.places() if k == key)
    return x, wide, one.table.bars_of(x, wide).center()


def click(one, point, double=False):
    from PySide6 import QtCore, QtTest, QtWidgets
    left = QtCore.Qt.MouseButton.LeftButton
    QtTest.QTest.mouseClick(one.table.viewport(), left, pos=point)
    if double:
        QtTest.QTest.mouseDClick(one.table.viewport(), left, pos=point)
        QtTest.QTest.mouseRelease(one.table.viewport(), left, pos=point)
    settled(QtWidgets.QApplication.instance())


@pytest.mark.parametrize("key", ("area", "rect_width"))
def test_one_and_two_clicks_on_a_small_histogram(table, key):
    point = bars_of(table, key)[2]
    low, high = table.model.statistics(key)["min"], table.model.statistics(key)["max"]
    click(table, point)
    assert table.closer.isVisible() and table.closer.key == key
    table.closer.hide()
    click(table, point, double=True)                             # no range: it is open as after one click, and nothing else has happened
    assert table.closer.isVisible() and table.model.condition.span(key) is None
    table.closer.hide()
    table._ranged(key, low, (low + high) / 2, False)
    click(table, point, double=True)                             # with a range: only the range goes
    assert table.model.condition.span(key) is None and table.closer.isHidden()
    table._ranged(key, low, (low + high) / 2, False)
    table.table.open_large(key)
    click(table, point, double=True)                             # it was open before: it stays
    assert table.model.condition.span(key) is None and table.closer.isVisible()


def test_the_buttons_over_a_small_histogram(table, app):  # noqa: F811
    from PySide6 import QtTest
    x, wide, point = bars_of(table)
    view_, before = table.table.viewport(), table.table.viewport().grab().toImage()
    assert set(table.table.buttons("area", x, wide)) == {"open"}
    QtTest.QTest.mouseMove(view_, point)
    settled(app)
    table.table._hover = "area"
    assert view_.grab().toImage() != before                      # they are seen while the mouse is on the column
    click(table, table.table.buttons("area", x, wide)["open"].center(), double=True)
    assert table.closer.isVisible() and table.closer.key == "area"
    table.closer.hide()
    table._ranged("area", 1, 300, False)
    boxes = table.table.buttons("area", x, wide)
    assert not boxes["open"].intersects(boxes["clear"]) and not any(b.intersects(table.table.bars_of(x, wide)) for b in boxes.values())
    click(table, boxes["clear"].center())
    assert table.model.condition.span("area") is None and table.closer.isHidden()
    table.table.meant = "area"
    menu = {a.text(): a for a in table.menu_actions() if a is not None}
    next(a for t, a in menu.items() if t.endswith("Open a large histogram")).trigger()
    assert table.closer.isVisible()


def test_the_hint_comes_later_and_can_be_turned_off(table, app):  # noqa: F811
    from PySide6 import QtCore, QtGui, QtWidgets
    watcher, point = table.table.viewport().cut_texts, bars_of(table)[2]

    def rested():
        QtWidgets.QToolTip.hideText()
        QtWidgets.QToolTip.showText(QtCore.QPoint(0, 0), "")
        event = QtGui.QHelpEvent(QtCore.QEvent.Type.ToolTip, point, watcher.of.mapToGlobal(point))
        watcher.eventFilter(watcher.of, event)
        first, active = QtWidgets.QToolTip.text(), watcher.timer.isActive()
        watcher.timer.stop()
        watcher.later()
        return first, active, QtWidgets.QToolTip.text()
    first, active, then = rested()
    assert "Drag" not in first and active and then.startswith("Drag: choose a range") and "Double" not in then
    table._ranged("area", 1, 300, False)
    assert rested()[2].split("\n")[1] == "Double click: remove the range"
    tips.set_hints(False)
    assert table.kept["hints"] == {"on": False} and rested()[1] is False
    tips.set_hints(True)
    watcher.waits = point, QtGui.QCursor.pos() + QtCore.QPoint(3, 0)                       # the mouse has gone on
    QtWidgets.QToolTip.hideText()
    watcher.later()
    assert watcher.waits is not None
    assert table.closer.bars.cut_texts.hint(point)[1].startswith("Drag: choose")


def test_the_tabs(pane, app):  # noqa: F811
    pane.set_content(view.pack(np.zeros((100, 100), np.uint8)), 1)
    pane.insets.add(title=LONG, blocks=[{"text": "x"}])
    pane.command("inset full 1")
    pane.resize(300, 400)
    settled(app)
    watcher = pane.tabs.cut_texts
    assert "cooling bores" in rest(watcher, middle(pane.tabs.tabRect(1))) and pane.tabs.tabToolTip(1) == "" and "Esc" in pane.tabs.tabToolTip(0)
    pane.insets.change(1, title="R & D")                         # a tab is never wider than 320 pixels: only another title fits
    pane.resize(1200, 400)
    settled(app)
    assert not watcher.search(None) and rest(watcher, middle(pane.tabs.tabRect(1))) is None


def test_the_line_of_times(app):  # noqa: F811
    from PySide6 import QtCore, QtGui, QtWidgets
    import fullseye_time_widget
    row = fullseye_time_widget.row_class(QtWidgets, QtGui, QtCore)()
    row.set({"steps": [["a long name of the first step", 3.0], ["another one", 5.0]], "ms": 8.0})
    row.show()
    tips_seen = []
    for width in (120, 1600, 120):
        row.resize(width, row.height())
        settled(app)
        row.grab()
        tips_seen.append(row.tip)
    assert tips_seen[1] == "" and tips_seen[0] == tips_seen[2] == tips.plain(row.text()) != ""
    row.close()


def test_the_line_and_the_list_of_a_window_change_with_width_and_language(person):  # noqa: F811
    wait = "QtTest.QTest.qWait(60)"
    img = np.zeros((90, 120), np.uint8)
    name = "median 5 x 5 after the correction of the shading"
    view.show(img, "short", place=(0, 0, 900, 500))
    view.show(img + 1, name)
    tip = person.does("[windows[1].strip.item(i).toolTip() for i in range(2)]")
    assert tip == ["", name]
    line = "[windows[1].line.toolTip(), windows[1].line.text(), windows[1].line.whole]"
    person.does("[windows[1].line.setText('one two three four five six seven eight nine ten eleven twelve'), windows[1].resize(300, 400), %s] and None" % wait)
    told, seen, whole = person.does(line)
    assert told == whole != seen
    person.does("[windows[1].resize(1400, 500), windows[1].line.setText('one two three four five six seven eight nine ten eleven twelve'), %s] and None" % wait)
    told, seen, whole = person.does(line)
    assert told == "" and seen == whole


from _view_desk import desk  # noqa: E402, F401
from test_windows_134_2026_12_25 import person  # noqa: E402, F401
