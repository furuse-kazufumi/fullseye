# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Seeds and split of touching objects, against hand cases, the mirror symmetry and the definition of h-maxima."""
from __future__ import annotations

import numpy as np
import pytest

import blob2d as B
import fullseye


def _pair(r1, r2, gap, shape=(120, 200)):
    y, x = np.mgrid[:shape[0], :shape[1]]
    return (np.hypot(y - 60, x - 50) <= r1) | (np.hypot(y - 60, x - 50 - gap) <= r2)


@pytest.mark.parametrize("h, count", [(0.5, 2), (1.0, 2), (1.01, 1), (3.0, 1)])
def test_a_side_peak_needs_its_height_above_the_saddle(h, count):
    """The peak of 10 and a side peak of 5 behind a saddle of 4: the side peak stands 1 high."""
    field = np.zeros((9, 60))
    field[4] = np.interp(np.arange(60), [0, 10, 25, 30, 35, 59], [1, 10, 4, 5, 4, 1])
    assert int(B.blob_seeds(field, h).max()) == count
    assert int(np.max(fullseye.op_run("blob_seeds", field, h=h)[0])) == count


def test_two_discs_have_two_seeds():
    rng = np.random.default_rng(7)
    for _ in range(20):
        a, b = rng.uniform(15, 35, 2)
        mask = _pair(a, b, (a + b) * rng.uniform(0.85, 0.97))
        assert int(B.blob_seeds(B.blob_distance(mask), 2.0).max()) == 2


def test_a_low_object_has_one_seed_inside_itself():
    field = np.zeros((9, 9))
    field[4, 4] = 1.0
    seeds = B.blob_seeds(field, 2.0)
    assert np.argwhere(seeds > 0).tolist() == [[4, 4]]


@pytest.mark.parametrize("radius, gap", [(28, 53), (28, 52), (20, 33), (32, 60)])
def test_equal_discs_get_equal_shares_whatever_their_number(radius, gap):
    mask = _pair(radius, radius, gap)
    distance = B.blob_distance(mask)
    seeds = B.blob_seeds(distance, 2.0)
    for numbered in (seeds, np.where(seeds > 0, 3 - seeds, 0)):
        share = np.bincount(B.blob_split(B.blob_label(mask), numbered, distance).ravel())[1:]
        assert share.sum() == mask.sum() and share.size == 2
        assert abs(int(share[0]) - int(share[1])) <= 2 * radius      # at most the one column in the middle


def test_the_same_split_as_the_watershed_of_skimage():
    segmentation = pytest.importorskip("skimage.segmentation")
    mask = _pair(24, 31, 50)
    distance = B.blob_distance(mask)
    seeds = B.blob_seeds(distance, 2.0)
    mine = B.blob_split(B.blob_label(mask), seeds, distance)
    other = segmentation.watershed(-distance, seeds, mask=mask, connectivity=2)
    assert np.count_nonzero(mine != other) <= 0.01 * mask.sum()
