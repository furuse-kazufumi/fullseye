"""detect_shapes after the review of round 127: thin outlines of squares and polygons, and edges judged by their own
blur (R127 IMAGEOPS-01, -02, -03, -04, IMAGEOPS-MISSED-1)."""
import math

import numpy as np
import pytest

import shapefeat as SF


def _poly(H, W, pts, lw=1, ss=4):
    from PIL import Image, ImageDraw
    im = Image.new("L", (W * ss, H * ss), 255)
    ImageDraw.Draw(im).polygon([(x * ss, y * ss) for x, y in pts], outline=0, width=int(lw * ss))
    return np.asarray(im.resize((W, H), Image.BOX), float) / 255.0


def _stroke(H, W, pts, lw=1.0, ss=4):
    """A line of width *lw* centred on the closed polygon *pts*, anti-aliased."""
    y, x = (np.mgrid[0:H * ss, 0:W * ss] + 0.5) / ss
    P = np.asarray(pts, float)
    d = np.full(x.shape, np.inf)
    for p, q in zip(P, np.roll(P, -1, 0)):
        ab = q - p
        t = np.clip(((x - p[0]) * ab[0] + (y - p[1]) * ab[1]) / (ab @ ab), 0, 1)
        d = np.minimum(d, np.hypot(x - p[0] - t * ab[0], y - p[1] - t * ab[1]))
    return 1.0 - (d <= lw / 2.0).astype(float).reshape(H, ss, W, ss).mean((1, 3))


def _ring(H, W, cx, cy, ro, ri, ss=4):
    y, x = (np.mgrid[0:H * ss, 0:W * ss] + 0.5) / ss
    r = np.hypot(x - cx, y - cy)
    return 1.0 - ((r <= ro) & (r >= ri)).astype(float).reshape(H, ss, W, ss).mean((1, 3))


def _blur(a, s):
    k = int(4 * s) + 1
    x = np.arange(-k, k + 1)
    g = np.exp(-x * x / (2.0 * s * s))
    g /= g.sum()
    a = np.apply_along_axis(lambda r: np.convolve(np.pad(r, k, mode="edge"), g, "valid"), 1, a)
    return np.apply_along_axis(lambda r: np.convolve(np.pad(r, k, mode="edge"), g, "valid"), 0, a)


def _high(r):
    return [s for s in r["shapes"] if s["certainty"] == "high"]


def test_the_thin_outline_of_a_square_is_one_shape():
    """R127 IMAGEOPS-01: 32.95 and 27.05, both high (the two fits were 90 degrees apart)."""
    a = np.ones((90, 90))
    a[30:61, 30:61] = 0
    a[31:60, 31:60] = 1
    rows = SF.detect_shapes(a)["shapes"]
    assert len(rows) == 1 and rows[0]["type"] == "rectangle"
    assert rows[0]["size"]["length"] == pytest.approx(30.0, abs=0.3) and rows[0]["size"]["width"] == pytest.approx(30.0, abs=0.3)


@pytest.mark.parametrize("n", [3, 6, 8])
def test_the_thin_outline_of_a_regular_polygon_is_one_shape(n):
    """R127 IMAGEOPS-02: triangles, hexagons and octagons always gave two polygons at high."""
    P = [(150 + 60 * math.cos(2 * math.pi * k / n + 0.3), 120 + 60 * math.sin(2 * math.pi * k / n + 0.3)) for k in range(n)]
    rows = SF.detect_shapes(_poly(240, 300, P))["shapes"]
    assert len(rows) == 1 and rows[0]["type"] == "polygon" and rows[0]["n_sides"] == n
    V = np.array(rows[0]["vertices"])
    assert np.hypot(*(V - V.mean(0)).T) == pytest.approx(60.0, abs=1.0)


def test_the_thin_outline_of_an_l_is_one_shape_of_its_size():
    """R127 IMAGEOPS-MISSED-1: an L of 100 x 120 came back as 97 x 117 and 103 x 123, both high."""
    L = [(60, 40), (160, 40), (160, 80), (100, 80), (100, 160), (60, 160)]
    rows = SF.detect_shapes(_stroke(200, 220, L))["shapes"]
    assert len(rows) == 1
    assert rows[0]["size"]["extent_x"] == pytest.approx(100.0, abs=0.6)
    assert rows[0]["size"]["extent_y"] == pytest.approx(120.0, abs=0.6)
    assert rows[0]["size"]["area"] == pytest.approx(7200.0, rel=0.01)


def test_a_sharp_washer_keeps_both_diameters_beside_a_soft_disc():
    """R127 IMAGEOPS-03: the soft neighbour set the blur, and the washer became one centre circle of 62.4 at low."""
    washer = _ring(300, 500, 120, 150, 35, 27)
    img = np.minimum(washer, _blur(_ring(300, 500, 350, 150, 90, 0), 3.0))
    circ = sorted(2 * s["r"] for s in SF.detect_shapes(img)["shapes"] if s["type"] == "circle" and abs(s["cx"] - 120) < 2)
    assert circ == [pytest.approx(54.0, abs=1.0), pytest.approx(70.0, abs=1.0)]


def test_a_thin_blurred_circle_beside_a_sharp_box_is_not_two_circles_at_high():
    """R127 IMAGEOPS-04: 104.75 and 95.08, both high (the sharp box set the blur)."""
    y, x = np.mgrid[0:260, 0:420]
    th = _blur(1.0 - np.clip(1.0 - np.abs(np.hypot(x - 110, y - 130) - 45.0), 0, 1), 2.0)
    box = np.ones((260, 420))
    box[40:220, 230:400] = 0
    rows = [s for s in _high(SF.detect_shapes(np.minimum(th, box))) if abs(s["cx"] - 110) < 3]
    assert len(rows) <= 1


def test_a_frame_with_a_wide_wall_stays_two_boxes():
    a = np.ones((200, 200))
    a[40:160, 40:160] = 0
    a[47:153, 47:153] = 1
    rows = [s for s in SF.detect_shapes(a)["shapes"] if s["type"] in ("rectangle", "rounded_rectangle")]
    assert sorted(round(s["size"]["length"]) for s in rows) == [106, 120]


def test_short_sides_at_corners_become_the_corner():
    V = SF._sharp_corners([(0, 0), (10, 0), (11, 1), (11, 10), (0, 10)], 2.5)
    assert np.allclose(V, [(0, 0), (11, 0), (11, 10), (0, 10)])
