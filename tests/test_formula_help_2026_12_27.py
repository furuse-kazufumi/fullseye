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
    "spc_mt_distance": {"data": np.array([[3.0, 1.0], [2.0, 2.5], [1.5, 0.7], [2.2, 1.9]]), "mean": np.array([1.0, 2.0]), "std": np.array([0.5, 0.8]), "inv_corr": np.linalg.inv([[1.0, 0.4], [0.4, 1.0]])},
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
    "plane_flatness_error": {"points": CLOUD},
    "sphere_probing_error": {"points": BALL, "calibrated_diameter": 10.02},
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


def _call(name):
    """op そのものと、その引数 -> 既定値(領域の op は台帳でなく画像の op なので v・a・b)。"""
    import fullseye
    import ops
    op = getattr(fullseye.ledger, name, None)
    if op is None:
        return ops._BY_NAME[name].fn, {"v": inspect.Parameter.empty, "a": 0.5, "b": 0.5}
    return op, {k: p.default for k, p in inspect.signature(op).parameters.items()}


def _rows(name):
    return [(*row, "", "")[:4] for row in (formula_ops.OP_FORMULAS[name], *formula_ops.MORE_FORMULAS.get(name, ()))]


def _biggest(v):
    """8 近傍でつながる一番大きい塊(op の部品は使わない)。"""
    from scipy import ndimage
    labels, _ = ndimage.label(np.asarray(v) > 0.5, np.ones((3, 3)))
    count = np.bincount(labels.ravel())
    count[0] = 0
    return labels == count.argmax()


def _kept(name, points, fraction):
    """最初の当てはめから遠い floor(割合 × n) 点を外した残り。当てはめは op の部品を使わない。"""
    from scipy.optimize import least_squares
    centre = points.mean(0)
    if name == "plane_flatness_error":
        away = np.abs((points - centre) @ np.linalg.svd(points - centre)[2][2])
    else:
        x = least_squares(lambda x: np.linalg.norm(points - x[:3], axis=1) - x[3], [*centre, 1.0], xtol=1e-15, ftol=1e-15, gtol=1e-15).x
        away = np.abs(np.linalg.norm(points - x[:3], axis=1) - x[3])
    return points[np.sort(np.argsort(away, kind="stable")[:len(points) - int(np.floor(fraction * len(points)))])]


def _surface(size_mm, shape, height, z_mm):
    """最初の画素(左上)の位置と、上向きの法線。y は上が正。"""
    pitch = np.array([size_mm[1] / shape[1], size_mm[0] / shape[0]])
    h = np.zeros((2, 2)) if height is None else np.asarray(height)[:2, :2]
    n = np.array([-(h[0, 1] - h[0, 0]) / pitch[0], (h[1, 0] - h[0, 0]) / pitch[1], 1.0])
    return np.array([(pitch[0] - size_mm[1]) / 2, (size_mm[0] - pitch[1]) / 2, z_mm + h[0, 0]]), n / np.linalg.norm(n)


def _angle(a, b):
    return np.arccos(np.dot(a, b) / np.linalg.norm(a) / np.linalg.norm(b))


def _emitters(light, at, normal):
    total = 0.0
    for e, d in zip(light["emitters"], light["directions"]):
        total += max(0.0, np.cos(_angle(at - e, d))) ** light["cos_exponent"] * max(0.0, np.cos(_angle(e - at, normal))) / np.sum((at - e) ** 2)
    return total


