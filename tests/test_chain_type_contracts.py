# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""連鎖ファザー wave-4 TYPEMISS 第 3 層 7 op の型契約回帰。

ops3d/ops1d の目録が宣言する out 型と call() の実返却が一致すること
(=「目録の型の嘘」の再発防止)を、正本の検証関数 tools/chain_fuzz.TYPE_CHECKS
で固定する。先例: tests/test_volprobe.py::test_ops3d_call_returns_declared_types。

対象(wave-4 署名):
  - local_min_max_funct_1d  dict{"max","min"}      → table 宣言に修正
  - match_funct_1d_trans    dict{"shift","score"}  → table 宣言に修正
  - mean_curvature          (N,) ndarray           → signal 宣言に修正
  - gaussian_curvature      (N,) ndarray           → signal 宣言に修正
  - curvature_torsion       (kappa, tau) 同格対    → adapter stack で (2,N) pairs
  - arc_length              (cumulative, total)    → adapter で全長 float(measurement)
  - surface_form_error      (residual, rms, pv)    → adapter で pv float(measurement)
"""
import numpy as np
import pytest

pytest.importorskip("torch")   # ops3d は torch 依存モジュールを束ねる

import ops1d
import ops3d
from tools.chain_fuzz import TYPE_CHECKS


def _check(registry, name, value):
    """registry の宣言 out 型に対する TYPE_CHECKS を value が通ることを表明。"""
    out = registry[name]["out"]
    check = TYPE_CHECKS.get(out)
    assert check is not None, f"{name}: 宣言型 {out!r} が TYPE_CHECKS に無い(語彙の穴)"
    assert check(value), (
        f"{name}: declared {out!r} but call() returned "
        f"{type(value).__name__}{getattr(value, 'shape', '')}")


def _helix(n=60, a=2.0, b=0.5):
    """螺旋 r=(a cosθ, a sinθ, bθ) — curve3d の GT 検証にも使う標準曲線。"""
    th = np.linspace(0.0, 4.0 * np.pi, n)
    return np.stack([a * np.cos(th), a * np.sin(th), b * th], axis=1)


def _sphere_points(n=80, seed=0):
    """半径 1 の球面上の点群(曲率 op 用の実データ)。"""
    rng = np.random.default_rng(seed)
    v = rng.standard_normal((n, 3))
    return v / np.linalg.norm(v, axis=1, keepdims=True)


# --------------------------------------------------------------------------- #
# ops1d(funct1d)— dict 返却 → table 宣言
# --------------------------------------------------------------------------- #
def test_local_min_max_funct_1d_table():
    """local_min_max_funct_1d: dict{"max","min"} が table 宣言を通る。"""
    y = np.sin(np.linspace(0, 4 * np.pi, 64))
    r = ops1d.call("local_min_max_funct_1d", y)
    assert ops1d.OPS1D["local_min_max_funct_1d"]["out"] == "table"
    _check(ops1d.OPS1D, "local_min_max_funct_1d", r)
    assert set(r) == {"max", "min"} and len(r["max"]) >= 1 and len(r["min"]) >= 1


def test_match_funct_1d_trans_table():
    """match_funct_1d_trans: dict{"shift","score"} が table 宣言を通り、shift が復元される。"""
    y1 = np.sin(np.linspace(0, 4 * np.pi, 128))
    y2 = np.roll(y1, 5)                      # y2 = y1 を右へ 5 → shift = -5
    r = ops1d.call("match_funct_1d_trans", y1, y2)
    assert ops1d.OPS1D["match_funct_1d_trans"]["out"] == "table"
    _check(ops1d.OPS1D, "match_funct_1d_trans", r)
    assert r["shift"] == -5


# --------------------------------------------------------------------------- #
# ops3d(curvature3d)— 点ごと (N,) 曲率列 → signal 宣言
# --------------------------------------------------------------------------- #
def test_mean_curvature_signal():
    """mean_curvature: (N,) 配列が signal 宣言を通る(単位球で |H|≈1)。"""
    p = _sphere_points()
    r = ops3d.call("mean_curvature", p, k=25)
    assert ops3d.OPS3D["mean_curvature"]["out"] == "signal"
    _check(ops3d.OPS3D, "mean_curvature", r)
    assert r.shape == (len(p),)
    assert np.median(np.abs(r)) == pytest.approx(1.0, rel=0.3)


def test_gaussian_curvature_signal():
    """gaussian_curvature: (N,) 配列が signal 宣言を通る(単位球で K≈1)。"""
    p = _sphere_points()
    r = ops3d.call("gaussian_curvature", p, k=25)
    assert ops3d.OPS3D["gaussian_curvature"]["out"] == "signal"
    _check(ops3d.OPS3D, "gaussian_curvature", r)
    assert r.shape == (len(p),)
    assert np.median(r) == pytest.approx(1.0, rel=0.3)


# --------------------------------------------------------------------------- #
# ops3d(curve3d)— 同格タプルは stack、補助つきタプルは本体を剥がす
# --------------------------------------------------------------------------- #
def test_curvature_torsion_pairs():
    """curvature_torsion: (kappa, tau) が adapter で **(N,2)** に並べられ pairs を通る。

    2026-09-02 まで adapter は ``np.stack(r)`` = **(2,N)** を作っていた。当時
    ``TYPE_CHECKS["pairs"]`` が ``lambda v: True`` で何でも通したため誰も気づけ
    なかったが、``pairs`` の正典は消費側 6 op を実行して確かめると **(N,2)**
    (または同じ長さの 1-D 2 本)で、(2,N) は名指しで拒否される
    ("pairs: must be (N, 2) or a 2-tuple of equal-length 1-D arrays")。
    """
    c = _helix()
    r = ops3d.call("curvature_torsion", c)
    assert ops3d.OPS3D["curvature_torsion"]["out"] == "pairs"
    _check(ops3d.OPS3D, "curvature_torsion", r)
    assert isinstance(r, np.ndarray) and r.shape == (len(c), 2)
    # 螺旋の解析値 κ=a/(a²+b²)=0.4706, τ=b/(a²+b²)=0.1176(端点は数値微分が乱れる)
    a2b2 = 2.0 ** 2 + 0.5 ** 2
    assert np.median(r[:, 0]) == pytest.approx(2.0 / a2b2, rel=0.1)
    assert np.median(r[:, 1]) == pytest.approx(0.5 / a2b2, rel=0.1)


def test_arc_length_measurement():
    """arc_length: (cumulative, total) が adapter で全長 float に剥がれ measurement を通る。"""
    c = _helix()
    r = ops3d.call("arc_length", c)
    assert ops3d.OPS3D["arc_length"]["out"] == "measurement"
    _check(ops3d.OPS3D, "arc_length", r)
    # 螺旋の解析全長 = θ_max·√(a²+b²)(折れ線近似なのでわずかに短い)
    exact = 4.0 * np.pi * np.sqrt(2.0 ** 2 + 0.5 ** 2)
    assert 0.99 * exact < r <= exact


# --------------------------------------------------------------------------- #
# ops3d(match3d)— (residual, rms, pv) → pv を剥がして measurement
# --------------------------------------------------------------------------- #
def test_surface_form_error_measurement():
    """surface_form_error: adapter が pv(残差 peak-to-valley)を返し measurement を通る。"""
    yy, xx = np.mgrid[0:16, 0:16].astype(float)
    height = 0.3 * xx + 0.1 * yy               # 傾いた理想平面 → 残差 0
    bump = height.copy()
    bump[8, 8] += 1.0                           # 1 点の欠陥 → pv ≈ 1
    r_flat = ops3d.call("surface_form_error", height, degree=1)
    r_bump = ops3d.call("surface_form_error", bump, degree=1)
    assert ops3d.OPS3D["surface_form_error"]["out"] == "measurement"
    _check(ops3d.OPS3D, "surface_form_error", r_flat)
    _check(ops3d.OPS3D, "surface_form_error", r_bump)
    assert r_flat == pytest.approx(0.0, abs=1e-9)
    assert r_bump == pytest.approx(1.0, rel=0.05)


def test_opsmath_call_returns_declared_types():
    """math 次元追加(2026-09-01)の初走行で mat_svd/mat_eigh が「宣言 table・
    実際 tuple」の型の嘘として検出された回帰。opsmath.call() が全 26 op
    (tier1 16 + tier2 complex 10)で宣言 out 型どおり返すことを TYPE_CHECKS で
    固定する。tier2 は cpoints/cscalar という新語彙を足したので、その語彙が
    ファザー側に登録されているか(= 未検査で素通りしないか)もここで担保する。"""
    import mathops
    import opsmath
    rng = np.random.default_rng(0)
    A = rng.standard_normal((6, 4))
    S = rng.standard_normal((5, 5))
    spd = S @ S.T + 5.0 * np.eye(5)
    x = np.linspace(0.0, 1.0, 16)
    y = np.sin(x * 6.0)
    args = {
        "mat_solve": (spd, np.ones(5)), "mat_lstsq": (A, np.ones(6)),
        "mat_svd": (A,), "mat_eigh": (spd,), "mat_pinv": (A,),
        "mat_cond": (spd,),
        "mat_lu": (S,), "mat_qr": (A,), "mat_cholesky": (spd,), "mat_eig": (S,),
        "stat_describe": (y,), "stat_histogram": (y,),
        "stat_covariance": (A,), "stat_correlation": (A,),
        "stat_zscore": (y,),
        "interp_linear": (x, y, x[:8] + 0.01),
        "interp_cubic": (x, y, x[:8] + 0.01),
        # 散在点は 1-D でも成立する(points は (n, d)、1-D は (n, 1) と読む)
        "interp_scattered": (x[:, None], y, x[:8, None] + 0.01),
        "poly_fit": (x, y, 3), "poly_eval": (np.array([1.0, 0.0, -1.0]), x),
        "poly_roots": (np.array([1.0, 0.0, -1.0]),),
    }
    # tier2 complex: 単位円の輪郭とその上の標本値(全て閉形式で検証済みの入力)
    zc = np.exp(2j * np.pi * np.arange(64) / 64.0)
    gx = np.linspace(-1.0, 1.0, 9)
    gX, gY = np.meshgrid(gx, gx)
    args.update({
        "cplx_contour_circle": (),
        "cplx_poly_eval": (np.array([1.0, 0.0, -1.0]), zc),
        "cplx_contour_integral": (zc, 1.0 / zc),
        "cplx_winding_number": (zc,),
        "cplx_cauchy_value": (zc, zc ** 2, 0.3),
        "cplx_argument_principle": (zc, zc ** 3),
        "cplx_laurent_coeffs": (zc, 1.0 / (zc - 0.5)),
        "cplx_joukowski": (zc,),
        "cplx_mobius": (zc, 1.0, -1j, 1.0, 1j),
        "cplx_cr_residual": ((gX + 1j * gY) ** 2,),
    })
    # tier2 complex の第 2 陣(2026-09-22)。ここで測るのは「宣言した型どおり返すか」
    # だけなので窓は小さく取る —— 絵の解像度は要らないし、既定の 256x256 を 8 op 分
    # 回すと門そのものが重くなる。
    zw = mathops.cplx_plane_grid(0j, 2.0, (24, 24))
    args.update({
        "cplx_plane_grid": (0j, 2.0, (24, 24)),
        "cplx_rational_field": (np.array([0.5 + 0j]), np.array([-0.5 + 0j]),
                                1.0, 0j, 2.0, (24, 24)),
        "cplx_domain_colour": (zw,),
        "cplx_newton_basins": (np.array([1.0, 0.0, 0.0, -1.0]), 0j, 2.0, (24, 24)),
        "cplx_escape_time": ("mandelbrot", 0j, 0j, 2.0, (24, 24), 16),
        "mandelbrot_interior": (zw,),
        "potential_flow_joukowski": (5.0, 1.0, 1.0, -0.09 + 0.09j, 0j, 3.0, (24, 24)),
        "joukowski_circulation": (),
    })
    # 定理が門になる図(2026-09-23)。ここでも測るのは「宣言した型どおり返すか」
    # だけなので、深さ・点数は最小で足りる(絵の細かさは要らない)。
    phy = mathops.phyllotaxis_pattern(60)
    sfc = mathops.space_filling_curve("hilbert", 3)
    args.update({
        "circle_packing_apollonian": ((-1.0, 2.0, 2.0, 3.0), 2),
        "ford_circles": (8,),
        "phyllotaxis_pattern": (60,),
        "neighbour_index_gaps": (phy,),
        "ifs_fractal": ("sierpinski", None, 2000, 0),
        "ifs_similarity_dimension": (),
        "space_filling_curve": ("hilbert", 3),
        "curve_locality": (sfc,),
    })
    # 波動と力学系(2026-09-23)。ここでも測るのは「宣言した型どおり返すか」
    # だけなので、格子も積分時間も最小で足りる。★二重スリットは「縞が 3 本
    # 入らない」と fail-closed するので、スクリーンの幅と分離を検証済みの
    # 組み合わせ(550 nm / 200 um / 200 mm / 5 um 画素)で渡す。
    mode = mathops.wave_membrane_mode("rectangular", 2, 3, (48, 48), 1.0)
    slit = mathops.wave_two_slit(550.0, 200.0, 200.0, (16, 512), 5.0)
    flow = mathops.ode_flow_states("lorenz", None, None, 4.0, 0.01)
    orbit = np.stack([flow["x0"], flow["x1"], flow["x2"]], axis=1)
    args.update({
        "wave_membrane_mode": ("rectangular", 2, 3, (48, 48), 1.0),
        "wave_mode_frequencies": ("rectangular", 6, 1.0),
        "wave_nodal_lines": (mode,),
        "wave_two_slit": (550.0, 200.0, 200.0, (16, 512), 5.0),
        "wave_fringe_period": (slit,),
        "wave_dominant_frequency": (slit,),
        "wave_grating_orders": (1.6, 550.0, 0.0, (-1, 0, 1)),
        "ode_flow_states": ("lorenz", None, None, 4.0, 0.01),
        "ode_vector_field_grid": ("rossler", None, (-8.0, 8.0, -8.0, 8.0), (24, 24)),
        "dynsys_poincare_section": (flow,),
        # burn_in < t_end が契約(既定 20.0 なので t_end も伸ばす)。
        "dynsys_lyapunov_spectrum": ("lorenz", None, None, 30.0, 0.01, 5.0),
        "dynsys_bifurcation_map": ("logistic", 2.5, 4.0, 40),
        "dynsys_correlation_dimension": (orbit,),
    })
    import mathgeometry
    import mathnumerics
    import mathtransforms
    import mathspectral
    snap = mathspectral.ula_snapshots([10.0, 16.0], 8, 64, snr_db=20)
    # フーリエ以外の積分変換と s 領域(2026-10-03)。伝達関数の係数は降べきの signal。
    rr = np.linspace(0.0, 4.0, 64)
    gauss = np.exp(-rr ** 2)
    tt = np.linspace(0.05, 3.0, 12)
    args.update({
        "abel_transform": (gauss, float(rr[1])),
        "abel_inverse": (gauss, float(rr[1])),
        "abel_inverse_image": (np.tile(np.exp(-np.linspace(-3, 3, 41) ** 2), (6, 1)),),
        "abel_revolve": (np.tile(gauss[:12], (4, 1)),),
        "hankel_transform": (rr, gauss),
        "tf_poles_zeros": (np.array([1.0, 2.0]), np.array([1.0, 3.0, 2.0])),
        "tf_freq_response": (np.array([1.0]), np.array([1.0, 1.0]), np.logspace(-1, 1, 8)),
        "tf_impulse_response": (np.array([1.0]), np.array([1.0, 1.0]), tt),
        "tf_step_response": (np.array([1.0]), np.array([1.0, 1.0]), tt),
        "tf_bilinear": (np.array([1.0]), np.array([1.0, 1.0]), 10.0),
        "laplace_inverse_talbot": (np.array([1.0]), np.array([1.0, 1.0]), tt),
        # 数値計算の古典と特殊関数(2026-10-03)
        "erf": (np.linspace(-2, 2, 9),),
        "erfc": (np.linspace(-2, 2, 9),),
        "bessel": (np.linspace(0.5, 5, 9),),
        "gauss_quadrature": (5,),
        "gauss_cubature": (3, 2),
        "chebyshev_coeffs_nd": (np.random.default_rng(0).random((6, 5)),),
        "chebyshev_eval_nd": (mathnumerics.chebyshev_coeffs_nd(np.random.default_rng(0).random((6, 5))),
                              np.random.default_rng(1).uniform(-1, 1, (7, 2))),
        "low_discrepancy": (16, 2),
        "chebyshev_nodes": (9,),
        "interp_barycentric": (np.linspace(-1, 1, 5), np.linspace(-1, 1, 5) ** 2, np.linspace(-1, 1, 11)),
        "integrate_hamiltonian": (np.array([1.0]), np.array([0.0]), 0.1, 20),
        # スペクトル推定(2026-10-03)
        "lomb_scargle": (np.linspace(0, 10, 40), np.sin(np.linspace(0, 10, 40)), np.linspace(0.05, 1.0, 20)),
        "ula_snapshots": (np.array([10.0, 16.0]), 8, 64),
        "music_doa": (snap, 2),
        "esprit_doa": (snap, 2),
        "n_sources_mdl": (snap,),
        "hilbert_analytic": (np.cos(np.linspace(0, 20, 64)),),
        "hankel_image": (np.exp(-np.hypot(*(np.indices((33, 33)) - 16.0)) ** 2 / 40.0),),
        "dct_transform": (np.random.default_rng(0).random((8, 8)),),
        "wavelet_filters": (2,),
        "dwt_transform": (np.random.default_rng(0).random((8, 8)),),
        "dwt_inverse": (mathtransforms.dwt_transform(np.random.default_rng(0).random((8, 8))),),
        # 推定と統計の古典(2026-10-03)
        "assign_hungarian": (np.array([[4.0, 1.0, 3.0], [2.0, 0.0, 5.0], [3.0, 2.0, 2.0]]),),
        "hist_distance": (np.array([1.0, 2.0, 3.0]), np.array([2.0, 2.0, 2.0])),
        "stat_ttest_paired": (np.array([1.0, 2.0, 3.5, 4.0]), np.array([1.2, 2.1, 3.0, 4.6])),
        "stat_ttest_welch": (np.array([1.0, 2.0, 3.5, 4.0]), np.array([2.2, 3.1, 4.0, 5.6, 4.4])),
        "stat_ks_test": (np.linspace(-2, 2, 30),),
        "stat_chi2_gof": (np.array([18.0, 22.0, 30.0, 30.0]),),
        "crlb_gaussian": (np.linspace(-3, 3, 40), np.array([1.0, 0.2, 0.8]), 0.05),
        "kalman_smooth": (np.linspace(0, 1, 10)[:, None], np.eye(1), np.eye(1), 0.01 * np.eye(1), 0.1 * np.eye(1),
                          np.zeros(1), np.eye(1)),
        "mat_expm": (np.array([[0.0, -0.3], [0.3, 0.0]]),),
        "mat_logm": (np.array([[2.0, 0.1], [0.0, 1.5]]),),
        "se3_exp": (np.array([0.1, 0.2, 0.3, 0.1, -0.2, 0.3]),),
        "se3_log": (np.eye(4),),
        # 離散幾何と位相の古典(2026-10-03)
        "mesh_euler_characteristic": (mathgeometry.mesh_torus(2.0, 0.7, 12, 8),),
        "angle_defect": (mathgeometry.mesh_torus(2.0, 0.7, 12, 8),),
        "delaunay_triangulate": (np.random.default_rng(0).random((20, 2)),),
        "geodesic_heat": (mathgeometry.mesh_torus(2.0, 0.7, 12, 8),),
        "geodesic_heat_grid": (np.ones((16, 16), bool),),
        "points_in_polygon": ([(1.0, 1.0), (9.0, 9.0)], [(0, 0), (4, 0), (0, 4)]),
        "polygon_select_at": ([[(0, 0), (4, 0), (0, 4)]],),
        "polygon_select_in": ([[(0, 0), (4, 0), (0, 4)]], (0, 0, 9, 9)),
        "angle_wrap": ([10.0, 350.0],),
        "nurbs_curve": (np.array([[0.0, 0.0], [1.0, 2.0], [2.0, -1.0], [3.0, 1.0]]),),
        "nurbs_circle": (),
        "nurbs_surface": (np.random.default_rng(0).random((4, 4, 3)),),
        "nurbs_revolve": (np.array([[1.0, 0.0], [2.0, 1.0], [1.0, 2.0]]),),
        "mesh_torus": (),
    })
    kwargs = {"polygon_select_at": {"x": 1, "y": 1}}      # the point is given by name only
    from tools.chain_fuzz import TYPE_CHECKS
    missing = [n for n in opsmath.OPSMATH if n not in args]
    assert not missing, f"test args missing for: {missing}"
    for name, a in args.items():
        out_t = opsmath.OPSMATH[name]["out"]
        val = opsmath.call(name, *a, **kwargs.get(name, {}))
        check = TYPE_CHECKS.get(out_t)
        assert check is not None, f"{name}: unknown declared type {out_t!r}"
        assert check(val), (name, out_t, type(val).__name__)
    # 素の API は数学慣習の tuple を維持(unpacking 互換)
    U, s, Vt = opsmath.get("mat_svd")(A)
    assert U.shape[0] == 6 and Vt.shape[1] == 4
