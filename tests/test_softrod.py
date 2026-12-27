# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""softrod: cables, hoses and rods against closed formulas."""
import numpy as np
import pytest

pytest.importorskip("scipy")
from scipy.optimize import brentq                    # noqa: E402
from scipy.special import ellipe, ellipeinc, ellipk, ellipkinc  # noqa: E402

import softrod as R                                  # noqa: E402

L, B = 100.0, 1e4


def cab(b=B, d=0.2, m=0.0, **k):
    return R.cable_properties(source="test", diameter_mm=d, bend_nmm2=b, mass_g_per_m=m, **k)


GRIP = dict(at_mm=0, point_mm=(0, 0, 0), direction=(1, 0, 0))


def test_energy_derivatives():
    rng = np.random.default_rng(0)
    n = 5
    rod = R._Rod(cab(50.0, 3.0, twist_nmm2=30.0), rng.uniform(0.8, 1.2, n - 1), rng.normal(size=(n, 3)))
    x, q = np.c_[0.2 * rng.normal(size=(n, 2)), np.arange(n)], R._qexp(0.5 * rng.normal(size=(n, 3)))
    W, g, ab = rod.energy(x, q, 1.0)

    def f(d):
        return rod.energy(*rod.moved(x, q, d), 1.0, False)
    assert W == pytest.approx(f(np.zeros(6 * n)), rel=1e-12)
    fd = np.array([f(1e-6 * v) - f(-1e-6 * v) for v in np.eye(6 * n)]) / 2e-6
    assert np.abs(fd - g).max() < 1e-7 * np.abs(g).max()
    v = rng.normal(size=6 * n)
    vHv = (ab[11] * v * v).sum() + 2 * sum((ab[11 - d, d:] * v[d:] * v[:-d]).sum() for d in range(1, 12))
    assert (f(1e-4 * v) - 2 * W + f(-1e-4 * v)) / 1e-8 == pytest.approx(vHv, rel=1e-4)


def test_large_deflection_of_a_cantilever():
    al = 10.0
    k = brentq(lambda k: ellipk(k * k) - ellipkinc(np.arcsin(1 / (k * np.sqrt(2))), k * k) - np.sqrt(al), np.sqrt(0.5) * (1 + 1e-12), 1 - 1e-12, xtol=1e-15)
    down = L * (1 - 2 / np.sqrt(al) * (ellipe(k * k) - ellipeinc(np.arcsin(1 / (k * np.sqrt(2))), k * k)))
    along = L * np.sqrt(2 * (2 * k * k - 1) / al)
    r = R.cable_shape(cab(), L, [GRIP], gravity=None, forces=[dict(at_mm=L, force_n=(0, 0, -al * B / L ** 2))], elements=40)
    assert np.hypot(r["points_mm"][-1, 0] - along, r["points_mm"][-1, 2] + down) < 3e-3
    assert r["min_bend_radius_mm"] == pytest.approx(B / (al * B / L ** 2 * along), rel=1e-3)
    assert r["min_bend_radius_at_mm"] == 0 and r["force_imbalance_n"] < 1e-6
    assert 1e-4 < r["shape_error_mm"] < 1e-2


def test_string_hangs_as_a_catenary():
    a = brentq(lambda a: 2 * a * np.sinh(400 / a) - 1000, 100, 5000)
    r = R.cable_shape(cab(1.0, 1.0, 10.0, axial_n=1e4), 1000, [dict(at_mm=0, point_mm=(0, 0, 0)), dict(at_mm=1000, point_mm=(800, 0, 0))])
    x = r["points_mm"]
    assert np.abs(x[:, 2] - a * (np.cosh((x[:, 0] - 400) / a) - np.cosh(400 / a))).max() < 0.05
    assert r["sag_mm"] == pytest.approx(a * (np.cosh(400 / a) - 1), abs=0.02) and r["slack_mm"] == pytest.approx(200)
    assert np.abs(r["hold_force_n"][:, 2] - 10e-6 * 9.80665 * 1000 / 2).max() < 1e-6           # each end carries half the weight


