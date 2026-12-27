# -*- coding: utf-8 -*-
"""contourfeat: values against closed forms and brute force, what has no value, numbers that stay, refusals."""
import itertools

import numpy as np
import pytest

import contourfeat as C
import contours_xld as X
import selectcond as S

REL = 2.3e-10
RECT = [(10, 10), (10, 40), (30, 40), (30, 10), (10, 10)]                  # 20 high, 30 wide


def xld(*cs, shape=(100, 120)):
    return {"shape": shape, "cs": [np.asarray(c, float).reshape(-1, 2) for c in cs]}


def one(c, names=None, **kw):
    return {k: v[0] for k, v in C.contour_features(xld(c), names, **kw).items()}


def turned(c, deg, shift=(0.0, 0.0)):
    """``c`` (row, col) turned clockwise on the screen (column axis towards row axis)."""
    t = np.radians(deg)
    r, k = np.asarray(c, float).T
    return np.column_stack([np.cos(t) * r + np.sin(t) * k + shift[0], -np.sin(t) * r + np.cos(t) * k + shift[1]])


def apart(a, b, period=180.0):
    d = abs(a - b) % period
    return min(d, period - d)


def test_rectangle_by_hand():
    f = one(RECT)
    want = {"points": 5, "length": 100, "gap": 0, "closed": True, "row_points": 20, "col_points": 25, "row_min": 10,
            "row_max": 30, "col_min": 10, "col_max": 40, "height": 20, "width": 30, "border_distance": 10, "area": 600,
            "row": 20, "col": 25, "equiv_diameter": 2 * np.sqrt(600 / np.pi), "major": 4 * 30 / np.sqrt(12),
            "minor": 4 * 20 / np.sqrt(12), "orientation_deg": 0, "eccentricity": np.sqrt(1 - 4 / 9), "elongation": 1.5,
            "bulkiness": np.pi / 3, "struct_factor": np.pi / 2 - 1, "circularity": 4 * np.pi * 600 / 100 ** 2,
            "compactness": 100 ** 2 / (4 * np.pi * 600), "disc_share": 600 / (np.pi * (15 ** 2 + 10 ** 2)),
            "solidity": 1, "extent": 1, "max_diameter": np.hypot(20, 30), "outer_radius": np.hypot(20, 30) / 2,
            "rect_length": 30, "rect_width": 20, "rect_angle_deg": 0, "rect_fill": 1, "line_angle_deg": 0,
            "line_mean": 10, "line_rms": 10, "line_max": 10, "circle_row": 20, "circle_col": 25,
            "circle_radius": np.hypot(20, 30) / 2, "circle_rms": 0, "circle_max": 0, "crosses_itself": False}
    assert set(want) == set(C.CONTOUR_ITEMS) == set(f)
    for k, v in want.items():
        got = apart(f[k], v) if C.CONTOUR_ITEMS[k]["period"] else f[k]
        assert got == pytest.approx(0 if C.CONTOUR_ITEMS[k]["period"] else v, rel=REL, abs=1e-9), k


@pytest.mark.parametrize("deg", [0, 17, 90, 133.5])
def test_turning_and_moving_changes_only_direction_and_place(deg):
    rng = np.random.default_rng(int(deg))
    c = np.array([(0, 0), (2, 31), (9, 30), (12, 14), (17, 3)], float) + rng.uniform(-1, 1, (5, 2))
    c = np.vstack([c, c[:1]])
    a, b = one(c), one(turned(c, deg, (400.0, -70.0)))
    for k, item in C.CONTOUR_ITEMS.items():
        if item["period"]:
            assert apart(b[k], a[k] - deg) < 1e-6, k
        elif item["unit"] != "position" and k not in ("height", "width", "extent", "border_distance"):
            assert b[k] == pytest.approx(a[k], rel=1e-9, abs=1e-4 if k.startswith("circle_") else 1e-7), k
    at = turned([(a["row"], a["col"])], deg, (400.0, -70.0))[0]
    assert (b["row"], b["col"]) == pytest.approx(tuple(at), rel=REL)
    # starting elsewhere, or the other way round, is the same contour
    r = np.vstack([c[2:-1], c[:3]])[::-1]
    f = one(r)
    for k in a:
        if C.CONTOUR_ITEMS[k]["period"]:
            assert apart(f[k], a[k]) < 1e-6, k
        else:
            assert f[k] == pytest.approx(a[k], rel=1e-9, abs=1e-4 if k.startswith("circle_") else 1e-7), k


