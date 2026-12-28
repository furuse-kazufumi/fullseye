# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""数式の窓: 渡した値の読み取り、置く場所、選ぶ・替わる・写す・保存する、そして本物の窓のプロセス・コマンド・MCP。"""
import json
import os
import subprocess
import sys

import pytest
from _view_desk import ai, desk, empty_clipboard  # noqa: F401

import formula
import formula_set
import fullseye_view as view
import fullseye_view_formula_model as model
from fullseye_view_kinds import pack

CIRCLE = r"C = \frac{4\pi A}{P^2}"


def values(area=812.4, error=1.5):
    return {"A": {"value": area, "error": error, "unit": "px^2", "name": "Area", "from": {"op": "blob_features", "window": "coins", "region": 7}},
            "P": {"value": 103.7, "error": 0.3, "unit": "px"}}


def lines_of(value, **options):
    return [model.Line(e) for e in pack(value, kind="formula", **options)["meta"]["lines"]]


# -- the value ------------------------------------------------------------------ #
def test_a_text_is_a_formula_only_when_that_is_said():
    assert pack("E = mc^2 and more")["kind"] == "text"
    item = pack("E = mc^2", kind="formula")
    assert item["kind"] == "formula" and json.loads(json.dumps(item["meta"]))["lines"] == [{"latex": "E = m c^{2}", "label": ""}]
    with pytest.raises(ValueError, match="kind="):
        pack(CIRCLE, values={"A": 1, "P": 2})


@pytest.mark.parametrize("value, options, words", [
    ("\\frac{a", {}, "missing"), ("y = \\fracc{a}{b}", {}, "did you mean"), ([], {}, "empty"), (["a", "\\q"], {}, "formula 2"), (5, {}, "LaTeX"),
    ("a", {"unit": "mm"}, "needs values"), (["a", "b"], {"values": {"a": 1}}, "each"), ([{"formel": "a"}], {}, "formel"), ("y = a", {"values": {"b": 1}}, "not in the formula"),
    (["a"] * 201, {}, "at most 200"), ("no such.tex", {}, "no file"), ("a", {"lut": "turbo"}, "belongs to")])
def test_mistakes_are_said_in_one_sentence(value, options, words):
    with pytest.raises((ValueError, OSError), match=words):
        pack(value, kind="formula", **options)
    assert formula.formula_values(CIRCLE, {"A": 1, "P": 2}) and pytest.raises(ValueError, pack, formula.formula_values(CIRCLE, {"A": 1, "P": 2}), kind="formula")


def test_small_tex_files(tmp_path):
    path = tmp_path / "a.tex"
    path.write_text("\\documentclass{article}\n\\begin{document}\nText 5\\% % \\[ no \\]\n\\begin{align*} a &= b \\label{x} \\\\ c &= d \\end{align*}\n\\[ E = mc^2 \\]\n$$ x_1 $$\n"
                    "\\begin{equation} \\input{secret} \\end{equation}\\end{document}", encoding="utf-8")
    with pytest.raises(ValueError, match=r"formula 4: \\input is not possible"):
        pack(str(path), kind="formula")
    path.write_text(path.read_text(encoding="utf-8").replace("\\input{secret}", "y"), encoding="utf-8")
    item = pack(str(path), kind="formula")
    assert [e["latex"] for e in item["meta"]["lines"]] == [r"\begin{aligned} a & = b \\ c & = d \end{aligned}", "E = m c^{2}", "x_{1}", "y"]
    path.write_text("$a+b$ % note\n", encoding="utf-8")
    assert pack(str(path), kind="formula")["meta"]["lines"][0]["latex"] == "a + b"
    path.write_text("\\documentclass{article} nothing", encoding="utf-8")
    with pytest.raises(ValueError, match="no displayed formula"):
        pack(str(path), kind="formula")


# -- the places ----------------------------------------------------------------- #
LONG = r"y = a_1 x + a_2 x^2 + a_3 x^3 + a_4 x^4 - a_5 (x + 1) + a_6 x^6 = b + c"