def _helpers(name):
    import raytrace
    regions = ("area", "perimeter", "hull_area", "filled_area", "half_major", "half_minor", "height", "width", "edge_distances", "farthest", "central_moment")
    return {**HELPERS, **{k: (lambda v, *more, f=HELPERS[k]: f(_biggest(v), *more)) for k in regions},
            **{k: getattr(np, k) for k in ("abs", "cos", "radians", "average", "corrcoef", "shape", "var")}, "inv": np.linalg.inv, "angle_of": _angle, "sum_over_emitters": _emitters,
            "mse": lambda a, b: np.mean((np.asarray(a, float) - np.asarray(b, float)) ** 2), "kept": lambda p, f: _kept(name, p, f),
            "type_range": lambda a: float(np.iinfo(a.dtype).max) if a.dtype.kind == "u" else 1.0,
            "refractive_index": lambda glass, nm: raytrace.refractive_index(glass, nm / 1000) if isinstance(glass, str) else glass,
            "hyperfocal": lambda f, n, c: f + f * f / (n * c * 1e-3), "surface_point": lambda size, shape, h, z: _surface(size, shape, h, z)[0],
            "surface_normal": lambda size, shape, h, facing: _surface(size, shape, h, 0.0)[1] * (1 if facing == "up" else -1),
            "parallel": lambda a, b: np.linalg.norm(np.cross(a, b)) < 1e-9 * np.linalg.norm(a) * np.linalg.norm(b)}


def _agrees(name, row=0, given=None):
    """式に、表の引数・単位で値を入れた答えが、op の返り値と合うか。省いた引数は **op の既定値**。条件がこの引数で成り立たない時は ``None``。"""
    given = CASES[name] if given is None else given
    op, defaults = _call(name)
    whole = {k: v for k, v in {**defaults, **given}.items() if v is not inspect.Parameter.empty}
    whole = {k: np.asarray(v) if isinstance(v, list) else v for k, v in whole.items()}
    signature, helpers, result = set(defaults), _helpers(name), op(**given)
    latex, symbols, when, _ = _rows(name)[row]
    (answer, (key, unit)), *symbols = symbols.items()

    def read(what):
        return eval(re.sub(r"\breturn\b", "RESULT", what), {"__builtins__": {}, "isinstance": isinstance, "str": str, **helpers, "RESULT": result,  # noqa: S307 - この repo の表だけ
                                                            **(result if isinstance(result, dict) and what == key else {}), **whole})
    values = {}
    for symbol, (what, its_unit) in [*symbols, ("when", (when or "1.0", ""))]:
        names = [n for n in ast.walk(ast.parse(re.sub(r"\breturn\b", "RESULT", what), mode="eval"))]
        called = {n.func.id for n in names if isinstance(n, ast.Call)}
        used = {n.id for n in names if isinstance(n, ast.Name)} - called
        assert called <= set(helpers) and used <= signature | {"RESULT"}, (name, symbol, what)
        assert used or isinstance(ast.literal_eval(what), float), (name, symbol, what)          # 引数を使わない物は定数だけ
        if symbol == "when":
            assert "RESULT" not in used, (name, what)                                           # 条件は、計算の前に分かる物だけで書く
        else:
            values[symbol] = (what, its_unit)
    if when and not np.ravel(read(when))[0]:
        return None
    values = {symbol: {"value": float(np.ravel(read(what))[0]), "unit": its_unit} for symbol, (what, its_unit) in values.items()}
    want = result if key == "return" else result[key] if isinstance(result, dict) and key in result else read(key)
    want = float(np.ravel(want)[0])
    found = formula.op_formula(name)
    shown = [found, *found["more"]][row]
    if shown["formula"].endswith(r"\infty"):
        return want == float("inf")
    r = formula.formula_values(shown["latex"], values, unit=unit)
    assert r["formula"].startswith(shown["formula"].split(" = ")[0]) and ("only when" in r["latex"]) == bool(when)
    loose = getattr(result, "dtype", None) == np.float32                                           # 答えが 32 ビットの op は、その丸めまで
    return r["value"] == pytest.approx(want, rel=1.2e-7 if loose else 1e-9)


_R = np.random.default_rng(3)
_TWO_PIECES = SHAPE.copy()
_TWO_PIECES[:6, :9] = True
_PLATE = _R.normal(0, 1, (700, 3)) * [30.0, 20.0, 0.01]
_PLATE[7, 2] = 0.5
_SPHERE = _R.normal(0, 1, (700, 3))
_SPHERE = _SPHERE / np.linalg.norm(_SPHERE, axis=1)[:, None] * (12 + 0.01 * _R.normal(0, 1, 700))[:, None] + [1.0, 2.0, 3.0]
_SPHERE[9] += [0.3, 0.2, 0.0]
_LAMP = CASES["irradiance_map"]["light"]
_LAMPS = {**_LAMP, "emitters": np.array([[30.0, -20.0, 90.0], [-10.0, 40.0, 70.0]]), "directions": np.array([[0.0, 0.0, -1.0], [0.0, -0.6, -0.8]])}
_BYTES = {"a": np.arange(64, dtype=np.uint8).reshape(8, 8), "b": np.arange(1, 65, dtype=np.uint8).reshape(8, 8)}
_REGIONS = ("circularity", "compactness", "convexity", "eccentricity", "roundness", "height_width_ratio", "area_holes", "moments_region_2nd")