def test_two_rectangles_of_the_same_least_area_give_the_longer_one():
    """The enclosing rectangles on the two short sides of an obtuse triangle have the same area."""
    tri = np.array([(0, 0), (0, 10), (6, 13)], float)
    f = [one(np.roll(tri, k, axis=0), ["rect_length", "rect_width"])["rect_length"] for k in range(3)]
    assert max(f) == min(f)


def test_ellipse_and_circle_equal_their_formulas():
    f = {k: v[0] for k, v in C.contour_features(X.gen_ellipse_contour_xld(50, 60, 0.5, 30, 10, n=20001)).items()}
    assert (f["area"], f["major"], f["minor"]) == pytest.approx((np.pi * 300, 60, 20), rel=1e-6)
    assert f["orientation_deg"] == pytest.approx(-np.degrees(0.5), abs=1e-6)      # it falls to the right
    assert (f["bulkiness"], f["disc_share"], f["outer_radius"]) == pytest.approx((1, 1 / 3, 30), rel=1e-6)
    f = {k: v[0] for k, v in C.contour_features(X.gen_circle_contour_xld(50, 60, 20, n=20001)).items()}
    assert (f["circularity"], f["compactness"], f["disc_share"]) == pytest.approx((1, 1, 1), rel=1e-6)
    assert (f["circle_row"], f["circle_col"], f["circle_radius"], f["outer_radius"]) == pytest.approx((50, 60, 20, 20))
    assert np.isnan(f["orientation_deg"]) and np.isnan(f["line_angle_deg"])      # a circle has no direction


def test_enclosing_shapes_equal_brute_force():
    rng = np.random.default_rng(2)
    for _ in range(25):
        p = rng.uniform(0, 50, (12, 2)) if rng.random() < 0.7 else rng.integers(0, 5, (12, 2)).astype(float)
        best = np.inf
        for q in itertools.chain(itertools.combinations(p, 2), itertools.combinations(p, 3)):
            q = np.array(q)
            if len(q) == 2:
                c = q.mean(0)
            else:
                m = 2 * (q[1:] - q[0])
                if abs(np.linalg.det(m)) < 1e-9:
                    continue
                c = np.linalg.solve(m, (q[1:] ** 2).sum(1) - (q[0] ** 2).sum())
            r = np.hypot(*(p - c).T).max()
            best = min(best, r)
        f = one(p, ["outer_radius", "max_diameter", "rect_length", "rect_width"])
        assert f["outer_radius"] == pytest.approx(best, rel=1e-9)
        assert f["max_diameter"] == pytest.approx(max(np.hypot(*(a - b)) for a in p for b in p), rel=REL)
        t = np.radians(np.arange(0, 180, 0.05))
        u = p @ np.stack([np.sin(t), np.cos(t)])
        v = p @ np.stack([np.cos(t), -np.sin(t)])
        least = (np.ptp(u, axis=0) * np.ptp(v, axis=0)).min()
        assert f["rect_length"] * f["rect_width"] <= least * (1 + 1e-9)
        assert f["rect_length"] * f["rect_width"] >= least * 0.98


def test_crossing_equals_all_pairs():
    def cross(p):
        for i, j in itertools.combinations(range(len(p) - 1), 2):
            if j < i + 2:
                continue
            a, b, c, d = p[i], p[i + 1], p[j], p[j + 1]
            m = np.column_stack([b - a, c - d])
            if abs(np.linalg.det(m)) > 1e-12:
                s, t = np.linalg.solve(m, c - a)
                if 0 < s < 1 and 0 < t < 1:
                    return True
        return False
    rng = np.random.default_rng(6)
    seen = set()
    for _ in range(80):
        p = rng.uniform(0, 1, (6, 2)) + np.arange(6)[:, None] * [0.4, 0.0]
        got = bool(one(p, "crosses_itself")["crosses_itself"])
        assert got == cross(p)
        seen.add(got)
    assert seen == {True, False}
    assert one([(0, 0), (10, 10), (0, 10), (10, 0), (0, 0)], "crosses_itself")["crosses_itself"]
    assert not one(RECT, "crosses_itself")["crosses_itself"]
    big = X.gen_circle_contour_xld(50, 60, 20, n=1500)                     # more than one block of rows
    assert not C.contour_features(big, "crosses_itself")["crosses_itself"][0]


