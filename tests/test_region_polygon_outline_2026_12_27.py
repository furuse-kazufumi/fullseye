# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""get_region_polygon follows the outline and says what one outline cannot show."""
import warnings

import numpy as np
import pytest

from regions_gen import gen_region_polygon_filled
from regions_setops import get_region_polygon

Y, X = np.mgrid[:200, :200]
R = np.hypot(X - 100, Y - 100)


def differ(region, tolerance):
    p = get_region_polygon(region, tolerance)
    painted = np.asarray(gen_region_polygon_filled(p[:, 0], p[:, 1], 200, 200)) > 0      # leaves out two of its edges
    return int((painted & ~region).sum()), int((region & ~painted).sum()), len(p)


@pytest.mark.parametrize("name", ["rectangle", "disc", "u", "spiral arm"])
def test_painting_the_polygon_gives_the_region_back(name):
    region = {"rectangle": (Y >= 20) & (Y < 60) & (X >= 30) & (X < 150), "disc": R < 60,
              "u": (Y >= 20) & (Y < 180) & (X >= 20) & (X < 180) & ~((Y < 150) & (X >= 60) & (X < 140)),
              "spiral arm": np.abs(R - 40 - 8 * np.arctan2(Y - 100, X - 100)) < 6}[name]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        extra, missing, _ = differ(region, 0.0)
        assert extra == 0 and missing < 0.03 * region.sum()
        extra, missing, corners = differ(region, 1.5)
    assert extra + missing < 0.08 * region.sum() and corners < 60
    if name == "rectangle":
        assert sorted(map(tuple, get_region_polygon(region))) == [(20, 30), (20, 149), (59, 30), (59, 149)]


def test_a_hole_and_a_second_part_are_announced():
    ring = (R < 60) & (R > 20)
    with pytest.warns(UserWarning, match="holes"):
        p = get_region_polygon(ring, 0.0)
    assert np.hypot(*(p - 100).T).min() > 55                               # only the outside
    two = ((Y < 60) & (X < 60) & (Y > 20) & (X > 20)) | ((Y > 99) & (X > 99) & (X < 180) & (Y < 160))
    with pytest.warns(UserWarning, match="1 smaller separate"):
        assert get_region_polygon(two, 0.0).min() == 100


def test_small_and_empty_regions():
    one = np.zeros((5, 5), bool)
    assert get_region_polygon(one).shape == (0, 2)
    one[2, 3] = True
    assert get_region_polygon(one).tolist() == [[2, 3]]
    one[2, 4] = True
    assert get_region_polygon(one).tolist() == [[2, 3], [2, 4]]
