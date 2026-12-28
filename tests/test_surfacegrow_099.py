"""surfacegrow, the surface fixes of R099: hairline slopes, shot and cast that do not add up, the looks of weld,
knurl, paint and rust, checks taken on the surface, no dots under grazing light."""
import math

import numpy as np
import pytest

import surfacegrow as G


def _sdq_deg(h, um):
    gr, gc = np.gradient(h, um)
    return math.degrees(math.atan(math.sqrt(np.mean(gr * gr + gc * gc))))


def _psd_slope(h, um, lo_um=5.0, hi_um=20.0):
    p = (h - h.mean(axis=0)) * np.hanning(h.shape[0])[:, None]
    P = (np.abs(np.fft.rfft(p, axis=0)) ** 2).mean(axis=1)
    k = np.fft.rfftfreq(h.shape[0], d=um)
    sel = (k >= 1 / hi_um) & (k <= 1 / lo_um)
    return float(np.polyfit(np.log(k[sel]), np.log(P[sel]), 1)[0])


def _dots(img):
    y = img.mean(axis=2)
    p = np.pad(y, 2, mode="edge")
    med = np.median(np.stack([p[i:i + y.shape[0], j:j + y.shape[1]] for i in range(5) for j in range(5)]), axis=0)
    ref = np.median(y)
    f = ((y > med + 4 * ref) | ((y < 0.25 * med) & (med > 0.5 * ref))).astype(int)
    q = np.pad(f, 1)
    nb = sum(q[i:i + y.shape[0], j:j + y.shape[1]] for i in range(3) for j in range(3)) - f
    return int(np.count_nonzero(f & (nb <= 1)))        # dots and pairs, not lines along a groove


def test_hairline_is_as_gentle_as_measured_surfaces():
    s = [G.grow_surface("hairline", (384, 384), 1.0, seed=k)["height_um"] for k in range(2)]
    for h in s:
        assert 1.5 < _sdq_deg(h, 1.0) < 5.0              # measured hairline: 1 to 4 degrees
        assert _psd_slope(h, 1.0) < -2.2                  # measured: -2.6 to -3.5 between 5 and 20 um


def test_a_narrow_groove_keeps_its_cross_section():
    one = {"part": "grooves", "count_per_mm2": 20.0, "length_um": 2000.0, "length_sigma": 0.0, "spread_deg": 0.0,
           "depth_sigma": 0.0}
    a = G.grow_surface([dict(one, width_um=2.0, depth_um=0.4)], (128, 128), 1.0, seed=3, tileable=True)["height_um"]
    b = G.grow_surface([dict(one, width_um=8.0, depth_um=0.1)], (128, 128), 1.0, seed=3, tileable=True)["height_um"]
    assert a.sum() == pytest.approx(b.sum(), rel=0.03)
    assert -a.min() < 0.4 * 0.75                         # drawn 4 px wide, so shallower than asked


def test_width_sigma_0_is_the_old_grooves_and_above_0_mixes_them():
    step = {"part": "grooves", "count_per_mm2": 300.0, "width_um": 10.0, "depth_um": 0.1, "spread_deg": 0.0}
    a = G.grow_surface([step], (128, 128), 1.0, seed=2)["height_um"]
    a0 = G.grow_surface([dict(step, width_sigma=0.0)], (128, 128), 1.0, seed=2)["height_um"]
    b = G.grow_surface([dict(step, width_sigma=1.2)], (128, 128), 1.0, seed=2)["height_um"]
    assert np.array_equal(a, a0) and not np.allclose(a, b)
    assert -b.min() < 4.0 * 0.1 * 1.6                     # the widest is 4 times the median, as deep


@pytest.mark.parametrize("recipe", ["hairline", "rolled", "milling"])
def test_no_dots_under_grazing_light(recipe):
    steps = G.surface_recipes()[recipe]
    steps = [x for x in steps if x["part"] != "pores"]  # pores are pits: a dark and a bright side are right
    s = G.grow_surface(steps, (256, 256), 2.0, seed=3)
    for az in (0.0, 90.0, 180.0):
        assert _dots(G.surface_image(s, light_azimuth_deg=az)) <= 4    # at most the ends of a shadow line