def test_pushed_rod_buckles_to_the_elastica():
    k = np.sin(np.radians(45))
    D = L * (2 * ellipe(k * k) / ellipk(k * k) - 1)
    r = R.cable_shape(cab(), L, [dict(at_mm=0, point_mm=(0, 0, 0)), dict(at_mm=L, point_mm=(D, 0, 0))], gravity=None)
    assert np.hypot(*r["points_mm"][:, 1:].T).max() == pytest.approx(L * k / ellipk(k * k), rel=1e-4)
    assert abs(r["hold_force_n"][0, 0]) == pytest.approx(4 * B * ellipk(k * k) ** 2 / L ** 2, rel=2e-4)


def test_two_point_bend_radius():
    D = 20.0
    S = D * ellipk(0.5) / (2 * ellipe(0.5) - ellipk(0.5))
    r = R.cable_shape(cab(min_bend_radius_mm=9.0), S, [dict(at_mm=0, point_mm=(0, 0, 0)), dict(at_mm=S, point_mm=(0, 0, D))], gravity=None)
    assert r["min_bend_radius_mm"] == pytest.approx(D / 2.3962804694711844, rel=1e-3)
    assert r["radius_kept"] is False


def test_twist_of_a_grip_and_free_spin():
    end = dict(at_mm=L, point_mm=(L, 0, 0), direction=(1, 0, 0))
    r = R.cable_shape(cab(), L, [GRIP, dict(end, twist_deg=90)], gravity=None, elements=20)
    assert r["twist_deg"] == pytest.approx(90) and abs(r["hold_moment_nmm"][1, 0]) == pytest.approx(B * np.pi / 2 / L, rel=1e-6)
    assert np.abs(r["points_mm"][:, 1:]).max() < 1e-9
    assert R.cable_shape(cab(), L, [GRIP, end], gravity=None, elements=20)["twist_deg"] == pytest.approx(0, abs=1e-9)
    many = R.cable_shape(cab(), L, [GRIP, dict(at_mm=L, point_mm=(95, 0, 0), direction=(1, 0, 0), twist_deg=700)], gravity=None, elements=40)
    assert np.ptp(many["points_mm"][:, 1]) > 1 and np.ptp(many["points_mm"][:, 2]) > 1           # leaves the plane


def test_drum_curve_without_load():
    r = R.cable_shape(cab(), L, [GRIP], gravity=None, natural_radius_mm=40.0)
    assert r["min_bend_radius_mm"] == pytest.approx(40, rel=1e-6) and r["max_bend_moment_nmm"] < 1e-3 * B / 40
    assert np.linalg.norm(r["points_mm"][-1] - r["points_mm"][0]) == pytest.approx(2 * 40 * np.sin(L / 80), rel=1e-3)


@pytest.mark.parametrize("change, word", [
    (dict(holds=[]), "nothing holds"), (dict(holds=[dict(at_mm=0)]), "holds nothing"), (dict(holds=[dict(at_mm=200, point_mm=(0, 0, 0))]), "beyond"),
    (dict(holds=[GRIP, dict(at_mm=L, point_mm=(150, 0, 0))]), "mm long"), (dict(gravity=(0, 0, 0)), "gravity"), (dict(cable={}), "cable_properties"),
    (dict(length_mm=0), "length_mm"), (dict(elements=2), "elements"), (dict(forces=[dict(at_mm=0)]), "forces")])
def test_refusals(change, word):
    kw = dict(dict(cable=cab(), length_mm=L, holds=[GRIP]), **change)
    with pytest.raises(ValueError, match=word):
        R.cable_shape(kw.pop("cable"), kw.pop("length_mm"), kw.pop("holds"), **kw)


