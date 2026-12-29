"""What an audit of 1.3.11 has found in the windows: a test for each."""
import json
import os
import subprocess
import sys

import numpy as np
import pytest

pytest.importorskip("PySide6.QtWidgets")

import fullseye_view as view  # noqa: E402
import fullseye_view_guide as guide  # noqa: E402
import fullseye_view_insets_model as insets  # noqa: E402
import fullseye_view_tips as tips  # noqa: E402
import fullseye_view_widget as widget  # noqa: E402
from _view_desk import desk, empty_clipboard  # noqa: E402, F401
from test_view_insets_2026_12_28 import app, pane, settled  # noqa: E402, F401
from test_view_tips_2026_12_28 import opened, table  # noqa: E402, F401
from test_windows_134_2026_12_25 import person  # noqa: E402, F401

PICTURE = np.arange(200 * 260, dtype=np.uint16).reshape(200, 260).astype(np.uint8)


def test_the_picture_of_a_table_has_no_button_of_the_mouse(table, app, monkeypatch):  # noqa: F811
    from PySide6 import QtGui
    got = []
    monkeypatch.setattr(type(table.canvas), "grab", type(table.canvas).grab)
    head = next(w for w in table.findChildren(type(table.canvas).__mro__[0]) if hasattr(w, "_hover")) if hasattr(table.canvas, "_hover") else next(
        w for w in table.findChildren(object) if hasattr(w, "_draw_buttons"))
    import fullseye_view_features_pane as features
    monkeypatch.setattr(features, "to_clipboard", lambda *a, **k: got.append(a) or None)
    real = QtGui.QImage.save
    seen = []
    monkeypatch.setattr(QtGui.QImage, "save", lambda image, *a: seen.append(image.copy()) or real(image, *a))
    for over in (None, "area"):
        head._hover = over
        try:
            table.copy("picture")
        except Exception:  # noqa: BLE001 - the clipboard is not what is tested
            pass
    assert len(seen) == 2 and seen[0] == seen[1] and head._hover == "area"


def test_a_tool_is_put_down_by_another_action_and_another_picture(pane, app, monkeypatch):  # noqa: F811
    pane.set_content(view.pack(PICTURE), 1)
    settled(app)
    act = pane.actions_by_name
    act["mark_area"].trigger()
    act["zoom_in"].trigger()
    assert pane.canvas.arm == "area"                             # to look closer is part of it
    act["fit"].trigger()
    assert pane.canvas.arm is None
    act["mark_area"].trigger()
    pane.set_content(view.pack(PICTURE + 1), 2)                  # one after the other, as from a camera: the tool stays usable
    assert pane.canvas.arm == "area"
    pane._came -= widget.LIVE_SECONDS + 1
    pane.set_content(view.pack(PICTURE + 2), 3)
    assert pane.canvas.arm is None
    act["mark_line"].trigger()
    act["mark_area"].trigger()
    assert pane.canvas.arm == "area"
    act["mark_area"].trigger()
    assert pane.canvas.arm is None


@pytest.fixture
def kept(tmp_path, monkeypatch):
    monkeypatch.setenv("FULLSEYE_WINDOWS", str(tmp_path / "windows.json"))
    monkeypatch.setattr(guide, "_here", {"told": 0, "off": False})
    return tmp_path / "windows.json"


def test_the_line_stays_away_also_when_nothing_can_be_written(kept, monkeypatch):
    import fullseye_view_tools as tools
    monkeypatch.setattr(tools, "write_part", lambda *_: False)
    assert [guide.claim() for _ in range(5)] == [True] * 3 + [False] * 2
    guide._here.update(told=0)
    assert guide.claim()
    guide.told(off=True)
    assert not guide.to_tell() and not guide.claim()
    guide._here.update(told=0, off=False)
    monkeypatch.setattr(guide.os, "open", lambda *_: (_ for _ in ()).throw(PermissionError()))
    assert [guide.claim() for _ in range(4)] == [True] * 3 + [False]


def test_processes_count_together(kept):
    code = "import fullseye_view_guide as g, time\nn = 0\nfor _ in range(30):\n    n += g.claim()\n    time.sleep(0.005)\nprint(n)"
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    runs = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, env={**os.environ, "PYTHONPATH": root}) for _ in range(3)]
    assert sum(int(r.communicate(timeout=60)[0]) for r in runs) == 3
    assert json.loads(kept.read_text("utf-8"))["guide"]["told"] == 3 and not os.path.exists(str(kept) + ".guide")
    open(str(kept) + ".guide", "w").close()                      # left by a process that was killed
    os.utime(str(kept) + ".guide", (1, 1))
    kept.unlink()
    assert guide.claim()


def test_the_list_is_what_the_window_can_do_now(person):  # noqa: F811
    y, x = np.mgrid[:30, :40]
    view.show(PICTURE, "a", window="a", place=(0, 0, 420, 380))
    view.show(np.random.default_rng(0).normal(size=(300, 3)), "b", window="b", kind="points", place=(0, 0, 420, 380))
    names = "[(e[1], e[3] is None or e[3].isEnabled()) for e in windows[%d].guide_entries()]"
    first, second = dict(person.does(names % 1)), dict(person.does(names % 2))
    assert {"Rename", "Close", "Arrange the windows side by side"} <= set(first) and all(first.values()) and all(second.values())
    assert any(name.split(": ")[-1].startswith("Top") for name in second), sorted(second)
    count = "len(windows[%d].findChildren(QtGui.QAction)) + len(windows[%d].findChildren(QtWidgets.QMenu))"
    for n in (1, 2):
        person.does("[windows[%d].guide_entries() and None for _ in range(3)] and QtTest.QTest.qWait(50)" % n)
        before = person.does(count % (n, n))
        person.does("[windows[%d].guide_entries() and None for _ in range(20)] and QtTest.QTest.qWait(50)" % n)
        assert person.does(count % (n, n)) == before


