# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""画像から形と関係を読む ``shapefeat`` の門(2026-12-24)。

真値は :mod:`shapescene` の面積の割合で描いた画像。許容値は、2026-12-24 に測った最大のずれに余裕を足した数で、
測った数は各試験の注釈に書く。**外れ始める所(雑音・ぼけ・切れ目・傾き・線の図)も試験にする** ——
説明に書いた限界が本当かどうかは、限界の手前で通り、向こうで説明どおりに変わることでしか確かめられない。
"""
import json
import math
from pathlib import Path

import numpy as np
import pytest

import shapedraw
import shapefeat as F
from shapescene import (Scene, bar_scene, cut_scene, flange_scene, match, odd_scene, part_scene, worst)


@pytest.fixture(scope="module")
def part():
    scene, truth = part_scene(7.3)
    return scene, truth, F.detect_shapes(scene.image(blur=0.7, noise=0.01))


def _relations(table, kind):
    return [r for r in table["relations"] if r["type"] == kind]


# --------------------------------------------------------------------------- #
# 1. 真値との一致
# --------------------------------------------------------------------------- #
def test_every_shape_of_the_part_is_found_with_its_true_size(part):
    """10 個の形が、型・中心・寸法・向きまで合う(実測の最大 = 中心 0.02 px、半分の寸法 0.02 px、角の丸み 0.1 px)。"""
    _, truth, t = part
    rows = match(t, truth)
    assert rows
    assert None not in rows and len(t["shapes"]) == len(truth) == 10, [s["type"] for s in t["shapes"]]
    centre, size = worst(rows, truth)
    assert centre < 0.05 and size < 0.05
    for row, (kind, _, _, q) in zip(rows, truth):
        if "corner_r" in q:
            assert row["corner_r"] == pytest.approx(q["corner_r"], abs=0.3)
        if kind != "circle":            # 向きは画面で時計回り(y が下)
            assert abs((row["angle_deg"] - 7.3 + 90) % 180 - 90) < 0.3
        assert row["certainty"] == "high" and row["reasons"] == []
    assert t["edges_explained"] > 0.99 and t["missed"] == [] and t["dropped"] == 0


def test_the_table_is_plain_json_and_states_its_conventions(part):
    t = part[2]
    assert json.loads(json.dumps(t)) == t
    assert t["kind"] == "shapetable" and t["image_shape"] == [420, 460]
    assert t["unit"] == "px" and t["units_per_pixel"] is None
    assert "clockwise" in t["coordinates"]["angle"] and "down" in t["coordinates"]["y"]


def _walk(shape):
    """行の線分・円弧が、描く順に端から端までつながっていることを、行の数だけから確かめる。"""
    segs = shape["segments"]
    for a, b in zip(segs, segs[1:] + ([segs[0]] if shape["closed"] else [])):
        assert math.dist(a["p1"], b["p0"]) < 2e-3, (shape["id"], a, b)
    for g in segs:
        if g["type"] != "arc":
            continue
        for end, deg in (("p0", g["start_deg"]), ("p1", g["end_deg"])):
            x = g["cx"] + g["r"] * math.cos(math.radians(deg))
            y = g["cy"] + g["r"] * math.sin(math.radians(deg))
            assert math.dist((x, y), g[end]) < 2e-3 + 2e-5 * g["r"], (shape["id"], g)


@pytest.mark.parametrize("scene", [odd_scene, cut_scene, bar_scene])
def test_segments_carry_coordinates_and_join_end_to_end(scene):
    """線分は両端、円弧は中心・半径・始点と終点の角度・回る向きを持ち、前の終点が次の始点になる。"""
    t = F.detect_shapes(scene().image(blur=0.7, noise=0.005))
    with_segments = [s for s in t["shapes"] if s.get("segments")]
    assert with_segments
    for s in with_segments:
        _walk(s)
    for s in t["shapes"]:
        if s["type"] == "polygon":                                  # 頂点を順に結ぶだけなので区間は持たない
            assert len(s["vertices"]) == s["n_sides"] and "segments" not in s
        else:
            assert ("segments" in s) == (s["type"] not in ("circle", "ellipse", "line", "arc")), s["id"]


def test_arc_direction_and_angles_match_the_d_shape():
    """D 形(半径 50 の円を x = 100 で切った物)は、直線 1 本と円弧 1 本。円弧の角度と向きは真値から出る。"""
    t = F.detect_shapes(odd_scene().image(blur=0.7, noise=0.005))
    d = min(t["shapes"], key=lambda s: math.hypot(s["cx"] - 75, s["cy"] - 80))
    assert d["type"] == "profile" and d["closed"]
    assert sorted(g["type"] for g in d["segments"]) == ["arc", "line"]
    arc = next(g for g in d["segments"] if g["type"] == "arc")
    assert (arc["cx"], arc["cy"], arc["r"]) == pytest.approx((80, 80, 50), abs=0.1)
    half = math.degrees(math.acos(20 / 50))         # 弦の端の角度は ±66.42°、円弧は左側を回る 227.2°
    ends = sorted(((a + 180) % 360) - 180 for a in (arc["start_deg"], arc["end_deg"]))
    assert ends == pytest.approx([-half, half], abs=0.5)
    sweep = (arc["end_deg"] - arc["start_deg"]) % 360 if arc["clockwise"] else (arc["start_deg"] - arc["end_deg"]) % 360
    assert sweep == pytest.approx(360 - 2 * half, abs=1.0)


@pytest.mark.parametrize("seed", [18, 53, 87, 208, 1, 2, 3, 4, 5, 6])
def test_random_overlapping_shapes_still_join_and_have_an_extent(seed):
    """でたらめに重ねた円・箱・多角形でも、区間は端でつながり、つぶれた区間や、ほぼ直線の巨大な円弧は出ない。

    先頭の 4 つの種は、細い楔がつぶれて長さ 0 の図形になった物と、半径 4 万画素の円弧の端が 0.08 px ずれた物。"""
    g = np.random.default_rng(seed)
    h, w = (int(v) for v in g.integers(40, 220, 2))
    s = Scene(h, w, float(g.random()))
    for _ in range(g.integers(1, 9)):
        kind, x, y = g.integers(4), g.uniform(-10, w + 10), g.uniform(-10, h + 10)
        a, b = g.uniform(2, 60, 2)
        v, deg = float(g.random()), g.uniform(0, 180)
        if kind == 0:
            s.circle(x, y, a, v)
        elif kind == 1:
            s.ellipse(x, y, max(a, b), min(a, b), deg, v)
        elif kind == 2:
            s.box(x, y, max(a, b), min(a, b), deg, g.choice([0, min(a, b), min(a, b) / 3]), v)
        else:
            s.polygon(g.uniform([0, 0], [w, h], (g.integers(3, 7), 2)), v)
    t = F.detect_shapes(s.image(g.choice([0, 0.7, 2]), g.choice([0, 0.02, 0.1]), seed))
    for q in t["shapes"]:
        if q.get("segments"):
            _walk(q)
            assert all(math.dist(c["p0"], c["p1"]) > 0.01 for c in q["segments"] if c["type"] == "line"), q["id"]
        if q["type"] in ("profile", "path", "polygon"):
            assert max(q["size"]["extent_x"], q["size"]["extent_y"]) > 5, q["id"]


def test_what_is_neither_line_nor_arc_is_kept_and_flagged():
    """波打つ円は直線にも円弧にも乗らない。折れ線のまま残り、理由が付く(黙って円にしない)。"""
    t = F.detect_shapes(odd_scene().image(blur=0.7, noise=0.005))
    wavy = min(t["shapes"], key=lambda s: math.hypot(s["cx"] - 430, s["cy"] - 220))
    assert wavy["type"] == "profile"
    kinds = {g["type"] for g in wavy["segments"]}
    assert "polyline" in kinds or len(wavy["segments"]) >= 10
    if "polyline" in kinds:
        assert "part_kept_as_polyline" in wavy["reasons"] and wavy["certainty"] == "low"


def test_shapes_cut_by_the_border_stay_open_and_say_so():
    t = F.detect_shapes(cut_scene().image(blur=0.7, noise=0.005))
    cut = [s for s in t["shapes"] if not s["closed"]]
    assert len(cut) == 3 and all("touches_image_border" in s["reasons"] for s in cut)
    assert [s["type"] for s in t["shapes"] if s["closed"]] == ["circle"]


# --------------------------------------------------------------------------- #
# 2. 入力の形と単位
# --------------------------------------------------------------------------- #
def test_the_answer_does_not_depend_on_the_kind_of_image(part):
    scene, truth, t = part
    im = np.clip(scene.image(blur=0.7), 0, 1)
    for other in (np.round(im * 255).astype(np.uint8), 1.0 - im, im * 1000.0 - 3.0,
                  np.stack([im, im * 0.5, im * 0.8], axis=2)):
        rows = match(F.detect_shapes(other), truth)
        assert None not in rows
        assert max(worst(rows, truth)) < 0.05


def test_sizes_are_real_only_when_the_scale_is_given():
    im = bar_scene().image(blur=0.7)
    px, mm = F.detect_shapes(im), F.detect_shapes(im, units_per_pixel=0.1)
    assert px["unit"] == "px" and mm["unit"] == "mm"
    for a, b in zip(px["shapes"], mm["shapes"]):
        assert (a["cx"], a["cy"]) == (b["cx"], b["cy"])          # 位置は画素のまま
        for k, v in a["size"].items():
            assert b["size"][k] == pytest.approx(0.1 * v, abs=2e-4)
    hole = next(s for s in mm["shapes"] if s["type"] == "circle")
    assert hole["size"]["diameter"] == pytest.approx(2.4, abs=0.005)


def test_nothing_is_reported_where_there_is_nothing():
    assert F.detect_shapes(np.full((60, 80), 3.0))["shapes"] == []
    noise = np.random.default_rng(0).normal(0.5, 0.1, (300, 300))
    assert F.detect_shapes(noise)["shapes"] == []


@pytest.mark.parametrize("bad", [
    lambda im: F.detect_shapes(im[0]), lambda im: F.detect_shapes(im[:8, :8]),
    lambda im: F.detect_shapes(np.where(im > 0.5, np.nan, im)), lambda im: F.detect_shapes(im, units_per_pixel=0.0),
    lambda im: F.detect_shapes(im, tol_px=-1), lambda im: F.detect_shapes(im, min_contrast=2.0),
    lambda im: F.detect_shapes(im, sigma=0.1), lambda im: F.detect_shapes(im, max_shapes=0),
    lambda im: F.shapes_relations({}), lambda im: F.shapes_relations({"kind": "shapetable"}),
    lambda im: F.shapes_relations(F.detect_shapes(im), tol_px=0.0),
])
def test_bad_input_is_refused(bad):
    with pytest.raises((ValueError, TypeError)):
        bad(Scene(64, 64, 0.1).circle(32, 32, 20, 0.9).image())


# --------------------------------------------------------------------------- #
# 3. 関係
# --------------------------------------------------------------------------- #
def test_relations_of_a_flange():
    t = F.detect_shapes(flange_scene().image(blur=0.7, noise=0.01))
    assert [s["type"] for s in t["shapes"]] == ["circle"] * 8
    six = _relations(t, "equal_size")
    assert len(six) == 1 and len(six[0]["members"]) == 6
    ring, = _relations(t, "circular_pattern")
    assert sorted(ring["members"]) == sorted(six[0]["members"])
    assert ring["pitch_diameter"] == pytest.approx(250, abs=0.1) and ring["step_deg"] == pytest.approx(60, abs=0.1)
    assert (ring["cx"], ring["cy"]) == pytest.approx((230, 210), abs=0.05)
    both, = _relations(t, "concentric")
    assert len(both["members"]) == 2
    assert _relations(t, "equal_spacing") == [] and _relations(t, "grid") == []


def test_relations_of_a_bar_and_how_they_break():
    """穴を 1 つ 3 画素ずらせば等間隔が消え、径を 2 画素変えれば同じ径の組から外れる。"""
    t = F.detect_shapes(bar_scene().image(blur=0.7, noise=0.01))
    row, = _relations(t, "equal_spacing")
    x = {s["id"]: s["cx"] for s in t["shapes"]}
    assert [round(x[m]) for m in row["members"]] == [100, 210, 320, 430, 540]
    assert row["pitch"] == pytest.approx(110, abs=0.05)
    assert [len(r["members"]) for r in _relations(t, "equal_size")] == [5, 2]
    assert _relations(t, "mirror_symmetry")          # 左右対称の 1 本
    moved = F.detect_shapes(bar_scene(shift=3.0).image(blur=0.7, noise=0.01))
    assert [len(r["members"]) for r in _relations(moved, "equal_spacing")].count(5) == 0
    assert not _relations(moved, "mirror_symmetry")
    bigger = F.detect_shapes(bar_scene(radius=14.0).image(blur=0.7, noise=0.01))
    assert [len(r["members"]) for r in _relations(bigger, "equal_size")] == [4, 2]


def test_grid_pitches_and_directions(part):
    t = part[2]
    grid, = _relations(t, "grid")
    assert (grid["nx"], grid["ny"]) == (2, 2)
    assert (grid["pitch_x"], grid["pitch_y"]) == pytest.approx((240, 140), abs=0.05)
    parallel, = _relations(t, "parallel")
    assert len(parallel["members"]) == 3             # 外形・長方形・長穴
    assert _relations(t, "mirror_symmetry") == []    # 長方形と楕円は左右で違う


def test_relations_can_be_redone_with_another_tolerance():
    t = F.detect_shapes(bar_scene(shift=1.6).image(blur=0.7))
    assert [len(r["members"]) for r in _relations(t, "equal_spacing")].count(5) == 0
    before = json.dumps(t)
    loose = F.shapes_relations(t, tol_px=2.0)
    assert [len(r["members"]) for r in _relations(loose, "equal_spacing")].count(5) == 1
    assert json.dumps(t) == before and loose["relation_tol_px"] == 2.0      # 渡した表は変えない


# --------------------------------------------------------------------------- #
# 4. 外れ始める所
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("noise, centre, size", [(0.06, 0.25, 0.12), (0.12, 0.5, 0.3), (0.18, 0.7, 0.4)])
def test_noise_up_to_three_tenths_of_the_step(noise, centre, size):
    """明暗の段は 0.6。雑音がその 0.1 / 0.2 / 0.3 でも全部見つかる(実測の最大 = 中心 0.14 / 0.28 / 0.39 px)。"""
    scene, truth = part_scene(7.3)
    rows = match(F.detect_shapes(scene.image(0.7, noise, seed=1)), truth)
    assert None not in rows
    c, s = worst(rows, truth)
    assert c < centre and s < size


@pytest.mark.parametrize("blur, size, lost", [(2.0, 0.15, 0), (4.0, 1.5, 1)])
def test_blur_up_to_four_pixels(blur, size, lost):
    """ぼけ σ 2 は全部、4 は 10 個のうち 1 つまで落ちる(12 枚の実測で 120 個中 115 個。寸法のずれの最大 0.08 と
    1.05 px)。"""
    scene, truth = part_scene(7.3)
    rows = match(F.detect_shapes(scene.image(blur, 0.01)), truth)
    assert rows.count(None) <= lost and worst(rows, truth)[1] < size


def test_a_gap_is_bridged_and_reported():
    """輪郭が 1 か所消えた円と長方形は、つないだ上で確かさを下げて coverage に出す。"""
    im = Scene(200, 420, 0.1).circle(100, 100, 60, 0.9).box(290, 100, 80, 50, 0, 0, 0.9).image(blur=0.6)
    y, x = np.mgrid[:200, :420]
    for cx, cy, r in ((100, 40, 14), (290, 50, 14)):
        im = 0.5 + (im - 0.5) * (1.0 - np.exp(-((((x - cx) ** 2 + (y - cy) ** 2) / r ** 2) ** 2)))
    t = F.detect_shapes(im + np.random.default_rng(0).normal(0, 0.01, im.shape))
    # 薄れた所そのものの縁(灰色のにじみ)は本物の明暗の段なので、開いた線として別に出る
    whole = [s for s in t["shapes"] if s["closed"]]
    assert whole
    assert [s["type"] for s in whole] == ["circle", "rectangle"]
    for s in whole:
        assert s["certainty"] == "low" and "gap_bridged" in s["reasons"] and 0.85 < s["coverage"] < 0.98
    assert whole[0]["r"] == pytest.approx(60, abs=0.05)


def test_a_tilted_view_turns_circles_into_ellipses():
    """真上から cos(20°) に縮んだ円は、円とは言わない。0.1° なら円のまま(差 0.00006 画素)。"""
    k = math.cos(math.radians(20))
    t = F.detect_shapes(Scene(200, 200, 0.1).ellipse(100, 100, 60, 60 * k, 90, 0.9).image(blur=0.7))
    e, = t["shapes"]
    assert e["type"] == "ellipse" and (e["ra"], e["rb"]) == pytest.approx((60, 60 * k), abs=0.05)


def test_a_line_drawing_gives_both_sides_of_the_stroke():
    """線で描いた円は、線の外側と内側の 2 つの円になる(説明に書いた限界)。同心として対にはなる。"""
    t = F.detect_shapes(Scene(200, 200, 0.9).circle(100, 100, 60, 0.1).circle(100, 100, 54, 0.9).image(blur=0.7))
    assert sorted(s["r"] for s in t["shapes"]) == pytest.approx([54, 60], abs=0.05)
    assert len(_relations(t, "concentric")) == 1


def test_the_limits_are_reported_not_hidden():
    scene, _ = part_scene()
    t = F.detect_shapes(scene.image(blur=0.7), max_shapes=3)
    assert len(t["shapes"]) == 3 and t["dropped"] == 7


PHOTO = (Path(__file__).resolve().parents[1] / "docs" / "articles" / "assets" / "poc" / "poc_camera_calibration"
         / "06_real_board.png")


def test_a_photograph_of_a_checkerboard():
    """実写 1 枚(OpenCV 配布の校正板 left04、傾きとレンズのひずみあり): 黒い升 35 個の全部に閉じた輪郭が付く。

    隣の升と角で触れ、少し歪んでいるので、型は長方形・角丸長方形・四角い profile に分かれる。真の寸法は無いので、
    数と、大きさの範囲と、描き直せることだけを見る。"""
    Image = pytest.importorskip("PIL.Image")
    if not PHOTO.is_file():
        pytest.skip("the published figure is not in this copy of the repository")
    im = np.asarray(Image.open(PHOTO).convert("L"), dtype=float)[210:550, 150:580] / 255.0
    t = F.detect_shapes(im)
    squares = [s for s in t["shapes"] if s["closed"] and s["inside"] == "dark"
               and 30 < max(s["size"].get("length", 0), s["size"].get("extent_y", 0)) < 60]
    assert len(squares) == 35
    boxes = [s for s in squares if s["type"] in ("rectangle", "rounded_rectangle")]
    assert len(boxes) >= 18
    assert max(s["max_dev_px"] for s in squares) < 3.0
    rows = t["shapes"]
    assert rows
    for s in rows:
        assert 0 <= s.get("corner_r", 0) <= min(s.get("l1", 1e9), s.get("l2", 1e9)), s["id"]
    assert "R1 " in shapedraw.shapes_text(t) and shapedraw.shapes_image(t).shape == im.shape


def _outline_scene(t):
    img = np.ones((260, 420))
    img[40:40 + t, 40:240] = img[160 - t:160, 40:240] = 0.0
    img[40:160, 40:40 + t] = img[40:160, 240 - t:240] = 0.0
    yy, xx = np.mgrid[:260, :420].astype(float)
    acc = np.zeros_like(img)
    for i in range(4):
        for j in range(4):
            r = np.hypot(xx + (i + 0.5) / 4 - 0.5 - 330, yy + (j + 0.5) / 4 - 0.5 - 100)
            acc += (r <= 30) & (r > 30 - t)
    return np.minimum(img, 1.0 - acc / 16.0)


@pytest.mark.parametrize("t", [1, 2, 3])
def test_a_drawing_in_thin_lines_gives_one_shape_on_the_line(t):
    """S-01: 1〜3 px の線の長方形 200 × 120 と外径 60 の円は、線の中心の 1 つの形(作り話の角の丸み無し)。"""
    tab = F.detect_shapes(_outline_scene(t))
    by = {s["type"]: s for s in tab["shapes"]}
    assert sorted(by) == ["circle", "rectangle"]
    assert by["rectangle"]["size"]["length"] == pytest.approx(200 - t, abs=0.05)
    assert by["rectangle"]["size"]["width"] == pytest.approx(120 - t, abs=0.05)
    assert by["circle"]["size"]["diameter"] == pytest.approx(60 - t, abs=0.1)
    rows = tab["shapes"]
    assert len(rows) == 2
    assert all(s["line_drawing"] and s["stroke"] < 0.5 for s in rows)


@pytest.mark.parametrize("t", [1, 2, 3])
def test_a_thin_straight_line_is_a_line(t):
    """S-04: 1〜3 px の線の直線は line(3 px が長さ 2276 の楕円、1〜2 px が型の無い多角形、にならない)。
    4 px からは両側の端を別々に測れるので、幅のある棒(下の試験)。"""
    img = np.ones((120, 400))
    img[60 - t // 2:60 - t // 2 + t, 50:350] = 0.0
    tab = F.detect_shapes(img)
    assert [s["type"] for s in tab["shapes"]] == ["line"]
    s = tab["shapes"][0]
    assert s["size"]["length"] == pytest.approx(300, abs=1.0) and s["certainty"] == "low"
    assert s["p0"][1] == pytest.approx(59.5 - t // 2 + t / 2, abs=0.3)
    assert np.abs(shapedraw.shapes_image(tab, line_width=t) - img).mean() < 0.01


@pytest.mark.parametrize("seed", [0, 1, 3, 5])
@pytest.mark.parametrize("kind", ["circle", "box"])
def test_an_outline_broken_by_blur_and_noise_is_one_shape(kind, seed):
    """S-12: ぼけ σ 2 と雑音 0.08〜0.1 で切れた円・長方形は、開いた線の数本(certainty high)でなく 1 つの形(low)。"""
    s = Scene(160, 200, 0.9)
    if kind == "circle":
        s.circle(100.3, 80.2, 40, 0.2)
    else:
        s.box(100.3, 80.2, 60, 35, 12, 0, 0.2)
    for noise in (0.08, 0.1):
        tab = F.detect_shapes(s.image(2.0, noise, seed))
        assert [q for q in tab["shapes"] if not q["closed"] and q["certainty"] != "low"] == []
        closed = [q for q in tab["shapes"] if q["closed"]]
        assert len(closed) == 1 and closed[0]["type"] in ("circle", "ellipse", "rectangle")
        assert math.hypot(closed[0]["cx"] - 100.3, closed[0]["cy"] - 80.2) < 0.6


def test_sizes_in_metres_keep_their_digits():
    """S-05: 寸法は単位によらず 0.0001 px に当たる桁まで(m の表で 2〜7.5 % 違い、size_sd が 0.0 だった)。"""
    img = Scene(160, 200, 0.9).circle(100.3, 80.2, 23.456, 0.2).image(blur=0.7, noise=0.01, seed=1)
    px = F.detect_shapes(img)["shapes"][0]
    m = F.detect_shapes(img, units_per_pixel=2.5e-5, unit="m")["shapes"][0]
    assert m["size"]["diameter"] == pytest.approx(px["size"]["diameter"] * 2.5e-5, rel=1e-5)
    assert m["size_sd"]["diameter"] > 0 and m["size_sd"]["diameter"] == pytest.approx(
        px["size_sd"]["diameter"] * 2.5e-5, rel=0.05)
    tab = F.detect_shapes(img, units_per_pixel=2.5e-5, unit="m")
    assert json.loads(json.dumps(tab)) == tab


@pytest.mark.parametrize("t", [4, 5])
def test_a_bar_whose_two_edges_are_separable_keeps_its_width(t):
    """SHAPE-01: 両側の端の間隔が 3.5 px 以上の棒は line にせず、両側の端から幅を測る(長さはぼけで少し長く low)。"""
    img = np.ones((120, 400))
    img[60 - t // 2:60 - t // 2 + t, 50:350] = 0.0
    (s,) = F.detect_shapes(img)["shapes"]
    assert s["type"] == "slot" and s["size"]["width"] == pytest.approx(t, abs=0.1)
    assert s["size"]["length"] == pytest.approx(300, abs=1.0) and s["certainty"] == "low"
