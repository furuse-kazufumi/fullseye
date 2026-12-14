"""FIXBH2 contour/sub-pixel regressions with accepted-use controls."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.ndimage import distance_transform_edt, maximum_filter

import backends_subpix
import backends_xldgeom
import contours_xld
import contours_xld2
import fourierdesc
import medial


def _contour(points, shape=(12, 12)):
    return {"shape": shape, "cs": [np.asarray(points, dtype=np.float64)]}


def _closed_square():
    return _contour([[2, 2], [2, 8], [8, 8], [8, 2], [2, 2]])


def _open_square():
    return _contour([[2, 2], [2, 8], [8, 8], [8, 2]])


def test_tiny_open_contours_remain_open_at_both_scales():
    points = np.array([[0.0, 0.0], [0.0, 1e-12], [1e-12, 0.0]])
    for scale in (1.0, 1e12):
        contour = _contour(points * scale)
        moments = contours_xld.moments_any_points_xld(contour)
        assert contours_xld.test_xld_point(contour, 0.2e-12 * scale,
                                           0.2e-12 * scale) == [False]
        assert moments["n"] == 3
        np.testing.assert_allclose(
            moments["centroid"], [1e-12 * scale / 3, 1e-12 * scale / 3],
            rtol=0.0, atol=1e-28 * max(scale, 1.0),
        )

    tiny = _contour(points)
    assert backends_xldgeom.xg_moments(tiny, 0.0, 0.0) == pytest.approx(
        4.444444444444445e-25, rel=1e-14
    )
    explicitly_closed = _contour(np.vstack([points, points[0]]))
    assert contours_xld.moments_any_points_xld(explicitly_closed)["n"] == 3
    assert contours_xld.test_xld_point(explicitly_closed, 2e-13, 2e-13) == [True]


@pytest.mark.parametrize(
    "call",
    [
        lambda c: contours_xld.union2_closed_contours_xld(c, c),
        lambda c: contours_xld.intersection_closed_contours_xld(c, c),
        lambda c: contours_xld.difference_closed_contours_xld(c, c),
        lambda c: contours_xld.symm_difference_closed_contours_xld(c, c),
        lambda c: contours_xld2.union2_closed_polygons_xld(c, c),
        lambda c: contours_xld2.intersection_closed_polygons_xld(c, c),
        lambda c: contours_xld2.difference_closed_polygons_xld(c, c),
        lambda c: contours_xld2.symm_difference_closed_polygons_xld(c, c),
        lambda c: contours_xld2.intersection_region_contour_xld(
            np.ones(c["shape"], dtype=bool), c
        ),
    ],
)
def test_closed_operations_reject_open_fragments_and_keep_closed_inputs(call):
    with pytest.raises(ValueError, match="open"):
        call(_open_square())
    result = call(_closed_square())
    assert result is not None


def test_distance_ridge_uses_outside_background_for_full_foreground():
    volume = np.ones((5, 5, 5), dtype=bool)
    ridge, edt = medial.distance_ridge(volume)
    reference_edt = distance_transform_edt(np.pad(volume, 1))[1:-1, 1:-1, 1:-1]
    reference_ridge = volume & (
        reference_edt >= maximum_filter(reference_edt, size=3, mode="constant", cval=0.0)
    )
    np.testing.assert_array_equal(ridge, reference_ridge)
    np.testing.assert_allclose(edt, reference_edt)
    assert np.argwhere(ridge).tolist() == [[2, 2, 2]]

    # Established zero-bordered inputs retain the direct SciPy result.
    ordinary = np.zeros((9, 9, 9), dtype=bool)
    ordinary[2:7, 2:7, 2:7] = True
    _, ordinary_edt = medial.distance_ridge(ordinary)
    np.testing.assert_allclose(ordinary_edt, distance_transform_edt(ordinary))


def test_saddle_strength_is_rotation_invariant():
    row, col = np.mgrid[:15, :15]
    rotated = 0.5 + 0.005 * (row - 7) * (col - 7)
    axis_aligned = 0.5 + 0.0025 * ((row - 7) ** 2 - (col - 7) ** 2)
    for image in (rotated, axis_aligned):
        result = backends_subpix.sp_saddle_points_sub_pix(image, 0.0, 0.0)
        points = np.vstack(result["cs"])
        assert np.linalg.norm(points - [7.0, 7.0], axis=1).min() < 0.3
    assert backends_subpix.sp_critical_points_sub_pix(rotated, 0.0, 0.0)["cs"]


def test_intersections_coalesce_shared_vertices_in_stable_order():
    square = _closed_square()
    diagonal = _contour([[0.0, 0.0], [10.0, 10.0]])
    results = (
        contours_xld2.intersection_contours_xld(diagonal, square),
        contours_xld2.intersection_line_contour_xld((0.0, 0.0, 10.0, 10.0), square),
        contours_xld2.intersection_segment_contour_xld((0.0, 0.0, 10.0, 10.0), square),
    )
    for points in results:
        np.testing.assert_allclose(points, [[2.0, 2.0], [8.0, 8.0]], atol=1e-12)

    circle = contours_xld2.intersection_circle_contour_xld(
        (5.0, 5.0), np.sqrt(18.0), square
    )
    assert circle.shape == (4, 2)
    assert len(np.unique(np.round(circle, 12), axis=0)) == 4

    miss = contours_xld2.intersection_segment_contour_xld((0, 0, 0, 1), square)
    assert miss.shape == (0, 2)


def test_fourier_smooth_preserves_explicit_closure_and_open_representation():
    theta = np.linspace(0.0, 2.0 * np.pi, 101)
    closed = np.column_stack([10.0 * np.cos(theta), 10.0 * np.sin(theta)])
    smoothed = fourierdesc.fourier_smooth(closed, keep=3)
    assert smoothed.shape == closed.shape
    np.testing.assert_array_equal(smoothed[0], smoothed[-1])

    open_points = closed[:-1]
    open_smoothed = fourierdesc.fourier_smooth(open_points, keep=3)
    assert open_smoothed.shape == open_points.shape
    assert not fourierdesc._closing_point_repeated(open_smoothed)
    np.testing.assert_array_equal(
        fourierdesc.fourier_smooth(closed, keep=100), closed
    )


@pytest.mark.parametrize("count", [0, 1, 2])
def test_rounded_polygon_rejects_fewer_than_three_vertices(count):
    with pytest.raises(ValueError, match="at least 3 vertices"):
        contours_xld.gen_contour_polygon_rounded_xld(np.zeros((count, 2)))


def test_rounded_polygon_keeps_valid_triangle_support():
    result = contours_xld.gen_contour_polygon_rounded_xld(
        np.array([[2.0, 2.0], [8.0, 2.0], [5.0, 8.0]]), radius=0.5, n=4
    )["cs"][0]
    assert result.shape == (13, 2)
    np.testing.assert_array_equal(result[0], result[-1])
