"""dropshape, liquidvessel, bos: truths from outside (a printed table of 1883, another formulation) and answers that must not be silent."""
import math
import warnings

import numpy as np
import pytest

import bos
import dropshape as D
import liquidvessel as L


@pytest.mark.parametrize("beta, phi, x_b, z_b, tol", [(6.0, 35.0, 0.480532, 0.137644, 2e-6), (24.0, 90.0, 0.48692, None, 1e-5),
                                                     (24.0, 139.36, 0.44558, 0.37108, 1e-5), (24.1, 139.58, 0.44481, 0.37066, 2e-5)])
def test_the_outline_agrees_with_bashforth_and_adams(beta, phi, x_b, z_b, tol):
    """Numbers printed in Bashforth and Adams (1883), worked examples; beta is the Bond number, lengths in the apex radius."""
    end = D._outline(1.0, 1.0 / math.sqrt(beta), math.radians(phi), 1e-3)[-1]
    assert end[1] == pytest.approx(x_b, abs=tol) and (z_b is None or end[2] == pytest.approx(z_b, abs=tol))


@pytest.mark.parametrize("vol, theta", [(5.0, 90.0), (200.0, 30.0), (5000.0, 5.0), (5000.0, 30.0), (5000.0, 90.0)])
def test_the_volume_agrees_with_the_balance_of_forces_up_to_a_wide_puddle(vol, theta):
    """Weight = pressure on the base less the pull of the surface, a formula the integration does not use."""
    r = D.drop_profile(vol, theta)
    x, h, b, lc = r["base_radius_mm"], r["height_mm"], r["apex_radius_mm"], r["capillary_length_mm"]
    v = math.pi * lc * lc * x * (x * (2.0 / b + h / lc ** 2) - 2.0 * math.sin(math.radians(theta)))
    assert v == pytest.approx(vol, rel=1e-6)


def _points(shape, theta_deg):
    """Outline above the baseline (row 0) of a circle or an ellipse that meets it at theta."""
    th = math.radians(theta_deg)
    s = math.atan2(math.sin(th) * shape, math.cos(th))                 # parameter at which the tangent has the angle theta
    t = np.linspace(-s, s, 400)
    a = 100.0
    x, y = a * np.sin(t), (a / shape) * (np.cos(t) - math.cos(s))
    return np.column_stack([-y, 200.0 + x])


def test_a_shape_that_is_no_drop_is_said_and_the_tangents_still_measure_it():
    P = _points(0.8, 130.0)                                            # taller than wide: no sessile drop does that
    with pytest.warns(UserWarning, match="axisymmetric drop"):
        f = D.drop_shape_fit(P, 0.0, 0.01)
    assert abs(f["contact_angle_deg"] - 130.0) > 5.0 and f["bond_number"] < 0
    c = D.drop_contact_angles(P, 0.0)
    assert c["left_deg"] == pytest.approx(130.0, abs=2.0) and c["right_deg"] == pytest.approx(130.0, abs=2.0)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert D.drop_shape_fit(_points(1.0, 130.0), 0.0, 0.01)["contact_angle_deg"] == pytest.approx(130.0, abs=0.05)


def test_an_open_outline_is_refused_not_read_as_corners():
    """A dark stage: the outline comes from the left border, over the drop, to the right border."""
    drop = _points(1.0, 60.0)
    drop = drop[np.argsort(drop[:, 1])]
    left = np.column_stack([np.zeros(100), np.linspace(0.0, drop[0, 1] - 1.0, 100)])
    right = np.column_stack([np.zeros(100), np.linspace(drop[-1, 1] + 1.0, 400.0, 100)])
    with pytest.raises(ValueError, match="open"):
        D.drop_baseline_detect(np.vstack([left, drop, right]))


def test_a_needle_beside_the_middle_does_not_move_the_split_of_the_sides():
    P = _points(1.0, 80.0)
    c0 = D.drop_contact_angles(P, 0.0, fit_height_px=20.0)
    needle = np.column_stack([np.linspace(-300.0, -60.0, 50), np.full(50, 130.0)])
    c = D.drop_contact_angles(np.vstack([P, needle]), 0.0, fit_height_px=20.0)
    assert c["left_deg"] == pytest.approx(c0["left_deg"], abs=1e-9) and c["right_deg"] == pytest.approx(c0["right_deg"], abs=1e-9)


