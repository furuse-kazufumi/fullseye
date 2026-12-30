# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Windows for coloured text, tables, numbers and graphs: what is shown, what is copied, and what never happens.

Everything runs on the offscreen platform of Qt: it has a clipboard of its own and no window appears.
"""
from __future__ import annotations

import csv
import datetime
import io
import json
import os
import re
import subprocess
import sys
import time

import numpy as np
import pytest

import fullseye_view
import fullseye_view_place as places
import fullseye_view_service
import fullseye_view_text as v
import fullseye_view_words

LANGUAGES = ("ja", "zh", "tw", "ko", "de", "hi")
ROWS = [{"grain": 1, "area": 812.4375, "p": 1.2e-9, "note": "=1+1"},
        {"grain": 2, "area": 640.0, "p": 0.25, "note": "日本語 <b> & \"q\""},
        {"grain": 3, "area": None, "p": 3.0, "note": "two\nlines"}]


@pytest.fixture
def pane(monkeypatch):
    """``pane(item)`` makes the inside of a window for this content."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore, QtGui

    import fullseye_view_widget
    app = widgets.QApplication.instance() or widgets.QApplication(["test"])
    if app.platformName() not in ("offscreen", "minimal"):
        pytest.skip("the clipboard of the person stays untouched")
    monkeypatch.setattr(fullseye_view_widget, "_language", "en")
    frames = []

    def make(item, width=640, height=420):
        frame = widgets.QWidget()
        one = v.pane_class(widgets, QtGui, QtCore, item["kind"])(frame)
        layout = widgets.QVBoxLayout(frame)
        layout.addWidget(one)
        frame.resize(width, height)
        frame.show()
        one.set_content(item, 1)
        app.processEvents()
        frames.append(frame)
        return one
    yield make
    QtGui.QGuiApplication.clipboard().clear()                    # Python data left there would be asked for after the end of Python
    for frame in frames:
        frame.close()
        frame.deleteLater()
    app.processEvents()


def clipboard():
    from PySide6 import QtGui
    return QtGui.QGuiApplication.clipboard().mimeData()


# --------------------------------------------------------------------------- #
# text
# --------------------------------------------------------------------------- #
def test_what_an_agent_writes_is_shown_with_its_colours(pane):
    text = pane(v.pack("# Result\n\n<span style=\"color:red\">**5** of 37</span> are `too` large\n\n| a | b |\n|---|--:|\n| 1 | 2 |\n\n- 日本語", "text"))
    page = text.canvas.document()
    assert [w in page.toPlainText() for w in ("Result", "5 of 37 are too large", "日本語")] == [True] * 3
    assert "**" not in page.toPlainText() and "<span" not in page.toPlainText()
    assert text.copy() and "color:#" in clipboard().html().replace(" ", "")
    assert text.copy("markdown") and clipboard().text().startswith("# Result")
    log = pane(v.pack("\x1b[32mOK\x1b[0m    12\n\x1b[1;31mERROR\x1b[0m 7\n", "text"))
    assert log.canvas.toPlainText().splitlines()[:2] == ["OK    12", "ERROR 7"]


def test_a_text_runs_nothing_and_loads_nothing(pane, tmp_path):
    secret = tmp_path / "secret.png"
    secret.write_bytes(b"\x89PNG")
    source = ('<script>alert(1)</script><img src="http://example.org/x.png" onerror="run()"><iframe src="http://example.org"></iframe>\n\n'
              "![picture](%s) [link](https://example.org/a) <a href=\"file:///etc/passwd\">b</a> <style>* {color: red}</style>end" % secret.as_uri())
    text = pane(v.pack(source, "text"))
    from PySide6 import QtCore, QtGui
    html = text.canvas.document().toHtml()
    assert not re.search(r"<(script|iframe|img)|onerror|alert\(1\)</script", html)
    for kind in (QtGui.QTextDocument.ResourceType.ImageResource, QtGui.QTextDocument.ResourceType.StyleSheetResource):
        assert not text.canvas.loadResource(int(kind.value), QtCore.QUrl(secret.as_uri()))
    assert not getattr(text.canvas, "openExternalLinks", lambda: False)() and not getattr(text.canvas, "openLinks", lambda: False)()
    text.copy()
    assert not re.search(r"<(script|iframe|img)|onerror", clipboard().html())


