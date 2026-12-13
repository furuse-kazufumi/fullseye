"""REVFIX_A2 regressions for review findings R9--R19.

The controls in this file preserve accepted 1.2.9/1.2.10 inputs while pinning the
original FIXQ fixes.  Expensive-limit checks use sentinels rather than performing
the rejected allocation or work.
"""

from __future__ import annotations

import math
from fractions import Fraction

import numpy as np
import pytest
from scipy import ndimage

import backends_xldgeom
import contours_xld
import contours_xld2
import featmatch
import fourierdesc
import intensityreg
import medial
import volops


def test_r9_fov_cut_pipe_and_slab_keep_the_129_edt_convention():
    zz, yy, xx = np.mgrid[0:20, 0:21, 0:21]
    pipe = (yy - 10) ** 2 + (xx - 10) ** 2 <= 36

    ridge, edt = medial.distance_ridge(pipe)

    np.testing.assert_allclose(edt[:, 10, 10], math.sqrt(37.0))
    np.testing.assert_array_equal(edt, volops.vol_distance_transform(pipe))
    np.testing.assert_array_equal(np.argwhere(ridge)[:, 0], np.arange(20))

    slab = np.zeros((15, 30, 30), dtype=bool)
    slab[4:11] = True
    slab_ridge, slab_edt = medial.distance_ridge(slab)
    assert int(slab_ridge.sum()) == 900
    assert slab_edt[7, 0, 0] == 4.0


def _shifted_texture(shape, shift, *, seed=0, sigma=3.0):
    rng = np.random.default_rng(seed)
    fixed = ndimage.gaussian_filter(rng.random(shape), sigma)
    fixed = (fixed - fixed.min()) / np.ptp(fixed)
    return fixed, ndimage.shift(fixed, shift, mode="nearest")


def test_r10_register_mi_accepts_one_bin_per_uint8_level_on_a_small_image():
    fixed, moving = _shifted_texture((128, 128), (1.5, -2.0))

    result = intensityreg.register_mi(fixed, moving, model="rigid", bins=256)

    assert result["bins"] == 256
    assert result["warp"][0, 2] == pytest.approx(-2.0, abs=0.01)
    assert result["warp"][1, 2] == pytest.approx(1.5, abs=0.01)


def _circle_chord_case(n, first, second):
    contour = contours_xld.gen_circle_contour_xld(64.3, 70.1, 25.7, n=n)
    points = contour["cs"][0]
    line = (*points[first], *points[second])
    hits = contours_xld2.intersection_line_contour_xld(line, contour)
    assert len(hits) == 2
    for vertex in points[[first, second]]:
        assert np.count_nonzero(np.max(np.abs(hits - vertex), axis=1) <= 1e-9) == 1


def test_r11_vertex_hits_are_neither_duplicated_nor_lost():
    _circle_chord_case(100, 5, 6)
    _circle_chord_case(2000, 137, 1289)
    _circle_chord_case(2000, 973, 976)

    points = np.array([
        [118.83695512761675, 117.24370666387624],
        [118.91072150635922, 117.25364796146431],
        [131.1657450994241, 117.92238383436555],
        [76.42922599772427, 112.36716117245953],
        [118.83695512761675, 117.24370666387624],
    ])
    line = (
        118.83695512761675, 117.24370666387624,
        119.79534077140755, 117.52918338407545,
    )
    hits = contours_xld2.intersection_line_contour_xld(
        line, {"shape": (256, 256), "cs": [points]}
    )
    assert len(hits) == 2
    assert np.min(np.max(np.abs(hits - points[0]), axis=1)) <= 1e-9

    square = {
        "shape": (12, 12),
        "cs": [np.array([[2, 2], [2, 8], [8, 8], [8, 2], [2, 2]], dtype=float)],
    }
    np.testing.assert_array_equal(
        contours_xld2.intersection_line_contour_xld((2, 2, 2, 8), square),
        [[2.0, 8.0], [2.0, 2.0]],
    )


