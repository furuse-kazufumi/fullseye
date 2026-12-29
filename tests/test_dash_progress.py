"""破線描画の進行と被覆率 / Dash progress and pixel coverage."""

import numpy as np
import pytest

import annotate
import fullseye_diagram_model as diagram
import fullseye_view_chart_draw as chart
import fullseye_view_lens_draw as lens
import shapedraw

pytestmark = pytest.mark.timeout(5)


@pytest.mark.parametrize("split", [False, True])
def test_fractional_dash_reaches_end_with_expected_coverage(split):
    image = np.zeros((9, 57))
    points = [(2., 3.), (11.2, 3.), (52., 3.)] if split else [(2., 3.), (52., 3.)]
    on, off = 2.15, 1.375
    result = annotate.annotate_invert_path(image, points, width=1., dash=(on, off))

    column = np.arange(image.shape[1])
    start = 2.0 + np.arange(int(np.ceil(50.0 / (on + off))))[:, None] * (on + off)
    end = np.minimum(start + on, 52.0)
    distance = np.maximum(np.maximum(start - column, column - end), 0.0)
    expected = np.zeros_like(image)
    expected[3] = np.maximum(0.0, 1.0 - distance.min(axis=0))
    np.testing.assert_allclose(result, expected, rtol=0, atol=2e-14)


def test_dash_helpers_refuse_a_pattern_with_no_advancing_phase():
    points = [(0., 2.), (8., 2.)]
    with pytest.raises(ValueError, match="cannot advance"):
        diagram._dashed(points, 0., 0.)
    with pytest.raises(ValueError, match="cannot advance"):
        shapedraw._dashes(np.asarray(points), 0., 0.)
    with pytest.raises(ValueError, match="cannot advance"):
        lens.png([("line", *points[0], *points[1], "black", 1., (0., 0.))], 10, 6, scale=1)


def test_dash_helpers_keep_an_exact_boundary_at_a_vertex():
    points = [(0., 0.), (2., 0.), (3., 0.), (5., 0.)]
    expected = [[(0., 0.), (2., 0.), (2., 0.)], [(3., 0.), (5., 0.)]]
    assert diagram._dashed(points, 2., 1.) == expected
    assert chart._dashes(points, (2., 1.)) == expected
