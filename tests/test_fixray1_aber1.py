# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
import math

import pytest

import lensfile
import raytrace as rt


def _exact_distortion(field, n, t, r):
    # スネルの法則と球面の交点を直接解く。 / Solve the spherical intersection and Snell's law directly.
    f = -r / (n - 1.)
    angle = math.radians(field)
    dy = math.sin(angle) / n
    dz = math.sqrt(1. - dy**2)
    zc = t + r
    b = -dz * zc
    distance = -b + math.sqrt(b**2 - (zc**2 - r**2))
    y, z = distance * dy, distance * dz
    ny, nz = y / abs(r), (z - zc) / abs(r)
    cos_i = dy * ny + dz * nz
    bend = math.sqrt(1. - n**2 * (1. - cos_i**2)) - n * cos_i
    height = y + (t + f - z) * (n * dy + bend * ny) / (n * dz + bend * nz)
    return height - f * math.tan(angle)


@pytest.mark.parametrize("field", [2., 10., 20.])
def test_flat_stop_surface_contributes_seidel_distortion(field):
    n, t, r, ap = 1.5168, 4., -51.68, 5.
    system = rt.lens_system([(math.inf, t, n, 0, ap), (r, None, 1.)], stop=0, field=field)
    sums = rt.seidel_coefficients(system)
    slope = math.tan(math.radians(field))
    expected_flat = slope**3 * ap * (1. - 1. / n**2)
    assert sums["per_surface"][0]["S_V"] == pytest.approx(expected_flat, rel=1e-12)
    total = sums["total"]["S_V"]
    assert sums["wavefront_mm"]["W311"] == total / 2.
    marginal_slope = ap * (n - 1.) / r
    assert total / (2. * marginal_slope) == pytest.approx(_exact_distortion(field, n, t, r), rel=0.004)


def test_seidel_distortion_is_continuous_at_centre_of_curvature():
    def curved_term(obj):
        system = rt.lens_system([(math.inf, 10., 1., 0, 2.), (-50., 30., 1.5), (-40., None, 1.)],
                                stop=0, object_mm=obj, field=5.)
        return rt.seidel_coefficients(system)["per_surface"][1]["S_V"]

    assert curved_term(40.) == pytest.approx(-0.00180555555555556, rel=1e-10)
    for obj in (39.9999, 40.0001):
        assert curved_term(obj) == pytest.approx(curved_term(40.), rel=1e-5)


@pytest.mark.parametrize("name,expected", [
    ("singlet", (0.053079230987755285, 0.0050295382439610025, 0.011736906520088419,
                 0.00788488331268166, 0.00015599892821717073)),
    ("doublet", (0.02024378148842669, -0.0030749965294047284, 0.01142019036337236,
                 0.008843923821202342, 0.0006578670386244911)),
    ("triplet", (0.007144079566430317, -0.0002985752492628757, -0.0005222281483439003,
                 0.0014922997557817548, -2.4712455864449464e-05)),
])
def test_seidel_sums_for_curved_refracting_surfaces(name, expected):
    system = lensfile.lens_file_read()["system"] if name == "triplet" else rt.example_system(name)
    totals = rt.seidel_coefficients(system, field=5.)["total"]
    assert tuple(totals[key] for key in ("S_I", "S_II", "S_III", "S_IV", "S_V")) == pytest.approx(expected, rel=1e-10, abs=0)