def test_what_does_not_exist_is_nan():
    t = C.contour_features(xld([(0, 0), (3, 4)], [], [(5, 5)], [(1, 1), (1, 1)], RECT))
    assert t["points"].tolist() == [2, 0, 1, 2, 5] and t["closed"].tolist() == [False, False, False, False, True]
    assert np.isnan(t["area"]).tolist() == [True, True, True, True, False]
    assert t["length"][[0, 2, 3]].tolist() == [5, 0, 0] and np.isnan(t["length"][1])
    assert t["line_angle_deg"][0] == pytest.approx(-36.86989764584402, rel=REL)
    assert np.isnan(t["line_angle_deg"][1:4]).all() and np.isnan(t["circle_radius"][:4]).all()
    # a closed line there and back: an area of 0, no centre of it
    f = one([(0, 0), (0, 10), (0, 20), (0, 0)])
    assert f["area"] == 0 and np.isnan(f["row"]) and np.isnan(f["elongation"]) and np.isnan(f["solidity"])
    assert np.isnan(f["circle_radius"])
    t = C.contour_features({"cs": [RECT]}, "border_distance")
    assert np.isnan(t["border_distance"][0])                               # no image size


def test_the_gap_and_the_size_of_a_pixel():
    c = RECT[:4]                                                           # the last side is missing
    assert one(c, "length")["length"] == 80 and np.isnan(one(c, "area")["area"])
    f = one(c, ["length", "area", "gap", "closed"], close_gap=20)
    assert (f["length"], f["area"], f["gap"], f["closed"]) == (100, 600, 20, True)
    assert not one(c, "closed", close_gap=19.9)["closed"]
    a, b = one(RECT), one(RECT, spacing=0.5)
    for k, item in C.CONTOUR_ITEMS.items():
        factor = {"px": 0.5, "px2": 0.25}.get(item["unit"], 1)
        assert b[k] == pytest.approx(a[k] * factor, rel=REL, abs=1e-12), k


def test_values_lie_in_the_declared_range():
    rng = np.random.default_rng(8)
    cs = []
    for _ in range(200):                               # stars around a point: contours that do not cross themselves
        a, r = np.sort(rng.uniform(0, 2 * np.pi, 8)), rng.uniform(3, 30, 8)
        p = np.column_stack([45 + r * np.sin(a), 45 + r * np.cos(a)])
        cs.append(np.vstack([p, p[:1]]))
    t = C.contour_features(xld(*cs))
    for k, item in C.CONTOUR_ITEMS.items():
        v = t[k].astype(float)
        v = v[~np.isnan(v)]
        assert v.size and v.min() >= item["min"] - 1e-9 and v.max() <= item["max"] + 1e-9, k
        assert item["meaning"] and (item["missing"] or not np.isnan(t[k].astype(float)).any()), k


def test_select_keeps_the_numbers():
    c = xld([(0, 0), (0, 50)], RECT, X.gen_circle_contour_xld(50, 60, 20)["cs"][0], [(5, 5), (9, 5), (5, 9), (5, 5)])
    r = C.contour_select(c, "closed and area > 100")
    assert r["index"].tolist() == [1, 2] and r["dropped"].tolist() == [0, 3] and r["undecided"].tolist() == []
    assert r["cs"][0] is c["cs"][1] and r["shape"] == (100, 120) and len(r["reasons"]) == 2
    again = C.contour_select(r, "circularity > 0.9")                       # numbers of the first list
    assert again["index"].tolist() == [2] and again["dropped"].tolist() == [1]
    r = C.contour_select(c, "area > 100")
    assert r["undecided"].tolist() == [0] and "area has no value" in r["reasons"][0]
    assert C.contour_select(c, "area > 100", missing="keep")["index"].tolist() == [0, 1, 2]
    assert C.contour_select(c, "area > 1e9")["cs"] == []
    e = C.contour_select({"shape": (5, 5), "cs": []}, "area > 1")
    assert e["cs"] == [] and e["index"].size == 0
    # another order of the input: the same contours
    p = [3, 1, 0, 2]
    r = C.contour_select({"shape": c["shape"], "cs": [c["cs"][i] for i in p]}, "closed and area > 100")
    assert sorted(p[i] for i in r["index"]) == [1, 2]


def test_a_selection_goes_on_into_contour_ops():
    import fullseye as fs
    yy, xx = np.mgrid[0:80, 0:100]
    im = np.clip(15.5 - np.hypot(yy - 40, xx - 30), 0, 1) + np.clip(6.5 - np.hypot(yy - 40, xx - 75), 0, 1)
    c = fs.apply(im, "threshold_sub_pix")
    r = fs.contour_select(c, "area > 300")
    assert len(c["cs"]) == 2 and len(r["cs"]) == 1
    assert fs.apply(r, "count_contours") == fs.apply({"shape": c["shape"], "cs": r["cs"]}, "count_contours")
    m = np.asarray(fs.apply(r, "contours_to_region")) > 0.5
    assert m[:, :50].any() and not m[:, 50:].any()


