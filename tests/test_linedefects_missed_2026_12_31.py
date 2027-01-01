"""line_defects, scratch_regions with search="thorough": a mark of the other polarity or the edge of a part does not hide a scratch."""
import functools
import math

import numpy as np
import pytest

import linedefects as L0
import scratches as S0


class _Thorough:
    """The two ops as these tests call them: with search="thorough"."""

    def __init__(self, **ops):
        for name, op in ops.items():
            setattr(self, name, functools.partial(op, search="thorough"))


L, S = _Thorough(line_defects=L0.line_defects), _Thorough(scratch_regions=S0.scratch_regions)

H, W = 180, 200
Y, X = np.mgrid[:H, :W].astype(float)


def _bar(cx, cy, length, width, deg):
    """A bar, each pixel the mean of 5 x 5 points."""
    out, t, o = np.zeros((H, W)), np.deg2rad(deg), (np.arange(5) - 2) / 5
    for i in o:
        for j in o:
            u = (X + i - cx) * np.cos(t) + (Y + j - cy) * np.sin(t)
            v = -(X + i - cx) * np.sin(t) + (Y + j - cy) * np.cos(t)
            out += ((abs(u) <= length / 2) & (abs(v) <= width / 2)) / 25
    return out


def _picture(seed, *parts, disc=0.0):
    im = 120 + np.random.default_rng(seed).normal(0, 3, (H, W)) + disc * (np.hypot(X - 100, Y - 330) < 200)
    for bar, contrast in parts:
        im = im + contrast * bar
    return np.clip(np.rint(im), 0, 255).astype(np.uint8)


def _hit(labels, bar):
    return (np.asarray(labels)[bar > 0.3] > 0).mean() > 0.3


@pytest.mark.parametrize("deg", [20.0, 75.0, 140.0])
@pytest.mark.parametrize("other", ["nothing", "light scratch", "round edge"])
def test_a_scratch_is_found_whatever_else_is_in_the_image(other, deg):
    scratch = _bar(60, 60, 50, 2, deg)
    parts = [(scratch, -12.0)] + ([(_bar(145, 60, 50, 2, deg + 40), 30.0)] if other == "light scratch" else [])
    img = _picture(int(deg), *parts, disc=100.0 if other == "round edge" else 0.0)
    for polarity in ("both", "dark"):
        r = L.line_defects(img, polarity=polarity)
        assert _hit(r["labels"], scratch)
        assert len(r["lines"]) == (2 if other == "light scratch" and polarity == "both" else 1)
        assert r["polarity"] == polarity
    r = S.scratch_regions(img)
    assert _hit(r["labels"], scratch) and r["threshold_z"] < 8.0


@pytest.mark.parametrize("radius, step", [(40.0, 60.0), (120.0, -60.0), (200.0, 90.0)])
def test_a_round_edge_alone_is_no_line(radius, step):
    img = _picture(5) + step * (np.hypot(X - 100, Y - 90 - 0.6 * radius) < radius)
    r = L.line_defects(img)
    assert r["lines"] == [] and r["score"].dtype == np.float64
    reasons = [q["reason"] for q in r["other_regions"]]
    assert reasons
    assert any("edge between two gray levels" in q for q in reasons)


@pytest.mark.parametrize("width", [1.0, 1.5, 2.0, 3.0, 6.0])
def test_the_contrast_does_not_fall_with_the_width(width):
    got = []
    for seed in range(4):
        r = L.line_defects(_picture(seed, (_bar(100, 90, 60, width, 25 + 30 * seed), -40.0)))
        assert len(r["lines"]) == 1
        q = r["lines"][0]
        assert q["contrast_resolved"] == np.isfinite(q["width_px"])
        assert q["contrast"] >= q["contrast_peak"] and 1.0 <= q["width_est_px"] < width + 1.0
        got.append(q["contrast"])
    assert np.median(got) == pytest.approx(40.0, rel=0.12)


