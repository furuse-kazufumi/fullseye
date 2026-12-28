"""回帰: 低コントラストの有効画素 / Regression: faint valid pixels."""

import numpy as np
import pytest

from matching import ncc_locate_ex, ncc_map_partial, shape_locate_fine


@pytest.mark.parametrize("clipped,offset", [(False, 2400), (True, 8700)])
def test_partial_ncc_recovers_a_one_count_mark(clipped, offset):
    rng = np.random.default_rng(offset)
    template = rng.integers(0, 2, size=(9, 11))
    image = np.full((39, 63), float(offset))
    image[:, 31:] = 61_000
    image[24:33, 43:54] += template
    image[28, 48:51] += 4000
    first = -3 if clipped else 9
    image[7:16, max(first, 0):first + 11] += template[:, max(-first, 0):]
    if clipped:
        image[10, 3] = np.nan
    centre = (11, first + 5)
    overlap = 0.65 if clipped else 1.0
    scores = ncc_map_partial(template, image, min_overlap=overlap)
    found = ncc_locate_ex(template, image, min_overlap=overlap)
    print(centre, scores[centre], (found["row"], found["col"]), found["score"])
    assert scores[centre] == pytest.approx(1.0, abs=1e-14, rel=0)
    assert (found["row"], found["col"]) == centre
    if not clipped:
        shape = shape_locate_fine(template, image, step_deg=360, refine=False)
        assert shape["score"] == pytest.approx(1.0, abs=1e-14, rel=0)
        assert (shape["row"], shape["col"]) == centre


def test_partial_ncc_centres_the_overlapping_template_subset():
    template = np.array([[80_000_000, 1, 3, 0], [80_000_000, 2, -1, 4], [80_000_000, 8, 0, 2]])
    image = np.zeros((9, 13))
    image[3:6, :3] = 12 - template[:, 1:]
    scores = ncc_map_partial(template, image, min_overlap=0.75)
    assert scores[4, 1] == pytest.approx(-1.0, abs=1e-14, rel=0)
