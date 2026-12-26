# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Closed-contour booleans. Truth: areas of axis-parallel rectangles by hand. The numbers stay (whole pixels);
a loop that loses more than 10 % of its area is reported instead of silently vanishing."""
import warnings
import numpy as np
import pytest
import contours_xld as cx
import contours_xld2 as c2


def box(r0, c0, r1, c1):
    return {"shape": (80, 80), "cs": [np.array([[r0, c0], [r0, c1], [r1, c1], [r1, c0], [r0, c0]], float)]}


BIG = box(0, 0, 70, 70)
OPS = [(cx, n + "_closed_contours_xld") for n in ("union2", "intersection", "difference", "symm_difference")]
OPS += [(c2, n + "_closed_polygons_xld") for n in ("union2", "intersection", "difference", "symm_difference")]


@pytest.mark.parametrize("mod,name", OPS)
def test_lost_sliver_is_reported(mod, name):
    with pytest.warns(RuntimeWarning, match="16 px.* covers 0 pixel"):     # 0.8 x 20 px, no pixel centre inside
        getattr(mod, name)(box(20.1, 10.1, 20.9, 30.1), BIG)
    assert "whole pixels" in getattr(mod, name).__doc__


def test_region_entrance_reports_too():
    with pytest.warns(RuntimeWarning, match="covers 0"):
        c2.intersection_region_contour_xld(np.ones((80, 80), bool), box(20.1, 10.1, 20.9, 30.1))


def test_ordinary_contours_stay_silent_and_unchanged():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        out = cx.intersection_closed_contours_xld(box(9.5, 9.5, 29.5, 39.5), BIG)
        assert np.array_equal(np.ptp(out["cs"][0], axis=0), [20, 30]) and np.array_equal(out["cs"][0].min(0), [9.5, 9.5])
        again = cx.union2_closed_contours_xld(out, out)                      # pixel outlines survive a round trip
        assert np.array_equal(again["cs"][0], out["cs"][0])
        for r in (3, 8, 20):
            cx.intersection_closed_contours_xld(cx.gen_circle_contour_xld(35.2, 34.7, r, shape=(80, 80)), BIG)


def test_lost_loop_among_several_is_reported():
    b = lambda r, c, h, w: np.array([[r, c], [r, c + w], [r + h, c + w], [r + h, c], [r, c]], float)
    A = {'shape': (80, 80), 'cs': [b(2.2, 2.2, 20, 20), b(40.1, 10.1, 0.8, 20)]}
    with pytest.warns(RuntimeWarning, match='covers 0'):
        cx.union2_closed_contours_xld(A, A)
