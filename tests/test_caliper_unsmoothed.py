"""回帰: 平滑化なしの段差 / Regression: edge contrast without smoothing."""

import numpy as np
import pytest

import measuring1d


@pytest.mark.parametrize("lo,hi,left,right,dtype", [
    (21, 117, 13, 38, "u1"), (34_100, 1200, 17, 45, ">u2"),
])
def test_unsmoothed_stripe_reports_signed_edges(lo, hi, left, right, dtype):
    image = np.full((11, 61), lo, dtype=dtype)
    image[:, left:right] = hi
    measure = measuring1d.gen_measure_rectangle2(5, 30, 0, 25, 1, image.shape)
    contrast = hi - lo
    kw = dict(sigma=0, threshold=0.9 * abs(contrast))
    edges = measuring1d.measure_pos(image, measure, **kw)
    pairs = measuring1d.measure_pairs(image, measure, **kw)
    fuzzy = measuring1d.fuzzy_measure_pairing(image, measure, pair_size=right-left, **kw)
    print([(e["col"], e["amplitude"]) for e in edges], [p["width"] for p in pairs])
    assert [e["col"] for e in edges] == [left - 0.5, right - 0.5]
    assert [e["amplitude"] for e in edges] == [contrast, -contrast]
    assert [p["width"] for p in pairs] == [right - left]
    assert [p["fuzzy_score"] for p in fuzzy] == [1.0]