def test_a_running_log_keeps_its_end_in_view_until_the_person_scrolls(pane):
    first = v.pack("".join("line %d\n" % i for i in range(200)), "text")
    log = pane(first)
    bar = log.canvas.verticalScrollBar()
    assert bar.value() == 0 < bar.maximum()                      # a new text begins at its first line
    longer = log.join(first, v.pack("line 200\nline 201\n", "text", append=True))
    log.set_content(longer, 2, keep=True)
    assert bar.value() == bar.maximum() and log.canvas.toPlainText().rstrip().endswith("line 201")
    bar.setValue(10)
    log.set_content(log.join(longer, v.pack("line 202\n", "text", append=True)), 3, keep=True)
    assert bar.value() == 10 and "line 202" in log.canvas.toPlainText()


# --------------------------------------------------------------------------- #
# table
# --------------------------------------------------------------------------- #
def test_the_usual_forms_of_a_table_are_the_same_table(tmp_path):
    columns = {"grain": [1, 2, 3], "area": [812.5, 640.0, 91.25]}
    rows = [dict(zip(columns, r)) for r in zip(*columns.values())]
    record = np.array(list(zip(*columns.values())), dtype=[("grain", int), ("area", float)])
    text = "grain,area\n1,812.5\n2,640\n3,91.25\n"
    (tmp_path / "t.csv").write_text(text, encoding="utf-8-sig")
    (tmp_path / "t.txt").write_text(text.replace(",", "   "), encoding="utf-8")
    for value in (columns, rows, record, text, tmp_path / "t.csv", tmp_path / "t.txt", json.dumps(rows), {"rows": rows}, {"columns": columns},
                  {"columns": ["grain", "area"], "rows": [list(r) for r in zip(*columns.values())]}):
        table = v.Table(v.pack(value, "table"))
        assert (table.names, table.rows) == (["grain", "area"], 3), value
        assert [table.value(r, 1) for r in range(3)] == columns["area"], value


def test_limits_give_a_sign_and_a_word_and_not_only_a_colour():
    item = v.pack(ROWS, "table", units={"area": "px"}, limits={"area": [0, 800]})
    table = v.Table(item)
    assert [v.STATE_NAMES[table.state(r)] for r in range(3)] == ["not ok", "ok", "error"]
    assert "3 rows x 4 columns: grain, area [px], p, note" in v.contents(item) and "1 not ok" in v.contents(item)
    assert "NG" not in table.markdown() and "not OK" in table.markdown()
    with pytest.raises(ValueError, match="no column 'aera'.*area"):
        v.pack(ROWS, "table", limits={"aera": [0, 800]})


def test_copied_cells_are_right_for_excel_and_for_an_editor(pane):
    table = pane(v.pack(ROWS, "table", units={"area": "px"}))
    assert table.copy()
    lines = list(csv.reader(io.StringIO(clipboard().text()), delimiter="\t"))
    assert lines[0] == ["grain", "area [px]", "p", "note"] and lines[1][:2] == ["1", "812.4375"] and float(lines[1][2]) == 1.2e-9
    html = clipboard().html()
    assert "812.4375" in html and re.search(r"mso-number-format:[^;>]*\\@[^>]*>=1\+1<", html), "a text that begins with = stays a text"
    assert "日本語 &lt;b&gt; &amp;" in html
    table.choose(np.array([1]), [1, 3])
    assert table.copy() and clipboard().text().splitlines()[-1].split("\t")[0] == "640"
    assert table.marked()["rows"] == [2] and table.marked()["columns"] == ["area", "note"]
    assert table.copy("picture light") and clipboard().hasImage()


