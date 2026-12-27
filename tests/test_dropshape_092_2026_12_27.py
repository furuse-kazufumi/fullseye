"""dropshape: the outline of a sessile drop (Young-Laplace with gravity) and the fit of an outline from an image.

Truths: a small drop is a spherical cap (the error falls with the Bond number); the outline converges at 4th order in the
step; a fit of points made from the outline itself returns the contact angle and the surface tension, and with noise on
the points the errors stay within the uncertainties the fit reports. A small drop does not determine the surface tension,
and the fit says so instead of returning a number.
"""
import math

import numpy as np
import pytest

import dropshape as D


def test_a_small_drop_is_a_spherical_cap():
    errs = []
    for vol in (0.01, 0.001):
        r = D.drop_profile(vol, 60.0)
        cap = r["apex_radius_mm"] * (1.0 - math.cos(math.radians(60.0)))
        errs.append((abs(r["height_mm"] / cap - 1.0), r["bond_number"]))
    assert len(errs) == 2
    for err, bo in errs:
        assert err < 0.3 * bo                       # the cap is the limit as the Bond number goes to 0
    assert errs[1][0] < errs[0][0] / 4.0


def test_the_volume_and_the_contact_angle_are_held():
    r = D.drop_profile(5.0, 120.0)
    assert r["volume_ul"] == pytest.approx(5.0, rel=1e-10)
    assert r["phi_deg"][-1] == pytest.approx(120.0, abs=1e-9)
    assert r["z_mm"][-1] == pytest.approx(0.0, abs=1e-12) and r["x_mm"][-1] == pytest.approx(r["base_radius_mm"])


def test_the_outline_converges_at_fourth_order():
    ref = D.drop_profile(5.0, 120.0, n_steps=16000)["height_mm"]
    e = [abs(D.drop_profile(5.0, 120.0, n_steps=n)["height_mm"] - ref) for n in (100, 200, 400)]
    orders = [math.log2(e[i] / e[i + 1]) for i in range(2)]
    assert min(orders) > 3.5


def _outline_points(vol, theta, pix, sigma, seed):
    r = D.drop_profile(vol, theta)
    x, z, ph = r["x_mm"] / pix, r["z_mm"] / pix, np.radians(r["phi_deg"])
    s = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(z)))])
    t = np.arange(0.5, s[-1], 1.0)
    xx, zz, pp = np.interp(t, s, x), np.interp(t, s, z), np.interp(t, s, ph)
    rng = np.random.default_rng(seed)
    base_row, axis_col = 400.3, 300.2
    sides = []
    for side in (1.0, -1.0):
        e = rng.normal(0.0, sigma, len(t))           # along the outward normal
        sides.append(np.column_stack([base_row - zz + e * np.cos(pp), axis_col + side * (xx + e * np.sin(pp))]))
    return np.vstack(sides), base_row, r


def test_the_fit_of_an_exact_outline_returns_the_angle_and_the_surface_tension():
    P, base, r = _outline_points(5.0, 90.0, 0.01, 0.0, 0)
    f = D.drop_shape_fit(P, base, 0.01)
    assert f["contact_angle_deg"] == pytest.approx(90.0, abs=1e-3)
    assert f["surface_tension_determined"] and f["surface_tension_mn_m"] == pytest.approx(72.8, rel=1e-3)
    assert f["apex_radius_mm"] == pytest.approx(r["apex_radius_mm"], rel=1e-4)


@pytest.mark.parametrize("sigma", [0.1, 0.3])
def test_with_noise_on_the_outline_the_errors_stay_within_the_reported_uncertainty(sigma):
    P, base, _ = _outline_points(5.0, 90.0, 0.01, sigma, 1)
    f = D.drop_shape_fit(P, base, 0.01)
    assert abs(f["contact_angle_deg"] - 90.0) < 4.0 * f["contact_angle_std_deg"] + 1e-6
    lo, hi = f["surface_tension_interval_mn_m"]
    assert lo <= 72.8 <= hi