#: op -> 式の表に出てこない引数、または計算の枝を選ぶ引数を変えた呼び方。どれも、ほかの引数は op の既定値のまま。
#: 式の表にも、ここにも無い省ける引数があると :func:`test_every_argument_is_in_the_formula_or_was_tried` が落ちる。
VARIANTS = {
    "fresnel_dielectric": [{"cos_i": 0.6, "polarization": p} for p in ("s", "p")] + [{"cos_i": 0.3, "n1": 1.5, "n2": 1.0, "polarization": p} for p in ("s", "unpolarized")],
    "fresnel_reflectance": [{"cos_i": -0.6}, {"cos_i": 0.3, "eta1": 1.5, "eta2": 1.0}],
    "scherrer_size": [{"fwhm": 0.3, "two_theta": 40.0, "wavelength": 1.54, "instrumental_fwhm": 0.1, "combine": "lorentz"}],
    "psnr": [_BYTES, {"a": SHAPE, "b": _TWO_PIECES}, {"a": SHAPE, "b": SHAPE}],
    "spc_capability": [{"signal": _R.normal(10, 1, 30), "lsl": 6.0, "usl": 15.0, "subgroup": 5, "within": w} for w in ("rbar", "pooled")],
    "mtf_diffraction": [{"samples": 9}], "relative_illumination": [{"samples": 9}],
    "mtf_tangential_sagittal": [{**CASES["mtf_tangential_sagittal"], "tangential_axis": "x"}],
    "pixel_shift_resolution_budget": [{"pitch_um": 3.0, "f_number": 4.0, "fill_factor": 0.7, "step_px": 0.25}],
    "fiber_numerical_aperture": [{"n_core": "N-BK7", "n_clad": 1.46, "wavelength_nm": 850.0}, {"n_core": 2.0, "n_clad": 1.2}],
    "prism_min_deviation_deg": [{"wavelength_nm": 450.0}, {"wavelength_nm": 450.0, "glass": 1.6}],
    "moire_magnification": [{"moving": "mask", "twist_mrad": 20.0}], "moire_talbot_gap": [{"gap_um": 14.0, "duty": 0.4, "samples": 256}],
    "speckle_reduction": [{"n_patterns": 4, "cutoff": 0.8}],
    "lf_disparity_to_depth": [{"slope": np.array([0.2]), "min_slope": 0.1}, {"slope": np.array([0.05]), "min_slope": 0.1, "far_depth": 77.0}],
    "tdi_snr": [{"architecture": "digital"}, {"architecture": "digital", "stages": [16]}],
    "tdi_sync_mtf": [{"yaw_deg": 8.0}, {"yaw_deg": -6.0, "sync_error": 0.02, "frequency_cyc_px": [0.2, 0.31]}],
    "irradiance_map": [{"light": _LAMP, "z_mm": 12.0}, {"light": _LAMP, "size_mm": (30.0, 80.0), "shape": (6, 9), "height": np.add.outer(np.arange(6.0), 2 * np.arange(9.0))},
                       {"light": _LAMPS}, {"light": _LAMPS, "shape": (5, 7), "z_mm": -8.0}, {"light": {**_LAMP, "emitters": -_LAMP["emitters"], "directions": -_LAMP["directions"]}, "facing": "down"}],
    "solid_angle_light": [{"half_angle_deg": 30.0, "tilt_deg": 40.0, "azimuth_deg": 70.0, "radiance": 3.0, "distance_mm": 50.0, "n": 16}],
    "coaxial_illumination": [{"part": "matte", "reflectance": 0.3, "shape": (5, 5), "n_panel": 8}, {"plate_thickness_mm": 2.0, "plate_index": 1.6, "panel_mm": 80.0, "panel_distance_mm": 50.0,
                             "camera_distance_mm": 150.0, "field_mm": 15.0, "telecentric": True, "panel_radiance": np.ones((3, 3))}],
    "illumination_uniformity": [{"irradiance": np.linspace(3.0, 5.0, 100).reshape(10, 10), "region_fraction": 0.4}],
    "spc_cusum": [{"signal": [11.0, 10.9], "target": 10.0, "h": 1.0}],
    "spc_mt_distance": [{"data": _R.normal(5, 1, (20, 3)), "threshold": 1.0}, {**CASES["spc_mt_distance"], "threshold": 1.0}],
    "gum_standard_uncertainty": [{"table": {"half": np.array([0.5]), "kind": ["uniform"]}, "halfwidth": "half", "distribution": "kind"}],
    "gum_expanded": [{**CASES["gum_expanded"], "table": {**CASES["gum_expanded"]["table"], "dof": np.array([np.inf, np.inf])}, "correlation": [[1.0, 0.8], [0.8, 1.0]], "level": 0.99},
                     {"table": {"x": np.array([0.2, 0.3]), "c": np.array([1.0, 2.0]), "nu": np.array([9.0, 20.0])}, "u": "x", "sensitivity": "c", "dof": "nu", "estimate": 5.0,
                      "lower_bound": 0.0, "upper_bound": 9.0}],
    "msa_gauge_rr": [{"table": {{"part": "p", "operator": "o", "value": "x"}[k]: v for k, v in CASES["msa_gauge_rr"]["table"].items()}, "part": "p", "operator": "o", "value": "x",
                      "tolerance": 4.0, "pool_interaction": False, "pool_alpha": 0.1}],
    "fit_circle_geometric": [{**CASES["fit_circle_geometric"], "max_iterations": 60, "radius_limit_factor": 1e4}],
    "profile_params": [{"p": np.abs(np.sin(np.arange(60.0))), "dx": 0.2, "n_sampling": 3}],
    "blob_features": [{"labels": SHAPE.astype(int), "spacing": 0.05}, {"labels": SHAPE.astype(int), "only": [1]}],
    "optical_budget": [{"na": 0.1}, {"f_number": 4.0, "coc_um": 9.0}, {"f_number": 22.0, "focal_mm": 8.0, "working_distance_mm": 3000.0}],
    "depth_of_field": [{"subject_mm": 20000.0}],
    "interface_budget": [{**CASES["interface_budget"], "line_scan": True}, {**CASES["interface_budget"], "links": 2, "efficiency": 0.7}],
    "wavefront_stats": [{**CASES["wavefront_stats"], "radial": 64, "angular": 96}],
    "speckle_statistics": [{**CASES["speckle_statistics"], "roi": (0, 16, 4, 30), "upsample": 2}],
    "fabry_perot_response": [{"length_m": 0.3, "wavelength_nm": 1550.0, "itm_transmittance": 0.1, "etm_transmittance": 0.02, "itm_loss": 0.01, "etm_loss": 0.02}],
    "oct_design": [{"mode": "ss", "linewidth_nm": 0.1, "n_pixels": 1024, "wl_min_nm": 780.0, "wl_max_nm": 900.0, "grid": "k", "window": "hamming", "beam_waist_um": 5.0,
                    "photons_mirror_per_pixel": 1e6, "photons_ref_per_pixel": 1e7, "eta": 0.5, "sigma_d": 3.0, "reflectivity": 1e-3},
                   {"spectrometer_fwhm_px": 2.0, "focal_mm": 30.0, "beam_diameter_mm": 3.0}],
    "itof_noise_budget": [{"signal_electrons": 900.0, "demod_contrast": 0.3, "ambient_electrons": 50.0}],
    "photon_uncertainty": [{"counts": np.array([[7.0, 3.0]]), "relative": True}],
    "plane_flatness_error": [{"points": _PLATE}, {"points": _PLATE, "exclude_fraction": 0.02}],
    "sphere_probing_error": [{"points": _SPHERE, "calibrated_diameter": 24.0}, {"points": _SPHERE, "calibrated_diameter": 24.0, "exclude_fraction": 0.02}],
    "distance_line_line": [{"p1": np.zeros(3), "d1": np.array([1.0, 0.0, 0.0]), "p2": np.array([5.0, 3.0, 4.0]), "d2": np.array([-2.0, 0.0, 0.0])}],
    **{name: [{"v": _TWO_PIECES.astype(float), "a": 0.2, "b": 0.9}] for name in _REGIONS},
}


