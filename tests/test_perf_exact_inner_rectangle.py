import numpy as np
import pytest

import backends_regions2 as regions


def _previous_stack(mask, *, component_boxes=False):
    h, w = mask.shape
    height = np.zeros(w, dtype=np.int64)
    best = None
    for r in range(h):
        height = np.where(mask[r], height + 1, 0)
        stack = []
        for i in range(w + 1):
            cur = int(height[i]) if i < w else 0
            start = i
            while stack and stack[-1][1] > cur:
                idx, hgt = stack.pop()
                area = hgt * (i - idx)
                if hgt > 0 and (best is None or area > best[0]):
                    best = (area, r - hgt + 1, idx, r, i - 1)
                start = idx
            stack.append((start, cur))
    return None if best is None else best[1:]


@pytest.mark.parametrize("seed", range(28))
def test_inner_rectangle_matches_previous_stack(monkeypatch, seed):
    rng = np.random.default_rng(seed)
    image = np.zeros((89, 2 * 96), dtype=">f8")[:, ::2]
    for _ in range(10):
        r, c = rng.integers(0, 62, size=2)
        h, w = rng.integers(2, 17, size=2)
        image[r:r+h, c:c+w] = 1
    if seed % 5 == 0:
        image = (rng.random(image.shape) < 0.15).astype(float)
    if seed % 5 == 1:
        image[:] = 0
        image[5:8, 30:36] = image[2:8, 20:23] = 1
    if seed == 2:
        image = image[:0]
    elif seed == 3:
        image = image[:1, :1]
    elif seed == 4:
        image.fill(1.0)
    elif seed % 5 == 2:
        image[49, 50] = np.nan
    image.setflags(write=False)
    a = (seed % 9) / 8
    got = regions.r2_inner_rectangle1(image, a, 0.5)
    monkeypatch.setattr(regions, "_max_all_ones_rect", _previous_stack)
    want = regions.r2_inner_rectangle1(image, a, 0.5)
    assert got.dtype == want.dtype == np.float64
    np.testing.assert_array_equal(got.view(np.uint64), want.view(np.uint64))
