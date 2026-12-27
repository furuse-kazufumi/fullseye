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