def test_directions_go_round():
    segs = [(0, 0, 1, 40), (0, 0, -1, 40), (0, 0, 40, 0), (0, 40, 1, 0)]
    assert C.line_select(segs, "angle_deg in [175, 5]")["index"].tolist() == [0, 1, 3]
    assert C.line_select(segs, "near(angle_deg, 0, 2)")["index"].tolist() == [0, 1, 3]
    c = xld(*[[s[:2], s[2:]] for s in segs])
    assert C.contour_select(c, "line_angle_deg in [175, 5]")["index"].tolist() == [0, 1, 3]


def test_counterclockwise_on_the_screen_is_positive():
    """Up to the right is positive for every direction, the range is (-90, 90]."""
    segs = [(10, 0, 0, 10), (0, 10, 10, 0), (0, 0, 10, 10), (0, 0, 9, 0), (9, 0, 0, 0), (0, 0, 0, 9), (0, 9, 0, 0)]
    assert C.line_features(segs, "angle_deg")["angle_deg"].tolist() == [45, 45, -45, 90, 90, 0, 0]
    assert C.line_select(segs, "angle_deg in [30, 60]")["index"].tolist() == [0, 1]
    assert C.line_select(segs, "angle_deg in [130, 140]")["index"].tolist() == [2]                     # -45 = 135
    rising = one([(20, 0), (0, 20), (2, 22), (22, 2), (20, 0)])
    for name in ("orientation_deg", "rect_angle_deg"):
        assert rising[name] == pytest.approx(45, abs=1e-9)
    assert one([(20, 0), (0, 20)])["line_angle_deg"] == pytest.approx(45, abs=1e-9)
    for items in (C.CONTOUR_ITEMS, C.LINE_ITEMS):
        assert {(i["min"], i["max"], i["period"]) for n, i in items.items() if n.endswith("_deg")} == {(-90, 90, 180)}


def test_other_names_of_the_box():
    c = xld(RECT, np.asarray(RECT) + 50)
    a, b = (C.contour_select(c, t) for t in ("row1 > 30 and column2 > 50", "row_min > 30 and col_max > 50"))
    assert a["index"].tolist() == b["index"].tolist() == [1]
    assert not {"row1", "column1"} & set(C.contour_features(c))


def test_lines():
    a = np.array([(0, 0, 3, 4), (10, 5, 10, 25), (7, 7, 7, 7), (20, 3, 5, 3)], float)
    t = C.line_features(a)
    assert list(t) == list(C.LINE_ITEMS)
    assert t["length"].tolist() == [5, 20, 0, 15] and t["row"].tolist() == [1.5, 10, 7, 12.5]
    assert t["angle_deg"][[1, 3]].tolist() == [0, 90] and np.isnan(t["angle_deg"][2])
    assert t["origin_distance"][[0, 1, 3]] == pytest.approx([0, 10, 3], abs=1e-12)
    r = C.line_select(a, "top(length, 2)")
    assert r["index"].tolist() == [1, 3] and np.array_equal(r["segments"], a[[1, 3]])
    assert C.line_select(r, "angle_deg == 90")["index"].tolist() == [3]
    assert t["row_min"].tolist() == [0, 10, 7, 5] and t["row_start"].tolist() == [0, 10, 7, 20]
    assert C.line_select(a, "angle_deg >= 0")["undecided"].tolist() == [2]
    assert C.line_features(a, "length", spacing=0.1)["length"][1] == pytest.approx(2, rel=REL)
    assert C.line_select(np.zeros((0, 4)), "length > 1")["segments"].shape == (0, 4)


