# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""式に値を入れる・画像に置く・結果を LaTeX にする、の門。答えは Python の計算と、見えている式は式そのものの計算と比べる。"""
import math
import random
import re

import numpy as np
import pytest

import formula
import formula_fill
import formula_tree
from formula_fill import Filled, number, unit_latex, unit_plain
from formula_tree import FormulaError, latex, parse

CIRCLE = r"C = \frac{4\pi A}{P^2}"


def near(x, rel=2.3e-10):
    return pytest.approx(x, rel=rel, abs=1e-12)


def value_of(text):
    """値だけの式を計算する。"""
    return formula_fill._Eval(lambda n: None, text).row(parse(text)).v + 0.0


def test_three_steps_of_the_circularity():
    r = formula.formula_values(CIRCLE, {"A": {"value": 812.4, "error": 1.5, "unit": "px^2", "name": "面積", "from": {"op": "blob_features", "region": 7}},
                                        "P": {"value": 103.7, "error": 0.3, "unit": "px"}})
    want = 4 * math.pi * 812.4 / 103.7 ** 2
    assert r["value"] == near(want)
    assert r["error"] == near(want * math.hypot(1.5 / 812.4, 2 * 0.3 / 103.7))
    assert r["substituted"] == r"C = \frac{4 \pi \times 812.4 \, \mathrm{px}^{2}}{( 103.7 \, \mathrm{px} )^{2}}"
    assert r["answer"] == r"C = 0.949 \pm 0.006" and r["text"] == "0.949 ± 0.006"
    assert r["symbols"][0] == {"symbol": "A", "name": "面積", "value": "812.4 ± 1.5", "unit": "px²", "from": {"op": "blob_features", "region": 7}}
    assert latex(parse(r["latex"])) == r["latex"] and r["latex"].count("&") == 3 and r["packages"] == ["amsmath"]
    formula.formula_image(r["latex"])


def test_no_error_is_made_up():
    for values in ({"A": 812.4, "P": 103.7}, {"A": (812.4, 0), "P": (103.7, None)}):
        r = formula.formula_values(CIRCLE, values)
        assert r["error"] is None and "pm" not in r["latex"] and "±" not in r["text"]
        assert r["answer"] == r"C \approx 0.9493"                                         # 丸めた答えは ≈
    assert "pm" not in formula.formula_values("y = 2a", {"a": 3})["latex"]
    assert formula.formula_values("y = 2a", {"a": 3})["answer"] == "y = 6"


def test_the_answer_comes_from_the_values_before_rounding():
    values = {"a": 1.23456, "b": 1.23444}
    r = formula.formula_values("d = a - b", values, digits=3)
    assert r["substituted"] == "d = 1.23 - 1.23" and r["value"] == near(1.23456 - 1.23444, 1e-9) and r["answer"] == r"d \approx 0.000120"
    assert len(r["notes"]) > 0
    assert any("before rounding" in n for n in r["notes"])
    assert not formula.formula_values("d = a - b", {"a": 5, "b": 2})["notes"]


@pytest.mark.parametrize("value, error, plain", [
    (812.4, 1.5, "812.4 ± 1.5"), (0.9486, 0.0097, "0.949 ± 0.010"), (0.827, 0.119, "0.83 ± 0.12"), (0.827, 0.367, "0.8 ± 0.4"), (12340, 350, "(1.234 ± 0.035)×10⁴"),
    (0.0, 0.02, "0.00 ± 0.02"), (-1e-5, 0.02, "0.00 ± 0.02"), (103.7, 0.3, "103.7 ± 0.3"), (5, 0.25, "5.00 ± 0.25"), (1.234e-5, 1.2e-7, "(1.234 ± 0.012)×10⁻⁵"), (1e20, 1e-3, "(1×10²⁰ ± 0.001)"),
    (1 / 3, None, "0.3333"), (0.1 + 0.2, None, "0.3"), (99.996, None, "100.0"), (9.9996e7, None, "1.000×10⁸"), (123456.7, None, "123457"), (1200, None, "1200"),
    (6.674e-11, None, "6.674×10⁻¹¹"), (-2.5, None, "−2.5"), (0, None, "0")])
def test_digits_of_a_number(value, error, plain):
    assert number(value, 4, error).plain == plain
    formula.formula_image(number(value, 4, error).latex)


def test_rounding_is_that_of_decimal_numbers():
    rng = random.Random(5)
    for _ in range(3000):
        v, n = rng.uniform(-1, 1) * 10 ** rng.randrange(-9, 12), rng.randrange(1, 13)
        assert value_of(number(v, n).latex) == pytest.approx(v, rel=0.500001 * 10 ** (1 - n) + 1e-15)