def test_properties_need_a_source_and_one_stiffness():
    hose = R.cable_properties(source="t", diameter_mm=10, inner_diameter_mm=6, young_mpa=5, mass_g_per_m=60)
    assert hose["bend_nmm2"] == pytest.approx(5 * np.pi / 64 * (10 ** 4 - 6 ** 4))
    for bad in (dict(source=""), dict(young_mpa=None), dict(bend_nmm2=3.0), dict(inner_diameter_mm=10), dict(young_mpa=5e6)):
        with pytest.raises(ValueError):
            R.cable_properties(**dict(dict(source="t", diameter_mm=10, young_mpa=5, mass_g_per_m=60), **bad))


# --- contact -----------------------------------------------------------------
W = 10e-6 * 9806.65e-3                                # 10 g/m in N/mm


def wire(b=5e3):
    return cab(b, 2.0, 10.0)


def test_overhang_from_a_desk_lifts_off_behind_the_edge():
    over = 60.0                                       # small deflections: lift-off over sqrt(2) times the overhang
    r = R.cable_shape(wire(), 300, [dict(at_mm=0, point_mm=(over - 300, 0, 1), direction=(1, 0, 0))], elements=60, other_starts=0,
                      surfaces=[dict(shape="desk", point_mm=(0, 0, 0), up=(0, 0, 1), out=(1, 0, 0))])
    c = r["contacts"][0]
    assert np.diff(c["places_mm"]).max() == pytest.approx(np.sqrt(2) * over, abs=3)
    assert 1 - r["points_mm"][-1, 2] == pytest.approx((2 ** 1.5 / 24 + 1 / 8) * W * over ** 4 / 5e3, rel=3e-3)
    assert c["place_force_n"][c["places_mm"] > 235].sum() == pytest.approx(W * over * (1 + 0.75 * np.sqrt(2)), rel=1e-3)
    assert c["overlap_mm"] < 1e-4 and r["force_imbalance_n"] < 1e-3 * W * 300


def test_wire_over_a_drum_leaves_it_where_the_elastica_says():
    rho, q = 20.5, 0.3                                # B k^2 / 2 = P (1 - sin a) with k = 1/rho
    P = 1e3 / (2 * q * rho ** 2)
    r = R.cable_shape(cab(1e3, 1.0), 300, [dict(at_mm=150, point_mm=(0, 0, rho), direction=(1, 0, 0))], gravity=None, elements=160, other_starts=0,
                      forces=[dict(at_mm=0, force_n=(0, 0, -P)), dict(at_mm=300, force_n=(0, 0, -P))],
                      surfaces=[dict(shape="drum", point_mm=(0, 0, 0), axis=(0, 1, 0), radius_mm=20)])
    c = r["contacts"][0]
    assert np.degrees((c["to_mm"] - c["from_mm"]) / 2 / rho) == pytest.approx(np.degrees(np.arcsin(1 - q)), abs=2.7)
    assert r["min_bend_radius_mm"] == pytest.approx(rho, rel=2e-3)


def test_surfaces_are_checked():
    with pytest.raises(ValueError, match="presses the cable"):
        R.cable_shape(wire(), 100, [GRIP], surfaces=[dict(shape="plane", point_mm=(0, 0, 0), normal=(0, 0, 1))])
    for bad in (dict(shape="box"), dict(shape="plane", point_mm=(0, 0, 0)), dict(shape="desk", point_mm=(0, 0, -9), up=(0, 0, 1), out=(1, 0, 1))):
        with pytest.raises(ValueError, match="surfaces"):
            R.cable_shape(wire(), 100, [GRIP], surfaces=[bad])


# --- other shapes ------------------------------------------------------------
def test_other_shapes_are_told():
    pins = [dict(at_mm=0, point_mm=(0, 0, 0)), dict(at_mm=300, point_mm=(280, 0, 0))]
    o = R.cable_shape(wire(), 300, pins, gravity=None, elements=20)["other_shapes"]         # a column buckles to any side
    assert o["found"] >= 3 and o["this_is_lowest"] and set(o["extra_energy_nmm"]) == {0.0} and "ほかの形もありうる" in o["note"]
    o = R.cable_shape(wire(), 300, [GRIP], elements=20)["other_shapes"]
    assert (o["found"], o["tried"]) == (0, 6) and "証明ではない" in o["note"]
    assert "調べていない" in R.cable_shape(wire(), 300, [GRIP], elements=20, other_starts=0)["other_shapes"]["note"]


