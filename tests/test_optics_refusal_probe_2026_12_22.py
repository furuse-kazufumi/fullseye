"""作れない光学処方を黙って通す op の再現(2026-12-22)/ Optics ops that silently accept unbuildable prescriptions.

``tools/probe_optics_refusal.py`` の総当たりで「黙って変な値・図を返す」「ValueError 以外で落ちる」と分かった物を、
最小の再現として置く。望ましい振る舞い(理由つきの ``ValueError``)を ``pytest.raises(match=...)`` で書き、
``pytest.mark.xfail(strict=True)`` を付ける。直すと XPASS で赤くなるので、その時に xfail を外す。

Minimal reproductions of what the probe found: each test states the desired behaviour (a ``ValueError`` that
names the reason) and is marked ``xfail(strict=True)``; a fix turns it into XPASS (red), which is the cue to
remove the marker. Design: ``docs/design/optics_prescription_guard.md``.

後半の対照(xfail なし)は、正しい処方が今日通ることを確かめる。ガードを入れた後に断りすぎていないかの門で、
1.3.0 で通った使い方(例の系・既定の系・空気 0 で接する平面)を含む /
The controls at the end (no xfail) pin that valid prescriptions pass today, including usages that worked in 1.3.0;
they are the over-refusal gate for the future guard.

★処方の dict を「手で書き換える」試験(raw)は、LLM が JSON の table を直接書いたときと同じ入力。
``lens_system`` の検査を通らずに下流の op へ届く / "raw" tests edit the built table as a dict, the way an LLM
writing JSON would; ``lens_system``'s checks are bypassed.
"""
from __future__ import annotations

import copy
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import raytrace as RT  # noqa: E402

BK7 = (1.5168, 64.17)
INF = float("inf")


def _biconvex(**first):
    """両凸 R ±50、中心厚 5、半径 10 —— 縁の厚さ 2.98 mm の正しい単レンズ / a valid biconvex singlet."""
    s = [{"R": 50.0, "t": 5.0, "n": BK7, "ap": 10.0}, {"R": -50.0, "t": None, "n": 1.0, "ap": 10.0}]
    s[0].update(first)
    return s


def _edge_negative():
    """R ±20、中心厚 2、半径 10: 縁の sag は各 2.68 mm なので縁の厚さ = 2 − 5.36 < 0。"""
    return [{"R": 20.0, "t": 2.0, "n": BK7, "ap": 10.0}, {"R": -20.0, "t": None, "n": 1.0, "ap": 10.0}]


def _airgap_overlap():
    """メニスカス 2 枚、軸上の空気 0.5 mm。向かい合う面 R +15 / −15(半径 9)は縁で 3.0 mm ずつ相手へ出るので、
    縁の空気は 0.5 − 6.0 = −5.5 mm(重なる)。各レンズ単独の縁の厚さは +6.86 mm(単レンズの検査では見えない)。"""
    return [{"R": 20.0, "t": 6.0, "n": BK7, "ap": 9.0},
            {"R": 15.0, "t": 0.5, "n": 1.0, "ap": 9.0},
            {"R": -15.0, "t": 6.0, "n": BK7, "ap": 9.0},
            {"R": -20.0, "t": None, "n": 1.0, "ap": 9.0}]


def _raw(**edit):
    """正しい table を作り、面 0 を手で書き換えた dict / a valid table with surface 0 edited by hand."""
    sysd = RT.lens_system(_biconvex(), stop=0)
    sysd = copy.deepcopy(sysd)
    sysd["surfaces"][0].update(edit)
    return sysd


def _sag(R, y):
    return R - math.copysign(math.sqrt(R * R - y * y), R)


