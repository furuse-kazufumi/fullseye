"""光学の図面の 1.3.2 の直し 4 件(2026-12-22)/ Four 1.3.2 fixes of the optical drawings.

1. 投影図(``noncoaxial_drawing``、鏡・傾き・偏心のある処方と ``raytrace3d`` の系)が縁の厚さを確かめる:
   有効径の縁で 0 以下は理由つきの ValueError。
2. 接合群の組図が R の公差の範囲を単レンズと同じに確かめる。
3. 平面ベースの非球面の CX / CC は有効径の縁の sag の向き。
4. ``drawing_dxf(drawing_svg(d))`` の取り違えを名指しで断り、推奨パイプラインは型のつながる鎖にする。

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


# --------------------------------------------------------------------------- #
# 2. 接合群の R の公差の範囲 / radius-tolerance range on a cemented group
# --------------------------------------------------------------------------- #
def _doublet():
    return RT.lens_system([{"R": 61.47, "t": 6.0, "n": "BK7", "ap": 12.5},
                           {"R": -44.64, "t": 2.5, "n": "F2", "ap": 12.5},
                           {"R": -129.0, "t": None, "n": 1.0, "ap": 12.5}], stop=0, field=2.0)


def test_cemented_radius_pct_through_zero_is_refused():
    """1.3.1 は R ±150 % を組図に印字した。単レンズと同じく ValueError。"""
    with pytest.raises(ValueError, match="through zero"):
        OD.lens_element_drawing(_doublet(), tolerances={"radius_pct": 150.0})
    with pytest.raises(ValueError, match="through zero"):
        OD.lens_element_drawing(_doublet(), tolerances={"radius_pct": 100.0})


def test_cemented_radius_tolerance_off_aperture_is_refused():
    """R 61.47 を 80 % 縮めると 12.29 mm < 有効半径 12.5 —— 第 1 面が有効径に届かない。"""
    with pytest.raises(ValueError, match=r"radius tolerance 80 % moves the surface \(R 61\.47"):
        OD.lens_element_drawing(_doublet(), tolerances={"radius_pct": 80.0})


def test_single_and_cemented_refuse_alike():
    """単レンズの製作図も同じ文で断る(1.3.1 では球面の場合 'math domain error' だった)。"""
    single = RT.lens_system([{"R": 30.0, "t": 6.0, "n": "BK7", "ap": 10.0},
                             {"R": -30.0, "t": None, "n": 1.0}], stop=0, field=0.0)
    with pytest.raises(ValueError, match="radius tolerance 70 % moves the surface"):
        OD.lens_element_drawing(single, tolerances={"radius_pct": 70.0})


@pytest.mark.parametrize("pct", [0.0, 0.5, 5.0, 60.0])
def test_still_works_cemented_with_reachable_tolerance(pct):
    """★届く範囲の公差(既定 0.5 %、0、5 %、60 %: 61.47 × 0.4 = 24.6 > 12.5)は今も描け、注記に写る。"""
    d = OD.lens_element_drawing(_doublet(), tolerances={"radius_pct": pct})
    assert d["values"]["cemented"] is True and d["values"]["tolerances"]["radius_pct"] == pct
    texts = _texts(d)
    assert texts                                       # 空で通さない / never vacuous
    assert any(t.startswith("4. TOLERANCES") and ("R ±%g %%" % pct) in t for t in texts)


def test_still_works_cemented_default():
    """★1.3.1 の op の例そのまま(公差の既定)。"""
    d = OD.lens_element_drawing(_doublet(), element=0)
    assert d["values"]["surfaces"] == [0, 1, 2]


# --------------------------------------------------------------------------- #
# 3. 平面ベースの非球面の CX / CC / CX / CC of a plane-base asphere
# --------------------------------------------------------------------------- #
def _plane_asph(a4, side):
    if side == 1:
        pres = [{"R": INF, "t": 5.0, "n": "BK7", "ap": 10.0, "asph": [a4]}, {"R": -60.0, "t": None, "n": 1.0}]
    else:
        pres = [{"R": 60.0, "t": 5.0, "n": "BK7", "ap": 10.0}, {"R": INF, "t": None, "n": 1.0, "asph": [a4]}]
    return RT.lens_system(pres, stop=0, field=0.0)


@pytest.mark.parametrize("a4, side, label", [(-1e-4, 1, "CC"), (1e-4, 1, "CX"),
                                             (-1e-4, 2, "CX"), (1e-4, 2, "CC")])
def test_plane_base_asphere_label_follows_sag(a4, side, label):
    """sag z(5) = A4 · 5^4 = ∓0.0625 mm。左の面は z > 0 で凸、右の面は z < 0 で凸。"""
    s = _plane_asph(a4, side)
    z = OD._zs(s["surfaces"][side - 1], 5.0)
    assert z == pytest.approx(a4 * 5.0 ** 4, rel=1e-12)
    d = OD.lens_element_drawing(s)
    assert ("R ∞ %s  ASPH (12/)" % label) in _texts(d)
    ents = OD.dxf_entities(OD.drawing_dxf(d))["entities"]   # DXF では ∞ を INF と書く
    assert ents                                        # 空で通さない / never vacuous
    assert any(("R INF %s  ASPH (12/)" % label) in str(e.get("text", "")) for e in ents)


def test_still_works_curved_base_asphere_and_sphere_labels():
    """★曲面ベースの非球面(R の符号)と球面の表記は 1.3.1 のまま。"""
    s = RT.lens_system([{"R": 40.0, "t": 6.0, "n": "BK7", "ap": 10.0, "k": -0.5},
                        {"R": -60.0, "t": None, "n": 1.0}], stop=0, field=0.0)
    T = _texts(OD.lens_element_drawing(s))
    assert "R 40.000 CX  ASPH (12/)" in T and "R 60.000 CX  ±0.300" in T
    s = RT.lens_system([{"R": -40.0, "t": 6.0, "n": "BK7", "ap": 10.0},
                        {"R": INF, "t": None, "n": 1.0}], stop=0, field=0.0)
    T = _texts(OD.lens_element_drawing(s))
    assert "R 40.000 CC  ±0.200" in T and "R ∞" in T


# --------------------------------------------------------------------------- #
# 4. 推奨パイプラインの型 / the recommended pipeline chains
# --------------------------------------------------------------------------- #
def test_writer_of_writer_output_is_refused_by_name():
    d = OD.lens_section_drawing(_doublet())
    for w in (OD.drawing_dxf, OD.drawing_svg, OD.drawing_raster):
        with pytest.raises(ValueError, match="takes the drawing dict itself"):
            w(OD.drawing_svg(d))


def test_still_works_documented_pipeline_and_branch():
    """★文書の鎖 lens_section_drawing → drawing_svg → svg_entities と、DXF の枝 drawing_dxf(d) → dxf_entities。"""
    d = OD.lens_section_drawing(_doublet())
    sv = OD.svg_entities(OD.drawing_svg(d))
    dx = OD.dxf_entities(OD.drawing_dxf(d))
    assert sv["entities"] and dx["entities"]


def test_capability_pipeline_is_a_strict_type_chain():
    """能力の頁の pipeline は、各段の入力の型 = 前段の出力の型(集合でなく鎖)。"""
    sys.path.insert(0, str(ROOT / "tools"))
    import gen_capabilities_index as G
    cap = next(c for c in G.load_all() if c["id"] == "optics-drawings")
    assert G.pipeline_errors(cap) == []
    idx = G.op_index()
    chain = cap["pipeline"]
    assert len(chain) >= 3
    for prev, nxt in zip(chain[:-1], chain[1:]):
        assert G.canonical(idx[prev]["out_sort"]) in {G.canonical(s) for s in G.op_ins(idx[nxt])}, (prev, nxt)


# --------------------------------------------------------------------------- #
# 5. 同軸の断面図もちょうど 0 を断る / the centred section refuses an exact zero edge too
# --------------------------------------------------------------------------- #
def _zero_edge_planoconvex():
    sag = float(RT._sag(np.array([8.0 ** 2]), 1.0 / 20.0, 0.0, [])[0])
    return RT.lens_system([{"R": 20.0, "t": sag, "n": "BK7", "ap": 8.0},
                           {"R": INF, "t": 30.0, "n": 1.0}], stop=0, field=0.0)


def test_centred_section_refuses_an_exact_zero_edge():
    """1.3.1 は縁ちょうど 0 の平凸を同軸の断面図で描いた —— 投影図・製作図と揃えて断る。"""
    with pytest.raises(ValueError, match=r"surfaces 0-1: the edge thickness 0 mm is zero"):
        OD.lens_section_drawing(_zero_edge_planoconvex())


@pytest.mark.parametrize("extra", [1e-9, 1e-3, 0.5])
def test_still_works_centred_section_with_a_thin_positive_edge(extra):
    """★縁が正なら、どれほど薄くても描ける(断りすぎない)。縁の値はそのまま記録に出る。"""
    sag = float(RT._sag(np.array([8.0 ** 2]), 1.0 / 20.0, 0.0, [])[0])
    s = RT.lens_system([{"R": 20.0, "t": sag + extra, "n": "BK7", "ap": 8.0},
                        {"R": INF, "t": 30.0, "n": 1.0}], stop=0, field=0.0)
    edges = OD.lens_section_drawing(s)["values"]["edge_thickness"]
    assert len(edges) == 1
    assert edges[0]["edge_thickness_mm"] == pytest.approx(extra, rel=1e-6, abs=1e-12)
