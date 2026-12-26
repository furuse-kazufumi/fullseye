# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""説明の中の数式: 式は op の実際の返り値と合うか、ヘルプの HTML で組まれるか、組めない式は原文のままか。"""
import glob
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


def _cases():
    import glassmirror
    import imgmetrics
    import match3d
    import optics
    import optscene
    import pxrd
    import spc
    from coherent import triangulation_speckle_limit
    deg = lambda v: {"value": v, "unit": "deg"}                    # noqa: E731
    p, q, n = np.array([1.0, 2, 4]), np.array([0.5, -1, 1]), np.array([1.0, 2, -2])
    a, b = np.linspace(0, 1, 64).reshape(8, 8), np.linspace(0.1, 0.9, 64).reshape(8, 8)
    x = np.array([9.9, 10.0, 10.2, 10.1, 9.8, 10.05])
    lens, field, cap = optics.thin_lens(50, 200), optics.depth_of_field(50, 8, 2000, 0.03), spc.spc_capability(x, 9.0, 11.5, sigma=0.2)
    return {
        "snell_angle": ({r"\theta_i": deg(30), "n_1": 1.0, "n_2": 1.5}, "deg", match3d.snell_angle(30)),
        "distance_point_plane": ({**{"p_" + c: v for c, v in zip("xyz", p)}, **{"q_" + c: v for c, v in zip("xyz", q)}, **{"n_" + c: v for c, v in zip("xyz", n)}}, "",
                                 match3d.distance_point_plane(p, q, n)),
        "beer_lambert_transmittance": ({r"\sigma": 0.02, "L": 30}, "", glassmirror.beer_lambert_transmittance(30, 0.02)),
        "airy_radius_um": ({r"\lambda": 0.55, "N": 5.6}, "", optscene.airy_radius_um(5.6, 550)),
        "thin_lens": ({"a": 200, "b": _pick(lens, "image")}, "", 1 / 50),
        "depth_of_field": ({"f": 50, "N": 8, "c": 0.03}, "", _pick(field, "hyperfocal")),
        "triangulation_speckle_limit": ({"C": 0.5, r"\lambda": 0.65, "u": np.arcsin(0.05), r"\theta": np.arcsin(0.5)}, "",
                                        _pick(triangulation_speckle_limit(0.65, 0.05, 0.5, 0.5), "")),
        "scherrer_size": ({"K": 0.9, r"\lambda": 1.5406, r"\beta": deg(0.3), r"\theta": deg(20)}, "", pxrd.scherrer_size(0.3, 40, 1.5406)),
        "psnr": ({"R": 1.0, r"\mathrm{MSE}": imgmetrics.mse(a, b)}, "", imgmetrics.psnr(a, b, 1.0)),
        "spc_capability": ({"U": 11.5, "L": 9.0, r"\mu": x.mean(), r"\sigma": 0.2}, "", _pick(cap, "cpk")),
    }


def _pick(result, word):
    if not isinstance(result, dict):
        return float(np.ravel(result)[0])
    keys = [k for k in result if word in k.lower() and np.size(result[k]) == 1] if word else [k for k in result if k.startswith(("dz", "delta", "limit"))]
    assert keys, list(result)
    return float(np.ravel(result[keys[0]])[0])


def test_every_formula_says_what_the_operation_computes():
    cases = _cases()
    assert set(cases) == set(formula_ops.OP_FORMULAS)
    for name, (values, unit, want) in cases.items():
        got = formula.formula_values(formula.op_formula(name)["latex"], values, unit=unit)["value"]
        assert got == pytest.approx(float(np.ravel(want)[0]), rel=1e-9), name


def test_unknown_operations_are_refused():
    with pytest.raises(formula.FormulaError, match="snell_angle"):
        formula.op_formula("snel_angle")


@pytest.mark.parametrize("md", ["$$\\frac{a}{b}$$", "$$\n\\frac{a}{b}\n$$", "```math\n\\frac{a}{b}\n```"])
def test_formula_in_a_help_page_is_typeset(md):
    page = opdocs.md_to_html("before\n\n" + md + "\n\nafter")
    assert page.count("data:image/svg+xml,") == 1 and 'alt="\\frac{a}{b}"' in page and "$$" not in page and page.index("before") < page.index("<img") < page.index("after")
    assert "<mfrac>" in opdocs.md_to_html(md, math="mathml")


@pytest.mark.parametrize("md, left", [("$$\\unknown{a}$$", "\\unknown{a}"), ("$$x_\\text{面} < 1$$", "x_\\text{面} &lt; 1"), ("$$ a + b", None)])
def test_what_cannot_be_typeset_stays_as_it_was_written(md, left):
    page = opdocs.md_to_html(md)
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
        browser.setHtml(opdocs.md_to_html(md))
        browser.document().setTextWidth(600)
        heights.append(browser.document().size().height())
    app.processEvents()
    assert heights[0] > heights[1] + 40                            # 絵の高さの分だけ高い
