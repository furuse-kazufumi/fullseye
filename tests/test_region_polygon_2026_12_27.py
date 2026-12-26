"""Truth: areas by hand; and every outline pixel lies within the tolerance of the polygon."""
import numpy as np
import pytest
import regions_setops as rs


def shoelace(p):
    return abs(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - p[:, 1] * np.roll(p[:, 0], -1))) / 2


def distance(q, p):                                         # of points q to the closed polygon p
    a, d = p[None], (np.roll(p, -1, 0) - p)[None]
    t = np.clip(((q[:, None] - a) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-30), 0, 1)
    return np.hypot(*np.moveaxis(q[:, None] - a - t[..., None] * d, -1, 0)).min(1)


def test_square_has_its_four_corners():
    m = np.zeros((30, 40), bool); m[5:25, 8:20] = True
    p = rs.get_region_polygon(m)
    assert sorted(map(tuple, p)) == [(5, 8), (5, 19), (24, 8), (24, 19)]


def test_u_shape_area():
    m = np.zeros((40, 40), bool); m[5:35, 5:35] = True; m[5:25, 15:25] = False
    # through the pixel centres: 29 x 29 minus the notch between columns 14 and 25 down to row 25;
    # the outline takes the two inner corners diagonally
    assert shoelace(rs.get_region_polygon(m, 0.5)) == pytest.approx(29 * 29 - 11 * 20, abs=2)


def test_tolerance_is_kept_and_has_an_effect():
    y, x = np.mgrid[:80, :80]
    m = (y - 40) ** 2 + (x - 38) ** 2 <= 30 ** 2
    edge = m & ~(np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1))
    n = []
    for tol in (0.5, 1.5, 5.0):
        p = rs.get_region_polygon(m, tol); n.append(len(p))
        assert distance(np.argwhere(edge).astype(float), p).max() <= tol + 1e-9
    assert n[0] > n[1] > n[2] >= 4


def test_degenerate_and_several_parts():
    m = np.zeros((20, 20), bool)
    assert rs.get_region_polygon(m).shape == (0, 2)
    m[3, 4] = True
    assert rs.get_region_polygon(m).tolist() == [[3, 4]]
    m[10:15, 10:15] = True
    with pytest.warns(RuntimeWarning, match="2 separate parts"):
        assert shoelace(rs.get_region_polygon(m)) == 16


def test_a_region_smaller_than_the_tolerance_keeps_its_pixels():
    import regions_setops
    for h, w in ((1, 1), (1, 2), (2, 1), (2, 2)):
        r = np.zeros((7, 7), bool)
        r[2:2 + h, 3:3 + w] = True
        got = regions_setops.get_region_polygon(r)
        assert sorted(map(tuple, got.tolist())) == [tuple(map(float, q)) for q in np.argwhere(r)]