@pytest.mark.parametrize("width", [1500, 700, 400, 250])
def test_a_long_formula_is_broken_and_nothing_is_lost(width):
    lines = lines_of(LONG)
    layout = model.Layout(lines, 30, width)
    assert layout.width <= width
    whole = formula_set.Setter(30).row(formula_set.parse(lines[0].entry["latex"]).kids, 0)
    glyphs = sorted(m[4] for p in layout.parts for m in p.box.marks if m[0] == "glyph")
    assert glyphs == sorted(m[4] for m in whole.marks if m[0] == "glyph")
    assert (len({p.y for p in layout.parts}) > 1) == (width <= 700)


def test_breaks_are_never_inside_a_bracket_pair_or_after_a_sign():
    nodes = formula_set.parse(r"a = -b + \left(c + d\right) \times -e").kids
    assert model._breaks(nodes) == ([1], [4], [])


def test_parts_do_not_overlap_and_the_equal_signs_are_below_each_other():
    lines = lines_of([("first", r"\sigma^2 = \frac{1}{N}\sum_{i=1}^{N} z_i^2"), {"latex": CIRCLE, "values": values()}, r"\begin{bmatrix} u \\ v \\ 1 \end{bmatrix} = K X", "x"])
    layout = model.Layout(lines, 30, 700)
    rects = []
    for p in layout.parts:
        a, b, c, d = p.box.ink()
        rects.append((p.x + a, p.y - d, p.x + c, p.y - b))
    for i, (a, b, c, d) in enumerate(rects):
        assert a >= 0 and b >= 0 and c <= layout.width and d <= layout.height
        for e, f, g, h in rects[i + 1:]:
            assert min(c, g) - max(a, e) < 0.5 or min(d, h) - max(b, f) < 0.5
    signs = {round(p.x, 6) for p in layout.parts if len(p.box.marks) == 1 and abs(p.box.w - layout.parts[1].box.w) < 1e-9 and p.step < 3}
    assert len(signs) >= 1 and all(layout.line_at(5, p.y) == p.line for p in layout.parts)


def test_every_symbol_is_found_in_both_formulas():
    lines = lines_of(r"d = \sqrt{(x_2-x_1)^2 + x_1^2}", values={"x_1": 3, "x_2": -5.5e-7})
    layout = model.Layout(lines, 30, 900)
    found = [(key, step) for key, _line, step, _rect in layout.rects([lines[0].owner])]
    assert found.count(("x_{1}", 0)) == 2 and found.count(("x_{1}", 1)) == 2 and found.count(("x_{2}", 0)) == 1 and found.count(("x_{2}", 1)) >= 1
    assert ("=", 0) in found and ("=", 2) in found
    rects = layout.rects([lines[0].owner])
    assert len(rects) > 0
    for key, _line, _step, (_x, _y, w, h) in rects:
        assert w > 3 and h > 3, key


def test_what_has_changed():
    a, b = lines_of(CIRCLE, values=values(798.0)), lines_of(CIRCLE, values=values())
    assert model.changes(a, b) == {(0, "A"): "798.0 ± 1.5", (0, "="): "0.933 ± 0.006"}
    assert model.changes(a, a) == {} and model.changes(None, b) == {} and model.changes(lines_of("D = 2A", values={"A": 1}), b) == {}


def test_all_words_have_six_translations():
    assert all(len(row) == 6 and all(row) for row in model.WORDS.values())


# -- the pane --------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def pane_of():
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore, QtGui, QtWidgets

    import fullseye_view_formula_pane
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["tests"])
    made = []

    def make(value, size=(1000, 460), **options):
        pane = fullseye_view_formula_pane.pane_class(QtWidgets, QtGui, QtCore)()
        pane.resize(*size)
        pane.show()
        pane.set_content(pack(value, kind="formula", **options), 1)
        app.processEvents()
        made.append(pane)
        return pane
    make.app = app
    yield make
    for pane in made:
        pane.release()
        pane.deleteLater()