def test_slack_cable_on_a_floor_falls_to_either_side():
    r = R.cable_shape(wire(), 600, [dict(at_mm=0, point_mm=(0, 0, 1), direction=(1, 0, 0)), dict(at_mm=600, point_mm=(500, 0, 101))], elements=40,
                      surfaces=[dict(shape="plane", point_mm=(0, 0, 0), normal=(0, 0, 1))])
    y = [p[len(p) // 2, 1] for p in r["other_shapes"]["points_mm"]]
    assert any(np.sign(v) == -np.sign(r["points_mm"][len(r["points_mm"]) // 2, 1]) and abs(v) > 50 for v in y)


def test_a_turn_held_by_the_grips_is_not_undone():
    r = R.cable_shape(cab(5e3, 2.0), 300, [GRIP, dict(at_mm=300, point_mm=(280, 0, 0), direction=(1, 0, 0), twist_deg=360)], gravity=None, elements=20)
    assert r["other_shapes"]["this_is_lowest"]        # the untwisted shape is lower but cannot be reached


# --- measured by others ------------------------------------------------------
def test_measured_steel_strip():
    """T. Belendez et al. (2003), values as in table 1 of arXiv 2609.39443: stiffness from one load, the other six follow."""
    load, seen = [0, 0.098, 0.196, 0.294, 0.392, 0.490, 0.588], np.array([89, 149, 195, 227, 251, 268, 281.0])

    def tip(E, f):
        c = R.cable_properties(source="Belendez", diameter_mm=0.4, bend_nmm2=E * 25 * 0.4 ** 3 / 12, mass_g_per_m=0.758 / 9.80665e-3, axial_n=E * 10)
        return -R.cable_shape(c, 400, [GRIP], forces=[dict(at_mm=400, force_n=(0, 0, -f))], elements=20, other_starts=0)["points_mm"][-1, 2]
    E = brentq(lambda E: tip(E, 0.294) - 227, 1.5e5, 2.5e5, rtol=1e-3)
    assert 1.9e5 < E < 2.0e5
    assert np.abs(np.array([tip(E, f) for f in load]) / seen - 1).max() < 0.017


# --- the way back ------------------------------------------------------------
def seen(r, noise=0.1, seed=0):
    p = r["points_mm"][:, [0, 2]]
    return p + noise * np.random.default_rng(seed).normal(size=p.shape)


def test_stiffness_and_tension_back_from_the_line():
    free = seen(R.cable_shape(wire(500.0), 200, [GRIP], other_starts=0))
    m = R.cable_stiffness_from_shape(free, mass_g_per_m=10, free_end=True, end_error_mm=0, checked_plain=True)
    assert abs(m["bend_nmm2"] - 500) < 4 * m["bend_error"] < 60
    k = R.cable_stiffness_from_shape(free, bend_nmm2=500, free_end=True, checked_plain=True)
    assert k["mass_g_per_m"] == pytest.approx(10, rel=0.03)
    r = R.cable_shape(wire(500.0), 600, [GRIP, dict(at_mm=600, point_mm=(500, 0, 0), direction=(1, 0, 0))], other_starts=0)
    m = R.cable_stiffness_from_shape(seen(r), mass_g_per_m=10, checked_plain=True)
    assert abs(m["bend_nmm2"] - 500) < 4 * m["bend_error"] < 100
    assert abs(m["tension_n"] + r["hold_force_n"][0][0]) < 4 * m["tension_error"]
    tilt = np.array([[0.6, 0.8, 0], [0, 0, 1.0]])     # the same line in space
    m3 = R.cable_stiffness_from_shape(seen(r) @ tilt, mass_g_per_m=10, checked_plain=True)
    assert m3["bend_nmm2"] == pytest.approx(m["bend_nmm2"], rel=1e-4) and m3["out_of_plane_mm"] < 1e-9


def test_same_shape_when_everything_is_scaled():
    """B, H, V and w times any number: the shape alone gives ratios only."""
    a = R.cable_shape(cab(500.0, 2.0, 10.0), 200, [GRIP], other_starts=0)
    b = R.cable_shape(cab(1500.0, 2.0, 30.0), 200, [GRIP], other_starts=0)
    assert np.abs(a["points_mm"] - b["points_mm"]).max() < 1e-6
    m = R.cable_stiffness_from_shape(seen(a), free_end=True, checked_plain=True)
    assert m["bend_nmm2"] is None and m["mass_g_per_m"] is None and "ratios" in " ".join(m["why"])
    assert m["bend_over_weight_mm3"] == pytest.approx(500 / W, rel=0.05)


def test_what_the_shape_does_not_tell_is_not_given():
    rng = np.random.default_rng(1)
    s = np.linspace(-200, 300, 101)
    chain = np.c_[150 * np.arcsinh(s / 150), np.hypot(150, s)] + 0.1 * rng.normal(size=(101, 2))
    m = R.cable_stiffness_from_shape(chain, mass_g_per_m=10, checked_plain=True)
    assert m["bend_nmm2"] is None and m["bend_at_most_nmm2"] < 5 and m["tension_n"] == pytest.approx(150 * W, rel=0.01)
    t = np.linspace(0, 1.5, 60)
    arc = 100 * np.c_[np.sin(t), 1 - np.cos(t)] + 0.05 * rng.normal(size=(60, 2))
    m = R.cable_stiffness_from_shape(arc, gravity=None, bend_nmm2=500)
    assert m["tension_n"] is None and m["bend_nmm2"] is None
    with pytest.raises(ValueError, match="straight"):
        R.cable_stiffness_from_shape(np.c_[s, 0.1 * rng.normal(size=101)], mass_g_per_m=10)


def test_buckled_piece_without_weight_gives_the_push():
    r = R.cable_shape(cab(1e4), L, [dict(at_mm=0, point_mm=(0, 0, 0)), dict(at_mm=L, point_mm=(80, 0, 0))], gravity=None, other_starts=0)
    p = r["points_mm"]
    x = np.c_[p[:, 0], np.hypot(p[:, 1], p[:, 2])]
    assert R.cable_stiffness_from_shape(x, gravity=None, bend_nmm2=1e4)["tension_n"] == pytest.approx(-np.linalg.norm(r["hold_force_n"][0]), rel=5e-3)


@pytest.mark.parametrize("extra", [dict(), dict(forces=[dict(at_mm=150, force_n=(0, 0, -0.005))]), dict(forces=[dict(at_mm=300, force_n=(0, 0, -0.005))]),
                                   dict(natural_radius_mm=3000.0, natural_axis=(0, 1, 0))])
def test_hidden_weight_or_natural_curve_stays_inside_the_range(extra):
    r = R.cable_shape(wire(), 300, [GRIP], other_starts=0, **extra)
    for noise in (0.02, 0.2):
        m = R.cable_stiffness_from_shape(seen(r, noise), mass_g_per_m=10, free_end=True)
        got = m["bend_range_nmm2"]
        assert m["bend_nmm2"] is None and any("desk" in t for t in m["why"])                         # no value before the user has checked, and what to do
        assert got is None or any("a third of the cable's own weight" in t for t in m["why"])        # the condition comes with every range
        assert got is None or (got[0] <= 5000 and (got[1] is None or got[1] >= 5000)), (noise, got)


# --- review 1 (2026-12-27) ---------------------------------------------------
def test_lost_turns_are_refused():
    far = lambda gap, deg: [GRIP, dict(at_mm=400, point_mm=(gap, 0, 0), direction=(1, 0, 0), twist_deg=deg)]  # noqa: E731
    c = R.cable_properties(source="t", diameter_mm=3, bend_nmm2=3000, mass_g_per_m=25)
    for gap, deg in ((200, 720), (300, 1080), (300, 1440)):
        with pytest.raises(ValueError, match="full turns"):
            R.cable_shape(c, 400, far(gap, deg), gravity=None, elements=40, other_starts=0)
    assert R.cable_shape(c, 400, far(200, 540), gravity=None, elements=40, other_starts=0)["energy_nmm"] == pytest.approx(291.7, rel=5e-3)


def test_grips_without_twist_are_not_refused():
    """The turn count must not mistake a wide curve for a lost turn."""
    c = R.cable_properties(source="t", diameter_mm=3, bend_nmm2=3000, mass_g_per_m=25)
    rng = np.random.default_rng(3)
    u = lambda: (lambda v: v / np.linalg.norm(v))(rng.normal(size=3))  # noqa: E731
    for _ in range(12):                                  # directions at random, no twist asked for: none is refused
        n = rng.uniform(150, 900)
        a, b, p = u(), u(), u() * n * rng.uniform(0.05, 0.97)
        R.cable_shape(c, n, [dict(at_mm=0, point_mm=(0, 0, 0), direction=a), dict(at_mm=n, point_mm=p, direction=b, twist_deg=0)], elements=40, other_starts=0)


def test_review_1_small_things():
    c = R.cable_properties(source="t", diameter_mm=3, bend_nmm2=3000, mass_g_per_m=25)
    for bad in (dict(bend_nmm2=0.05, mass_g_per_m=80), dict(bend_nmm2=5e4, mass_g_per_m=0.08)):
        with pytest.raises(ValueError, match="was it given in"):
            R.cable_properties(source="t", diameter_mm=8, **bad)
    end = dict(at_mm=400, point_mm=(300, 0, 80), direction=(0, 0, 1))
    a, b = (R.cable_shape(c, 400, h, elements=20, other_starts=0) for h in ([GRIP, end], [end, GRIP]))
    assert np.array_equal(a["hold_force_n"], b["hold_force_n"][::-1]) and b["hold_at_mm"].tolist() == [400, 0]
    assert a["other_shapes"]["this_is_lowest"] is None and a["touches_itself"] is False and "friction on surfaces" in a["not_modelled"]
    r = R.cable_shape(c, 400, [GRIP, dict(at_mm=400, point_mm=(200, 0, 0), direction=(1, 0, 0))], elements=40)
    m = r["points_mm"][::2] * [1, -1, 1]
    assert min(np.linalg.norm(p - m, axis=1).max() for p in r["other_shapes"]["points_mm"]) < 1     # the mirror image
    r = R.cable_shape(c, 400, [dict(GRIP, at_mm=100)], other_starts=0)                               # a grip in the middle
    assert r["min_bend_radius_mm"] == pytest.approx(279.7, rel=5e-3)
    with pytest.raises(ValueError, match="finite"):
        R.cable_shape(c, 400, [GRIP, dict(end, twist_deg=float("nan"))])
    with pytest.raises(ValueError, match="natural_axis"):
        R.cable_shape(c, 400, [GRIP], natural_radius_mm=100, natural_axis=(0, 0, 0))


@pytest.mark.parametrize("at, times", [(180, 1.0), (300, 1.0), (180, 4.0)])
@pytest.mark.parametrize("checked", [False, True])
def test_a_heavy_hidden_weight_is_named_and_gives_no_range(at, times, checked):
    c = cab(3e3, 3.0, 25.0)
    r = R.cable_shape(c, 300, [GRIP], forces=[dict(at_mm=at, force_n=(0, 0, -times * 7.5e-6 * 9806.65))], other_starts=0)
    m = R.cable_stiffness_from_shape(seen(r, 0.05), mass_g_per_m=25, free_end=True, checked_plain=checked)
    assert m["bend_nmm2"] is None and m["bend_range_nmm2"] is None and "hidden weight" in m["why"][0] and "Take off" in m["why"][0]


def test_errors_that_go_together_widen_the_range():
    r = R.cable_shape(cab(3e3, 3.0, 25.0), 300, [GRIP], other_starts=0)
    p = r["points_mm"][:, [0, 2]]
    n = len(p)
    K = np.exp(-0.5 * ((np.arange(n)[:, None] - np.arange(n)) / 4.0) ** 2)
    for seed in range(4):
        e = K / np.sqrt((K ** 2).sum(axis=1, keepdims=True)) @ np.random.default_rng(seed).normal(0, 0.2, p.shape)
        m = R.cable_stiffness_from_shape(p + e, mass_g_per_m=25, free_end=True, checked_plain=True, noise_mm=0.2)
        assert m["bend_range_nmm2"][0] <= 3000 <= m["bend_range_nmm2"][1]


def test_the_same_direction_one_turn_further_is_offered():
    c = R.cable_properties(source="t", diameter_mm=3, bend_nmm2=3000, mass_g_per_m=25)
    with pytest.raises(ValueError, match="twist_deg=360 "):
        R.cable_shape(c, 400, [GRIP, dict(at_mm=400, point_mm=(200, 0, 0), direction=(1, 0, 0), twist_deg=720)], elements=40, other_starts=0)


def test_a_line_that_leaves_its_plane_is_refused():
    t = np.linspace(0, 6, 80)
    with pytest.raises(ValueError, match="vertical plane"):
        R.cable_stiffness_from_shape(np.c_[50 * np.cos(t), 50 * np.sin(t), 10 * t], mass_g_per_m=10)


def test_straight_cable_has_no_bend_radius_and_steps_do_not_change_the_answer():
    r = R.cable_shape(cab(min_bend_radius_mm=9.0), L, [GRIP], gravity=None, elements=8, other_starts=0)
    assert r["min_bend_radius_mm"] is None and r["radius_kept"] is True and not r["curvature_per_mm"].any()
    ends = [GRIP, dict(at_mm=L, point_mm=(70, 0, 20), direction=(1, 0, 0))]
    a, b = (R.cable_shape(cab(), L, ends, gravity=None, elements=20, other_starts=0, steps=k)["points_mm"] for k in (10, 25))
    assert np.abs(a - b).max() < 1e-5


def test_a_stricter_limit_withholds_and_never_changes_a_value():
    p = seen(R.cable_shape(wire(500.0), 200, [GRIP], other_starts=0))
    a, b = (R.cable_stiffness_from_shape(p, mass_g_per_m=10, free_end=True, checked_plain=True, max_error=e)["bend_nmm2"] for e in (0.5, 0.1))
    assert a == b
    assert R.cable_stiffness_from_shape(p, mass_g_per_m=10, free_end=True, max_error=1e-4)["bend_nmm2"] is None


def test_two_holds_at_one_place_answer_only_for_what_they_hold():
    """Weight at the tip of a held wire: force to the hold of the place, moment to the hold of the direction (was given to both)."""
    import numpy as np
    import softrod
    wire = softrod.cable_properties(source="example", diameter_mm=0.26, young_mpa=190000.0, poisson=0.29, mass_g_per_m=0.42)
    place, way = {"at_mm": 0.0, "point_mm": (0, 0, 0)}, {"at_mm": 0.0, "direction": (1, 0, 0)}
    load = [{"at_mm": 80.0, "force_n": (0, 0, -0.003)}]
    one = softrod.cable_shape(wire, 80.0, [{**place, **way}], forces=load, gravity=None, elements=20, other_starts=0)
    two = softrod.cable_shape(wire, 80.0, [place, way], forces=load, gravity=None, elements=20, other_starts=0)
    np.testing.assert_allclose(two["hold_force_n"], [[0, 0, 0.003], [0, 0, 0]], atol=1e-9)
    np.testing.assert_allclose(two["hold_moment_nmm"], [[0, 0, 0], one["hold_moment_nmm"][0]], atol=1e-6)
    twice = softrod.cable_shape(wire, 80.0, [place, way, way], forces=load, gravity=None, elements=20, other_starts=0)
    np.testing.assert_allclose(twice["hold_moment_nmm"].sum(axis=0), one["hold_moment_nmm"][0], atol=1e-6)
