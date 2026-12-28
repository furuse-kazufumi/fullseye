# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""独立の点検(2026-12-27)で見つかった誤りが戻らないか。"""
import math
import re

import pytest

import formula
import formula_set
import formula_tree
import formula_units
import fullseye_view_formula_model as model

fv = formula.formula_values


@pytest.mark.parametrize("source, ways", [
    (r"y=\sin(x)^2", (r"\sin^{2}( x )", r"\sin\left(x^{2}\right)")), (r"y=\ln\left(x\right)^2", (r"\ln^{2}", r"\ln\left(x^{2}\right)")),
    (r"y=\exp(x)^2", (r"\left(\exp( x )\right)^{2}", r"\exp\left(x^{2}\right)")), (r"y=\sin|x|^2", (r"\sin^{2}",)),
    (r"y=\ln x (x)", (r"\left(\ln x\right)",)), (r"y=\ln x \left(x\right)", (r"\left(\ln x\right)",)), (r"y=\sin x / 2", (r"\left(\sin x\right) / 2",)),
    (r"y=2\frac{1}{2} x", (r"2 \times",)), (r"y=\sin(x)!", ("brackets",))])
def test_what_can_mean_two_things_has_no_value(source, ways):
    with pytest.raises(formula.FormulaError) as said:
        fv(source, {"x": 2.0})
    assert "two things" in str(said.value) or "mixed number" in str(said.value) or "can belong" in str(said.value)
    for way in ways:
        assert way in str(said.value)
    formula.formula_image(source)                                                          # 絵にはなる


def test_the_two_ways_that_are_proposed_do_compute():
    assert fv(r"y=\sin^{2}(x)", {"x": 2.0})["value"] == pytest.approx(math.sin(2) ** 2)
    assert fv(r"y=\sin\left(x^{2}\right)", {"x": 2.0})["value"] == pytest.approx(math.sin(4))
    assert fv(r"y=\left(\exp(a)\right)^{b}", {"a": 1.0, "b": 2.0})["value"] == pytest.approx(math.exp(2))


@pytest.mark.parametrize("source, shown, value", [
    ("y=|a-|b||", "y = | - 2 - | - 3 | |", 5), ("y=2|a|^2|b|", r"y = 2 | - 2 |^{2} | - 3 |", 24), (r"y=2\frac{a}{b}", r"y = 2 \times \frac{ - 2}{ - 3}", 4 / 3), ("y=||a|-|b||", None, 1)])
def test_the_formula_with_its_numbers_reads_the_same(source, shown, value):
    r = fv(source, {"a": -2, "b": -3})
    assert r["value"] == pytest.approx(value)
    got = formula_tree.parse(r["substituted"])
    assert shown is None or got.key() == formula_tree.parse(shown).key()
    assert fv(r["substituted"], {})["value"] == pytest.approx(value)


def test_a_formula_that_would_read_differently_is_not_shown(monkeypatch):
    from formula_fill import Filled
    fill = Filled._fill

    def without_brackets(self, node):
        out = fill(self, node)
        if out.kind == "row":
            out.kids = [k for k in out.kids if not (k.kind == "sym" and k.text in "()")]
        return out
    monkeypatch.setattr(Filled, "_fill", without_brackets)
    with pytest.raises(formula.FormulaError, match="read differently"):
        fv("y=(a+b)c", {"a": 1, "b": 2, "c": 3})


U = {"m": 1, "mm": 1e-3}


@pytest.mark.parametrize("source, values, unit, text", [
    (r"r = 1.22 \lambda N", {r"\lambda": (550, "nm"), "N": (5.6, "")}, "µm", "3.758 µm"), ("y=a+b", {"a": (1, "m"), "b": (1, "mm")}, "m", "1.001 m"),
    (r"y=\sin x", {"x": (523.5987756, "mrad")}, "", "0.5000"), (r"y=\sin x", {"x": (30, "degree")}, "", "0.5"), ("v=a/t", {"a": (36, "km"), "t": (1, "h")}, "m/s", "10 m/s"),
    ("A=ab", {"a": (2, "mm"), "b": (3, "mm")}, "", "6 mm²"), (r"y=\sqrt{A}", {"A": (9, "mm^2")}, "µm", "3000 µm"), ("p=F/A", {"F": (3, "N"), "A": (2, "mm^2")}, "MPa", "1.5 MPa"),
    ("L=ps", {"p": (120, "px"), "s": (0.05, "mm/px")}, "mm", "6 mm"), (r"\theta=\arctan\frac{a}{b}", {"a": (1, "mm"), "b": (1, "m")}, "mrad", "1.000 mrad")])