def test_r12_open_polyline_shared_vertices_are_returned_once_and_endpoints_remain():
    straight = contours_xld.gen_contour_polygon_xld(
        [[0, 0], [5, 5], [10, 10]], shape=(32, 32)
    )
    crossing = (0.0, 10.0, 10.0, 0.0)
    np.testing.assert_array_equal(
        contours_xld2.intersection_line_contour_xld(crossing, straight), [[5.0, 5.0]]
    )
    np.testing.assert_array_equal(
        contours_xld2.intersection_segment_contour_xld(crossing, straight), [[5.0, 5.0]]
    )
    diagonal = {"shape": (32, 32), "cs": [np.array([[0.0, 10.0], [10.0, 0.0]])]}
    np.testing.assert_array_equal(
        contours_xld2.intersection_contours_xld(diagonal, straight), [[5.0, 5.0]]
    )
    np.testing.assert_array_equal(
        contours_xld2.intersection_line_contour_xld((0, -5, 0, 5), straight), [[0.0, 0.0]]
    )
    np.testing.assert_array_equal(
        contours_xld2.intersection_line_contour_xld((10, 0, 10, 20), straight), [[10.0, 10.0]]
    )

    open_square = {
        "shape": (12, 12),
        "cs": [np.array([[2.0, 2.0], [2.0, 8.0], [8.0, 8.0], [8.0, 2.0]])],
    }
    circle_hits = contours_xld2.intersection_circle_contour_xld(
        (5.0, 5.0), math.sqrt(18.0), open_square
    )
    assert len(circle_hits) == len(np.unique(circle_hits, axis=0)) == 4


def _float32_circle():
    theta = np.linspace(0, 2 * np.pi, 100, dtype=np.float32)
    return np.column_stack([
        np.float32(64) + np.float32(30) * np.sin(theta),
        np.float32(64) + np.float32(30) * np.cos(theta),
    ]).astype(np.float32)


def test_r13_float32_rounding_keeps_closed_contours_closed_without_closing_tiny_gaps():
    points = _float32_circle()
    contour = {"shape": (128, 128), "cs": [points]}
    assert contours_xld._closing_point_repeated(points)
    assert fourierdesc._closing_point_repeated(points.astype(np.float64))
    assert contours_xld.test_xld_point(contour, 64.0, 64.0) == [True]
    moments = contours_xld.moments_any_points_xld(contour)
    assert moments["n"] == 99
    np.testing.assert_allclose(moments["centroid"], [64.0, 64.0], atol=1e-5)
    assert backends_xldgeom.xg_moments(contour, 0.0, 0.0) == pytest.approx(900.0, abs=1e-3)

    other = contours_xld.gen_rectangle2_contour_xld(64, 64, 0, 15, 15, shape=(128, 128))
    contour_ops = [
        contours_xld.union2_closed_contours_xld,
        contours_xld.intersection_closed_contours_xld,
        contours_xld.difference_closed_contours_xld,
        contours_xld.symm_difference_closed_contours_xld,
        contours_xld2.union2_closed_polygons_xld,
        contours_xld2.intersection_closed_polygons_xld,
        contours_xld2.difference_closed_polygons_xld,
        contours_xld2.symm_difference_closed_polygons_xld,
    ]
    for operation in contour_ops:
        assert "cs" in operation(contour, other)

    tiny_open = np.array([[0.0, 0.0], [0.0, 1e-12], [1e-12, 0.0]])
    assert not contours_xld._closing_point_repeated(tiny_open)
    assert not contours_xld._closing_point_repeated(tiny_open * 1e12)
    assert not fourierdesc._closing_point_repeated(tiny_open)


def test_r14_orb_keeps_moderate_extra_levels_and_skips_empty_resizes(monkeypatch):
    # The counts are the 1.2.10 results for the same calls (descriptors bit-identical
    # there); an empty result would also have 32 columns, so the count is the gate.
    small = featmatch.synthetic_scene((64, 64), seed=1)
    result = featmatch.features_orb(small, n_levels=12)
    assert result["descriptors"].shape == (7, 32)
    assert len(result["xy"]) == 7

    large = ndimage.gaussian_filter(np.random.default_rng(0).random((480, 640)), 2)
    large = (large - large.min()) / np.ptp(large)
    deep = featmatch.features_orb(large, n_levels=16)
    assert deep["descriptors"].shape == (995, 32)
    coarse = featmatch.features_orb(large, n_levels=10, scale_factor=2.0)
    assert coarse["descriptors"].shape == (997, 32)

    calls = []
    original = featmatch._resize_level

    def tracked_resize(image, scale):
        calls.append(scale)
        return original(image, scale)

    monkeypatch.setattr(featmatch, "_resize_level", tracked_resize)
    featmatch.features_orb(small, n_levels=200, scale_factor=2.0)
    assert calls == [1.0]


