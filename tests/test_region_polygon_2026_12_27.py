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
    with pytest.warns(UserWarning, match="1 smaller separate part "):
        assert shoelace(rs.get_region_polygon(m)) == 16


def test_a_region_smaller_than_the_tolerance_keeps_its_pixels():
    import regions_setops
    for h, w in ((1, 1), (1, 2), (2, 1), (2, 2)):
        r = np.zeros((7, 7), bool)
        r[2:2 + h, 3:3 + w] = True
        got = regions_setops.get_region_polygon(r)
        assert sorted(map(tuple, got.tolist())) == [tuple(map(float, q)) for q in np.argwhere(r)]


@pytest.mark.parametrize("rows", [["11", "11"], ["111"], ["111", "111", "110"], ["11", "10"]])
def test_no_pixel_of_a_small_region_is_lost(rows):
    """Every pixel centre lies inside the returned polygon or on its line."""
    region = np.zeros((9, 9), bool)
    small = np.array([[c == "1" for c in row] for row in rows])
    region[3:3 + small.shape[0], 2:2 + small.shape[1]] = small
    p = rs.get_region_polygon(region)
    q = np.roll(p, -1, axis=0)
    for pixel in np.argwhere(region).astype(float):
        d, w = q - p, pixel - p
        t = np.clip((w * d).sum(1) / np.maximum((d * d).sum(1), 1e-300), 0, 1)
        on_the_line = np.hypot(*(w - t[:, None] * d).T).min() < 1e-9
        crossing = (p[:, 0] > pixel[0]) != (q[:, 0] > pixel[0])
        column = p[crossing, 1] + (pixel[0] - p[crossing, 0]) * d[crossing, 1] / d[crossing, 0]
        assert on_the_line or (column > pixel[1]).sum() % 2 == 1, pixel


def test_the_warning_counts_the_other_parts():
    region = np.zeros((20, 20), bool)
    region[2:8, 2:8] = region[12, 12] = region[16, 16] = True
    with pytest.warns(UserWarning, match="2 smaller separate parts"):
        rs.get_region_polygon(region)