def test_a_saved_table_is_read_rightly_by_excel(pane, tmp_path):
    path = tmp_path / "t.csv"
    pane(v.pack(ROWS, "table")).save(str(path))
    data = path.read_bytes()
    assert data.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))
    assert rows[1][1] == "812.4375" and rows[2][3].startswith("日本語") and not rows[1][3].startswith("="), rows


def test_a_click_on_the_header_sorts_and_a_large_table_opens_at_once(pane):
    values = np.random.default_rng(1).permutation(100_000)
    table = pane(v.pack({"n": np.arange(100_000), "value": values}, "table"))
    assert table.model.rowCount() == 100_000
    from PySide6 import QtCore, QtTest
    header = table.canvas.horizontalHeader()
    ends = []
    for _ in range(2):
        QtTest.QTest.mouseClick(header.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(header.sectionViewportPosition(1) + 12, 8))
        ends.append([table.table.value(int(table.model.order[i]), 1) for i in (0, -1)])
    assert sorted(ends) == [[0, 99_999], [99_999, 0]]


def test_a_file_as_loggers_write_it():
    """Lines about the device, the names, the units, numbers, a word where the sensor was open, a last line."""
    text = ("Maker,ACME Logger\nStart,2026/12/25 04:00:00\nSampling,0.5 s\n\nNo.,Time,CH1,CH2\n,s,V,degC\n"
            "1,0.0,1.25,23.5\n2,0.5,1.5,BURNOUT\n3,1.0,1.75,24.5\nEnd of data\n")
    item = v.pack(text, "table")
    table = v.Table(item)
    assert table.names == ["No.", "Time", "CH1", "CH2"] and [h["unit"] for h in table.columns] == ["", "s", "V", "degC"]
    assert [table.value(r, 2) for r in range(3)] == [1.25, 1.5, 1.75] and table.value(1, 3) == "BURNOUT"
    assert "ACME Logger" in v.contents(item) and v.contents(v.pack(text, "graph")).endswith("cells without a number: 1 (BURNOUT)")
    graph = v.Graph(v.pack(text, "graph", x="Time"))
    assert graph.xlabel == "Time [s]" and [s["name"] for s in graph.series][-1] == "CH2 [degC]" and np.isnan(graph.series[-1]["y"][1])
    plain = v.Table(v.pack("name,value\nA,\nB,5\nC,6\n", "table"))   # a table whose first line has no number is no such file
    assert plain.names == ["name", "value"] and plain.rows == 3


def test_half_of_a_number_is_never_drawn(pane):
    """In a small tile the figures become smaller; they never end in "0.2..."."""
    from PySide6 import QtCore, QtGui, QtWidgets
    number = pane(v.pack([{"value": 0.2410041, "unit": "mm"}, {"value": 1234567.5}], "number"))
    written = []

    class Painter(QtGui.QPainter):
        def drawText(self, *args):
            written.extend(a for a in args if isinstance(a, str))
            super().drawText(*args)
    for width in range(60, 700, 9):
        for height in (50, 120, 300):
            picture = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
            painter = Painter(picture)
            v.draw_numbers(painter, QtGui, QtCore, width, height, number.tiles, number.look, QtWidgets.QApplication.font(), v._state_words())
            painter.end()
    figures = {text for text in written if any(c.isdigit() for c in text)}
    assert figures == {t["text"] for t in number.tiles}, figures
    line = "area: 44490.67   \u00b7   column: 186.5662"            # the bottom line of a narrow window
    ends = {fullseye_view_service.shortened(line, end) for end in range(len(line))}
    assert {w for text in ends for w in text.split() if any(c.isdigit() for c in w)} == {"44490.67"} and "area: 44490.67 \u2026" in ends