def test_units_are_converted(source, values, unit, text):
    assert fv(source, {k: {"value": v, "unit": u} for k, (v, u) in values.items()}, unit=unit)["text"] == text


@pytest.mark.parametrize("source, values, unit, why", [
    ("y=a+b", {"a": (1, "m"), "b": (1, "s")}, "", "adds m and s"), ("y=a+b", {"a": (1, "m"), "b": (1, "")}, "", "every symbol a unit"), ("y=2a", {"a": (1, "foo")}, "", "not known"),
    ("y=2a", {"a": (1, "m")}, "s", "gives m"), (r"y=\ln a", {"a": (1, "m")}, "", "plain number"), ("y=2^a", {"a": (1, "m")}, "", "exponent"), ("y=2a", {"a": (1, "J/kg*K")}, "", "two things"),
    ("y=2a", {"a": (20, "°C")}, "", "give it in K"), (r"y=\max(a,b)", {"a": (1, "m"), "b": (1, "s")}, "", "compares"), ("y=2a", {"a": (1, "m")}, "foo", "not known")])
def test_units_that_do_not_fit_are_refused(source, values, unit, why):
    with pytest.raises(formula.FormulaError, match=why):
        fv(source, {k: {"value": v, "unit": u} for k, (v, u) in values.items()}, unit=unit)


def test_numbers_alone_are_computed_as_before_and_errors_are_converted():
    assert fv("d=2r", {"r": 1.5}, unit="mm")["text"] == "3 mm" and fv("d=2r", {"r": 1.5}, unit="widgets")["value"] == 3
    r = fv("y=a+b", {"a": {"value": 1, "unit": "m", "error": 0.003}, "b": {"value": 1, "unit": "mm"}}, unit="mm")
    assert r["value"] == pytest.approx(1001) and r["error"] == pytest.approx(3)
    r = fv("y=a+b", {"a": {"value": 1, "unit": "m"}, "b": {"value": 1, "unit": "mm"}}, unit="m", units=False)
    assert "mm" in r["substituted"] and any("units are shown" in n for n in r["notes"])


def test_sizes_of_units():
    for unit, size, dims in (("nm", 1e-9, {"m": 1}), ("µm^2", 1e-12, {"m": 2}), ("W/(m*K)", 1, {"kg": 1, "m": 1, "s": -3, "K": -1}), ("min", 60, {"s": 1}), ("lp/mm", 1000, {"m": -1}), ("Pa", 1, {"kg": 1, "m": -1, "s": -2})):
        got = formula_units.size(unit)
        assert got[0] == pytest.approx(size) and got[1] == dims, unit


@pytest.mark.parametrize("source", ["y=100.0{f}", "y=10^2{f}", "y=100{f}"])
def test_percent_is_not_counted_twice(source):
    with pytest.raises(formula.FormulaError, match="factor 100"):
        fv(source.replace("{f}", r"\frac{a}{b}"), {"a": 1, "b": 4}, unit="%")
    r = fv(r"y=k\frac{a}{b}", {"a": 1, "b": 4, "k": 100}, unit="%")
    assert len(r["notes"]) > 0
    assert any("factor 100" in n for n in r["notes"])


def test_an_error_does_not_vanish_in_a_floor():
    with pytest.raises(formula.FormulaError, match="hide"):
        fv(r"y=\lfloor x\rfloor", {"x": (1.5, 0.2)})
    assert fv(r"y=\lfloor x\rfloor", {"x": 1.5})["value"] == 1


