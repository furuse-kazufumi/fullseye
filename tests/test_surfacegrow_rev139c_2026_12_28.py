"""surfacegrow: the truth that comes with a surface is what the surface shows (review REV139C, 18 findings)."""
import math

import numpy as np
import pytest

import surfacegrow as G


@pytest.mark.parametrize("tileable", [False, True])
def test_rust_over_the_whole_image_has_no_rim(tileable):
    s = G.grow_surface({"part": "rust", "radius_um": 5000.0, "ragged": 0, "pit_depth_um": 0, "rim_um": 1.0}, (48, 64), 2.0, 1,
                       tileable=tileable)
    assert s["defects"][0]["mask"].all() and np.abs(s["height_um"]).max() == 0