def test_a_window_finds_its_place_beside_a_terminal(pane):
    """The size that these windows ask for has a third number, the largest zoom; a picture has two."""
    screen = {"number": 1, "x": 0, "y": 0, "width": 1920, "height": 1080, "free": [0, 0, 1920, 1040], "scaling": 1.0, "main": True}
    for kind, value in (("text", "# A\n\nb"), ("table", [{"a": 1.5, "b": "x"}]), ("number", 3.02), ("graph", [3, 5, 4])):
        wish = pane(v.pack(value, kind)).wish()
        for terminal in ([0, 0, 1920, 1040], [0, 0, 900, 1040]):         # maximized, in the left half
            x, y, width, height = places.with_terminal([screen], terminal, wish)[0]["alone"]
            assert x >= 883 and places.empty_part([x, y, width, height], [[x, y, width, 300]], wish)[1] == 300, (kind, terminal)
        x, y, width, height = places.free_spot(wish, [screen], [])
        assert 0 <= x and x + width <= 1920 and 0 <= y and y + height <= 1040, kind


def test_what_is_one_series_of_a_graph():
    """A list of lists: every list a line; points; (x, y); what numpy.histogram gives; values that no bar holds are named."""
    def series(value, **words):
        return [(s["name"], np.asarray(s["y"]).tolist()) for s in v.Graph(v.pack(value, "graph", **words)).series]
    assert series([[3, 5, 4], [2, 2, 1]]) == [("series 1", [3, 5, 4]), ("series 2", [2, 2, 1])]
    assert series([[3, 5, 4], [2, 2, 1]], names=["before", "after"])[1] == ("after", [2, 2, 1])
    assert series([[0, 1], [1, 3], [2, 5]]) == [("", [1, 3, 5])]
    assert series((np.arange(4.0), np.arange(4.0) ** 2)) == [("", [0, 1, 4, 9])]
    assert len(series(np.zeros((100, 3)))) == len(series(np.zeros((3, 100)))) == 3
    counts = np.histogram([1, 1, 2, 5], 4)
    assert series(counts) == [("", counts[0].tolist())]
    assert v.contents(v.pack([1, 1, 2, 5], "graph", style="histogram", bins=[0, 2, 3])) == "histogram of 3 values in 2 bins; values outside of the bins: 1"


def test_the_result_of_a_measurement_is_a_table():
    from blob2d import blob_features, blob_label
    mask = np.zeros((40, 60), bool)
    mask[5:15, 5:15] = mask[20:30, 30:50] = True
    result = blob_features(blob_label(mask))
    assert v.of_result(result) == "table"
    item = v.pack(result, "table", columns=["label", "area"], limits={"area": [0, 150]})
    table = v.Table(item)
    assert [table.value(r, 1) for r in range(2)] == [100, 200] and [v.STATE_NAMES[table.state(r)] for r in range(2)] == ["ok", "not ok"]


# --------------------------------------------------------------------------- #
# number and graph
# --------------------------------------------------------------------------- #
def test_a_number_says_what_it_is_and_whether_it_is_good(pane):
    item = v.pack(3.0817, "number", name="Width", unit="mm", limits=[2.95, 3.05])
    assert re.search(r"Width: 3\.0817 mm .*not ok", v.contents(item))
    number = pane(item)
    assert number.copy() and re.search(r"Width.*3\.0817.*mm.*not OK", clipboard().text().replace("\n", " "))
    with pytest.raises(ValueError, match="limits are"):
        v.pack(3, "number", limits="wide")


def test_a_graph_uses_the_times_of_a_file_and_says_what_it_leaves_out(tmp_path):
    begin = datetime.datetime(2026, 12, 24, 23, 59, 30)
    lines = ["%s,%d,run %d" % (begin + datetime.timedelta(seconds=20 * i), i * i, i) for i in range(6)]
    graph = v.Graph(v.pack("time,value,name\n" + "\n".join(lines), "graph"))
    assert graph.time == "date" and np.diff(graph.series[0]["x"]).tolist() == [20.0] * 5
    assert v.time_text(float(graph.series[0]["x"][2])) == "2026-12-25 00:00:10"
    said = v.contents(v.pack("time,value,name\n" + "\n".join(lines), "graph"))
    assert "2026-12-24 23:59:30 to 2026-12-25 00:01:10" in said and "not drawn: name" in said
    assert "drawn against the row number" in v.contents(v.pack("n,part\n3,A\n5,B\n4,C", "graph"))
    (tmp_path / "blanks.txt").write_text("# t  a  b\n0.0  1  2\n0.5  3  4\n1.0  5  6\n", encoding="utf-8")
    graph = v.Graph(v.pack(tmp_path / "blanks.txt", "graph"))
    assert [s["name"] for s in graph.series] == ["a", "b"] and graph.series[1]["x"].tolist() == [0, 0.5, 1] and graph.xlabel == "t"


