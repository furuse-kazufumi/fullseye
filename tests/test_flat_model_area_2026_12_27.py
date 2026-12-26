"""Truth: a box a x b x h has the surface 2 (ab + ah + bh); h -> 0 leaves 2 ab."""
import numpy as np
import pytest
import final_genuine2 as f2


def box(h):
    return np.array([[x, y, z] for x in (0, 2.0) for y in (0, 3.0) for z in (0, h)])


def test_flat_is_the_limit_of_thin():
    a = 0.6; R = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    for h in (1.0, 1e-3, 1e-6, 0.0):
        for Q in (np.eye(3), R):
            assert f2.area_object_model_3d(box(h) @ Q.T + 5) == pytest.approx(2 * (6 + 5 * h), rel=1e-9)


def test_triangle_line_point():
    assert f2.area_object_model_3d([[0, 0, 0], [3, 0, 0], [0, 4, 0]]) == pytest.approx(12)
    assert f2.area_object_model_3d(np.outer(np.arange(5.0), [1, 2, 3])) == 0
    assert f2.area_object_model_3d(np.ones((6, 3))) == 0
