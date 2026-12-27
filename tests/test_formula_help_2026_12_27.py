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


#: 穴の開いた、傾いた形(どの特徴量も 0 や 1 に止まらない)。
_Y, _X = np.mgrid[:60, :70]
SHAPE = ((np.abs(_Y - 30 + 0.3 * (_X - 35)) < 9) & (np.abs(_X - 35) < 25)) | (np.hypot(_Y - 34, _X - 45) < 14)
SHAPE = SHAPE & (np.hypot(_Y - 33, _X - 44) >= 4)

_NOISE = np.random.default_rng(1).normal(0, 1, (40, 3))
#: 長い薄い板のような点の群と、半径 5 の球のまわりの点の群。
CLOUD = _NOISE * [8.0, 2.0, 0.1] @ np.linalg.qr(_NOISE[:3])[0] + [1.0, 2.0, 3.0]
BALL = _NOISE / np.linalg.norm(_NOISE, axis=1)[:, None] * (5 + 0.02 * np.sin(np.arange(40.0)))[:, None] + [1.0, 2.0, 3.0]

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
    "gaussian_beam": {"waist_um": 80.0, "wavelength_um": 1.064, "distance_mm": 45.0, "n_medium": 1.3},
    "defocus_from_shift": {"shift_um": 12.0, "wavelength_um": 0.6, "f_number": 4.0},
    "mtf_diffraction": {"f_number": 8.0, "wavelength_um": 0.6, "samples": 4},
    "mtf_tangential_sagittal": {"psf": np.outer(np.hanning(17), np.hanning(17)), "pixel_pitch_um": 3.45},
    "pixel_shift_resolution_budget": {"pitch_um": 3.45, "f_number": 5.6, "wavelength_um": 0.6},
    "fiber_numerical_aperture": {"n_core": 1.47, "n_clad": 1.46},
    "fiber_v_number": {"core_radius_um": 4.2, "na": 0.13, "wavelength_nm": 1310.0},
    "brewster_angle_deg": {"n1": 1.1, "n2": 1.52},
    "critical_angle_deg": {"n1": 1.52, "n2": 1.33},
    "fresnel_dielectric": {"cos_i": 0.6, "n1": 1.2, "n2": 1.6},
    "prism_min_deviation_deg": {"apex_deg": 50.0, "glass": 1.6},
    "grating_dispersion": {"groove_density_per_mm": 600.0, "wavelength_nm": 600.0, "incidence_deg": 12.0, "order": 2, "focal_length_mm": 120.0, "illuminated_width_mm": 30.0},
    "wave_grating_orders": {"pitch_um": 2.0, "wavelength_nm": 600.0, "sin_in": 0.2, "orders": [2]},
    "moire_magnification": {"p_mask_um": 2.0, "p_wafer_um": 2.1, "twist_mrad": 30.0},
    "moire_talbot_gap": {"p_mask_um": 3.0, "wavelength_um": 0.6},
    "speckle_reduction": {"n_patterns": 9, "polarizations": 2},
    "lf_disparity_to_depth": {"slope": np.array([-2.5]), "focal_px": 900.0, "baseline": 0.2},
    "emva_photon_exposure": {"irradiance": [0.7], "area_um2": 11.9, "t_exp_ms": 5.0, "wavelength_um": 0.525},
    "emva_snr_curve": {"mu_p": [800.0], "eta": 0.6, "sigma_d": 9.0, "K": 0.1, "sigma_q2": 1 / 12},
    "emva_total_snr": {"mu_p": [8000.0], "eta": 0.6, "sigma_d": 9.0, "K": 0.1, "dsnu_e": 4.0, "prnu": 0.01, "sigma_q2": 1 / 12},
    "emva_exposure_for_snr": {"snr": 40.0, "eta": 0.6, "sigma_d": 9.0, "K": 0.1, "sigma_q2": 1 / 12},
    "emva_sensitivity_threshold": {"eta": 0.6, "sigma_d": 9.0, "K": 0.1, "sigma_q2": 1 / 12},
    "emva_dynamic_range": {"mu_p_sat": 16000.0, "mu_p_min": 14.0},
    "tdi_snr": {"photons_per_stage": 150.0, "stages": [16], "eta": 0.6, "sigma_d": 9.0, "K": 0.1, "sigma_q2": 1 / 12},
    "tdi_sync_mtf": {"frequency_cyc_px": [0.2], "stages": 64, "sync_error": 0.03},
    "relative_illumination": {"half_angle_deg": 25.0, "samples": 3, "exponent": 3.5},
    "irradiance_map": {"light": {"kind": "custom", "intensity": 7.0, "cos_exponent": 2.0, "emitters": np.array([[30.0, -20.0, 90.0]]), "directions": np.array([[0.0, 0.0, -1.0]])}, "shape": (1, 1)},
    "solid_angle_light": {"half_angle_deg": 25.0},
    "coaxial_illumination": {"reflectance": 0.4, "absorptance": 0.1, "back_reflectance": 0.03},
    "illumination_uniformity": {"irradiance": np.linspace(3.0, 5.0, 100).reshape(10, 10), "region_fraction": 0.6},
    "render_lambertian": {"normals": np.array([0.6, 0.0, 0.8]), "albedo": 0.7, "light": np.array([1.0, 1.0, 2.0]), "ambient": 0.1},
    "spc_xbar_r": {"subgroups": np.array([[1.0, 1.2, 0.9], [1.1, 1.4, 1.0], [0.8, 1.0, 1.3]])},
    "spc_cusum": {"signal": [11.0, 10.9], "target": 10.0, "k": 0.3},
    "spc_ewma": {"signal": [10.1, 9.8, 10.3], "target": 10.0, "lam": 0.3, "L": 2.7, "sigma": 0.2},
    "spc_mt_distance": {"data": np.array([[3.0, 1.0]]), "mean": np.array([1.0, 2.0]), "std": np.array([0.5, 0.8]), "inv_corr": np.linalg.inv([[1.0, 0.4], [0.4, 1.0]])},
    "spc_mt_sn_ratio": {"md": np.array([3.0, 4.0, 7.0])},
    "gum_standard_uncertainty": {"table": {"halfwidth": np.array([0.5]), "distribution": ["triangular"]}},
    "gum_expanded": {"table": {"u": np.array([0.2, 0.3]), "sensitivity": np.array([1.0, 2.0]), "dof": np.array([9.0, 20.0])}},
    "msa_gauge_rr": {"table": {"part": [p for p in "ABC" for _ in range(4)], "operator": ["x", "x", "y", "y"] * 3, "value": [1.0, 1.1, 1.2, 1.2, 2.0, 2.1, 2.3, 2.1, 3.1, 3.0, 3.2, 3.3]}},
    "trials_for_all_success": {"p_min": 0.9, "confidence": 0.95},
    "rmse": {"a": np.linspace(0, 1, 64).reshape(8, 8), "b": np.linspace(0.1, 0.9, 64).reshape(8, 8)},
    "fit_circle_geometric": {"points": np.array([[0.0, 5.1], [5.0, 0.0], [0.1, -5.0], [-4.9, 0.0], [3.6, 3.5]])},
    "distance_point_line": {"p": np.array([1.0, 2.0, 4.0]), "line_pt": np.array([0.5, -1.0, 1.0]), "d": np.array([1.0, 2.0, -2.0])},
    "angle_line_plane": {"d": np.array([1.0, 2.0, 2.0]), "n": np.array([0.0, 1.0, -3.0])},
    "profile_params": {"p": np.abs(np.sin(np.arange(60.0)))},
    **{name: {"v": SHAPE, "a": 0.5, "b": 0.5} for name in
       ("circularity", "compactness", "convexity", "eccentricity", "roundness", "height_width_ratio", "area_holes", "moments_region_2nd")},
    "optical_budget": {"focal_mm": 25.0, "working_distance_mm": 200.0, "f_number": 4.0, "pixel_um": 3.45, "wavelength_nm": 530.0, "coc_um": 5.0},
    "interface_budget": {"sensor": {"kind": "sensor", "width": 5120, "height": 4096, "bit_depth": 10}, "interface": "CXP-12"},
    "fresnel_reflectance": {"cos_i": 0.7, "eta1": 1.1, "eta2": 1.6},
    "abcd_trace": {"matrix": [[0.8, 40.0], [-0.02, 0.25]], "height_mm": 1.5, "angle_mrad": 12.0},
    "wavefront_stats": {"coeffs": {(2, 0): 0.05, (3, 1): 0.03}},
    "stokes_analyze": {"stokes": [2.0, 0.6, -0.8, 0.5]},
    "speckle_statistics": {"image": np.random.default_rng(0).exponential(1.0, (32, 32))},
    "fabry_perot_response": {"length_m": 0.3, "wavelength_nm": 1064.0, "itm_transmittance": 0.02, "etm_transmittance": 0.01},
    "oct_design": {"center_nm": 850.0, "bandwidth_nm": 60.0, "n_group": 1.38},
    "itof_noise_budget": {"frequency_hz": 3e7, "signal_electrons": 5000.0, "demod_contrast": 0.6, "ambient_electrons": 800.0, "read_noise_e": 9.0, "n_phases": 4},
    "photon_uncertainty": {"counts": np.array([[7.0, 0.0]]), "zero_floor": 1.0},
    "fit_line3": {"points": CLOUD}, "fit_plane3": {"points": CLOUD}, "fit_sphere3": {"points": BALL},
    "plane_flatness_error": {"points": CLOUD, "exclude_fraction": 0.0},
    "sphere_probing_error": {"points": BALL, "calibrated_diameter": 10.02, "exclude_fraction": 0.0},
    "distance_line_line": {"p1": np.zeros(3), "d1": np.array([1.0, 0.2, 0.0]), "p2": np.array([1.0, 2.0, 3.0]), "d2": np.array([0.0, 1.0, 0.5])},
    "angle_3points": {"a": np.array([1.0, 0.0, 2.0]), "b": np.array([0.0, 0.5, 0.0]), "c": np.array([-1.0, 2.0, 0.3])},
    "angle_between_lines": {"d1": np.array([1.0, 0.0, 2.0]), "d2": np.array([-1.0, 2.0, 0.3])},
    "mse": {"a": np.linspace(0, 1, 64).reshape(8, 8), "b": np.linspace(0.1, 0.9, 64).reshape(8, 8)},
    "delta_e_76": {"lab1": np.array([50.0, 10.0, -8.0]), "lab2": np.array([52.0, 7.0, -3.0])},
    "blob_features": {"labels": SHAPE.astype(int)},
}


