"""grow_surface: industrial surfaces from recipes, the formulas the parts must meet, and the refusals."""
import json
import math

import numpy as np
import pytest

import surfacegrow as G


def _adiff(a, b):
    return abs((a - b + 90.0) % 180.0 - 90.0)


@pytest.mark.parametrize("name", sorted(G.RECIPES))
def test_every_recipe_runs_and_the_same_seed_gives_the_same_surface(name):
    um = 8.0 if name == "weld" else 2.0
    a = G.grow_surface(name, (96, 112), um, seed=3)
    b = G.grow_surface(name, (96, 112), um, seed=3)
    c = G.grow_surface(name, (96, 112), um, seed=4)
    assert a["height_um"].shape == (96, 112) and a["reflectance"].shape == (96, 112, 3)
    assert np.all(np.isfinite(a["height_um"])) and a["metal"].dtype == bool
    assert np.array_equal(a["height_um"], b["height_um"])
    assert not np.array_equal(a["height_um"], c["height_um"])
    assert 0 < a["roughness"].min() and a["roughness"].max() <= 1
    again = G.grow_surface(json.loads(json.dumps(a["recipe"])), (96, 112), um, seed=3)
    assert np.array_equal(again["height_um"], a["height_um"])


@pytest.mark.parametrize("f,r", [(100.0, 800.0), (200.0, 400.0), (50.0, 1200.0)])
def test_turning_crest_height_meets_the_formula(f, r):
    step = {"part": "tool_marks", "feed_um": f, "nose_radius_um": r, "angle_deg": 90.0, "pass_jitter_um": 0.0,
            "chatter_um": 0.0, "wear_um": 0.0, "chips": 0}
    s = G.grow_surface([step], (64, 400), 1.0)
    exact = r - math.sqrt(r * r - f * f / 4)
    chk = [c for c in s["checks"] if c["part"] == "tool_marks"][0]
    assert chk["measured"] == pytest.approx(exact, rel=1e-6)
    assert exact == pytest.approx(f * f / (8 * r), rel=0.02)
    prof = s["height_um"][10]                      # across vertical marks
    assert np.ptp(prof) == pytest.approx(exact, rel=0.03)


def test_real_cutting_is_not_too_regular():
    s = G.grow_surface([{"part": "tool_marks", "angle_deg": 90.0, "chips": 0}], (64, 600), 1.0, seed=1)
    f = 100.0
    valleys = [s["height_um"][:, int(k * f) % 600].mean() for k in range(1, 5)]
    assert np.std(valleys) > 0.02                  # the passes do not all sit at the same height
    assert np.std(s["height_um"][:, 300]) > 0.005  # chatter along a mark


def test_shot_coverage_meets_the_formula():
    s = G.grow_surface([{"part": "impacts", "coverage": 0.9, "ball_radius_um": 100.0, "depth_um": 3.0}],
                       (256, 256), 2.0, seed=2)
    chk = [c for c in s["checks"] if c["part"] == "impacts"][0]
    assert abs(chk["measured"] - chk["formula"]) < 0.02
    assert abs(chk["formula"] - 0.9) < 0.03


@pytest.mark.parametrize("angle", [0.0, 30.0, 120.0])
def test_groove_direction(angle):
    s = G.grow_surface([{"part": "grooves", "angle_deg": angle, "spread_deg": 2.0, "count_per_mm2": 200.0}],
                       (192, 192), 2.0, seed=5)
    chk = [c for c in s["checks"] if c["part"] == "grooves"][0]
    assert _adiff(chk["measured"], angle) < 3.0 and _adiff(chk["formula"], angle) < 2.0


def test_waviness_sq_and_plateau_share():
    s = G.grow_surface([{"part": "waviness", "sq_um": 0.7}, {"part": "plateau", "cut_frac": 0.25}],
                       (128, 128), 2.0)
    chk = {c["part"]: c for c in s["checks"]}
    assert chk["waviness"]["measured"] == pytest.approx(0.7, rel=1e-9)
    assert chk["plateau"]["measured"] == pytest.approx(0.25, abs=0.01)


