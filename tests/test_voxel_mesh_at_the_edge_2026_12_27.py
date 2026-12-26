# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""voxel_to_mesh says when the solid is cut by the edge of the volume."""
import warnings

import numpy as np
import pytest

from match3d import voxel_to_mesh
from mesh_props import mesh_volume


def test_solid_at_the_edge_is_announced_and_padding_closes_it():
    solid = np.ones((10, 12, 14))
    with pytest.warns(UserWarning, match="np.pad"):
        voxel_to_mesh(np.where(np.arange(14) < 13, solid, 0))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        warnings.filterwarnings("ignore", "Setting the shape", DeprecationWarning)      # scikit-image on NumPy 2.5
        v, f, _ = voxel_to_mesh(np.pad(solid, 1))
        assert abs(mesh_volume((v, f))) == pytest.approx(10 * 12 * 14, rel=0.03)
        assert np.allclose((v - 1).min(0), -0.5) and np.allclose((v - 1).max(0), [9.5, 11.5, 13.5])


def test_signed_distance_and_inner_solids_are_silent():
    z = np.mgrid[:9, :9, :9][0] - 4.2
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        warnings.filterwarnings("ignore", "Setting the shape", DeprecationWarning)      # scikit-image on NumPy 2.5
        voxel_to_mesh(z, iso=0.0)
        voxel_to_mesh((np.abs(z) < 2) * np.pad(np.ones((7, 7, 7)), 1))
