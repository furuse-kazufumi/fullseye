"""FIXBH9 の複合 XLD・offset・3-D graph 回帰試験。

FIXBH9 regressions for compound XLD contours, offsets, and 3-D graphs.
"""
from __future__ import annotations

import numpy as np
import pytest

import contours_xld
import contours_xld2
import medial


SHAPE = (24, 24)


def _rectangle(r0, c0, r1, c1, *, clockwise=False):
    points = np.array([
        [r0, c0], [r0, c1], [r1, c1], [r1, c0], [r0, c0],
    ], dtype=np.float64)
    if clockwise:
        points = points[::-1]
    return contours_xld._contour(SHAPE, [points])


def _mask(contour):
    """複合輪郭を公開 region 経路で読む。/ Read through the public region consumer."""
    return contours_xld2.intersection_region_contour_xld(
        np.ones(contour["shape"], dtype=bool), contour
    )


def test_boolean_chain_preserves_the_hole_for_all_four_operations():
    outer = _rectangle(2, 2, 18, 18)
    hole = _rectangle(6, 6, 14, 14)
    side = _rectangle(2, 19, 5, 22)
    clip = _rectangle(1, 1, 22, 22)
    notch = _rectangle(2, 2, 4, 4)
    toggle = _rectangle(16, 16, 20, 20)

    expected = (contours_xld._rasterize(outer["cs"][0], SHAPE)
                & ~contours_xld._rasterize(hole["cs"][0], SHAPE))
    result = contours_xld.difference_closed_contours_xld(outer, hole)
    np.testing.assert_array_equal(_mask(result), expected)

    result = contours_xld.union2_closed_contours_xld(result, side)
    expected |= contours_xld._rasterize(side["cs"][0], SHAPE)
    np.testing.assert_array_equal(_mask(result), expected)

    result = contours_xld.intersection_closed_contours_xld(result, clip)
    expected &= contours_xld._rasterize(clip["cs"][0], SHAPE)
    np.testing.assert_array_equal(_mask(result), expected)

    result = contours_xld.difference_closed_contours_xld(result, notch)
    expected &= ~contours_xld._rasterize(notch["cs"][0], SHAPE)
    np.testing.assert_array_equal(_mask(result), expected)

    result = contours_xld.symm_difference_closed_contours_xld(result, toggle)
    expected ^= contours_xld._rasterize(toggle["cs"][0], SHAPE)
    np.testing.assert_array_equal(_mask(result), expected)
    assert result["cs"]
    assert not _mask(result)[10, 10]


@pytest.mark.parametrize(
    "operation,other",
    [
        (contours_xld2.union2_closed_polygons_xld, "empty"),
        (contours_xld2.intersection_closed_polygons_xld, "outer"),
        (contours_xld2.difference_closed_polygons_xld, "empty"),
        (contours_xld2.symm_difference_closed_polygons_xld, "empty"),
    ],
)
def test_polygon_boolean_siblings_read_compound_holes(operation, other):
    outer = _rectangle(2, 2, 18, 18)
    hole = _rectangle(6, 6, 14, 14)
    donut = contours_xld.difference_closed_contours_xld(outer, hole)
    expected = _mask(donut)
    empty = contours_xld._contour(SHAPE, [])

    result = operation(donut, outer if other == "outer" else empty)

    np.testing.assert_array_equal(_mask(result), expected)


def test_valid_129_disjoint_loops_remain_a_union_regardless_of_direction():
    left = _rectangle(2, 2, 8, 8)
    right = _rectangle(12, 12, 20, 20, clockwise=True)
    compound = contours_xld._contour(SHAPE, [left["cs"][0], right["cs"][0]])
    expected = (contours_xld._rasterize(left["cs"][0], SHAPE)
                | contours_xld._rasterize(right["cs"][0], SHAPE))

    np.testing.assert_array_equal(_mask(compound), expected)


