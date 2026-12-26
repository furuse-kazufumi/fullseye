"""angle_wrap, points_in_polygon and choosing a region with a point: exact cases, independent truths and overlapping regions."""
import math
import os
import subprocess
import sys

import numpy as np
import pytest

import blob2d as B
import drivecommonroad as CR
import fullseye as fs
import geompred as G

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SQUARE = [(0, 0), (10, 0), (10, 10), (0, 10)]
HOLE = [(3, 3), (7, 3), (7, 7), (3, 7)]
STAR = [(50 + 40 * math.sin(4 * math.pi * k / 5), 50 - 40 * math.cos(4 * math.pi * k / 5)) for k in range(5)]


# ---------------------------------------------------------------- angle_wrap
def test_angle_wrap_range_and_limits():
    assert fs.angle_wrap(180) == -180 and fs.angle_wrap(-180) == -180 and fs.angle_wrap(540) == -180
    assert fs.angle_wrap(10, ref=350) == 370 and fs.angle_wrap(170, ref=350) == 170 and fs.angle_wrap(530, ref=350) == 170
    assert fs.angle_wrap(90, period=180) == -90 and fs.angle_wrap(100, period=180) == -80
    assert fs.angle_wrap(10 - 350) == 20 and fs.angle_wrap(350 - 10) == -20          # signed shortest way
    assert fs.angle_wrap(3 * math.pi / 2, unit="rad") == pytest.approx(-math.pi / 2, rel=2.3e-10)
    assert isinstance(fs.angle_wrap(5), float)


@pytest.mark.parametrize("unit,turn", [("deg", 360.0), ("rad", 2 * math.pi)])
def test_angle_wrap_random(unit, turn):
    rng = np.random.default_rng(1)
    a, ref = rng.uniform(-50 * turn, 50 * turn, 20000), rng.uniform(-3 * turn, 3 * turn, 20000)
    for period in (turn, turn / 2):
        for r in (0.0, ref):
            w = fs.angle_wrap(a, r, period=period, unit=unit)
            assert (w >= r - period / 2).all() and (w < r + period / 2).all()
            turns = (a - w) / period
            np.testing.assert_allclose(turns, np.round(turns), atol=1e-10)
            np.testing.assert_array_equal(fs.angle_wrap(w, r, period=period, unit=unit), w)     # the same bits
    edge = np.nextafter(180.0, 0)
    assert fs.angle_wrap(edge) == edge and fs.angle_wrap(np.nextafter(-180.0, -200)) < 180.0


def test_angle_wrap_refusals_and_shapes():
    for bad in (np.nan, np.inf, [0.0, np.nan]):
        with pytest.raises(ValueError, match="angle holds NaN"):
            fs.angle_wrap(bad)
    with pytest.raises(ValueError, match="ref holds"):
        fs.angle_wrap(0.0, ref=np.nan)
    for kw in ({"unit": "turn"}, {"period": 0}, {"period": -1}, {"period": np.inf}, {"period": True}):
        with pytest.raises(ValueError):
            fs.angle_wrap(1.0, **kw)
    for bad in (1j, "a", True):
        with pytest.raises(ValueError, match="real numbers"):
            fs.angle_wrap(bad)
    with pytest.raises(ValueError, match="fit together"):
        fs.angle_wrap([1, 2, 3], ref=[1, 2])
    assert fs.angle_wrap([]).shape == (0,) and fs.angle_wrap(np.zeros((2, 3))).shape == (2, 3)


# ---------------------------------------------------------------- points_in_polygon
def _angle_sum(points, ring):
    """The author's method, the independent truth: the angles from corner to corner, each brought to +-180, added up."""
    d = np.asarray(ring, float)[None] - np.asarray(points, float)[:, None]
    a = np.degrees(np.arctan2(d[..., 1], d[..., 0]))
    return fs.angle_wrap(np.roll(a, -1, axis=1) - a).sum(axis=1)