@pytest.mark.parametrize("theme", ["panel", "instrument"])
@pytest.mark.parametrize("size", [(170, 110), (900, 500)])
def test_a_graph_is_drawn_at_every_size_and_copied_as_a_picture(pane, monkeypatch, theme, size):
    import studio_theme
    monkeypatch.setitem(studio_theme._STATE, "theme", theme)
    graph = pane(v.pack({"before": [3, 5, 4], "after": [2, None, 1]}, "graph", ylabel="error [px]", limits=[None, 4.5]), *size)
    drawn = {light: graph.picture(light, 2.0)[0] for light in (False, True)}
    assert drawn[True].width() >= 2 * size[0] * 0.8, "twice as sharp as the screen"
    assert drawn[True].pixelColor(2, 2).lightness() > 200, "light colours for a report"
    assert (drawn[False].pixelColor(2, 2).lightness() < 80) == (theme == "instrument")
    assert graph.copy() and clipboard().hasImage()
    assert graph.copy("cells") and clipboard().text().splitlines()[1].split("\t")[1:] == ["3", "2"]


# --------------------------------------------------------------------------- #
# words of the calls
# --------------------------------------------------------------------------- #
def test_show_without_a_screen_says_why_and_opens_nothing(monkeypatch):
    monkeypatch.delenv("FULLSEYE_VIEW_OFFSCREEN", raising=False)
    answer = fullseye_view.show(table=ROWS, limits={"area": [0, 800]})
    assert not answer and "a test is running" in str(answer) and "3 rows x 4 columns" in answer["content"]
    with pytest.raises(ValueError, match="one call"):
        fullseye_view.show(text="a", table=ROWS)
    with pytest.raises((TypeError, ValueError), match="colour"):
        fullseye_view.show(table=ROWS, colour="red")


def test_the_command_line_takes_the_same_words(tmp_path):
    parser = fullseye_view.show_parser()
    read = lambda line, data=None: v.from_arguments(parser.parse_args(line), None if data is None else io.StringIO(data))   # noqa: E731
    assert read(["--number", "3.02", "--name", "Width", "--unit", "mm", "--limits", "2.95,3.05"]) == {
        "number": 3.02, "name": "Width", "unit": "mm", "limits": [2.95, 3.05]}
    assert read(["t.csv", "--limits", "area=0:800"])["limits"] == {"area": [0.0, 800.0]}
    assert read(["t.csv", "--x", "time"]) == {"graph": "t.csv", "x": "time"}
    assert read(["-"], "# Title\n\ntext") == {"text": "# Title\n\ntext", "format": "markdown"}
    assert read(["--text", "two\\nlines"]) == {"text": "two\nlines"}


def test_both_profiles_of_the_mcp_server_offer_it_without_a_new_tool():
    from fullseye.mcp import server
    names = [n for n in server.TOOLS if "show" in n or "window" in n]
    assert sorted(names) == ["fullseye_show", "fullseye_windows"]
    for profile in ("full", "minimal"):
        listed = {t["name"]: t["inputSchema"]["properties"] for t in server.handle_tools_list({"profile": profile})["tools"]}
        assert {"text", "table", "number", "graph", "window", "place"} <= set(listed["fullseye_show"])
        assert {"action", "window"} <= set(listed["fullseye_windows"])
    words = v.fold({"table": ROWS, "unit": {"area": "px"}, "limits": {"area": [0, 800]}, "window": "t"})
    assert words == {"table": {"rows": ROWS, "units": {"area": "px"}, "limits": {"area": [0, 800]}}, "window": "t"}
    picture = np.zeros((300, 400), np.uint8)
    with pytest.raises(ValueError, match=r"picture of 300 x 400.*show\(handle"):
        v.from_call({"table": "fullseye://img/0123456789abcdef"}, handle=lambda name: picture)