def test_the_words_follow_the_kind_of_chart():
    said = [guide.rows("chart", view=v)[0][0] for v in ("histogram", "profile", "joint", "scatter")]
    assert len(set(said)) == 3 and "line" in said[1] and said[2] == said[3]


def test_what_does_not_fit_in_the_list_is_a_tooltip(person):  # noqa: F811
    view.show(PICTURE, "a", place=(0, 0, 420, 380))
    person.does("windows[1].show_keys()")
    look = ("(lambda s: [s.resize(300, 400), s.list.setColumnWidth(0, 120), s.measure(), [[i.text(0), i.toolTip(0), s.fontMetrics().horizontalAdvance(i.text(0))] "
            "for k in range(s.list.topLevelItemCount()) for h in [s.list.topLevelItem(k)] for i in map(h.child, range(h.childCount()))]][3])(windows[1].sheet)")
    rows = person.does(look)
    assert all(tip == text for text, tip, wide in rows if wide > 120) and any(tip for _t, tip, _w in rows) and any(not tip for _t, tip, _w in rows)


def test_keys_bring_the_first_line_too(person):  # noqa: F811
    view.show(PICTURE, "a", place=(0, 0, 420, 380))
    person.does("setattr(service.guide, 'claim', lambda: True)")
    press = "[windows[1].activateWindow(), windows[1].pane.canvas.setFocus(), QtTest.QTest.qWait(50), QtTest.QTest.keyClick(windows[1].pane.canvas, QtCore.Qt.Key.Key_%s)] and None"
    for name in ("Shift", "Tab", "Escape"):
        person.does(press % name)
    assert person.does("windows[1].has_told") is False
    person.does(press % "Equal")
    assert person.does("windows[1].has_told") is True


def test_the_line_of_a_small_window_keeps_its_end(pane, app):  # noqa: F811
    item = view.pack(PICTURE)
    item["meta"]["insets"] = [{"title": "x", "target": [100, 90, 40, 30], "blocks": [{"zoom": {}}]}]
    pane.set_content(item, 1)
    settled(app)
    ends = []
    for size in ((900, 700), (520, 420), (420, 520), (900, 700)):
        pane.resize(*size)
        settled(app)
        ends.append(tuple(pane.insets.all[0]["tip"] or ()))
    assert ends[0] and len(set(ends)) == 1


def test_another_title_keeps_the_small_windows(person):  # noqa: F811
    given = [{"title": "x", "target": [100, 90, 40, 30], "blocks": [{"zoom": {}}]}, {"title": "y", "target": [10, 20, 30, 30], "blocks": [{"zoom": {}}]}]
    view.show(PICTURE, "first", window="w", insets=given, place=(0, 0, 620, 520))
    person.does("[windows[1].pane.insets.all[0].update(hidden=True), setattr(windows[1], 'kept', windows[1].pane.insets)] and None")
    view.show(PICTURE, "second", window="w", insets=given, place=(0, 0, 620, 520))
    assert person.does("[windows[1].pane.insets is windows[1].kept, windows[1].pane.insets.all[0].get('hidden')]") == [True, True]
    view.show(PICTURE + 1, "third", window="w", insets=given, place=(0, 0, 620, 520))
    assert person.does("windows[1].pane.insets is windows[1].kept") is False          # another picture starts anew


def test_ten_lines_in_all():
    long = ["\n".join("%s %d" % (name, i) for i in range(12)) for name in ("whole", "about", "hint")]
    done = tips.compose(*long).split("\n")
    assert len(done) == tips.LINES and done[0] == "whole 0" and done[-1] == "hint 2" and any(line.endswith("…") for line in done)
    assert tips.compose("a", "b", "c") == "a\nb\nc"


def test_a_cell_that_is_seen_whole_says_nothing_more(app):  # noqa: F811
    text = "a value of more than thirty letters, all of them seen"
    one = opened("table", view.pack({"words": [text]}, kind="table"), (900, 300))
    assert one.about(0, 0) == ""
    one.close()


def test_the_lens_actions_are_in_hindi(monkeypatch):
    import fullseye_view_lens_words as lens
    monkeypatch.delenv("FULLSEYE_LANG", raising=False)
    monkeypatch.setattr(widget, "_language", "hi")
    assert all(lens.tr(t, lens.language()) == h != t for t, h in lens.HINDI.items())
    monkeypatch.setattr(widget, "_language", "en")
    assert lens.tr("Undo", lens.language()) == "Undo" and insets is not None


def test_the_first_line_names_the_chart_too(person):  # noqa: F811
    view.show(PICTURE, "a", kind="chart", place=(0, 0, 620, 480))
    person.does("[setattr(service.guide, 'claim', lambda: True), setattr(windows[1].pane.model, 'view', 'profile'), windows[1].touched(), QtTest.QTest.qWait(1000)] and None")
    assert "Choose a part of the line" in person.does("windows[1].telling_words.text()")
