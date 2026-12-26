"""The numbers of the table are those of the package."""
import numpy as np
import pytest
from scipy import ndimage as ndi

import blob2d
import image_gray
from realrun import family, hull, region, shape
from fullseye_view_features_measure import decode, encode, measure
from _view_features import scene  # noqa: F401


def made(seed):
    rng = np.random.default_rng(seed)
    noise = ndi.gaussian_filter(rng.random((70, 90)), seed % 4)
    labels = blob2d.blob_label(noise > np.quantile(noise, 0.55))
    if seed % 3 == 2:                                            # labels that touch and have several parts
        labels = (labels + 3 * np.roll(labels, 5, 1)) % 11
        labels = np.unique(labels, return_inverse=True)[1].reshape(labels.shape).astype(np.int32)
    return labels, rng.random(labels.shape) * 200


@pytest.mark.parametrize("seed", range(6))
def test_shape_like_blob2d(seed):
    labels, picture = made(seed)
    mine, theirs = measure(labels, int(labels.max()), picture), blob2d.blob_features(labels)
    for key in ("area", "perimeter", "circularity", "solidity", "holes", "major", "minor", "eccentricity", "extent", "equiv_diameter"):
        good = ~np.isnan(mine[key])
        np.testing.assert_allclose(mine[key][good], np.asarray(theirs[key])[good], atol=1e-7, err_msg=key)
        least = {"area": 1, "holes": 1, "equiv_diameter": 1, "circularity": 9}.get(key, 3)
        np.testing.assert_array_equal(~good, theirs["area"] < least, err_msg=key)      # no value exactly where a region is too small to tell
    np.testing.assert_allclose(mine["x"], theirs["col"], atol=1e-9)
    np.testing.assert_allclose(mine["y"], theirs["row"], atol=1e-9)
    np.testing.assert_array_equal(mine["box_w"], theirs["bbox_c1"] - theirs["bbox_c0"])
    np.testing.assert_array_equal(mine["box_y"], theirs["bbox_r0"])


@pytest.mark.parametrize("seed", range(3))
def test_shape_like_realrun(seed):
    labels, picture = made(seed)
    mine, regions = measure(labels, int(labels.max()), picture), family.from_labels(labels)
    big = mine["area"] >= 3                                      # fewer pixels have no box
    np.testing.assert_allclose(mine["convexity"], hull.convexity(regions, family="each"), atol=1e-9)
    np.testing.assert_allclose(mine["feret_max"][big], [d["length"] for d, g in zip(hull.diameter(regions, family="each"), big) if g], atol=1e-9)
    boxes = hull.smallest_rectangle2(regions, family="each")     # two boxes may be equally small: the area is what is defined
    np.testing.assert_allclose(mine["rect_length"][big] * mine["rect_width"][big], [4 * b["half_lengths"][0] * b["half_lengths"][1] for b, g in zip(boxes, big) if g], atol=1e-6)
    np.testing.assert_array_equal(mine["euler"], [region.euler_number(r) for r in regions])
    np.testing.assert_allclose(mine["mu_xx"], shape.central_moments(regions, family="each")["mu02"], atol=1e-6)
    np.testing.assert_allclose(mine["hu1"][big], (shape.hu_moments(regions, family="each")[:, 0] - 1 / (6 * mine["area"]))[big], atol=1e-9)


def test_grey_like_image_gray():
    labels, picture = made(1)
    mine = measure(labels, int(labels.max()), picture)
    for i in range(int(labels.max())):
        theirs = image_gray.gray_features(picture, labels == i + 1)
        for key in ("mean", "min", "max", "deviation"):
            assert mine[key][i] == pytest.approx(theirs[key], abs=1e-9)


def test_known_shapes(scene):
    index = np.searchsorted([0, 3, 7, 9, 12], scene[0])
    found = measure(index.astype(np.int32), 4, scene[1])
    assert found["area"][:3].tolist() == [200, 300, 16]
    assert found["rect_length"][:3].tolist() == [20, 30, 4] and found["rect_width"][:3].tolist() == [10, 10, 4]
    assert found["holes"].tolist() == [0, 0, 0, 1] and found["euler"].tolist() == [1, 1, 1, 0]
    assert abs(found["orientation_deg"][0]) < 1e-9 and abs(found["orientation_deg"][1]) == pytest.approx(90)
    assert found["contrast"].tolist() == [80, 130, 180, 230]


def test_orientation_turns_against_the_clock():
    labels = np.zeros((60, 60), np.int32)
    for i in range(40):
        labels[50 - i, 8 + i:12 + i] = 1                         # rises to the right
    assert 40 < measure(labels, 1)["orientation_deg"][0] < 50


def test_colour_means():
    labels = np.zeros((10, 10), np.int32)
    labels[2:8, 2:8] = 1
    found = measure(labels, 1, np.full((10, 10, 3), (10, 20, 30), np.uint8))
    assert [v[0] for k, v in found.items() if k in ("red", "green", "blue")] == [10, 20, 30]


def test_runs_there_and_back():
    labels, _ = made(2)
    np.testing.assert_array_equal(decode(*encode(labels), labels.shape), labels)