def test_a_small_drop_does_not_determine_the_surface_tension():
    P, base, r = _outline_points(0.05, 90.0, 0.002, 0.1, 0)
    assert r["bond_number"] < 0.02
    f = D.drop_shape_fit(P, base, 0.002)
    assert f["surface_tension_determined"] is False and f["surface_tension_mn_m"] is None
    assert abs(f["contact_angle_deg"] - 90.0) < 0.2           # the angle is still measured


@pytest.mark.parametrize("kw", [{"volume_ul": 0.0}, {"contact_angle_deg": 180.0}, {"surface_tension_mn_m": -1.0},
                                {"volume_ul": float("nan")}])
def test_bad_inputs_are_refused(kw):
    args = dict(volume_ul=5.0, contact_angle_deg=90.0)
    args.update(kw)
    with pytest.raises(ValueError, match="drop_profile"):
        D.drop_profile(**args)


def test_the_fit_refuses_too_few_points_and_a_baseline_above_the_apex():
    with pytest.raises(ValueError, match="N >= 8"):
        D.drop_shape_fit(np.zeros((3, 2)), 10.0, 0.01)
    P, base, _ = _outline_points(5.0, 90.0, 0.01, 0.0, 0)
    with pytest.raises(ValueError, match="fewer than 8|below the apex"):
        D.drop_shape_fit(P, float(P[:, 0].min()) - 5.0, 0.01)


def _side(vol, theta, pix):
    """One half of the outline in the frame of the surface: (height, outward distance) in px, from the contact point up."""
    r = D.drop_profile(vol, theta)
    x, z = r["x_mm"][::-1] / pix, r["z_mm"][::-1] / pix
    s = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(z)))])
    t = np.arange(0.0, s[-1], 1.0)
    return np.interp(t, s, z), np.interp(t, s, x), r


def _place(h, along, origin, tilt_deg):
    """(height, along) in the frame of a surface through ``origin`` tilted by ``tilt_deg`` (counterclockwise) -> (row, col)."""
    a = math.radians(tilt_deg)
    u = np.array([-math.sin(a), math.cos(a)])           # along the surface, (drow, dcol)
    up = np.array([-u[1], u[0]])
    return origin + along[:, None] * u + h[:, None] * up


def test_left_and_right_angles_of_an_uneven_drop_on_a_tilted_stage():
    hl, xl, _ = _side(5.0, 70.0, 0.01)
    hr, xr, _ = _side(5.0, 100.0, 0.01)
    origin = np.array([400.0, 300.0])
    for tilt in (0.0, 7.0):
        left = _place(hl, -xl, origin, tilt)
        right = _place(hr, xr, origin, tilt)
        P = np.vstack([left, right])
        a = math.radians(tilt)
        base = (tuple(origin + (-200) * np.array([-math.sin(a), math.cos(a)])), tuple(origin + 200 * np.array([-math.sin(a), math.cos(a)])))
        r = D.drop_contact_angles(P, base)
        assert r["left_deg"] == pytest.approx(70.0, abs=0.3) and r["right_deg"] == pytest.approx(100.0, abs=0.3)
        assert r["baseline_angle_deg"] == pytest.approx(tilt, abs=1e-9)
        assert r["difference_deg"] == pytest.approx(30.0, abs=0.5)


def _with_reflection(vol, theta, pix, tilt, origin=(400.0, 300.0)):
    h, x, r = _side(vol, theta, pix)
    o = np.array(origin)
    right_up = _place(h, x, o, tilt)
    left_down = _place(h[::-1], -x[::-1], o, tilt)
    left_refl = _place(-h, -x, o, tilt)
    right_refl = _place(-h[::-1], x[::-1], o, tilt)
    return np.vstack([right_up, left_down, left_refl, right_refl]), r, o