def _random_polygons(seed, count):
    rng = np.random.default_rng(seed)
    for k in range(count):
        n = int(rng.integers(3, 15))
        if k % 2:                                                                     # star-shaped: concave, never crosses itself
            t = (np.arange(n) + rng.uniform(0, 0.8, n)) * 2 * np.pi / n
            ring = 50 + (rng.uniform(5, 45, n) * np.array([np.cos(t), np.sin(t)])).T
        else:
            ring = rng.uniform(0, 100, (n, 2))
        yield k % 2 == 1, ring, rng.uniform(0, 100, (400, 2))


def test_the_sum_of_the_angles_agrees():
    seen = set()
    for simple, ring, pts in _random_polygons(2, 60):
        total = _angle_sum(pts, ring)
        turns = np.round(total / 360).astype(int)
        np.testing.assert_allclose(total, turns * 360.0, atol=1e-6)
        seen |= set(turns.tolist())
        np.testing.assert_array_equal(fs.points_in_polygon(pts, ring, rule="winding"), np.where(turns != 0, 1, -1))
        np.testing.assert_array_equal(fs.points_in_polygon(pts, ring), np.where(turns % 2 != 0, 1, -1))    # parity = turns mod 2
        if simple:
            assert set(np.abs(turns)) <= {0, 1}
            np.testing.assert_array_equal(fs.points_in_polygon(pts, ring), fs.points_in_polygon(pts, ring[::-1]))
    assert {-1, 0, 1} <= seen and max(map(abs, seen)) >= 2


def test_shapely_agrees_also_on_the_border_and_with_a_hole():
    shapely = pytest.importorskip("shapely")
    X, Y = np.meshgrid(np.arange(-1, 12), np.arange(-1, 12))
    pts = np.stack([X.ravel(), Y.ravel()], axis=1)
    concave = [(0, 0), (10, 0), (10, 10), (5, 4), (0, 10)]
    for poly, ours in ((shapely.Polygon(SQUARE, [HOLE]), [SQUARE, HOLE]), (shapely.Polygon(concave), concave)):
        inside = shapely.contains_xy(poly, pts[:, 0], pts[:, 1])
        border = shapely.intersects_xy(poly, pts[:, 0], pts[:, 1]) & ~inside
        np.testing.assert_array_equal(fs.points_in_polygon(pts, ours), np.where(border, 0, np.where(inside, 1, -1)))
        assert border.any()


def test_opencv_agrees():
    cv2 = pytest.importorskip("cv2")
    for simple, ring, pts in _random_polygons(3, 20):
        if simple:
            ring, pts = np.round(ring).astype(np.float32), np.round(pts)
            theirs = [int(cv2.pointPolygonTest(ring.reshape(-1, 1, 2), (float(a), float(b)), False)) for a, b in pts]
            np.testing.assert_array_equal(fs.points_in_polygon(pts, ring), theirs)


def test_rules_border_and_tol():
    assert fs.points_in_polygon((50, 50), STAR) == -1 and fs.points_in_polygon((50, 50), STAR, rule="winding") == 1
    pts = [(5, 5), (3, 5), (1, 1), (0, 0), (10, 4), (10.4, 4), (11, 4)]
    assert fs.points_in_polygon(pts, [SQUARE, HOLE]).tolist() == [-1, 0, 1, 0, 0, -1, -1]
    assert fs.points_in_polygon(pts, [SQUARE, HOLE], tol=0.5).tolist() == [-1, 0, 1, 0, 0, 0, -1]
    assert fs.points_in_polygon(pts, [SQUARE, HOLE], rule="winding")[0] == 1            # a hole must run the other way round
    assert fs.points_in_polygon(pts, [SQUARE, HOLE[::-1]], rule="winding")[0] == -1
    assert fs.points_in_polygon([(5, 5), (25, 5), (15, 5)], [SQUARE, [(20, 0), (30, 0), (25, 10)]]).tolist() == [1, 1, -1]
    assert fs.points_in_polygon((5, 5), SQUARE + SQUARE[:1]) == 1                        # closed by hand
    assert fs.points_in_polygon(np.empty((0, 2)), SQUARE).shape == (0,)
    assert isinstance(fs.points_in_polygon((5, 5), SQUARE), int)
    # a point one rounding step beside a slanting edge: only the exact sign sees the side
    line = [(0.1, 0.1), (0.7, 0.7), (0.1, 0.7)]
    x = np.array([0.3, np.nextafter(0.3, 1), np.nextafter(0.3, 0)])
    assert fs.points_in_polygon(np.stack([x, np.full(3, 0.3)], axis=1), line).tolist() == [0, -1, 1]