def test_an_answer_without_a_line_says_how_faint_one_would_be_seen():
    r = L.line_defects(_picture(3))
    seen = r["detectable"]
    assert r["lines"] == [] and "no line found" in r["notes"][0]
    assert seen["length_px"] == 30 and 0 < seen["contrast"] <= seen["contrast_worst"]
    hits = sum(_hit(L.line_defects(_picture(40 + k, (_bar(100, 90, 30, 2, 17 * k), -seen["contrast"])))["labels"],
                    _bar(100, 90, 30, 2, 17 * k)) for k in range(10))
    assert hits >= 8
    weak = sum(_hit(L.line_defects(_picture(40 + k, (_bar(100, 90, 30, 2, 17 * k), -0.4 * seen["contrast"])))["labels"],
                    _bar(100, 90, 30, 2, 17 * k)) for k in range(10))
    assert weak <= 3                                            # and the value is not simply far too high


def test_a_given_map_has_no_such_value():
    img = _picture(3)
    assert L.line_defects(img, score_map=np.zeros((H, W)), threshold=1.0)["detectable"] is None


def test_scratch_regions_says_which_polarity_it_looked_at():
    img = _picture(1, (_bar(60, 60, 50, 2, 30), 30.0))
    r = S.scratch_regions(img)
    assert r["regions"] == [] and r["polarity"] == "dark"
    text = " ".join(r["notes"])
    assert "no dark scratch found" in text and "only dark lines were looked for; 1 light region" in text
    assert "only dark lines were looked for" in r["checked"][-1]
    both = S.scratch_regions(img, polarity="both")
    assert [q["polarity"] for q in both["regions"]] == ["light"]


@pytest.mark.parametrize("width, contrast", [(2.0, 18.0), (4.0, 45.0)])
def test_a_light_scratch_has_no_dark_shadow(width, contrast):
    for deg in (15.0, 80.0, 130.0):
        assert S.scratch_regions(_picture(int(deg), (_bar(100, 90, 60, width, deg), contrast)))["regions"] == []


def test_a_faint_dark_scratch_beside_a_light_one_is_no_shadow():
    dark = _bar(100, 104, 60, 2, 0)
    r = S.scratch_regions(_picture(8, (_bar(100, 90, 60, 3, 0), 45.0), (dark, -15.0)))
    assert _hit(r["labels"], dark)


def test_letters_are_told_and_not_given_as_scratches():
    img = _picture(4).astype(float)
    for k in range(4):                                          # four letters H
        c = 40 + 38 * k
        for bar in (_bar(c - 9, 90, 34, 4, 90), _bar(c + 9, 90, 34, 4, 90), _bar(c, 90, 16, 4, 0)):
            img -= 45 * bar
    img += 40 * _bar(100, 150, 60, 3, 0)                        # a light mark: the normal search then finds no letter
    img = np.clip(img, 0, 255).astype(np.uint8)
    assert L0.line_defects(img)["lines"] == []
    r = L.line_defects(img)
    assert all(q["polarity"] == "light" for q in r["lines"]) and len(r["other_regions"]) >= 4
    notes = r["notes"]
    assert notes
    assert any("many edges, letters or patterns" in q and "reference=" in q for q in notes)


def test_a_picture_of_one_colour_promises_nothing():
    for img in (np.full((H, W), 7, np.uint8), np.zeros((H, W))):
        r = L.line_defects(img)
        assert r["lines"] == [] and r["detectable"] is None and "cannot be told" in r["notes"][0]


def test_a_blurred_thin_line_is_not_called_resolved():
    from scipy.ndimage import gaussian_filter
    bar = gaussian_filter(_bar(100, 90, 60, 1, 35), 0.8)
    (q,) = L.line_defects(_picture(2, (bar, -80.0)))["lines"]
    assert not q["contrast_resolved"]


