"""Truth: a box a x b x h has the surface 2 (ab + ah + bh); h -> 0 leaves 2 ab."""
import numpy as np
import pytest
import final_genuine2 as f2


def box(h):
    return np.array([[x, y, z] for x in (0, 2.0) for y in (0, 3.0) for z in (0, h)])


def test_a_thin_box_has_two_sides_and_a_flat_sheet_one():
    """HALCON adds up the faces, and a single face counts once; ``objmodel3d`` gave one side of a flat sheet already in 1.3.4.

    Where a box counts as flat depends on its thickness relative to its size, not on the unit."""
    a = 0.6; R = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    for h, area in ((1.0, 22.0), (1e-3, 12.01), (1e-5, 12.0001), (1e-6, 6.0), (0.0, 6.0)):
        for Q in (np.eye(3), R):
            assert f2.area_object_model_3d(box(h) @ Q.T + 5) == pytest.approx(area, rel=1e-9)
            for unit in (1e-6, 1e6):
                assert f2.area_object_model_3d(box(h) @ Q.T * unit) == pytest.approx(area * unit ** 2, rel=1e-9)


def test_triangle_line_point():
    """Three points are one face: its area counts once, as for any flat sheet."""
    assert f2.area_object_model_3d([[0, 0, 0], [3, 0, 0], [0, 4, 0]]) == pytest.approx(6)
    assert f2.area_object_model_3d(np.outer(np.arange(5.0), [1, 2, 3])) == 0
    assert f2.area_object_model_3d(np.ones((6, 3))) == 0