@pytest.mark.parametrize(
    "operation",
    [
        contours_xld2.gen_parallels_xld,
        contours_xld2.mod_parallels_xld,
        contours_xld2.max_parallels_xld,
    ],
)
def test_r15_closed_parallel_offsets_preserve_input_compatibility_and_float64(operation):
    integer = np.array([[5, 5], [5, 11], [11, 11], [11, 5], [5, 5]], dtype=np.int64)
    expected = operation({"shape": (16, 16), "cs": [integer.astype(np.float64)]}, 1.0)
    for raw in (integer, integer.astype(np.uint8), integer.tolist()):
        result = operation({"shape": (16, 16), "cs": [raw]}, 1.0)
        assert len(result["cs"]) == len(expected["cs"]) == 2
        for got, want in zip(result["cs"], expected["cs"]):
            assert got.dtype == np.float64
            np.testing.assert_array_equal(got, want)
            np.testing.assert_array_equal(got[0], got[-1])

    float32 = (integer * 0.1 + 1000.1).astype(np.float32)
    result32 = operation({"shape": (2000, 2000), "cs": [float32]}, 0.123456789)
    result64 = operation(
        {"shape": (2000, 2000), "cs": [float32.astype(np.float64)]}, 0.123456789
    )
    assert len(result32["cs"]) == len(result64["cs"]) == 2
    for got, want in zip(result32["cs"], result64["cs"]):
        np.testing.assert_array_equal(got, want)


def test_r16_oriented_nested_loop_contract_is_public_and_pinned():
    public_operations = [
        contours_xld.union2_closed_contours_xld,
        contours_xld.intersection_closed_contours_xld,
        contours_xld.difference_closed_contours_xld,
        contours_xld.symm_difference_closed_contours_xld,
        contours_xld2.union2_closed_polygons_xld,
        contours_xld2.intersection_closed_polygons_xld,
        contours_xld2.difference_closed_polygons_xld,
        contours_xld2.symm_difference_closed_polygons_xld,
        contours_xld2.intersection_region_contour_xld,
    ]
    for operation in public_operations:
        assert "opposite-oriented" in operation.__doc__
        assert "same orientation" in operation.__doc__

    outer = contours_xld.gen_circle_contour_xld(32, 32, 20, shape=(64, 64))["cs"][0]
    opposite = np.array([[26, 26], [38, 26], [38, 38], [26, 38], [26, 26]], dtype=float)
    for inner, expected_pixels, expected_centre in (
        (opposite, 1089, False),
        (opposite[::-1], 1245, True),
    ):
        compound = {"shape": (64, 64), "cs": [outer, inner]}
        mask = contours_xld2.intersection_region_contour_xld(
            np.ones((64, 64), dtype=bool), compound
        )
        assert (int(mask.sum()), bool(mask[32, 32])) == (expected_pixels, expected_centre)


def test_r17_short_spur_graph_contract_is_documented_and_pinned():
    volume = np.zeros((11, 11, 21), dtype=bool)
    volume[5, 5, :] = True
    volume[5, 6:8, 10] = True

    graph = medial.skeleton_graph3d(volume)
    assert (graph["n_nodes"], graph["n_edges"], graph["n_pruned_branches"]) == (4, 3, 0)
    assert sorted(node["kind"] for node in graph["nodes"]) == [
        "endpoint", "endpoint", "endpoint", "junction",
    ]
    assert sorted(edge["length"] for edge in graph["edges"]) == [1.0, 9.0, 9.0]

    pruned = medial.skeleton_graph3d(volume, min_branch_len=2.0)
    assert (pruned["n_nodes"], pruned["n_edges"], pruned["n_pruned_branches"]) == (3, 2, 1)
    assert "次数 1 の先端が接合塊へ直接触れるヒゲ" in medial.skeleton_graph3d.__doc__


