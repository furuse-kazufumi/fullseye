"""形の認識の独立レビュー(SHAPE-01・-02・-03・-05)。"""
import numpy as np
import pytest

import shapedraw as D
import shapefeat as F


def _supersample(mask, sub):
    H, W = mask.shape
    return mask.reshape(H // sub, sub, W // sub, sub).mean((1, 3))


def _grid(n, sub=8):
    yy, xx = np.mgrid[0:n * sub, 0:n * sub] / sub + 0.5 / sub
    return yy, xx


@pytest.mark.parametrize("make", ["ramp64", "ramp100x150", "ramp_uint8", "ramp_rgb", "ramp_transposed"])
def test_a_brightness_gradient_is_not_an_edge_and_does_not_crash(make):
    # SHAPE-02: 明るさの傾きの画像で、端の幅が 3 万 px と出て IndexError だった(MCP の見本の実行も落ちた)
    yy = np.mgrid[0:64, 0:64][0] / 63.0
    img = {"ramp64": yy, "ramp100x150": np.mgrid[0:100, 0:150][0] / 99.0, "ramp_uint8": (yy * 255).astype(np.uint8),
           "ramp_rgb": np.dstack([yy] * 3), "ramp_transposed": yy.T}[make]
    tab = F.detect_shapes(img)
    assert [s for s in tab["shapes"] if s["certainty"] != "low"] == []      # most ramps give no row at all


def test_a_real_shape_on_a_gradient_is_still_found():
    yy, xx = np.mgrid[0:120, 0:160]
    disk = np.where((yy - 60) ** 2 + (xx - 80) ** 2 <= 900, 0.0, 1.0)
    (s,) = F.detect_shapes(0.2 * disk + yy / 119.0)["shapes"]
    assert s["type"] == "circle" and s["size"]["diameter"] == pytest.approx(60.0, abs=0.3)


def test_the_standard_sample_input_runs():
    opassist = pytest.importorskip("opassist")
    args = opassist.sample_input("detect_shapes")
    a, kw = args if isinstance(args, tuple) and len(args) == 2 and isinstance(args[1], dict) else ((args,), {})
    assert F.detect_shapes(*a, **kw)["kind"] == "shapetable"


@pytest.mark.parametrize("w", [4, 5, 7])
def test_a_thin_washer_keeps_both_edges(w):
    # SHAPE-01: 肉厚 4 px の座金が「線画」の円 1 つ(certainty high)になった。両側の端を測る
    yy, xx = _grid(160)
    d = np.hypot(yy - 80, xx - 80)
    img = 1.0 - 0.8 * _supersample(((d <= 40) & (d >= 40 - w)).astype(float), 8)
    dia = sorted(s["size"]["diameter"] for s in F.detect_shapes(img)["shapes"])
    assert dia == pytest.approx([80.0 - 2 * w, 80.0], abs=0.3)


def test_a_pin_in_a_hole_and_a_key_in_a_slot_keep_both_outlines():
    yy, xx = _grid(160)
    d = np.hypot(yy - 80, xx - 80)
    pin = np.where(d <= 30, 0.2, 1.0)
    pin = np.where(d <= 26, 0.7, pin)
    dia = sorted(s["size"]["diameter"] for s in F.detect_shapes(_supersample(pin, 8))["shapes"])
    assert dia == pytest.approx([52.0, 60.0], abs=0.3)
    ax, ay = np.abs(xx - 80), np.abs(yy - 80)
    key = np.where((ax <= 50) & (ay <= 15), 0.2, 1.0)
    key = np.where((ax <= 46) & (ay <= 11), 0.7, key)
    rows = F.detect_shapes(_supersample(key, 8))["shapes"]
    got = sorted((s["size"]["length"], s["size"]["width"]) for s in rows)
    assert np.allclose(got, [(92.0, 22.0), (100.0, 30.0)], atol=0.3)


@pytest.mark.parametrize("w", [1, 2])
def test_a_thin_line_drawing_is_one_shape_at_the_centre_with_low_certainty(w):
    yy, xx = _grid(160)
    d = np.hypot(yy - 80, xx - 80)
    img = 1.0 - 0.8 * _supersample(((d <= 40) & (d >= 40 - w)).astype(float), 8)
    (s,) = F.detect_shapes(img)["shapes"]
    assert s["size"]["diameter"] == pytest.approx(80.0 - w, abs=0.1)
    assert s["certainty"] == "low" and "thin_line_or_thin_ring" in s["reasons"]


def test_text_and_layout_of_a_large_image_are_not_refused():
    # SHAPE-03: 絵を作らない shapes_text と配置まで、4000 万画素の上限で断っていた
    big = {"kind": "shapetable", "image_shape": [6000, 8000],
           "shapes": [{"type": "circle", "cx": 100.0 + 300 * i, "cy": 100.0, "r": 50.0} for i in range(20)]}
    assert "C20" in D.shapes_text(big)
    scan = {"kind": "shapetable", "image_shape": [4096, 16384],
            "shapes": [{"type": "circle", "cx": 100.0 + 700 * i, "cy": 2000.0, "r": 50.0} for i in range(20)]}
    assert len(D.annotate_shapes_layout(scan)["labels"]) == 20
    with pytest.raises(ValueError, match="at most 40000000 pixels"):
        D.shapes_image(scan)                                    # 絵は今までどおりの上限


def test_numpy_vertices_are_accepted():
    # SHAPE-05: vertices が ndarray の手書きの表を断っていた
    v = np.array([[10.0, 10.0], [100.0, 10.0], [50.0, 90.0]])
    tab = {"kind": "shapetable", "image_shape": [120, 120], "shapes": [{"type": "polygon", "vertices": v}]}
    ref = dict(tab, shapes=[{"type": "polygon", "vertices": v.tolist()}])
    assert np.array_equal(D.shapes_image(tab), D.shapes_image(ref))
    assert D.shapes_text(tab) == D.shapes_text(ref)
    D.shapes_drawing(tab)
    D.annotate_shapes_layout(tab)
