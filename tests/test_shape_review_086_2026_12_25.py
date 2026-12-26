"""Review 086 of detect_shapes: a filled triangle stays closed; a corner that blur hides is not named at high."""
import math

import numpy as np
import pytest

import shapefeat as S
from shapescene import Scene


@pytest.mark.parametrize("vertices,blur,dark", [
    ([[61.03, 115.09], [116.98, 90.38], [101.23, 156.62]], 1.0, True),   # the tip at the bottom lost its edge
    ([[70.0, 60.0], [150.0, 75.0], [95.0, 150.0]], 0.0, False),
    ([[40.0, 100.0], [170.0, 90.0], [110.0, 120.0]], 0.5, True),          # a flat triangle with sharp tips
])
def test_a_filled_triangle_is_a_closed_polygon(vertices, blur, dark):
    lo, hi = (0.8, 0.2) if dark else (0.2, 0.8)
    a = Scene(200, 220, lo).polygon(vertices, hi).image(blur=blur)
    rows = S.detect_shapes(a)["shapes"]
    # one closed outline (a very sharp tip may keep a short arc, which makes it a profile)
    assert len(rows) == 1 and rows[0]["type"] in ("polygon", "profile") and rows[0]["closed"]
    v = np.asarray(vertices)
    e1, e2 = v[1] - v[0], v[2] - v[0]
    area = 0.5 * abs(float(e1[0] * e2[1] - e1[1] * e2[0]))
    assert rows[0]["size"]["area"] == pytest.approx(area, rel=0.02)


@pytest.mark.parametrize("corner,blur", [(4.0, 2.5), (6.0, 2.5), (6.0, 4.0), (8.0, 4.0)])
def test_a_rounded_corner_that_blur_hides_is_low(corner, blur):
    for deg in (0.0, 17.0, 61.0):
        a = Scene(200, 260, 0.2).box(130, 100, 55, 30, deg, corner, 0.8).image(blur=blur)
        r = S.detect_shapes(a)["shapes"][0]
        assert r["type"] == "rounded_rectangle" or (r["certainty"] == "low"
                                                    and "could_be_rounded_rectangle" in r["reasons"])
        assert r["size"]["length"] == pytest.approx(110.0, abs=0.6)
        assert r["size"]["width"] == pytest.approx(60.0, abs=0.6)


@pytest.mark.parametrize("blur", [0.0, 1.0, 2.5, 4.0, 6.0])
def test_a_sharp_rectangle_stays_high(blur):
    for deg in (0.0, 17.0, 33.0, 61.0):
        a = Scene(200, 260, 0.2).box(130, 100, 55, 30, deg, 0.0, 0.8).image(blur=blur)
        r = S.detect_shapes(a)["shapes"][0]
        assert (r["type"], r["certainty"]) == ("rectangle", "high")


def _stroke(h, w, pts, width, ss=4):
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


def _star(cx, cy, big, small, k, turn):
    return [[cx + (big if i % 2 == 0 else small) * math.cos(turn + math.pi * i / k - math.pi / 2),
             cy + (big if i % 2 == 0 else small) * math.sin(turn + math.pi * i / k - math.pi / 2)]
            for i in range(2 * k)]


@pytest.mark.parametrize("k,big,small,turn,width,blur", [
    (6, 74.6, 31.7, 0.503, 2.0, 1.5),
    (5, 57.8, 27.8, 1.291, 1.0, 0.0),
    (4, 73.7, 31.3, 2.11, 1.0, 0.5),
    (6, 57.9, 27.2, 0.853, 1.0, 1.5),
])
def test_a_sharp_star_drawn_in_a_thin_line_is_one_row(k, big, small, turn, width, blur):
    """The inner edge broke at the sharp tips into open pieces that came back as paths at high beside the outline."""
    a = _stroke(180, 180, _star(90, 90, big, small, k, turn), width)
    a = _blur(a, blur) if blur else a
    rows = S.detect_shapes(a)["shapes"]
    assert sum(r["certainty"] == "high" for r in rows) <= 1
    assert not [r for r in rows if r["type"] in ("path", "line", "arc")]