def test_r17_one_voxel_spur_control_keeps_the_1_2_10_graph():
    """RV-02 control: a 1-voxel spur stays inside the chain, as in 1.2.10 (only the
    2-voxel spur above changed).  Pruning has nothing to remove."""
    volume = np.zeros((11, 11, 21), dtype=bool)
    volume[5, 5, :] = True
    volume[5, 6, 10] = True

    for kwargs in ({}, {"min_branch_len": 0}, {"min_branch_len": 2.0}):
        graph = medial.skeleton_graph3d(volume, **kwargs)
        assert (graph["n_nodes"], graph["n_edges"], graph["n_pruned_branches"]) == (3, 2, 0)
        assert sorted(node["kind"] for node in graph["nodes"]) == ["chain", "endpoint", "endpoint"]
        assert sorted(edge["length"] for edge in graph["edges"]) == [9.0, 9.0]


def _low_inlier_homography_matches():
    rng = np.random.default_rng(3)
    count, inliers = 400, 60
    matrix = np.array([[1.02, 0.05, 12.0], [-0.03, 0.98, -7.0], [1e-5, 2e-5, 1.0]])
    points1 = rng.uniform(0, 640, (count, 2))
    homogeneous = np.column_stack([points1, np.ones(count)]) @ matrix.T
    points2 = homogeneous[:, :2] / homogeneous[:, 2:]
    points2[inliers:] = rng.uniform(0, 640, (count - inliers, 2))
    return {
        "kind": "feature_matches",
        "pts1": points1,
        "pts2": points2,
        "image_shape1": (480, 640),
        "image_shape2": (480, 640),
    }


def test_r18_ransac_allows_the_iterations_required_by_low_inlier_data():
    result = featmatch.ransac_homography(
        _low_inlier_homography_matches(), thresh=1.0, max_iters=50_000, seed=1
    )
    assert result["n_inliers"] == 60
    assert result["iterations"] == 13_642


@pytest.mark.parametrize("directions", [72, 360])
def test_r19_capture_range_accepts_dense_default_offset_sweeps(monkeypatch, directions):
    image = featmatch.synthetic_scene((16, 16), seed=0)
    valid = np.ones(image.shape, dtype=bool)

    monkeypatch.setattr(
        intensityreg,
        "synthesize_moving",
        lambda fixed, flow, **kwargs: (fixed, valid),
    )
    monkeypatch.setattr(
        intensityreg,
        "_run_method",
        lambda method, fixed, moving, kwargs: (
            np.zeros((2, *fixed.shape), dtype=float), valid, {}
        ),
    )

    result = intensityreg.register_capture_range(
        image, method="phase", n_directions=directions, margin=0
    )
    assert len(result["rows"]) == 8
    assert all(row["n_trials"] == directions for row in result["rows"])


# --- Claude takeover additions (accepted-use controls and conditioned vertex cases) ---


def test_r9_full_foreground_keeps_the_symmetric_ridge_and_pipe_matches_volops():
    ridge, edt = medial.distance_ridge(np.ones((5, 5, 5), dtype=bool))
    np.testing.assert_array_equal(np.argwhere(ridge), [[2, 2, 2]])
    assert edt[2, 2, 2] == 3.0
    np.testing.assert_array_equal(edt, edt[::-1, ::-1, ::-1])

    zz, yy, xx = np.mgrid[0:20, 0:21, 0:21]
    pipe = (yy - 10) ** 2 + (xx - 10) ** 2 <= 36
    _, pipe_edt = medial.distance_ridge(pipe)
    assert pipe_edt[0, 10, 10] == pytest.approx(math.sqrt(37.0))


def test_r10_register_mi_accepts_more_bins_than_sqrt_pixels_on_a_48px_image():
    fixed, moving = _shifted_texture((48, 48), (0.5, 1.0), seed=2, sigma=2.0)
    result = intensityreg.register_mi(fixed, moving, model="rigid", bins=64)
    assert result["bins"] == 64
    assert np.all(np.isfinite(result["warp"]))


def _expected_local_hits(points, line):
    """入力 float64 値の厳密な辺交点。/ Exact edge hits for the input floats."""
    exact_line = tuple(Fraction(float(value)) for value in line)
    hits = []
    for i in range(len(points) - 1):
        r0, c0 = (Fraction(float(value)) for value in points[i])
        r1, c1 = (Fraction(float(value)) for value in points[i + 1])
        o0r, o0c, o1r, o1c = exact_line
        er, ec = r1 - r0, c1 - c0
        fr, fc = o1r - o0r, o1c - o0c
        denominator = er * fc - ec * fr
        if denominator == 0:
            continue
        t = ((o0r - r0) * fc - (o0c - c0) * fr) / denominator
        if 0 < t < 1:
            hits.append([float(r0 + t * er), float(c0 + t * ec)])
    return np.asarray(hits).reshape(-1, 2)


