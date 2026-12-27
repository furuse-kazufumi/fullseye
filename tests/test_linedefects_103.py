"""line_defects: lines taken out of an anomaly map and measured again in the image, each measure with its error."""
import math

import numpy as np
import pytest

import linedefects as L

N = 192


def _blur(a, s=0.7):
    r = int(math.ceil(3 * s))
    x = np.arange(-r, r + 1)
    k = np.exp(-0.5 * (x / s) ** 2)
    k /= k.sum()
    a = np.apply_along_axis(lambda v: np.convolve(np.pad(v, r, mode="edge"), k, "valid"), 0, a)
    return np.apply_along_axis(lambda v: np.convolve(np.pad(v, r, mode="edge"), k, "valid"), 1, a)


def _line(angle_deg, length, width, contrast, centre=(N / 2, N / 2), bend=0.0, gap=None):
    """A dark line; angle counter-clockwise from +col, rows down; *bend* px of sideways bow at the middle; *gap* =
    (start, end) along the line, from its middle, left out."""
    th = math.radians(angle_deg)
    t = np.array([-math.sin(th), math.cos(th)])
    rr, cc = np.mgrid[0:N, 0:N].astype(float)
    pr, pc = rr - centre[0], cc - centre[1]
    s = pr * t[0] + pc * t[1]
    d = -pr * t[1] + pc * t[0]
    d = np.abs(d - bend * (1 - (2 * s / length) ** 2))
    cover = np.clip(width / 2 - d + 0.5, 0, 1) if width >= 1 else np.clip(1 - d, 0, 1) * width
    cover = cover * np.clip(length / 2 - np.abs(s) + 0.5, 0, 1)
    if gap is not None:
        cover = cover * ~((s >= gap[0]) & (s <= gap[1]))
    return -contrast * cover


def _scene(seed, *lines):
    rng = np.random.default_rng(seed)
    img = np.full((N, N), 100.0)
    for ln in lines:
        img = img + _line(**ln)
    return _blur(img) + rng.normal(0, 1, (N, N))


def _one(res):
    assert len(res["lines"]) == 1, (len(res["lines"]), len(res["other_regions"]))
    return res["lines"][0]


@pytest.mark.parametrize("angle, length, width", [(30.0, 100, 2.0), (120.0, 60, 4.0), (75.0, 90, 6.0)])
def test_a_line_is_measured_in_the_image(angle, length, width):
    g = _one(L.line_defects(_scene(21, dict(angle_deg=angle, length=length, width=width, contrast=6.0)), 0.1))
    assert abs(g["length_px"] - length) <= 2 * g["length_err_px"]
    assert abs((g["angle_deg"] - angle + 90) % 180 - 90) < 1.0
    assert abs(g["width_px"] - math.hypot(width, 1.5)) < 1.0         # the width includes the 0.7 px blur
    assert g["continuity"] == 1.0 and g["gaps"] == 0 and g["straightness_px"] < 0.8
    (r0, c0), (r1, c1) = g["ends_rc_px"]
    assert abs(math.hypot(r1 - r0, c1 - c0) - length) < 4


@pytest.mark.parametrize("width", [2.0, 3.0, 6.0, 12.0])
@pytest.mark.parametrize("contrast", [20.0, -20.0, 80.0, -80.0])
def test_depth_and_width_on_an_uneven_background(width, contrast):
    rr = np.arange(N)
    img = _scene(int(width * 7) + int(abs(contrast)), dict(angle_deg=33.0, length=100, width=width,
                                                            contrast=contrast))
    img = img + 15.0 * np.sin(rr[:, None] / 40.0) + 0.1 * rr[None, :]            # shading and a slope
    kw = {"widths_px": (1.0, 3.0, width), "background_px": 2 * width} if width > 3 else {}
    g = _one(L.line_defects(img, 0.1, **kw))
    assert g["polarity"] == ("dark" if contrast > 0 else "light")
    assert abs(g["depth_px"] / (width * abs(contrast)) - 1) <= 0.15
    assert abs(g["width_px"] / math.hypot(width, 1.5) - 1) <= 0.15 if width >= 3 else g["width_px"] > 0
    assert abs(g["length_px"] - 100) <= 2 * g["length_err_px"]


def test_a_thick_crack():
    img = _scene(22, dict(angle_deg=40.0, length=120, width=9.0, contrast=8.0))
    g = _one(L.line_defects(img, 0.1, widths_px=(1.0, 3.0, 9.0), background_px=16.0))
    assert abs(g["width_px"] - 9.0) < 1.0 and abs(g["length_px"] - 120) <= 2 * g["length_err_px"]


