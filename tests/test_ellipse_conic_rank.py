"""回帰: 楕円を一意に決められない点 / Regression: underdetermined ellipses."""

import numpy as np
import pytest

from measure import fit_ellipse


@pytest.mark.parametrize("vertices", [
    [[-7, 3], [1, 2], [6, 4]],
    [[2, 3], [7, -1], [4, -4], [-2, 0]],
])
def test_ellipse_rejects_repeated_points_without_enough_constraints(vertices):
    points = np.repeat(vertices, 4, axis=0)
    with pytest.raises(ValueError, match="determine an ellipse"):
        fit_ellipse(points)


def test_ellipse_accepts_five_distinct_points_on_an_exact_ellipse():
    phase = np.arange(5) * (2*np.pi/5)
    fit = fit_ellipse(np.c_[-7 + 3*np.sin(phase), 12 + 8*np.cos(phase)])
    assert [fit[k] for k in ("cy", "cx", "ra", "rb")] == pytest.approx([-7, 12, 8, 3])
