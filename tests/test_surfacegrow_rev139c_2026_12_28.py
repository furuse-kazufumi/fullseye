"""surfacegrow: the truth that comes with a surface is what the surface shows (review REV139C, 18 findings)."""
import math

import numpy as np
import pytest

import surfacegrow as G


@pytest.mark.parametrize("tileable", [False, True])
def test_rust_over_the_whole_image_has_no_rim(tileable):
    s = G.grow_surface({"part": "rust", "radius_um": 5000.0, "ragged": 0, "pit_depth_um": 0, "rim_um": 1.0}, (48, 64), 2.0, 1,
                       tileable=tileable)
    assert s["defects"][0]["mask"].all() and np.abs(s["height_um"]).max() == 0


@pytest.mark.parametrize("grain", [3.0, 48.0, 64.0, 96.0])
def test_rust_grains_vary_around_half_the_pit_depth(grain):
    s = G.grow_surface({"part": "rust", "count": 1, "radius_um": 1e4, "ragged": 0, "pit_depth_um": 3.0, "grain_um": grain,
                        "rim_um": 0}, (24, 32), 2.0, 0)
    h = s["height_um"]
    assert h.mean() == pytest.approx(-1.5, abs=1e-9) and h.std() == pytest.approx(1.5, rel=1e-6)
    assert s["defects"][0]["depth_um"] == pytest.approx(-h.min(), rel=1e-12)


@pytest.mark.parametrize("recipe", [["turning", "rust"], ["painted", "peel"]])
def test_a_close_up_of_a_patch_has_the_patch(recipe):
    for seed in range(6):
        assert G.grow_surface(recipe, (48, 64), 1.0, seed)["defects"][-1]["mask"].any()


def _circles(y, feed, r, off):
    """Lowest of all circles of radius r, by brute force; off: height of pass k."""
    ks = np.arange(math.floor((y.min() - r) / feed), math.ceil((y.max() + r) / feed) + 1)
    best = np.full(y.size, np.inf)
    for k in ks:
        d = np.abs(y - k * feed)
        on = d < r
        best[on] = np.minimum(best[on], d[on] ** 2 / (r + np.sqrt(r * r - d[on] ** 2)) + off(k))
    return best


@pytest.mark.parametrize("feed,r,jitter", [(10.0, 800.0, 0.3), (3.0, 800.0, 0.05), (100.0, 800.0, 0.15), (30.0, 20.0, 2.0),
                                           (100.0, 100.0, 5.0)])
def test_the_cut_is_the_lowest_of_all_passes(feed, r, jitter):
    step = {"part": "tool_marks", "feed_um": feed, "nose_radius_um": r, "angle_deg": 0, "pass_jitter_um": jitter,
            "chatter_um": 0, "wear_um": 0, "chips": 0}
    h = G.grow_surface(step, (256, 8), 1.0, 4)["height_um"][:, 0]
    off = np.random.default_rng([4, 0]).normal(0, jitter, 100000)
    want = _circles(np.arange(256) * 1.0, feed, r, lambda k: off[k % 100000])
    assert np.abs((h - h.min()) - (want - want.min())).max() < 1e-9


def test_the_clean_crest_keeps_its_digits_at_a_fine_feed():
    step = {"part": "tool_marks", "feed_um": 0.2, "nose_radius_um": 800.0, "angle_deg": 90, "pass_jitter_um": 0,
            "chatter_um": 0, "wear_um": 0, "chips": 0}
    c = G.grow_surface(step, (8, 64), 0.02, 0)["checks"][0]
    want = 0.1 ** 2 / 800.0 / 2 * (1 + (0.1 / 800.0) ** 2 / 4)       # the series of r - sqrt(r^2 - x^2)
    assert c["formula"] == pytest.approx(want, rel=1e-13) and c["measured_clean"] == pytest.approx(want, rel=1e-12)


@pytest.mark.parametrize("radius", [40.0, 1000.0])
def test_a_peel_is_as_deep_as_the_film_it_takes_off(radius):
    s = G.grow_surface([{"part": "film", "thickness_um": 60}, {"part": "peel", "count": 1, "radius_um": radius, "ragged": 0}],
                       (64, 96), 2.0, 4)
    d = s["defects"][0]
    assert d["mask"].all() == (radius == 1000.0)
    assert d["depth_um"] == pytest.approx(60.0, rel=1e-12)
    assert -(s["height_um"] - 60.0)[d["mask"]].min() == pytest.approx(60.0, rel=1e-12)


