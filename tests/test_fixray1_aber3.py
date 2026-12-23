# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
import math

import pytest

import raytrace as rt


def _mangin_ray(n_glass, y, u):
    # 展開した反射光路の近軸屈折。 / Paraxial refraction along the unfolded mirror path.
    media = (1., n_glass, -n_glass, -1.)
    for n0, n1, radius, step in zip(media, media[1:], (-100., -150., -100.), (5., -5., 0.)):
        u = (n0 * u - y * (n1 - n0) / radius) / n1
        y += step * u
    return y, u


def test_mangin_mirror_preserves_glass_dispersion_on_reflection():
    nd, vd, field = 1.5168, 64.17, 5.
    glass = (nd, vd)
    system = rt.lens_system([(-100., 5., glass, 0, 10.),
                             {"R": -150., "t": 5., "n": glass, "mirror": True},
                             (-100., None, 1.)], stop=0, field=field)
    y_d, u_d = _mangin_ray(nd, 10., 0.)
    sensor_z = -y_d / u_d
    b = ((nd - 1.) / vd) / (1. / rt.WL_F**2 - 1. / rt.WL_C**2)
    bfl, heights = [], []
    for wl in (rt.WL_F, rt.WL_C):
        ng = nd + b * (1. / wl**2 - 1. / rt.WL_D**2)
        y, u = _mangin_ray(ng, 10., 0.)
        bfl.append(y / u)
        y, u = _mangin_ray(ng, 0., math.tan(math.radians(field)))
        heights.append(y + sensor_z * u)
    sums = rt.seidel_coefficients(system)
    assert sums["total"]["C_L"] / u_d**2 == pytest.approx(bfl[0] - bfl[1], rel=0.01)
    assert sums["total"]["C_T"] / u_d == pytest.approx(heights[0] - heights[1], rel=0.01)
    for key in ("C_L", "C_T"):
        assert sums["per_surface"][1][key] == 0.
    assert sums["per_surface"][2]["C_L"] < 0.
    assert sums["per_surface"][2]["C_T"] > 0.


def test_seidel_colour_controls():
    system = rt.example_system("doublet")
    sums = rt.seidel_coefficients(system, field=5.)["total"]
    assert sums["C_L"] == pytest.approx(-0.005034752806310563, rel=1e-10, abs=0)
    assert sums["C_T"] == pytest.approx(-0.00011094346773312877, rel=1e-10, abs=0)
    u = rt.paraxial_trace(system)["marginal"]["u"][-1]
    f, c = (rt.paraxial_trace(rt.with_wavelength(system, wl))["bfl"] for wl in (rt.WL_F, rt.WL_C))
    assert sums["C_L"] / u**2 == pytest.approx(f - c, rel=4e-4, abs=0)
    mirror = rt.seidel_coefficients(rt.example_system("sphere_mirror"), field=5.)["total"]
    assert mirror["C_L"] == mirror["C_T"] == 0.