def test_parallel_pairs():
    rng = np.random.default_rng(3)
    for deg in (0.0, 33.0, 90.0, 179.0):
        # 40 long and 20 long, 7 apart, the short one reaching 5 beyond the end
        s = np.array([[0, 0], [0, 40], [7, 25], [7, 45]], float)
        p = turned(s, deg, rng.uniform(-200, 200, 2))
        segs = np.array([np.r_[p[0], p[1]], np.r_[p[3], p[2]]])            # the second one runs the other way
        t = C.line_parallel_pairs(segs)
        assert (t["first"].tolist(), t["second"].tolist()) == ([0], [1])
        assert (t["distance"][0], t["overlap"][0], t["length_ratio"][0]) == pytest.approx((7, 0.75, 0.5), rel=1e-9)
        assert t["angle_deg"][0] == pytest.approx(0, abs=1e-6)
        back = C.line_parallel_pairs(segs[::-1])
        assert back["distance"][0] == pytest.approx(7, rel=1e-9) and back["overlap"][0] == pytest.approx(0.75, rel=1e-9)
    # one behind the other: beside nothing
    assert C.line_parallel_pairs([(0, 0, 0, 10), (0, 20, 0, 30)])["overlap"].tolist() == [0]
    assert C.line_parallel_pairs([(0, 0, 0, 10), (0, 0, 10, 0)], 89.0)["first"].size == 0
    assert C.line_parallel_pairs([(0, 0, 0, 10), (0, 0, 10, 0)], 90.0)["first"].size == 1
    assert C.line_parallel_pairs([(0, 0, 0, 10), (3, 3, 3, 3)])["first"].size == 0
    a = rng.uniform(0, 100, (60, 4))
    t, ang = C.line_parallel_pairs(a, 10.0), C.line_features(a, "angle_deg")["angle_deg"]
    want = [(i, j) for i, j in itertools.combinations(range(60), 2) if apart(ang[i], ang[j]) <= 10]
    assert list(zip(t["first"].tolist(), t["second"].tolist())) == want
    assert S.select_rows(t, "distance < 20 and overlap > 0.5").count == len(want)


@pytest.mark.parametrize("call, words", [
    (lambda: C.contour_features([RECT]), "XLD contour"), (lambda: C.contour_features(xld(RECT), "aera"), "area"),
    (lambda: C.contour_select(xld(RECT), "contlength > 3"), r"\(here: length\)"),
    (lambda: C.contour_select(xld(RECT), "orientation < 3"), r"\(here: orientation_deg\)"),
    (lambda: C.contour_select(xld(RECT), "angle_deg < 3"), r"\(here: orientation_deg\)"),
    (lambda: C.line_select([(0, 0, 3, 4)], "orientation_deg < 3"), r"\(here: angle_deg\)"),
    (lambda: C.contour_select(xld(RECT), "area >"), "expected a name"),
    (lambda: C.contour_select({**xld(RECT), "index": [1, 2]}, "area > 1"), "2 entries for 1"),
    (lambda: C.contour_features({"cs": [[(0, 0, 0)]]}), r"\(N, 2\)"),
    (lambda: C.contour_features({"cs": [[(0, np.nan)]]}), "non-finite"),
    (lambda: C.contour_features(xld(RECT), spacing=0), "spacing"),
    (lambda: C.contour_features(xld(RECT), close_gap=-1), "close_gap"),
    (lambda: C.line_features([(1, 2, 3)]), r"\(N, 4\)"), (lambda: C.line_select([(1, 2, 3, 4)], "row_mn > 3"), "names are"),
    (lambda: C.line_select([(1, 2, 3, 4)], "column2 > 3"), "col_max, or col_end for the second end"),
    (lambda: C.line_select({"a": 1}, "row > 3"), "'segments'"),
    (lambda: C.line_parallel_pairs([(1, 2, 3, 4)], 91), "90 degrees"),
])
def test_refusals(call, words):
    with pytest.raises(ValueError, match=words):
        call()


def test_the_ledger_and_the_facade():
    import fullseye as fs
    t = {"area": [120, 300, 250], "circularity": [0.9, None, 0.85]}
    d = fs.ledger.select_rows(t, "area > 200 and circularity > 0.8")
    r = fs.select_rows(t, "area > 200 and circularity > 0.8")
    assert d["kept"].tolist() == r.kept.tolist() == [2] and d["undecided"].tolist() == [1]
    assert d["reasons"] == r.reasons() and [c["condition"] for c in d["checks"]] == ["area > 200", "circularity > 0.8"]
    c = xld(RECT, [(0, 0), (3, 4)])
    assert fs.ledger.contour_select(c, "closed")["index"].tolist() == [0]
    assert fs.ledger.contour_features(c, "area")["area"][0] == fs.contour_features(c, "area")["area"][0] == 600
    assert len(fs.ledger.line_parallel_pairs([(0, 0, 0, 9), (1, 0, 1, 9)])["first"]) == 1


def test_example_runs(capsys):
    import importlib.util
    import os
    path = os.path.join(os.path.dirname(__file__), "..", "examples", "select_contours_and_lines.py")
    spec = importlib.util.spec_from_file_location("select_contours_and_lines", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.main([])
    assert "PASS" in capsys.readouterr().out