def test_units():
    assert unit_latex("mm^2") == r"\mathrm{mm}^{2}" and unit_latex("m/s") == r"\mathrm{m} / \mathrm{s}" and unit_latex("%") == r"\%"
    assert unit_plain("px^2") == "px²" and unit_plain("mm^-1") == "mm⁻¹" and unit_plain("deg") == "°"
    for bad in (r"\input{x}", "mm$", "^2", "a_b", "m" * 70, "{", "é"):
        with pytest.raises(FormulaError):
            unit_latex(bad)
    r = formula.formula_values("D = 2r", {"r": {"value": 3.2, "unit": "µm"}}, unit="µm")
    assert r["text"] == "6.4 µm" and r["substituted"].endswith(r"\mathrm{\mu} \mathrm{m}")
    assert formula.formula_values("D = 2r", {"r": {"value": 3.2, "unit": "µm"}}, unit="µm", units=False)["substituted"] == r"D = 2 \times 3.2"


def test_degrees_and_percent_are_numbers():
    r = formula.formula_values(r"h = l\sin\theta", {"l": 10, r"\theta": {"value": 30, "unit": "deg", "error": 1}})
    assert r["value"] == near(5.0) and r["error"] == near(10 * math.cos(math.pi / 6) * math.pi / 180) and "30^{\\circ}" in r["substituted"]
    assert formula.formula_values(r"\theta = \arctan\frac{a}{b}", {"a": 1, "b": 1}, unit="deg")["text"] == "45°"
    assert formula.formula_values("p = qr", {"q": {"value": 12.5, "unit": "%"}, "r": 4})["value"] == near(0.5)
    assert formula.formula_values(r"e = \frac{a-b}{b}", {"a": 105, "b": 100}, unit="%")["text"] == "5%"
    assert formula.formula_values(r"e = \frac{a-b}{b} \times 100\%", {"a": 105, "b": 100}, unit="%")["text"] == "5%"
    with pytest.raises(FormulaError, match="factor 100"):
        formula.formula_values(r"e = 100\frac{a-b}{b}", {"a": 105, "b": 100}, unit="%")


def test_signs_and_brackets_around_values():
    def put(source, **values):
        return formula.formula_values(source, values)["substituted"].split("= ", 1)[1]
    assert put("y = 2ab", a=-3, b=4) == r"2 \times ( - 3 ) \times 4"
    assert put("y = -a", a=-3) == "- ( - 3 )" and put("y = a + 1", a=-3) == "- 3 + 1"
    assert put("y = a^2", a=-3) == "( - 3 )^{2}" and put("y = a^2", a=3) == "3^{2}" and put("y = a^2", a=1.5e-7) == r"( 1.5 \times 10^{- 7} )^{2}"
    assert put("y = a(b+1)", a=2, b=3) == r"2 \times ( 3 + 1 )" and put("y = |a|", a=-2) == "| - 2 |"
    assert put(r"y = \sin 2a", a=3) == r"\sin ( 2 \times 3 )"                              # 括弧が無いと (sin 2) × 3 と読める
    assert put(r"y = f_x^2", f_x=3) == "3^{2}" and put("y = 1/a", a=1.5e-7) == r"1 / ( 1.5 \times 10^{- 7} )"


@pytest.mark.parametrize("source, values, words", [
    ("y = ab", {"a": 1}, "not among the values"), ("y = a", {"a": 1, "b": 2}, "b is not in the formula"), ("y = A", {"a": 1}, "not in the formula"),
    ("y = x^2", {"x": 2, "y": 3}, "to the right of the ="), ("y = 1/x", {"x": 0}, "divides by zero"), (r"y = \sqrt{x}", {"x": -1}, "root of a negative"),
    (r"y = \log x", {"x": 2}, "base 10 by some"), ("y = a/b c", {"a": 1, "b": 2, "c": 3}, "two things"), (r"y = \sum_i x", {"x": 2}, "answer="),
    ("a = b = c", {"c": 1}, "one ="), ("y = x", {"x": float("nan")}, "finite"), ("y = x", {"x": True}, "one number"), ("y = x", {"x": "3"}, "one number"),
    ("y = x", {"x": (1, -2)}, "negative"), ("y = x", {"x": {"valu": 1}}, "did you mean"), ("y = x", {"x^2": 1}, "exponent"), ("y = xe", {"x": 1}, "e\\^x"),
    ("y = x", {"x": np.ones(3)}, "one number"), (r"y = \sqrt{x}", {"x": (0, 1)}, "slope"), ("y = e^{x}", {"x": 1e6}, "power")])
