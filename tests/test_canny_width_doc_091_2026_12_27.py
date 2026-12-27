"""R087, 11 findings, item 01: ``canny`` has no thinning step, so its lines are several pixels wide (as documented).

The finding called it "thinning deletes too many pixels"; there is no thinning. The answer stays as it is (changing it
would change every pipeline that uses it); the docstring now says how wide the line is and which op gives 1 pixel.
"""
import numpy as np
import pytest

import ops


def test_canny_docstring_says_how_wide_and_where_to_get_one_pixel():
    doc = ops.RT["canny"].__doc__
    assert "edges_image" in doc.split("線の太さの目安")[1]
    assert "1 画素の線が要るとき" in doc


def test_canny_line_on_a_step_is_several_pixels_wide():
    pytest.importorskip("scipy")
    x = np.arange(160)
    v = np.tile(np.where(x < 80, 0.2, 0.8), (120, 1))
    width = ops.RT["canny"](v, 0.5, 0.5)[10:-10].sum(axis=1).mean()
    assert 3.0 <= width <= 6.0
