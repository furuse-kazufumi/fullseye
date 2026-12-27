# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""objmodel3d: area, volume, smallest sphere and thinning give the values known from the shape."""
import itertools
import time
import warnings

import numpy as np
import pytest

import final_genuine2
import objmodel3d as o
from clockkit import limit

CUBE = np.array(list(itertools.product((0.0, 1.0), repeat=3)))
FACES = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                  [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
volume = o.volume_object_model_3d_relative_to_plane
UNITS = pytest.mark.parametrize("unit, at", [(1.0, 0.0), (1e-6, 0.0), (1e3, 0.0), (1.0, 1e5)])


def ball(n, r=25.0):
    v = np.random.default_rng(0).normal(size=(n, 3))
    return r * v / np.linalg.norm(v, axis=1)[:, None]


def grid(keep=lambda x, y: x > -1):
    x, y = np.mgrid[:41.0, :41.0]
    k = keep(x, y)
    return np.c_[x[k], y[k], np.zeros(k.sum())]


@UNITS
def test_smallest_sphere_is_the_smallest(unit, at):
    p = ball(4000)
    p = np.vstack([p[p[:, 0] > 0], p[:40]])                                      # uneven density
    s = o.smallest_sphere_object_model_3d(p * unit + at)
    assert s["radius"] == pytest.approx(25 * unit, rel=1e-6)
    assert np.allclose(s["center"], at, atol=2e-5 * unit)


def test_smallest_sphere_of_many_points_on_a_sphere():
    assert o.smallest_sphere_object_model_3d(ball(100000))["radius"] == pytest.approx(25, rel=1e-9)
    assert o.smallest_sphere_object_model_3d(CUBE[:1])["radius"] == 0.0


def test_thinning_gives_the_cell_means_and_does_not_grow_with_the_cells():
    p = np.random.default_rng(0).uniform(-20, 20, (3000, 3))
    key = np.floor(p / 5.0).astype(int)
    want = [p[(key == k).all(1)].mean(0) for k in np.unique(key, axis=0)]
    assert np.allclose(o.simplify_object_model_3d(p, 5.0), want, rtol=0, atol=1e-12)
    big = np.random.default_rng(0).uniform(0, 40, (200000, 3))
    t = time.process_time()
    assert len(o.simplify_object_model_3d(big, 1.0)) > 60000
    assert time.process_time() - t < limit(10)                                          # 40 s and more before
    assert o.simplify_object_model_3d(np.zeros((0, 3))).shape == (0, 3)


@UNITS
@pytest.mark.parametrize("area", [o.area_object_model_3d, final_genuine2.area_object_model_3d])
def test_area_of_closed_and_open_shapes(area, unit, at):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert area(ball(5000) * unit + at) == pytest.approx(4 * np.pi * 625 * unit ** 2, rel=0.005)
        assert area(CUBE * [1, 2, 3] * unit + at) == pytest.approx(22 * unit ** 2, rel=1e-6)
        assert area(grid() * unit + at) == pytest.approx(1600 * unit ** 2, rel=1e-6)        # one side of a sheet
        assert area(grid(lambda x, y: (x <= 20) | (y <= 20)) * unit + at) == pytest.approx(1200 * unit ** 2, rel=0.02)


def test_area_with_faces_is_the_sum_of_the_triangles():
    assert o.area_object_model_3d((CUBE * [1, 2, 3], FACES)) == pytest.approx(22, rel=1e-12)
    assert o.area_object_model_3d({"points": CUBE, "triangles": FACES[:2]}) == pytest.approx(1, rel=1e-12)


def test_area_of_few_points():
    assert o.area_object_model_3d(CUBE[:4]) == pytest.approx(1, rel=1e-12)
    assert o.area_object_model_3d(CUBE[:3]) == pytest.approx(0.5, rel=1e-12)
    assert o.area_object_model_3d(CUBE[:2]) == 0.0
    assert o.area_object_model_3d(np.outer(np.arange(9.0), [1, 2, 3])) == 0.0


def test_area_of_a_body_that_is_not_convex_is_announced():
    two = np.vstack([ball(2000), ball(2000) + [200, 0, 0], ball(2000) + [0, 200, 0], ball(2000) + [60, 60, 0]])
    with pytest.warns(UserWarning, match="not convex"):
        o.area_object_model_3d(two)


@UNITS
def test_volume_below_the_top_of_an_l(unit, at):
    top = (grid(lambda x, y: (x <= 20) | (y <= 20)) + [0, 0, 20]) * unit + at
    with pytest.warns(UserWarning, match="thin surface"):
        assert volume(top, (0, 0, 1, -at)) == pytest.approx(1200 * 20 * unit ** 3, rel=0.02)


def test_volume_with_faces():
    dent = (CUBE * [2, 3, 5], FACES)
    assert volume(dent) == pytest.approx(30, rel=1e-12)
    assert volume(dent, (0, 0, 1, -2)) == pytest.approx(18, rel=1e-12)           # cut at height 2
    assert volume(dent, (0, 0, 1, -7)) == 0.0
    n = np.array([1.0, 1, 1])
    assert volume((CUBE, FACES), (*-n, 0.5)) == pytest.approx(0.5 ** 3 / 6, rel=1e-9)   # a cut corner
    assert volume((CUBE, FACES), (*n, -0.5)) == pytest.approx(1 - 0.5 ** 3 / 6, rel=1e-9)
    shell = (np.vstack([CUBE * 4, CUBE * 2 + 1]), np.vstack([FACES, FACES[:, ::-1] + 8]))
    assert volume(shell) == pytest.approx(64 - 8, rel=1e-12)                     # a hollow box


def test_a_floating_body_keeps_its_own_volume():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert volume(ball(3000) + [0, 0, 5000]) == pytest.approx(4 / 3 * np.pi * 25 ** 3, rel=0.01)


@pytest.mark.parametrize("f", [o.smallest_sphere_object_model_3d, o.simplify_object_model_3d, o.area_object_model_3d, volume])
def test_nan_points_are_refused(f):
    p = ball(50)
    p[3, 1] = np.nan
    with pytest.raises(ValueError, match="1 of 50"):
        f(p)