def test_what_has_no_single_meaning_is_refused(source, values, words):
    with pytest.raises(FormulaError, match=words):
        formula.formula_values(source, values)


def test_an_answer_from_elsewhere():
    r = formula.formula_values(r"\bar{x} = \frac{1}{n}\sum_{i=1}^{n} x_i", {"n": 5}, answer=(2.3, 0.1), unit="mm")
    assert r["text"] == "(2.3 ± 0.1) mm" and not any("carried" in n for n in r["notes"])
    assert any("the formula gives 6" in n for n in formula.formula_values("y = 2a", {"a": 3}, answer=7)["notes"])


def _random(rng, depth):
    """(LaTeX, Python, 強さ)。強さ 3 = そのまま掛けられる、2 = 積、1 = 和。"""
    names = [("a", "a"), ("b", "b"), (r"\theta", "t"), ("f_x", "fx"), (r"\bar{x}", "xb"), (r"\mathrm{area}", "ar")]
    if depth == 0 or rng.random() < 0.12:
        if rng.random() < 0.25:
            return (*rng.choice([("2", "2"), ("0.5", "0.5"), (r"\pi", "pi")]), 3)
        return (*rng.choice(names), 3)
    kind, (a, pa, la) = rng.randrange(10), _random(rng, depth - 1)
    b, pb, lb = _random(rng, depth - 1)
    if kind <= 1:
        return r"\frac{%s}{%s}" % (a, b), "((%s)/(%s))" % (pa, pb), 3
    if kind <= 3:
        sign = rng.choice("+-")
        return "%s %s %s" % (a, sign, b if lb > 1 else "(%s)" % b), "%s %s (%s)" % (pa, sign, pb), 1
    if kind <= 6:
        a, b = (s if n == 3 else "(%s)" % s for s, n in ((a, la), (b, lb)))
        return "%s %s %s" % (a, r"\times" if b[0].isdigit() else rng.choice(["", r"\cdot"]), b), "(%s)*(%s)" % (pa, pb), 2
    if kind == 7:
        return r"\sqrt{\left|%s\right|}" % a, "sqrt(abs(%s))" % pa, 3
    if kind == 8:
        return r"\left(%s\right)^{2}" % a, "(%s)**2" % pa, 3
    name, f = rng.choice(names), rng.choice(["sin", "cos"])
    return r"\%s 2 %s" % (f, name[0]), "%s(2*%s)" % (f, name[1]), 2


def test_random_formulas_agree_with_python_and_the_shown_formula_with_its_answer():
    rng, done = random.Random(20261227), 0
    keys = {"a": "a", "b": "b", "t": r"\theta", "fx": "f_x", "xb": r"\bar{x}", "ar": r"\mathrm{area}"}
    scale = {"": 1.0, "mm": 1.0, "deg": math.pi / 180, "%": 0.01}
    for _ in range(3000):
        source, python, _level = _random(rng, rng.randrange(1, 5))
        given = {k: (rng.choice([rng.randrange(1, 9), -rng.randrange(1, 9), round(rng.uniform(-3, 3), 2) or 1.0, 1.5e-7]), rng.choice(list(scale)), rng.choice([None, 0.1]))
                 for k in keys if re.search(r"\b%s\b" % k, python)}
        env = {k: v * scale[u] for k, (v, u, _e) in given.items()}
        tools = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "pi": math.pi, "abs": abs}
        try:
            want = eval(python, tools, env)                                               # noqa: S307 - この試験が作った式だけ
        except ZeroDivisionError:
            continue
        try:
            f = Filled("y = " + source, {keys[k]: {"value": v, "unit": u, "error": e} for k, (v, u, e) in given.items()}, digits=8)
        except FormulaError as exc:
            units = any(u == "mm" for _v, u, _e in given.values()) and re.search("adds|plain number|no name|gives", str(exc))
            assert units or re.search("slope|finite|zero|mixed number", str(exc)), (source, given, str(exc))
            continue
        size = max([1.0, *map(abs, env.values())])
        assert f.value == pytest.approx(want, rel=1e-9, abs=1e-9 * size), (source, given)
        assert parse(f.substituted).key() == f.filled.key(), source
        assert value_of(f.substituted.replace(r"\, \mathrm{mm}", "")) == pytest.approx(f.value, rel=1e-6, abs=1e-6 * size), (source, f.substituted)
        done += 1
    assert done > 1000