def test_the_search_answers_with_the_window():
    from fullseye.opsearch import search_ops
    for question in ("show a table", "display text in a window", "show grains.csv", "plot a curve", "表を窓に出したい", "グラフを表示して", "显示表格",
                     "顯示圖表", "표를 보여줘", "Tabelle anzeigen", "तालिका दिखाओ"):
        assert fullseye_view_words.rows(question, "mcp")[0]["name"] == "show", question
    for question in ("read text", "table", "graph cut", "show the edges", "show histogram", "log"):      # questions about something else
        assert fullseye_view_words.rows(question) == [], question
    first = search_ops("show a table", 3)["ops"][0]
    assert first["name"] == "show" and "fullseye.show(table=rows)" in first["next_call"]


def test_every_word_of_the_windows_has_all_languages():
    path = os.path.join(os.path.dirname(os.path.abspath(v.__file__)), "studio_assets", "fullseye_view_text_i18n.json")
    with open(path, encoding="utf-8") as fh:
        words = json.load(fh)["strings"]
    with open(v.__file__, encoding="utf-8") as fh:
        source = fh.read()
    used = set(re.findall(r'\btr\("([^"\\]+)"\)', source)) | set(re.findall(r'action\("\w+", "([^"\\]+)"', source)) | set(v.STATE_WORDS[1:])
    assert len(used) > 40 and not used - set(words), used - set(words)
    for text, said in words.items():
        assert all(said.get(code) and said[code].count("%s") == text.count("%s") for code in LANGUAGES), text


