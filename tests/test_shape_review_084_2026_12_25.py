"""Review 084 of detect_shapes: a sharp bar beside a blurred part, thin outlines of a D and a star."""
import math

import numpy as np
import pytest

import shapefeat as S
from shapescene import Scene


def _stroke(h, w, pts, width, ss=4):
    """A closed polyline drawn as a dark stroke of *width* px on a bright ground (area-weighted)."""
    yy, xx = np.mgrid[0:h * ss, 0:w * ss] / ss + 0.5 / ss
    d = np.full(yy.shape, np.inf)
    p = np.asarray(pts, float)
    for a, b in zip(p, np.roll(p, -1, 0)):
        ab = b - a
        t = np.clip(((xx - a[0]) * ab[0] + (yy - a[1]) * ab[1]) / float(ab @ ab), 0.0, 1.0)
        d = np.minimum(d, np.hypot(xx - a[0] - t * ab[0], yy - a[1] - t * ab[1]))
    return 1.0 - (d <= width / 2).astype(float).reshape(h, ss, w, ss).mean((1, 3))


def _blur(a, s):
    r = int(4 * s + 1)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / s) ** 2)
    k /= k.sum()
    for axis in (0, 1):
        a = np.apply_along_axis(lambda q: np.convolve(np.pad(q, r, "edge"), k, "valid"), axis, a)
    return a


@pytest.mark.parametrize("blur", [2.5, 4.0, 6.0])
def test_a_sharp_bar_beside_a_blurred_disc_keeps_its_width(blur):
    """The 120 x 6 bar was a line without a width next to the disc (the disc's blur judged the bar's edges)."""
    bar = Scene(220, 320, 0.2).box(90, 110, 60, 3, 0.0, 0.0, 0.8).image()
    alone = [r for r in S.detect_shapes(bar)["shapes"] if abs(r["cx"] - 90) < 3]
    a = np.maximum(bar, Scene(220, 320, 0.2).circle(240, 110, 60, 0.8).image(blur=blur))
    rows = [r for r in S.detect_shapes(a)["shapes"] if abs(r["cx"] - 90) < 3]
    assert len(rows) == 1 and rows[0]["type"] == "rectangle"
    assert (rows[0]["certainty"], rows[0]["reasons"]) == (alone[0]["certainty"], alone[0]["reasons"])
    assert rows[0]["size"]["width"] == pytest.approx(6.0, abs=0.1)
    assert rows[0]["size"]["length"] == pytest.approx(120.0, abs=0.2)


def _d_outline(cx, cy, r, turn):
    th = np.linspace(-math.pi / 2, math.pi / 2, 120)
    p = np.c_[r * np.cos(th) - r / 2, r * np.sin(th)]
    c, s = math.cos(turn), math.sin(turn)
    return p @ np.array([[c, -s], [s, c]]).T + [cx, cy]


@pytest.mark.parametrize("width,blur,turn", [(1.0, 0.0, 0.0), (2.0, 0.7, 0.5), (1.0, 1.5, 2.0), (2.0, 0.0, 4.0)])
def test_the_thin_outline_of_a_d_is_one_row(width, blur, turn):
    r = 40.0
    a = _stroke(170, 170, _d_outline(85, 85, r, turn), width)
    a = _blur(a, blur) if blur else a
    rows = S.detect_shapes(a)["shapes"]
    assert len(rows) == 1 and rows[0]["type"] == "profile"
    assert rows[0]["size"]["area"] == pytest.approx(0.5 * math.pi * r * r, rel=0.02)


def _star(cx, cy, big, small, k, turn):
    return [[cx + (big if i % 2 == 0 else small) * math.cos(turn + math.pi * i / k - math.pi / 2),
             cy + (big if i % 2 == 0 else small) * math.sin(turn + math.pi * i / k - math.pi / 2)]
            for i in range(2 * k)]


@pytest.mark.parametrize("big,small,k,turn,width,blur", [
    (42.2297, 29.1853, 4, 1.47302, 2.0, 1.5),  # two profiles at high before
    (50.1347, 25.9383, 6, 1.86668, 1.0, 0.7),  # a profile and a polygon at high before
    (41.2, 16.5, 6, 1.2693, 1.0, 1.5),        # sharp tips: the inner edge falls short of them
    (69.7, 31.3, 6, 1.9243, 2.0, 0.7),
    (64.1, 42.1, 4, 0.3, 1.0, 1.5),
    (60.0, 30.0, 5, 0.0, 1.0, 0.0),
])
def test_the_thin_outline_of_a_star_is_not_two_rows_at_high(big, small, k, turn, width, blur):
    a = _stroke(170, 170, _star(85, 85, big, small, k, turn), width)
    a = _blur(a, blur) if blur else a
    rows = S.detect_shapes(a)["shapes"]
    closed_high = [r for r in rows if r["type"] in ("polygon", "profile") and r["certainty"] == "high"]
    assert len(closed_high) <= 1