def test_the_reproductions_are_what_they_claim():
    """再現の処方の幾何を数で確かめる(xfail の前提が嘘でない)/ the reproductions' geometry, measured."""
    # 縁の厚さが負 / negative edge thickness
    edge = 2.0 - _sag(20.0, 10.0) + _sag(-20.0, 10.0)
    assert edge == pytest.approx(2.0 - 2 * (20.0 - math.sqrt(300.0)), abs=1e-12)
    assert edge < -3.0
    # 隣のレンズと重なる: 面 1(R +15)の縁は +3.0 前へ、面 2(R −15)の縁は −3.0 後ろへ出る
    gap_at_edge = 0.5 + _sag(-15.0, 9.0) - _sag(15.0, 9.0)
    assert _sag(15.0, 9.0) == pytest.approx(3.0, abs=1e-12)
    assert gap_at_edge == pytest.approx(-5.5, abs=1e-12)
    for front, back in ((20.0, 15.0), (-15.0, -20.0)):      # 各レンズ単独の縁の厚さは正 / each lens alone is fine
        assert 6.0 + _sag(back, 9.0) - _sag(front, 9.0) == pytest.approx(6.0 + 3.0 - (20.0 - math.sqrt(319.0)),
                                                                          abs=1e-12)
    # 凸どうしが向かい合う対照は縁で空気が広がる(重なりの検査はこれを断ってはいけない)
    assert 0.5 + _sag(20.0, 9.0) - _sag(-20.0, 9.0) == pytest.approx(0.5 + 2 * (20.0 - math.sqrt(319.0)), abs=1e-12)
    # 正しい対照の縁の厚さは正 / the control has a positive edge
    assert 5.0 - 2 * _sag(50.0, 10.0) == pytest.approx(2.9796, abs=1e-4)


# --------------------------------------------------------------------------- #
# lens_system(入口)が受けてしまう作れない処方 / the builder accepts unbuildable prescriptions
# --------------------------------------------------------------------------- #
@pytest.mark.xfail(strict=True, reason="lens_system does not check the edge thickness; only the drawings do "
                                       "(lens_section_drawing / lens_element_drawing refuse it, the tracers do not)")
def test_lens_system_refuses_a_negative_edge_thickness():
    with pytest.raises(ValueError, match=r"surface[s]? 0.*edge thickness"):
        RT.lens_system(_edge_negative(), stop=0)


@pytest.mark.xfail(strict=True, reason="lens_system accepts t=0 between two convex surfaces (they cross off axis)")
def test_lens_system_refuses_a_zero_centre_thickness_biconvex():
    with pytest.raises(ValueError, match=r"edge thickness|cross"):
        RT.lens_system(_biconvex(t=0.0), stop=0)


@pytest.mark.xfail(strict=True, reason="no op checks that neighbouring elements do not interpenetrate in an air gap")
def test_lens_system_refuses_lenses_that_overlap_in_the_air_gap():
    with pytest.raises(ValueError, match=r"surfaces 1-2.*(gap|overlap|cross)"):
        RT.lens_system(_airgap_overlap(), stop=0)


@pytest.mark.xfail(strict=True, reason="a field of 95 deg for an object at infinity is accepted (only raytrace3d "
                                       "limits the field to +-89 deg)")
def test_lens_system_refuses_a_field_beyond_90_degrees():
    with pytest.raises(ValueError, match=r"field"):
        RT.lens_system(_biconvex(), stop=0, field=95.0)


@pytest.mark.xfail(strict=True, reason="a 45 deg fold written as a coaxial mirror tilt is accepted; spot_stats then "
                                       "returns rms ~1117 mm with a NaN chief ray instead of pointing to raytrace3d")
def test_a_45_degree_fold_in_a_coaxial_prescription_is_sent_to_raytrace3d():
    with pytest.raises(ValueError, match=r"raytrace3d|noncoaxial|fold"):
        s = RT.lens_system([{"R": -200.0, "t": 100.0, "n": 1.0, "ap": 20.0, "mirror": True,
                             "tilt": (45.0, 0.0)}], stop=0)
        RT.spot_stats(s)


# --------------------------------------------------------------------------- #
# 図が黙って描く / drawings that draw an unbuildable prescription
# --------------------------------------------------------------------------- #
@pytest.mark.xfail(strict=True, reason="lens_section_drawing draws two lenses that interpenetrate in a 0.5 mm air gap")
def test_lens_section_drawing_refuses_overlapping_lenses():
    import optdraw as OD
    with pytest.raises(ValueError, match=r"gap|overlap|cross|interpenetr"):
        OD.lens_section_drawing(RT.lens_system(_airgap_overlap(), stop=0))


@pytest.mark.xfail(strict=True, reason="lens_element_drawing draws element 0 of a group whose neighbour cuts into it")
def test_lens_element_drawing_refuses_overlapping_lenses():
    import optdraw as OD
    with pytest.raises(ValueError, match=r"gap|overlap|cross|interpenetr"):
        OD.lens_element_drawing(RT.lens_system(_airgap_overlap(), stop=0), trials=10, seed=0)