def test_points_in_polygon_refusals():
    for pts, poly, kw in (((np.nan, 1), SQUARE, {}), ((1, 2, 3), SQUARE, {}), ((1, 1), SQUARE[:2], {}), ((1, 1), [], {}),
                          ((1, 1), [(0, 0), (1, np.inf), (2, 2)], {}), ((1, 1), SQUARE, {"rule": "x"}), ((1, 1), SQUARE, {"tol": -1}),
                          ((1, 1), SQUARE, {"tol": np.nan}), (("a", 1), SQUARE, {}), ((1, 1), {"shape": (5, 5)}, {})):
        with pytest.raises(ValueError, match="points_in_polygon"):
            fs.points_in_polygon(pts, poly, **kw)


def test_old_names_keep_their_answers():
    """The loops that point_in_polygon and the CommonRoad reader had before they shared the core."""
    def old(p, v):
        wn = 0
        for a, b in zip(v, np.roll(v, -1, axis=0)):
            side = fs.orient2d(a, b, p)
            if side == 0 and min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1]):
                return 0
            wn += int(a[1] <= p[1] < b[1] and side > 0) - int(b[1] <= p[1] < a[1] and side < 0)
        return 1 if wn else -1
    rng = np.random.default_rng(4)
    for _ in range(40):
        ring = rng.integers(0, 8, (int(rng.integers(3, 10)), 2)).astype(float)
        pts = rng.integers(-1, 9, (30, 2)).astype(float)
        assert [G.point_in_polygon(p, ring) for p in pts] == [old(p, ring) for p in pts]
    assert CR._point_in_polygon(np.array(SQUARE, float), (10 + 5e-10, 5)) and not CR._point_in_polygon(np.array(SQUARE, float), (10.1, 5))


# ---------------------------------------------------------------- choosing with a point: regions that overlap
def _disc(cy, cx, r, shape=(80, 100)):
    y, x = np.mgrid[:shape[0], :shape[1]]
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


BIG, SMALL = _disc(40, 50, 30), _disc(40, 60, 8)


def _forms(masks):
    import realrun
    ext = [realrun.RunSet.from_dense(m) for m in masks]
    return masks, np.stack(masks), realrun.RunFamily.from_runsets(ext)


def test_nested_regions_give_the_inner_one_first():
    for regions in _forms([BIG, SMALL]):
        hit = fs.ledger.region_select_at(regions, x=60, y=40)
        assert hit["labels"] == [2, 1] and hit["chosen"] == [2] and hit["label"] == 2 and hit["distance"] == 0
        np.testing.assert_array_equal(hit["mask"], SMALL)
        assert fs.ledger.region_select_at(regions, x=60, y=40, pick="largest")["chosen"] == [1]
        assert fs.ledger.region_select_at(regions, x=60, y=40, pick=2)["chosen"] == [1]
        both = fs.ledger.region_select_at(regions, x=60, y=40, pick="all")
        assert both["chosen"] == [2, 1] and both["area"] == BIG.sum()
        assert fs.ledger.region_select_at(regions, row=40, col=30)["labels"] == [1]
        table = fs.ledger.blob_features(regions)
        assert table["label"].tolist() == [1, 2] and table["area"].tolist() == [BIG.sum(), SMALL.sum()]    # all pixels of each
        for k, m in enumerate((BIG, SMALL)):
            alone = fs.ledger.blob_features(m.astype(np.int32))
            for key in B.FEATURE_KEYS:
                if key != "label":
                    assert table[key][k] == alone[key][0], key
        only = fs.ledger.blob_features(regions, only=hit["chosen"])
        assert only["n"] == 1 and only["label"].tolist() == [2] and only["area"][0] == SMALL.sum()
    with pytest.raises(ValueError, match="only 2 match"):
        fs.ledger.region_select_at([BIG, SMALL], x=60, y=40, pick=3)


