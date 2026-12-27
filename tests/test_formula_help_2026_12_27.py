# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""説明の中の数式: 式は op の実際の返り値と合うか、ヘルプの HTML で組まれるか、組めない式は原文のままか。"""
import ast
import glob
import inspect
import os
import re
import sys

import numpy as np
import pytest

import formula
import formula_ops

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import opdocs  # noqa: E402


#: op の引数。試験の値は、表の「何か」をこの引数で計算して作るので、表の名前と単位が違えば落ちる。
CASES = {
    "snell_angle": {"theta_i_deg": 30.0, "eta1": 1.0, "eta2": 1.5},
    "distance_point_plane": {"p": [1.0, 2, 4], "plane_pt": [0.5, -1, 1], "n": [1.0, 2, -2]},
    "beer_lambert_transmittance": {"path_mm": 30.0, "sigma_per_mm": 0.02},
    "airy_radius_um": {"f_number": 5.6, "wavelength_nm": 550.0},
    "thin_lens": {"focal_mm": 50.0, "object_mm": 200.0},
    "depth_of_field": {"focal_mm": 50.0, "f_number": 8.0, "subject_mm": 2000.0, "coc_mm": 0.03},
    "triangulation_speckle_limit": {"wavelength_um": 0.65, "sin_u_obs": 0.05, "sin_theta": 0.5, "contrast": 0.5},
    "scherrer_size": {"fwhm": 0.3, "two_theta": 40.0, "wavelength": 1.5406, "K": 0.9, "instrumental_fwhm": 0.1},
    "psnr": {"a": np.linspace(0, 1, 64).reshape(8, 8), "b": np.linspace(0.1, 0.9, 64).reshape(8, 8), "data_range": 1.0},
    "spc_capability": {"signal": [9.9, 10.0, 10.2, 10.1, 9.8, 10.05], "lsl": 9.0, "usl": 11.5, "sigma": 0.2},
}


def _agrees(name):
    """式に、表の引数・単位で値を入れた答えが、op の返り値と合うか。"""
    import imgmetrics
    import opdocs as docs
    records = docs._records()
    module = next(r["module"] for r in (records[0] if isinstance(records[0], list) else records) if r["name"] == name)
    op, given = getattr(__import__(module), name), CASES[name]
    signature = set(inspect.signature(op).parameters)
    helpers = {"mean": np.mean, "arcsin": np.arcsin, "mse": imgmetrics.mse}
    (answer, (key, unit)), *symbols = formula_ops.OP_FORMULAS[name][1].items()
    values = {}
    for symbol, (what, its_unit) in symbols:
        used = {n.id for n in ast.walk(ast.parse(what, mode="eval")) if isinstance(n, ast.Name)} - set(helpers)
        assert used and used <= signature and used <= set(given), (name, symbol, what)
        values[symbol] = {"value": float(eval(what, dict(helpers), dict(given))), "unit": its_unit}                    # noqa: S307 - この repo の表だけ
    result = op(**given)
    want = result if key == "return" else result[key]
    r = formula.formula_values(formula.op_formula(name)["latex"], values, unit=unit)
    assert r["formula"].startswith(formula.op_formula(name)["latex"].split(" = ")[0])
    return r["value"] == pytest.approx(float(np.ravel(want)[0]), rel=1e-9)


def test_every_formula_says_what_the_operation_computes():
    assert set(CASES) == set(formula_ops.OP_FORMULAS)
    for name in CASES:
        assert _agrees(name), name


@pytest.mark.parametrize("symbol, entry", [("n_1", ("no_such_argument", "")), ("n_1", ("eta2", "")), (r"\theta_i", ("theta_i_deg", "rad"))])
def test_a_wrong_name_or_unit_in_the_table_is_noticed(monkeypatch, symbol, entry):
    latex, symbols = formula_ops.OP_FORMULAS["snell_angle"]
    monkeypatch.setitem(formula_ops.OP_FORMULAS, "snell_angle", (latex, {**symbols, symbol: entry}))
    try:
        assert not _agrees("snell_angle")
    except (AssertionError, formula.FormulaError):
        pass


def test_symbols_are_readable_without_latex():
    s = formula.op_formula("scherrer_size")["symbols"]
    assert s[r"\theta"] == {"is": "two_theta / 2", "unit": "deg", "plain": "θ"} and s[r"\beta_{0}"]["plain"] == "β_0"
    assert formula_ops.plain_symbol("C_{pk}") == "C_pk" and formula_ops.plain_symbol(r"\mathrm{PSNR}") == "PSNR"


def test_unknown_operations_are_refused():
    with pytest.raises(formula.FormulaError, match="snell_angle"):
        formula.op_formula("snel_angle")


@pytest.mark.parametrize("md", ["$$\\frac{a}{b}$$", "$$\n\\frac{a}{b}\n$$", "```math\n\\frac{a}{b}\n```"])
def test_formula_in_a_help_page_is_typeset(md):
    stored = opdocs.md_to_html("before\n\n" + md + "\n\nafter")
    assert "data:" not in stored and '<code class="formula">\\frac{a}{b}</code>' in stored       # 書庫には LaTeX のまま
    page = formula_ops.typeset_page(stored)
    assert page.count("data:image/svg+xml,") == 1 and 'alt="\\frac{a}{b}"' in page and "$$" not in page and page.index("before") < page.index("<img") < page.index("after")
    assert "<mfrac>" in opdocs.md_to_html(md, math="mathml")


@pytest.mark.parametrize("md, left", [("$$\\unknown{a}$$", "\\unknown{a}"), ("$$x_\\text{面} < 1$$", "x_\\text{面} &lt; 1"), ("$$ a + b", None)])
def test_what_cannot_be_typeset_stays_as_it_was_written(md, left):
    page = formula_ops.typeset_page(opdocs.md_to_html(md))
    assert ("<pre" in page and left in page and "<img" not in page) if left else page.count("<img") == 1


def test_the_guides_are_typeset_and_qt_draws_them():
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["tests"])
    drawn = kept = 0
    for path in sorted(glob.glob(os.path.join(ROOT, "docs", "ops", "**", "*.md"), recursive=True)):
        with open(path, encoding="utf-8") as fh:
            for source in re.findall(r"\$\$(.+?)\$\$", fh.read(), re.S):
                found = formula_ops.formula_html(source.strip())
                drawn, kept = drawn + (found is not None), kept + (found is None)
    assert drawn >= 45, (drawn, kept)
    heights = []
    for md in ("$$\\frac{\\frac{a}{b}}{\\frac{c}{d}}$$", "x"):
        browser = QtWidgets.QTextBrowser()
        browser.setHtml(formula_ops.typeset_page(opdocs.md_to_html(md)))
        browser.document().setTextWidth(600)
        heights.append(browser.document().size().height())
    app.processEvents()
    assert heights[0] > heights[1] + 40                            # 絵の高さの分だけ高い