def test_click_on_a_symbol_tells_where_it_was_measured(pane_of):
    pane = pane_of(CIRCLE, values=values())
    seen = []
    pane.selected.connect(seen.append)
    rect = next(r for key, _l, step, r in pane.spots if key == "A" and step == 1)
    pane.click(rect[0] + rect[2] / 2, rect[1] + rect[3] / 2)
    assert seen[-1]["symbol"]["value"] == 812.4 and seen[-1]["symbol"]["from"] == {"op": "blob_features", "window": "coins", "region": 7}
    assert pane._said_of(0, "A") == ["Area = 812.4 ± 1.5 px²", "region 7, window coins", "measured by: blob_features"]
    _line, _row, place = pane.rows[2]
    pane.click(place.center().x(), place.center().y())
    assert pane.marked()["symbol"] == {"symbol": "=", "text": "0.949 ± 0.006"}
    pane.click(8, pane.canvas.viewport().height() - 4)
    assert pane.marked() is None
    assert "0.949" in pane.command("symbol C") and "812.4" in pane.command("symbol A") and "larger" in pane.command("help")
    for wrong in ("symbol Q", "select 4", "dance", "select"):
        with pytest.raises(ValueError):
            pane.command(wrong)


def test_new_values_glow_for_a_while_and_keep_the_selection(pane_of):
    pane = pane_of(CIRCLE, values=values(798.0))
    pane.command("symbol A")
    pane.set_view(zoom=1.5)
    assert not pane.glowing
    pane.set_content(pack(CIRCLE, kind="formula", values=values()), 2)
    pane_of.app.processEvents()
    assert pane.glowing and pane.timer.isActive() and pane.key == "A" and pane.zoom == 1.5 and "before: 798.0 ± 1.5" in pane._said_of(0, "A")
    marked = pane.grab().toImage()
    pane.timer.stop()
    pane._glow_ends()
    assert pane.grab().toImage() != marked
    pane.set_content(pack("a + b", kind="formula"), 3)
    assert pane.line is None and not pane.glowing


def test_letters_stay_sharp_when_they_grow(pane_of):
    """線から描くので、4 倍にした時も縁の半端な画素は輪郭の長さにだけ比例する(絵を引き伸ばすと面積に比例して増える)。"""
    import numpy as np
    pane = pane_of(r"\int x", size=(900, 900))

    def soft(zoom):
        pane.set_view(zoom=zoom)
        image = pane.grab().toImage().convertToFormat(pane.grab().toImage().Format.Format_Grayscale8)
        a = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine()).astype(int)
        ground, ink = int(a[-3, 3]), int(a.max() if a[-3, 3] < 128 else a.min())
        level = (a - ground) / (ink - ground)
        return ((level > 0.1) & (level < 0.9)).sum(), (level > 0.5).sum()
    (edge1, area1), (edge4, area4) = soft(2), soft(8)
    assert 12 < area4 / area1 < 20 and edge4 / edge1 < 6


@pytest.mark.parametrize("size", [(1100, 420), (420, 700), (200, 120)])
@pytest.mark.parametrize("theme", ["instrument", "panel"])
def test_drawn_in_every_size_and_both_themes(pane_of, size, theme):
    import studio_theme
    before = studio_theme.current_name()
    try:
        studio_theme.set_current(theme)
        pane = pane_of([LONG, {"latex": CIRCLE, "values": values()}, "x"], size=size)
        pane.command("symbol A")
        image = pane.grab().toImage()
        assert len({image.pixel(x, y) for x in range(0, image.width(), 2) for y in range(0, image.height(), 2)}) > 10
        assert pane.beside == (size[0] >= 760)
        small = type(pane).thumbnail(pack(LONG, kind="formula"), 90, 60)
        assert (small.width(), small.height()) == (90, 60)
    finally:
        studio_theme.set_current(before)


def test_what_is_copied(pane_of):
    pane = pane_of([CIRCLE, {"latex": "D = 2r", "values": {"r": 1.5}, "unit": "mm"}])
    assert pane.content_for("latex").text().split("\n")[0] == r"C = \frac{4 \pi A}{P^{2}}"
    pane.command("select 2")
    assert pane.content_for("latex").text() == r"\begin{aligned} D & = 2 r \\  & = 2 \times 1.5 \\  & = 3 \, \mathrm{mm} \end{aligned}"
    assert pane.content_for("text").text() == "3 mm" and pane.content_for("mathml").text().startswith("<math")
    assert pane.content_for("svg").text().startswith("<svg") and pane.content_for("picture").imageData().width() > 100
    assert pane.copy("text") == "copied"                                                  # offscreen: the clipboard of the platform, not that of the person
    with pytest.raises(ValueError, match="copy takes"):
        pane.copy("gif")
    assert [a and a.text() for a in pane.menu_actions()][:2] == ["Copy LaTeX", "Copy for Word (trial)"]
    assert ".docx" in pane.copy("mathml") and ".docx" in pane.actions_by_name["copy_mathml"].toolTip()


