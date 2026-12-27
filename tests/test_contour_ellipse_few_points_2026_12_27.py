# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Truth: area moments of a rectangle, half sides a>=b: Ra=2a/sqrt3, Rb=2b/sqrt3, axis = long side."""
import numpy as np, pytest
pytest.importorskip('cv2')
import backends_auto as B, contours_xld as C
S = {s['halcon']: s['params'] for s in B.load_specs()}



def call(k, c):
    return B._sh_xld(S[k])(c, 0.5, 0.5)



def test_rectangles():
    g = np.random.default_rng(1)
    for _ in range(100):
        a = g.uniform(5, 60)
        b = a * g.uniform(0.05, 0.95)
        p = g.uniform(-1.5, 1.5)
        c = C.gen_rectangle2_contour_xld(90, 90, p, a, b)
        ra, rb, phi = call('elliptic_axis_xld', c)
        assert np.allclose([ra, rb], [2 * a / 3 ** 0.5, 2 * b / 3 ** 0.5], rtol=0.0001) and abs((phi + p + np.pi / 2) % np.pi - np.pi / 2) < 0.001 and (-np.pi / 2 < phi <= np.pi / 2)
        assert abs((call('orientation_xld', c) * np.pi + p + np.pi / 2) % np.pi - np.pi / 2) < 0.001



def test_vertical_long_side_and_reversed_order():
    c = C.gen_rectangle2_contour_xld(90, 90, np.pi / 2, 40, 10)
    r = {'shape': (9, 9), 'cs': [c['cs'][0][::-1]]}
    for v in (c, r):
        assert np.allclose(np.abs(call('elliptic_axis_xld', v)), [40 * 2 / 3 ** 0.5, 10 * 2 / 3 ** 0.5, np.pi / 2], atol=0.001)



def test_no_area_is_refused():
    with pytest.raises(ValueError):
        call('elliptic_axis_xld', {'shape': (9, 9), 'cs': [np.array([[0, 0], [1, 1], [2, 2], [3, 3], [0, 0.0]])]})



def test_five_distinct_points_still_fit():
    assert np.allclose(call('elliptic_axis_xld', C.gen_ellipse_contour_xld(60, 60, 0.3, 40, 15, n=6)), [40, 15, -0.3], atol=0.01)
