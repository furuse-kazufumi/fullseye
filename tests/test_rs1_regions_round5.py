"""Regression gates for the RS1 regions/segmentation round-five fixes."""

import numpy as np
import pytest

import blob2d as B
import emproof as E
import misc_vision as MV
import oss_adapter
import regions_gen as RG
import regions_setops as RS
import seggraph as SG
import volops


def test_blob_label_overflow_is_rejected_by_every_label_consumer():
    bad = np.array([[0, 2 ** 31]], dtype=np.int64)
    calls = [
        lambda: B.blob_features(bad),
        lambda: B.blob_select(bad, "area", vmin=0),
        lambda: B.blob_select_largest(bad),
        lambda: B.blob_region(bad, 1),
        lambda: B.blob_boundaries(bad),
        lambda: B.blob_split(bad, np.zeros_like(bad), np.ones(bad.shape)),
        lambda: B.blob_split(np.zeros_like(bad), bad, np.ones(bad.shape)),
        lambda: B.blob_overlay(np.zeros(bad.shape), bad),
    ]
    for call in calls:
        with pytest.raises(ValueError, match="int32"):
            call()


def test_blob_label_range_gate_keeps_small_unsigned_and_sparse_roi_labels():
    assert B._as_labels(np.array([[2 ** 31 - 1]], dtype=np.int64), "test").dtype == np.int32
    with pytest.raises(ValueError, match="above the int32 range"):
        B._as_labels(np.array([[2 ** 31]], dtype=np.int64), "test")

    small = np.array([[0, 1, 0, 2]], dtype=np.uint64)
    for dtype in (np.int32, np.int64, np.uint32, np.uint64):
        got = B.blob_features(small.astype(dtype))
        assert got["n"] == 2
        assert got["area"].tolist() == [1.0, 1.0]

    mask = np.zeros((200, 200), bool)
    mask[::2, ::2] = True
    labels = B.blob_label(mask)
    roi = labels[6:16, 30:40]
    assert 316 in np.unique(roi)
    assert B.blob_features(roi)["n"] == int(np.count_nonzero(roi))
    assert B.blob_region(roi, 316).sum() == 1
    assert B.blob_boundaries(roi).dtype == bool


def test_watershed_marker_range_gate_preserves_normal_markers():
    image = np.arange(9, dtype=float).reshape(3, 3)
    normal = np.zeros((3, 3), dtype=np.int64)
    normal[0, 0] = 1
    normal[2, 2] = 2
    got = oss_adapter.Watershed(prefer="numpy").segment(image, normal)
    assert got.shape == image.shape
    with pytest.raises(ValueError, match="int32"):
        oss_adapter.Watershed(prefer="numpy").segment(
            image, np.array([[2 ** 31]], dtype=np.int64))


def test_unsigned_int64_range_is_checked_before_seggraph_cast():
    good = np.array([[2 ** 63 - 1]], dtype=np.uint64)
    assert SG._labels_in(good, "labels", "test").item() == 2 ** 63 - 1
    with pytest.raises(ValueError, match="int64 range"):
        SG._labels_in(np.array([[2 ** 63]], dtype=np.uint64), "labels", "test")

    image = np.zeros((2, 2), float)
    bad = np.array([[2 ** 63, 0], [0, 0]], dtype=np.uint64)
    with pytest.raises(ValueError, match="int64 range"):
        SG.graph_cut_binary(image, seeds=bad)
    with pytest.raises(ValueError, match="int64 range"):
        SG.alpha_expansion(image, means=[0.0, 1.0], init=bad)
    with pytest.raises(ValueError, match="int64 range"):
        SG.superpixel_quality(bad, np.zeros_like(bad))

    seed_u = np.array([[1, 0], [0, 2]], dtype=np.uint64)
    seed_i = seed_u.astype(np.int64)
    assert np.array_equal(
        SG.graph_cut_binary(image, seeds=seed_u)["mask"],
        SG.graph_cut_binary(image, seeds=seed_i)["mask"])