@pytest.mark.xfail(strict=True, reason="noncoaxial_drawing draws a negative-edge element that lens_section_drawing "
                                       "refuses (the two drawings disagree on the same prescription); to be fixed by "
                                       "the 1.3.2 drawing fix that refuses a negative edge thickness in the "
                                       "projection drawing")
def test_noncoaxial_drawing_refuses_a_negative_edge_thickness_like_the_section_drawing():
    import optdraw as OD
    s = RT.lens_system(_edge_negative(), stop=0)
    with pytest.raises(ValueError, match=r"edge thickness"):
        OD.lens_section_drawing(s)                      # 今日も断る / refuses today
    with pytest.raises(ValueError, match=r"edge thickness"):
        OD.noncoaxial_drawing(s)                        # 今日は描く / draws today


@pytest.mark.xfail(strict=True, reason="a diverging lens with t=None puts the image plane 11 mm in front of the lens; "
                                       "the section drawing draws it with a negative total track (-7.1 mm)")
def test_lens_section_drawing_refuses_an_image_plane_in_front_of_the_lens():
    import optdraw as OD
    s = RT.lens_system([{"R": INF, "t": 4.0, "n": 1.9, "ap": 9.0},
                        {"R": 10.0, "t": None, "n": 1.0, "ap": 9.5}], stop=0)
    with pytest.raises(ValueError, match=r"image (plane|surface)|virtual|total track"):
        OD.lens_section_drawing(s)


@pytest.mark.xfail(strict=True, reason="image_mm=-3 puts the image plane inside the 5 mm glass; spot, OPD and the "
                                       "section drawing all answer as if nothing were wrong")
def test_an_image_plane_inside_the_glass_is_refused():
    import optdraw as OD
    with pytest.raises(ValueError, match=r"image (plane|surface)|image_mm"):
        OD.lens_section_drawing(RT.lens_system(_biconvex(), stop=0, image_mm=-3.0))


# --------------------------------------------------------------------------- #
# 手で書いた table(lens_system を通らない)/ hand-edited tables bypass lens_system
# --------------------------------------------------------------------------- #
@pytest.mark.xfail(strict=True, reason="paraxial_trace re-validates nothing: t=-5 in the table gives efl 47.56 mm")
def test_paraxial_trace_refuses_a_hand_edited_negative_thickness():
    with pytest.raises(ValueError, match=r"surface 0 t"):
        RT.paraxial_trace(_raw(t=-5.0))


@pytest.mark.xfail(strict=True, reason="paraxial_trace returns efl=nan for R=nan in the table")
def test_paraxial_trace_refuses_a_hand_edited_nan_radius():
    with pytest.raises(ValueError, match=r"surface 0 R"):
        RT.paraxial_trace(_raw(R=float("nan")))


@pytest.mark.xfail(strict=True, reason="R=0 in the table: ZeroDivisionError at raytrace._c_par (Traceback, not a "
                                       "reason)")
def test_a_hand_edited_zero_radius_is_refused_not_a_zero_division():
    with pytest.raises(ValueError, match=r"surface 0 R"):
        RT.paraxial_trace(_raw(R=0.0))


@pytest.mark.xfail(strict=True, reason="stop=-1 in the table is read as Python's last element (surface 1): paraxial "
                                       "and the section drawing answer silently")
def test_a_hand_edited_negative_stop_index_is_refused():
    import optdraw as OD
    sysd = RT.lens_system(_biconvex(), stop=0)
    sysd["stop"] = -1
    with pytest.raises(ValueError, match=r"stop"):
        OD.lens_section_drawing(sysd)


@pytest.mark.xfail(strict=True, reason="stop=5 in a 2-surface table: IndexError in paraxial_trace (Traceback)")
def test_a_hand_edited_stop_out_of_range_is_refused_not_an_index_error():
    sysd = RT.lens_system(_biconvex(), stop=0)
    sysd["stop"] = 5
    with pytest.raises(ValueError, match=r"stop"):
        RT.paraxial_trace(sysd)


@pytest.mark.xfail(strict=True, reason="an empty surface list in the table: IndexError in paraxial_trace (Traceback)")
def test_a_hand_edited_empty_surface_list_is_refused_not_an_index_error():
    sysd = RT.lens_system(_biconvex(), stop=0)
    sysd["surfaces"] = []
    with pytest.raises(ValueError, match=r"surface"):
        RT.paraxial_trace(sysd)


