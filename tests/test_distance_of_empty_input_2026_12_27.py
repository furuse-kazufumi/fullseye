# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Distances with an empty input. Truth: the minimum, mean or maximum over an empty set is no contact: 0 is taken,
and the package's other region distances return inf."""
import numpy as np
import pytest
import geometry2d as g2

EMPTY, PART = np.zeros((40, 40)), np.zeros((40, 40))
PART[5:9, 5:9] = 1
LINE, NONE = np.array([[1.0, 1.0], [1.0, 9.0]]), {"shape": (9, 9), "cs": []}
CALLS = {
    "distance_rr_min": (lambda e: g2.distance_rr_min(e, PART), lambda e: g2.distance_rr_min(PART, e)),
    "distance_lr": (lambda e: g2.distance_lr(0, 0, 0, 39, e),),
    "distance_sr": (lambda e: g2.distance_sr(0, 0, 0, 39, e),),
    "distance_lc": (lambda e: g2.distance_lc(0, 0, 0, 39, NONE),),
    **{n: (lambda e, n=n: getattr(g2, n)(NONE, LINE), lambda e, n=n: getattr(g2, n)(LINE, NONE))
       for n in ("distance_cc_min", "distance_cc", "distance_contours_xld", "distance_cc_min_points")},
}


@pytest.mark.parametrize("name", CALLS)
def test_distance_to_nothing_is_infinite(name):
    for call in CALLS[name]:
        got = call(EMPTY)
        assert (got["distance"] if isinstance(got, dict) else got) == np.inf


def test_same_rule_as_the_sibling_functions():
    import mosaic
    assert mosaic.distance_rr_min_dil(EMPTY, PART) == g2.distance_rr_min(EMPTY, PART) == np.inf


def test_contact_and_gap_are_still_numbers():
    other = np.zeros((40, 40))
    other[12:15, 5:9] = 1
    assert g2.distance_rr_min(PART, PART) == 0.0 and g2.distance_rr_min(PART, other) == 4.0
    assert g2.distance_lr(0, 0, 0, 39, PART) == 5.0 and g2.distance_cc_min(LINE, LINE + [3, 0]) == 3.0
