"""1.3.6 の公開前の点検(REV136A 8・10・14〜18・23〜27・30)で見つかった、形・輪郭・条件・図面の間違いの回帰。"""
import copy
import math

import numpy as np
import pytest

import blob2d
import shapedraw as D
import shapefeat as F
from contourfeat import contour_features
from objtable import object_table
from selectcond import select_rows
from shapescene import Scene, flange_scene, odd_scene


def _circle(i, x, y, r, **more):
    return dict(id="C%d" % i, type="circle", cx=x, cy=y, r=r, **more)


def _table(rows, **more):
    return dict({"kind": "shapetable", "shapes": rows}, **more)


def _rel(t, kind):
    return [r for r in t["relations"] if r["type"] == kind]


def _callouts(d):
    return [e["text"] for e in d["entities"] if str(e.get("tag", "")).startswith("callout:")]


# ---- 8, 18: nothing of the old shape stays after an edit ------------------------------------------------------ #
@pytest.mark.parametrize("unit, upp", [(None, None), ("mm", 0.05), ("um", 7.0), ("in", 0.01)])
def test_a_drawing_in_any_unit_does_not_group_an_edited_diameter(unit, upp):
    t = F.shapes_relations(_table([_circle(k + 1, 40 + 60 * k, 50, 12) for k in range(4)], units_per_pixel=upp, unit=unit))
    assert len(_callouts(D.shapes_drawing(t))) == 1 and "4x" in _callouts(D.shapes_drawing(t))[0]
    t["shapes"][2]["r"] = 15.0
    said = _callouts(D.shapes_drawing(t, digits=3))
    assert len(said) == 4 and not any("x " in s for s in said)
    assert len(set(s.split("⌀")[1] for s in said)) == 2


def test_a_moved_hole_leaves_no_old_pitch_grid_or_circle():
    row = F.shapes_relations(_table([_circle(k + 1, 40 + 50 * k, 50, 8) for k in range(4)]))
    assert "pitch=50.00" in D.shapes_text(row)
    row["shapes"][1]["cx"] += 6
    assert "equal_spacing" not in D.shapes_text(row) and not D.shapes_drawing(row)["dimensions"]
    for k, s in enumerate(row["shapes"]):                                # still evenly spaced, with another pitch
        s["cx"] = 40 + 44 * k
    assert "pitch=44.00" in D.shapes_text(row) and D.shapes_drawing(row)["dimensions"][0]["value"] == pytest.approx(44)
    ring = F.shapes_relations(_table([_circle(k + 1, 100 + 60 * math.cos(k * math.pi / 3), 100 + 60 * math.sin(k * math.pi / 3), 5)
                                      for k in range(6)]))
    assert "circular_pattern" in D.shapes_text(ring)
    ring["shapes"][4]["cy"] += 9
    assert "circular_pattern" not in D.shapes_text(ring)
    box = [dict(id="R%d" % k, type="rectangle", cx=60 + 90 * k, cy=60, l1=30, l2=10, angle_deg=0.0) for k in (1, 2)]
    box = F.shapes_relations(_table(box))
    assert "= parallel" in D.shapes_text(box)
    box["shapes"][0]["angle_deg"] = 20.0
    assert "= parallel" not in D.shapes_text(box)


def test_the_fields_that_follow_from_the_shape_follow_an_edit():
    poly = dict(id="P1", type="polygon", vertices=[[0, 0], [20, 0], [20, 14], [15, 14], [15, 20], [0, 20]], n_sides=9,
                cx=3.0, cy=3.0, size={"area": 1.0, "extent_x": 20.0, "extent_y": 20.0})
    s = F.shapes_relations(_table([poly], units_per_pixel=0.5, unit="mm"))["shapes"][0]
    assert s["size"]["area"] == pytest.approx(370 / 4) and s["n_sides"] == 6
    assert (s["cx"], s["cy"]) == (pytest.approx((400 * 10 - 30 * 17.5) / 370, abs=1e-4), pytest.approx((400 * 10 - 30 * 17) / 370, abs=1e-4))
    seg = [F._line_seg((0, 0), (30, 0)), dict(type="arc", p0=[30, 0], p1=[30, 20], cx=30, cy=10, r=10, start_deg=270.0,
                                             end_deg=90.0, clockwise=True), F._line_seg((30, 20), (0, 20)), F._line_seg((0, 20), (0, 0))]
    prof = dict(id="F1", type="profile", segments=seg, cx=1.0, cy=1.0, size={"area": 5.0, "extent_x": 5.0, "extent_y": 5.0})
    s = F.shapes_relations(_table([prof]))["shapes"][0]
    assert s["size"]["area"] == pytest.approx(600 + 50 * math.pi, rel=1e-3)
    assert s["size"]["extent_x"] == pytest.approx(40, abs=0.02) and s["cy"] == pytest.approx(10, abs=1e-3)
    line = dict(id="L1", type="line", p0=[0, 0], p1=[30, 30], cx=9.0, cy=0.0, angle_deg=0.0, size={"length": 9.0})
    arc = dict(id="A1", type="arc", cx=50, cy=50, r=20, p0=[60, 50], p1=[50, 60], start_deg=0.0, end_deg=90.0, sweep_deg=10.0,
               clockwise=True, size={"radius": 10.0})
    s = F.shapes_relations(_table([line, arc]))["shapes"]
    assert (s[0]["cx"], s[0]["cy"], s[0]["angle_deg"]) == (15.0, 15.0, 45.0)
    assert s[1]["p0"] == [70.0, 50.0] and s[1]["p1"] == [50.0, 70.0] and s[1]["sweep_deg"] == 90.0


