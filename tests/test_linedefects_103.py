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


# ---- several lines, bent lines, lines beside grooves ---------------------------------------------------------------
def _spot(d=5.0):
    """The score map a patch method gives: the lines, blurred wide."""
    def run(*lines):
        m = np.zeros((N, N))
        for ln in lines:
            m = np.maximum(m, (_line(**ln) < -0.3 * ln["contrast"]).astype(float))
        return _blur(m, d)
    return run


def _near(line, ln):
    """Whether the measured *line* is the painted *ln*: both ends within 6 px and the angle within 4 degrees."""
    th = math.radians(ln["angle_deg"])
    c = ln.get("centre", (N / 2, N / 2))
    h = 0.5 * ln["length"]
    p, q = ((c[0] + s * h * math.sin(th), c[1] - s * h * math.cos(th)) for s in (1, -1))
    a, b = line["ends_rc_px"]
    d = min(max(math.dist(a, p), math.dist(b, q)), max(math.dist(a, q), math.dist(b, p)))
    return d < 6 and abs((line["angle_deg"] - ln["angle_deg"] + 90) % 180 - 90) < 4


@pytest.mark.parametrize("a, b", [(20.0, 80.0), (100.0, 10.0), (45.0, 150.0)])
def test_two_lines_that_cross_are_two_lines(a, b):
    two = [dict(angle_deg=a, length=100, width=3.0, contrast=30.0),
           dict(angle_deg=b, length=110, width=3.0, contrast=30.0, centre=(92.0, 100.0))]
    r = L.line_defects(_scene(61, *two), score_map=_spot()(*two), threshold=0.1)
    assert len(r["lines"]) == 2
    for ln in two:
        g = [q for q in r["lines"] if _near(q, ln)]
        assert len(g) == 1
        assert g[0]["depth_px"] == pytest.approx(90.0, rel=0.1)
        assert "2 lines in one region" in g[0]["note"]
    assert set(np.unique(r["labels"])) == {0, 1, 2}


@pytest.mark.parametrize("apart", [7.0, 10.0, 14.0])
@pytest.mark.parametrize("angle", [0.0, 35.0, 110.0])
def test_two_lines_side_by_side_keep_their_own_depth(apart, angle):
    th = math.radians(angle)
    n = (math.cos(th), math.sin(th))
    two = [dict(angle_deg=angle, length=90, width=3.0, contrast=30.0,
                centre=(N / 2 + s * apart / 2 * n[0], N / 2 + s * apart / 2 * n[1])) for s in (-1, 1)]
    r = L.line_defects(_scene(62, *two), score_map=_spot()(*two), threshold=0.1)
    assert len(r["lines"]) == 2
    for ln in two:
        g = [q for q in r["lines"] if _near(q, ln)
             and abs((0.5 * (q["ends_rc_px"][0][0] + q["ends_rc_px"][1][0]) - ln["centre"][0]) * n[0]
                     + (0.5 * (q["ends_rc_px"][0][1] + q["ends_rc_px"][1][1]) - ln["centre"][1]) * n[1]) < 1.0]
        assert len(g) == 1
        assert g[0]["depth_px"] == pytest.approx(90.0, rel=0.2)


def test_a_line_that_leaves_the_picture_says_so():
    ln = dict(angle_deg=20.0, length=120, width=4.0, contrast=30.0, centre=(80.0, 20.0))
    g = _one(L.line_defects(_scene(63, ln), score_map=_spot()(ln), threshold=0.1))
    inside = 60 + 20.0 / math.cos(math.radians(20.0))
    assert abs(g["length_px"] - inside) < 4 and abs(g["angle_deg"] - 20.0) < 1.0
    assert "image border" in g["note"]


def test_a_strongly_bent_line_is_one_line_with_its_full_depth():
    ln = dict(angle_deg=60.0, length=120, width=3.0, contrast=30.0, bend=22.0)
    g = _one(L.line_defects(_scene(64, ln), score_map=_spot()(ln), threshold=0.1))
    assert abs(g["length_px"] - 120) < 8 and abs((g["angle_deg"] - 60 + 90) % 180 - 90) < 4
    assert g["straightness_px"] > 4


def _grooves(seed, angle=15.0):
    """Fine grooves in one direction, new ones in every picture."""
    rng = np.random.default_rng(seed)
    th = math.radians(angle)
    rr, cc = np.mgrid[0:N, 0:N]
    prof = _blur(np.tile(rng.normal(0, 1, 1600), (9, 1)), 2.0)[4]
    prof = prof / prof.std() * 6.0
    return 100 + np.interp(rr * math.cos(th) + cc * math.sin(th) + 100, np.arange(1600) / 2, prof) + rng.normal(
        0, 1, (N, N))