def test_a_second_peel_owns_only_what_it_takes_off():
    film = {"part": "film", "thickness_um": 60}
    one, two = ({"part": "peel", "count": 1, "radius_um": x, "ragged": 0} for x in (60.0, 80.0))
    a = G.grow_surface([film, one], (96, 96), 2.0, 4)
    b = G.grow_surface([film, one, two], (96, 96), 2.0, 4)
    first, second = (d["mask"] for d in b["defects"])
    assert np.array_equal(first, a["defects"][0]["mask"]) and not (first & second).any() and second.any()
    assert np.array_equal(first | second, b["height_um"] < 30.0)            # all that is bare, each pixel once


def test_a_peel_where_nothing_is_left_is_refused():
    bare = [{"part": "film"}, {"part": "peel", "count": 1, "radius_um": 1000, "ragged": 0}, {"part": "peel", "radius_um": 24}]
    with pytest.raises(ValueError, match="no coating is left"):
        G.grow_surface(bare, (64, 96), 2.0, 4)


@pytest.mark.parametrize("bumps", [False, True])
def test_the_cut_share_is_what_the_height_shows(bumps):
    wavy = {"part": "waviness", "sq_um": 2.0, "corr_um": 90.0}
    hit = {"part": "impacts", "coverage": 0.3, "depth_um": 4.0, "ball_radius_um": 150.0, "pile_up": 0, "bumps": bumps}
    a, b = (G.grow_surface(r, (128, 160), 2.0, 3) for r in ([wavy], [wavy, hit]))
    c = b["checks"][-1]
    moved = (b["height_um"] - a["height_um"]) * (1 if bumps else -1)
    assert c["cut_share"] == pytest.approx(np.mean(moved > 1e-10), abs=1e-4)
    assert c["measured"] < c["cut_share"] and "contact" in c["measured_on"]    # the formula is about the contact circles


@pytest.mark.parametrize("um", [1.0, 2.0, 4.0])
@pytest.mark.parametrize("step", [{"part": "scratch", "length_um": 180, "depth_um": 2.0}, {"part": "crack", "length_um": 180},
                                  {"part": "dent", "ball_radius_um": 300, "depth_um": 3.0, "rim": 0.0}])
def test_the_depth_in_the_image_is_the_deepest_pixel(step, um):
    s = G.grow_surface([step], (96, 128), um, 0)
    d = s["defects"][0]
    assert d["depth_in_image_um"] == pytest.approx(-s["height_um"].min(), rel=1e-9)
    assert d["depth_um"] == step.get("depth_um", 15.0)                          # as asked


def test_a_plateau_cut_of_nothing_changes_nothing():
    for base in ([{"part": "material"}], [{"part": "waviness"}]):
        a = G.grow_surface(base, (48, 64), 2.0, 1)
        b = G.grow_surface(base + [{"part": "plateau", "cut_frac": 0.0}], (48, 64), 2.0, 1)
        assert np.array_equal(a["height_um"], b["height_um"])
        assert b["checks"][-1]["measured"] == 0.0 == b["checks"][-1]["formula"]


@pytest.mark.parametrize("chips", [0, 1, 12])
def test_the_crest_is_read_on_the_marks_with_their_chips(chips):
    s = G.grow_surface({"part": "tool_marks", "angle_deg": 0, "feed_um": 60.0, "nose_radius_um": 200, "chips": chips},
                       (60, 128), 2.0, 3)
    h = s["height_um"]
    assert s["checks"][0]["measured"] == pytest.approx(np.median([np.ptp(h[:30]), np.ptp(h[30:])]), rel=1e-12)


@pytest.mark.parametrize("kind", ["scratch", "crack"])
@pytest.mark.parametrize("angle,length,shape,um", [(38.0, 380.3, (48, 64), 4.0), (23.0, 361.0, (48, 64), 4.0), (0.0, 301.3, (64, 96), 2.0),
                                                   (90.0, 301.3, (64, 96), 2.0), (30.0, 100.0, (96, 96), 2.0)])
