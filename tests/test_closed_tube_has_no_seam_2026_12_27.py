# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""curve3d_tube_mesh(closed=True): the last ring lies on the first, also for a curve that twists the frame."""
import warnings

import numpy as np
import pytest

from mesh_props import mesh_volume
from render3d import curve3d_tube_mesh


@pytest.mark.parametrize("name", ["circle", "trefoil"])
@pytest.mark.parametrize("points", [40, 720])
def test_the_ends_meet(name, points):
    a = np.arange(points) * 2 * np.pi / points
    curve = {"circle": np.c_[2 * np.cos(a), 2 * np.sin(a), 0 * a],
             "trefoil": np.c_[np.sin(a) + 2 * np.sin(2 * a), np.cos(a) - 2 * np.cos(2 * a), -np.sin(3 * a)]}[name]
    V, F = curve3d_tube_mesh(curve, 0.3, 24, closed=True)
    assert V.shape == ((points + 1) * 24, 3) and F.shape == (points * 48, 3)
    assert np.array_equal(V[:24], V[-24:])
    ring = V.reshape(points + 1, 24, 3)
    assert np.allclose(np.linalg.norm(ring - np.vstack([curve, curve[:1]])[:, None], axis=2), 0.3, rtol=1e-12)
    step = np.linalg.norm(np.diff(ring, axis=0), axis=2)                       # no jump at the seam
    assert step[-1].max() < 1.5 * step[:-1].max()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        volume = abs(mesh_volume((V, F)))
    if name == "circle":
        assert volume == pytest.approx(2 * np.pi ** 2 * 2 * 0.3 ** 2, rel=0.03)


def test_an_open_tube_is_unchanged_at_its_ends():
    V, _ = curve3d_tube_mesh(np.array([[0.0, 0, 0], [0, 0, 1], [0, 0, 2]]), 0.5, 8)
    assert np.allclose(V[:8, 2], 0) and np.allclose(V[-8:, 2], 2)