def test_partly_overlapping_equal_and_many_regions():
    a, b = _disc(40, 40, 15), _disc(40, 60, 12)
    assert fs.ledger.region_select_at([a, b], x=52, y=40)["labels"] == [2, 1]
    assert fs.ledger.region_select_at([a, b], x=30, y=40)["labels"] == [1]
    same = [SMALL, SMALL.copy()]
    assert fs.ledger.region_select_at(same, x=60, y=40)["labels"] == [1, 2]
    for pick in ("smallest", "largest"):
        assert fs.ledger.region_select_at(same, x=60, y=40, pick=pick)["chosen"] == [1]
    nest = [_disc(40, 50, r) for r in (12, 30, 6, 20)]
    assert fs.ledger.region_select_at(nest, x=50, y=40)["labels"] == [3, 1, 4, 2]
    assert fs.ledger.blob_features(nest, only=[2, 3])["label"].tolist() == [2, 3]


def test_a_region_in_the_hole_of_another():
    ring = BIG & ~_disc(40, 50, 20)
    core = _disc(40, 50, 10)
    assert fs.ledger.region_select_at([ring, core], x=50, y=40)["labels"] == [2]
    assert fs.ledger.region_select_at([ring, core], x=50, y=15)["labels"] == [1]
    assert not fs.ledger.region_select_at([ring, core], x=50, y=25)["found"]
    parts = fs.ledger.region_select_at(ring | core, x=50, y=40)                           # one mask: its connected parts
    np.testing.assert_array_equal(parts["mask"], core)


def test_a_label_image_of_overlapping_regions_is_never_made_silently():
    import realrun
    family = _forms([BIG, SMALL])[2]
    with pytest.raises(ValueError, match="overlap"):
        realrun.to_labels(family)
    assert realrun.to_labels(family, overlap="first")[40, 60] == 1 and realrun.to_labels(family, overlap="last")[40, 60] == 2


def test_labels_nothing_hit_and_tol():
    lab = B.blob_label(_disc(20, 20, 8) | _disc(20, 60, 5)) * 5                           # numbers 5 and 10
    hit = fs.ledger.blob_select_at(lab, x=60, y=20)
    assert hit["label"] == 10 and hit["mask"].sum() == hit["area"] == (lab == 10).sum()
    none = fs.ledger.blob_select_at(lab, x=40, y=20)
    assert not none["found"] and none["label"] is None and none["chosen"] == [] and not none["mask"].any()
    assert fs.ledger.blob_features(lab, only=none["chosen"])["n"] == 0
    assert not fs.ledger.blob_select_at(lab, x=40, y=20, tol=11.9)["found"]
    near = fs.ledger.blob_select_at(lab, x=40, y=20, tol=20)
    assert near["labels"] == [5, 10] and near["chosen"] == [5] and near["distance"] == 12       # the nearest first, not the smallest
    assert fs.ledger.region_select_at(lab > 0, x=40, y=20, tol=12)["distance"] == 12
    assert fs.ledger.region_select_at(np.zeros((9, 9), bool), x=4, y=4, tol=50)["found"] is False


