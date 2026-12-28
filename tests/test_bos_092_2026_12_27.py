"""Background-oriented schlieren: synthesis against the closed form of a Gaussian hot spot, and the measurement back."""
import math

import numpy as np
import pytest

import bos

T0, DT, SIG, P, R, K = 293.15, 30.0, 0.01, 101325.0, 287.05, 2.26e-4


def _hot_spot(n, size=0.06):
    h = size / n
    rr, cc = np.mgrid[0:n, 0:n] * h
    r2 = (rr - size / 2) ** 2 + (cc - size / 2) ** 2
    T = T0 + DT * np.exp(-r2 / (2 * SIG ** 2))
    drho_dT = -P / (R * T ** 2)
    dTdr = -DT * np.exp(-r2 / (2 * SIG ** 2)) / SIG ** 2
    exact = np.stack([drho_dT * dTdr * (rr - size / 2), drho_dT * dTdr * (cc - size / 2)])
    return h, bos.bos_density_from_temperature(T), exact


def test_the_deflection_follows_the_closed_form_to_second_order():
    errs = []
    for n in (100, 200, 400):
        h, rho, g = _hot_spot(n)
        o = bos.bos_synth(np.zeros((n, n)), rho, h, 0.05, 0.5, h)
        errs.append(np.abs(o["deflection_rad"] - 0.05 * K * g).max())
    orders = [math.log2(errs[i] / errs[i + 1]) for i in range(2)]
    assert all(1.9 < q < 2.1 for q in orders), orders


def test_the_largest_deflection_of_the_hot_spot():
    h, rho, _ = _hot_spot(400)
    o = bos.bos_synth(np.zeros((400, 400)), rho, h, 0.05, 0.5, h)
    eps = np.hypot(*o["deflection_rad"]).max()
    assert eps == pytest.approx(7.5134e-5, rel=1e-3)
    assert o["max_shift_px"] == pytest.approx(0.5 * eps / h, rel=1e-12)


def test_no_density_change_leaves_the_image_bit_identical():
    B = np.random.default_rng(0).random((32, 40))
    o = bos.bos_synth(B, np.full(B.shape, 1.2), 1e-4, 0.05, 0.5, 1e-4)
    assert np.array_equal(o["image"], B) and not np.any(o["shift_rc_px"])


def test_the_pattern_moves_away_from_the_denser_air():
    # density rising along the columns: light bends towards it, the camera looks further that way, the pattern moves back
    n = 24
    h = 1e-3
    shift_px = 2.0
    grad = shift_px * h / (0.5 * 0.05 * K)                  # kg/m^4 that gives a 2 px look-ahead
    rho = 1.2 + grad * h * np.arange(n)[None, :] * np.ones((n, 1))
    B = np.random.default_rng(1).random((n, n))
    o = bos.bos_synth(B, rho, h, 0.05, 0.5, h)
    assert np.allclose(o["shift_rc_px"][1], -shift_px) and np.allclose(o["shift_rc_px"][0], 0.0)
    assert np.allclose(o["image"][:, :n - 3], B[:, 2:n - 1])


def test_the_poisson_solver_is_second_order():
    errs = []
    for n in (48, 96, 192):
        h = 0.096 / n
        rr, cc = np.mgrid[0:n, 0:n] * h
        f = np.exp(-((rr - 0.05) ** 2 + (cc - 0.045) ** 2) / (2 * 0.01 ** 2))
        g = np.gradient(f, h)
        u = bos._poisson_neumann(g[0], g[1], h)
        errs.append(np.abs((u - u.mean()) - (f - f.mean())).max())
    assert all(1.9 < math.log2(errs[i] / errs[i + 1]) < 2.1 for i in range(2)), errs


def _round_trip(method, window, zd=0.5, noise=0.0):
    pytest.importorskip("scipy.ndimage")
    from pivops import piv_synth_particles
    n = 256
    h, rho, _ = _hot_spot(n, size=0.08)
    B, _ = piv_synth_particles((n, n), density=0.08, diameter_px=2.5, seed=0)
    o = bos.bos_synth(B, rho, h, 0.05, zd, h)
    A = B + np.random.default_rng(1).normal(0.0, noise, B.shape)
    I = o["image"] + np.random.default_rng(2).normal(0.0, noise, B.shape)
    r = bos.bos_measure(A, I, h, 0.05, zd, h, method=method, window=window)
    edge = np.concatenate([rho[0], rho[-1], rho[1:-1, 0], rho[1:-1, -1]]).mean()
    return o, r, (rho - edge).min()


@pytest.mark.parametrize("method, window, tol", [("lk", 15, 0.02), ("hs", 15, 0.02), ("piv", 16, 0.15)])
@pytest.mark.parametrize("noise", [0.0, 0.01])
def test_the_density_dip_is_measured_back(method, window, tol, noise):
    o, r, dip = _round_trip(method, window, noise=noise)
    assert r["density_change_kg_m3"].min() == pytest.approx(dip, rel=tol)


def test_the_optical_flow_measures_the_synthesised_shift():
    o, r, _ = _round_trip("lk", 15, zd=2.0)
    e = (r["shift_rc_px"] - o["shift_rc_px"])[:, 32:-32, 32:-32]
    assert np.sqrt(np.mean(e * e)) < 0.02 and o["max_shift_px"] > 0.4


def test_bad_inputs_are_refused():
    B = np.zeros((20, 20))
    with pytest.raises(ValueError, match="same shape"):
        bos.bos_synth(B, np.zeros((20, 21)), 1e-4, 0.05, 0.5, 1e-4)
    with pytest.raises(ValueError, match="depth_m"):
        bos.bos_synth(B, B, 1e-4, 0.0, 0.5, 1e-4)
    with pytest.raises(ValueError, match="finite"):
        bos.bos_synth(B, np.full((20, 20), np.nan), 1e-4, 0.05, 0.5, 1e-4)
    with pytest.raises(ValueError, match="method"):
        bos.bos_measure(B, B, 1e-4, 0.05, 0.5, 1e-4, method="fft")
    with pytest.raises(ValueError, match="> 0"):
        bos.bos_density_from_temperature(np.array([300.0, -1.0]))
