"""回帰: スカラー差分の精度 / Regression: scalar coordinate precision."""

from fractions import Fraction

import numpy as np
import pytest

import geometry2d as geom


@pytest.mark.parametrize("dtype,base,dr,dc", [(np.uint8, 120, 5, 12), (np.uint16, 45_000, 8, 15)])
def test_distances_and_angles_use_signed_differences(dtype, base, dr, dc):
    a = (dtype(base + dr), dtype(base + dc))
    b = (dtype(base), dtype(base))
    c = (dtype(base + dr), dtype(base))
    d = np.hypot(dr, dc)
    result = (geom.distance_pp(*a, *b), geom.distance_pl(*c, *a, *b),
              geom.angle_ll(*a, *b, *c, *b), geom.angle_lx(*a, *b))
    print(dtype, result)
    assert result == pytest.approx([d, dr * dc / d, np.arctan2(dc, dr), np.arctan2(-dr, -dc)], rel=2.3e-10)
    expected_foot = np.array([base, base]) + (dr**2 / d**2) * np.array([dr, dc])
    np.testing.assert_allclose(geom.projection_pl(*c, *a, *b), expected_foot, rtol=2.3e-10)
    np.testing.assert_allclose(geom.intersection_lines(*a, *b, *c, *b), b, rtol=2.3e-10)
    assert geom.distance_sl(*c, dtype(base+dr), dtype(base-1), *a, *b) == pytest.approx(dr*dc/d)
    assert geom.distance_lc(*a, *b, [c]) == pytest.approx(dr*dc/d)
    radius = np.sqrt(dr**2 + dc**2 / 4)
    hits = geom.intersection_circles(dtype(base), dtype(base + dc), radius, *b, radius)
    np.testing.assert_allclose(sorted(map(tuple, hits)),
                               [(base-dr, base+dc/2), (base+dr, base+dc/2)], rtol=2.3e-10)
    assert geom.area_intersection_rectangle2(*a, 0, dc, dr, *b, 0, dc, dr) == pytest.approx(dr * dc)


def test_scalar_differences_keep_uint64_spacing_and_float32_angle_precision():
    hi = 2**63
    assert geom.distance_pp(np.uint64(hi + 13), np.uint64(hi),
                            np.uint64(hi), np.uint64(hi + 84)) == 85.0
    endpoints = np.array([10.5, 0.25, -3.0, 0.5], dtype=np.float32)
    assert geom.angle_lx(*endpoints) == geom.angle_lx(*endpoints.astype(float))


@pytest.mark.parametrize("datum,dtype,gap", [(2**56, np.uint64, 3), (-(2**55), np.int64, -5)])
def test_mixed_scalars_keep_fractions_and_integer_steps(datum, dtype, gap):
    row = Fraction(datum) + Fraction(gap, 4)
    assert geom.distance_pl(row, 1.0, dtype(datum), 0, dtype(datum), 2.0) == abs(gap) / 4
    assert geom.distance_pl(float(datum), 0, dtype(datum + gap), 0, dtype(datum + gap), 2) == abs(gap)
    assert geom.distance_sl(row, 0.5, row, 3.0, dtype(datum), np.bool_(False), dtype(datum), 2) == abs(gap) / 4
    assert geom.distance_pp(float(datum), 0, dtype(datum + gap), 0.0) == abs(gap)
    assert geom.distance_pp(dtype(datum + gap), 0, np.float64(datum), 0.0) == abs(gap)