@pytest.mark.parametrize("m, n", [(0, 100), (1, 100), (10, 3), (20, 40)])
def test_high_sloshing_modes_are_the_zeros_of_the_bessel_derivative(m, n):
    special = pytest.importorskip("scipy.special")
    k = L.slosh_modes(0.2, radius_m=1.0, n_modes=n, m=m)["wavenumber_rad_m"]
    assert np.allclose(k, special.jnp_zeros(m, n), rtol=0, atol=1e-10)


def test_a_background_without_a_pattern_is_said():
    pytest.importorskip("scipy.ndimage")
    from pivops import piv_synth_particles
    A = piv_synth_particles((64, 64), density=0.08, diameter_px=2.5, seed=0)[0]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        bos.bos_measure(A, A, 1e-3, 0.05, 0.5, 1e-3)
    A[:32, :32] = 0.5
    with pytest.warns(UserWarning, match="no pattern"):
        bos.bos_measure(A, A, 1e-3, 0.05, 0.5, 1e-3)


def _warm_spot(pattern):
    r, c = np.mgrid[0:128, 0:128] - 64.0
    rho = bos.bos_density_from_temperature(293.15 + 30.0 * np.exp(-(r ** 2 + c ** 2) / (2 * 18.0 ** 2)))
    s = bos.bos_synth(pattern, rho, 6e-4, 0.05, 2.0, 6e-4)
    return s["image"], rho.min() - rho[0].mean()


@pytest.mark.parametrize("scale", [1.0, 255.0])
def test_horn_schunck_does_not_depend_on_the_grey_range(scale):
    """It read 0.95 of the dip on pictures of 0..1 and 12 times the dip on the same pictures of 0..100."""
    pytest.importorskip("scipy.ndimage")
    from pivops import piv_synth_particles
    A = piv_synth_particles((128, 128), density=0.08, diameter_px=2.5, seed=0)[0] * scale
    I, dip = _warm_spot(A)
    m = bos.bos_measure(A, I, 6e-4, 0.05, 2.0, 6e-4, method="hs")
    assert m["density_change_kg_m3"].min() == pytest.approx(dip, rel=0.1)


def test_a_pattern_that_is_too_fine_is_said():
    pytest.importorskip("scipy.ndimage")
    w = np.random.default_rng(0).random((128, 128))
    A = sum(np.roll(w, (i, j), (0, 1)) for i in range(3) for j in range(3)) / 9.0
    I, dip = _warm_spot(A)
    with pytest.warns(UserWarning, match="read back"):
        m = bos.bos_measure(A, I, 6e-4, 0.05, 2.0, 6e-4)
    assert abs(m["density_change_kg_m3"].min() / dip) < 0.8 and m["shift_response"] < 0.88


def test_an_outline_is_given_up_after_a_bounded_number_of_steps():
    """Points of something else drove the fit to a tiny apex radius, and one trial then took hours."""
    assert len(D._outline_to_depth(1e-3, -1.0, 500.0)) <= 4001
    assert len(D._outline_to_depth(100.0, 0.0, 250.0)) < 1300                       # a full sphere needs fewer


def test_a_drop_too_small_for_a_surface_tension_says_why_and_goes_through_json():
    import json
    r = D.drop_profile(0.02, 60.0)
    x, up = r["x_mm"] / 0.002, r["z_mm"] / 0.002
    p = np.vstack([np.column_stack([400.0 - up, 300.0 + s * x]) for s in (1, -1)])[::20]
    p = p + np.random.default_rng(0).normal(0, 0.3, p.shape)
    f = D.drop_shape_fit(p[p[:, 0] < 399.5], 400.0, 0.002)
    assert f["surface_tension_mn_m"] is None and f["capillary_length_mm"] is None and "larger drop" in f["surface_tension_why"]
    assert f["surface_tension_interval_mn_m"][1] is None and abs(f["contact_angle_deg"] - 60.0) < 1.0
    json.dumps(f, allow_nan=False)


def test_empty_input_is_refused_with_the_reason():
    import bos
    import liquidvessel
    with pytest.raises(ValueError, match="empty"):
        bos.bos_density_from_temperature([])
    with pytest.raises(ValueError, match="empty"):
        liquidvessel.tank_drain([], 0.3, 1e-4, 0.01)