@pytest.mark.parametrize("bumps", [False, True])
def test_impacts_do_not_add_up(bumps):
    step = {"part": "impacts", "ball_radius_um": 150.0, "depth_um": 4.0, "depth_sigma": 0.0, "bumps": bumps,
            "roughen": 0.0, "ball_sigma": 0.0}
    sq = []
    for cov in (0.9, 0.999, 0.9999):
        h = np.stack([G.grow_surface([dict(step, coverage=cov)], (192, 192), 2.0, seed=k)["height_um"]
                      for k in range(3)])
        assert np.ptp(h, axis=(1, 2)).max() < 5 * 4.0
        sq.append(np.mean(h.std(axis=(1, 2))))
    assert max(sq) < 1.15 * sq[0] and sq[0] < 0.75 * 4.0   # near full coverage the surface does not get rougher


def test_the_last_dent_is_whole_and_the_older_ones_are_cut():
    """The surface keeps an order in time: the last ball leaves its full sphere. (The lowest of all balls, taken from
    one level, has no order; it is a mosaic of polygons that looks like cracked stones, not like a blasted metal.)"""
    ctx = G._Ctx((128, 128), 2.0, False)

    class Fixed:                                       # two balls 30 um apart, no spread
        def __init__(self):
            self.at = iter([64.0, 56.5, 64.0, 71.5])

        def uniform(self, lo, hi):
            return next(self.at)

    S = {"height": np.zeros((128, 128))}
    G._caps(S, ctx, Fixed(), 2, 150.0, 4.0, 0.0, False, strike=True, pile_up=0.5)
    row = S["height"][64]
    x = (np.arange(128) + 0.5) * 2.0
    a = math.sqrt(2 * 150.0 * 4.0 - 16.0)
    inside = np.abs(x - 143.0) < 0.9 * a               # the contact of the second ball
    ball = 150.0 - np.sqrt(150.0 ** 2 - (x - 143.0) ** 2 - 1.0)
    left = (row - ball)[inside]
    level = np.median(left)
    assert np.all(left < level + 1e-9)                 # nothing of the older dent stands above the second ball
    assert np.mean(left > level - 1e-9) > 0.7          # what is left of the first is only what was deeper
    assert np.abs(left[x[inside] > 135.0] - level).max() < 1e-9
    assert row.max() > 0.05 and np.abs(np.diff(row)).max() < 1.0        # a ridge around it, and no step


def test_a_dent_on_a_slope_has_no_step_at_its_rim():
    S = {"height": np.add.outer(np.zeros(200), np.arange(200) * 0.2)}   # 0.1 um per um
    ctx = G._Ctx((200, 200), 2.0, False)
    G._caps(S, ctx, np.random.default_rng(5), 3, 150.0, 4.0, 0.0, False, strike=True)
    assert max(np.abs(np.diff(S["height"], axis=k)).max() for k in (0, 1)) < 1.3     # the ball's own slope at 1.5 a


def test_peel_without_a_film_before_it():
    s = G.grow_surface(["turning", "peel"], (128, 128), 4.0, seed=1)
    assert s["defects"][-1]["kind"] == "peel" and np.isfinite(s["height_um"]).all()


@pytest.mark.parametrize("um", [1.0, 2.0, 4.0])
def test_the_hairline_spectrum_falls_as_measured_at_every_pixel_size(um):
    """Zenodo 23056916 (4 ground metals), averaged down to the same pixels: k^-2.3 to k^-3.6 between 5 (or 2 pixels)
    and 20 um. Smooth grooves alone fall as k^-5 at 2 um/px and k^-7 at 4."""
    v = [_psd_slope(G.grow_surface("hairline", (512, 256), um, seed=40 + k)["height_um"], um) for k in range(4)]
    assert -3.8 < np.mean(v) < -2.2


@pytest.mark.parametrize("recipe", ["turning", "hairline", "polish"])
def test_no_metal_pixel_flares_at_the_edge_of_rust(recipe):
    s = G.grow_surface([recipe, {"part": "rust"}], (256, 256), 2.0, seed=3)
    bare = G.grow_surface(recipe, (256, 256), 2.0, seed=3)
    for az in (0.0, 90.0, 215.0):
        img, plain = (G.surface_image(q, light_azimuth_deg=az).mean(axis=2) for q in (s, bare))
        metal = s["metal"] & ~s["defects"][-1]["mask"]
        assert img[metal].max() / np.median(img[metal]) < 3 * plain.max() / np.median(plain)


def test_shot_coverage_still_meets_the_formula():
    s = G.grow_surface([{"part": "impacts", "coverage": 0.6, "ball_radius_um": 100.0, "depth_um": 3.0}],
                       (256, 256), 2.0, seed=4)
    c = [x for x in s["checks"] if x["part"] == "impacts"][0]
    assert abs(c["measured"] - c["formula"]) < 0.03


