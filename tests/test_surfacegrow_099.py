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
def test_impacts_take_the_lower_or_higher_and_do_not_add_up(bumps):
    step = {"part": "impacts", "ball_radius_um": 150.0, "depth_um": 4.0, "depth_sigma": 0.0, "bumps": bumps,
            "roughen": 0.0}
    sq = []
    for cov in (0.9, 0.999):
        h = G.grow_surface([dict(step, coverage=cov)], (192, 192), 2.0, seed=1)["height_um"]
        assert (h.max() if bumps else -h.min()) <= 4.0 + 1e-9      # never deeper than one ball
        assert (h.min() if bumps else -h.max()) >= -1e-9
        sq.append(h.std())
    assert sq[1] < 1.1 * sq[0]                         # near full coverage the depth does not grow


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
    assert set(e) == set(G.surface_parts())
    for part, params in e.items():
        assert set(params) == set(G.surface_parts()[part])
        assert all(isinstance(v["meaning"], str) and v["meaning"] for v in params.values())
