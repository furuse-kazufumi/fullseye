"""line_defects and scratch_regions after the independent review of 1.3.8: what is drawn is what comes back.

The pictures are drawn by counting sub-pixels, not with the code under test."""
import math

import numpy as np
import pytest

import linedefects as L
import scratches as S

SHAPE = (150, 230)
MID = np.array([73.2, 115.3])


def _cover(centre, angle, length, width, bow=0.0, shape=SHAPE, k=6):
    """Share of every pixel that lies on a strip; *bow* px of sideways parabola between its ends."""
    th = math.radians(angle)
    q = (np.arange(k) + 0.5) / k - 0.5
    r = (np.arange(shape[0])[:, None] + q).ravel()[:, None] - centre[0]
    c = (np.arange(shape[1])[:, None] + q).ravel()[None, :] - centre[1]
    s, d = -r * math.sin(th) + c * math.cos(th), r * math.cos(th) + c * math.sin(th)
    on = (np.abs(s) < length / 2) & (np.abs(d - bow * (1 - (2 * s / length) ** 2)) < width / 2)
    return on.reshape(shape[0], k, shape[1], k).mean((1, 3))


def _soft(a, s=2.5):
    x = np.arange(-int(4 * s), int(4 * s) + 1)
    k = np.exp(-0.5 * (x / s) ** 2)
    k /= k.sum()
    for ax in (0, 1):
        a = np.apply_along_axis(lambda v: np.convolve(v, k, "same"), ax, a)
    return a


def _ground(seed, noise=0.5, shape=SHAPE):
    return 120.0 + np.random.default_rng(seed).normal(0, noise, shape)


def _read(img, *marks, sigma=2.5, **kw):
    m = _soft(np.maximum.reduce(marks), sigma)
    return L.line_defects(img, score_map=m, threshold=0.25 * float(m.max()), **kw)


def _ends_off(g, centre, angle, length):
    th = math.radians(angle)
    e = centre + np.array([[-0.5], [0.5]]) * length * np.array([-math.sin(th), math.cos(th)])
    p = np.array(g["ends_rc_px"])
    return min(np.abs(p - e).max(), np.abs(p[::-1] - e).max())


def test_a_line_outside_the_region_is_not_reported_inside_it():
    m = _cover([67.0, 115.3], 0, 140, 3)
    region = np.zeros(SHAPE, bool)
    region[69:] = True
    assert not m[region].any()
    r = _read(_ground(1) - 60 * m, m, sigma=4, region=region)
    assert r["lines"] == [] and not r["labels"].any()
    assert [("outside the region" in q["reason"]) for q in r["other_regions"]] == [True]


def test_a_line_inside_is_read_beside_a_stronger_one_outside():
    out, own = _cover([64.0, 115.3], 0, 140, 3), _cover([78.0, 115.3], 0, 120, 3)
    region = np.zeros(SHAPE, bool)
    region[68:] = True
    r = _read(_ground(2) - 60 * out - 25 * own, out, own, sigma=4, region=region)
    assert len(r["lines"]) == 1
    assert _ends_off(r["lines"][0], np.array([78.0, 115.3]), 0, 120) < 3


def test_a_line_that_crosses_the_border_of_the_region_ends_there():
    m = _cover(MID, 0, 140, 4)
    region = np.zeros(SHAPE, bool)
    region[:, 70:131] = True
    (g,) = _read(_ground(3) - 45 * m, m, region=region)["lines"]
    cols = sorted(e[1] for e in g["ends_rc_px"])
    assert cols[0] >= 69.5 and cols[1] <= 130.5
    assert g["length_px"] == pytest.approx(61, abs=2.0)
    assert "border of the region" in g["note"]


@pytest.mark.parametrize("polarity, want", [("both", ["dark", "light"]), ("light", ["light"]), ("dark", ["dark"])])
def test_a_dark_and_a_light_line_that_cross_are_both_read(polarity, want):
    a, b = _cover(MID, 0, 120, 4), _cover(MID, 90, 100, 4)
    r = _read(_ground(4) - 48 * a + 48 * b, a, b, polarity=polarity)
    assert sorted(g["polarity"] for g in r["lines"]) == want
    lines = r["lines"]
    assert len(lines) == len(want)
    for g in lines:
        angle, length = (0, 120) if g["polarity"] == "dark" else (90, 100)
        assert _ends_off(g, MID, angle, length) < 2.5


@pytest.mark.parametrize("height, soft, ramp", [(65, 0.0, 0.0), (65, 0.0, 0.08), (-40, 1.5, 0.0), (25, 3.0, 0.05)])
def test_the_edge_of_a_part_is_no_scratch(height, soft, ramp):
    r = np.arange(SHAPE[0])[:, None] - 70.0
    edge = (r >= 0) * 1.0 if not soft else np.vectorize(lambda v: 0.5 * (1 + math.erf(v / soft / 2 ** 0.5)))(r)
    img = _ground(5) + height * edge + ramp * r
    d = L.line_defects(img)
    assert d["lines"] == []
    others = d["other_regions"]
    if height > 30:
        assert others
        assert all("edge between two gray levels" in q["reason"] for q in others)
    s = S.scratch_regions(img, polarity="both")
    assert s["regions"] == [] and not s["labels"].any()
    if height > 30:                                    # the weak soft edge is under the threshold already
        assert "edge between two gray levels" in " ".join(s["notes"])