def _calls(name):
    """この op を試す呼び方: 例・省ける引数を全部省いた例・枝を選ぶ呼び方。"""
    _, defaults = _call(name)
    return [CASES[name], {k: v for k, v in CASES[name].items() if defaults[k] is inspect.Parameter.empty or name in _REGIONS or (name, k) in _NEEDED}, *VARIANTS.get(name, [])]


#: 既定値では op が答えない引数(どちらか一方を渡す決まり)。
_NEEDED = {("optical_budget", "f_number")}


def test_every_formula_says_what_the_operation_computes():
    """例でも、**op の既定値のまま**でも、枝を選ぶ引数でも。どの式もどこかで成り立ち、どの呼び方でも答えごとに 1 つの式が成り立つ。"""
    assert set(CASES) == set(formula_ops.OP_FORMULAS) and set(formula_ops.MORE_FORMULAS) <= set(CASES) and set(VARIANTS) <= set(CASES)
    pytest.importorskip("skimage")
    wrong, never = [], []
    for name in CASES:
        rows = _rows(name)
        held = set()
        for number, given in enumerate(_calls(name)):
            found = {row: _agrees(name, row, given) for row in range(len(rows))}
            wrong += [(name, row, number) for row, ok in found.items() if ok is not None and not ok]
            now = [row for row, ok in found.items() if ok is not None]
            held.update(now)
            answers = [next(iter(rows[row][1].values()))[0] for row in now]
            every = {next(iter(r[1].values()))[0] for r in rows}
            if len(set(answers)) != len(answers) or set(answers) != every:
                wrong.append((name, "answers", number, answers))
            chosen = formula.op_formula(name, given)
            if [f["formula"] for f in [chosen, *chosen["more"]]] != [formula.op_formula(name)["formula"] if row == 0 else formula.op_formula(name)["more"][row - 1]["formula"] for row in now]:
                wrong.append((name, "op_formula", number))
        never += [(name, row) for row in range(len(rows)) if row not in held]
    assert not wrong and not never


