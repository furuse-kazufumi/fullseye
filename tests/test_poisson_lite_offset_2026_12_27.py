# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The surface of an ellipsoid stays centred, for even and odd grid sizes."""
import numpy as np
import pytest
import recon3d

g = np.random.default_rng(0).normal(size=(6000, 3))
U = g / np.linalg.norm(g, axis=1)[:, None]
AXES, CENTRE = np.array([3.0, 2.5, 2.0]), np.array([10.0, -4.0, 1.0])
P = np.vstack([U, -U]) * AXES + CENTRE                      # point-symmetric: the centre is exact
N = np.vstack([U, -U]) / AXES
N /= np.linalg.norm(N, axis=1)[:, None]


@pytest.mark.parametrize("method", ["exact", "fast"])
@pytest.mark.parametrize("size", [32, 33, 40])
def test_centre(size, method):
    V, _ = recon3d.poisson_lite(P, size=size, normals=N, method=method)
    voxel = 2 * AXES / (size - 11)                          # sigma 1: 5 empty voxels on each side
    off = ((V.max(0) + V.min(0)) / 2 - CENTRE) / voxel
    assert np.abs(off).max() < 0.15
