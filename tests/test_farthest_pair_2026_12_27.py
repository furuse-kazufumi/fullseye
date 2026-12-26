# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""max_diameter_object_model_3d: exact, and its memory does not grow with the number of pairs."""
import numpy as np
import pytest
from scipy.spatial.distance import pdist

import objmodel3d as o


def ball(n, seed=0):
    v = np.random.default_rng(seed).normal(size=(n, 3))
    return v / np.linalg.norm(v, axis=1)[:, None]


@pytest.mark.parametrize("shape", [(1, 1, 1), (1, 0.999, 0.4), (1, 0.05, 0.05)])
@pytest.mark.parametrize("unit, at", [(1.0, 0.0), (1e-6, 0.0), (1.0, 1e5)])
def test_same_as_comparing_every_pair(shape, unit, at):
    p = ball(3500) * shape * unit + at
    assert o.max_diameter_object_model_3d(p) == pytest.approx(pdist(p).max(), rel=1e-9)
    for seed in range(5):
        q = np.random.default_rng(seed).normal(size=(200, 3)) * shape * unit + at
        assert o._farthest_pair(q) == pytest.approx(pdist(q).max(), rel=1e-9)


def test_a_hundred_thousand_points_on_a_sphere():
    assert o.max_diameter_object_model_3d(25 * ball(100000)) == pytest.approx(50, rel=1e-6)   # 37 GB before


@pytest.mark.parametrize("f", [o.max_diameter_object_model_3d, o.moments_object_model_3d])
def test_nan_points_are_refused(f):
    p = ball(50)
    p[3, 1] = np.nan
    with pytest.raises(ValueError, match="1 of 50"):
        f(p)