@pytest.mark.parametrize("make", [odd_scene, flange_scene])
def test_an_untouched_table_keeps_every_field_and_relation(make):
    t = F.detect_shapes(make().image(blur=0.7), 0.25, "mm")
    assert len(t["shapes"]) > 2 and len(t["relations"]) > 2
    again = F.shapes_relations(copy.deepcopy(t))
    assert again["shapes"] == t["shapes"] and again["relations"] == t["relations"]
    assert D._of(D._rows(t, "t"), t) == t["relations"]


# ---- 10, 30: conditions ------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("gap", [None, math.nan])
@pytest.mark.parametrize("big", [2 ** 53, 2 ** 60 + 6, -2 ** 57, 2 ** 63 + 10])
def test_a_missing_entry_leaves_large_numbers_apart(big, gap):
    t = {"n": [big, gap, big + 1, big + 2]}
    assert select_rows(t, "n == %d" % (big + 1)).kept.tolist() == [2]
    assert select_rows(t, "n != %d" % big).kept.tolist() == [2, 3]
    assert select_rows(t, "n > %d" % (big + 1)).kept.tolist() == [3]
    r = select_rows(t, "nearest(2, 1, n)")
    assert r.kept.tolist() == [2] and r.missing.tolist() == [1]


def test_small_whole_numbers_with_gaps_answer_as_before():
    t = {"a": [3, None, 5, 9], "b": [True, None, False, True], "c": [1, None, 2.5, 4]}
    assert select_rows(t, "a in [3, 5]").kept.tolist() == [0, 2]
    assert select_rows(t, "a / 2 > 2").kept.tolist() == [2, 3]
    assert select_rows(t, "b").kept.tolist() == [0, 3] and select_rows(t, "c > 2").kept.tolist() == [2, 3]
    assert select_rows({"a": [None, None]}, "a > 1").missing.tolist() == [0, 1]


def test_nearest_ranks_the_sample_first_then_the_lower_row():
    t = {"x": [4, 4, 7, 4, 4]}
    assert select_rows(t, "nearest(3, 1, x)").kept.tolist() == [3]
    assert select_rows(t, "nearest(3, 3, x)").kept.tolist() == [0, 1, 3]
    assert select_rows(t, "x > 5 then nearest(3, 1, x)").kept.tolist() == [2]        # the sample itself is gone


# ---- 14: contrast ------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("gain", [1e-12, 3e-9, 1e-6, 0.02, 255.0, 1e6, 1e12])
def test_the_same_shapes_at_any_gain(gain):
    img = Scene(140, 220, 0.8).circle(50, 60, 20, 0.2).box(150, 70, 40, 22, 10, 0, 0.3).image(blur=0.7)
    one, t = F.detect_shapes(img), F.detect_shapes(img * gain)
    assert [s["type"] for s in one["shapes"]] == ["circle", "rectangle"] == [s["type"] for s in t["shapes"]]
    for a, b in zip(one["shapes"], t["shapes"]):
        assert b["size"] == pytest.approx(a["size"], abs=2e-4)
        assert b["fill"] == pytest.approx(a["fill"] * gain, rel=0.01)
    assert t["background"] == pytest.approx(0.8 * gain, rel=0.01)