def test_the_point_is_named_and_inside_the_picture():
    m = np.zeros((20, 40), bool)
    m[4, 30] = True
    assert fs.ledger.region_select_at(m, x=30, y=4)["found"] and fs.ledger.region_select_at(m, row=4, col=30)["found"]
    with pytest.raises(ValueError, match="outside the picture"):
        fs.ledger.region_select_at(m, x=4, y=30)
    for kw in ({}, {"x": 1}, {"x": 1, "row": 2}, {"x": 1, "y": 1, "row": 1, "col": 1}):
        with pytest.raises(ValueError, match="x= and y="):
            fs.ledger.region_select_at(m, **kw)
    with pytest.raises(TypeError):
        fs.ledger.region_select_at(m, 30, 4)
    for kw in ({"x": np.nan, "y": 1}, {"x": 1, "y": 1, "tol": -1}, {"x": 1, "y": 1, "pick": "biggest"}, {"x": 1, "y": 1, "pick": 0}):
        with pytest.raises(ValueError):
            fs.ledger.region_select_at(m, **kw)
    with pytest.raises(ValueError, match="differ in size"):
        fs.ledger.region_select_at([m, m[:5]], x=1, y=1)


def test_polygon_select_at():
    inner = [(2, 2), (8, 2), (8, 8), (2, 8)]
    polys = [SQUARE, inner, HOLE, inner[::-1], [(20, 0), (30, 0), (25, 9)]]
    hit = fs.polygon_select_at(polys, x=5, y=5)
    assert hit["indices"] == [2, 1, 3, 0] and hit["index"] == 2 and hit["polygon"] is HOLE and hit["area"] == 16
    assert fs.polygon_select_at(polys, x=5, y=5, pick="largest")["index"] == 0
    assert fs.polygon_select_at(polys, x=5, y=5, pick="all")["chosen"] == [2, 1, 3, 0]
    assert fs.polygon_select_at(polys, x=5, y=5, pick=3)["index"] == 3
    assert fs.polygon_select_at(polys, x=2, y=5)["indices"] == [1, 3, 0]                    # on the border counts as inside
    assert fs.polygon_select_at([[SQUARE, HOLE], HOLE], x=5, y=5)["indices"] == [1]         # another region in the hole
    assert fs.polygon_select_at([[SQUARE, HOLE]], x=1, y=5)["area"] == 84
    miss = fs.polygon_select_at(polys, x=13, y=5)
    assert not miss["found"] and miss["index"] is None and miss["polygon"] is None and miss["indices"] == []
    near = fs.polygon_select_at(polys, x=13, y=5, tol=3)
    assert near["index"] == 0 and near["distance"] == 3
    contour = {"shape": (40, 40), "cs": [np.array([(r, c) for c, r in p], float) for p in polys]}     # a contour holds (row, col)
    assert fs.polygon_select_at(contour, x=27, y=1)["index"] == 4 and not fs.polygon_select_at(contour, x=1, y=27)["found"]
    assert not fs.polygon_select_at([], x=1, y=1)["found"]


# ---------------------------------------------------------------- features of some objects only
def test_features_of_the_chosen_objects():
    lab = B.blob_label(_disc(20, 20, 8) | _disc(20, 60, 5) | _disc(60, 30, 9)) * 3
    every, some = B.blob_features(lab), B.blob_features(lab, only=[9, 3])
    assert some["n"] == 2 and some["label"].tolist() == [3, 9]
    for key in B.FEATURE_KEYS:
        np.testing.assert_array_equal(some[key], every[key][[0, 2]])
    assert B.blob_features(lab, only=6)["label"].tolist() == [6]
    with pytest.raises(ValueError, match=r"not in the image: \[4\]"):
        B.blob_features(lab, only=[3, 4])
    with pytest.raises(ValueError, match="integers"):
        B.blob_features(lab, only=[3.0])
    vol = np.zeros((6, 6, 6), int)
    vol[0:2], vol[4:] = 2, 5
    assert [p["label"] for p in fs.vol_region_props(vol, only=[5])] == [5] and len(fs.vol_region_props(vol)) == 2
    with pytest.raises(ValueError, match="not in the image"):
        fs.vol_region_props(vol, only=[1])


