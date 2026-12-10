"""FIXBH8 の 84--86 と同型 sibling の回帰試験。FIXBH8 regression gates."""

from __future__ import annotations

import numpy as np
import pytest

import blob2d
import measure
import misc_vision
import segmentation


def _long_snake() -> np.ndarray:
    """最短 4 連結距離が 1,000 を超える、幅 1 画素の蛇行成分を作る。"""
    path = np.zeros((67, 35), dtype=bool)
    for stripe in range(34):
        row = stripe * 2
        path[row, :] = True
        if stripe < 33:
            connector_col = -1 if stripe % 2 == 0 else 0
            path[row + 1, connector_col] = True
    return path


def test_blob_edt_treats_the_exterior_as_background_for_border_objects():
    full = np.ones((5, 5), dtype=bool)
    expected_full = np.array(
        [
            [1, 1, 1, 1, 1],
            [1, 2, 2, 2, 1],
            [1, 2, 3, 2, 1],
            [1, 2, 2, 2, 1],
            [1, 1, 1, 1, 1],
        ],
        dtype=float,
    )
    np.testing.assert_array_equal(blob2d.blob_distance(full), expected_full)

    border_rectangle = np.zeros((7, 8), dtype=bool)
    border_rectangle[1:6, :5] = True
    distance = blob2d.blob_distance(border_rectangle)
    assert float(distance.max()) == 3.0
    assert np.argwhere(distance == distance.max()).tolist() == [[3, 2]]
    assert np.argwhere(blob2d.blob_seeds(distance, 1.0) > 0).tolist() == [[3, 2]]

    counted = blob2d.blob_count_interval(border_rectangle)
    assert counted["determined"] and counted["count"] == 1
    assert counted["peaks"]["row"].tolist() == [3]
    assert counted["peaks"]["col"].tolist() == [2]
    assert counted["peaks"]["height"].tolist() == [3.0]


def test_blob_edt_keeps_1_2_9_interior_region_results():
    region = np.zeros((21, 21), dtype=bool)
    region[5:16, 5:16] = True
    assert float(blob2d.blob_distance(region).max()) == 6.0
    assert float(blob2d.blob_distance(region, spacing=0.5).max()) == 3.0
    assert blob2d.blob_count_interval(region)["count"] == 1


def test_expand_gray_reaches_the_end_of_a_long_snaking_component():
    path = _long_snake()
    image = np.ones(path.shape, dtype=float)
    image[path] = 0.0
    seed = np.zeros_like(path)
    seed[0, 0] = True

    grown = segmentation.expand_gray(image, seed, tol=0.5)
    np.testing.assert_array_equal(grown, path)
    assert grown[-1, 0]


def test_expand_gray_ref_sibling_reaches_the_end_of_the_same_component():
    path = _long_snake()
    image = np.ones(path.shape, dtype=float)
    image[path] = 0.0
    reference = np.zeros(path.shape, dtype=float)
    seed = np.zeros_like(path)
    seed[0, 0] = True

    grown = misc_vision.expand_gray_ref(image, seed, reference, tol=0.5)
    np.testing.assert_array_equal(grown, path)
    assert grown[-1, 0]


def test_gray_expansion_keeps_1_2_9_small_component_results():
    image = np.zeros((5, 7), dtype=float)
    seed = np.zeros_like(image, dtype=bool)
    seed[2, 3] = True
    expected = np.ones_like(seed)

    np.testing.assert_array_equal(segmentation.expand_gray(image, seed), expected)
    np.testing.assert_array_equal(
        misc_vision.expand_gray_ref(image, seed, np.zeros_like(image)), expected
    )


def test_profile_stats_defines_gray_and_color_one_sample_profiles():
    gray_image = np.arange(9, dtype=float).reshape(3, 3)
    gray_profile = measure.line_profile(gray_image, (1, 1), (1, 1))
    assert measure.profile_stats(gray_profile) == {
        "n": 1,
        "min": 4.0,
        "max": 4.0,
        "mean": 4.0,
        "edge_at": 0,
    }

    color_image = np.zeros((2, 2, 3), dtype=float)
    color_image[1, 1] = [1.0, 2.0, 3.0]
    color_profile = measure.line_profile(color_image, (1, 1), (1, 1))
    assert measure.profile_stats(color_profile) == {
        "n": 1,
        "min": 1.0,
        "max": 3.0,
        "mean": 2.0,
        "edge_at": 0,
    }


def test_profile_stats_names_empty_input_and_keeps_1_2_9_multi_sample_results():
    with pytest.raises(ValueError, match="profile_stats: prof is empty"):
        measure.profile_stats([])

    stats = measure.profile_stats([0.0, 1.0, 4.0])
    assert stats["n"] == 3
    assert stats["min"] == 0.0
    assert stats["max"] == 4.0
    assert stats["mean"] == pytest.approx(5.0 / 3.0)
    assert stats["edge_at"] == 2

    color_stats = measure.profile_stats(
        np.array([[0.0, 0.0, 0.0], [1.0, 1.0, 1.0],
                  [5.0, 5.0, 5.0], [5.0, 5.0, 5.0]])
    )
    assert color_stats == {"n": 4, "min": 0.0, "max": 5.0, "mean": 2.75, "edge_at": 1}