@pytest.mark.parametrize("level", [0.1, 0.7, 1.0, 200.3, 1e-7, 3e8])
def test_rounding_dust_and_noise_are_not_shapes(level):
    from scipy.ndimage import gaussian_filter, uniform_filter
    flat = np.full((90, 120), level)
    ramp = np.cumsum(np.cumsum(flat, 0), 1)
    box = ramp[8:, 8:] - ramp[:-8, 8:] - ramp[8:, :-8] + ramp[:-8, :-8]
    for a in (flat, gaussian_filter(flat, 2.0), uniform_filter(flat, 7), box / 64, flat * (1 + 1e-15 * np.eye(90, 120))):
        t = F.detect_shapes(a)
        assert t["shapes"] == [] and t["edges_explained"] == 1.0
    if level <= 1.0:
        assert F.detect_shapes(gaussian_filter(flat, 2.0) - level)["shapes"] == []
    rng = np.random.default_rng(3)
    for gain in (1e-12, 1.0, 1e12):
        for _ in range(3):
            assert F.detect_shapes(rng.normal(0.5, 0.1, (90, 120)) * gain)["shapes"] == []


# ---- 15, 16: relations -------------------------------------------------------------------------------------- #
def test_a_grid_needs_one_shape_in_every_cell():
    full = [(20 * i, 30 * j) for j in range(3) for i in range(4)]
    grid = _rel(F.shapes_relations(_table([_circle(k + 1, 20 + x, 20 + y, 3) for k, (x, y) in enumerate(full)])), "grid")
    assert [(g["nx"], g["ny"]) for g in grid] == [(4, 3)] and grid[0]["members"] == ["C%d" % k for k in range(1, 13)]
    double = full[:-1] + [(0.3, 0.2)]
    assert not _rel(F.shapes_relations(_table([_circle(k + 1, 20 + x, 20 + y, 3) for k, (x, y) in enumerate(double)])), "grid")


def test_no_two_members_of_an_equal_size_group_differ_by_more_than_the_tolerance():
    rng = np.random.default_rng(5)
    spreads = []
    for _ in range(60):
        rows = [dict(id="R%d" % k, type="rectangle", cx=50 * k, cy=9 * k * k, l1=20 + rng.uniform(0, 0.8), l2=9 + rng.uniform(0, 0.8),
                     angle_deg=0.0) for k in range(1, 8)]
        spreads += [max(g["spread"].values()) for g in _rel(F.shapes_relations(_table(rows), tol_px=0.6), "equal_size")]
    assert len(spreads) > 60 and max(spreads) <= 0.6 + 1e-3
    near = F.shapes_relations(_table([_circle(1, 50, 50, 10), _circle(2, 90, 50, 10.25)]))       # exactly at the tolerance
    assert [g["count"] for g in _rel(near, "equal_size")] == [2]


# ---- 17, 23, 27 ---------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("pixels, inside", [([(2, 1), (2, 2), (2, 9)], 9), ([(0, 3), (1, 3), (5, 3)], 6), ([(1, 1), (3, 5), (7, 13)], 7),
                                           ([(8, 2), (5, 5), (2, 8)], 7), ([(2, 7), (6, 9), (8, 10)], 4), ([(3, 2), (3, 3), (3, 4)], 3)])
def test_solidity_of_pixels_on_one_line_counts_the_gaps(pixels, inside):
    import fullseye_view_features_measure as M
    lab = np.zeros((10, 16), np.int32)
    for p in pixels:
        lab[p] = 1
    want = len(pixels) / inside
    assert object_table(lab, features="solidity")["solidity"][0] == pytest.approx(want)
    assert len(pixels) / blob2d._convex_area(lab > 0) == pytest.approx(want)
    two = np.pad(lab, ((0, 0), (0, 5)))
    two[4:7, 17:20] = 2                                                  # a full square next to it
    assert M.measure(two, 2)["solidity"][:2] == pytest.approx([want, 1.0])


def test_a_real_gap_is_open_and_rounding_is_closed():
    th = np.linspace(0, 2 * math.pi, 200)
    ring = np.column_stack([500 + 300 * np.sin(th), 700 + 300 * np.cos(th)])
    assert contour_features({"cs": [ring]}, ["closed"])["closed"][0]
    for gap in (1e-3, 1e-6, 1e-9):
        c = {"cs": [np.array([[1, 1], [1, 3000], [80, 3000], [80, 1], [1 + gap, 1]], float)]}
        t = contour_features(c, ["closed", "area", "gap"])
        assert not t["closed"][0] and np.isnan(t["area"][0]) and t["gap"][0] == pytest.approx(gap, rel=1e-6)
        assert contour_features(c, ["closed"], close_gap=2 * gap)["closed"][0]


def test_hues_that_cancel_have_the_largest_spread_and_grey_has_none():
    lab = np.array([[1, 1, 1, 2, 2, 3, 3]])
    img = np.array([[(200, 20, 20), (20, 200, 20), (20, 20, 200), (90, 90, 90), (7, 7, 7), (9, 200, 9), (3, 77, 3)]], np.uint8)
    t = object_table(lab, img, features="hue hue_spread")
    assert t["hue_spread"][0] == pytest.approx(1) and np.isnan(t["hue"][0])
    assert np.isnan(t["hue_spread"][1]) and t["hue_spread"][2] == pytest.approx(0, abs=1e-12)