# --------------------------------------------------------------------------- #
# through the process with the windows
# --------------------------------------------------------------------------- #
def test_from_the_call_to_the_window_and_back(tmp_path):
    pytest.importorskip("PySide6.QtNetwork")
    script = """
import sys, tempfile
tempfile.tempdir = sys.argv[1]                                   # a viewer process of its own
import fullseye_view as f
one = f.show(table=[{"grain": 1, "area": 812.5}, {"grain": 2, "area": 640}], limits={"area": [0, 800]}, title="Grains")
f.show(text="first", append=True, window="log"); two = f.show(text="second", append=True, window="log")
print(bool(one), one["window"], one["name"], two["content"]); print(f.windows())
f.windows("copy", "table", what="tsv"); f.windows("save", "table", path=sys.argv[1] + "/out.csv")
print(f.windows("close", "all"))
"""
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "FULLSEYE_VIEW_OFFSCREEN": "1", "PYTHONUTF8": "1", "FULLSEYE_LANG": "en",
           "PYTHONPATH": os.path.dirname(os.path.abspath(v.__file__))}
    env.pop("PYTEST_CURRENT_TEST", None)
    done = subprocess.run([sys.executable, "-c", script, str(tmp_path)], capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    assert "True W1 table text, 2 lines" in done.stdout and "2 rows x 2 columns: grain, area; 1 not ok, 1 ok" in done.stdout, done.stdout
    assert done.stdout.count("text, 2 lines") == 2 and "closed W1: table, W2: log" in done.stdout, done.stdout
    assert (tmp_path / "out.csv").read_text(encoding="utf-8-sig").splitlines()[1].endswith("1,812.5")


def test_a_line_without_an_end_stands_in_pieces_and_copies_have_no_trace_of_them():
    for text in ("a" * 10_000, "word " * 5000, "x\n" + "失敗" * 6000 + "\nlast", "e\u0301" * 5000, "short\n" * 9000):
        made, _ = v.in_pieces(text)
        assert max(map(len, made.replace(v.CUT, "").split("\n"))) <= v.PIECE and made.replace(v.CUT + "\n", "") == text
        first, column = v.in_pieces(text[:4000])                 # the same in two parts, as runs of another colour come
        assert (first + v.in_pieces(text[4000:], column)[0]).replace(v.CUT + "\n", "") == text
    assert v.in_pieces("e\u0301" * 5000)[0].count(v.CUT + "\n\u0301") == 0


@pytest.mark.parametrize("form", ["ansi", "markdown"])
@pytest.mark.parametrize("word", ["a", "a & <b "])
def test_a_long_line_is_shown_soon_and_copied_as_it_is(pane, form, word):
    text = "first\n\n" + (word * 1_000_000)[:1_000_000].strip() + "\n\nlast"
    begin = time.monotonic()
    one = pane(v.pack(text, format=form))
    one.grab()
    assert time.monotonic() - begin < 20                         # it took a minute or two
    assert one.form == form and one.plain().split() == text.split()
    one.canvas.selectAll()
    assert one.selected().split() == text.split()
    whole = one.web(everything=True)
    assert v.CUT not in whole and re.sub("<[^>]*>", "", whole[whole.index("<body"):]).count("a") >= text.count("a")
    if form == "ansi":
        one.go_to(5)
        assert one.canvas.textCursor().block().text() == "last"


@pytest.mark.parametrize("low, high", [(1e12, 1e12 + 100), (1 - 1e-12, 1 + 1e-12), (-1e12 - 100, -1e12), (123456789012, 123456789013)])
def test_the_ticks_of_a_narrow_axis_can_be_told_apart(low, high):
    ticks, labels, factor = v._axis(low, high, 5, False)
    assert len(set(labels)) == len(labels) >= 2 and factor
    scale = 10.0 ** int(re.search("\u00d710(\\S+)", factor)[1].translate(str.maketrans("\u207b\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079", "-0123456789"))) if "\u00d7" in factor else 1.0
    base = re.search("[+\u2212]([\\d.e+]+)$", factor)
    base = float(base[0].replace("\u2212", "-")) if base else 0.0
    for tick, label in zip(ticks, labels):                       # what is read is the place of the tick
        assert abs(base + float(label.replace("\u2212", "-").replace(",", "")) * scale - tick) < 0.02 * (high - low)


def test_real_numbers_without_limits_go_from_0_to_1():
    import fullseye_view_widget as widget
    ramp = np.array([[0.0, 0.25, 0.5, 1.0]], np.float32)
    assert np.abs(widget.eight_bit(ramp, {}).astype(int) - [[0, 64, 128, 255]]).max() <= 1
    assert widget.eight_bit((ramp * 255).astype(np.uint8), {}).tolist() == [[0, 63, 127, 255]]


@pytest.mark.parametrize("form", ["ansi", "markdown"])
@pytest.mark.parametrize("long", [False, True])
def test_signs_without_width_that_the_text_has_itself_stay(pane, form, long):
    """The window marks where it has cut a long line. A text with the same signs, also at the end of a line, must come back as it was."""
    for sign in ("\u2060\u2060", "\u2060\u2063\u2064\u2062\u2061" * 2):
        lines = ["a" + sign, "b" + sign + "c", "x" * (9000 if long else 9) + sign, "last"]
        text = ("\n\n" if form == "markdown" else "\n").join(lines)
        one = pane(v.pack(text, format=form))
        assert one.plain().split() == lines
        one.canvas.selectAll()
        assert one.selected().split() == lines
        assert one.web(everything=True).count("\u2060") == text.count("\u2060")
        if form == "ansi":
            assert one.plain() == text
    red = pane(v.pack("a\u2060\x1b[31m\u2060\nb" + "y" * 5000, format="ansi"))   # the two signs stand together only in the window
    assert red.plain() == "a\u2060\u2060\nb" + "y" * 5000