# --------------------------------------------------------------------------- #
# 画像の上
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("shape", [(120, 260), (120, 260, 3), (120, 260, 4)])
def test_formula_on_a_picture_stays_in_its_rectangle(shape):
    img = np.full(shape, 0.5)
    lay = formula.annotate_formula_layout(CIRCLE, (130, 60), anchor="cm", outline=2)
    for options in ({"outline": 2}, {"outline": 2, "box_alpha": 0, "border": 1}):
        out = formula.annotate_formula(img, CIRCLE, (130, 60), anchor="cm", **options)
        x, y, w, h = lay["rect"]
        changed = np.abs(out - img).reshape(*shape[:2], -1).max(axis=2) > 0
        assert changed[y:y + h, x:x + w].any()
        changed[y:y + h, x:x + w] = False
        assert not changed.any() and (img == 0.5).all()
    ix, iy, iw, ih = lay["ink_rect"]
    assert iy < lay["baseline"] < iy + ih


def test_formula_on_a_picture_must_fit_and_be_readable():
    dark, light = np.zeros((100, 200)), np.ones((100, 200))
    assert formula.annotate_formula(light, "a+b", (10, 10), box_alpha=0).min() < 0.2       # 明るい地には暗い字
    assert formula.annotate_formula(dark, "a+b", (10, 10), box_alpha=0).max() > 0.9
    for options, words in (({"xy": (190, 10)}, "right by"), ({"xy": (10, 10), "text_color": (0, 0, 0), "box_alpha": 0}, "contrast"),
                           ({"xy": (10, 10), "outline": 2, "text_color": (0.5,) * 3, "outline_color": (0.5,) * 3}, "contrast"),
                           ({"xy": (10, 10), "anchor": "mm"}, "anchor"), ({"xy": (10, 10), "outline": 30}, "outline"), ({"xy": (10, 10), "style": {}}, "border")):
        with pytest.raises(ValueError, match=words):
            formula.annotate_formula(dark, "a+b", **options)


def test_outline_grows_by_its_width():
    cover = np.zeros((21, 21))
    cover[10, 10] = 1.0
    for radius in (1, 2.5, 6):
        assert formula._thicker(cover, radius).sum() == pytest.approx(math.pi * (radius + 0.5) ** 2, rel=0.25)


# --------------------------------------------------------------------------- #
# 結果から LaTeX
# --------------------------------------------------------------------------- #
def _right(text, **values):
    names = {k: v for k, v in values.items() if re.search(r"\b%s\b" % k, text.split("=", 1)[1])}
    return formula_fill.Filled("Q = " + text.split("=", 1)[1], names, digits=15).value


def test_line_circle_and_plane_hold_for_their_points():
    import match3d
    import measure
    t = np.linspace(0, 10, 20)
    for points in (np.stack([2 * t + 1, t], 1), np.stack([-0.25 * t + 3, t], 1), np.stack([t, 0 * t + 4], 1), np.stack([0 * t + 4, t], 1)):
        text = formula.result_latex(measure.fit_line(points), digits=10)["latex"]
        for row, col in points[::7]:
            left, other = (col, {"y": row}) if text.startswith("x") else (row, {"x": col})
            assert _right(text, **other) == pytest.approx(left, abs=1e-7)
    a = np.linspace(0, 6, 30)
    r = formula.result_latex(measure.fit_circle(np.stack([5.125 + 3 * np.sin(a), -7 + 3 * np.cos(a)], 1)))
    assert r == {"latex": "( x + 7 )^{2} + ( y - 5.125 )^{2} = 3^{2}", "kind": "circle", "packages": ["amsmath"], "notes": []}
    p = np.random.default_rng(0).random((30, 3))
    p[:, 2] = 0.5 * p[:, 0] - 0.25 * p[:, 1] + 1
    text = formula.result_latex(match3d.fit_plane_3d(p), digits=10)["latex"]
    left = "Q = " + text.split("=")[0]
    x, y, z = p[0]
    assert _right(left, x=x, y=y, z=z) == pytest.approx(value_of(text.split("=")[1]), abs=1e-8)


def test_polynomial_keeps_its_signs_and_its_errors():
    c = [1.5, 0, -2.25, 1, -1]
    text = formula.result_latex(c, kind="polynomial")["latex"]
    assert text == "y = 1.5 x^{4} - 2.25 x^{2} + x - 1" and _right(text, x=1.7) == near(np.polyval(c, 1.7))
    text = formula.result_latex([2.5, -1.25], kind="polynomial", errors=[0.02, 0.1], names=("t", "v_0"))["latex"]
    assert text == r"v_{0} = ( 2.50 \pm 0.02 ) t - ( 1.2 \pm 0.1 )"
    assert formula.result_latex([0.0, 0.0], kind="polynomial")["latex"] == "y = 0"
    with pytest.raises(FormulaError, match="kind="):
        formula.result_latex(c)