@pytest.mark.xfail(strict=True, reason="a hand-edited conic with no sag at its rim (R 20, k 0.5, ap 17: "
                                       "(1+k)(ap/R)^2 = 1.08) is refused with 'origins/directions must be finite', "
                                       "which names neither the surface nor the conic")
def test_lens_section_drawing_names_the_conic_beyond_its_extent():
    import optdraw as OD
    sysd = RT.lens_system([{"R": 20.0, "t": 8.0, "n": BK7, "ap": 10.0},
                           {"R": INF, "t": None, "n": 1.0, "ap": 10.0}], stop=0)
    sysd["surfaces"][0]["ap"] = 17.0
    sysd["surfaces"][0]["k"] = 0.5                       # (1+k)(ap/R)^2 = 1.08 > 1: no sag at the rim
    sysd["surfaces"][1]["ap"] = 17.0
    with pytest.raises(ValueError, match=r"conic|extent"):
        OD.lens_section_drawing(sysd)


# --------------------------------------------------------------------------- #
# 例外の文が理由になっていない / a refusal whose message is not the reason
# --------------------------------------------------------------------------- #
@pytest.mark.xfail(strict=True, reason="with size=None (auto) psf_from_opd answers 'use ... size=None (auto)': the "
                                       "advice repeats what was passed (auto is capped at MAX_PUPIL_SAMPLES)")
def test_psf_auto_size_refusal_does_not_recommend_what_was_passed():
    import lensimage as LI
    with pytest.raises(ValueError) as exc:
        LI.psf_from_opd(RT.lens_system(_biconvex(), stop=0), size=None, oversample=2)
    assert "size=None" not in str(exc.value)


@pytest.mark.xfail(strict=True, reason="1.3.0 named the field ('surface 0 R: a radius must be non-zero', 'surface 0 ap "
                                       "must be finite'); since the radius-tolerance check of 1.3.1 runs first, the "
                                       "element drawing answers 'the radius tolerance 0.5 % moves the conic (R nan ...)' "
                                       "for a NaN in the hand-edited table (the 1.3.2 R-tolerance fix for cemented "
                                       "groups touches the same check)")
@pytest.mark.parametrize("field, pattern", [("R", r"surface 0 R"), ("ap", r"surface 0 ap")])
def test_lens_element_drawing_names_a_nan_field_as_in_1_3_0(field, pattern):
    import optdraw as OD
    with pytest.raises(ValueError, match=pattern):
        OD.lens_element_drawing(_raw(**{field: float("nan")}), trials=10, seed=0)


# --------------------------------------------------------------------------- #
# 撮像の設置(vision_setup_drawing)/ vision layout
# --------------------------------------------------------------------------- #
@pytest.mark.xfail(strict=True, reason="lens_spec accepts F/0.3 (NA 1.67 in air) and vision_setup_drawing draws it")
def test_lens_spec_refuses_an_f_number_below_one_half_in_air():
    import optscene as OS
    with pytest.raises(ValueError, match=r"f_number|NA"):
        OS.lens_spec(focal_mm=25.0, f_number=0.3, working_distance_mm=200.0)


# --------------------------------------------------------------------------- #
# MCP: 同じ処方が fullseye_pipeline で "ok" の値になる / the same prescription is an "ok" value over MCP
# --------------------------------------------------------------------------- #
@pytest.mark.xfail(strict=True, reason="over MCP, lens_system(overlapping lenses) -> paraxial_trace completes with "
                                       "status ok (efl -109.2 mm); a guard would make it isError with the reason")
def test_mcp_pipeline_refuses_overlapping_lenses_fail_closed():
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import call_tool
    surf = [[20.0, 6.0, 1.5168, 0.0, 9.0], [15.0, 0.5, 1.0, 0.0, 9.0],
            [-15.0, 6.0, 1.5168, 0.0, 9.0], [-20.0, 20.0, 1.0, 0.0, 9.0]]
    r = call_tool("fullseye_pipeline", {"stages": [{"op": "lens_system", "params": {"surfaces": surf, "stop": 0}},
                                                   {"op": "paraxial_trace"}]}, Catalog.load(), HandleStore())
    assert r.get("isError") is True
    failed = [s for s in r["structuredContent"]["stages"] if s.get("status") == "failed"]
    assert failed and "overlap" in failed[0]["error"]["message"]