def test_every_argument_is_in_the_formula_or_was_tried():
    """省ける引数を数え直す: 式の表に出るか、変えて試したか。新しい引数が op に足されると、ここで落ちる。"""
    silent = []
    for name in CASES:
        _, defaults = _call(name)
        written = set(re.findall(r"[A-Za-z_]\w*", " ".join([w for _, symbols, when, _ in _rows(name) for w in [when, *(v for v, _ in symbols.values())]])))
        tried = {k for given in [CASES[name], *VARIANTS.get(name, [])] for k in given}
        silent += [(name, k) for k in defaults if k not in written | tried]
    assert silent == []


@pytest.mark.parametrize("name, given, says", [
    ("fresnel_dielectric", {"polarization": "s"}, "polarization == 's'"), ("fresnel_dielectric", {"polarization": "S", "cos_i": 0.5}, "polarization == 's'"),
    ("photon_uncertainty", {"relative": True}, "relative == True"), ("fresnel_dielectric", {"cos_i": [0.9, 0.1], "n1": 1.5, "n2": 1.0}, "polarization == 'unpolarized'")])
def test_the_condition_stands_below_the_formula_everywhere(name, given, says, tmp_path):
    """窓・LaTeX・報告書・MCP・ヘルプのどれでも、式のすぐ下に条件が出る。"""
    import zipfile

    import fullseye_view_formula_model as model
    found = formula.op_formula(name, given)
    assert found["when"].startswith(says) and found["latex"].count(r"\text{only when ") == 1
    spoken = "only when " + says
    line = model.Line(model.pack(found["latex"], kind="formula")["meta"]["lines"][0])
    words = line.steps[1][3]
    assert len(line.steps) == 2 and "".join(n.text for n in words).startswith(spoken)              # 窓
    layout = model.Layout([line], 22, 420)
    assert layout.width <= 420 and len({p.y for p in layout.parts if p.step == 1}) >= (2 if len(words) > 6 else 1)      # 狭い窓では折る。切れない
    assert model.read_tex(found["latex"]) == ([found["latex"]], "")                                 # MCP の text はここを通る
    for kind in ("docx", "pptx", "html"):
        path = tmp_path / ("f." + kind)
        getattr(formula, "write_formula_" + kind)(str(path), [found["latex"]])
        if kind == "html":
            text = path.read_text(encoding="utf-8")
        else:
            with zipfile.ZipFile(path) as z:
                text = " ".join(z.read(n).decode("utf-8") for n in z.namelist() if n.endswith("document.xml") or "slides/slide" in n and n.endswith(".xml"))
        import html
        assert spoken in html.unescape(text).replace("\u00a0", " "), kind
    records = opdocs._records()
    page = opdocs._op_md(next(r for r in (records[0] if isinstance(records[0], list) else records) if r["name"] == name), name + ".md", {})
    assert page.index("$$" + found["formula"] + "$$") < page.index("この式が成り立つのは次の時だけ: `" + found["when"])


