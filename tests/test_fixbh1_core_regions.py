"""FIXBH1 の 13 件の回帰試験。Regression gates for the 13 FIXBH1 findings."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import ndimage

import blob2d
import filters_arith
import filters_freq
import morph_minkowski
import region_morph
import regions_setops
import segmentation
import seggraph
import shapestats


def test_div_image_zero_is_halcon_zero_and_regular_division_is_unchanged():
    numerator = np.array([[0.50, 0.25]])
    denominator = np.array([[0.00, 1.00]])
    np.testing.assert_array_equal(
        filters_arith.div_image(numerator, denominator),
        np.array([[0.0, 0.25]]),
    )
    np.testing.assert_allclose(
        filters_arith.div_image(np.array([[0.6, 0.2]]), np.array([[0.3, 0.5]]), 2.0, 0.1),
        np.array([[4.1, 0.9]]),
    )


@pytest.mark.parametrize(
    ("shape", "axis", "expected"),
    [((1, 8), 1, (0.0, -1.0)), ((8, 1), 0, (-1.0, 0.0))],
)
def test_phase_correlation_singleton_axis_has_no_phantom_shift(shape, axis, expected):
    image = np.zeros(shape)
    image.reshape(-1)[1] = 1.0
    moved = np.roll(image, 1, axis=axis)
    got = filters_freq.phase_correlation_shift(
        image, moved, window=None, method="upsample", upsample_factor=100
    )
    assert (got["row_shift"], got["col_shift"]) == expected


def test_phase_correlation_rejects_oversized_local_dft_before_arange(monkeypatch):
    image = np.zeros((4, 4))
    image[1, 1] = 1.0
    moved = np.roll(image, 1, axis=0)
    calls = []
    original = filters_freq.np.arange

    def recording_arange(*args, **kwargs):
        calls.append(args[0] if args else kwargs["stop"])
        return original(*args, **kwargs)

    monkeypatch.setattr(filters_freq.np, "arange", recording_arange)
    with pytest.raises(ValueError, match="local-DFT temporaries"):
        filters_freq.phase_correlation_shift(
            image, moved, window=None, upsample_factor=2**31
        )
    assert calls == []

    got = filters_freq.phase_correlation_shift(
        image, moved, window=None, upsample_factor=100
    )
    assert (got["row_shift"], got["col_shift"]) == (-1.0, 0.0)


@pytest.mark.parametrize("fn", [morph_minkowski.dilation2, morph_minkowski.erosion2])
def test_reference_point_requires_both_coordinates_and_accepts_a_complete_pair(fn):
    region = np.zeros((7, 7), bool)
    region[3, 3] = True
    se = np.ones((3, 3), bool)
    with pytest.raises(ValueError, match="row and col must be provided together"):
        fn(region, se, row=0)
    got = fn(region, se, row=1, col=1)
    reference = (
        ndimage.binary_dilation(region, structure=se)
        if fn is morph_minkowski.dilation2
        else ndimage.binary_erosion(region, structure=se)
    )
    np.testing.assert_array_equal(got, reference)


def test_sparse_blob_labels_fail_before_max_label_helper_tables():
    labels = np.array([[0, 1_000_000_000]], dtype=np.int32)
    calls = [
        lambda: blob2d.blob_features(labels),
        lambda: blob2d.blob_select(labels, "area", vmin=0),
        lambda: blob2d.blob_select(labels, "touches_border", vmin=0),
        lambda: blob2d.blob_select(labels, "circularity", vmin=0),
        lambda: blob2d.blob_select_largest(labels),
    ]
    for call in calls:
        with pytest.raises(ValueError, match="helper table"):
            call()

    ordinary = np.array([[0, 1, 0, 2]], dtype=np.int32)
    features = blob2d.blob_features(ordinary)
    assert features["label"].tolist() == [1, 2]
    assert blob2d.blob_select_largest(ordinary).tolist() == [[0, 1, 0, 0]]


def test_hit_or_miss_uses_disjoint_foreground_and_background_patterns():
    hit = region_morph._disc(1)
    hit5 = np.zeros((5, 5), bool)
    hit5[1:4, 1:4] = hit
    ring = region_morph._disc(2) & ~hit5
    region = np.zeros((9, 9), bool)
    region[3:6, 3:6] = hit
    expected = (
        ndimage.binary_erosion(region, structure=hit5)
        & ndimage.binary_erosion(~region, structure=ring)
    )
    actual = region_morph.hit_or_miss(region, size=1) > 0.5
    np.testing.assert_array_equal(actual, expected)
    assert np.argwhere(actual).tolist() == [[4, 4]]


def test_blob_split_does_not_cross_original_component_labels():
    mask = np.array([[1, 0], [0, 1]], dtype=bool)
    labels = blob2d.blob_label(mask, connectivity=4)
    seeds = np.array([[1, 0], [0, 0]], dtype=np.int32)
    actual = blob2d.blob_split(labels, seeds, mask.astype(float))
    assert actual.tolist() == [[1, 0], [0, 2]]
    np.testing.assert_array_equal(
        blob2d.blob_split(labels, np.zeros_like(labels), mask.astype(float)), labels
    )


def test_hierarchical_watershed_rejects_unrepresentable_tied_region_count():
    tied = np.array([[0, 0, 0], [1, 0, 1], [0, 1, 0]], dtype=float)
    with pytest.raises(ValueError, match="tied dynamics"):
        seggraph.hierarchical_watershed(tied, n_regions=2)

    ordinary = np.random.default_rng(1209).random((8, 9))
    got = seggraph.hierarchical_watershed(ordinary, n_regions=2)
    assert got["n_regions"] == got["n_expected"] == 2


def test_select_region_spatial_uses_candidate_relative_to_reference():
    reference = np.zeros((5, 5), bool)
    reference[2, 2] = True
    candidates = []
    for row, col in ((0, 2), (4, 2), (2, 0), (2, 4)):
        candidate = np.zeros_like(reference)
        candidate[row, col] = True
        candidates.append(candidate)
    for relation, expected in zip(("above", "below", "left", "right"), candidates):
        selected = regions_setops.select_region_spatial(candidates, reference, relation)
        assert len(selected) == 1 and selected[0] is expected


def test_find_neighbors_materializes_the_advertised_broadcast_grid():
    short = np.zeros((1, 5), bool)
    tall = np.zeros((5, 5), bool)
    short[0, 2] = True
    tall[4, 2] = True
    assert regions_setops.find_neighbors([short, tall], max_distance=0) == [(0, 1)]
    assert regions_setops.find_neighbors([short, tall], max_distance=1) == [(0, 1)]

    left = np.zeros((5, 5), bool)
    right = np.zeros_like(left)
    left[2, 1] = True
    right[2, 3] = True
    assert regions_setops.find_neighbors([left, right], max_distance=1) == []
    assert regions_setops.find_neighbors([left, right], max_distance=2) == [(0, 1)]


def test_pixelwise_segmentation_requires_the_same_two_dimensional_grid():
    with pytest.raises(ValueError, match="same shape"):
        segmentation.check_difference(np.zeros((1, 4)), np.ones((2, 4)))
    with pytest.raises(ValueError, match="same shape"):
        segmentation.class_2dim_unsup(np.zeros((1, 4)), np.ones((2, 2)), n_clusters=2)
    with pytest.raises(ValueError, match="same shape"):
        segmentation.class_2dim_sup(
            np.zeros((2, 2)), np.ones((2, 2)), np.ones((1, 2), bool)
        )

    image = np.array([[0.0, 0.2], [0.8, 1.0]])
    np.testing.assert_array_equal(
        segmentation.check_difference(image, image + 0.2, tol=0.1),
        np.ones((2, 2), bool),
    )
    labels = segmentation.class_2dim_unsup(image, image, n_clusters=2)
    assert labels.shape == image.shape and set(np.unique(labels)) == {0, 1}


def test_graph_cut_finite_overflow_fails_closed_and_normal_scale_still_works():
    high = np.array([[1.0e200, 0.0]])
    with pytest.raises(ValueError, match="energy terms overflowed"):
        seggraph.graph_cut_binary(high, mu_bg=0.0, mu_fg=1.0e200, lam=1.0)
    with pytest.raises(ValueError, match="energy terms overflowed"):
        seggraph.alpha_expansion(
            high,
            means=[0.0, 1.0e200],
            lam=1.0,
            init=np.array([[1, 1]]),
            max_cycles=1,
        )

    ordinary = np.array([[1.0, 0.0]])
    binary = seggraph.graph_cut_binary(ordinary, mu_bg=0.0, mu_fg=1.0, lam=0.0)
    assert binary["mask"].tolist() == [[True, False]]
    multi = seggraph.alpha_expansion(ordinary, means=[0.0, 1.0], lam=0.0)
    assert multi["labels"].tolist() == [[2, 1]]
    assert np.isfinite(multi["energy"])


def test_signed_shape_measurements_reject_zero_or_cancelled_normals():
    landmarks = np.array(
        [[-1.0, 0.0, 0.0], [-1.0, 1.0, 0.0],
         [1.5, 0.0, 0.0], [1.5, 1.0, 0.0]]
    )
    zero_plane = np.zeros((2, 3))
    with pytest.raises(ValueError, match="plane normal"):
        shapestats.landmark_asymmetry(landmarks, plane=zero_plane)
    valid_plane = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    np.testing.assert_allclose(
        shapestats.landmark_asymmetry(landmarks, plane=valid_plane), [0.5, 0.5]
    )

    surface = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    query = np.array([[0.0, 0.0, -2.0]])
    with pytest.raises(ValueError, match="surface_normals"):
        shapestats.signed_surface_distance(query, surface, np.zeros_like(surface))
    normals = np.tile([0.0, 0.0, 1.0], (3, 1))
    np.testing.assert_array_equal(
        shapestats.signed_surface_distance(query, surface, normals), [-2.0]
    )
    tiny_normals = normals * 1.0e-300
    np.testing.assert_array_equal(
        shapestats.signed_surface_distance(query, surface, tiny_normals), [-2.0]
    )

    cancelling_surface = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    cancelling_normals = np.array([[0.0, 0.0, 1.0], [0.0, 0.0, -1.0]])
    with pytest.raises(ValueError, match="weighted surface normal"):
        shapestats.signed_surface_distance(
            np.array([[0.5, 0.0, 1.0]]),
            cancelling_surface,
            cancelling_normals,
            k=2,
        )
