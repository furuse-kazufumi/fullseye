"""Liquid in a vessel: Torricelli draining against its closed forms, sloshing periods against linear theory."""
import math

import numpy as np
import pytest

import liquidvessel as L

G = 9.80665


def test_a_prism_drains_exactly_as_the_closed_form():
    A, a, cd, H = 0.01, 1e-4, 0.61, 0.3
    T = A / (cd * a) * math.sqrt(2 * H / G)
    t = np.array([0.0, 5.0, 20.0, T, T + 1.0])
    r = L.tank_drain(t, H, a, A, cd)
    expect = np.maximum(math.sqrt(H) - cd * a / A * math.sqrt(G / 2) * t, 0.0) ** 2
    assert r["drain_time_s"] == pytest.approx(T, rel=1e-13)
    assert np.allclose(r["height_m"], expect, rtol=1e-12, atol=1e-15)
    assert np.allclose(r["outflow_m3_s"], cd * a * np.sqrt(2 * G * expect), rtol=1e-12, atol=1e-18)
    assert np.allclose(r["volume_out_m3"], A * (H - expect), rtol=1e-12)
    assert r["height_m"][-1] == 0.0 and r["outflow_m3_s"][-1] == 0.0


def test_a_cone_drains_to_fourth_order():
    a, cd, H, r0, tan_a = 1e-4, 0.61, 0.3, 0.05, 0.3
    c = cd * a * math.sqrt(2 * G)
    F = lambda s: 2 * math.pi * (r0 * r0 * s + 2 * r0 * tan_a * s ** 3 / 3 + tan_a ** 2 * s ** 5 / 5)
    t_of = lambda h: (F(math.sqrt(H)) - F(math.sqrt(h))) / c
    hs = np.array([0.25, 0.15, 0.05, 0.01, 0.001])
    ts = np.array([t_of(h) for h in hs])
    errs = []
    for n in (16, 32, 64, 128):
        r = L.tank_drain(ts, H, a, lambda h: np.pi * (r0 + tan_a * h) ** 2, cd, n_steps=n)
        errs.append(max(np.abs(r["height_m"] - hs).max(), abs(r["drain_time_s"] / t_of(0.0) - 1)))
    orders = [math.log2(errs[i] / errs[i + 1]) for i in range(3)]
    assert all(3.8 < q < 4.3 for q in orders), orders


def test_a_table_of_the_cross_section_is_read_linearly():
    hh = np.linspace(0.0, 0.4, 401)
    r = L.tank_drain([10.0], 0.3, 1e-4, (hh, np.full(hh.size, 0.01)), 0.61)
    p = L.tank_drain([10.0], 0.3, 1e-4, 0.01, 0.61)
    assert r["height_m"][0] == pytest.approx(p["height_m"][0], rel=1e-9)


def test_the_drain_refuses_bad_inputs():
    with pytest.raises(ValueError, match="smaller than the cross-section"):
        L.tank_drain([1.0], 0.3, 0.02, 0.01)
    with pytest.raises(ValueError, match="covers"):
        L.tank_drain([1.0], 0.3, 1e-4, (np.array([0.0, 0.2]), np.array([0.01, 0.01])))
    with pytest.raises(ValueError, match=">= 0"):
        L.tank_drain([-1.0], 0.3, 1e-4, 0.01)
    with pytest.raises(ValueError, match="<= 1"):
        L.tank_drain([1.0], 0.3, 1e-4, 0.01, discharge_coefficient=1.5)


def test_rectangular_tank_periods_follow_the_dispersion_relation():
    r = L.slosh_modes(0.1, length_m=0.5, n_modes=3)
    k = np.arange(1, 4) * math.pi / 0.5
    assert np.allclose(r["period_s"], 2 * math.pi / np.sqrt(G * k * np.tanh(k * 0.1)), rtol=1e-14)
    deep = L.slosh_modes(10.0, length_m=0.5, n_modes=1)
    assert deep["period_s"][0] == pytest.approx(2 * math.pi / math.sqrt(G * math.pi / 0.5), rel=1e-12)
    shallow = L.slosh_modes(1e-4, length_m=0.5, n_modes=1)
    assert shallow["period_s"][0] == pytest.approx(shallow["shallow_water_period_s"][0], rel=1e-6)


def test_cylinder_modes_use_the_zeros_of_the_bessel_derivative():
    known = {1: [1.841183781, 5.331442774, 8.536316366], 0: [3.831705970, 7.015586670], 2: [3.054236928]}
    for m, z in known.items():
        r = L.slosh_modes(0.2, radius_m=0.15, n_modes=len(z), m=m)
        assert np.allclose(r["wavenumber_rad_m"] * 0.15, z, atol=1e-8)


def _sine(T, zeta, amp, noise, seed, n=600, dt=0.01):
    t = np.arange(n) * dt
    w = 2 * np.pi / T / math.sqrt(1 - zeta ** 2)
    rng = np.random.default_rng(seed)
    return 0.1 + amp * np.exp(-zeta * w * t) * np.cos(2 * np.pi / T * t + 0.4) + rng.normal(0, noise, n), dt