def test_each_step_has_its_own_stream():
    base = G.grow_surface(["waviness"], (64, 64), 2.0, seed=9)["height_um"]
    zero = G.grow_surface(["waviness", {"part": "grooves", "depth_um": 0.0}], (64, 64), 2.0, seed=9)["height_um"]
    assert np.array_equal(base, zero)


def test_scratch_truth_matches_the_drawn_groove():
    s = G.grow_surface(["material", {"part": "scratch", "width_um": 8.0, "depth_um": 1.0, "length_um": 300.0,
                                     "angle_deg": 30.0, "wander": 0.0}], (192, 192), 2.0, seed=1)
    d = s["defects"][-1]
    assert d["kind"] == "scratch" and d["mask"].any()
    assert d["length_um"] == 300.0 and d["depth_um"] == 1.0
    assert -s["height_um"].min() == pytest.approx(1.0, rel=0.1)
    rr, cc = np.nonzero(d["mask"])
    ang = math.degrees(math.atan2(-(np.polyfit(cc, rr, 1)[0]), 1.0)) % 180.0
    assert _adiff(ang, 30.0) < 3.0


@pytest.mark.parametrize("kind", G.DEFECT_PARTS)
def test_every_defect_gives_its_truth(kind):
    base = "painted" if kind == "peel" else "turning"
    s = G.grow_surface([base, kind], (128, 128), 4.0, seed=1)
    d = s["defects"][-1]
    assert d["kind"] == kind and d["mask"].dtype == bool and d["mask"].any()
    assert d["length_um"] > 0 and d["width_um"] > 0 and d["depth_um"] > 0


def test_peel_shows_what_is_under_the_coating():
    s = G.grow_surface(["painted", {"part": "peel", "radius_um": 120.0}], (128, 128), 2.0, seed=2)
    m = s["defects"][-1]["mask"]
    assert s["metal"][m].mean() > 0.8 and s["metal"][~m].mean() < 0.05


@pytest.mark.parametrize("recipe,ov", [("shot_blast", None), ("knurl", None), ("turning", None),
                                       ("turning", {"tool_marks.angle_deg": 30.0, "tool_marks.chatter_um": 0.0}),
                                       ("hairline", None)])
def test_tileable_wraps(recipe, ov):
    s = G.grow_surface(recipe, (100, 120), 8.0 if recipe == "knurl" else 2.0, seed=1, tileable=True,
                       overrides=ov)["height_um"]
    for ax in (0, 1):
        edge = np.abs(np.take(s, 0, axis=ax) - np.take(s, -1, axis=ax)).mean()
        inner = np.abs(np.diff(s, axis=ax)).mean()
        assert edge < 1.6 * inner


def test_tileable_refuses_parts_that_cannot():
    with pytest.raises(ValueError, match="cannot wrap"):
        G.grow_surface("milling", (64, 64), 2.0, tileable=True)


def test_overrides():
    a = G.grow_surface("turning", (64, 200), 1.0, overrides={"tool_marks.feed_um": 50.0, "chips": 0})
    chk = [c for c in a["checks"] if c["part"] == "tool_marks"][0]
    assert chk["feed_um"] == 50.0
    with pytest.raises(ValueError, match="tool_marks.feed_um"):
        G.grow_surface("turning", (64, 64), 1.0, overrides={"angle_deg": 3.0})   # waviness takes it too
    with pytest.raises(ValueError, match="it takes"):
        G.grow_surface("turning", (64, 64), 1.0, overrides={"tool_marks.speed": 3.0})


@pytest.mark.parametrize("recipe,match", [
    ("granite", "recipes: cast"),
    (["turning", "sparkle"], "parts:"),
    ([{"part": "grooves", "colour": 1}], "it takes"),
    ([{"part": "material", "name": "gold"}], "known:"),
    ([{"part": "tool_marks", "feed_um": 2000.0, "nose_radius_um": 800.0}], "twice"),
    ([{"part": "film", "hole": "nothing"}], "earlier spread"),
])
def test_refusals_name_what_is_allowed(recipe, match):
    with pytest.raises(ValueError, match=match):
        G.grow_surface(recipe, (64, 64), 2.0)