def test_emproof_and_volume_label_ranges_fail_closed_without_dtype_rejection():
    with pytest.raises(ValueError, match="int64 range"):
        E._labels(np.array([[2 ** 63]], dtype=np.uint64), "test")
    real_id = 720575940621039145
    kept = E._labels(np.array([[real_id]], dtype=np.uint64), "test")
    assert kept.dtype == np.int64 and int(kept[0, 0]) == real_id

    with pytest.raises(ValueError, match="int64 range"):
        volops.vol_nearest_label(np.array([[[2 ** 63]]], dtype=np.uint64))
    with pytest.raises(ValueError, match="int64 range"):
        volops.vol_nearest_label(np.array([[[1e19]]], dtype=float))
    with pytest.raises(ValueError, match="int64 range"):
        volops.vol_region_props(np.array([[[float(2 ** 63)]]]), surface="faces")
    out = volops.vol_nearest_label(np.array([[[0, 10 ** 15]]], dtype=float))
    assert int(out[0, 0, 0]) == 10 ** 15


def test_blob_seeds_connectivity_controls_components_and_reconstruction():
    distance = np.array([[1, 0, 3], [2, 3, 0], [2, 1, 2]], dtype=float)
    expected4 = np.array([[0, 0, 1], [0, 2, 0], [0, 0, 3]], dtype=np.int32)
    expected8 = np.array([[0, 0, 1], [0, 1, 0], [0, 0, 0]], dtype=np.int32)
    assert np.array_equal(B.blob_seeds(distance, 1, connectivity=4), expected4)
    assert np.array_equal(B.blob_seeds(distance, 1, connectivity=8), expected8)


@pytest.mark.parametrize("name", [
    "difference", "intersection", "union2", "symm_difference",
    "test_subset_region", "hamming_distance", "hamming_distance_norm",
])
def test_binary_region_operations_accept_broadcastable_masks_and_reject_invalid_shapes(name):
    fn = getattr(RS, name)
    result = fn(np.ones((2, 3, 3), bool), np.zeros((2, 3, 3), bool))
    if name in {"test_subset_region", "hamming_distance", "hamming_distance_norm"}:
        assert np.isscalar(result)
    else:
        assert np.asarray(result).shape == (2, 3, 3)
    result = fn(np.ones((3, 3), bool), np.zeros((1, 3), bool))
    if name in {"test_subset_region", "hamming_distance", "hamming_distance_norm"}:
        assert np.isscalar(result)
    else:
        assert np.asarray(result).shape == (3, 3)
    with pytest.raises(ValueError, match="broadcast-compatible"):
        fn(np.zeros((2, 3), bool), np.zeros((4, 2), bool))


def test_find_neighbors_checks_all_shapes_before_dilation_and_equal_is_unchanged():
    with pytest.raises(ValueError, match="broadcast-compatible"):
        RS.find_neighbors([np.zeros((1, 3), bool), np.zeros((2, 2), bool)])
    assert RS.test_equal_region(np.zeros((1, 3), bool), np.zeros((2, 3), bool)) is False
    a = np.zeros((5, 5), bool)
    b = np.zeros((5, 5), bool)
    a[1, 1] = True
    b[1, 3] = True
    assert RS.difference(a, b).shape == (5, 5)
    assert RS.hamming_distance(a, b) == 2


@pytest.mark.parametrize("fn", [RG.gen_region_runs, MV.merge_regions_line_scan])
def test_run_writers_clip_rows_and_columns(fn):
    shape = (3, 5)
    kwargs = {} if fn is RG.gen_region_runs else {"shape": shape}

    def call(runs):
        return fn(runs, height=3, width=5) if fn is RG.gen_region_runs else fn(runs, **kwargs)["region"]

    assert not call([(-1, 0, 0)]).any()
    assert not call([(3, 0, 0), (-4, 0, 0)]).any()
    assert np.array_equal(call([(0, -2, 1)])[0], [1, 1, 0, 0, 0])
    assert not call([(0, -3, -2)]).any()
    assert np.array_equal(call([(0, 3, 9)])[0], [0, 0, 0, 1, 1])


def test_rectangle_and_horizontal_line_clip_out_of_bounds_coordinates():
    assert np.array_equal(
        RS.gen_rectangle1((3, 5), -2, 0, 5, 1),
        np.array([[1, 1, 0, 0, 0]] * 3, dtype=bool))
    assert not RS.gen_rectangle1((3, 5), -3, 0, -2, 1).any()
    assert not RS.gen_region_hline((3, 5), [-1, 3]).any()
    expected = np.zeros((3, 5), bool)
    expected[1, :] = True
    assert np.array_equal(RS.gen_region_hline((3, 5), [1]), expected)