def test_the_period_is_read_back_within_its_reported_uncertainty():
    hits = 0
    for seed in range(40):
        y, dt = _sine(0.9, 0.02, 0.003, 2e-4, seed)
        f = L.slosh_period_fit(y, dt, depth_m=0.1)
        hits += abs(f["period_s"] - 0.9) < 2 * f["period_std_s"]
        assert f["damping_ratio"] == pytest.approx(0.02, abs=0.004) and f["linear"]
    assert hits >= 34                                  # about 95 % expected


def test_several_places_share_one_period_and_large_waves_are_flagged():
    y1, dt = _sine(1.2, 0.0, 0.02, 1e-4, 1)
    y2, _ = _sine(1.2, 0.0, 0.01, 1e-4, 2)
    f = L.slosh_period_fit(np.column_stack([y1, y2]), dt, depth_m=0.1)
    assert f["period_s"] == pytest.approx(1.2, rel=1e-3) and len(f["amplitude"]) == 2
    assert f["amplitude_to_depth"] == pytest.approx(0.2, rel=0.02) and not f["linear"]


def test_the_period_fit_refuses_what_it_cannot_measure():
    with pytest.raises(ValueError, match="less than one period"):
        L.slosh_period_fit(np.sin(np.linspace(0, 3, 100)), 0.01)
    with pytest.raises(ValueError, match="does not change"):
        L.slosh_period_fit(np.ones(50), 0.01)
    with pytest.raises(ValueError, match="N >= 16"):
        L.slosh_period_fit(np.ones(10), 0.01)


def test_at_a_fixed_tilt_the_weir_drains_as_the_closed_form_to_fourth_order():
    Lb, B, W, h0, th = 0.3, 0.1, 0.1, 0.09, 10.0
    s, c = math.sin(math.radians(th)), math.cos(math.radians(th))
    H0 = L._eta_of_area(h0 * Lb, s, c, Lb) - W * c
    cw = 0.62 * 2 / 3 * math.sqrt(2 * G) * B
    S = B * Lb / c
    t = np.linspace(0.0, 5.0, 11)
    exact = (H0 ** -0.5 + cw * t / (2 * S)) ** -2
    errs = []
    for n in (50, 100, 200):
        r = L.pour_from_tilt(t, Lb, B, W, h0, 0.0, start_deg=th, max_step_s=5.0 / n)
        errs.append(np.abs(r["head_m"] - exact).max())
    assert errs[-1] < 1e-10
    assert all(3.8 < math.log2(errs[i] / errs[i + 1]) < 4.3 for i in range(2)), errs
    assert r["poured_m3"][-1] == pytest.approx(S * (H0 - exact[-1]), rel=1e-9)


def test_a_slow_tilt_pours_at_the_rate_the_brim_volume_shrinks():
    Lb, B, W, h0 = 0.3, 0.1, 0.1, 0.06

    def brim(deg):
        th = math.radians(deg)
        return float(L._held_area(W * math.cos(th), math.sin(th), math.cos(th), Lb))
    gaps = []
    for om in (1.0, 0.25):
        r = L.pour_from_tilt(np.array([40.0 / om]), Lb, B, W, h0, om)
        supply = -(brim(40.0001) - brim(39.9999)) / 0.0002 * om * B
        gaps.append(abs(r["outflow_m3_s"][0] / supply - 1.0))
    assert gaps[1] < 0.05 and gaps[1] < gaps[0] / 2


def test_pouring_starts_when_the_brim_holds_no_more_than_the_liquid():
    Lb, B, W, h0, om = 0.3, 0.1, 0.1, 0.06, 2.0
    lo, hi = 0.0, 80.0
    for _ in range(60):                                  # the tilt at which the brim area equals h0 * L
        mid = 0.5 * (lo + hi)
        th = math.radians(mid)
        if float(L._held_area(W * math.cos(th), math.sin(th), math.cos(th), Lb)) > h0 * Lb:
            lo = mid
        else:
            hi = mid
    t = np.linspace(0.0, 30.0, 301)
    r = L.pour_from_tilt(t, Lb, B, W, h0, om, max_step_s=0.01)
    assert r["first_pour_s"] == pytest.approx(lo / om, abs=0.02)
    before = t < lo / om - 0.05
    assert np.all(r["outflow_m3_s"][before] == 0.0) and np.all(r["poured_m3"][before] == 0.0)


def test_the_pour_refuses_bad_inputs():
    with pytest.raises(ValueError, match="above the lip"):
        L.pour_from_tilt([1.0], 0.3, 0.1, 0.1, 0.2, 1.0)
    with pytest.raises(ValueError, match="89"):
        L.pour_from_tilt([1.0], 0.3, 0.1, 0.1, 0.05, 1.0, max_deg=95.0)
    with pytest.raises(ValueError, match="sorted"):
        L.pour_from_tilt([2.0, 1.0], 0.3, 0.1, 0.1, 0.05, 1.0)
