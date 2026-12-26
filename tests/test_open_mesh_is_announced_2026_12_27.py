# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Volume and solid voxels of an open mesh come with a warning; a closed mesh stays silent."""
import itertools
import warnings

import numpy as np
import pytest

from mesh_props import mesh_volume
from render3d import voxelize_solid

V = np.array(list(itertools.product((0.0, 1.0), repeat=3))) * [60, 40, 20]
F = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
              [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])


def test_closed_mesh_is_silent():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert mesh_volume((V, F)) == pytest.approx(48000, rel=1e-12)
        assert mesh_volume((V[F].reshape(-1, 3), np.arange(36).reshape(-1, 3))) == pytest.approx(48000, rel=1e-12)
        seam = V[F].reshape(-1, 3) * (1 + 1e-14 * np.arange(36)[:, None]) + 100.0        # equal only up to rounding
        assert mesh_volume((seam, np.arange(36).reshape(-1, 3))) == pytest.approx(48000, rel=1e-9)
        assert voxelize_solid(V, F, 2.0)[0].sum() * 8 == 48000


def test_open_mesh_is_announced():
    with pytest.warns(UserWarning, match="mesh_volume: the mesh is open .4 edges"):
        mesh_volume((V, F[:-2]))
    with pytest.warns(UserWarning, match="voxelize_solid: the mesh is open"):
        voxelize_solid(V, F[:-2], 2.0)