def test_a_broken_and_a_bent_line():
    broken = _one(L.line_defects(_scene(23, dict(angle_deg=20.0, length=120, width=3.0, contrast=6.0,
                                                 gap=(5.0, 11.0))), 0.1))
    assert broken["gaps"] == 1 and 0.85 < broken["continuity"] < 0.98
    straight = _one(L.line_defects(_scene(24, dict(angle_deg=20.0, length=120, width=3.0, contrast=6.0)), 0.1))
    bent = _one(L.line_defects(_scene(24, dict(angle_deg=20.0, length=120, width=3.0, contrast=6.0, bend=4.0)), 0.1))
    assert bent["straightness_px"] > 2 * straight["straightness_px"] and bent["straightness_px"] > 0.8


def test_any_score_map_with_its_threshold():
    img = _scene(25, dict(angle_deg=60.0, length=100, width=3.0, contrast=5.0))
    truth = _line(60.0, 100, 3.0, -1.0) > 0
    rr = np.arange(N)
    k = np.exp(-0.5 * ((rr[:, None] - rr[None, :]) / 4.0) ** 2)
    smooth = k @ truth.astype(float) @ k.T                 # a map that blurs the line, like a patch map
    g = _one(L.line_defects(img, score_map=smooth, threshold=0.5 * smooth.max()))
    assert abs(g["length_px"] - 100) <= 2 * g["length_err_px"]   # read again: longer than the cut of the map


def test_a_spot_is_not_a_line():
    img = _scene(26)
    rr, cc = np.mgrid[0:N, 0:N]
    img -= 30.0 * np.exp(-((rr - 90) ** 2 + (cc - 70) ** 2) / (2 * 3.0 ** 2))
    m = np.exp(-((rr - 90) ** 2 + (cc - 70) ** 2) / (2 * 5.0 ** 2))
    res = L.line_defects(img, score_map=m, threshold=0.3)
    assert res["lines"] == [] and len(res["other_regions"]) == 1 and res["notes"]


def test_good_images_two_maps_one_false_count():
    goods = [_scene(40 + i) for i in range(4)]
    ref = L.line_reference(goods)
    found = sum(len(L.line_defects(_scene(50 + i), 0.1, reference=ref)["lines"]) for i in range(4))
    assert found <= 2
    g = _one(L.line_defects(_scene(27, dict(angle_deg=150.0, length=90, width=2.0, contrast=5.0)), 0.1,
                            reference=ref))
    assert abs(g["length_px"] - 90) <= 2 * g["length_err_px"] and g["expected_false"] < 0.1
    with pytest.raises(ValueError, match="other settings"):
        L.line_defects(goods[0], 0.1, reference=ref, segments=6)


def test_a_region_limits_where_lines_are_looked_for():
    img = _scene(28, dict(angle_deg=30.0, length=100, width=2.0, contrast=6.0))
    away = np.zeros((N, N), bool)
    away[:, :20] = True
    assert L.line_defects(img, 0.1, region=away)["lines"] == []
    assert len(L.line_defects(img, 0.1, region=~away)["lines"]) == 1


def test_polarity():
    img = _scene(29, dict(angle_deg=30.0, length=100, width=2.0, contrast=6.0))
    assert L.line_defects(img, 0.1, polarity="light")["lines"] == []
    assert _one(L.line_defects(img, 0.1, polarity="dark"))["polarity"] == "dark"


@pytest.mark.parametrize("kw", [
    {"score_map": np.zeros((N, N))},
    {"threshold": 1.0},
    {"score_map": np.zeros((N, N)), "threshold": 1.0, "reference": [np.zeros((N, N))] * 3},
    {"score_map": np.zeros((10, 10)), "threshold": 1.0},
    {"region": np.zeros((N, N), bool)},
    {"region": np.ones((N, N))},
    {"polarity": "grey"},
    {"max_width_px": 1.0},
    {"false_per_image": 0},
    {"min_length_px": 1},
])
def test_refusals(kw):
    with pytest.raises(ValueError):
        L.line_defects(_scene(30), **{"false_per_image": 0.1, **kw})


def test_a_reference_needs_three_good_images():
    with pytest.raises(ValueError, match="3 or more"):
        L.line_reference([_scene(31), _scene(32)])