def test_what_is_saved(pane_of, tmp_path):
    pane = pane_of([("Circularity", CIRCLE), r"\sigma_\text{面} = 1"])
    for ending in ("docx", "pptx", "html", "tex", "svg", "png"):
        path = tmp_path / ("a." + ending)
        pane.save(str(path))
        assert path.stat().st_size > 60, ending
    text = (tmp_path / "a.tex").read_text(encoding="utf-8")
    assert "% \\usepackage{amsmath}" in text and "XeLaTeX" in text and [e["latex"] for e in pack(str(tmp_path / "a.tex"), kind="formula")["meta"]["lines"]] == \
        [line.latex for line in pane.lines]
    for wrong, kind in ((tmp_path / "a.gif", ValueError), (tmp_path / "no" / "a.tex", FileNotFoundError)):
        with pytest.raises(kind):
            pane.save(str(wrong))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a." + e for e in ("docx", "html", "png", "pptx", "svg", "tex")]


# -- the real windows ---------------------------------------------------------------- #
def test_the_window_from_python_the_command_line_and_mcp(desk, ai, tmp_path):
    answer = view.show(CIRCLE, kind="formula", values=values(798.0), window="circ")
    assert answer
    answer = view.show(CIRCLE, kind="formula", values=values(), window="circ")
    listed = next(w for w in view.windows()["windows"] if w["name"] == "circ")
    assert answer and "0.949" in str(listed)
    assert "812.4" in str(view.windows("do", "circ", what="symbol A"))
    marked = next(w for w in view.windows()["windows"] if w["name"] == "circ")["marked"]
    assert marked["symbol"]["from"]["region"] == 7
    view.windows("zoom", "circ", zoom=2)
    view.windows("save", "circ", path=str(tmp_path / "circ.docx"))
    assert (tmp_path / "circ.docx").stat().st_size > 1000
    assert view.cli_show([CIRCLE, "--kind", "formula", "--window", "cli", "--set", 'values={"A": 812.4, "P": 103.7}']) == 0
    (tmp_path / "f.tex").write_text(r"\[ E = mc^2 \]", encoding="utf-8")
    assert view.cli_show([str(tmp_path / "f.tex"), "--kind", "formula", "--window", "file"]) == 0
    assert view.cli_show(["\\frac{a", "--kind", "formula"]) != 0
    result, text = ai.call("fullseye_show", text=CIRCLE, kind="formula", window="mcp", options={"values": {"A": 812.4, "P": 103.7}})
    assert not result.get("isError"), text
    (ai.root / "g.tex").write_text(r"\[ E = mc^2 \]", encoding="utf-8")
    result, text = ai.call("fullseye_show", path=str(ai.root / "g.tex"), kind="formula", window="mcp file")
    assert not result.get("isError"), text
    with pytest.raises(ValueError) as caught:
        ai.call("fullseye_show", kind="formula", path=str(tmp_path / "f.tex"))
    assert "mc" not in str(caught.value)
    # 名前を text で渡しても、外のファイルは開かない。Windows の名前は式として読めず断られ、Linux の名前は文字のまま式になる
    try:
        shown = ai.call("fullseye_show", kind="formula", text=str(tmp_path / "f.tex"))[0]["structuredContent"]
        said = next(w["data"] for w in shown["windows"] if w["window"] == shown["window"])
    except ValueError as refused:
        said = str(refused)
    assert "E =" not in said and "mc" not in said and "m c" not in said


def test_the_viewer_starts_without_the_parts_for_formulas():
    code = ("import sys, fullseye_view, fullseye_view_service, fullseye_view_kinds; "
            "fullseye_view_kinds.pack([1, 2, 3]); fullseye_view_kinds.pack('hello world'); print([m for m in sys.modules if 'formula' in m])")
    env = {**os.environ, "PYTHONPATH": os.path.dirname(os.path.dirname(os.path.abspath(__file__)))}
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120)
    loaded = out.stdout.strip()
    assert out.returncode == 0 and "formula_set" not in loaded and "formula_tree" not in loaded and "pane" not in loaded, (loaded, out.stderr)