@pytest.mark.parametrize("command", [r"\sqrt", r"\hat", r"\frac1", r"\mathbf", "x^", r"\left("])
@pytest.mark.parametrize("times", [60, 200, 900])
def test_deep_formulas_are_refused_with_a_sentence(command, times):
    for call in (formula.formula_mathml, formula.formula_image, lambda s: model.pack(s, kind="formula")):
        with pytest.raises(ValueError):
            call((command * times + " x")[:3999])
    formula.formula_mathml(r"\sqrt" * 30 + " x")


def test_mathml_signs_lines_and_sizes():
    page = formula.formula_mathml(r"\bar{x} = \overline{ab} - 1")
    assert "accent=" not in page and "border-top" in page and 'form="prefix"' not in page
    for source in ("x = -1", "(-1)", "-1", r"a \times -1"):
        assert '<mo form="prefix">−</mo>' in formula.formula_mathml(source), source
    page = formula.formula_mathml(r"\frac{\displaystyle\sum_i x}{n}")
    assert re.search(r'<mstyle displaystyle="true"[^>]*><mrow><munder>', page)


def test_letters_that_latex_does_not_have_are_refused():
    for source, why in ((r"\mathbf{\alpha}", "boldsymbol"), (r"\mathcal{a}", "capital"), (r"\mathbb{a}", "capital")):
        with pytest.raises(formula.FormulaError, match=why):
            formula.formula_image(source)
    for source in (r"\boldsymbol{\alpha}", r"\mathbf{\Gamma x}", r"\mathcal{A}", r"\mathbb{R}"):
        formula.formula_image(source)


def test_a_line_keeps_its_place():
    r = formula.result_latex({"cy": 1000, "cx": 4000, "dy": 0.123456, "dx": 1})
    slope, whole = map(float, re.fullmatch(r"y = (\S+) x \+ (\S+)", r["latex"]).groups())
    assert abs(slope * 4000 + whole - 1000) < 0.05 and "rounded" in r["notes"][0]
    for wrong in ({"cy": 1, "cx": 1, "dy": 0, "dx": 0}, {"cy": 1, "cx": 1, "r": -3}):
        with pytest.raises(formula.FormulaError):
            formula.result_latex(wrong)


def test_a_tex_file_says_what_it_leaves_out(tmp_path):
    path = tmp_path / "a.tex"
    path.write_text("\\documentclass{article}\n% \\begin{no}\n\\begin{document}\n\\begin{eqnarray}a&=&b\\end{eqnarray}\n\\begin{alignat}{2}x&=1\\end{alignat}\n\\[c\\]\n"
                    "\\begin{tikzpicture}\n\\end{tikzpicture}\n\\begin{dgroup}\nd\n\\end{dgroup}\n\\end{document}\n", encoding="utf-8")
    meta = model.pack(path, kind="formula")["meta"]
    assert len(meta["lines"]) == 3 and meta["note"] == "not read from the file: tikzpicture (line 7), dgroup (line 9)"
    path.write_text("\\documentclass{article}\\begin{document}\n\\begin{dgroup}d\\end{dgroup}\\end{document}", encoding="utf-8")
    with pytest.raises(ValueError, match=r"dgroup \(line 2\)"):
        model.pack(path, kind="formula")


def test_a_row_is_broken_inside_brackets_only_when_nothing_else_is_left():
    nodes = formula_set.parse("a = f(x + 1) + b").kids
    assert [i for i in model._breaks(nodes)[2]] == [nodes.index(next(k for k in nodes if k.text == "+"))]
    rows = model.wrap(nodes, 9, len)
    assert len(rows) > 1 and all(sum((k.cls == "open") - (k.cls == "close") for k in r) == 0 for r in rows)


def test_a_file_has_a_limit_for_all_formulas_together(tmp_path):
    with pytest.raises(formula.FormulaError, match="in all"):
        formula.write_formula_html(str(tmp_path / "a.html"), ["a+" * 1900 + "b"] * 40)


def test_a_narrow_window_cuts_no_number():
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["tests"])
    from fullseye_view_formula_pane import pane_class
    pane = pane_class(QtWidgets, QtGui, QtCore)()
    text = "area = 812.4 ± 1.5 px², region 7, window coins"
    assert " ".join(" ".join(pane._folded([text], 120)).split()) == text and len(pane._folded([text], 120)) > 1
    app.processEvents()