def test_many_scratches_in_a_large_picture_do_not_lift_the_threshold():
    # 24 light and 24 dark scratches on 400 x 400 px are fewer per area than a texture has
    rng = np.random.default_rng(3)
    img = 110 + rng.normal(0, 4, (400, 400))
    bars = []
    for k in range(48):
        r0, c0, a = 30 + 48 * (k // 8) + 8 * (k % 2), 30 + 48 * (k % 8), math.radians(20 * (k % 5))
        rr, cc = np.mgrid[:400, :400]
        along = (rr - r0) * math.sin(a) + (cc - c0) * math.cos(a)
        across = (cc - c0) * math.sin(a) - (rr - r0) * math.cos(a)
        bars.append((np.abs(along) <= 14) & (np.abs(across) <= 1.0))
        img = img + (40 if k % 2 else -40) * bars[-1]
    r = L.line_defects(img)
    alone = L.line_defects(110 + rng.normal(0, 4, (400, 400)))
    assert r["detectable"]["contrast"] < 4 * alone["detectable"]["contrast"]
    assert len(r["lines"]) + len(r["other_regions"]) >= 40


def test_a_strong_scratch_among_faint_blocks_and_a_broken_crack_are_no_letters():
    rng = np.random.default_rng(5)
    faint = [(_bar(int(c), int(r), 18, 3, float(a)), 9.0) for r, c, a in
             zip(rng.uniform(20, H - 20, 24), rng.uniform(20, W - 20, 24), rng.uniform(0, 180, 24))]
    strong = _bar(100, 90, 60, 2, 35)
    r = L.line_defects(_picture(6, *faint, (strong, -90.0)))
    assert _hit(np.where(r["labels"] > 0, 1, 0), strong)
    pieces = [_bar(40 + 28 * k, 90 + 6 * (k % 2), 20, 2, 10.0) for k in range(5)]
    r = L.line_defects(_picture(7, *[(p, -40.0) for p in pieces]))
    assert len(r["lines"]) >= 5 and all(_hit(r["labels"], p) for p in pieces)


def _bundle(gap, n=8):
    return [_bar(100, 90 + gap * (k - (n - 1) / 2), 70, 2, 0) for k in range(n)]


def _net():
    return [_bar(100, 90 + 40 * k, 86, 2, 0) for k in (-1, 0, 1)] + [_bar(100 + 40 * k, 90, 86, 2, 90) for k in (-1, 0, 1)]


@pytest.mark.parametrize("bars", [_bundle(16), _net()], ids=["bundle", "net"])
def test_what_the_normal_search_finds_is_in_the_thorough_answer(bars):
    img = _picture(21, *[(b, -30.0) for b in bars])
    normal, r = L0.line_defects(img), L.line_defects(img)
    assert normal["lines"] and not np.any((normal["labels"] > 0) & (r["labels"] == 0))
    assert all(_hit(r["labels"], b) for b in bars)
    a, b = S0.scratch_regions(img), S.scratch_regions(img)
    assert not np.any((a["labels"] > 0) & (b["labels"] == 0))


def test_lines_set_apart_are_told_first_and_no_promise_is_made():
    r = L.line_defects(_picture(22, *[(b, -30.0) for b in _bundle(9, 12)]))
    assert r["other_regions"]
    notes = r["notes"]
    assert notes
    assert "look at other_regions" in notes[0]
    assert not any("9 of 10" in q or q.startswith("no line found") for q in notes)


def test_with_a_map_or_good_images_the_normal_lines_stay():
    disc = _picture(23, disc=40.0)
    from scipy.ndimage import gaussian_filter
    score = np.abs(disc - gaussian_filter(disc.astype(float), 8.0))
    good = [_picture(60 + k) for k in range(4)]
    bad = _picture(70, (_bar(100, 90, 60, 2, 30), -30.0), (_bar(60, 40, 40, 3, 100), 30.0))
    for img, given in ((disc, {"score_map": gaussian_filter(score, 1.0), "threshold": 5.0}), (bad, {"reference": good})):
        a, b = L0.line_defects(img, **given), L.line_defects(img, **given)
        assert a["lines"] and [q["ends_rc_px"] for q in a["lines"]] == [q["ends_rc_px"] for q in b["lines"]]
        assert np.array_equal(a["labels"], b["labels"])
