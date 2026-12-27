# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""surfacegrow, measured from outside: the surface itself against the formulas, the truth of the defects, refusals."""
import json
import math

import numpy as np
import pytest
from scipy import ndimage

import roughness
import surfacegrow as G

CLEAN = {"pass_jitter_um": 0.0, "chatter_um": 0.0, "wear_um": 0.0, "chips": 0}


@pytest.mark.parametrize("f,r,um", [(100.0, 800.0, 0.5), (200.0, 400.0, 2.0), (300.0, 200.0, 2.0)])
def test_the_turned_profile_is_the_lowest_of_the_tool_circles(f, r, um):
    s = G.grow_surface([dict(part="tool_marks", feed_um=f, nose_radius_um=r, angle_deg=90.0, **CLEAN)], (8, 1200), um)
    x, p = np.arange(1200) * um, s["height_um"][3]
    d = np.abs(x[None] - f * np.arange(-1, int(x[-1] / f) + 2)[:, None])
    own = np.where(d < r, r - np.sqrt(np.maximum(r * r - d * d, 0.0)), np.inf).min(0)
    assert np.allclose(p - p.mean(), own - own.mean(), atol=1e-9)
    got = roughness.profile_params(p - p.mean(), dx=um)
    assert got["Rt"] == pytest.approx(r - math.sqrt(r * r - f * f / 4), rel=1e-3)


def test_marks_finer_than_the_pixels_are_reported():
    with pytest.warns(UserWarning, match="below 2 pixels"):
        G.grow_surface([dict(part="tool_marks", feed_um=100.0, angle_deg=90.0, **CLEAN)], (16, 64), 100.0)
    with pytest.warns(UserWarning, match="below one pixel"):
        G.grow_surface([dict(part="impacts", ball_radius_um=100.0, depth_um=1.0)], (32, 32), 80.0)


@pytest.mark.parametrize("n,um", [(64, 2.0), (128, 2.0), (256, 8.0)])
def test_the_coverage_holds_up_to_the_edges(n, um):
    step = [{"part": "impacts", "coverage": 0.9, "ball_radius_um": 150.0, "depth_um": 4.0}]
    hit = [G.grow_surface(step, (n, n), um, seed=k)["checks"][0]["measured"] for k in range(12)]
    assert np.mean(hit) == pytest.approx(0.9, abs=0.05)


def test_the_grooves_do_not_thin_out_at_the_edges():
    step = [{"part": "grooves", "length_um": 400.0, "spread_deg": 0.0, "count_per_mm2": 300.0}]
    h = np.mean([-G.grow_surface(step, (128, 256), 2.0, seed=k)["height_um"] for k in range(8)], axis=(0, 1))
    assert h[:16].mean() == pytest.approx(h[112:144].mean(), rel=0.25)
    assert h[-16:].mean() == pytest.approx(h[112:144].mean(), rel=0.25)


def test_nothing_comes_back_on_the_other_side():
    for seed in range(30):
        m = G.grow_surface(["material", {"part": "crack", "length_um": 250.0, "width_um": 12.0}], (128, 128), 2.0,
                           seed)["defects"][0]["mask"]
        assert ndimage.label(m, np.ones((3, 3)))[1] == 1
    ctx = G._Ctx((64, 64), 2.0, False)
    path = (np.full(80, 1.0), np.linspace(10, 50, 80), np.ones(80))
    g = G._draw_paths(ctx, [path], 10.0)
    assert g[:3].max() > 0.5 and g[-8:].max() < 1e-12
    a = np.zeros((64, 64))
    a[0] = 1.0
    assert abs(G._smooth(ctx, a, 1.0)[-8:]).max() < 1e-3 < G._blur_fft(a, 1.0)[-1].max()


def test_a_scratch_over_the_edge_tells_how_much_of_it_is_seen():
    s = G.grow_surface(["material", {"part": "scratch", "length_um": 800.0, "angle_deg": 0.0, "wander": 0.0}],
                       (128, 128), 2.0, 1)
    d = s["defects"][0]
    assert d["length_um"] == 800.0 and d["length_in_image_um"] == pytest.approx(256.0, abs=2.0)
    assert np.ptp(np.nonzero(d["mask"])[1]) + 1 == 128


@pytest.mark.parametrize("kind,base", [("rust", "turning"), ("peel", "painted")])
def test_patches_give_the_size_of_the_largest_piece(kind, base):
    b = G.grow_surface([base], (256, 256), 4.0, 0)
    s = G.grow_surface([base, {"part": kind, "count": 3}], (256, 256), 4.0, 0)
    d = s["defects"][0]
    lab, n = ndimage.label(d["mask"], np.ones((3, 3)))
    rr, cc = np.nonzero(lab == 1 + int(np.argmax(np.bincount(lab.ravel())[1:])))
    a = np.radians(np.arange(0, 180, 1.0))[:, None]
    ext = np.ptp(cc * np.cos(a) + rr * np.sin(a), axis=1) * 4.0
    assert d["pieces"] == n
    assert ext.min() - 8 <= d["width_um"] <= d["length_um"] <= ext.max() + 8
    cut = (b["height_um"] - s["height_um"])[d["mask"]]
    if kind == "rust":
        assert d["depth_um"] == pytest.approx(cut.max(), rel=1e-9)
    else:
        assert d["depth_um"] == pytest.approx(np.median(cut), rel=0.03)