@pytest.mark.parametrize("theta, tilt", [(60.0, 0.0), (110.0, 0.0), (80.0, -5.0)])
def test_the_baseline_is_found_at_the_corners_between_the_drop_and_its_reflection(theta, tilt):
    C, r, o = _with_reflection(5.0, theta, 0.01, tilt)
    b = D.drop_baseline_detect(C)
    a = math.radians(tilt)
    u = np.array([-math.sin(a), math.cos(a)])
    base = r["base_radius_mm"] / 0.01
    assert len(b["baseline_rc_px"]) == 2
    for got, sgn in zip(b["baseline_rc_px"], (-1.0, 1.0)):
        assert np.hypot(*(np.array(got) - (o + sgn * base * u))) < 0.5
    assert b["baseline_angle_deg"] == pytest.approx(tilt, abs=0.3)
    f = D.drop_shape_fit(C, b["baseline_rc_px"], 0.01)
    assert f["contact_angle_deg"] == pytest.approx(theta, abs=0.5)


def test_without_a_reflection_no_baseline_is_guessed():
    t = np.linspace(0, 2 * np.pi, 200, endpoint=False)
    with pytest.raises(ValueError, match="no corner"):
        D.drop_baseline_detect(np.column_stack([100 + 50 * np.sin(t), 100 + 50 * np.cos(t)]))


def test_the_fit_on_a_tilted_stage_matches_the_level_one():
    h, x, _ = _side(5.0, 90.0, 0.01)
    o = np.array([400.0, 300.0])
    P = np.vstack([_place(h, x, o, 6.0), _place(h, -x, o, 6.0)])
    a = math.radians(6.0)
    u = np.array([-math.sin(a), math.cos(a)])
    f = D.drop_shape_fit(P, (tuple(o - 100 * u), tuple(o + 100 * u)), 0.01)
    assert f["contact_angle_deg"] == pytest.approx(90.0, abs=0.01)
    assert f["surface_tension_mn_m"] == pytest.approx(72.8, rel=2e-3)


@pytest.mark.parametrize("theta", [30.0, 60.0, 110.0, 140.0])
def test_both_tangent_methods_on_an_exact_outline(theta):
    h, x, _ = _side(5.0, theta, 0.01)
    o = np.array([400.0, 300.0])
    P = np.vstack([_place(h, x, o, 0.0), _place(h, -x, o, 0.0)])
    c = D.drop_contact_angles(P, 400.0)
    assert c["left_deg"] == pytest.approx(theta, abs=0.5) and c["right_deg"] == pytest.approx(theta, abs=0.5)
    p = D.drop_contact_angles(P, 400.0, method="polynomial")
    assert p["left_deg"] == pytest.approx(theta, abs=3.0) and p["right_deg"] == pytest.approx(theta, abs=3.0)


@pytest.mark.parametrize("theta", [30.0, 110.0])
def test_tangent_angles_with_contour_noise_stay_within_a_few_degrees(theta):
    C, r, o = _with_reflection(5.0, theta, 0.01, 0.0)
    for sig, tol in ((0.1, 2.0), (0.3, 6.0)):
        for seed in range(3):
            Cn = C + np.random.default_rng(seed).normal(0.0, sig, C.shape)
            b = D.drop_baseline_detect(Cn)
            c = D.drop_contact_angles(Cn[: len(Cn) // 2], b["baseline_rc_px"])
            assert abs(c["left_deg"] - theta) < tol and abs(c["right_deg"] - theta) < tol


def test_the_tangent_method_refuses_bad_inputs():
    h, x, _ = _side(5.0, 90.0, 0.01)
    o = np.array([400.0, 300.0])
    P = np.vstack([_place(h, x, o, 0.0), _place(h, -x, o, 0.0)])
    with pytest.raises(ValueError, match="method"):
        D.drop_contact_angles(P, 400.0, method="spline")
    with pytest.raises(ValueError, match="order"):
        D.drop_contact_angles(P, 400.0, method="polynomial", order=4)
    with pytest.raises(ValueError, match="the same"):
        D.drop_contact_angles(P, ((400.0, 10.0), (400.0, 10.0)))
    with pytest.raises(ValueError, match="points"):
        D.drop_contact_angles(P, 400.0, fit_height_px=0.5)
    with pytest.raises(ValueError, match="finite"):
        D.drop_contact_angles(np.full((10, 2), np.nan), 400.0)