def test_the_length_in_the_image_is_the_line_cut_at_the_edges(kind, angle, length, shape, um):
    step = {"part": kind, "length_um": length, "angle_deg": angle, "wander": 0}
    mid = np.array(shape) / 2
    if kind == "crack":
        step["branches"] = 0
    else:
        mid = mid + np.random.default_rng([3, 0]).uniform(-0.1, 0.1, 2) * shape
    way = np.array([-math.sin(math.radians(angle)), math.cos(math.radians(angle))])
    lo, hi = -length / 2 / um, length / 2 / um
    for m, w, n in zip(mid, way, shape):                          # where the line enters and leaves [-0.5, n - 0.5]
        if abs(w) > 1e-12:
            a, b = sorted(((-0.5 - m) / w, (n - 0.5 - m) / w))
            lo, hi = max(lo, a), min(hi, b)
    d = G.grow_surface([step], shape, um, 3)["defects"][0]
    assert d["length_in_image_um"] == pytest.approx((hi - lo) * um, rel=1e-10)


def test_no_grooves_no_direction():
    g = {"part": "grooves", "angle_deg": 0.0, "spread_deg": 0.0}
    for base in ([], [{"part": "waviness"}]):
        c = G.grow_surface(base + [dict(g, depth_um=0.0)], (64, 64), 2.0, 1)["checks"][-1]
        assert math.isnan(c["measured"])
    c = G.grow_surface([g], (64, 64), 2.0, 1)["checks"][-1]
    assert abs((c["measured"] + 90) % 180 - 90) < 1.0


@pytest.mark.parametrize("bumps", [False, True])
@pytest.mark.parametrize("shape", [(16, 256), (256, 16), (64, 64), (9, 8)])
def test_a_ball_on_a_tile_marks_every_pixel_it_reaches(shape, bumps):
    ctx = G._Ctx(shape, 2.0, True)
    for strike in (True, False):
        S = {"height": np.zeros(shape)}
        G._caps(S, ctx, np.random.default_rng(0), 1, 150.0, 4.0, 0.0, bumps, strike=strike)
        rc, cc = (np.random.default_rng(0).uniform(0, 1, 2) * shape)
        far = np.full(shape, np.inf)                               # the nearest of the copies of the ball
        y, x = np.mgrid[0:shape[0], 0:shape[1]] + 0.5
        for i in range(-12, 13):
            for j in range(-12, 13):
                far = np.minimum(far, np.hypot(y - rc - i * shape[0], x - cc - j * shape[1]) * 2.0)
        a = math.sqrt(2 * 150.0 * 4.0 - 16.0)
        want = np.where(far < a, 4.0 - (150.0 - np.sqrt(np.maximum(150.0 ** 2 - far ** 2, 0))), 0.0)
        assert np.abs(np.abs(S["height"]) - want).max() < 1e-9


def test_a_drip_goes_on_across_the_edge_of_a_tile():
    step = {"part": "film", "drips": 1, "smooth_um": 0}
    s = G.grow_surface([step], (96, 128), 2.0, 141, tileable=True)["height_um"] - 20.0
    at = np.random.default_rng([141, 0]).uniform(0, 1, 2) * (0.6 * 96, 128)
    assert at[1] > 127                                             # this one runs down on the last column
    row = s[int(at[0]) + 5]
    assert row[0] > 0.9 * row.max() and row[1] > 0
    x = np.abs(np.arange(128) - at[1])
    x = np.minimum(x, 128 - x)
    assert np.all(np.diff(row[np.argsort(x)]) <= 1e-12)            # falls with the distance the short way round


@pytest.mark.parametrize("recipe", ["knurl", "turning", ["hairline", "rust"]])
def test_the_picture_of_a_tile_is_a_tile(recipe):
    s = G.grow_surface(recipe, (96, 128), 2.0, 3, tileable=True)
    rolled = dict(s, **{k: np.roll(s[k], (31, 45), (0, 1)) for k in ("height_um", "reflectance", "roughness", "metal")})
    a, b = G.surface_image(s), G.surface_image(rolled)
    assert np.abs(np.roll(a, (31, 45), (0, 1)) - b).max() < 1e-9 * a.max()


def test_the_name_of_a_part_alone_is_a_recipe():
    for part in G.surface_parts():
        a, b = G.grow_surface(part, (96, 96), 4.0, 2), G.grow_surface([part], (96, 96), 4.0, 2)
        assert np.array_equal(a["height_um"], b["height_um"]) and a["recipe"] == b["recipe"]
    with pytest.raises(ValueError, match="hairline.*waviness"):
        G.grow_surface("mirror", (96, 96))