@pytest.mark.parametrize("kw", [{"shape": (4, 4)}, {"um_per_px": 0}, {"seed": -1}, {"seed": 1.5}])
def test_bad_arguments(kw):
    args = {"recipe": "polish", "shape": (64, 64), "um_per_px": 2.0, "seed": 0}
    args.update(kw)
    with pytest.raises(ValueError):
        G.grow_surface(**args)


def test_surface_image():
    flat = G.grow_surface(["material"], (32, 32), 2.0)
    im = G.surface_image(flat, light_zenith_deg=30.0)
    assert im.shape == (32, 32, 3) and np.all(im >= 0)
    assert np.ptp(im, axis=(0, 1)).max() < 1e-9      # a flat surface is lit the same everywhere
    turned = G.grow_surface("turning", (64, 64), 2.0)
    im2 = G.surface_image(turned, light_zenith_deg=75.0)
    assert np.all(np.isfinite(im2)) and im2.mean(-1).std() > 0


def test_a_dent_keeps_the_marks_and_raises_its_edge():
    base = G.grow_surface("turning", (160, 160), 2.0, seed=4)["height_um"]
    s = G.grow_surface(["turning", {"part": "dent", "ball_radius_um": 400.0, "depth_um": 4.0, "flatten": 0.5}],
                       (160, 160), 2.0, seed=4)
    m = s["defects"][-1]["mask"]
    diff = s["height_um"] - base
    assert diff[m].min() == pytest.approx(-4.0, rel=0.25)
    hp = lambda h: h - G._blur_fft(h, 3.0)
    inner = m & np.roll(m, 6, 0) & np.roll(m, -6, 0) & np.roll(m, 6, 1) & np.roll(m, -6, 1)
    kept = np.std(hp(s["height_um"])[inner]) / np.std(hp(base)[inner])
    assert 0.3 < kept < 1.1                          # the turning marks are still there, squashed somewhat
    # flatten 0: the dent is only added, the same over any marks
    d0 = [G.grow_surface(["turning", {"part": "dent", "ball_radius_um": 400.0, "depth_um": 4.0, "flatten": 0.0}],
                         (160, 160), 2.0, seed=sd)["height_um"]
          - G.grow_surface("turning", (160, 160), 2.0, seed=sd)["height_um"] for sd in (4, 5)]
    assert np.allclose(d0[0], d0[1], atol=1e-9)
    ring = (~m) & (np.roll(m, 4, 0) | np.roll(m, -4, 0) | np.roll(m, 4, 1) | np.roll(m, -4, 1))
    assert diff[ring].mean() > 0                     # the edge is raised a little


def test_a_peeled_edge_does_not_ripple():
    s = G.grow_surface(["painted", {"part": "peel", "radius_um": 100.0}], (160, 160), 2.0, seed=3)
    m = s["masks"]["peel"]
    far = m.copy()
    for _ in range(4):
        far = far | np.roll(far, 1, 0) | np.roll(far, -1, 0) | np.roll(far, 1, 1) | np.roll(far, -1, 1)
    film = G.grow_surface(["painted"], (160, 160), 2.0, seed=3)["height_um"]
    assert np.abs(s["height_um"] - film)[~far].max() < 1e-9   # 4 px away from the edge the coating is untouched


def test_chip_scratches_are_modest():
    s = G.grow_surface([{"part": "tool_marks", "angle_deg": 90.0, "pass_jitter_um": 0.0, "chatter_um": 0.0,
                         "wear_um": 0.0}], (128, 400), 1.0, seed=2)
    clean = G.grow_surface([{"part": "tool_marks", "angle_deg": 90.0, "pass_jitter_um": 0.0, "chatter_um": 0.0,
                             "wear_um": 0.0, "chips": 0}], (128, 400), 1.0, seed=2)
    crest = [c for c in s["checks"] if c["part"] == "tool_marks"][0]["formula"]
    assert np.abs(s["height_um"] - clean["height_um"]).max() < 0.25 * crest
