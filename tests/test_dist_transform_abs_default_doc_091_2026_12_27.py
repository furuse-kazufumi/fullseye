"""R087, 11 findings, item 10: dist_transform_abs at the defaults of ``apply`` measures from the background.

``a = b = 0.5`` is the city-block distance from every background pixel to the foreground, so the inside of a region is
all 0; the distance inside (5 at the middle of a 9 x 9 square) needs ``b < 0.5``. The default stays; the docstring says
so.
"""
import numpy as np
import pytest

import ops


def test_docstring_warns_about_the_defaults():
    doc = ops.RT["dist_transform_abs"].__doc__
    assert "既定の引数に注意" in doc and "a = 0, b = 0" in doc


def test_inside_distance_needs_b_below_one_half():
    pytest.importorskip("scipy")
    sq = np.zeros((21, 21))
    sq[6:15, 6:15] = 1.0
    assert ops.RT["dist_transform_abs"](sq, 0.0, 0.0)[10, 10] == pytest.approx(5.0)
    assert ops.RT["dist_transform_abs"](sq, 0.0, 0.5)[10, 10] == 0.0
