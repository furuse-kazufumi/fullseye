# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""object_table / object_select / object_items / object_suggest: truth by formula, by other libraries, and at both ends of the size range."""
import gc
import json
import math
import os
import time
import tracemalloc
import warnings

import numpy as np
import pytest
from clockkit import limit

import fullseye as fs
import objitems
import objruns
import objtable
from blob2d import blob_features, blob_label

REL = 2.3e-10


def _shape(inside, size):
    """Picture of a shape given as a function of (row, col) from the centre."""
    c = (size - 1) / 2
    y, x = np.mgrid[:size, :size] - c
    return inside(y, x).astype(np.int32)


def _scene(seed, size=60, count=14):
    """Rectangles, discs and single pixels, painted over each other: labels with holes, gaps and pieces."""
    rng = np.random.default_rng(seed)
    lab = np.zeros((size, size), np.int32)
    y, x = np.mgrid[:size, :size]
    for k in range(1, count + 1):
        cy, cx, r = rng.integers(0, size), rng.integers(0, size), rng.integers(1, 12)
        lab[(y - cy) ** 2 + (x - cx) ** 2 <= r * r if k % 2 else (abs(y - cy) <= r) & (abs(x - cx) <= r // 2)] = k * 3
    lab[rng.integers(0, size, 9), rng.integers(0, size, 9)] = 100
    return lab


# ------------------------------------------------------------------------------------------------ truth by formula
def test_a_disc_an_ellipse_and_a_turned_rectangle_have_the_sizes_of_their_formulas():
    t = fs.object_table(_shape(lambda y, x: y * y + x * x <= 50.0 ** 2, 121), features="shape area anisometry")
    area, length = math.pi * 2500, 2 * math.pi * 50
    assert t["area"][0] == pytest.approx(area, rel=0.005)
    assert t["perimeter"][0] == pytest.approx(length, rel=0.01)
    assert t["circularity"][0] == pytest.approx(1.0, abs=0.02)
    assert t["roundness"][0] > 0.98 and t["anisometry"][0] == pytest.approx(1.0, abs=0.01)
    assert t["outer_radius"][0] == pytest.approx(50.0, abs=0.6) and t["inner_radius"][0] == pytest.approx(50.0, abs=0.6)
    a, b, w = 60.0, 20.0, math.radians(30)                  # 30 degrees clockwise on the screen
    t = fs.object_table(_shape(lambda y, x: ((x * math.cos(w) + y * math.sin(w)) / a) ** 2 + ((y * math.cos(w) - x * math.sin(w)) / b) ** 2 <= 1, 151),
                        features="shape phi")
    assert t["major"][0] == pytest.approx(2 * a, rel=0.01) and t["minor"][0] == pytest.approx(2 * b, rel=0.01)
    assert t["orientation_deg"][0] == pytest.approx(-30.0, abs=0.2) and t["phi"][0] == pytest.approx(-w, abs=0.004)
    assert t["eccentricity"][0] == pytest.approx(math.sqrt(1 - (b / a) ** 2), abs=0.002)
    t = fs.object_table(_shape(lambda y, x: (abs(x * math.cos(w) + y * math.sin(w)) <= 40) & (abs(y * math.cos(w) - x * math.sin(w)) <= 15), 121),
                        features="rect_length rect_width rect_angle_deg rect_fill solidity")
    assert t["rect_length"][0] == pytest.approx(80, abs=1.5) and t["rect_width"][0] == pytest.approx(30, abs=1.5)
    assert t["rect_angle_deg"][0] == pytest.approx(-30.0, abs=1.0) and t["solidity"][0] > 0.97


def test_a_ring_and_an_l_have_the_holes_and_the_hull_of_their_formulas():
    ring = _shape(lambda y, x: (y * y + x * x <= 900) & (y * y + x * x > 225), 81)
    t = fs.object_table(ring, features="holes area_holes euler_number connect_num solidity thickness_mean")
    assert (t["holes"][0], t["euler_number"][0], t["connect_num"][0]) == (1, 0, 1)
    assert t["area_holes"][0] == pytest.approx(math.pi * 225, rel=0.02)
    ell = np.zeros((60, 60), np.int32)
    ell[10:50, 10:20] = ell[40:50, 10:50] = 1
    t = fs.object_table(ell, features="area extent holes inner_width inner_height")
    assert (t["area"][0], t["holes"][0]) == (700, 0)
    assert t["extent"][0] == pytest.approx(700 / 1600, rel=REL)
    assert sorted((t["inner_width"][0], t["inner_height"][0])) == [10, 40]


def test_a_ball_an_ellipsoid_and_a_box_have_the_sizes_of_their_formulas():
    z, y, x = np.mgrid[:50, :50, :50] - 24.5
    ball = (z * z + y * y + x * x <= 20.0 ** 2).astype(np.int32)
    t = fs.object_table(ball)
    assert t["volume"][0] == pytest.approx(4 / 3 * math.pi * 8000, rel=0.01)
    assert t["surface_area_crofton"][0] == pytest.approx(4 * math.pi * 400, rel=0.02)
    assert t["sphericity_crofton"][0] == pytest.approx(1.0, abs=0.02)
    hollow = ball.copy()
    hollow[22:27, 22:27, 22:27] = 0
    assert fs.object_table(hollow, features="cavities tunnels")["cavities"].tolist() == [1]
    long = ((z / 6) ** 2 + (y / 8) ** 2 + (x / 22) ** 2 <= 1).astype(np.int32)
    t = fs.object_table(long, features="axis1 axis2 axis3")
    assert [t["axis%d" % k][0] for k in (1, 2, 3)] == pytest.approx([44, 16, 12], rel=0.03)


def test_spacing_turns_lengths_and_areas_into_the_unit_and_its_absence_is_said():
    lab = _scene(1)
    px, mm = fs.object_table(lab), fs.object_table(lab, spacing=0.5)
    for name, power in (("area", 2), ("perimeter", 1), ("feret_max", 1), ("circularity", 0), ("row", 0)):
        np.testing.assert_allclose(mm[name], px[name] * 0.5 ** power, rtol=REL)
    assert px["units"]["area"] == "px^2" and any("no spacing" in n for n in px["notes"])
    assert not any("no spacing" in n for n in mm["notes"])
    vol = np.zeros((12, 12, 12), np.int32)
    vol[2:6, 2:6, 2:6] = 1
    assert fs.object_table(vol, features="volume", spacing=(2.0, 1.0, 1.0))["volume"].tolist() == [128.0]
    with pytest.raises(ValueError, match="spacing"):
        fs.object_table(lab, spacing=0)


# ------------------------------------------------------------------------------------------ the answers of the other functions
def test_items_shared_with_blob_features_have_its_values():
    shared = ("area", "row", "col", "perimeter", "major", "minor", "eccentricity", "circularity", "extent", "solidity", "holes",
              "touches_border", "equiv_diameter")
    checked = 0
    for seed in range(8):
        lab = _scene(seed)
        ours, old = fs.object_table(lab, features=shared), blob_features(lab)
        assert ours["label"].tolist() == np.asarray(old["label"]).tolist()
        for name in shared:
            there = ~np.isnan(ours[name].astype(float))
            np.testing.assert_allclose(ours[name][there].astype(float), np.asarray(old[name], float)[there], rtol=1e-9, atol=1e-9, err_msg=name)
            checked += int(there.sum())
        t = fs.object_table(lab, features="row_min row_max col_min col_max orientation_deg")
        for name, there, less in (("row_min", "bbox_r0", 0), ("col_min", "bbox_c0", 0), ("row_max", "bbox_r1", 1), ("col_max", "bbox_c1", 1)):
            assert t[name].tolist() == (np.asarray(old[there]) - less).tolist()              # the last pixel, not the one after it
        turned = (t["orientation_deg"] + np.degrees(old["angle"]) + 90) % 180 - 90            # blob_features turns clockwise
        assert np.nanmax(np.abs(turned)) < 1e-7
    assert checked > 900


def test_angles_are_degrees_counter_clockwise():
    lab = np.zeros((60, 60), np.int32)
    for i in range(20):
        lab[40 - i, 10 + i:13 + i] = 1                       # rises to the right: +45
    lab[36:46, 8:16] = 1                                     # its heavy end is at the lower left
    t = fs.object_table(lab, features="orientation_deg direction_deg rect_angle_deg phi orientation")
    assert 0 < t["orientation_deg"][0] < 90 and 0 < t["rect_angle_deg"][0] < 90
    assert t["direction_deg"][0] == pytest.approx(t["orientation_deg"][0])                   # the thin end is the farther one
    assert fs.object_table(lab[::-1, ::-1], features="direction_deg")["direction_deg"][0] == pytest.approx(t["orientation_deg"][0] - 180)
    assert (t["phi"][0], t["orientation"][0]) == pytest.approx((math.radians(t["orientation_deg"][0]), math.radians(t["direction_deg"][0])))
    shown = fs.object_table(lab)["columns"]
    assert {"orientation_deg", "direction_deg", "rect_angle_deg"} <= set(shown) and not {"phi", "orientation", "rect2_phi"} & set(shown)
    d = fs.object_items()
    for name, unit in zip(d["name"], d["unit"]):
        if name.endswith("_deg"):
            assert unit == "deg" and d["period"][d["name"].index(name)] == (360 if name == "direction_deg" else 180)
    for lang in objitems.LANGUAGES:
        assert all("HALCON" in objitems.item_text(n, lang) and "_deg" in objitems.item_text(n, lang) for n in ("phi", "orientation"))


@pytest.mark.parametrize("deg", [30, -30, 75, 45])
def test_every_angle_of_a_turned_rectangle_has_the_same_sign(deg):
    t = math.radians(deg)
    y, x = np.mgrid[:241, :241] - 120.0
    along, across = x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t)
    form = (abs(along) <= 80) & (abs(across) <= 25)
    tip = form | ((along > 0) & (along <= 100) & (abs(across) <= 3))             # a thin end in the direction *deg*
    table = fs.object_table([form, tip], image=np.ones(form.shape), features="shape phi orientation rect2_phi phi_gray")
    items = [n for n in table["columns"] if objitems.ITEMS.get(n) and objitems.ITEMS[n].period]
    assert set(items) == {"orientation_deg", "direction_deg", "rect_angle_deg", "phi", "orientation", "rect2_phi", "phi_gray"}
    assert len(items) == 7
    for name in items:
        values = table[name] if name.endswith("_deg") else np.degrees(table[name])
        if name in ("direction_deg", "orientation"):
            assert np.isnan(values[0])                       # both ends are alike
            values = values[1:]
        assert values[0] == pytest.approx(deg, abs=0.6), name
    # the formula that HALCON prints for elliptic_axis: Phi = -0.5 atan2(2 M11, M02 - M20)
    r, c = np.nonzero(form)
    r, c = r - r.mean(), c - c.mean()
    assert table["phi"][0] == pytest.approx(-0.5 * math.atan2(2 * (r * c).sum(), (c * c).sum() - (r * r).sum()), rel=1e-9)


def test_a_condition_understands_halcon_s_names_of_the_place():
    lab = _scene(12)
    ours = fs.object_select(lab, "row_min >= 20 and col_max < 90 and col > 5")
    theirs = fs.object_select(lab, "row1 >= 20 and column2 < 90 and column > 5")
    assert ours["found"] and ours["labels"].tolist() == theirs["labels"].tolist()
    assert not {"row1", "column2", "column"} & set(theirs["table"]["columns"])
    number = int(ours["labels"][0])
    assert fs.object_select(lab, f"nearest({number}, 2, row1, area)")["labels"].tolist() == fs.object_select(
        lab, f"nearest({number}, 2, row_min, area)")["labels"].tolist()
    with pytest.raises(ValueError, match="row_min"):
        fs.object_table(lab, features="row1")
    vol = np.zeros((4, 9, 9), np.int32)
    vol[1:3, 2:6, 3:8] = 1
    t = fs.object_table(vol, features="x_min x_max y_min y_max z_min z_max")
    assert [int(t[n][0]) for n in ("z_min", "z_max", "y_min", "y_max", "x_min", "x_max")] == [1, 2, 2, 5, 3, 7]


def test_convexity_is_that_of_realrun():
    from realrun import family, hull
    for seed in range(4):
        lab = _scene(seed)
        t = fs.object_table(lab, features="area convexity")
        big = t["area"] >= 3
        theirs = np.array(hull.convexity(family.from_labels(lab), family="each"))[t["label"] - 1]        # it counts the empty numbers too
        assert t["convexity"][big] == pytest.approx(theirs[big], rel=REL)


@pytest.mark.parametrize("form", ["labels", "volume", "colour"])
def test_contrast_is_the_difference_to_the_nearest_background(form):
    from scipy import ndimage as ndi
    rng = np.random.default_rng(3)
    lab = _scene(2, size=60) if form != "volume" else np.stack([_scene(s, size=24) for s in (1, 1, 2)])
    grey = rng.random(lab.shape)
    # slow truth: steps in the background from each region, the nearest region wins, then the first
    cross, names = ndi.generate_binary_structure(lab.ndim, 1), np.unique(lab[lab > 0])
    owner = lab.copy()
    for k in range(3):
        grown = owner.copy()
        for n in names[::-1]:
            grown[ndi.binary_dilation(owner == n, cross) & (owner == 0)] = n
        owner = grown
    ring = np.where(lab == 0, owner, 0)
    image = np.stack([grey] * 3, -1) if form == "colour" else grey
    t = fs.object_table(lab, image=image, features="contrast_gray mean_gray")
    assert len(t["label"]) == len(np.unique(lab[lab > 0])) >= 1
    for i, n in enumerate(t["label"].tolist()):
        truth = grey[lab == n].mean() - grey[ring == n].mean() if (ring == n).any() else np.nan
        assert t["contrast_gray"][i] == pytest.approx(truth, abs=1e-12, nan_ok=True)
    # a choice does not turn the other regions into background, nor do the portions change anything
    some = t["label"][::3]
    assert fs.object_table(lab, image=image, features="contrast_gray", only=some.tolist())["contrast_gray"].tolist() == pytest.approx(
        t["contrast_gray"][::3].tolist(), nan_ok=True)
    low = float(np.nanmedian(t["contrast_gray"]))
    r = fs.object_select(lab, {"area" if lab.ndim == 2 else "volume": (4, None), "contrast_gray": (low, None)}, image=image)
    size = np.bincount(lab.ravel())[t["label"]]
    assert r["labels"].tolist() == t["label"][(size >= 4) & (t["contrast_gray"] >= low)].tolist()


def test_contrast_without_background_has_a_reason():
    lab = np.ones((6, 6), np.int32)
    lab[:, 3:] = 2
    t = fs.object_table(lab, image=np.eye(6), features="contrast_gray")
    assert np.isnan(t["contrast_gray"]).all() and "no free pixel" in t["missing"]["contrast_gray"][0]["reason"]


def test_hu_s_invariants_are_those_of_opencv():
    cv2 = pytest.importorskip("cv2")
    lab = _scene(4)
    t = fs.object_table(lab, features="area hu1 hu2 hu3 hu4 hu5 hu6 hu7")
    big = [i for i in range(t["n"]) if t["area"][i] >= 3]
    assert len(big) > 5
    ours = [[t["hu%d" % k][i] for k in range(1, 8)] for i in big]
    theirs = [cv2.HuMoments(cv2.moments((lab == t["label"][i]).astype(np.uint8), binaryImage=True)).ravel() for i in big]
    np.testing.assert_allclose(ours, theirs, rtol=1e-7, atol=1e-12)


def test_grey_and_colour_items_are_the_statistics_of_the_pixels():
    lab = _scene(3)
    rng = np.random.default_rng(0)
    grey = rng.integers(0, 256, lab.shape, np.uint8)
    rgb = rng.random((*lab.shape, 3))
    t = fs.object_table(lab, image=grey, features="gray")
    c = fs.object_table(lab, image=rgb, features="mean_r mean_g mean_b deviation_g")
    assert t["n"] > 5
    for i, k in enumerate(t["label"].tolist()):
        v = grey[lab == k].astype(float)
        assert (t["min_gray"][i], t["max_gray"][i], t["sum_gray"][i]) == (v.min(), v.max(), v.sum())
        assert [t["mean_gray"][i], t["deviation_gray"][i], t["median_gray"][i]] == pytest.approx([v.mean(), v.std(), np.median(v)], rel=1e-9)
        p = np.bincount(grey[lab == k]) / v.size
        assert t["entropy_gray"][i] == pytest.approx(-(p[p > 0] * np.log2(p[p > 0])).sum(), abs=1e-9)
        assert [c["mean_r"][i], c["mean_g"][i], c["mean_b"][i]] == pytest.approx(rgb[lab == k].mean(0).tolist(), rel=1e-9)
        assert c["deviation_g"][i] == pytest.approx(rgb[lab == k][:, 1].std(), rel=1e-9)
    with pytest.raises(ValueError, match="image"):
        fs.object_table(lab, features="mean_gray")


# ------------------------------------------------------------------------------------------ overlap, choice, order
def test_overlapping_regions_are_measured_with_all_their_pixels():
    a = np.zeros((40, 40), bool)
    b = a.copy()
    a[5:25, 5:25] = True
    b[15:35, 15:35] = True
    both = fs.object_table([a, b], features="area row holes solidity")
    assert both["area"].tolist() == [400, 400] and both["label"].tolist() == [1, 2]
    import realrun
    family = realrun.RunFamily.from_runsets([realrun.RunSet.from_dense(m) for m in (a, b)])
    for form in (np.stack([a, b]), family):
        t = fs.object_table(form, features="area row holes solidity")
        assert [t[n].tolist() for n in t["columns"]] == [both[n].tolist() for n in both["columns"]]
    left = fs.object_select(family, "row > 20")
    assert left["labels"].tolist() == [2] and fs.object_table(left["regions"], features="row")["row"].tolist() == [24.5]
    kept = fs.object_select([a, b], "row < 20")["regions"]
    assert len(kept) == 1 and np.array_equal(kept[0], a)


def test_only_and_sort_change_the_rows_and_nothing_else():
    lab = _scene(5)
    whole = fs.object_table(lab)
    some = whole["label"][::2]
    part = fs.object_table(lab, only=some, sort="-area")
    assert part["area"].tolist() == sorted(part["area"].tolist(), reverse=True)
    place = np.searchsorted(whole["label"], part["label"])
    for name in part["columns"]:
        np.testing.assert_array_equal(part[name], whole[name][place], err_msg=name)
    assert fs.object_table(lab, features="area", sort="row")["columns"] == ["label", "area"]
    assert fs.object_table(lab, features="area", sort="-label")["label"].tolist() == whole["label"][::-1].tolist()


def test_measuring_in_portions_gives_the_same_table(monkeypatch):
    lab = _scene(7)
    grey = np.random.default_rng(1).random(lab.shape)
    ask = dict(image=grey, features="basic shape moments gray texture", sort="-area")
    whole = fs.object_table(lab, **ask)
    monkeypatch.setattr(objtable, "_PORTION", 25)
    cut = fs.object_table(lab, **ask)
    for name in whole["columns"]:
        np.testing.assert_array_equal(whole[name], cut[name], err_msg=name)


# ------------------------------------------------------------------------------------------ small regions, no regions
def test_what_a_pixel_cannot_have_is_nan_with_the_reason_never_0_or_1():
    lab = np.zeros((20, 20), np.int32)
    lab[2, 2] = 1
    lab[5, 5:7] = 2
    lab[8:18, 9] = 3
    t = fs.object_table(lab)
    for name in ("circularity", "solidity", "orientation_deg", "roundness", "eccentricity"):
        assert np.isnan(t[name][0]), name
        assert [m["reason"] for m in t["missing"][name] if 1 in m["labels"].tolist()] == ["fewer than %d pixels: too small to tell" % objitems.ITEMS[name].least]
    assert t["area"].tolist() == [1, 2, 10] and t["width"].tolist() == [1, 2, 1]
    assert t["orientation_deg"][2] == 90.0                          # never -90
    square = np.zeros((30, 30), np.int32)
    square[5:25, 5:25] = 1
    assert np.isnan(fs.object_table(square)["orientation_deg"][0])         # a square has no long side
    assert [n for n in t["columns"] if t[n].dtype.kind == "f" and np.isinf(t[n]).any()] == []


@pytest.mark.parametrize("nothing", [np.zeros((8, 8), np.int32), np.zeros((0, 0), np.int32), [], np.zeros((0, 8, 8), bool), np.zeros((3, 8, 8), np.int32),
                                     [np.zeros((8, 8), bool)] * 2],
                         ids=["blank", "no pixel", "empty list", "no mask", "blank volume", "empty masks"])
def test_no_region_gives_an_empty_table_and_an_empty_choice_with_a_word(nothing):
    volume = isinstance(nothing, np.ndarray) and nothing.ndim == 3 and nothing.dtype != bool
    t = fs.object_table(nothing)
    assert t["n"] == 0 and len(t["columns"]) > 20
    assert {len(t[n]) for n in t["columns"]} == {0}
    s = fs.object_select(nothing, "volume > 5" if volume else "area > 5 then top(area, 2)")
    assert s["found"] is False and s["labels"].size == 0 and "there is no region" in s["notes"]


# ------------------------------------------------------------------------------------------ very many, very unequal
def _million():
    side = 400 if os.environ.get("CI") else 2000
    lab = np.zeros((side, side), np.int32)
    lab[::2, ::2] = np.arange(1, (side // 2) ** 2 + 1).reshape(side // 2, -1)
    return lab


def test_a_million_single_pixels_are_measured_and_chosen_without_a_loop():
    lab = _million()
    count = int(lab.max())
    fs.object_table(lab[:20, :20])
    begun = time.perf_counter()
    t = fs.object_table(lab, features="basic")
    s = fs.object_select(lab, "area < 5 and row > 100", sort="-col")
    spent = time.perf_counter() - begun
    assert t["n"] == count and (t["area"] == 1).all()
    assert len(s["labels"]) == int((lab[101:] > 0).sum())
    assert spent < limit(20, most=60)                                   # about 1 s here; a loop over the regions needs minutes
    tracemalloc.start()
    try:
        fs.object_table(lab, features="basic")
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 10 * lab.nbytes + 3e7                 # one full-size mask per region would be 10^6 times the picture


def test_the_whole_default_table_needs_little_more_than_its_answer():
    lab = _million()
    fs.object_table(lab[:20, :20])
    gc.collect()
    gc.disable()                                        # what only the collector would free counts too
    tracemalloc.start()
    try:
        t = fs.object_table(lab)
        held, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
        gc.enable()
    answer = sum(t[n].nbytes for n in t["columns"])
    assert held < 1.2 * answer
    assert peak < answer + 5 * lab.nbytes + 3e7


def test_a_long_job_is_announced_once_for_all_portions(monkeypatch):
    lab = _scene(31, size=200, count=60)
    monkeypatch.setattr(objtable, "_PORTION", 40)
    monkeypatch.setattr(objtable, "_HEAVY_SECONDS", 0.0)
    ticks = iter(range(10 ** 9))
    monkeypatch.setattr(objtable.time, "perf_counter", lambda: float(next(ticks)))
    with pytest.warns(UserWarning, match="region by region") as said:
        fs.object_table(lab, features="inner_width inner_height")
    assert len(said) == 1


def test_single_pixels_next_to_a_huge_region():
    side = 600
    lab = np.ones((side, side), np.int32)
    lab[::3, ::3] = 0
    lab[1::30, 1::30] = np.arange(2, 402).reshape(20, 20)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        t = fs.object_table(lab)
    assert t["n"] == 401 and t["area"][0] == (lab == 1).sum() and (t["area"][1:] == 1).all()
    assert fs.object_select(lab, "area > 1 then top(area, 1)")["labels"].tolist() == [1]


# ------------------------------------------------------------------------------------------ the choice
def test_conditions_of_every_kind_agree_with_the_table():
    lab = _scene(11)
    t = fs.object_table(lab)
    a, r, n = t["area"], t["row"], t["label"]
    ask = {"area > 40 and row < 30": (a > 40) & (r < 30), "area > 150 or row >= 40": (a > 150) | (r >= 40),
           "not (area in [20, 200])": ~((a >= 20) & (a <= 200)), "area not in [20, 200]": (a < 20) | (a > 200),
           "(area > 40 or row < 10) and col > 20": ((a > 40) | (r < 10)) & (t["col"] > 20)}
    seen = set()
    for text, truth in ask.items():
        s = fs.object_select(lab, text)
        assert s["labels"].tolist() == n[truth].tolist(), text
        assert s["dropped"].tolist() == n[~truth].tolist(), text
        assert np.array_equal(s["regions"], np.where(np.isin(lab, n[truth]), lab, 0))
        assert set(s["reasons"]) == set(s["dropped"].tolist())
        seen.add(len(s["labels"]))
    assert len(seen) > 2
    assert fs.object_select(lab, "top(area, 2)")["labels"].tolist() == sorted(n[np.argsort(-a, kind="stable")[:2]].tolist())


def test_the_order_of_cheap_and_dear_conditions_does_not_matter():
    lab = _scene(13)
    one = fs.object_select(lab, "area > 30 and solidity > 0.8 and inner_radius > 2")
    two = fs.object_select(lab, "inner_radius > 2 and solidity > 0.8 and area > 30")
    t = fs.object_table(lab)
    truth = t["label"][(t["area"] > 30) & (t["solidity"] > 0.8) & (t["inner_radius"] > 2)].tolist()
    assert one["labels"].tolist() == two["labels"].tolist() == truth
    assert 0 < len(truth) < t["n"]
    assert set(one["reasons"]) == set(two["reasons"])
    best = fs.object_select(lab, "area > 30 then top(solidity, 2)")["labels"].tolist()        # the best among those left, not of all
    left = t["area"] > 30
    assert best == sorted(t["label"][left][np.argsort(-t["solidity"][left], kind="stable")[:2]].tolist())


def test_numbers_stay_unless_new_ones_are_asked_for():
    lab = _scene(17)
    s = fs.object_select(lab, "area > 60")
    r = fs.object_select(lab, "area > 60", renumber=True, sort="-area")
    assert set(np.unique(s["regions"])) - {0} == set(s["labels"].tolist())
    assert sorted(set(np.unique(r["regions"])) - {0}) == list(range(1, len(r["labels"]) + 1))
    assert np.array_equal(r["regions"] == 1, lab == r["labels"][0])


def test_a_missing_value_drops_the_region_and_is_named():
    lab = np.zeros((40, 40), np.int32)
    lab[5:20, 5:20] = 4
    lab[30, 30] = 9
    s = fs.object_select(lab, "circularity > 0.5")
    assert s["labels"].tolist() == [4] and s["undecided"].tolist() == [9] and 9 in s["reasons"]
    assert fs.object_select(lab, "circularity > 0.5 or area < 3")["labels"].tolist() == [4, 9]


def test_a_sample_is_named_by_its_region_number():
    lab = np.zeros((40, 100), np.int32)
    for k, (w, h) in enumerate(((10, 10), (11, 10), (30, 4), (10, 11)), 1):
        lab[5:5 + h, 25 * k - 24:25 * k - 24 + min(w, 24)] = 10 * k
    assert fs.object_select(lab, "nearest(10, 3, width, height)")["labels"].tolist() == [10, 20, 40]
    assert fs.object_select(lab, "like(10, 15%, width, height)")["labels"].tolist() == [10, 20, 40]
    with pytest.raises(ValueError, match="not among the regions"):
        fs.object_select(lab, "nearest(1, 3, width, height)")


def test_unknown_names_and_code_are_refused():
    lab = _scene(2)
    with pytest.raises(ValueError, match="did you mean area"):
        fs.object_select(lab, "aera > 5")
    with pytest.raises(ValueError, match="there it is 'volume'"):
        fs.object_select(np.ones((4, 4, 4), np.int32), "area > 5")
    for text in ("__import__('os').getcwd()", "area.real > 1", "area > 5; row", "lambda: 1"):
        with pytest.raises(ValueError):
            fs.object_select(lab, text)
    with pytest.raises(ValueError, match="mask"):
        fs.object_table(lab > 0)


def test_the_same_condition_works_on_a_volume():
    vol = np.zeros((20, 40, 40), np.int32)
    vol[2:12, 2:12, 2:12] = 1
    vol[2:4, 20:38, 20:38] = 2
    vol[15, 5, 5] = 3
    s = fs.object_select(vol, "volume > 5 and box_fill > 0.9 and isotropy > 0.5")
    assert s["labels"].tolist() == [1] and s["regions"].shape == vol.shape


# ------------------------------------------------------------------------------------------ dictionary
def test_every_item_is_explained_once_in_seven_languages_and_can_be_computed():
    given = {n for n, _ in objtable._GIVES}
    assert given == set(objitems.ITEMS) and len(given) > 150
    lab = _scene(19)
    picture = np.random.default_rng(3).integers(0, 256, (*lab.shape, 3), np.uint8)
    two = fs.object_table(lab, image=picture, features="all", pattern=np.pad(np.ones((4, 4), bool), ((0, 56), (0, 56))))
    three = fs.object_table(np.stack([lab, lab]), image=np.stack([picture, picture]), features="all")
    listed = fs.object_items()
    assert set(two["columns"]) | set(three["columns"]) == {"label"} | set(listed["name"])
    for lang in ("en", "ja", "zh", "tw", "ko", "de", "hi"):
        texts = fs.object_items(lang=lang)["definition"]
        assert len(texts) == len(given) and [x for x in texts if len(x) < 2] == []
        if lang not in ("en", "tw", "zh"):
            assert list(texts) != list(listed["definition"])


# ------------------------------------------------------------------------------------------ proposal from samples
def test_a_proposal_keeps_the_good_samples_and_says_when_it_may_be_chance():
    lab = np.zeros((60, 400), np.int32)
    rng = np.random.default_rng(0)
    for k in range(20):
        w = 5 + k % 3 if k < 10 else 12 + k % 3
        h = int(rng.integers(6, 14))
        lab[5:5 + h, 20 * k + 1:20 * k + 1 + w] = k + 1
    good, bad = list(range(1, 11)), list(range(11, 21))
    r = fs.object_suggest(lab, good, bad, features="width height area")
    assert r["separable"] and r["sure"] and r["chance"] < 0.05
    assert fs.object_select(lab, r["where"])["labels"].tolist() == good
    few = fs.object_suggest(lab, good[:2], bad[:2], features="width height area")
    assert not few["sure"] and any("not certain" in n for n in few["notes"])
    same = fs.object_suggest(np.where(lab > 0, lab, 0), [1, 4, 7], [1 + 1, 5, 8], features="holes")
    assert not same["separable"] and same["where"] == "" and any("cannot divide" in n for n in same["notes"])
    with pytest.raises(ValueError, match="good and as bad"):
        fs.object_suggest(lab, [1], [1])


# ------------------------------------------------------------------------------------------ command line
def _cli(capsys, *args):
    import imgevolve
    parser = imgevolve._argument_parser() if hasattr(imgevolve, "_argument_parser") else None
    a = parser.parse_args(["objects", *map(str, args)])
    assert a.fn(a) == 0
    return capsys.readouterr().out


def test_the_command_gives_the_numbers_of_the_function(tmp_path, capsys):
    lab = _scene(23)
    path = tmp_path / "labels.npy"
    np.save(path, lab)
    where = "area > 40 and solidity > 0.7"
    s = fs.object_select(lab, where)
    out, table = tmp_path / "kept.png", tmp_path / "t.csv"
    r = json.loads(_cli(capsys, path, "--where", where, "--json", "--out", out, "--table", table))
    assert r["labels"] == s["labels"].tolist() and r["dropped"] == s["dropped"].tolist() and r["labels"]
    assert r["table"]["solidity"] == pytest.approx(s["table"]["solidity"].tolist(), rel=REL)
    again = json.loads(_cli(capsys, out, "--labels", "--features", "area", "--json"))
    assert again["labels"] == r["labels"]
    assert len(table.read_text(encoding="utf-8-sig").splitlines()) == len(r["labels"]) + 2
    y, x = np.argwhere(lab == r["labels"][0])[0]
    assert json.loads(_cli(capsys, path, "--at", "%d,%d" % (x, y), "--json"))["labels"] == [r["labels"][0]]
    box = json.loads(_cli(capsys, path, "--area", "0,0,30,30", "--touch", "--json"))["labels"]
    assert box == (np.unique(lab[:30, :30])[1:]).tolist()


def test_the_command_does_not_take_a_photo_for_labels(tmp_path, capsys):
    path = tmp_path / "photo.npy"
    np.save(path, np.random.default_rng(0).integers(0, 255, (50, 50), np.uint8))
    with pytest.raises(SystemExit, match="grey picture"):
        _cli(capsys, path)
    mask = tmp_path / "mask.npy"
    np.save(mask, (_scene(2) > 0).astype(np.uint8) * 255)
    r = json.loads(_cli(capsys, mask, "--json"))
    assert len(r["labels"]) == int(blob_label(_scene(2) > 0).max()) and any("a mask" in n for n in r["notes"])


def test_the_mcp_server_takes_conditions_and_nothing_else_in_their_place():
    from fullseye.mcp.server import _check_isolated_param
    row = {"name": "where", "kind": "text", "required": True}
    good = ["area > 200 and circularity > 0.8", "area in [100, 500] or not (row <= 3)", "area > 50 then top(circularity, 3)", "like(7, 10%, area)"]
    assert [_check_isolated_param("object_select", row, text) for text in good] == [None] * 4
    bad = ["__import__('os')", "area > 1; row", "area >", "area > 1" + " and area > 1" * 60, "../x", 5, None, ["area > 1"], "(" * 90 + "a>1" + ")" * 90]
    assert [b for b in bad if _check_isolated_param("object_select", row, b) is None] == []
    assert _check_isolated_param("blob_select", {"name": "feature", "kind": "text"}, "area > 200") is not None       # only there


def test_runs_and_pixels_are_the_same_region():
    lab = _scene(29)
    runs = objruns.regions_as_runs(lab, "test")
    back = np.zeros_like(lab)
    for e, y, a, b in zip(runs.elem, runs.y, runs.start, runs.end):
        back[y, a:b] = runs.labels[e]
    assert np.array_equal(back, lab)


def test_the_page_of_the_features_knows_every_item():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "OBJECT_FEATURES.md")
    with open(path, encoding="utf-8") as f:
        section = f.read().split("## All items")[1].split("\n## ")[0]
    rows = {line.split("`")[1]: line for line in section.splitlines() if line.startswith("| `")}
    assert [n for n in objitems.ITEMS if objitems.item_text(n).replace("|", "\\|") not in rows.get(n, "")] == []


def test_polygons_are_chosen_as_without_the_boxes():
    import geompred
    rng = np.random.default_rng(4)
    many = [c + rng.uniform(1, 9) * rng.normal(size=(5, 2)) for c in rng.uniform(0, 100, (300, 2))]
    for area in ((20, 20, 40, 30), [(30, 10), (90, 50), (35, 80), (50, 45)]):
        ring = geompred._area_ring(area, "test")
        shapes = geompred._polygons(many, "test")[1]
        for how, test in (("inside", lambda r: geompred._lies_in(r, ring)), ("touch", lambda r: geompred._touches(r, ring, "evenodd"))):
            want = [i for i, r in enumerate(shapes) if test(r)]
            assert want and fs.polygon_select_in(many, area, how=how)["indices"] == want
