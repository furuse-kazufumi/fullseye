"""The fast reconstruction and flooding of blob2d give the bits of the pixel-by-pixel definition."""
import numpy as np
import pytest
from scipy import ndimage

import blob2d


def slow_reconstruction(seed, mask, structure):
    out = np.minimum(seed, mask)
    while True:
        grown = np.minimum(ndimage.grey_dilation(out, footprint=structure, mode="constant", cval=-np.inf), mask)
        if np.array_equal(grown, out):
            return out
        out = grown


@pytest.mark.parametrize("neighbours", [1, 2])
def test_reconstruction_is_the_fixed_point(neighbours):
    rng, structure = np.random.default_rng(7), ndimage.generate_binary_structure(2, neighbours)
    for trial in range(60):
        mask = rng.random(tuple(rng.integers(1, 30, 2)))
        if trial % 2:
            mask = np.round(mask * 5) / 5
        seed = mask - 0.3 * rng.random() if trial % 3 else np.where(rng.random(mask.shape) < 0.05, mask, 0.0)
        assert np.array_equal(blob2d._reconstruct_by_dilation(seed, mask, structure), slow_reconstruction(seed, mask, structure))


def test_one_seed_takes_its_whole_piece_and_the_cut_is_unchanged():
    y, x = np.mgrid[:60, :150]
    alone, pair = np.hypot(y - 30, x - 25) < 16, (np.hypot(y - 30, x - 80) < 18) | (np.hypot(y - 30, x - 110) < 18)
    distance = blob2d.blob_distance((alone | pair).astype(float))
    seeds = np.zeros((60, 150), np.int32)
    seeds[30, 25], seeds[30, 80], seeds[30, 110] = 5, 2, 9
    both = blob2d._flood_from_the_top(seeds.astype(np.int64), alone | pair, distance)
    assert set(np.unique(both[alone])) == {5} and set(np.unique(both[pair])) == {2, 9}
    only = blob2d._flood_from_the_top(np.where(pair, seeds, 0).astype(np.int64), pair, distance)
    assert np.array_equal(both[pair], only[pair])