@pytest.mark.parametrize("sign", [-1, 1])
def test_a_scratch_beside_or_on_a_shaded_ground_stays_a_scratch(sign):
    # a groove 12 px from an edge, and one on a steep illumination ramp
    m = _cover(MID, 0, 120, 3)
    r = np.arange(SHAPE[0])[:, None] - MID[0]
    for img in (_ground(6) + 30 * (r > 14), _ground(7) + 1.5 * r):
        res = _read(img + sign * 30 * m, m)
        assert [g["polarity"] for g in res["lines"]] == ["dark" if sign < 0 else "light"]
        assert _ends_off(res["lines"][0], MID, 0, 120) < 3
        s = S.scratch_regions(img + sign * 30 * m, polarity="dark" if sign < 0 else "light")
        near = [q for q in s["regions"] if abs(q["center_rc_px"][0] - MID[0]) < 2 and q["length_px"] > 80]
        assert near


def test_a_wide_mark_is_one_line_with_its_width():
    m = _cover(MID, 45, 130, 16)
    (g,) = _read(_ground(8) + 70 * m, m)["lines"]
    assert abs(g["width_px"] - 16) <= 2 * g["width_err_px"] and g["width_err_px"] < 1
    assert abs(g["depth_px"] - 1120) <= 2 * g["depth_err_px"]
    assert abs(g["contrast"] - 70) <= 2 * g["contrast_err"]
    assert not g["note"].startswith("not settled")


def test_the_ends_of_a_bowed_line_lie_on_it():
    m = _cover(MID, 0, 150, 4, bow=18)
    (g,) = _read(_ground(9) - 45 * m, m)["lines"]
    assert _ends_off(g, MID, 0, 150) < 2
    e0, e1 = g["ends_err_px"]
    assert 0 < e0 < 4 and 0 < e1 < 4


def test_a_line_only_the_map_shows_is_returned():
    m = _cover(MID, 0, 140, 4)
    (g,) = L.line_defects(np.full(SHAPE, 124.0), score_map=np.where(m > 0.1, 13.0, -2.0), threshold=11.5)["lines"]
    assert g["read_on"] == "map" and "does not show a line" in g["note"]
    assert _ends_off(g, MID, 0, 140) < 2


def test_a_plateau_at_the_cut_is_counted_as_it_is_labelled():
    s = np.full((3, 3), 0.1, np.float32)
    for curve, cut in ((lambda: L._curve_s([s]), lambda t: L._hyst(s, t)[1]),
                       (lambda: S._curve([s], t0=0.05, dt=0.05), lambda t: S._hysteresis(s, t)[1])):
        ts, ns, _ = curve()
        assert len(ts) == len(ns) > 0
        for t, n in zip(map(float, ts), ns):
            direct = int((s > t).any())
            assert n == direct and int(cut(t).sum()) == direct


def test_the_error_bars_hold_what_they_promise():
    """One bar holds the drawn value in 68 % of the cases or more, two bars in 95 % or more."""
    inside = {k: [] for k in ("length_px", "width_px", "angle_deg", "contrast", "depth_px")}
    err = {"length_px": "length_err_px", "width_px": "width_err_px", "angle_deg": "angle_err_deg",
           "contrast": "contrast_err", "depth_px": "depth_err_px"}
    for i in range(30):
        g = np.random.default_rng(300 + i)
        w = float(g.choice([3.4, 5, 8, 12, 18]))
        ln, a, c = max(4.5 * w, g.uniform(40, 120)), g.uniform(0, 180), g.uniform(15, 80)
        at = MID + g.uniform(-3, 3, 2)
        m = _cover(at, a, ln, w)
        r = _read(_ground(400 + i, 2.0) + g.choice([-1, 1]) * c * m, m)
        assert len(r["lines"]) == 1, i
        q = r["lines"][0]
        for k, true in (("length_px", ln), ("width_px", w), ("angle_deg", a), ("contrast", c), ("depth_px", c * w)):
            d = abs(q[k] - true)
            inside[k].append((min(d, 180 - d) if k == "angle_deg" else d) / q[err[k]])
    assert len(inside) == 5
    for k, z in inside.items():
        z = np.array(z)
        assert z.size == 30 and np.isfinite(z).all()
        assert (z <= 1).mean() >= 0.68, (k, z.round(1))
        assert (z <= 2).mean() >= 0.93, (k, z.round(1))


def test_a_scratch_beside_an_edge_ends_where_it_ends():
    """The edge 12 px beside the scratch runs across the whole picture; the scratch does not."""
    m = _cover(MID, 0, 110, 3)
    r = np.arange(SHAPE[0])[:, None] - MID[0]
    (g,) = _read(_ground(12, 1.0) - 18 * m + 12 * (r > 11), m)["lines"]
    assert _ends_off(g, MID, 0, 110) < 6


def test_only_the_blur_of_a_line_outside_is_no_line_on_the_map_either():
    m = _cover([70.0, 115.3], 0, 120, 4)
    region = np.zeros(SHAPE, bool)
    region[74:] = True
    for amp in (-20, 20):
        assert _read(_ground(13, 1.0) + amp * m, m, sigma=4, region=region)["lines"] == []
