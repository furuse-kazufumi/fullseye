# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""elevation_map leaves out the points outside the bounds."""
import numpy as np
import pytest
import terrain

INSIDE = np.array([[0.5, 0.5, 1.0], [0.6, 0.6, 3.0], [2.0, 1.0, 4.0]])      # the last one on the corner
OUTSIDE = np.array([[100, 0.5, 50], [-7, 0.5, 20], [0.5, 9, 60], [0.5, -0.1, 70], [2.01, 0.2, 80]])


@pytest.mark.parametrize("agg, height", [("max", 3.0), ("min", 1.0), ("mean", 2.0)])
def test_only_points_inside(agg, height):
    want = np.full((2, 4), np.nan)                        # cells of 0.5 x 0.5, filled in by hand
    want[1, 1], want[1, 3] = height, 4.0
    grid, extent = terrain.elevation_map(np.vstack([OUTSIDE, INSIDE]), cell=0.5, agg=agg, bounds=(0, 2, 0, 1))
    assert np.array_equal(grid, want, equal_nan=True) and extent == (0, 2, 0, 1)


def test_all_points_outside_is_an_empty_map():
    assert np.isnan(terrain.elevation_map(OUTSIDE, cell=0.5, bounds=(0, 2, 0, 1))[0]).all()


# A float32 point on the edge of the bounds stays; one really outside does not.
def test_float32_edge():
    P = np.array([[1.1, 0.7, 5.0], [0.7, 1.1, 6.0], [1.101, 0.9, 9.0]], np.float32)   # float32(1.1) > 1.1 > ...
    grid, _ = terrain.elevation_map(P, cell=0.25, bounds=(0.7, 1.1, 0.7, 1.1))
    want = np.full((2, 2), np.nan)
    want[0, 1], want[1, 0] = 5, 6
    assert np.array_equal(grid, want, equal_nan=True)
