import numpy as np
import pytest

from pcseg import obb


@pytest.mark.parametrize("centre,delta", [((-7., 4., 10.), (3., -4., 0.)),
                                          ((4e8, -2e8, 3.), (2., 3., -6.))])
def test_obb_of_two_points_is_a_segment(centre, delta):
    delta = np.array(delta)
    points = np.array([centre - delta, centre + delta])
    box = obb(points)
    print("half-widths", box["extents"])
    np.testing.assert_allclose(box["center"], centre, rtol=0, atol=0)
    np.testing.assert_allclose(box["extents"], [np.linalg.norm(delta), 0, 0], rtol=1e-15, atol=0)
    np.testing.assert_allclose(box["axes"].T @ box["axes"], np.eye(3), atol=1e-15)
    assert len(points) == 2
    for point in points:
        assert np.count_nonzero(np.linalg.norm(box["corners"] - point, axis=1) < 1e-12) == 4