def test_grooves_drawn_in_batches_are_the_same_and_take_less_memory(monkeypatch):
    import tracemalloc
    step = {"part": "grooves", "count_per_mm2": 300.0, "length_um": 3000.0, "width_um": 6.0, "width_sigma": 0.5}
    a = G.grow_surface([step], (256, 256), 2.0, 1)["height_um"]
    monkeypatch.setattr(G, "_BATCH", 1000)
    b = G.grow_surface([step], (256, 256), 2.0, 1)["height_um"]
    assert np.abs(a - b).max() < 1e-12
    monkeypatch.undo()
    tracemalloc.start()
    G.grow_surface([dict(step, width_sigma=0.0)], (256, 256), 2.0, 1)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 130e6                                               # all samples at once: over 200 MB


@pytest.mark.parametrize("recipe", ["polish", "turning"])
def test_the_metal_beside_rust_keeps_its_height_and_gloss(recipe):
    a, b = G.grow_surface(recipe, (128, 128), 2.0, 5), G.grow_surface([recipe, "rust"], (128, 128), 2.0, 5)
    out = ~b["defects"][-1]["mask"]
    assert out.any() and not out.all()
    for k in ("height_um", "roughness", "metal"):                 # a rougher rim of metal shines 6 times brighter from the side
        assert np.array_equal(a[k][out], b[k][out])


_FLAT = {"part": "film", "thickness_um": 42.0, "smooth_um": 0.0}
_ALL_OFF = {"part": "peel", "count": 1, "radius_um": 5000.0, "ragged": 0}
_DEFECTS = {"scratch": {"part": "scratch", "length_um": 176.3, "width_um": 12.0, "depth_um": 2.5, "angle_deg": 27.0, "wander": 0},
            "crack": {"part": "crack", "length_um": 176.3, "width_um": 12.0, "depth_um": 15.0, "wander": 0, "branches": 1},
            "dent": {"part": "dent", "ball_radius_um": 200.0, "depth_um": 6.0},
            "rust": {"part": "rust", "count": 1, "radius_um": 40.0},
            "pores": {"part": "pores", "count_per_mm2": 200.0, "radius_um": 12.0, "defect": True}}


@pytest.mark.parametrize("kind", sorted(_DEFECTS))
def test_a_defect_that_went_with_the_coating_says_so(kind):
    s = G.grow_surface([_FLAT, _DEFECTS[kind], _ALL_OFF], (96, 132), 2.0, 19)
    d = s["defects"][0]
    assert np.abs(s["height_um"]).max() < 1e-12
    assert d["remains"] is False and not d["mask"].any()
    assert d["depth_in_image_um"] == 0 == d["area_in_image_um2"] and d.get("length_in_image_um", 0.0) == 0
    assert s["defects"][1]["remains"] is True


@pytest.mark.parametrize("kind", ["scratch", "crack"])
def test_a_line_half_peeled_off_keeps_the_rest(kind):
    line = dict(_DEFECTS[kind], angle_deg=0.0, length_um=150.0)
    line.pop("branches", None)
    if kind == "crack":
        line["branches"] = 0
    peel = {"part": "peel", "count": 1, "radius_um": 60.0, "ragged": 0}
    for seed in range(12):
        whole = G.grow_surface([_FLAT, line], (96, 132), 2.0, seed)["defects"][0]
        s = G.grow_surface([_FLAT, line, peel], (96, 132), 2.0, seed)
        d, off = s["defects"][0], s["defects"][1]["mask"]
        seen = d["mask"] & ~off
        assert np.array_equal(seen, whole["mask"] & ~off)                    # what the peel did not reach is as it was
        if seen.any() and off[whole["mask"]].any():
            row = np.flatnonzero(whole["mask"].any(axis=1)).mean()
            share = 1 - off[int(round(row))][whole["mask"].any(axis=0)].mean()
            assert d["length_in_image_um"] == pytest.approx(share * whole["length_in_image_um"], abs=8.0)
            break
    else:
        raise AssertionError("no seed cut the line in two")