# ---- 24, 25, 26: drawing the pixels ------------------------------------------------------------------------- #
def _cut(P, ax, at, sign):
    out = []
    for p, q in zip(P, P[1:] + P[:1]):
        a, b = sign * (p[ax] - at), sign * (q[ax] - at)
        if a >= 0:
            out.append(p)
        if a * b < 0:
            t = a / (a - b)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def _area(P):
    return 0.5 * abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(P, P[1:] + P[:1]))) if len(P) > 2 else 0.0


def _exact(P, H, W):
    """Area of the polygon in every pixel by cutting it at the pixel's sides (Sutherland-Hodgman)."""
    out = np.zeros((H, W))
    for y in range(H):
        row = _cut(_cut(P, 1, y - 0.5, 1), 1, y + 0.5, -1)
        for x in range(W):
            if row:
                out[y, x] = _area(_cut(_cut(row, 0, x - 0.5, 1), 0, x + 0.5, -1))
    return out


def _random_outline(rng, n):
    a = np.sort(rng.uniform(0, 2 * math.pi, n))
    r = rng.uniform(0.6, 7.0, n)
    P = rng.uniform(1, 9, 2) + np.column_stack([r * np.cos(a), r * np.sin(a)])
    return [tuple(p) for p in (np.round(P * 2) / 2 if rng.random() < 0.3 else P).tolist()]      # some along pixel sides


def test_the_area_in_every_pixel_is_that_of_the_cut_polygon():
    rng = np.random.default_rng(11)
    worst = 0.0
    for k in range(1000):
        P = _random_outline(rng, int(rng.integers(3, 9)))
        if np.max(np.diff(np.sort(np.arctan2(*(np.array(P) - np.mean(P, 0)).T)))) > 3.0 or _area(P) < 0.2:
            P = [(1.3, 1.1), (8.2 + k % 7 / 9, 2.4), (5.5, 9.7 - k % 5 / 7)]
        worst = max(worst, float(np.max(np.abs(D._cover(np.array(P + P[:1]), 11, 12) - np.minimum(_exact(P, 11, 12), 1.0)))))
    assert worst < 1e-9


def test_overlapping_nested_and_touching_shapes_against_the_cut_polygons():
    rng = np.random.default_rng(12)
    for k in range(150):
        x, y = rng.uniform(5, 7, 2)
        big = [(x - 4, y - 4), (x + 4, y - 4), (x + 4, y + 4), (x - 4, y + 4)]
        d = [(0, 0), (2, 0.5), (5, 1)][k % 3]                                # hole / hole that touches a side / overlap
        s = 1.0 + rng.random() if k % 3 != 1 else 2.0
        c = (x + d[0], y + d[1])
        small = [(c[0] - s, c[1] - s), (c[0] + s, c[1] - s), (c[0] + s, c[1] + s), (c[0] - s, c[1] + s)]
        got = D.shapes_image(_table([dict(type="polygon", vertices=[list(p) for p in q]) for q in (small, big)], image_shape=[14, 16]))
        a, b = _exact(big, 14, 16), _exact(small, 14, 16)
        want = a * (1 - b) + b * (1.0 if k % 3 == 2 else 0.0)
        assert np.max(np.abs(got - want)) < 1e-9, k


def test_a_disc_has_its_area_and_the_drawing_starts_at_its_true_bounds():
    for r in (3.0, 7.3, 20.0):
        img = D.shapes_image(_table([_circle(1, 30.2, 31.7, r)], image_shape=[64, 64]))
        assert img.sum() == pytest.approx(math.pi * r * r, rel=1e-3)
    e = dict(id="E1", type="ellipse", cx=50, cy=60, ra=20, rb=8, angle_deg=30.0)
    d = D.shapes_drawing(_table([e]), align=False)
    hx, hy = math.hypot(20 * math.cos(math.pi / 6), 8 * 0.5), math.hypot(20 * 0.5, 8 * math.cos(math.pi / 6))
    assert d["values"]["E1"] == [pytest.approx(hx, rel=1e-9), pytest.approx(hy, rel=1e-9)]
    s = dict(id="S1", type="slot", cx=50, cy=40, l1=20, l2=7, angle_deg=25.0)
    d = D.shapes_drawing(_table([s], units_per_pixel=0.1, unit="mm"), align=False)
    c, z = 13 * math.cos(math.radians(25)), 13 * math.sin(math.radians(25))
    assert d["values"]["S1"] == [pytest.approx(0.1 * (c + 7), rel=1e-9), pytest.approx(0.1 * (z + 7), rel=1e-9)]