def test_the_condition_stays_with_the_numbers():
    import fullseye_view_formula_model as model
    latex = formula.op_formula("photon_uncertainty", {"relative": True})["latex"]
    r = formula.formula_values(latex, {"n": 30.0, "n_0": 0.0})
    assert r["value"] == pytest.approx(30 ** -0.5) and r["latex"].endswith(r"\\ \text{only when relative == True} \end{gathered}") and "only when" not in r["answer"]
    line = model.Line(model.pack(latex, kind="formula", values={"n": 30.0, "n_0": 0.0})["meta"]["lines"][0])
    assert [s[0] for s in line.steps] == ["formula", "with values", "answer", ""] and line.text().endswith("(only when relative == True)")


def test_arguments_that_the_operation_does_not_have_are_refused():
    with pytest.raises(formula.FormulaError, match="polarization"):
        formula.op_formula("fresnel_dielectric", {"polarisation": "s"})
    with pytest.raises(formula.FormulaError, match="dict"):
        formula.op_formula("fresnel_dielectric", ["s"])
    assert len(formula.op_formula("fresnel_dielectric", {})["more"]) == 1                            # cos_i が無いので、全反射かどうかは決まらない


def test_words_and_notes_are_explained_in_every_language():
    used = {w for name in CASES for _, symbols, when, _ in _rows(name) for w in formula_ops._words_in(" ".join([when, *(v for v, _ in symbols.values())]))}
    assert used == set(formula_ops.WORDS)
    assert {note for name in CASES for *_, note in _rows(name) if note} == set(formula_ops.NOTES)
    for english, japanese in [("This formula holds only when", "この式が成り立つのは次の時だけ:"), *formula_ops.NOTES.items(), *formula_ops.WORDS.values()]:
        assert opdocs.T(japanese, "en") == english
        assert all(opdocs.T(japanese, lang) not in (japanese, english) for lang in ("zh", "tw", "ko", "de", "hi")), japanese


def test_an_operation_with_several_answers_has_several_formulas():
    more = formula.op_formula("depth_of_field")["more"]
    assert [next(iter(f["symbols"].values()))["is"] for f in more] == ["near_mm", "far_mm", "far_mm"] and formula.op_formula("airy_radius_um")["more"] == []
    records = opdocs._records()
    record = next(r for r in (records[0] if isinstance(records[0], list) else records) if r["name"] == "depth_of_field")
    page = opdocs._op_md(record, "depth_of_field.md", {})
    assert page.count("$$") == 8 and "far_mm" in page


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
    assert s[r"\theta"] == {"is": "two_theta / 2", "unit": "deg", "plain": "θ", "means": ""} and s[r"\beta_{0}"]["plain"] == "β_0"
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