def test_alternating_nested_hole_island_and_hole_are_reconstructed():
    outer = _rectangle(1, 1, 22, 22)
    hole = _rectangle(4, 4, 19, 19)
    island = _rectangle(7, 7, 16, 16)
    island_hole = _rectangle(10, 10, 13, 13)

    compound = contours_xld.difference_closed_contours_xld(outer, hole)
    compound = contours_xld.union2_closed_contours_xld(compound, island)
    compound = contours_xld.difference_closed_contours_xld(compound, island_hole)
    expected = (contours_xld._rasterize(outer["cs"][0], SHAPE)
                & ~contours_xld._rasterize(hole["cs"][0], SHAPE))
    expected |= (contours_xld._rasterize(island["cs"][0], SHAPE)
                 & ~contours_xld._rasterize(island_hole["cs"][0], SHAPE))

    assert len(compound["cs"]) == 4
    np.testing.assert_array_equal(_mask(compound), expected)


@pytest.mark.parametrize(
    "operation",
    [
        contours_xld2.gen_parallels_xld,
        contours_xld2.mod_parallels_xld,
        contours_xld2.max_parallels_xld,
    ],
)
@pytest.mark.parametrize(
    "points",
    [
        np.array([[2., 2.], [2., 10.], [10., 10.], [10., 2.], [2., 2.]]),
        np.array([
            [2., 2.], [2., 10.], [6., 10.], [6., 6.],
            [10., 6.], [10., 2.], [2., 2.],
        ]),
    ],
    ids=["convex", "concave"],
)
def test_parallel_offsets_keep_convex_and_concave_contours_closed(operation, points):
    result = operation(contours_xld._contour(SHAPE, [points]), distance=1.0)

    assert len(result["cs"]) == 2
    for offset in result["cs"]:
        assert offset.shape == points.shape
        np.testing.assert_array_equal(offset[0], offset[-1])


def test_parallel_offsets_keep_valid_129_open_polylines_open_and_unchanged():
    points = np.array([[2., 2.], [2., 8.], [8., 8.]])
    plus, minus = contours_xld2.gen_parallels_xld(
        contours_xld._contour(SHAPE, [points]), distance=1.0
    )["cs"]

    root_half = np.sqrt(0.5)
    np.testing.assert_allclose(
        plus, [[1., 2.], [2. - root_half, 8. + root_half], [8., 9.]]
    )
    np.testing.assert_allclose(
        minus, [[3., 2.], [2. + root_half, 8. - root_half], [8., 7.]]
    )
    assert not np.array_equal(plus[0], plus[-1])
    assert not np.array_equal(minus[0], minus[-1])


def _line(count):
    volume = np.zeros((7, 7, 9), dtype=bool)
    volume[3, 3, 3:3 + count] = True
    return volume


@pytest.mark.parametrize(
    "count,nodes,edges,length,kinds",
    [
        (1, 1, 0, None, ["isolated"]),
        (2, 2, 1, 1.0, ["endpoint", "endpoint"]),
        (3, 2, 1, 2.0, ["endpoint", "endpoint"]),
    ],
)
def test_skeleton_graph_handles_one_two_and_three_voxel_lines(
        count, nodes, edges, length, kinds):
    graph = medial.skeleton_graph3d(_line(count))

    assert (graph["n_nodes"], graph["n_edges"]) == (nodes, edges)
    assert sorted(node["kind"] for node in graph["nodes"]) == kinds
    if length is not None:
        assert [edge["length"] for edge in graph["edges"]] == [length]
        assert graph["edges"][0]["n_points"] == count


def test_skeleton_graph_keeps_a_branch_as_one_junction_and_three_edges():
    volume = np.zeros((9, 9, 9), dtype=bool)
    volume[4, 4, 1:8] = True
    volume[4, 4:8, 4] = True

    graph = medial.skeleton_graph3d(volume)

    assert (graph["n_nodes"], graph["n_edges"]) == (4, 3)
    assert sorted(node["kind"] for node in graph["nodes"]) == [
        "endpoint", "endpoint", "endpoint", "junction",
    ]