def _region(v):
    from skimage.measure import regionprops
    return regionprops(np.asarray(v, int))[0]


def _edge_distances(v):
    """重心から、縁の画素(外と 4 近傍で接する画素)までの距離。op の部品は使わずに数える。"""
    m = np.pad(np.asarray(v, bool), 1)
    inside = m[:-2, 1:-1] & m[2:, 1:-1] & m[1:-1, :-2] & m[1:-1, 2:]
    y, x = np.nonzero(m[1:-1, 1:-1] & ~inside)
    cy, cx = (np.mean(k) for k in np.nonzero(v))
    return np.hypot(y - cy, x - cx)


def _central_moment(v, p, q):
    y, x = np.nonzero(v)
    return float(np.sum((y - y.mean()) ** p * (x - x.mean()) ** q))


#: 表の「何か」で使ってよい計算。領域の量は op の部品を通さない。
HELPERS = {**{k: getattr(np, k) for k in ("mean", "arcsin", "arccos", "sqrt", "sum", "ptp", "dot", "cross", "hypot", "std", "amax", "amin", "size")}, "norm": np.linalg.norm, "len": len,
           "area": np.count_nonzero, "perimeter": lambda v: _region(v).perimeter, "hull_area": lambda v: _region(v).area_convex, "filled_area": lambda v: _region(v).area_filled,
           "half_major": lambda v: _region(v).axis_major_length / 2, "half_minor": lambda v: _region(v).axis_minor_length / 2, "height": lambda v: np.ptp(np.nonzero(v)[0]) + 1, "width": lambda v: np.ptp(np.nonzero(v)[1]) + 1,
           "edge_distances": _edge_distances, "farthest": lambda v: _edge_distances(v).max(), "central_moment": _central_moment}