def test_matrix_and_pose():
    m = np.array([[0.9, 0.1, 12.5], [-0.1, 0.9, 1e-16], [0, 0, 1]])
    text = formula.result_latex(m)["latex"]
    cells = [[value_of(latex(c)) for c in row] for row in parse(text).kids[0].kids]
    assert np.allclose(cells, m, atol=1e-12) and "0.0 & 0.0 & 1.0" in text
    pose = formula.result_latex((np.eye(3), np.array([1, 2.5, -3]), 0.1))
    assert pose["kind"] == "pose" and pose["latex"].endswith(r"1.0 \\ 2.5 \\ - 3.0 \end{bmatrix}")
    with pytest.raises(FormulaError, match="finite"):
        formula.result_latex([[1.0, np.nan]])


def _read_tabular(text):
    """tabular の小さな読み手(書き手とは別): 行と列に分け、逃がした字を元に戻す。"""
    lines = [x for x in text.split("\n") if not x.startswith(("\\hline", "\\begin", "\\end"))]
    back = {r"\textbackslash{}": "\\", r"\textasciicircum{}": "^", r"\textasciitilde{}": "~", r"\textless{}": "<", r"\textgreater{}": ">", r"\textbar{}": "|", "{}": ""}
    rows = []
    assert len(lines) > 0
    for line in lines:
        assert line.endswith(r" \\")
        cells = re.split(r"(?<!\\) & |^& | &(?= )", line[:-3])
        rows.append([re.sub(r"\\text[a-z]+\{\}|\{\}|\\([%_&#${} ])", lambda m: m[1] or back[m[0]], c) for c in cells])
    return rows


def test_table_of_features_and_characters_that_try_to_be_commands():
    import blob2d
    labels = np.zeros((20, 20), int)
    labels[2:6, 2:6], labels[10:15, 9:18] = 1, 2
    f = blob2d.blob_features(labels)
    r = formula.result_latex(f, columns=["label", "area", "touches_border"], units={"area": "px^2"})
    assert r["packages"] == [] and _read_tabular(r["latex"])[1:] == [["$1$", "$16$", "no"], ["$2$", "$45$", "no"]]
    assert r["latex"].startswith("\\begin{tabular}{rrl}")
    nasty = ["\\input{secret}", "100% & more", "[2em]", "*", "$x_1^2$", "#1 {a} ~ <b> |c|", "\\\\", "面 7"]
    text = formula.result_latex({"name %_&": nasty, "n": list(range(8))})
    back = _read_tabular(text["latex"])
    assert [row[0] for row in back[1:]] == nasty and back[0][0] == "name %_&" and text["packages"] == ["CJK"]
    assert not re.search(r"\\\\\n[\[*]", text["latex"])                                    # \\ の次の [ は LaTeX が引数に読む
    assert "\\input" not in text["latex"] and len(formula.result_latex(f)["latex"].split("\n")) == 8
    for wrong in ({"columns": ["aera"]}, {"columns": ["area"], "units": {"row": "px"}}):
        with pytest.raises(FormulaError):
            formula.result_latex(f, **wrong)


def test_metrology_and_wrong_kinds():
    ok = [{"type": "circle", "params": {"row": 40.0, "col": 38.0, "radius": 20.5}}, {"type": "line", "params": {"row1": 0.0, "col1": 0.0, "row2": 5.0, "col2": 10.0}},
          {"type": "ellipse", "params": {"row": 4.0, "col": 3.0, "phi": math.pi / 6, "ra": 9.0, "rb": 5.0}}]
    text = formula.result_latex(ok)["latex"]
    assert "( x - 38 )^{2} + ( y - 40 )^{2} = 20.5^{2}" in text and "y = 0.5 x" in text and r"\phi = 30^{\circ}" in text
    formula.formula_image(text)
    with pytest.raises(FormulaError, match="object 1.*not enough"):
        formula.result_latex([{"type": "line", "params": None, "error": "not enough points"}])
    for value, kind in (({"a": 1}, "line"), ([1, 2], "pose"), (np.ones((2, 2)), "nothing"), ("text", None)):
        with pytest.raises(FormulaError):
            formula.result_latex(value, kind=kind)


def test_formula_tree_is_enough_for_the_values():
    assert formula_tree.packages(parse(formula.formula_values(CIRCLE, {"A": 1, "P": 2})["latex"])) == ["amsmath"]