def test_the_example_runs():
    env = dict(os.environ, PYTHONPATH=ROOT, PYTHONUTF8="1", QT_QPA_PLATFORM="offscreen")
    for at, words in (("212,193", "PASS"), ("5,300", "no coin"), ("0,90,180,70", "PASS: 3 in")):
        done = subprocess.run([sys.executable, os.path.join(ROOT, "examples", "click_select_region.py"), "--at", at],
                              capture_output=True, text=True, encoding="utf-8", env=env, timeout=300)
        assert done.returncode == 0 and words in done.stdout, done.stdout + done.stderr


# ---------------------------------------------------------------- choosing with a dragged rectangle
def _ell(shape=(40, 60)):
    m = np.zeros(shape, bool)
    m[5:30, 5:10] = m[25:30, 5:30] = True                                                  # empty corner: rows 5-24, columns 10-29
    return m


ELL = [(5, 5), (10, 5), (10, 25), (30, 25), (30, 30), (5, 30)]


def test_rectangle_real_shape_not_its_box():
    m = _ell()
    lab = m * 7
    for area, touch, inside in (((12, 6, 10, 10), [], []), ((8, 6, 10, 10), [7], []), ((6, 10, 2, 2), [7], []),
                                ((5, 5, 25, 25), [7], [7]), ((5, 5, 24, 25), [7], []), ((-9, -9, 200, 200), [7], [7]),
                                ((100, 100, 5, 5), [], []), ((5, 5, 0, 25), [], []), ((5, 5, 25, 0), [], [])):
        one = [1] if touch else []
        assert fs.ledger.blob_select_in(lab, area, "touch")["labels"] == touch, area
        assert fs.ledger.blob_select_in(lab, area)["chosen"] == inside, area
        assert fs.ledger.region_select_in(m, area, how="touch")["labels"] == one, area
        assert fs.ledger.region_select_in([m], area)["labels"] == [1] * len(inside), area
    assert fs.polygon_select_in([ELL], (12, 6, 10, 10), "touch")["indices"] == []
    assert fs.polygon_select_in([ELL], (8, 6, 10, 10), "touch")["indices"] == [0]
    assert fs.polygon_select_in([ELL], (6, 10, 2, 2), "touch")["indices"] == [0]              # the rectangle lies in the polygon
    assert fs.polygon_select_in([ELL], (6, 10, 2, 2))["found"] is False
    assert fs.polygon_select_in([ELL], [(5, 5), (30, 30)])["polygons"] == [ELL]               # the border belongs to it
    assert not fs.polygon_select_in([ELL], [(5, 5), (29.9, 30)])["found"]
    assert not fs.polygon_select_in([ELL], (5, 5, 0, 5), "touch")["found"]


def test_rectangle_from_any_corner_and_flat_ones():
    lab = _ell() * 1
    for a, b in (((8, 6), (17, 15)), ((12, 6), (21, 15)), ((0, 0), (59, 39)), ((9, 0), (9, 39)), ((10, 0), (10, 20)), ((7, 7), (7, 7))):
        forms = [[a, b], [b, a], [(a[0], b[1]), (b[0], a[1])], [(b[0], a[1]), (a[0], b[1])]]
        for how in ("inside", "touch"):
            assert len({str(fs.ledger.blob_select_in(lab, f, how)["labels"]) for f in forms}) == 1
            assert len({str(fs.polygon_select_in([ELL], f, how)["indices"]) for f in forms}) == 1
        whole = (a[0], a[1], b[0] - a[0] + 1, b[1] - a[1] + 1)                                 # the window counts whole pixels
        assert fs.ledger.blob_select_in(lab, whole, "touch")["labels"] == fs.ledger.blob_select_in(lab, forms[0], "touch")["labels"]
    assert fs.ledger.blob_select_in(lab, [(9, 0), (9, 39)], "touch")["found"]                  # a line at column 9
    assert not fs.ledger.blob_select_in(lab, [(10, 0), (10, 20)], "touch")["found"]
    assert fs.polygon_select_in([ELL], [(10, 0), (10, 20)], "touch")["found"]                  # runs along the polygon's border
    assert fs.polygon_select_in([ELL], [(7, 7), (7, 7)], "touch")["found"] and not fs.polygon_select_in([ELL], [(15, 7)] * 2, "touch")["found"]