@pytest.mark.parametrize("w,length,deg,disc_blur,disc_r", [
    (5.33, 111.3, 155.0, 5.57, 54.2),
    (5.6, 88.9, 161.0, 3.98, 57.7),
    (5.1, 100.4, 165.4, 5.39, 66.6),
])
def test_a_narrow_bar_beside_a_blurred_disc_is_named_as_alone(w, length, deg, disc_blur, disc_r):
    """The image's median blur (the disc's) set the bar's fit tolerance, and the bar became an ellipse."""
    bar = Scene(220, 320, 0.2).box(90, 110, length / 2, w / 2, deg, 0.0, 0.8).image()
    alone = [r for r in S.detect_shapes(bar)["shapes"] if abs(r["cx"] - 90) < 4]
    a = np.maximum(bar, Scene(220, 320, 0.2).circle(240, 110, disc_r, 0.8).image(blur=disc_blur))
    rows = [r for r in S.detect_shapes(a)["shapes"] if abs(r["cx"] - 90) < 4]
    assert (rows[0]["type"], rows[0]["certainty"]) == (alone[0]["type"], alone[0]["certainty"])


@pytest.mark.parametrize("disc_blur", [3.0, 5.0])
def test_a_sharp_washer_beside_a_blurred_disc_keeps_its_diameters(disc_blur):
    sc = Scene(220, 320, 0.2).circle(90, 110, 33.0, 0.8).circle(90, 110, 26.0, 0.2)
    a = np.maximum(sc.image(blur=0.4), Scene(220, 320, 0.2).circle(240, 110, 60.0, 0.8).image(blur=disc_blur))
    d = sorted(r["size"]["diameter"] for r in S.detect_shapes(a)["shapes"] if r["type"] == "circle")
    assert d[0] == pytest.approx(52.0, abs=0.1) and d[1] == pytest.approx(66.0, abs=0.1)
    assert d[2] == pytest.approx(120.0, abs=0.1)


@pytest.mark.parametrize("half_diagonal,deg", [
    (54.14, 89.78), (62.29, 72.54), (42.78, 63.30), (43.07, 40.11), (36.44, 55.58), (63.14, 0.78), (49.50, 38.20)])
def test_a_sharp_square_is_not_taken_for_a_rounded_one(half_diagonal, deg):
    """The scatter of the fitted corner made 7 of 80 clean, sharp squares low (could_be_rounded_rectangle)."""
    v = [(100 + half_diagonal * math.cos(math.radians(deg + 90 * j)),
          100 + half_diagonal * math.sin(math.radians(deg + 90 * j))) for j in range(4)]
    rows = S.detect_shapes(Scene(200, 200, 0.85).polygon(v, 0.2).image(blur=0.7))["shapes"]
    assert [(r["type"], r["certainty"]) for r in rows] == [("rectangle", "high")]


@pytest.mark.parametrize("blur", [0.0, 0.7])
@pytest.mark.parametrize("half_length,half_width,deg,wall", [
    (50.313, 23.098, 171.83, 8.667), (49.304, 29.897, 124.59, 8.115), (60.0, 40.0, 33.0, 15.0), (55.0, 30.0, 72.5, 9.0)])
def test_a_sharp_frame_stays_high(half_length, half_width, deg, wall, blur):
    s = Scene(200, 200, 0.85).box(100, 100, half_length, half_width, deg, 0.0, 0.2)
    s.box(100, 100, half_length - wall, half_width - wall, deg, 0.0, 0.85)
    rows = S.detect_shapes(s.image(blur=blur))["shapes"]
    assert [(r["type"], r["certainty"]) for r in rows] == [("rectangle", "high")] * 2


@pytest.mark.parametrize("blur", [0.5, 1.0, 1.5])
def test_noise_does_not_make_a_sharp_rectangle_a_rounded_one(blur):
    rng = np.random.default_rng(140)
    seen = []
    for i in range(12):
        l1 = float(rng.uniform(25, 60))
        s = Scene(200, 200, 0.85).box(100, 100, l1, l1 * float(rng.uniform(0.35, 0.8)), float(rng.uniform(0, 180)), 0.0, 0.2)
        seen += [(r["type"], r["certainty"]) for r in S.detect_shapes(s.image(blur=blur, noise=0.02, seed=i))["shapes"]]
    assert seen == [("rectangle", "high")] * 12
