"""Elastic contact of rough surfaces: area, pressure, gap and leak path (R109 J)."""
import math

import numpy as np
import pytest

from roughcontact import love_kernel, rough_contact


def sphere(n, px, R):
    x = (np.arange(n) - (n - 1) / 2) * px
    X, Y = np.meshgrid(x, x)
    return -(X ** 2 + Y ** 2) / (2 * R)


def rough(n, px, rms=1e-3, corr=0.02, seed=0):
    rng = np.random.default_rng(seed)
    k = np.fft.fftfreq(n, px)
    KX, KY = np.meshgrid(k, k)
    g = np.exp(-0.5 * (KX ** 2 + KY ** 2) * (2 * math.pi * corr) ** 2 / 4)
    h = np.real(np.fft.ifft2(np.fft.fft2(rng.normal(size=(n, n))) * g))
    return h / h.std() * rms


def test_love_kernel_centre_and_far_field():
    K = love_kernel(64, 64, 1.0, 1.0)
    assert K[0, 0] == pytest.approx(4 * math.asinh(1.0) / math.pi, rel=1e-12, abs=0)
    assert K[30, 0] == pytest.approx(1 / (math.pi * 30), rel=1e-3, abs=0)


@pytest.mark.parametrize("force", [0.001, 0.01])
def test_hertz_with_force_fixed(force):
    R, n, px = 100.0, 256, 0.025
    r = rough_contact(sphere(n, px, R), px, E1_MPa=1.0, nu1=0.0, force_N=force)
    a = (3 * force * R / 4) ** (1 / 3)
    assert r["max_pressure_MPa"] == pytest.approx(3 * force / (2 * math.pi * a * a), rel=2e-3, abs=0)
    assert r["approach_mm"] == pytest.approx(a * a / R, rel=2e-3, abs=0)
    assert r["area_mm2"] == pytest.approx(math.pi * a * a, rel=0.02, abs=0)
    assert r["fixed"] == "force" and "padded" in r["edges"]


def test_hertz_with_approach_fixed_and_two_materials():
    R, n, px = 100.0, 256, 0.025
    d = 0.008
    # E* from two bodies: 1 / E* = (1 - 0.3^2) / 2 + (1 - 0.25^2) / 3
    Es = 1.0 / ((1 - 0.09) / 2.0 + (1 - 0.0625) / 3.0)
    r = rough_contact(sphere(n, px, R), px, E1_MPa=2.0, nu1=0.3, E2_MPa=3.0, nu2=0.25, approach_mm=d)
    assert r["E_star_MPa"] == pytest.approx(Es, rel=1e-12, abs=0)
    assert r["force_N"] == pytest.approx(4 / 3 * Es * math.sqrt(R) * d ** 1.5, rel=2e-3, abs=0)
    assert r["fixed"] == "approach"


def test_westergaard_periodic_wave():
    lam, D, n = 1.0, 0.01, 256
    px = lam / n
    z = np.tile(D * np.cos(2 * np.pi * np.arange(n) * px / lam), (8, 1))
    pstar = math.pi * D / lam
    for ratio in (0.1, 0.5, 0.9):
        r = rough_contact(z, px, E1_MPa=1.0, nu1=0.0, force_N=ratio * pstar * z.size * px * px, periodic=True)
        assert r["area_fraction"] == pytest.approx(2 * math.asin(math.sqrt(ratio)) / math.pi, abs=1.5 / n)


def test_area_grows_linearly_at_small_force():
    n, px = 128, 0.004
    h = rough(n, px)
    fr = [rough_contact(h, px, E1_MPa=1e5, nu1=0.0, force_N=pm * (n * px) ** 2, periodic=True)["area_fraction"]
          for pm in (3.0, 10.0, 30.0)]
    assert fr[1] / fr[0] == pytest.approx(10 / 3, rel=0.15)
    assert fr[2] / fr[1] == pytest.approx(3.0, rel=0.15)


