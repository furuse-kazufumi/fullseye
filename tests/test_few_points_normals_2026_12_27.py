# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Small clouds get computed answers, not fixed ones."""
import numpy as np
import pytest
import objmodel3d as o

YZ = np.random.default_rng(0).random((7, 2))
FLAT = np.column_stack([np.zeros(7), YZ])                              # in the plane x = 0


@pytest.mark.parametrize("n", [3, 4, 7])
def test_normals_of_a_flat_cloud(n):
    N = o.prepare_object_model_3d(FLAT[:n])["normals"]
    assert N.shape == (n, 3) and np.allclose(np.abs(N), [1, 0, 0], atol=1e-6)


def test_too_few_points():
    for n in (1, 2):
        with pytest.raises(ValueError, match="at least 3"):
            o.prepare_object_model_3d(FLAT[:n])
    assert o.prepare_object_model_3d(np.zeros((0, 3)))["normals"].shape == (0, 3)


def test_flat_cloud_has_no_edges():
    assert len(o.edges_object_model_3d(FLAT)) == 0 and len(o.edges_object_model_3d(FLAT[:3])) == 0
    corners = np.array([[x, y, z] for x in (0.0, 1) for y in (0.0, 1) for z in (0.0, 1)])
    assert np.array_equal(o.edges_object_model_3d(corners), corners)   # all 8 corners of a cube are