def test_a_patch_across_the_edges_of_a_tile_is_one_piece():
    m = np.zeros((40, 60), bool)
    m[:5, 10:20] = m[-7:, 10:20] = True
    assert G._patch_size(G._Ctx((40, 60), 2.0, True), m) == pytest.approx((24.0, 20.0, 1))
    assert G._patch_size(G._Ctx((40, 60), 2.0, False), m)[2] == 2


def test_a_peel_takes_the_scratch_in_the_coating_with_it():
    s = G.grow_surface(["painted", {"part": "scratch", "depth_um": 5.0}, {"part": "peel", "radius_um": 300.0}],
                       (256, 256), 2.0, 3)
    scratch, peel = s["defects"]
    assert scratch["mask"].any() and not (scratch["mask"] & peel["mask"]).any()


@pytest.mark.parametrize("step", [{"part": "dent", "center_frac": (2.0, 0.5), "ball_radius_um": 100.0, "depth_um": 1.0},
                                  {"part": "rust", "radius_um": 0.05}, {"part": "scratch", "length_um": 1e6},
                                  {"part": "peel", "count": 0}])
def test_a_defect_that_is_not_on_the_surface_is_refused(step):
    with pytest.raises(ValueError, match="no pixel of the defect"):
        G.grow_surface(["material", step], (64, 64), 2.0, 1)


@pytest.mark.parametrize("recipe", [
    [], [{"part": "waviness", "sq_um": 1e300}], [{"part": "grooves", "width_um": True}],
    [{"part": "grooves", "width_um": "4"}], [{"part": "grooves", 3: 1}], [{"part": ["a"]}],
    [{"part": "material", "name": ["steel"]}], [{"part": "film", "colour": [1, 2]}],
    [{"part": "film", "colour": [math.nan, 0, 0]}], [{"part": "impacts", "bumps": "no"}],
    [{"part": "rust", "count": 1.5}], [{"part": "dent", "center_frac": 0.5}],
    [{"part": "grooves", "count_per_mm2": 1e9}], [{"part": "impacts", "ball_radius_um": 1e-3, "depth_um": 1e-4}],
    [{"part": "scratch", "length_um": 1e9}]])
def test_broken_steps_are_refused_with_a_reason(recipe):
    with pytest.raises(ValueError, match=r"\w+: "):
        G.grow_surface(recipe, (64, 64), 2.0)


def test_a_recipe_that_contains_itself_is_refused():
    loop = []
    loop.append(loop)
    with pytest.raises(ValueError):
        G.grow_surface(loop, (64, 64), 2.0)


def test_numpy_numbers_in_a_recipe_are_saved_as_plain_ones():
    step = {"part": "rust", "count": np.int64(1), "radius_um": np.float32(40.0)}
    a = G.grow_surface(["turning", step], (96, 96), 2.0, 4)
    b = G.grow_surface(json.loads(json.dumps(a["recipe"])), (96, 96), 2.0, 4)
    assert np.array_equal(a["height_um"], b["height_um"])


@pytest.mark.parametrize("kw", [{"levels": 0}, {"diffuse": -1.0}, {"diffuse": math.nan}])
def test_surface_image_refuses(kw):
    with pytest.raises(ValueError):
        G.surface_image(G.grow_surface("polish", (32, 32)), **kw)
    with pytest.raises(ValueError, match="grow_surface returns"):
        G.surface_image({"height_um": np.zeros((9, 9))})


def test_paint_and_rust_are_not_lit_as_metal():
    paint = G.grow_surface([{"part": "material", "name": "paint"}], (32, 32), 2.0)
    im = G.surface_image(paint, light_zenith_deg=30.0)
    assert im.mean() == pytest.approx(0.5 / math.pi * math.cos(math.radians(30.0)), rel=0.35)
    red = G.grow_surface(["material", {"part": "film", "colour": (0.6, 0.05, 0.05)}], (32, 32), 2.0)
    glint = G.surface_image(red, light_zenith_deg=0.0).mean((0, 1))
    body = np.array([0.6, 0.05, 0.05]) / math.pi
    assert np.ptp(glint - body) < 1e-9                       # the gloss on red paint is white
    s = G.grow_surface(["material", "rust"], (256, 256), 4.0, 1)
    m = ndimage.binary_erosion(s["defects"][0]["mask"], iterations=4)
    assert not s["metal"][m].any() and s["reflectance"][m][:, 0].std() > 0.03