def test_rectangle_with_overlapping_regions_and_holes():
    for regions in _forms([BIG, SMALL, ~BIG]):
        assert fs.ledger.region_select_in(regions, (50, 30, 22, 22))["labels"] == [2]
        got = fs.ledger.region_select_in(regions, (58, 38, 4, 4), "touch")
        assert got["labels"] == [1, 2]
        np.testing.assert_array_equal(got["mask"], BIG | SMALL)
        assert fs.ledger.blob_features(regions, only=got["chosen"])["area"].tolist() == [BIG.sum(), SMALL.sum()]
        assert fs.ledger.region_select_in(regions, (0, 0, 100, 80))["labels"] == [1, 2, 3]
    holed = [SQUARE, HOLE]
    assert fs.polygon_select_in([holed, HOLE], [(4, 4), (6, 6)], "touch")["indices"] == [1]    # only in the hole of the first
    assert fs.polygon_select_in([holed, HOLE], [(4, 4), (8, 6)], "touch")["indices"] == [0, 1]
    assert fs.polygon_select_in([holed, HOLE], [(2, 2), (8, 8)])["indices"] == [1]
    assert fs.polygon_select_in([[(5, -5), (6, -5), (6, 15), (5, 15)]], [(0, 0), (10, 10)], "touch")["found"]      # a cross: no corner in the other


def test_lasso():
    """A drawn outline goes the same way; a concave one must not count what bridges its gap."""
    u = [(0, 0), (30, 0), (30, 30), (20, 30), (20, 10), (10, 10), (10, 30), (0, 30)]
    bridge, left, low = [(5, 20), (25, 20), (25, 22), (5, 22)], [(2, 15), (8, 15), (8, 25), (2, 25)], [(12, 15), (18, 15), (18, 25), (12, 25)]
    assert fs.polygon_select_in([bridge, left, low], u)["indices"] == [1]
    assert fs.polygon_select_in([bridge, left, low], u, "touch")["indices"] == [0, 1]
    assert fs.polygon_select_in([[(0, 0), (30, 0), (30, 10), (0, 10)]], u)["found"]             # shares part of the border
    lab = np.zeros((40, 40), int)
    lab[20:23, 5:26], lab[25:28, 2:8], lab[13:18, 13:18] = 1, 2, 3
    assert fs.ledger.blob_select_in(lab, u)["labels"] == [2] and fs.ledger.blob_select_in(lab, u, "touch")["labels"] == [1, 2]


def test_random_rectangles_against_opencv():
    """Integer polygons, rectangle and polygon drawn 8 times larger: an independent count of the shared pixels."""
    cv2 = pytest.importorskip("cv2")
    rng, k, seen = np.random.default_rng(5), 8, set()
    for simple, ring, _ in _random_polygons(6, 160):
        if not simple:
            continue
        ring = np.round(ring).astype(int)
        lo = rng.integers(0, 90, 2)
        hi = lo + rng.integers(1, 40, 2)
        a, b = np.zeros((120 * k,) * 2, np.uint8), np.zeros((120 * k,) * 2, np.uint8)
        cv2.fillPoly(a, [(ring * k).astype(np.int32)], 1)
        cv2.rectangle(b, tuple(int(v) for v in lo * k), tuple(int(v) for v in hi * k), 1, -1)
        shared, inside = int((a & b).sum()), bool((ring >= lo).all() and (ring <= hi).all())
        got = fs.polygon_select_in([ring], [lo, hi], "touch")["found"]
        if shared > 200 or shared == 0:                                                       # not decided by drawn border pixels
            assert got == (shared > 0)
            seen.add(got)
        assert fs.polygon_select_in([ring], [lo, hi])["found"] == inside
    assert seen == {True, False}


