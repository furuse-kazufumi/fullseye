"""形の認識の 2 回目の独立レビュー(R121_SHAPE-01・-02・-03・-06 と、見落としの細い線)。"""
import numpy as np
import pytest

import shapedraw as D
import shapefeat as F
from shapescene import Scene


def _blur(a, b):
    """numpy だけのガウスぼけ(端は端の値で延ばす)。"""
    r = int(4 * b + 1)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / b) ** 2)
    k /= k.sum()
    for axis in (0, 1):
        a = np.apply_along_axis(lambda q: np.convolve(np.pad(q, r, "edge"), k, "valid"), axis, a)
    return a


def _ring(w, blur, shape="circle"):
    s = Scene(240, 320, 1.0)
    if shape == "circle":
        s.circle(160.3, 120.4, 60, 0.0)
        s.circle(160.3, 120.4, 60 - w, 1.0)
    else:
        s.box(160.3, 120.4, 100, 60, 20, 0, 0.0)
        s.box(160.3, 120.4, 100 - w, 60 - w, 20, 0, 1.0)
    return s.image(blur=blur)


@pytest.mark.parametrize("w,blur", [(1, 1.5), (1, 2.0), (2, 1.0), (2, 1.5), (3, 0.75), (3, 1.25)])
def test_a_blurred_thin_circle_outline_is_one_shape_at_the_centre_line(w, blur):
    # R121_SHAPE-01: ぼけで端の間隔が 3.5 px を超え、線の両側が 3.5〜5 px ずれた 2 つの形(high)になった
    (s,) = F.detect_shapes(_ring(w, blur))["shapes"]
    assert s["type"] == "circle" and s["size"]["diameter"] == pytest.approx(120.0 - w, abs=0.3)
    assert s["certainty"] == "low" and "thin_line_or_thin_ring" in s["reasons"]


@pytest.mark.parametrize("w,blur", [(1, 1.5), (2, 1.25), (3, 1.0)])
def test_a_blurred_thin_rectangle_outline_is_one_shape(w, blur):
    (s,) = F.detect_shapes(_ring(w, blur, "box"))["shapes"]
    assert s["type"] == "rectangle" and s["certainty"] == "low"
    assert s["size"]["length"] == pytest.approx(200.0 - w, abs=0.5)
    assert s["size"]["width"] == pytest.approx(120.0 - w, abs=0.5)


def test_a_sharp_thin_wall_keeps_both_edges_at_high():
    rows = F.detect_shapes(_ring(4, 0.0))["shapes"]
    assert sorted(round(s["size"]["diameter"]) for s in rows) == [112, 120]
    assert all(s["certainty"] == "high" for s in rows)


@pytest.mark.parametrize("w,blur", [(1, 1.2), (2, 1.0), (2, 1.3), (3, 0.9)])
def test_a_blurred_thin_straight_line_is_a_line_and_can_be_drawn(w, blur):
    # 見落としの P1: ぼけた 1〜3 px の直線が長さ数百万 px の楕円になり、作図の op が全部断った
    img = np.ones((160, 200))
    img[80:80 + w, 40:160] = 0.0
    a = _blur(img, blur)
    t = F.detect_shapes(a)
    (s,) = t["shapes"]
    assert s["type"] == "line" and s["size"]["length"] == pytest.approx(120.0, abs=3.5)
    D.annotate_shapes(a, t)
    D.shapes_drawing(t)
    D.shapes_text(t)
    D.shapes_image(t)
    D.annotate_shapes_layout(t)


@pytest.mark.parametrize("w", [3.0, 3.5])
@pytest.mark.parametrize("deg", [0, 15, 30])
def test_a_bar_3_px_wide_is_a_line_not_a_huge_ellipse(w, deg):
    # R121_SHAPE-03: 幅 3.0〜3.5 px の棒が、長さ数千 px の楕円になった
    s = Scene(110, 110, 1.0)
    s.box(55.3, 55.2, 20, w / 2, deg, 0, 0.0)
    (r,) = F.detect_shapes(s.image())["shapes"]
    assert r["type"] in ("line", "slot") and max(v for v in r["size"].values() if v) < 45.0