def _bead_width_cv(h):
    w = []
    for c in range(h.shape[1]):
        col = h[:, c] - np.median(h[:20, c])
        on = np.nonzero(col > 0.15 * col.max())[0]
        w.append(on.max() - on.min())
    return float(np.std(w) / np.mean(w))


def test_the_weld_bead_wanders_unless_asked_not_to():
    straight = G.grow_surface([{"part": "weld_ripples"}], (480, 480), 4.0, seed=2)["height_um"]
    hand = G.grow_surface([{"part": "weld_ripples", "irregular": 1.0}], (480, 480), 4.0, seed=2)["height_um"]
    assert _bead_width_cv(straight) < 0.01 < 0.05 < _bead_width_cv(hand)


def test_knurl_tops_are_rounded_and_pressed_unevenly():
    sharp = G.grow_surface([{"part": "weave", "flat": 0.1}], (200, 200), 4.0, seed=2)["height_um"]
    worn = G.grow_surface([{"part": "weave", "flat": 0.1, "round_um": 30.0, "crush": 0.2}], (200, 200), 4.0,
                          seed=2)["height_um"]
    curv = lambda h: np.percentile(np.abs(np.diff(h, 2, axis=0)), 99)
    assert curv(worn) < 0.5 * curv(sharp)              # no sharp corners
    def tops(h):
        p = np.pad(h, 3, mode="edge")
        mx = np.max(np.stack([p[i:i + h.shape[0], j:j + h.shape[1]] for i in range(7) for j in range(7)]), axis=0)
        return h[(h == mx) & (h > np.median(h))]
    assert np.std(tops(worn)) > 2 * np.std(tops(sharp)) + 0.5   # pressed down by different amounts


def test_paint_has_orange_peel_and_grain():
    plain = G.grow_surface([{"part": "film"}], (256, 256), 2.0, seed=2)
    peel = G.grow_surface([{"part": "film", "orange_peel_um": 0.6, "grain_um": 0.04}], (256, 256), 2.0, seed=2)
    assert peel["height_um"].std() > plain["height_um"].std() + 0.3
    assert peel["reflectance"][..., 1].std() > 10 * plain["reflectance"][..., 1].std() + 1e-4


def test_rust_rim_and_stain_leave_the_truth_alone():
    s = G.grow_surface(["turning", {"part": "rust", "count": 1}], (256, 256), 2.0, seed=3)
    base = G.grow_surface(["turning", {"part": "rust", "count": 1, "rim_um": 0.0, "bleed_um": 0.0}], (256, 256),
                          2.0, seed=3)
    m = s["defects"][-1]["mask"]
    assert np.array_equal(m, base["defects"][-1]["mask"])
    out = ~m
    assert np.mean(np.any(s["reflectance"] != base["reflectance"], axis=2)[out]) > 0.02   # stain outside
    dh = s["height_um"] - base["height_um"]
    assert dh[m].max() > 0.5                                                             # a raised rim


def test_checks_are_taken_on_the_surface():
    s = G.grow_surface([{"part": "tool_marks", "angle_deg": 90.0, "pass_jitter_um": 0.3, "chips": 0}],
                       (64, 400), 1.0, seed=1)
    c = [x for x in s["checks"] if x["part"] == "tool_marks"][0]
    assert c["measured"] != pytest.approx(c["measured_clean"], rel=1e-3)
    assert c["measured"] == pytest.approx(c["formula"], abs=1.0)
    w = G.grow_surface([{"part": "waviness", "sq_um": 0.05}, {"part": "grooves", "angle_deg": 30.0,
                                                               "spread_deg": 2.0, "count_per_mm2": 200.0}],
                       (192, 192), 2.0, seed=5)
    g = [x for x in w["checks"] if x["part"] == "grooves"][0]
    assert g["measured_on"] == "surface after the step"
    d = abs(g["measured"] - g["formula"]) % 180
    assert min(d, 180 - d) < 2.5


def test_every_parameter_says_what_it_means():
    e = G.surface_parts(explain=True)
    assert len(e) > 5
    assert set(e) == set(G.surface_parts())
    for part, params in e.items():
        assert set(params) == set(G.surface_parts()[part])
    meanings = [v["meaning"] for params in e.values() for v in params.values()]
    assert len(meanings) > 30
    assert all(isinstance(m, str) and m for m in meanings)