@pytest.mark.parametrize("um,seed,centre", [(1.6, 37, (0.49, 0.56)), (2.1, 22, (0.36, 0.64))])
def test_a_dent_in_a_rough_surface_is_as_deep_as_the_drop(um, seed, centre):
    base = {"part": "waviness", "sq_um": 2.4, "corr_um": 17.0}
    dent = {"part": "dent", "depth_um": 2.7, "ball_radius_um": 205.0, "flatten": 0.9, "rim": 0.22, "center_frac": centre}
    a, b = (G.grow_surface(r, (86, 117), um, seed) for r in (base, [base, dent]))
    assert b["defects"][0]["depth_in_image_um"] == pytest.approx((a["height_um"] - b["height_um"]).max(), rel=1e-12)


_LATER = {"shot": {"part": "impacts", "coverage": 0.95, "ball_radius_um": 100.0, "depth_um": 3.0},
          "thin film": {"part": "film", "thickness_um": 2.0, "smooth_um": 2.0},
          "thick film": {"part": "film", "thickness_um": 30.0, "smooth_um": 60.0},
          "rust": {"part": "rust", "count": 1, "radius_um": 50.0}, "peel": {"part": "peel", "count": 1, "radius_um": 60.0},
          "plateau": {"part": "plateau", "cut_frac": 0.3}, "grooves": {"part": "grooves"}, "material": {"part": "material", "name": "brass"}}


@pytest.mark.parametrize("later", sorted(_LATER))
@pytest.mark.parametrize("kind", sorted(_DEFECTS))
def test_the_truth_is_what_a_defect_leaves_in_the_finished_surface(kind, later):
    """Against the same surface grown without the defect (its step makes nothing, the others draw the same numbers)."""
    none = {"part": "spread", "name": "nothing"}
    base = {"part": "waviness", "sq_um": 0.05}
    a, b = (G.grow_surface([base, x, _LATER[later]], (96, 132), 2.0, 5) for x in (none, _DEFECTS[kind]))
    d = b["defects"][0]
    lost = a["height_um"] - b["height_um"]
    look = np.abs(a["reflectance"] - b["reflectance"]).max(axis=2) + (a["metal"] != b["metal"])
    top = G.grow_surface([base, _DEFECTS[kind]], (96, 132), 2.0, 5)["defects"][0]["depth_in_image_um"]
    m = d["mask"]
    assert d["remains"] is bool(m.any()) and d["area_in_image_um2"] == m.sum() * 4.0
    assert d["depth_in_image_um"] == pytest.approx(max(lost[m].max(), 0.0) if m.any() else 0.0, abs=1e-9)
    strong = (lost > 0.2 * top) | (a["metal"] != b["metal"])      # (the stain around rust is no part of its mask)
    assert not (strong & ~m).any()                                # what shows is in the mask
    if m.any():
        assert np.mean(((np.abs(lost) > 1e-4 * top) | (look > 1e-4))[m]) > 0.95      # and what is in the mask shows


def test_a_later_step_that_does_not_touch_a_defect_leaves_its_truth():
    for kind, step in _DEFECTS.items():
        a, b = (G.grow_surface([step] + x, (96, 132), 2.0, 5)["defects"][0] for x in ([], [{"part": "grooves"}]))
        assert np.array_equal(a["mask"], b["mask"]), kind
        for k in a:
            if k not in ("mask", "kind", "remains"):
                assert a[k] == pytest.approx(b[k], rel=1e-9), (kind, k)


def test_a_scratch_widened_by_plating_has_a_wider_mask():
    base = [{"part": "waviness", "sq_um": 0.05}]
    plate = {"part": "film", "thickness_um": 5.0, "smooth_um": 3.0}
    a, b = (G.grow_surface(base + [x, plate], (160, 200), 2.0, 3) for x in ({"part": "spread", "name": "x"}, {"part": "scratch"}))
    top = G.grow_surface(base + [{"part": "scratch"}], (160, 200), 2.0, 3)["defects"][0]["depth_in_image_um"]
    assert not ((a["height_um"] - b["height_um"] > 0.06 * top) & ~b["defects"][0]["mask"]).any()


def test_the_depth_of_a_peel_in_the_image_is_its_drop():
    film = [{"part": "film", "thickness_um": 30, "orange_peel_um": 2.0}]
    a, b = (G.grow_surface(film + x, (96, 96), 2.0, 4) for x in ([], [{"part": "peel", "radius_um": 60}]))
    d = b["defects"][0]
    assert d["depth_in_image_um"] == pytest.approx((a["height_um"] - b["height_um"])[d["mask"]].max(), rel=1e-12)