def test_across_grooves_the_scratch_is_read_and_not_a_groove():
    ref = L.line_reference([_grooves(700 + i) for i in range(8)])
    seen = 0
    for i, ang in enumerate((60.0, 85.0, 120.0, 150.0)):
        ln = dict(angle_deg=ang, length=80, width=3.0, contrast=25.0)
        r = L.line_defects(_grooves(800 + i) + _blur(_line(**ln)), 0.1, reference=ref)
        got = r["lines"]
        assert got, ang
        for g in got:
            # a line that is not the scratch must say that it is not settled
            assert _near(g, ln) or g["note"].startswith("not settled"), (ang, g["angle_deg"], g["note"])
        seen += any(_near(g, ln) for g in r["lines"])
    assert seen == 4


def test_the_counts_are_those_of_a_labelling_per_level():
    from scipy import ndimage
    import scratches as S
    rng = np.random.default_rng(5)
    total = 0
    for sigma in (0.0, 0.8, 2.5):
        z = ndimage.gaussian_filter(rng.normal(0, 1, (90, 130)), sigma)
        z = (z / z.std() * 2).astype(np.float32)
        ts = [0.5 + 0.25 * k for k in range(24)]
        want = []
        for t in ts:
            lab, n = ndimage.label(z > t - 1.5, np.ones((3, 3)))
            ids = np.arange(1, n + 1)
            want.append(int(((ndimage.maximum(z, lab, ids) > t) & (np.bincount(lab.ravel(), minlength=n + 1)[1:] >= 3)
                             ).sum()) if n else 0)
        got = S._count_levels(z, ts, [t - 1.5 for t in ts])
        assert got.tolist() == want
        total += sum(want)
    assert total > 100


@pytest.mark.parametrize("angle", [44.0, 130.0, 151.0])
def test_the_line_followed_does_not_cross_over_to_its_neighbour(angle):
    th = math.radians(angle)
    two = [dict(angle_deg=angle, length=100, width=3.0, contrast=40.0,
                centre=(N / 2 + s * 5 * math.cos(th), N / 2 + s * 5 * math.sin(th))) for s in (-1, 1)]
    r = L.line_defects(_scene(70, *two), score_map=_spot(9.0)(*two), threshold=0.1)
    assert len(r["lines"]) == 2
    for g in r["lines"]:
        assert abs((g["angle_deg"] - angle + 90) % 180 - 90) < 1.5 and g["straightness_px"] < 0.8
        assert g["length_px"] == pytest.approx(100, abs=5)


def test_a_line_that_meets_a_stronger_one_ends_where_it_shows_itself():
    strong = dict(angle_deg=38.0, length=100, width=3.0, contrast=60.0)
    c, s = math.cos(math.radians(63.0)), math.sin(math.radians(63.0))
    weak = dict(angle_deg=63.0, length=60, width=2.5, contrast=20.0, centre=(N / 2 + 38 * s, N / 2 - 38 * c))
    r = L.line_defects(_scene(71, strong, weak), score_map=_spot()(strong, weak), threshold=0.1)
    g = [q for q in r["lines"] if abs(q["angle_deg"] - 63.0) < 3]
    assert len(g) == 1 and g[0]["length_px"] == pytest.approx(60, abs=6)


def test_two_readings_of_one_bent_line_are_joined_where_they_overlap():
    t = np.radians(np.arange(0, 60, 0.5))
    arc = np.stack([150 - 110 * np.sin(t), 20 + 110 * np.cos(t)], 1)       # 115 px long

    def reading(a, b):                                                     # steps a..b of the arc, as _measure keeps it
        p = arc[a:b]
        u = (p[-1] - p[0]) / np.hypot(*(p[-1] - p[0]))
        n = np.array([-u[1], u[0]])
        ts = np.arange(0.0, np.hypot(*(p[-1] - p[0])))
        off = np.interp(ts, (p - p[0]) @ u, (p - p[0]) @ n)
        return {"path": (ts, off), "steps": (0, ts.size - 1), "frame": (p[0], u, n)}
    assert L._bent(reading(0, 70), reading(50, 120)) is not None
    assert L._bent(reading(0, 40), reading(80, 120)) is None                # a hole of 38 px between them