@pytest.mark.parametrize("H,W", [(64, 64), (100, 150)])
def test_a_noisy_brightness_ramp_does_not_raise(H, W):
    # R121_SHAPE-02: 傾きに少しの雑音を足すと、ぼけの大きい短い鎖の 1 区間で端を削りすぎて IndexError だった
    yy = np.mgrid[0:H, 0:W][0].astype(float)
    for seed in range(6):
        F.detect_shapes(yy / (H - 1) + np.random.default_rng(seed).normal(0.0, 1e-3, (H, W)))
    u8 = np.clip(yy / (H - 1) * 255 + np.random.default_rng(1).normal(0.0, 0.5, (H, W)), 0, 255).astype(np.uint8)
    F.detect_shapes(u8)


def test_the_layout_limit_includes_the_margin():
    # R121_SHAPE-06: 上限を余白を足す前に見ていたので、margin 1 つで何 GiB も確保できた
    t = {"kind": "shapetable", "image_shape": [200, 300],
         "shapes": [{"type": "circle", "cx": 50.0, "cy": 50.0, "r": 10.0}]}
    with pytest.raises(ValueError, match="margin=5000"):
        D.annotate_shapes_layout(t, margin=5000)            # 10300 x 10200 px
    assert len(D.annotate_shapes_layout(t, margin=20)["labels"]) == 1


# --------------------------------------------------------------------------- #
# R121_SHAPE-04・-05 と見落としの P2
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def hexagon():
    import math
    s = Scene(320, 320, 0.2)
    s.polygon([(160 + 50 * math.cos(math.radians(60 * k + 7)), 160 + 50 * math.sin(math.radians(60 * k + 7)))
               for k in range(6)], 0.9)
    t = F.detect_shapes(np.clip(s.image(blur=0.7, noise=0.005), 0, 1))
    assert [x for x in t["shapes"] if x["type"] == "polygon"][0]["regular"]
    return t


def _edited(t, how):
    import copy
    t = copy.deepcopy(t)
    p = [x for x in t["shapes"] if x["type"] == "polygon"][0]
    V = np.array(p["vertices"])
    m = V.mean(0)
    if how == "inward":
        V[0] = m + 0.6 * (V[0] - m)                 # 外形の箱は変わらないことが多い
    elif how == "delete":
        V = V[1:]
    elif how == "outward":
        V[0] = m + 1.4 * (V[0] - m)
    p["vertices"] = V.tolist()
    return t


def _texts(d):
    return [e["text"] for e in d["entities"] if e["type"] == "text"]


@pytest.mark.parametrize("how", ["inward", "delete", "outward"])
def test_an_edit_that_breaks_the_polygon_drops_the_regular_sizes_everywhere(hexagon, how):
    # R121_SHAPE-04: 外形の箱が変わらない直し(内へ動かした頂点・消した頂点)では正多角形の印と古い対辺が残った
    t = _edited(hexagon, how)
    p = [x for x in F.shapes_relations(t)["shapes"] if x["type"] == "polygon"][0]
    assert p["regular"] is False and "side" not in p["size"] and "across_flats" not in p["size"]
    # 見落としの P2: shapes_relations を通さずに描いても、正多角形でない頂点の対辺を書かない
    texts = _texts(D.shapes_drawing(t))
    assert len(texts) > 0
    assert not any("across flats" in x for x in texts)


def test_an_unedited_hexagon_keeps_its_regular_sizes(hexagon):
    p = [x for x in F.shapes_relations(hexagon)["shapes"] if x["type"] == "polygon"][0]
    assert p["regular"] and "across_flats" in p["size"]
    texts = _texts(D.shapes_drawing(hexagon))
    assert len(texts) > 0
    assert any("6 sides, across flats" in x for x in texts)


@pytest.mark.parametrize("H,W,d,blur", [(64, 64, 40, 8), (120, 160, 80, 16)])
def test_a_shape_too_blurred_to_measure_is_reported_as_missed(H, W, d, blur):
    # R121_SHAPE-05: ぼけの上限で外した輪郭を数えず、edges_explained 1.0・missed [] と答えた
    s = Scene(H, W, 1.0)
    s.circle(W / 2 + 0.3, H / 2 + 0.2, d / 2, 0.0)
    t = F.detect_shapes(_blur(s.image(), blur))
    assert t["shapes"] == [] and t["edges_explained"] < 0.5 and len(t["missed"]) == 1


def test_a_plain_ramp_is_still_not_an_unexplained_edge():
    t = F.detect_shapes(np.mgrid[0:64, 0:64][0] / 63.0)
    assert t["edges_explained"] == 1.0 and t["missed"] == []
