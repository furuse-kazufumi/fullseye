# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""形の表だけから描く ``shapedraw`` の門(2026-12-24)。

著者の条件は「線分や円弧も座標が付いた状態で返り、**それを見て同じ図が描ける**」。だから中心は往復の試験:
画像 → 表 → 描き直した画像を、ぼけも雑音も無い元の画像と引き算する。表を文字にし、**この試験の中だけで書いた
読み手**で読み戻して描いても同じ絵になること(文字だけを渡された弱い LLM と同じ立場)も見る。
"""
import copy
import json
import math
import re

import numpy as np
import pytest

import optdraw as O
import shapedraw as D
import shapefeat as F
from shapescene import Scene, bar_scene, cut_scene, flange_scene, odd_scene, part_scene


def _detect(scene, **kw):
    return F.detect_shapes(np.clip(scene.image(blur=0.7, noise=0.005), 0, 1), **kw)


SCENES = {"part": lambda: part_scene(7.3)[0], "bar": bar_scene, "flange": flange_scene, "odd": odd_scene,
          "cut": cut_scene}


@pytest.fixture(scope="module")
def tables():
    return {k: (f().image(), _detect(f())) for k, f in SCENES.items()}


# --------------------------------------------------------------------------- #
# 1. 往復: 画像 → 表 → 画像
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name, mean, worst, share", [
    ("part", 0.001, 0.08, 0.0), ("bar", 0.001, 0.08, 0.0), ("flange", 0.001, 0.08, 0.0),
    ("odd", 0.001, 0.45, 0.001), ("cut", 0.004, 0.45, 0.0005)])
def test_the_figure_is_redrawn_from_the_table_alone(tables, name, mean, worst, share):
    """段 0.5–0.8 の絵で、差の平均・最大・0.1 を超える画素の割合。輪郭が 0.1 px ずれると縁の画素が 0.06 変わる。

    2026-12-24 の実測: 板は最大 0.03、0.1 を超える画素は 0。名前の無い形は、丸まった角と波の継ぎ目で最大 0.36。"""
    clean, t = tables[name]
    redrawn = D.shapes_image(json.loads(json.dumps(t)))          # JSON を通しても同じ
    d = np.abs(redrawn - clean)
    assert redrawn.shape == clean.shape
    assert d.mean() < mean and d.max() < worst and np.mean(d > 0.1) <= share, (d.mean(), d.max(), np.mean(d > 0.1))


@pytest.mark.parametrize("name", ["part", "odd", "cut"])
def test_reading_the_redrawn_figure_gives_the_same_table(tables, name):
    t = tables[name][1]
    again = F.detect_shapes(D.shapes_image(t))
    assert [s["type"] for s in again["shapes"]] == [s["type"] for s in t["shapes"]]
    pairs = list(zip(t["shapes"], again["shapes"]))
    assert pairs
    for a, b in pairs:
        assert math.hypot(a["cx"] - b["cx"], a["cy"] - b["cy"]) < 0.1, a["id"]
        assert len(a.get("segments", ())) == len(b.get("segments", ()))


def _points(text):
    return [[float(v) for v in p.split(",")] for p in text]


def _read_text(text):
    """``shapes_text`` の説明にある書き方だけを見て書いた読み手。 / A reader written from the documented grammar."""
    lines = text.strip().splitlines()
    w, h = map(int, re.match(r"image (\d+)x(\d+) px", lines[0]).groups())
    t = {"kind": "shapetable", "image_shape": [h, w], "background": float(re.search(r"background (\S+)", text)[1]),
         "shapes": []}
    for line in lines[2:]:
        if line.startswith("="):
            continue
        words = line.split(" ?")[0].split()
        s = {"id": words[0], "type": words[1]}
        rest = words[2:]
        plain = [q for q in rest if "=" not in q]
        named = dict(q.split("=") for q in rest if "=" in q)
        for k in ("fill", "right", "left"):
            if k in named:
                s[k] = float(named[k])
        if s["type"] in ("circle", "ellipse", "rectangle", "rounded_rectangle", "slot"):
            s["cx"], s["cy"] = _points([named["c"]])[0]
            if s["type"] == "circle":
                s["r"] = float(named["r"])
            else:
                keys = ("ra", "rb") if s["type"] == "ellipse" else ("l1", "l2")
                s.update(zip(keys, _points([named["half"]])[0]))
                s["angle_deg"] = float(named["angle"])
                s["corner_r"] = float(named.get("corner", 0.0))
        elif s["type"] == "polygon":
            s["vertices"] = _points(plain)
        else:
            segs, at, i = [], None, 0
            while i < len(rest):
                q = rest[i]
                if q == "M":
                    at = _points([rest[i + 1]])[0]
                    i += 2
                elif q == "L":
                    end = _points([rest[i + 1]])[0]
                    segs.append({"type": "line", "p0": at, "p1": end})
                    at, i = end, i + 2
                elif q == "A":
                    r, c = float(rest[i + 1][2:]), _points([rest[i + 2][2:]])[0]
                    end = _points([rest[i + 4]])[0]
                    a0, a1 = (math.degrees(math.atan2(p[1] - c[1], p[0] - c[0])) for p in (at, end))
                    segs.append({"type": "arc", "cx": c[0], "cy": c[1], "r": r, "p0": at, "p1": end, "start_deg": a0,
                                 "end_deg": a1, "clockwise": rest[i + 3] == "cw"})
                    at, i = end, i + 5
                elif q == "P":
                    pts, i = [at], i + 1
                    while i < len(rest) and re.match(r"^-?[\d.]+,-?[\d.]+$", rest[i]):
                        pts.append(_points([rest[i]])[0])
                        i += 1
                    segs.append({"type": "polyline", "points": pts})
                    at = pts[-1]
                else:
                    i += 1
            if s["type"] == "arc":
                s.update({k: v for k, v in segs[0].items() if k != "type"})
            elif s["type"] == "line":
                s.update(p0=segs[0]["p0"], p1=segs[0]["p1"])
            else:
                s["segments"] = segs
        t["shapes"].append(s)
    return t


@pytest.mark.parametrize("name", sorted(SCENES))
def test_the_short_text_is_enough_to_redraw_the_figure(tables, name):
    clean, t = tables[name]
    text = D.shapes_text(t)
    assert len(text) < 0.45 * len(json.dumps(t))                 # 短い: JSON の半分以下
    back = _read_text(text)
    assert [s["id"] for s in back["shapes"]] == [s["id"] for s in t["shapes"]]
    d = np.abs(D.shapes_image(back) - D.shapes_image(t))
    assert d.max() < 0.05, d.max()                               # 小数 2 桁の丸めだけの差


def test_a_wrong_number_shows_up_in_the_difference(tables):
    """往復の試験が目を閉じていないこと: 半径を 0.5 px、中心を 1 px 変えると、差が許容を超える。"""
    clean, t = tables["bar"]
    for key, step in (("r", 0.5), ("cx", 1.0)):
        bad = copy.deepcopy(t)
        next(s for s in bad["shapes"] if s["type"] == "circle")[key] += step
        assert np.abs(D.shapes_image(bad) - clean).max() > 0.2


# --------------------------------------------------------------------------- #
# 2. 手で書いた表
# --------------------------------------------------------------------------- #
HAND = {"image_shape": [120, 200], "background": 0.0, "shapes": [
    {"type": "rectangle", "cx": 100, "cy": 60, "l1": 80, "l2": 40, "angle_deg": 0},
    {"type": "circle", "cx": 60, "cy": 60, "r": 10}, {"type": "circle", "cx": 140, "cy": 60, "r": 10}]}


def test_a_minimal_hand_written_table_is_enough():
    im = D.shapes_image(HAND)
    assert im.shape == (120, 200)
    assert im[60, 100] == 1.0 and im[60, 60] == 0.0 and im[5, 5] == 0.0     # 外側から 1、0、…
    assert im.sum() == pytest.approx(160 * 80 - 2 * math.pi * 100, rel=1e-3)  # 面積は閉じた式どおり
    line = D.shapes_image(HAND, style="outline")
    assert line[60, 100] == 1.0 and line[20, 100] < 0.5                     # 白地に黒い線
    assert D.shapes_text(HAND).count("\n") >= 4
    d = D.shapes_drawing(HAND)
    assert {e["type"] for e in d["entities"]} >= {"circle", "line", "text"}


@pytest.mark.parametrize("change", [
    lambda t: t["shapes"][0].pop("l1"), lambda t: t["shapes"][1].update(r=-1), lambda t: t["shapes"][1].update(r="ten"),
    lambda t: t["shapes"][1].update(cx=float("nan")), lambda t: t["shapes"][0].update(type="blob"),
    lambda t: t.update(shapes={}), lambda t: t["shapes"].append(3),
    lambda t: t["shapes"].append({"type": "profile", "segments": [{"type": "line", "p0": [0, 0]}]}),
    lambda t: t["shapes"].append({"type": "polygon", "vertices": [[0, 0], [1, 1]]}),
])
def test_a_broken_row_is_refused_by_every_drawer(change):
    t = copy.deepcopy(HAND)
    change(t)
    for f in (D.shapes_image, D.shapes_text, D.annotate_shapes_layout, D.shapes_drawing,
              lambda q: D.annotate_shapes(np.zeros((120, 200)), q)):
        with pytest.raises(ValueError):
            f(t)


def test_the_table_is_not_changed(tables):
    t = tables["odd"][1]
    before = json.dumps(t)
    for f in (D.shapes_image, D.shapes_text, D.shapes_drawing, lambda q: D.annotate_shapes_layout(q, margin=60)):
        f(t)
    assert json.dumps(t) == before


# --------------------------------------------------------------------------- #
# 3. 注記
# --------------------------------------------------------------------------- #
def _apart(a, b):
    return a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]


@pytest.mark.parametrize("name, margin", [("part", 0), ("bar", 0), ("flange", 0), ("odd", 0), ("cut", 60)])
def test_no_two_texts_overlap_and_nothing_is_dropped(tables, name, margin):
    t = tables[name][1]
    layout = D.annotate_shapes_layout(t, margin=margin)
    boxes = [x["box"] for x in layout["labels"] + layout["dimensions"]]
    assert layout["unplaced"] == []
    for i, a in enumerate(boxes):
        assert 0 <= a[0] and a[0] + a[2] <= layout["image_shape"][1] and 0 <= a[1] and a[1] + a[3] <= layout["image_shape"][0]
        assert all(_apart(a, b) for b in boxes[i + 1:]), (a, boxes)
    assert {x["id"] for x in layout["labels"]} >= {s["id"] for s in t["shapes"]}      # 全部の形に名前が付く


@pytest.mark.parametrize("scene", [lambda: part_scene(7.3)[0], lambda: part_scene(0)[0], bar_scene, flange_scene])
def test_a_leader_never_runs_through_another_hole(scene):
    """引き出し線は、自分とそれを囲む形のほかの形を通り抜けない(別の穴を指して見えるため)。

    2026-12-24 に実際に起きた: 中央の ⌀6 の引き出し線が、下の ⌀1.2 の穴の真ん中を通った。"""
    t = _detect(scene(), units_per_pixel=0.1)
    circles = {s["id"]: (s["cx"], s["cy"], s.get("r") or min(s.get("l2", 9e9), s.get("rb", 9e9))) for s in t["shapes"]
               if s["within"]}
    layout = D.annotate_shapes_layout(t)
    labels = layout["labels"]
    assert labels and circles
    for x in labels:
        for name, (cx, cy, r) in circles.items():
            if x["leader"] and name != x["id"]:
                a, b = np.array(x["leader"][0], float), np.array(x["leader"][1], float)
                k = np.clip(np.dot([cx, cy] - a, b - a) / max(np.dot(b - a, b - a), 1e-9), 0, 1)
                assert np.hypot(*(a + k * (b - a) - [cx, cy])) > 0.95 * r, (x, name)


def test_equal_holes_are_written_once_with_their_count(tables):
    texts = [x["text"] for x in D.annotate_shapes_layout(tables["bar"][1])["labels"]]
    assert sum("5x" in x for x in texts) == 1 and sum("Ø" in x for x in texts) == 1
    pitch = [x for x in D.annotate_shapes_layout(tables["bar"][1])["dimensions"] if "pitch" in x["id"]]
    assert len(pitch) == 1 and pitch[0]["value"] == pytest.approx(110, abs=0.05)


def test_ink_is_where_the_layout_says(tables):
    """配置の枠の中に文字のインクがあり、注記の無い画像とは、枠・線の近くでしか違わない。"""
    clean, t = tables["bar"]
    im = np.clip(clean, 0, 1)
    out = D.annotate_shapes(im, t, outline=False)
    assert out.shape == im.shape + (3,) and out.min() >= 0 and out.max() <= 1
    changed = np.abs(out - im[:, :, None]).max(axis=2) > 0.05
    for x in D.annotate_shapes_layout(t)["labels"]:
        a, b, w, h = (int(v) for v in x["box"])
        assert changed[b:b + h, a:a + w].any(), x
    assert changed.mean() < 0.15


def test_no_room_is_an_error_that_says_what_to_do():
    small = Scene(48, 48, 0.1).circle(24, 24, 20, 0.9).image(blur=0.5)
    t = F.detect_shapes(small)
    with pytest.raises(ValueError, match="margin"):
        D.annotate_shapes(small, t, font_size=20)
    assert D.annotate_shapes(small, t, margin=80).shape == (208, 208, 3)
    with pytest.raises(ValueError, match="shape|size"):
        D.annotate_shapes(np.zeros((50, 60)), t)


def test_an_unsure_shape_is_marked():
    t = copy.deepcopy(HAND)
    t["shapes"][1].update(id="C1", certainty="low", reasons=["gap_bridged"])
    labels = {x["id"]: x["text"] for x in D.annotate_shapes_layout(t, margin=40)["labels"]}
    assert "?" in labels["C1"] and not any("?" in v for k, v in labels.items() if k != "C1")
    assert re.search(r"^C1 .*\?gap_bridged$", D.shapes_text(t), re.M)
    notes = " ".join(e["text"] for e in D.shapes_drawing(t)["entities"] if e["type"] == "text")
    assert "C1" in notes and "GAP BRIDGED" in notes.upper().replace("_", " ")


# --------------------------------------------------------------------------- #
# 4. 図面
# --------------------------------------------------------------------------- #
def _circles(entities):
    return sorted((round(e["center"][0], 2), round(e["center"][1], 2), round(e["r"], 3)) for e in entities
                  if e["type"] == "circle" and e.get("layer") == "OUTLINE")


@pytest.mark.parametrize("write, read", [(O.drawing_dxf, O.dxf_entities), (O.drawing_svg, O.svg_entities)])
def test_the_drawing_survives_dxf_and_svg(write, read):
    """0.1 mm/画素の帯: 穴 5 つは ⌀2.4、ピッチ 11、外形 58 × 16。読み戻した円と円弧が同じ座標にある。"""
    t = _detect(bar_scene(), units_per_pixel=0.1)
    d = D.shapes_drawing(t)
    assert d["units"] == "mm"
    want = sorted((7.0 + 11.0 * k, 11.0, 1.2) for k in range(5))
    got = _circles(d["entities"])
    assert np.allclose(got, want, atol=0.01), got
    back = read(write(d))
    assert _circles(back["entities"]) == got
    assert sum(e["type"] == "arc" for e in back["entities"]) >= 8        # 角の丸み 4 + 長穴の端 4
    texts = " | ".join(e["text"] for e in back["entities"] if e["type"] == "text")
    for word in ("58.00", "16.00", "5x", "2.40", "11.00"):
        assert word in texts, (word, texts)


def test_without_a_scale_the_drawing_says_so():
    d = D.shapes_drawing(_detect(bar_scene()))
    texts = " | ".join(e["text"] for e in d["entities"] if e["type"] == "text")
    assert d["units"] == "px" and "NO SCALE" in texts
    assert re.findall(r"\S+ \S+ mm\b.{0,9}", texts) == [": 1 mm OF PAPER"]     # mm は紙の上の大きさの話だけ
    assert 'data-units="px"' in O.drawing_svg(d)
    assert D.shapes_drawing(_detect(bar_scene(), units_per_pixel=100, unit="um"))["units"] == "mm"
    with pytest.raises(ValueError):
        D.shapes_drawing(_detect(bar_scene(), units_per_pixel=1.0, unit="deg"))


def test_a_drawing_without_a_unit_still_writes_mm():
    """既存の図(units の無い dict)の SVG は、前と同じ ``data-units="mm"``。"""
    d = D.shapes_drawing(_detect(bar_scene(), units_per_pixel=0.1))
    d.pop("units")
    assert 'data-units="mm"' in O.drawing_svg(d)


def test_the_part_is_turned_level_and_the_turn_is_kept():
    d = D.shapes_drawing(_detect(part_scene(7.3)[0], units_per_pixel=0.5))
    assert d["meta"]["rotated_deg"] == pytest.approx(7.3, abs=0.05)
    holes = [c for c in _circles(d["entities"]) if abs(c[2] - 8) < 0.1]
    assert np.allclose(sorted(holes), [(25, 22.5, 8), (25, 92.5, 8), (145, 22.5, 8), (145, 92.5, 8)], atol=0.05), holes
    kept = D.shapes_drawing(_detect(part_scene(7.3)[0], units_per_pixel=0.5), align=False)
    assert kept["meta"]["rotated_deg"] == 0


def test_nothing_to_draw_is_an_error():
    with pytest.raises(ValueError):
        D.shapes_drawing(F.detect_shapes(np.zeros((40, 40))))
    with pytest.raises(ValueError):
        D.shapes_drawing(HAND, title="図面")


def test_a_table_cannot_ask_for_gigabytes():
    """S-06: 表だけで大きさが決まるので、画素・座標・行・点の数に上限がある(何十 GB を要求できた)。"""
    huge = {"kind": "shapetable", "shapes": [{"type": "circle", "cx": 10.0, "cy": 10.0, "r": 1e9}]}
    for op in (D.shapes_image, D.shapes_text, D.shapes_drawing):
        with pytest.raises(ValueError, match="beyond"):
            op(huge)
    far = {"kind": "shapetable", "shapes": [{"type": "circle", "cx": 30000.0, "cy": 10.0, "r": 5.0}]}
    with pytest.raises(ValueError, match="without image_shape"):
        D.shapes_image(far)
    with pytest.raises(ValueError, match="pixels"):
        D.shapes_image({"kind": "shapetable", "image_shape": [20000, 20000], "shapes": []})
    many = {"kind": "shapetable", "image_shape": [50, 50],
            "shapes": [{"type": "circle", "cx": 10.0, "cy": 10.0, "r": 2.0}] * 10001}
    with pytest.raises(ValueError, match="rows"):
        D.shapes_image(many)
    pts = {"kind": "shapetable", "image_shape": [50, 50],
           "shapes": [{"type": "polygon", "vertices": [[1.0, 1.0], [2.0, 1.0], [2.0, 2.0]] * 40000}]}
    with pytest.raises(ValueError, match="points"):
        D.shapes_image(pts)


def test_a_row_edited_by_hand_is_drawn_and_related_with_its_new_size():
    """S-13: 形の値を手で直した後、関係と図が古い size を使い、図の寸法と輪郭が食い違った。"""
    img = Scene(120, 220, 0.9).circle(50, 60, 20, 0.2).circle(160, 60, 20, 0.2).image(blur=0.7)
    tab = F.detect_shapes(img)
    assert [r["type"] for r in tab["relations"]].count("equal_size") == 1
    edited = copy.deepcopy(tab)
    edited["shapes"][0]["r"] = 30.0
    again = F.shapes_relations(edited)
    assert "equal_size" not in [r["type"] for r in again["relations"]]
    assert again["shapes"][0]["size"]["diameter"] == 60.0 and again["shapes"][0]["size_sd"]["diameter"] is None
    texts = [d.get("text") for d in D.shapes_drawing(edited)["entities"] if d.get("text")]
    assert "\u2300" + "60.0" in texts and not any(t.startswith("C2  2x") for t in texts)


@pytest.mark.parametrize("make", [odd_scene, flange_scene, bar_scene, cut_scene])
def test_the_drawing_agrees_with_the_table_arc_by_arc_and_number_by_number(make):
    """S-08: 図の円弧の向き(反対回りの弧でも通った)と、寸法の文字と値(違う寸法の文字でも通った)を表と照らす。"""
    tab = F.detect_shapes(make().image(blur=0.7))
    d = D.shapes_drawing(tab)
    assert d["meta"]["rotated_deg"] == 0.0
    ox, oy = d["meta"]["origin_px"]
    by = {s["id"]: s for s in tab["shapes"]}
    seen = 0
    for e in d["entities"]:
        if e["type"] != "arc" or e.get("layer") != "OUTLINE" or e.get("tag") not in by:
            continue
        a0, a1 = e["start_deg"], e["end_deg"]
        mid = math.radians(a0 + ((a1 - a0) % 360.0) / 2.0)          # 反時計回り(Y 上向き)の弧の真ん中
        x = ox + e["center"][0] + e["r"] * math.cos(mid)
        y = oy - (e["center"][1] + e["r"] * math.sin(mid))
        B = F._boundary(by[e["tag"]], 0.5)
        assert float(np.min(np.hypot(B[:, 0] - x, B[:, 1] - y))) < 0.6, (e, x, y)
        seen += 1
    dims = d["dimensions"]
    # the flange and the cut scene carry their sizes as notes, not as dimensions
    assert len(dims) == {odd_scene: 10, bar_scene: 3, flange_scene: 0, cut_scene: 0}[make]
    for dm in dims:
        sid, key = dm["name"].split(".", 1)
        if key in by[sid]["size"]:
            want = by[sid]["size"][key]
        else:                                                        # 間隔は関係の値
            want = next(r[key] for r in tab["relations"] if sid in r["members"] and key in r)
        assert dm["value"] == pytest.approx(want, abs=2e-4), dm
        assert float(dm["text"].split()[-1].lstrip("\u2300R")) == pytest.approx(dm["value"], abs=0.051), dm
    assert seen or make is not odd_scene


def test_a_broken_table_is_a_value_error_and_ids_are_plain_text():
    """P3: 壊れた表で KeyError・TypeError・AttributeError が漏れた(文書は ValueError)。id の改行で shapes_text に
    偽の行ができ、制御文字で SVG が壊れた。"""
    good = F.detect_shapes(odd_scene().image(blur=0.7))
    bad_rows = [{"id": "X1", "type": "polygon", "vertices": True}, {"id": "X1", "type": "circle", "cx": 1.0, "r": 2.0},
                {"id": ["X"], "type": "circle", "cx": 1.0, "cy": 2.0, "r": 2.0},
                {"id": "X1", "type": "circle", "cx": 1.0, "cy": 2.0, "r": 2.0, "size": [1]},
                {"id": "X1", "type": {"a": 1}}, {"id": "C1\nC2 circle c=0,0 r=9", "type": "circle", "cx": 1.0, "cy": 2.0, "r": 2.0},
                {"id": "C\x1b1", "type": "circle", "cx": 1.0, "cy": 2.0, "r": 2.0}]
    ops = [F.shapes_relations, D.shapes_image, D.shapes_text, D.annotate_shapes_layout, D.shapes_drawing]
    for row in bad_rows:
        t = copy.deepcopy(good)
        t["shapes"] = [row]
        for op in ops:
            with pytest.raises(ValueError):
                op(t)
    t = copy.deepcopy(good)
    t["units_per_pixel"] = "x"
    for op in ops:
        with pytest.raises(ValueError):
            op(t)