def test_mcp_pipeline_refuses_a_negative_thickness_today():
    """対照: lens_system が断る家族は MCP でも isError と理由で返る(今日の fail-closed の形)。"""
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    from fullseye.mcp.server import call_tool
    surf = [[50.0, -5.0, 1.5168, 0.0, 10.0], [-50.0, 45.0, 1.0, 0.0, 10.0]]
    r = call_tool("fullseye_pipeline", {"stages": [{"op": "lens_system", "params": {"surfaces": surf, "stop": 0}},
                                                   {"op": "paraxial_trace"}]}, Catalog.load(), HandleStore())
    assert r.get("isError") is True
    stages = r["structuredContent"]["stages"]
    assert [s["status"] for s in stages] == ["failed", "skipped"]
    assert stages[0]["error"] == {"type": "ValueError", "message": "surface 0 t must be >= 0, got -5.0"}


# --------------------------------------------------------------------------- #
# 対照: 正しい処方は今日通る(ガードの断りすぎの門)/ controls: valid prescriptions pass today
# --------------------------------------------------------------------------- #
_CONTROLS = {
    "default": lambda: RT.lens_system(),
    "biconvex": lambda: RT.lens_system(_biconvex(), stop=0),
    "doublet": lambda: RT.example_system("doublet"),
    "asphere": lambda: RT.example_system("asphere"),
    "catalog_doublet": lambda: RT.example_system("catalog_doublet"),
    "convex_faces_0p5mm_air": lambda: RT.lens_system(
        [{"R": 20.0, "t": 6.0, "n": BK7, "ap": 9.0}, {"R": -20.0, "t": 0.5, "n": 1.0, "ap": 9.0},
         {"R": 20.0, "t": 6.0, "n": BK7, "ap": 9.0}, {"R": -20.0, "t": None, "n": 1.0, "ap": 9.0}], stop=0),
    "two_lens_3mm_air": lambda: RT.lens_system(
        [{"R": 20.0, "t": 6.0, "n": BK7, "ap": 9.0}, {"R": -20.0, "t": 3.0, "n": 1.0, "ap": 9.0},
         {"R": 20.0, "t": 6.0, "n": BK7, "ap": 9.0}, {"R": -20.0, "t": None, "n": 1.0, "ap": 9.0}], stop=0),
    "flats_touching": lambda: RT.lens_system(
        [{"R": 50.0, "t": 5.0, "n": BK7, "ap": 10.0}, {"R": INF, "t": 0.0, "n": 1.0, "ap": 10.0},
         {"R": INF, "t": 5.0, "n": BK7, "ap": 10.0}, {"R": -50.0, "t": None, "n": 1.0, "ap": 10.0}], stop=0),
}


@pytest.mark.parametrize("name", sorted(_CONTROLS))
def test_valid_prescriptions_pass_the_tracers_and_the_section_drawing(name):
    import optdraw as OD
    s = _CONTROLS[name]()
    para = RT.paraxial_trace(s)
    assert math.isfinite(para["efl"]) and para["efl"] > 0.0
    st = RT.spot_stats(s, rings=4)
    assert st["n_rays"] > 0 and math.isfinite(st["rms_radius"])
    d = OD.lens_section_drawing(s)
    assert len(d["entities"]) > 10
    assert d["values"]["efl"] == pytest.approx(para["efl"], rel=1e-9)


def test_the_paraboloid_mirror_passes_the_coaxial_ops():
    s = RT.example_system("paraboloid")
    para = RT.paraxial_trace(s)
    assert para["efl"] == pytest.approx(100.0, rel=1e-9)
    assert RT.spot_stats(s, rings=4)["rms_radius"] < 1e-9      # stigmatic on axis


def test_the_probe_finds_no_over_refusal_in_the_tracers_and_drawings():
    """探針の対照の行: 光線追跡と図で OVER_REFUSED が 0(PSF/MTF の標本数の上限は別。設計文書 §2.3)。"""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import probe_optics_refusal as P
    fams = [f for f in P.FAMILIES if f.expect == "accept"]
    assert len(fams) == 8
    ops = [(n, f) for n, f in P._ops() if n not in ("psf_from_opd", "through_focus_mtf")]
    rows = P.run(fams, ops)
    assert len(rows) == 8 * (1 + len(ops)) - 1          # paraboloid: lens_element_drawing is n/a
    bad = [(r["family"], r["op"], r["detail"]) for r in rows if r["class"] != "OK"]
    assert not bad, bad