def test_r11_hits_away_from_vertices_use_exact_local_values_and_keep_order():
    rng = np.random.default_rng(11)
    checked = 0
    for _ in range(200):
        points = rng.uniform(0, 200, size=(int(rng.integers(3, 9)), 2))
        if rng.integers(0, 2):
            points = np.vstack([points, points[:1]])
        line = tuple(rng.uniform(-50, 250, size=4))
        got = contours_xld2.intersection_line_contour_xld(
            line, {"shape": (256, 256), "cs": [points]}
        )
        expected = _expected_local_hits(points, line)
        scale = max(np.linalg.norm(np.diff(points, axis=0), axis=1), default=1.0)
        np.testing.assert_allclose(got, expected, rtol=0, atol=scale * 1e-12)
        checked += len(got)
    assert checked > 100


def _short_edge_polygon(seed):
    rng = np.random.default_rng(seed)
    corners = rng.uniform(50, 200, size=(4, 2))
    heading = rng.uniform(0, 2 * np.pi)
    corners[1] = corners[0] + rng.uniform(0.01, 0.5) * np.array(
        [np.sin(heading), np.cos(heading)]
    )
    polygon = np.vstack([corners, corners[:1]])
    angle = heading + rng.uniform(-0.3, 0.3)
    direction = np.array([np.sin(angle), np.cos(angle)])
    return polygon, direction


def test_r11_shallow_lines_through_a_short_edge_vertex_return_it_exactly_once():
    for seed in range(60):
        polygon, direction = _short_edge_polygon(seed)
        vertex = polygon[0]
        contour = {"shape": (256, 256), "cs": [polygon]}
        line = (vertex[0], vertex[1], vertex[0] + direction[0], vertex[1] + direction[1])
        segment = (*(vertex - 300 * direction), *(vertex + 300 * direction))
        polyline = {"shape": (256, 256), "cs": [np.array(
            [segment[:2], vertex, segment[2:]], dtype=float
        )]}
        for hits in (
            contours_xld2.intersection_line_contour_xld(line, contour),
            contours_xld2.intersection_segment_contour_xld(segment, contour),
            contours_xld2.intersection_contours_xld(contour, polyline),
        ):
            near = np.max(np.abs(np.asarray(hits).reshape(-1, 2) - vertex), axis=1) <= 1e-6
            assert int(near.sum()) == 1, (seed, hits)


def test_r11_circle_through_vertices_and_segment_along_an_edge():
    square = {
        "shape": (12, 12),
        "cs": [np.array([[2, 2], [2, 8], [8, 8], [8, 2], [2, 2]], dtype=float)],
    }
    hits = contours_xld2.intersection_circle_contour_xld((2.0, 5.0), 3.0, square)
    np.testing.assert_array_equal(hits, [[2.0, 2.0], [2.0, 8.0]])
    np.testing.assert_array_equal(
        contours_xld2.intersection_segment_contour_xld((2, 0, 2, 10), square),
        [[2.0, 8.0], [2.0, 2.0]],
    )


def test_r12_v_apex_on_an_open_polyline_is_returned_once():
    apex = {"shape": (32, 32), "cs": [np.array([[0.0, 0.0], [8.0, 8.0], [0.0, 16.0]])]}
    for hits in (
        contours_xld2.intersection_line_contour_xld((8, 0, 8, 20), apex),
        contours_xld2.intersection_segment_contour_xld((8, 0, 8, 20), apex),
    ):
        np.testing.assert_array_equal(hits, [[8.0, 8.0]])


def test_r18_optimizer_iteration_limits_accept_far_more_than_the_defaults():
    fixed, moving = _shifted_texture((32, 32), (0.5, -0.5), seed=4, sigma=2.0)
    ecc = intensityreg.register_ecc(fixed, moving, motion="translation", n_iter=20_000)
    assert np.all(np.isfinite(ecc["warp"]))
    mi = intensityreg.register_mi(fixed, moving, model="rigid", max_iter=20_000, levels=1)
    assert np.all(np.isfinite(mi["warp"]))
    assert intensityreg._MAX_OPTIMIZER_ITERATIONS >= 100 * 2_000
