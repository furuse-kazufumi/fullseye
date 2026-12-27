"""shallow_water_2d on receipt: answers made another way, and the places where the equations are not true."""
import math
import warnings

import numpy as np
import pytest

import shallowwater as S

G = 9.81


def _quiet(*a, **k):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return S.shallow_water_2d(*a, **k)


def _root(f, lo, hi):
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if f(lo) * f(mid) > 0 else (lo, mid)
    return 0.5 * (lo + hi)


def _stoker(x, t, hl, hr):
    """Dam break on a wet bed: a rarefaction and a shock with a level part between them."""
    cl = math.sqrt(G * hl)
    hm = _root(lambda h: 2 * (cl - math.sqrt(G * h)) - (h - hr) * math.sqrt(G / 2 * (h + hr) / (h * hr)), hr * 1.0001, hl)
    um = 2 * (cl - math.sqrt(G * hm))
    front = hm * um / (hm - hr)
    s = x / t
    return np.where(s < -cl, hl, np.where(s < um - math.sqrt(G * hm), (2 * cl - s) ** 2 / (9 * G), np.where(s < front, hm, hr)))


def test_a_dam_break_on_a_wet_bed_straight_and_at_45_degrees():
    n, dx = 200, 0.01
    y, x = (np.mgrid[0:n, 0:n] + 0.5) * dx - 1.0
    a = _quiet(np.where(x < 0, 0.1, 0.02)[:3], dx, 0.2, n_frames=2)["depth_m"][-1][1]
    e = _stoker(x[0], 0.2, 0.1, 0.02)
    assert np.abs(a - e).mean() < 0.006 * e.mean()
    d = (x + y) / math.sqrt(2)
    b = S.shallow_water_2d(np.where(d < 0, 0.1, 0.02), dx, 0.2, n_frames=2)["depth_m"][-1]
    near = (np.abs(y - x) < 0.28) & (np.abs(d) < 0.6)
    e = _stoker(d, 0.2, 0.1, 0.02)
    assert np.abs(b - e)[near].mean() < 0.01 * e[near].mean()


def test_steady_flow_over_a_hump_follows_bernoulli():
    x = (np.arange(200) + 0.5) * 0.05
    b, q = 0.05 * np.exp(-((x - 5) / 0.6) ** 2), 0.1
    head = 0.3 + q * q / (2 * G * 0.09)
    e = np.array([_root(lambda h: h + z + q * q / (2 * G * h * h) - head, (q * q / G) ** (1 / 3) * 1.001, 0.4) for z in b])
    full = np.ones((3, 1))
    r = S.shallow_water_2d(full * e, 0.05, 10.0, bed_m=full * b, velocity_m_s=np.stack([0 * full * e, full * q / e]), boundary="open", n_frames=2)
    h, u = r["depth_m"][-1][1], r["velocity_m_s"][-1, 1, 1]
    assert np.abs(h / e - 1).max() < 0.002 and np.abs(h * u / q - 1).max() < 0.005
    assert r["conserved"]["in_m3"] == pytest.approx(q * 10 * 0.15, rel=0.01)


@pytest.mark.parametrize("order", [1, 2])
def test_still_water_over_steep_steps_and_walls_stays_still(order):
    bed = np.random.default_rng(1).choice([0, 0.05, 0.15, 0.19, 0.5], (30, 30))
    h = np.maximum(0.0, 0.2 - bed)
    r = _quiet(h, 0.02, 0.5, bed_m=bed, order=order, n_frames=2)
    assert np.allclose(r["surface_m"], np.maximum(bed, 0.2), atol=1e-13)          # the bed itself where dry
    assert np.abs(r["velocity_m_s"]).max() < 1e-12 and np.abs(r["depth_m"][-1] - h).max() < 1e-13


def test_waves_short_against_the_depth_are_reported():
    x = (np.arange(100) + 0.5) * 0.01
    for depth, wave, warned in ((0.3, 0.2, True), (0.02, 0.5, False)):
        h = np.ones((3, 1)) * (depth + 0.01 * depth * np.cos(2 * np.pi * x / wave))
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            r = S.shallow_water_2d(h, 0.01, 0.2, n_frames=2)
        assert any("short against the depth" in str(m.message) for m in w) == warned
        kh = 2 * np.pi / wave * depth
        assert r["short_wave_error"] == pytest.approx(1 - math.sqrt(math.tanh(kh) / kh), abs=0.02)


def test_a_steep_bed_is_reported_only_where_water_moves_on_it():
    fall = np.ones((3, 1)) * np.arange(60)[::-1] * 0.02
    h = np.where(np.arange(60) < 10, 0.02, 0.0) * np.ones((3, 1))
    with pytest.warns(RuntimeWarning, match="steeper than 1 : 3"):
        S.shallow_water_2d(h, 0.02, 0.2, bed_m=fall, n_frames=2)
    _quiet(h, 0.02, 0.2, bed_m=0.05 * fall, n_frames=2)
    dry_wall = np.where(np.arange(60) > 40, np.arange(60) - 40, 0) * 0.02 * np.ones((3, 1))
    assert _quiet(h, 0.02, 0.1, bed_m=dry_wall, n_frames=2)["steep_share"] == 0.0


def test_an_open_border_reports_waves_that_meet_it_at_an_angle():
    y, x = (np.mgrid[0:60, 0:60] + 0.5) * 0.05 - 1.5
    d = (x + y) / math.sqrt(2)
    with pytest.warns(RuntimeWarning, match="open border at an angle"):
        S.shallow_water_2d(0.05 + 0.002 * np.exp(-(d / 0.3) ** 2), 0.05, 2.0, boundary="open", n_frames=2)
    r = _quiet(0.05 + 0.002 * np.exp(-(x / 0.3) ** 2), 0.05, 4.0, boundary="open", n_frames=2)
    assert np.abs(r["depth_m"][-1] - 0.05).max() < 0.02 * 0.002


@pytest.mark.parametrize("change, words", [
    (dict(depth_m=np.ones((4, 4)) * 1j), "complex"),
    (dict(depth_m=np.ma.masked_array(np.ones((4, 4)), np.eye(4))), "masked"),
    (dict(bed_m=np.full((4, 4), np.inf)), "bed_m must be finite"),
    (dict(cell_size_m=(0.1, 0.2)), "square"),
    (dict(n_frames=2.5), "whole number"),
    (dict(n_frames=10 ** 9), "fewer frames"),
    (dict(duration_s=1e10), "too many"),
    (dict(dry_m=0.5), "smaller"),
])
def test_wrong_input_is_refused_with_the_reason(change, words):
    good = dict(depth_m=np.full((4, 4), 0.1), cell_size_m=0.1, duration_s=0.1)
    S.shallow_water_2d(**good)
    with pytest.raises(ValueError, match=words):
        S.shallow_water_2d(**{**good, **change})
