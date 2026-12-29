# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""決められない理由の門 / Gates for the reasons of undecided answers.

1. 決まったかの鍵が偽なら理由が 1 件以上、真ならその鍵の理由は 0 件。
2. 理由の数は結果の数と一致。 3. 直し方のとおりにすると、その理由が消える。
4. 理由の無い結果には「記録されていません」とだけ答える。
"""
import json
import string

import numpy as np
import pytest
from scipy import ndimage

import armkin
import backends_color
import illumdesign
import jointeffort
import lightplan
import measure
import measuring1d
import metrology
import reasons
import roughcontact
import shapematch


# ---- 入力 / inputs
def outline(n=360, lobes=3, amplitude=2.0, noise=0.02, start=0.0, stop=360.0, seed=0, angles=None):
    a = np.radians(np.linspace(start, stop, n, endpoint=False) if angles is None else angles)
    r = 50 + amplitude * np.cos(lobes * a) + np.random.default_rng(seed).normal(0, noise, len(a))
    return np.column_stack((60 + r * np.sin(a), 60 + r * np.cos(a)))


def disk(contrast=0.6, noise=0.0, radius=30.0, ring=None, seed=0):
    y, x = np.mgrid[:120, :120]
    d = np.hypot(y - 60.2, x - 59.7)
    im = 0.2 + contrast * np.clip(radius + 0.5 - d, 0, 1)
    if ring:
        im = im + contrast * (np.clip(ring + 0.5 - d, 0, 1) - np.clip(radius + 0.5 - d, 0, 1)) * 0.97
    return ndimage.gaussian_filter(im, 0.8) + np.random.default_rng(seed).normal(0, noise, im.shape)


def circle(im, n=40, half=6.0, **kw):
    model = metrology.create_metrology_model()
    metrology.add_metrology_object_circle_measure(model, 60, 60, 30, n=n)
    return metrology.apply_metrology_model_select(model, im, measure_length=half, **kw)[0]


def stripe(cols=160, start=30, blur=0.8, noise=0.003):
    """端 start 列目から始まる帯 / A curved band. ``start`` shifts it against the frame."""
    y, x = np.mgrid[:110, :cols].astype(float)
    centre = 55 + 6 * np.sin((x - start) / 25)
    im = 0.2 + 0.6 * np.clip(6.5 - np.abs(y - centre), 0, 1)
    return ndimage.gaussian_filter(im, blur) + np.random.default_rng(1).normal(0, noise, im.shape)


def stripe_path(start=30, first=0, last=90):
    x = np.arange(first, last + 1, 2.0)
    return np.column_stack((55 + 6 * np.sin(x / 25), x + start))


def edge_image(noise=0.0, contrast=0.6):
    y, x = np.mgrid[:80, :80]
    im = 0.2 + contrast * np.clip(40.3 + 0.2 * (y - 40) - x + 0.5, 0, 1)
    return np.clip(ndimage.gaussian_filter(im, 1.2) + np.random.default_rng(3).normal(0, noise, im.shape), 0, None)


ARM = dict(armkin.arm_preset("ur5e"))
MASSES = [3.7, 8.4, 2.3, 1.2, 1.2, 0.2]
COM = np.zeros((6, 3))
TARGET = armkin.arm_fk(ARM, [0.3, -1.2, 1.5, -0.8, -1.4, 0.2])["tip"]


def posture(target=TARGET, **kw):
    return jointeffort.least_effort_pose(ARM, target, MASSES, COM, **kw)


def step(im):
    return backends_color._edges_sub_pix_step(im, 0.5, 0.5)


def found_codes(result, about=None):
    return {r["code"] for r in result["reasons"] if about in (None, r["about"])}


def lamp(*position):
    return illumdesign.light_source("point", position=position)


def lights(candidates=None, height=None, pitch=0.08, surface=None, angle=0.0, defect=None, **kw):
    """幅 0.32 mm・長さ 0.9 mm の溝の照明選び / Choice of a light for a groove 0.32 mm wide and 0.9 mm long."""
    candidates = candidates or {"across": lamp(0, 30, 21), "along": lamp(30, 0, 21)}
    height = np.zeros((24, 28)) if height is None else height
    defect = dict(dict(width_mm=0.32, depth_mm=0.08, length_mm=0.9, angle_deg=angle), **(defect or {}))
    return lightplan.light_plan(height, pitch, defect, candidates, pairs=False,
                                surface=surface or dict(albedo=0.68, roughness=1.0, f0=0.0), **kw)


def shiny(distance):
    """光る面に点の照明。距離は倍率。 / Point lights on a shiny face, at a multiple of their distance."""
    near = {"B": (-1.63, -2.2, 2.75), "C": (-0.47, -0.04, 0.94)}
    return lights({k: lamp(*(distance * x for x in v)) for k, v in near.items()}, np.zeros((8, 8)), 0.05,
                  dict(albedo=0.3, roughness=0.03, f0=0.5), 115.0,
                  dict(width_mm=0.135, depth_mm=0.0172, length_mm=0.106), noise=0.005)


def rough_part(noise):
    height = 0.002 * np.random.default_rng(0).normal(size=(24, 28))
    return lights({"steep": lamp(0, 10, 45), "low": lamp(0, 30, 8)}, height, noise=noise)


def slope(*names):
    """急な斜面。片側の照明は面の裏から当たる。 / A steep slope that the light "behind" cannot reach."""
    height = np.tile(np.arange(24.0)[:, None] * 2 - 23, (1, 28))
    every = {"front": lamp(0, 60, 51), "front 2": lamp(0, 70, 51), "behind": lamp(0, -60, 51)}
    return lights({name: every[name] for name in names}, height)


def turned(n_angles):
    return lights({"a": lamp(-14.3, -12.1, 34.1), "b": lamp(-24.5, 6.0, 31.3)}, angle=None, n_angles=n_angles)


def uneven(supersample):
    q = np.random.default_rng(5)
    pair = {k: lamp(*q.uniform(-30, 30, 2), q.uniform(8, 40)) for k in "ab"}
    angle = float(q.uniform(0, 180))
    return lights(pair, 0.001 * np.random.default_rng(5).normal(size=(24, 28)), angle=angle, supersample=supersample)


def close_pair(supersample):
    return lights({"a": lamp(0, 30, 21), "b": lamp(0, 30, 21.3)}, supersample=supersample)


# ---- 1: 鍵と理由 / keys and reasons agree
def check(result, decided):
    """decided: 結果の鍵 -> 決まったか / result key -> whether it is settled."""
    for key, settled in decided.items():
        entries = [r for r in result["reasons"] if r["about"] == key]
        assert bool(entries) != settled, (key, settled, entries)
    json.dumps(result["reasons"])
    for lang in reasons.LANGUAGES:
        assert reasons.explain_result(result, lang)


@pytest.mark.parametrize("seed", range(40))
def test_roundness_keys_agree_with_the_reasons(seed):
    rng = np.random.default_rng(seed)
    pts = outline(n=int(rng.choice([12, 20, 40, 60, 90, 360])), lobes=int(rng.integers(2, 11)),
                  amplitude=float(rng.choice([0, 0.3, 0.52, 2])), noise=float(rng.choice([0, 0.02, 0.4])),
                  stop=float(rng.choice([360, 360, 300, 150])), seed=seed)
    if rng.random() < 0.4:
        pts[rng.integers(0, len(pts), 2)] += 9
    if rng.random() < 0.3:
        pts = pts[rng.random(len(pts)) < 0.8]
    source = [None, 4, 8, 12][int(rng.integers(4))]
    r = measure.roundness_profile(pts, source_max_order=source)
    check(r, {"roundness_confirmed": r["roundness_confirmed"], "lobe_count": r["lobe_count"] is not None})


@pytest.mark.parametrize("seed", range(24))
def test_metrology_keys_agree_with_the_reasons(seed):
    rng = np.random.default_rng(seed)
    mask = None
    if rng.random() < 0.3:
        mask = np.zeros((120, 120), bool)
        mask[:int(rng.integers(20, 110))] = True
    im = disk(contrast=float(rng.choice([0, 0.04, 0.6])), noise=float(rng.choice([0, 0.02])),
              ring=float(rng.choice([0, 33])), seed=seed)
    model = metrology.create_metrology_model()
    metrology.add_metrology_object_circle_measure(model, 60, 60, 30, n=int(rng.choice([2, 4, 40])))
    metrology.add_metrology_object_line_measure(model, 30, 50, 30, 70, n=int(rng.choice([1, 2, 12])))
    metrology.add_metrology_object_rectangle2_measure(model, 60, 60, 0, 30, 30, n=8)
    metrology.add_metrology_object_ellipse_measure(model, 60, 60, 0, 30, 30, n=int(rng.choice([4, 30])))
    extent = float(rng.choice([0.3, 1.5, 2 * np.pi]))
    results = metrology.apply_metrology_model_select(
        model, im, transition=["all", "positive"][seed % 2], exclude_mask=mask, angle_range=(0.0, extent))
    for r in results:
        check(r, {"well_determined": r["well_determined"], "ambiguity_warning": not r["ambiguity_warning"]})
        assert "_near_ties" not in r
    assert reasons.explain_result(results)


def test_curved_width_keys_agree_with_the_reasons():
    cases = [dict(), dict(step=9.0), dict(min_contrast=0.7)]
    seen = set()
    for start, blur in ((30, 0.8), (-20, 0.8), (30, 5.0)):
        for kw in cases:
            path = stripe_path(start)
            r = measuring1d.measure_curved_width(stripe(start=start, blur=blur), path, search_radius=15, **kw)
            check(r, {"extrema_confirmed": all(r["extrema_confirmed"].values())})
            seen |= found_codes(r)
            for entry in r["reasons"]:
                kinds = [k for k, code in measuring1d._WIDTH_CODES.items() if code == entry["code"]]
                if kinds:
                    assert entry["values"]["count"] == np.count_nonzero(r["reason"] == kinds[0])
    assert {"out_of_frame", "step_too_coarse"} <= seen


def test_every_curved_width_reason_has_a_code():
    kinds = set(measuring1d._WidthReason) - {measuring1d._WidthReason.VALID}
    assert set(measuring1d._WIDTH_CODES) == kinds
    assert set(measuring1d._WIDTH_CODES.values()) <= set(reasons.codes())


def part(extra=False, cut=False, faint=False):
    y, x = np.mgrid[:140, :160]
    im = 0.2 + 0.6 * (np.clip(20.5 - abs(y - 70), 0, 1) * np.clip(40.5 - abs(x - 80), 0, 1))
    hole = np.clip(7.5 - np.hypot(y - 70, x - 95), 0, 1)
    im = im - (0 if cut else 0.15 if faint else 0.6) * hole
    return ndimage.gaussian_filter(im, 0.8)


def test_deformable_keys_agree_with_the_reasons():
    model = shapematch.create_shape_model(part()[40:100, 30:130])
    seen = set()
    for im in (part(), part(cut=True), part(faint=True), np.full((140, 160), 0.3), part()[:, :110]):
        r = shapematch.find_deformable_shape_model(model, im)
        if r["found"]:
            for hit in [r, *r["matches"]]:
                check(hit, {"trained_edges_confirmed": hit["trained_edges_confirmed"],
                            "field_confirmed": hit["field_confirmed"], "ambiguous": not hit["ambiguous"]})
                unseen = [p for p in hit["unconfirmed_parts"] if p.get("reason") != "low_contrast"]
                assert sum(e["values"]["count"] for e in hit["reasons"] if e["code"] == "taught_edge_unseen") == len(unseen)
        else:
            check(r, {"found": False})
            assert r["reasons"][0]["values"]["score"] == r["score"]
        seen |= found_codes(r)
    assert "no_match" in seen and seen & {"taught_edge_unseen", "taught_edge_faint"}


def test_edge_keys_agree_with_the_reasons():
    rgb = np.stack([edge_image(0.01), edge_image(0.02), edge_image()], -1)
    images = [edge_image(), edge_image(0.03), edge_image(0.1), np.full((40, 40), 0.5), disk()[:70]]
    results = [step(im) for im in images] + [backends_color._edges_color_sub_pix_dizenzo(rgb, 0.5, 0.5)]
    for r in results:
        if not r["cs"]:
            check(r, {"cs": False})
            continue
        refined, error = np.concatenate(r["refined"]), np.concatenate(r["standard_error"])
        check(r, {"refined": bool(refined.all()), "standard_error": not np.isnan(error).any(), "cs": True})
        assert sum(e["values"]["count"] for e in r["reasons"] if e["about"] == "refined") == np.count_nonzero(~refined)
        assert sum(e["values"]["count"] for e in r["reasons"] if e["about"] == "standard_error") == np.isnan(error).sum()


def test_posture_keys_agree_with_the_reasons():
    far = TARGET.copy()
    far[:3, 3] *= 9
    for r in (posture(), posture(far), posture(far[:3, 3]), posture(fixed_joints=[0], start_rad=[9, 0, 0, 0, 0, 0])):
        check(r, {"reached": r["reached"]})
    assert found_codes(posture(far)) == {"no_posture"}
    assert found_codes(posture(far[:3, 3])) == {"no_posture_found"}


def leak(width=3.0, depth=4e-5, pitch=0.01, pressed=1e-5, **kw):
    """傷のある面。幅は 0.01 mm 単位。 / A scratched face, width in units of 0.01 mm."""
    scale = 0.01 / pitch
    y = (np.arange(round(15 * scale)) + 0.5) / scale
    x = np.arange(round(20 * scale))
    # 面に 1 nm のうねり、荷重は N で力の釣り合いから。 / A 1 nm ripple, loaded by a force in N.
    height = np.where(np.abs(y - 7.3) < width / 2, -depth, 0.0)[:, None] + 1e-6 * np.cos(2 * np.pi * x / x.size)
    return roughcontact.rough_contact(height, pitch, E1_MPa=80, nu1=0, periodic=True, force_N=pressed, **kw)


def test_leak_keys_agree_with_the_reasons():
    seen, statuses = set(), set()
    for width in (0.0, 0.5, 1.0, 3.0):
        for depth in (1e-6, 4e-5):
            for pressed in (1e-5, 1e-3, 1e-2, 1.0):
                for noise in (0.0, 1e-6, 1e-4):
                    for most in (1, 2000):
                        r = leak(width, depth, pressed=pressed, height_noise_mm=noise, max_iter=most)["leak"]
                        check(r, {"status": r["status"] != "not resolved"})
                        statuses.add(r["status"])
                        seen |= found_codes(r)
                        for e in r["reasons"]:
                            assert e["where"] == list(r["weakest_spot"]["rc_mm"])
                            if e["code"] == "leak_too_narrow":
                                assert e["values"] == {"limit_mm": r["resolution_limit_mm"],
                                                       "target_mm": r["weakest_spot"]["required_pixel_mm"]}
                            if e["code"] == "leak_in_noise":
                                assert e["values"]["throat_mm"] == r["throat_mm"]
    assert statuses == {"path found", "no path wider than limit", "not resolved"}
    assert {"leak_too_narrow", "leak_in_noise", "barrier_in_noise", "iteration_limit"} <= seen


def test_more_directions_bring_the_lead_above_the_error():
    three = {"across": lamp(0, 30, 21), "along": lamp(30, 0, 21), "top": lamp(2, 1, 31)}
    assert "light_lead_below_error" in found_codes(lights(three, angle=None, n_angles=1))
    assert "light_lead_below_error" not in found_codes(lights(three, angle=None, n_angles=2))


def test_light_plan_keys_agree_with_the_reasons():
    one = {"across": lamp(0, 30, 21)}
    for r in (lights(), lights(one), lights(check_size=False), shiny(1), shiny(2), rough_part(0.003), slope("front", "behind"),
              turned(2), close_pair(1)):
        check(r, {"settled": r["settled"]})
        assert bool(r["reasons"]) == bool(r["settled_reasons"])
        for e in r["reasons"]:
            if e["code"] == "light_lead_below_error":
                assert e["values"]["margin"] == r["margin"] and e["values"]["error"] == r["score_error"]
            if e["code"] == "reflection_too_narrow":
                assert set(e["values"]["lights"].split(", ")) <= set(r["stability"]["finer_picture"]["too_narrow"])
    trials = rough_part(0.003)
    count = next(e["values"]["count"] for e in trials["reasons"] if e["code"] == "light_order_size")
    assert count == sum(not trial["holds"] for trial in trials["size_check"])


# ---- どの語も実際の入力で出る / every code is raised by a real input
def band(top, bottom, shape=(72, 100)):
    """水平の帯の画素面積 / Pixel area of a band with the given bounds, which may vary along the columns."""
    rows = np.arange(shape[0])[:, None]
    return np.broadcast_to(np.clip(np.minimum(rows + 0.5, bottom) - np.maximum(rows - 0.5, top), 0, 1), shape)


def width_of(image, row, first=12, last=87, **kw):
    return measuring1d.measure_curved_width(image, [[row, first], [row, last]], **kw)


def round_as_ellipse():
    model = metrology.create_metrology_model()
    metrology.add_metrology_object_ellipse_measure(model, 60, 60, 0, 30, 30, n=40)
    return metrology.apply_metrology_model_select(model, disk())[0]


def _through_band():
    image = band(28.7, 40.0, (72, 140))
    x = np.arange(140) - 70
    return width_of(np.maximum(image, band(34.3 + 0.4 * x - 10.34, 34.3 + 0.4 * x + 10.34, (72, 140))), 34.3, 12, 127,
                    polarity="bright")


def _streak():
    rows, cols = np.ogrid[:67, :101]
    streak = 0.15 * np.exp(-0.5 * ((rows - 34.2) / 0.8) ** 2) * (np.abs(cols - 36) <= 3)
    noise = np.random.default_rng(265).normal(0, 0.02, (67, 101))
    return width_of(0.35 + 0.96 * band(24.9, 40.3, (67, 101)) * 0.5 - streak + noise * 0.5, 32.6, 8, 92, min_contrast=0.05)


def _uneven():
    y = np.arange(72)[:, None] - 34.3
    return width_of(0.12 + 0.18 * band(24.0, 44.6) + 0.8 * np.exp(-0.5 * (y / 8) ** 2), 34.3, polarity="bright")


def _folded():
    y, x = np.ogrid[:89, :95]
    image = ndimage.gaussian_filter(np.clip(16.5 - np.hypot(y - 43.3, x - 46.6), 0, 1), 0.55)
    a = np.linspace(-0.67, 0.72, 60)
    return measuring1d.measure_curved_width(image, np.column_stack((43.3 + 3.8 * np.sin(a), 46.6 + 3.8 * np.cos(a))))


def _hidden_between():
    mask = np.ones((72, 100), bool)
    mask[27:29, 46] = False
    return width_of(ndimage.gaussian_filter(band(20.0, 35.0), 1.4), 27.5, 12, 84, step=4.0, mask=mask)


def _bump(amplitude=0.2, spread=3, noise=0.01):
    """90 度の所だけの出っ張り / A single bump at 90 degrees."""
    a = np.arange(360.0)
    r = 50 + amplitude * np.exp(-0.5 * ((a - 90) / spread) ** 2) + np.random.default_rng(0).normal(0, noise, 360)
    b = np.radians(a)
    return measure.roundness_profile(np.column_stack((60 + r * np.sin(b), 60 + r * np.cos(b))), source_max_order=8)


def _two_way_ellipse():
    y, x = np.ogrid[-18:19, -65:66]
    plate = np.where((y / 13) ** 2 + (x / 57) ** 2 <= 1, 0.8, 0.2)
    return shapematch.find_deformable_shape_model(shapematch.create_shape_model(plate), plate, angles=(180, 0), max_matches=2)


REAL_INPUTS = {
    "lights_tie": lambda: lights(dict.fromkeys(("a", "b"), lamp(0, 30, 21))),
    "light_order_size": lambda: rough_part(0.003),
    "near_edge": lambda: width_of(np.maximum(band(30.07, 39.47), band(39.57, 47.17)), 34.77, polarity="bright"),
    "no_direction": lambda: measuring1d.measure_curved_width(stripe(), [[55, 30], [55, 60], [55, 30]], search_radius=15),
    "edge_jump": lambda: width_of(band(27.67, 41.87 - 3.8 * ((np.arange(100) >= 28) & (np.arange(100) <= 68))), 34.77,
                                  polarity="bright"),
    "crossing": _through_band, "dip_inside": _streak, "uneven_light": _uneven, "tight_bend": _folded,
    "between_stations": _hidden_between, "deviation_local": _bump, "rival_pose": _two_way_ellipse,
    "order_above_limit": lambda: measure.roundness_profile(outline(lobes=7), source_max_order=4),
    "unresolved_jump": lambda: _bump(5, 3, 0.2),
    "rival_lobes": lambda: _bump(5, 10, 0.01),
    "no_edge": lambda: circle(disk(contrast=0.0)),
    "masked": lambda: circle(disk(), exclude_mask=np.ones((120, 120), bool)),
    "fit_failed": lambda: _open_square(),
    "contact_only_at_border": lambda: _touch(np.pad([[0.0]], ((0, 3), (0, 3)), constant_values=-2e-4), 1e-6),
    "barrier_incomplete": lambda: _touch(np.zeros((8, 12)), 0.0),
    "too_blurred": lambda: width_of(ndimage.gaussian_filter(band(29.9, 32.6), 1.8), 31.27),
    "no_match": lambda: _look_for(np.full((140, 160), 0.3)),
    "taught_edge_unseen": lambda: _look_for(part()[:, :110]),
    "taught_edge_faint": lambda: _look_for(part(faint=True)),
    "bend_unproven": lambda: _look_for(part()[:, :110]),
    "no_contour": lambda: step(np.full((40, 40), 0.5)),
    "points_at_border": lambda: step(disk()[:70]),
    "step_not_fitted": lambda: step(disk()[:70]),
    "error_unknown": lambda: step(disk()[:70]),
    "no_posture": lambda: posture(_far()),
    "no_posture_found": lambda: posture(_far()[:3, 3]),
    "leak_narrow_and_shallow": lambda: leak(1.0, height_noise_mm=1e-4)["leak"],
}


def _open_square():
    """右の辺が画面に無い正方形 / A square whose right side is missing."""
    image = np.full((120, 120), 0.2)
    image[40:81, 40:71] = 0.8
    model = metrology.create_metrology_model()
    metrology.add_metrology_object_rectangle2_measure(model, 60, 60, 0, 20, 20, n=8)
    return metrology.apply_metrology_model_select(model, image)[0]


def _touch(height, approach):
    return roughcontact.rough_contact(height, 0.02, E1_MPa=182, nu1=0, approach_mm=approach)["leak"]


def _tight_tolerance(tol):
    height = np.random.default_rng(122)
    n = int(height.integers(2, 10))
    return roughcontact.rough_contact(height.normal(0, 1e-4, (n, n + 3)), 0.01, E1_MPa=80, nu1=0, force_N=1e-4,
                                      tol=tol, max_iter=5000)["leak"]


def _far():
    target = TARGET.copy()
    target[:3, 3] *= 9
    return target


def _look_for(image):
    return shapematch.find_deformable_shape_model(shapematch.create_shape_model(part()[40:100, 30:130]), image)


def test_every_code_is_raised_by_a_real_input():
    """出る場面の無い語は表に置かない。 / A code that no input raises does not belong in the table."""
    assert set(REMEDIES) | set(REAL_INPUTS) == set(reasons.codes())


@pytest.mark.parametrize("code", sorted(REAL_INPUTS))
def test_a_real_input_raises_the_code(code):
    result = REAL_INPUTS[code]()
    assert code in found_codes(result)
    assert reasons.explain_result(result)


# ---- 2: 数の一致 / the numbers are those of the result
def test_the_numbers_are_those_of_the_result():
    r = measure.roundness_profile(outline(noise=0.8, amplitude=0.2), source_max_order=8)
    value = next(e["values"] for e in r["reasons"] if e["code"] == "below_noise")
    assert value == {"measured": r["fitted_peak_to_valley_px"], "limit": r["peak_to_valley_uncertainty_px"]}
    r = measure.roundness_profile(outline(stop=300), source_max_order=8)
    value = next(e["values"] for e in r["reasons"] if e["code"] == "partial_outline")
    assert value["missing_deg"] == float(np.diff(r["missing_arcs_deg"], axis=1).max())
    pts = outline()
    pts[[5, 200]] += 9
    r = measure.roundness_profile(pts, source_max_order=8)
    assert next(e["values"]["count"] for e in r["reasons"] if e["code"] == "stray_points") == len(r["stray_indices"]) == 2
    r = circle(disk(noise=0.02), angle_range=(0.0, 0.5))
    exceeded = [e["values"] for e in r["reasons"] if e["code"] == "uncertainty_too_large"]
    assert exceeded and all(v["measured"] == r["standard_uncertainty"][v["name"]] > v["limit"] for v in exceeded)
    r = circle(disk(contrast=0.03))
    weak = [d for d in r["dropped_points"] if d["reason"] == "below_threshold"]
    assert next(e["values"]["count"] for e in r["reasons"] if e["code"] == "low_contrast") == len(weak)


# ---- 3: 直し方が効く / following the remedy removes the reason
def _sparse():
    keep = np.r_[0:360:5]
    return np.delete(keep, [3, 4, 5, 6])


REMEDIES = {
    "partial_outline": lambda: (measure.roundness_profile(outline(n=250, stop=250), source_max_order=8),
                                measure.roundness_profile(outline(), source_max_order=8)),
    "stray_points": lambda: _strays(),
    "order_limit_missing": lambda: (measure.roundness_profile(outline()),
                                    measure.roundness_profile(outline(), source_max_order=8)),
    "order_limit_above_fit": lambda: (measure.roundness_profile(outline(), source_max_order=12),
                                      measure.roundness_profile(outline(), source_max_order=12, max_order=12)),
    "too_few_points": lambda: (measure.roundness_profile(outline(n=20), source_max_order=8),
                               measure.roundness_profile(outline(n=51), source_max_order=8)),
    "points_too_sparse": lambda: (measure.roundness_profile(outline(angles=_sparse()), source_max_order=8),
                                  measure.roundness_profile(outline(n=72), source_max_order=8)),
    "uneven_points": lambda: (measure.roundness_profile(outline(angles=np.delete(np.arange(0, 360, 2), 9)), source_max_order=8),
                              measure.roundness_profile(outline(n=180), source_max_order=8)),
    "below_noise": lambda: (measure.roundness_profile(outline(noise=0.5, amplitude=0.7), source_max_order=8),
                            measure.roundness_profile(outline(noise=0.02, amplitude=0.7), source_max_order=8)),
    "lobes_near_noise": lambda: (measure.roundness_profile(outline(noise=0.5, amplitude=0.45), source_max_order=8),
                                 measure.roundness_profile(outline(noise=0.01, amplitude=0.45), source_max_order=8)),
    "low_contrast": lambda: (circle(disk(contrast=0.03)), circle(disk(contrast=0.03), threshold=0.01)),
    "wrong_direction": lambda: (circle(disk(), transition="positive"), circle(disk(), transition="all")),
    "uncertainty_too_large": lambda: (circle(disk(noise=0.02), angle_range=(0.0, 0.6)),
                                      circle(disk(noise=0.02), angle_range=(0.0, 4.0))),
    "short_arc": lambda: _short_arc(),
    "rival_edge": lambda: _rival(),
    "out_of_frame": lambda: tuple(measuring1d.measure_curved_width(stripe(start=s), stripe_path(s), search_radius=15)
                                  for s in (-20, 30)),
    "step_too_coarse": lambda: tuple(measuring1d.measure_curved_width(stripe(), stripe_path(), search_radius=15, step=s)
                                     for s in (9.0, 1.0)),
    "iteration_limit": lambda: tuple(leak(3.0, pressed=1e-3, max_iter=m)["leak"] for m in (1, 2000)),
    "leak_in_noise": lambda: tuple(leak(3.0, height_noise_mm=n)["leak"] for n in (1e-4, 1e-6)),
    "barrier_in_noise": lambda: tuple(leak(0.0, pressed=1e-2, height_noise_mm=n)["leak"] for n in (1e-4, 1e-9)),
    "leak_too_narrow": lambda: tuple(leak(1.0, pitch=p)["leak"] for p in (0.01, 0.005)),
    "points_in_noise": lambda: (step(edge_image(0.1)), step(edge_image(0.002))),
    "lock_outside_range": lambda: (posture(fixed_joints=[0], start_rad=[9, 0, 0, 0, 0, 0]),
                                   posture(fixed_joints=[0], start_rad=[0.3, 0, 0, 0, 0, 0])),
}


def _strays():
    pts = outline()
    pts[[5, 200]] += 9
    before = measure.roundness_profile(pts, source_max_order=8)
    return before, measure.roundness_profile(np.delete(pts, before["stray_indices"], axis=0), source_max_order=8)


def _short_arc():
    im = disk(noise=0.02)
    for extent in np.arange(0.2, 1.6, 0.1):
        for n in (40, 120, 400):
            before = circle(im, n=n, angle_range=(0.0, float(extent)), max_uncertainty_px=5.0, max_uncertainty_rad=5.0)
            if "short_arc" in found_codes(before):
                return before, circle(im, n=n, angle_range=(0.0, 4.0), max_uncertainty_px=5.0, max_uncertainty_rad=5.0)
    raise AssertionError("no short arc")


def _rival():
    for ring in (32.0, 33.0, 34.0, 35.0):
        for noise in (0.01, 0.03):
            im = disk(noise=noise, ring=ring, seed=2)
            before = circle(im, half=9.0, max_uncertainty_px=0.5)
            if "rival_edge" in found_codes(before):
                return before, circle(im, half=2.0, max_uncertainty_px=0.5)
    # 同じ強さの縁が基準線の両側に並ぶ場合 / Two equal edges on either side of the taught circle.
    y, x = np.mgrid[:120, :120]
    d = np.hypot(y - 60, x - 60)
    im = 0.2 + 0.6 * (np.clip(34.5 - d, 0, 1) - np.clip(26.4 - d, 0, 1))
    im = ndimage.gaussian_filter(im, 0.8) + np.random.default_rng(0).normal(0, 0.01, im.shape)
    before = circle(im, half=9.0)
    model = metrology.create_metrology_model()
    metrology.add_metrology_object_circle_measure(model, 60, 60, 34, n=40)
    return before, metrology.apply_metrology_model_select(model, im, measure_length=3.0)[0]


REMEDIES.update({
    "only_one_light": lambda: (lights({"across": lamp(0, 30, 21)}), lights()),
    "checks_disabled": lambda: (lights(check_size=False), lights()),
    "finer_check_too_large": lambda: (lights(supersample=41), lights(supersample=3)),
    "light_order_noise": lambda: (rough_part(0.003), rough_part(0.001)),
    "light_order_direction": lambda: (turned(2), turned(12)),
    "light_order_finer": lambda: (uneven(1), uneven(6)),
    "reflection_too_narrow": lambda: (shiny(1), shiny(2)),
    "light_lead_unclear": lambda: (close_pair(1), close_pair(3)),
    "light_lead_below_error": lambda: (close_pair(1), close_pair(3)),
    "size_check_impossible": lambda: (lights(defect=dict(width_mm=0.164)),
                                      lights(None, np.zeros((48, 56)), 0.04, defect=dict(width_mm=0.164))),
    "part_mostly_dark": lambda: (slope("front", "behind"), slope("front", "front 2")),
    "uncertainty_from_noise": lambda: tuple(circle(disk(noise=n), max_uncertainty_px=0.03) for n in (0.1, 0.005)),
    "nearly_round": lambda: (round_as_ellipse(), circle(disk())),
    "not_converged": lambda: tuple(_tight_tolerance(t) for t in (1e-19, 1e-10)),
    "path_too_short": lambda: tuple(measuring1d.measure_curved_width(band(20.3, 34.6), [[27.4, 30], [27.4, 30 + n]])
                                    for n in (1.5, 40)),
})


def test_every_remedy_has_an_example():
    assert set(REMEDIES) == {code for code in reasons.codes() if reasons._TABLE[code][1] is not None}


@pytest.mark.parametrize("code", sorted(REMEDIES))
def test_following_the_remedy_removes_the_reason(code):
    before, after = REMEDIES[code]()
    assert code in found_codes(before)
    assert code not in found_codes(after)
    entry = next(r for r in before["reasons"] if r["code"] == code)
    assert entry["remedy"]


# ---- 4: 文 / wording
def test_the_table_is_complete_in_every_language():
    def names(sentence):
        return {part[1] for part in string.Formatter().parse(sentence) if part[1]}

    for code, (text, remedy) in reasons._TABLE.items():
        assert len(text) == len(reasons.LANGUAGES) and all(names(s) == names(text[0]) for s in text), code
        if remedy is not None:
            assert len(remedy) == len(reasons.LANGUAGES) and all(names(s) == names(remedy[0]) for s in remedy), code
    assert all(len(v) == len(reasons.LANGUAGES) for v in reasons._ABOUT.values())


@pytest.mark.parametrize("old", [{}, {"found": False}, [], [{"rms": 1.0}], None, 3.0, np.zeros(3)])
def test_an_old_result_says_that_nothing_was_recorded(old):
    assert reasons.explain_result(old) == "理由は記録されていません。"
    assert reasons.explain_result(old, "en") == "No reasons were recorded."


def test_small_numbers_are_written_without_an_exponent():
    assert [reasons._shown(v) for v in (3.95e-05, 2e-4, 0.0, -1.234e-6, 5.657, 12345.6, 7)] == [
        "0.0000395", "0.0002", "0", "-0.00000123", "5.66", "12346", "7"]


def test_explain_result():
    import fullseye

    settled = measure.roundness_profile(outline(), source_max_order=8)
    assert settled["roundness_confirmed"] and settled["lobe_count"] == 3 and settled["reasons"] == []
    assert fullseye.explain_result(settled) == "決まらなかった答えはありません。"
    text = fullseye.explain_result(measure.roundness_profile(outline()))
    assert text.count("\n") == 0 and text.startswith("真円度、山の数:") and "source_max_order" in text
    saved = json.loads(json.dumps({"reasons": measure.roundness_profile(outline())["reasons"]}))
    assert fullseye.explain_result(saved) == text
    later = {"reasons": [{"code": "of_a_later_version", "about": "new_key", "text": "A new reason.", "remedy": None}]}
    assert fullseye.explain_result(later) == "new_key: A new reason."
    with pytest.raises(ValueError, match="lang"):
        fullseye.explain_result(settled, "xx")
    with pytest.raises(KeyError):
        reasons.reason("no_such_code", "found")
    with pytest.raises(KeyError):
        reasons.reason("no_match", "no_such_key", score=0.0)