def _agrees(name, row=0):
    """式に、表の引数・単位で値を入れた答えが、op の返り値と合うか。"""
    import imgmetrics
    import opdocs as docs
    records = docs._records()
    module = next(r["module"] for r in (records[0] if isinstance(records[0], list) else records) if r["name"] == name)
    import ops
    op, given = getattr(__import__(module), name, None) or ops._BY_NAME[name].fn, CASES[name]
    signature = {"v", "a", "b"} if name in ops._BY_NAME else set(inspect.signature(op).parameters)
    helpers = {**HELPERS, "mse": imgmetrics.mse}
    result = op(**given)

    def read(what):
        return eval(re.sub(r"\breturn\b", "RESULT", what), {"__builtins__": {}, **helpers, "RESULT": result, **(result if isinstance(result, dict) and what == key else {}), **given})  # noqa: S307 - この repo の表だけ
    (answer, (key, unit)), *symbols = [formula_ops.OP_FORMULAS[name], *formula_ops.MORE_FORMULAS.get(name, ())][row][1].items()
    values = {}
    for symbol, (what, its_unit) in symbols:
        names = [n for n in ast.walk(ast.parse(re.sub(r"\breturn\b", "RESULT", what), mode="eval"))]
        called = {n.func.id for n in names if isinstance(n, ast.Call)}
        used = {n.id for n in names if isinstance(n, ast.Name)} - called
        assert called <= set(helpers) and used <= signature | {"RESULT"} and used <= set(given) | {"RESULT"}, (name, symbol, what)
        assert used or isinstance(ast.literal_eval(what), float), (name, symbol, what)          # 引数を使わない物は定数だけ
        values[symbol] = {"value": float(np.ravel(read(what))[0]), "unit": its_unit}
    want = result if key == "return" else result[key] if isinstance(result, dict) and key in result else read(key)
    found = formula.op_formula(name)
    latex = [found, *found["more"]][row]["latex"]
    r = formula.formula_values(latex, values, unit=unit)
    assert r["formula"].startswith(latex.split(" = ")[0])
    loose = getattr(want, "dtype", None) == np.float32                                             # 答えが 32 ビットの op は、その丸めまで
    return r["value"] == pytest.approx(float(np.ravel(want)[0]), rel=1.2e-7 if loose else 1e-9)