def test_same_answer_swapped_shifted_flipped_and_scaled():
    n, px = 64, 0.004
    a, b = rough(n, px, seed=1), rough(n, px, seed=2)
    F = 20.0 * (n * px) ** 2
    kw = dict(E1_MPa=1e5, nu1=0.0, force_N=F, periodic=True)
    r1 = rough_contact(a, px, height2_mm=b, **kw)
    r2 = rough_contact(b + 5.0, px, height2_mm=a - 1e3, **kw)
    assert np.allclose(r1["pressure_MPa"], r2["pressure_MPa"], rtol=1e-6, atol=1e-9 * r1["max_pressure_MPa"])
    r3 = rough_contact(a[::-1, :].T, px, height2_mm=b[::-1, :].T, **kw)
    assert np.allclose(r3["pressure_MPa"], r1["pressure_MPa"][::-1, :].T, rtol=1e-6,
                       atol=1e-9 * r1["max_pressure_MPa"])
    k = 7.0                                      # all lengths k times: same pressures, k^2 the area
    r4 = rough_contact(k * a, k * px, height2_mm=k * b, E1_MPa=1e5, nu1=0.0, force_N=F * k * k, periodic=True)
    assert np.allclose(r4["pressure_MPa"], r1["pressure_MPa"], rtol=1e-6, atol=1e-9 * r1["max_pressure_MPa"])
    assert r4["area_mm2"] == pytest.approx(k * k * r1["area_mm2"], rel=1e-12, abs=0)


def test_flat_on_flat_presses_evenly():
    r = rough_contact(np.zeros((16, 16)), 0.01, E1_MPa=1e5, nu1=0.3, force_N=0.256, periodic=True)
    assert r["area_fraction"] == 1.0
    assert np.allclose(r["pressure_MPa"], 0.256 / (16 * 16 * 1e-4), rtol=1e-12, atol=0)
    assert not r["leak"]["connected"]


def test_leak_path_blocked_by_a_ridge_across_and_open_along():
    n, px = 64, 0.01
    x = np.arange(n) * px
    ridge = np.tile(0.002 * np.exp(-((x - x.mean()) / 0.05) ** 2), (n, 1))     # a ridge running top to bottom
    kw = dict(E1_MPa=1e4, nu1=0.0, force_N=2.0, periodic=True)
    across = rough_contact(ridge, px, leak_from="left", **kw)
    along = rough_contact(ridge, px, leak_from="top", **kw)
    assert 0 < across["area_fraction"] < 0.5
    assert not across["leak"]["connected"] and across["leak"]["throat_mm"] == 0.0
    assert along["leak"]["connected"] and along["leak"]["throat_mm"] > 0


def test_plastic_share_is_marked():
    R, n, px = 100.0, 128, 0.05
    r = rough_contact(sphere(n, px, R), px, E1_MPa=1.0, nu1=0.0, force_N=0.01, hardness_MPa=0.005)
    assert 0 < r["plastic_share"] < 1
    notes = r["notes"]
    assert notes
    assert any("hardness" in t for t in notes)


def test_refusals():
    z = np.zeros((16, 16))
    with pytest.raises(ValueError, match="exactly one"):
        rough_contact(z, 0.01, E1_MPa=1.0, nu1=0.0)
    with pytest.raises(ValueError, match="periodic"):
        rough_contact(z, 0.01, E1_MPa=1.0, nu1=0.0, approach_mm=0.001, periodic=True)
    with pytest.raises(ValueError, match="finite"):
        rough_contact(np.where(np.eye(16) > 0, np.nan, 0.0), 0.01, E1_MPa=1.0, nu1=0.0, force_N=1.0)
    with pytest.raises(ValueError, match="same shape"):
        rough_contact(z, 0.01, height2_mm=np.zeros((8, 8)), E1_MPa=1.0, nu1=0.0, force_N=1.0)
    with pytest.raises(ValueError, match="nu2"):
        rough_contact(z, 0.01, E1_MPa=1.0, nu1=0.0, E2_MPa=1.0, force_N=1.0)
