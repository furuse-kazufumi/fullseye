# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 13. Truth: the closed form for the irradiance under a uniform Lambertian disc, on and off its axis."""
import math
import numpy as np
import pytest
import illumdesign as ID


def disc(x, r, h, L=1.0):
    q = x * x + h * h
    return 0.5 * math.pi * L * (1.0 - (q - r * r) / math.sqrt((q + r * r) ** 2 - 4.0 * r * r * x * x))


@pytest.mark.parametrize("alpha", [2.0, 10.0, 30.0, 60.0])
def test_on_and_off_axis(alpha):
    l = ID.solid_angle_light(alpha, radiance=2.0, n=4096)
    m = ID.irradiance_map(l, size_mm=(0.01, 90.0), shape=(1, 9))[0]
    want = [disc(x, 100 * math.tan(math.radians(alpha)), 100.0, 2.0) for x in np.linspace(-40, 40, 9)]
    assert np.allclose(m, want, rtol=0.003)
    assert m[4] == pytest.approx(2.0 * l["solid_angle"]["projected_solid_angle_sr"], rel=1e-3)


def test_tilted_cone():
    l = ID.solid_angle_light(25.0, tilt_deg=40.0, azimuth_deg=70.0, n=4096)
    e = ID.irradiance_map(l, size_mm=(0.01, 0.01), shape=(1, 1))[0, 0]
    assert e == pytest.approx(math.pi * math.sin(math.radians(25)) ** 2 * math.cos(math.radians(40)), rel=1e-3)


@pytest.mark.parametrize("alpha, tilt, azimuth", [(30.0, 0.0, 0.0), (30.0, 40.0, 0.0), (10.0, 75.0, 130.0), (45.0, 45.0, -60.0)])
def test_the_key_for_the_part_is_what_the_part_receives(alpha, tilt, azimuth):
    l = ID.solid_angle_light(alpha, tilt_deg=tilt, azimuth_deg=azimuth, radiance=2.0, n=4096)
    e = ID.irradiance_map(l, size_mm=(0.01, 0.01), shape=(1, 1))[0, 0]
    s = l["solid_angle"]
    assert e == pytest.approx(2.0 * s["part_projected_solid_angle_sr"], rel=2e-3)
    assert s["projected_solid_angle_sr"] == pytest.approx(math.pi * math.sin(math.radians(alpha)) ** 2)          # the surface that faces the light: unchanged
    if tilt == 0.0:
        assert s["part_projected_solid_angle_sr"] == s["projected_solid_angle_sr"]