def test_every_formula_says_what_the_operation_computes():
    assert set(CASES) == set(formula_ops.OP_FORMULAS)
    pytest.importorskip("skimage")
    assert set(formula_ops.MORE_FORMULAS) <= set(CASES)
    wrong = [(name, row) for name in CASES for row in range(1 + len(formula_ops.MORE_FORMULAS.get(name, ()))) if not _agrees(name, row)]
    assert not wrong


def test_an_operation_with_several_answers_has_several_formulas():
    more = formula.op_formula("depth_of_field")["more"]
    assert [next(iter(f["symbols"].values()))["is"] for f in more] == ["near_mm", "far_mm"] and formula.op_formula("airy_radius_um")["more"] == []
    records = opdocs._records()
    record = next(r for r in (records[0] if isinstance(records[0], list) else records) if r["name"] == "depth_of_field")
    page = opdocs._op_md(record, "depth_of_field.md", {})
    assert page.count("$$") == 6 and "far_mm" in page


def test_a_textbook_form_is_shown_only_where_it_differs():
    for name, textbook in formula_ops.TEXTBOOK.items():
        found = formula.op_formula(name)
        assert found["textbook"] and found["textbook"] != found["latex"] and formula_ops.formula_html(textbook)
    assert formula.op_formula("airy_radius_um")["textbook"] == ""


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
