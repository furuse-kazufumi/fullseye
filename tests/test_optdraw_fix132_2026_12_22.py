"""光学の図面の 1.3.2 の直し(1 / 4)(2026-12-22)/ 1.3.2 fixes (1 of 4) of the optical drawings.

1. 投影図(``noncoaxial_drawing``、鏡・傾き・偏心のある処方と ``raytrace3d`` の系)が縁の厚さを確かめる:
   有効径の縁で 0 以下は理由つきの ValueError。

★どの直しにも「1.3.0 / 1.3.1 で動いていた正しい使い方が今も通る」試験を対で置く(直しの枝は断りすぎて
退行しやすい)。/ Every fix is paired with a test that a correct 1.3.0 / 1.3.1 call still works.
"""
import math
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import optdraw as OD  # noqa: E402
import raytrace as RT  # noqa: E402
import raytrace3d as R3  # noqa: E402

INF = float("inf")


def _texts(d):
    return [e["text"] for e in d["entities"] if e["type"] == "text"]


# --------------------------------------------------------------------------- #
# 1. 投影図の縁の厚さ / edge thickness of projected sections
# --------------------------------------------------------------------------- #
THIN = [{"R": 20.0, "t": 1.0, "n": "BK7", "ap": 8.0}, {"R": -20.0, "t": 30.0, "n": 1.0}]


def test_tilted_thin_lens_is_refused_with_reason():
    """1.3.1 は外形が交差したまま描いた処方(縁 −1.07 mm、2 面目を 1° 傾けた)を断る。"""
    pres = [dict(THIN[0]), dict(THIN[1], tilt=(1.0, 0.0))]
    with pytest.raises(ValueError, match=r"records 0-1 .*edge thickness -1\.1\d* mm at the clear aperture"):
        OD.lens_section_drawing(RT.lens_system(pres, stop=0, field=0.0))


def test_centred_raytrace3d_system_is_checked_too():
    """傾き・偏心 0 でも raytrace3d の系は投影図になる —— そこでも断る(同軸の断面図と同じ処方)。"""
    s = RT.lens_system([dict(x) for x in THIN], stop=0, field=0.0)
    with pytest.raises(ValueError, match="edge thickness -1.071 mm is negative"):
        OD.lens_section_drawing(s)                      # 同軸の道(1.3.0 から)
    with pytest.raises(ValueError, match=r"edge thickness -1\.071 mm at the clear aperture .* not positive"):
        OD.noncoaxial_drawing(R3.noncoaxial_system(s))  # 投影図の道(1.3.2 から)


def test_zero_edge_thickness_is_refused_in_projection():
    """縁の厚さちょうど 0(平凸、t = 有効径での sag)は作れない —— 投影図は 0 以下を断る。

    t は図と同じ sag の式(``raytrace._sag``)で取る。閉形式 R − √(R² − h²) では丸めで 4.4e-16 mm が残る。"""
    sag = float(RT._sag(np.array([8.0 ** 2]), 1.0 / 20.0, 0.0, [])[0])
    assert sag == pytest.approx(20.0 - math.sqrt(20.0 ** 2 - 8.0 ** 2), abs=1e-12)
    s = RT.lens_system([{"R": 20.0, "t": sag, "n": "BK7", "ap": 8.0},
                        {"R": INF, "t": 30.0, "n": 1.0}], stop=0, field=0.0)
    with pytest.raises(ValueError, match="not positive"):
        OD.noncoaxial_drawing(R3.noncoaxial_system(s))


def test_decentred_wedge_reports_the_thin_side():
    """2 面目だけを偏心させた素子は縁の厚さが方位で変わる。最小(薄い側)で判定する。"""
    base = [{"R": 30.0, "t": 4.0, "n": "BK7", "ap": 8.0}, {"R": -30.0, "t": 40.0, "n": 1.0}]
    s0 = RT.lens_system([dict(x) for x in base], stop=0, field=0.0)
    e0 = OD.lens_section_drawing(s0)["values"]["edge_thickness"][0]["edge_thickness_mm"]
    s1 = RT.lens_system([dict(base[0]), dict(base[1], decenter=(0.0, 1.0))], stop=0, field=0.0)
    e1 = OD.lens_section_drawing(s1)["values"]["edge_thickness"][0]["edge_thickness_mm"]
    assert 0.0 < e1 < e0 - 0.1                          # 偏心で薄い側ができる(符号つきで比べる)


def test_centred_projection_matches_section_edge_thickness():
    """傾き・偏心の無い系では、投影図の縁の厚さ = 断面図の有効径での縁の厚さ(同じ考え方の確認)。"""
    s = RT.lens_system([{"R": 51.68, "t": 5.0, "n": "BK7", "ap": 12.5},
                        {"R": -51.68, "t": None, "n": 1.0, "ap": 12.5}], stop=0, field=1.0)
    a = OD.lens_section_drawing(s)["values"]["edge_thickness"][0]["edge_thickness_mm"]
    b = OD.noncoaxial_drawing(R3.noncoaxial_system(s))["values"]["edge_thickness"][0]["edge_thickness_mm"]
    assert a > 0.0 and b == pytest.approx(a, abs=1e-12)


@pytest.mark.parametrize("name", ["folded_singlet", "periscope", "epi_beamsplitter", "scheimpflug",
                                  "off_axis_parabola", "tilted_plate", "coaxial_doublet"])
def test_still_works_noncoaxial_examples(name):
    """★1.3.1 の例の系(鏡・半透鏡・シャインプルーフ・軸外し放物面・傾いた平板)は今も描け、書き出せる。
    (1.3.1 の版でも通る形に保つ —— 新しい鍵 ``edge_thickness`` は下の別の試験で見る。)"""
    d = OD.noncoaxial_drawing(R3.noncoaxial_example(name))
    assert d["entities"]
    assert OD.dxf_entities(OD.drawing_dxf(d))["entities"]
    assert OD.svg_entities(OD.drawing_svg(d))["entities"]


@pytest.mark.parametrize("name, n_pairs", [("folded_singlet", 1), ("periscope", 1), ("epi_beamsplitter", 3),
                                           ("scheimpflug", 2), ("off_axis_parabola", 0), ("tilted_plate", 2),
                                           ("coaxial_doublet", 2)])
def test_noncoaxial_examples_record_positive_edges(name, n_pairs):
    """例の系の縁の厚さは全部正で、群の隣り合う面の組ごとに 1 つ記録される。"""
    edges = OD.noncoaxial_drawing(R3.noncoaxial_example(name))["values"]["edge_thickness"]
    assert len(edges) == n_pairs
    assert all(rec["edge_thickness_mm"] > 0.0 for rec in edges)


def test_still_works_tilted_lens_routed_from_section():
    """★1.3.1 の op の例: 2° 傾けた単レンズを lens_section_drawing に渡すと投影図(今も通る)。"""
    system = RT.lens_system([{"R": 50.0, "t": 5.0, "n": "BK7", "ap": 10.0, "tilt": (2.0, 0.0)},
                             {"R": -50.0, "t": None, "n": 1.0, "ap": 10.0}], stop=0, field=1.0)
    d = OD.lens_section_drawing(system)
    assert d["name"] == "noncoaxial_layout"