def test_rectangle_refusals():
    lab = _ell() * 1
    for area in ((1, 2, 3), (1, 2, -3, 4), (1, 2, 3, np.nan), [(1, 2)], "abcd", None):
        for call in (lambda a: fs.ledger.blob_select_in(lab, a), lambda a: fs.ledger.region_select_in(lab > 0, a),
                     lambda a: fs.polygon_select_in([ELL], a)):
            with pytest.raises(ValueError, match="area|negative"):
                call(area)
    with pytest.raises(ValueError, match="how must"):
        fs.ledger.blob_select_in(lab, (0, 0, 1, 1), how="part")
    with pytest.raises(ValueError, match="blob_label"):
        fs.ledger.blob_select_in(lab > 0, (0, 0, 1, 1))


# ---------------------------------------------------------------- a reference for existing angles
def test_ref_on_existing_functions():
    assert fs.angle((0, 0), (-1, -1)) == -135 and fs.angle((0, 0), (-1, -1), ref=180) == 225
    u, v = np.random.default_rng(7).normal(size=(2, 50))
    plain = fs.flow_angle(u, v)
    np.testing.assert_array_equal(plain, np.arctan2(v, u))
    turned = fs.flow_angle(u, v, ref=np.pi)
    assert (turned >= 0).all() and (turned < 2 * np.pi).all()
    np.testing.assert_allclose(np.cos(turned - plain), 1.0, rtol=2.3e-10)


# ---------------------------------------------------------------- very many and very small regions
def test_many_single_pixels_beside_a_huge_region():
    """Every second pixel is a region of its own (250,000; 1,000,000 with FULLSEYE_BIG_TEST=1) beside one that fills a third."""
    import realrun
    side = 2000 if os.environ.get("FULLSEYE_BIG_TEST") else 1000
    lab = np.zeros((side, side + side // 2), np.int32)
    yy, xx = np.mgrid[0:side:2, 0:side:2]
    n = yy.size
    lab[yy, xx] = np.arange(1, n + 1).reshape(yy.shape)
    lab[:, side:] = n + 1
    family = realrun.from_labels(lab)
    for how, area in (("inside", (100, 100, 400, 301)), ("touch", (100, 100, 400, 301)), ("touch", (side - 10, 0, 20, 20))):
        want = sorted(set(np.unique(lab[area[1]:area[1] + area[3], area[0]:area[0] + area[2]]).tolist()) - {0})
        assert fs.ledger.blob_select_in(lab, area, how)["labels"] == want
        got = fs.ledger.region_select_in(family, area, how)
        assert got["labels"] == want
        np.testing.assert_array_equal(got["mask"], np.isin(lab, want))
    assert fs.ledger.blob_select_in(lab, (side - 10, 0, 20, 20))["labels"][-1] <= n                # the huge one is not inside
    for call, what in ((fs.ledger.blob_select_at, lab), (fs.ledger.region_select_at, family)):
        one = call(what, x=300, y=200)
        assert one["area"] == 1 and one["label"] == lab[200, 300]
        assert call(what, x=side + 5, y=7)["area"] == side * (side // 2)
        near = call(what, x=301, y=201, tol=60)
        rr, cc = np.nonzero(lab)
        d = np.hypot(rr - 201, cc - 301)
        assert len(near["labels"]) == (d <= 60).sum() and near["distance"] == pytest.approx(math.sqrt(2), rel=2.3e-10)
        assert near["label"] == lab[200, 300]
    few = fs.ledger.blob_features(family, only=[1, n + 1])
    assert few["area"].tolist() == [1.0, side * (side // 2)] and few["label"].tolist() == [1, n + 1]
