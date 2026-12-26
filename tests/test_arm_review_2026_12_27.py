# -*- coding: utf-8 -*-
"""腕の運動学の独立点検(2026-12-27、15 件)の回帰試験。番号は点検の表と同じ。直す前の値は各試験の説明に書く。"""
from __future__ import annotations

import math
import unicodedata

import numpy as np
import pytest

import armkin as AK
import armpath as AP
import strokefont as SF

D = np.radians
Q = D([200, -70, 90, -110, -90, 10])


def _pen(**kw):
    return AK.arm_with_tool(AK.arm_preset(**kw), 0.15)


def _planar(n):
    return AK.arm_from_dh([(0, 0, 1, 0)] * n, convention="standard", length_unit="m", angle_unit="rad")


def _line(arm, q, length=0.02, n=21):
    T = AK.arm_fk(arm, q)["tip"]
    return T[:3, 3] + np.linspace(0, length, n)[:, None] * T[:3, 0], T[:3, 2]


# 1
def test_01_a_path_starts_at_the_angles_it_was_given():
    """前: 関節 1 が 200 度でなく -160 度から始まり(実機なら 1 周回る)、関節 6 も格子の 5 度へずれた。"""
    arm = _pen()
    for turn in ([0, 0, 0, 0, 0, 0], [-360, 0, 0, 0, 0, 0], [0, 0, 0, 0, 0, 340]):
        q = Q + D(turn)
        r = AP.arm_path(arm, *_line(arm, q), start_rad=q)
        assert r["ok"] and r["q_rad"][0] == pytest.approx(q, abs=1e-7)
        assert r["start_move_rad"] == pytest.approx(np.zeros(6), abs=1e-7)
        assert AK.arm_fk(arm, r["q_rad"])["within_limits"].all()
        assert AP.arm_path_error(arm, r["q_rad"], r["points_m"])["at_points_max_mm"] < 1e-6


def test_01_a_start_that_cannot_be_kept_says_how_far_it_turns():
    """200 度から左へ 1 周ぶん描くと 560 度になり範囲を出る: 1 周戻って始め、その量を返す。"""
    arm = _pen()
    a = np.linspace(0, 2 * math.pi * 0.9, 200)
    T = AK.arm_fk(arm, Q)["tip"]
    c, s = np.cos(a), np.sin(a)
    P = np.column_stack([c * T[0, 3] - s * T[1, 3], s * T[0, 3] + c * T[1, 3], np.full(200, T[2, 3])])
    r = AP.arm_path(arm, P, T[:3, 2], start_rad=Q, rolls=8)
    assert r["ok"] and AK.arm_fk(arm, r["q_rad"])["within_limits"].all()
    assert r["start_move_rad"] == pytest.approx(r["q_rad"][0] - Q, abs=1e-12)
    assert np.abs(r["start_move_rad"]).max() > 1.0
    assert "start_move_rad" in AP.arm_path(arm, *_line(arm, Q)) and AP.arm_path(arm, *_line(arm, Q))["start_move_rad"] is None


# 2
def test_02_the_pen_stays_at_the_near_position():
    """前: 最大 180 度離れた別の枝を返した。"""
    arm = _pen()
    for q in (Q, D([-300, -70, 90, 250, -90, 10])):
        T = AK.arm_fk(arm, q)["tip"]
        r = AK.arm_ik_pen(arm, T[:3, 3], T[:3, 2], near_rad=q)
        assert r["q_rad"] == pytest.approx(q, abs=1e-7)
        c = r["candidates_rad"][~np.isnan(r["candidates_rad"][:, 0])]
        assert AK.arm_fk(arm, c)["within_limits"].all()


# 3
def test_03_a_loop_that_closes_is_seen():
    """前: 90 度ちょうどで +0.9 m(89.9 度では -0.095 m)。"""
    gaps = [AP.arm_clearance(_planar(4), D([0, a, a, a]), radius_m=0.05)["self"] for a in (89.9, 90, 90.1)]
    assert [g["gap_m"] for g in gaps] == pytest.approx([-0.1] * 3, abs=0.01)
    assert gaps[1]["parts"] == ("joint 1 - 2", "joint 4 - 5")
    both = AP.arm_clearance(_planar(4), D([[0, 10, 10, 10], [0, 90, 90, 90]]), radius_m=0.05)["self"]
    assert both["index"] == 1 and both["gap_m"] == pytest.approx(-0.1, abs=1e-9)


def test_03_neighbours_that_fold_onto_each_other_are_seen_and_the_seam_is_not():
    arm = _planar(3)
    assert AP.arm_clearance(arm, D([0, 0, 0]), radius_m=0.05)["self"]["gap_m"] > 0
    assert AP.arm_clearance(arm, D([0, 90, 0]), radius_m=0.05)["self"]["gap_m"] > 0
    r = AP.arm_clearance(arm, D([0, 178, 0]), radius_m=0.05)["self"]
    assert r["gap_m"] < -0.09 and r["parts"] == ("joint 1 - 2", "joint 2 - 3")


# 4
def test_04_the_last_point_counts_for_pressing_in():
    """前: between=1 で 5.0、8 で 8.9。"""
    arm = AK.arm_from_dh([(0, 0, 0, -math.pi / 2), (0, 0, 1, 0)], convention="standard", length_unit="m", angle_unit="rad")
    for b in (1, 8):
        e = AP.arm_path_error(arm, [[0, 0], [0, .01]], [[1, 0, 0]] * 2, paper_pose=np.eye(4), between=b)
        assert e["below_mm"] == pytest.approx(1000 * math.sin(0.01), abs=1e-9) and e["above_mm"] == 0


# 5, 6, 7
def _font(tmp_path, glyphs):
    """試験用の書体を作る(利用者の書体に頼らない): 四角だけの字形。上の余白を越える字も作れる。"""
    pytest.importorskip("skimage")
    pytest.importorskip("PIL")
    fb = pytest.importorskip("fontTools.fontBuilder")
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    names = {ord(ch): "g%d" % i for i, ch in enumerate(glyphs)}
    drawn = {".notdef": [(100, 0, 900, 900)], **{names[ord(ch)]: boxes for ch, boxes in glyphs.items()}}
    out = {}
    for name, boxes in drawn.items():
        pen = TTGlyphPen(None)
        for x0, y0, x1, y1 in boxes:
            pen.moveTo((x0, y0))
            for p in ((x0, y1), (x1, y1), (x1, y0)):
                pen.lineTo(p)
            pen.closePath()
        out[name] = pen.glyph()
    b = fb.FontBuilder(1000, isTTF=True)
    b.setupGlyphOrder(list(drawn))
    b.setupCharacterMap(names)
    b.setupGlyf(out)
    b.setupHorizontalMetrics({n: (1000, min(x[0] for x in boxes)) for n, boxes in drawn.items()})
    b.setupHorizontalHeader(ascent=800, descent=-200)
    b.setupNameTable({"familyName": "Boxes", "styleName": "Regular"})
    b.setupOS2()
    b.setupPost()
    b.save(tmp_path / "boxes.ttf")
    return tmp_path / "boxes.ttf"


def test_05_small_dots_are_kept(tmp_path):
    """前: 細くして 1 画素になった点が消えた。"""
    f = _font(tmp_path, {"\u00ef": [(450, 0, 550, 500), (250, 650, 350, 750), (650, 650, 750, 750)]})
    s = SF.text_strokes("\u00ef", 1.0, font_path=f)["strokes"]
    assert len(s) == 3 and all(len(p) >= 2 and np.ptp(p, axis=0).max() > 0 for p in s)
    dots = sorted((float(p[:, 0].mean()), float(p[:, 1].mean())) for p in s if p[:, 1].min() > 0.7)
    assert dots == [pytest.approx((0.36, 0.84), abs=0.02), pytest.approx((0.84, 0.84), abs=0.02)]


def test_06_a_glyph_above_its_line_is_not_cut(tmp_path):
    """前: 余白 16 画素を越えた所で切れた。左と下へのはみ出しも同じ。"""
    f = _font(tmp_path, {"\u00c5": [(-200, -500, -120, 1300)]})
    s = SF.text_strokes("\u00c5", 1.0, font_path=f)["strokes"]
    P = np.concatenate(s)
    assert P[:, 1].max() == pytest.approx(1.2 * 1.26, abs=0.03) and P[:, 1].min() == pytest.approx(-1.2 * 0.46, abs=0.03)
    assert P[:, 0].mean() == pytest.approx(-1.2 * 0.16, abs=0.02)


def test_07_a_mark_written_apart_is_joined_or_refused(tmp_path):
    """前: 「か + 濁点」が 2 字ぶんの幅になった。"""
    f = _font(tmp_path, {"\u304c": [(100, 0, 200, 800), (400, 0, 500, 800)], "\u304b": [(100, 0, 200, 800)],
                         "\u309a": [(0, 0, 100, 100)]})
    apart, joined = (SF.text_strokes(t, 1.0, font_path=f) for t in ("\u304b\u3099", "\u304c"))
    assert apart["width_m"] == joined["width_m"] and len(apart["strokes"]) == len(joined["strokes"]) == 2
    assert apart["text"] == unicodedata.normalize("NFC", "\u304b\u3099") and len(apart["source"]) == 1
    with pytest.raises(ValueError, match="U\\+309A"):
        SF.text_strokes("\u304b\u309a", 1.0, font_path=f)          # nothing joins these two
    with pytest.raises(ValueError, match="U\\+0301"):
        SF.text_strokes("q\u0301", 1.0)


# 8
def test_08_the_search_goes_on_after_a_singular_answer():
    """前: 閉形式では答えが 4 つあるのに singular で終わった。"""
    arm = AK.arm_preset()
    rng = np.random.default_rng(8)
    seen = 0
    for q in [D([20, -70, 90, -50, 0, 10])] + [np.r_[rng.uniform(-2, 2, 4), 0.0, rng.uniform(-2, 2)] for _ in range(12)]:
        T = AK.arm_fk(arm, q)["tip"]
        if AK.arm_ik(arm, T)["count"] == 0:
            continue
        seen += 1
        r = AK.arm_ik_numeric(arm, T)
        assert r["why"] == "ok" and AK.arm_fk(arm, r["q_rad"])["tip"] == pytest.approx(T, abs=1e-5)
    assert seen >= 5
    X = np.eye(4)
    X[0, 3] = 2.0
    assert AK.arm_ik_numeric(_planar(2), X, task="position")["why"] == "singular"      # stretched: there is no other


# 9
def test_09_an_unlimited_joint_may_go_past_half_a_turn():
    """前: ±360 度で解ける道筋が、無制限にすると jump で断られた。"""
    rows = [(0, .1625, 0, 90), (0, 0, -.425, 0), (0, 0, -.3922, 0), (0, .1333, 0, 90), (0, .0997, 0, -90), (0, .0996, 0, 0)]
    a = np.array([-0.3656878074083106, 0.07428554221597708, 0.7672262187411157])
    b = np.array([-0.19060890905992026, -0.23512763371098086, 0.583893554123194])
    p, u = a + np.linspace(0, 1, 50)[:, None] * (b - a), [-0.24809796722293148, -0.7646711084269128, -0.5947482615334035]
    found = []
    for lim in ((-360, 360), (-np.inf, np.inf)):
        arm = AK.arm_with_tool(AK.arm_from_dh(rows, convention="standard", length_unit="m", angle_unit="deg",
                                              limits=[lim] + _LIMITS_09), .15)
        r = AP.arm_path(arm, p, u, rolls=2)
        found.append(r["ok"])
        if r["ok"]:
            assert np.abs(np.diff(r["q_rad"], axis=0)).max() <= 0.5
    assert found == [True, True]


_LIMITS_09 = [(-185, 185)] * 5


# 10
def test_10_the_mounted_part_is_named_and_not_left_out_silently():
    """前: 線で見る時は床に立つ腕がいつも貫通、body の時は基部を黙って外した。"""
    arm = AK.arm_preset()
    q = D([0, -90, 0, -90, 0, 0])
    for kw, name in (({"radius_m": 0.05}, "joint 1 - 2"), ({}, "base")):
        r = AP.arm_clearance(arm, q, floor_z_m=0.0, **kw)
        assert r["floor"]["gap_m"] < 0 and r["floor"]["parts"] == name and r["mounted"] == ()
        r = AP.arm_clearance(arm, q, floor_z_m=0.0, mounted=(name,), **kw)
        assert r["floor"]["gap_m"] > 0 and r["mounted"] == (name,)
    with pytest.raises(ValueError, match="bass"):
        AP.arm_clearance(arm, q, floor_z_m=0.0, mounted=("bass",))


# 11
def test_11_the_gap_to_itself_is_of_parts_that_move_against_each_other():
    """前: 乱数 400 姿勢の 75 % が 9.7 mm(姿勢で変わらない wrist 1 と wrist 3)。"""
    arm = _pen()
    q = np.random.default_rng(0).uniform(-3, 3, (400, 6))
    q[:, 2] = np.clip(q[:, 2], *arm["limits"][2])
    r = [AP.arm_clearance(arm, x) for x in q]
    g = np.array([x["self"]["gap_m"] for x in r])
    assert np.mean(np.abs(g - np.median(g)) < 1e-9) < 0.05
    assert ("wrist 1", "wrist 3") in [f["parts"] for f in r[0]["fixed"]]
    assert ("wrist 1", "wrist 3") not in {x["self"]["parts"] for x in r}
    assert [f["parts"] for f in r[0]["fixed"]] == [f["parts"] for f in r[7]["fixed"]]


# 12
def test_12_the_elbow_has_the_narrower_range_of_the_newer_manual():
    """前: ±360 度(手引き SW 5.21)。SW 10.12.1 は肘だけ ±160 度。"""
    lim = np.degrees(AK.arm_preset()["limits"])
    assert lim[2] == pytest.approx([-160, 160]) and np.delete(lim, 2, 0) == pytest.approx(np.tile([-360, 360], (5, 1)))
    assert np.degrees(AK.arm_preset(elbow_deg=360)["limits"][2]) == pytest.approx([-360, 360])
    for bad in (0, 361, float("nan")):
        with pytest.raises(ValueError, match="elbow_deg"):
            AK.arm_preset(elbow_deg=bad)


# 13
def test_13_a_planar_arm_is_measured_in_the_directions_it_has():
    """前: 普通の姿勢でも smallest 0・condition inf。"""
    arm = _planar(4)
    r = AK.arm_manipulability(arm, D([10, 40, -50, 70]))
    assert r["smallest"] > 0.05 and math.isfinite(r["condition"]) and r["manipulability"] > 0
    assert r["motions"].shape == (3, 6) and np.abs(r["motions"][:, [2, 3, 4]]).max() < 1e-12     # in the plane: x, y, turn z
    assert np.abs(r["lost_motion"][[2, 3, 4]]).max() < 1e-12
    r = AK.arm_manipulability(arm, np.zeros(4))
    assert r["smallest"] < 1e-12 and r["condition"] == math.inf
    assert AK.arm_manipulability(AK.arm_preset(), Q)["motions"].shape == (6, 6)


# 14
def test_14_a_speed_of_zero_is_said():
    text = ('<robot name="r"><link name="a"/><link name="b"/><joint name="j" type="revolute"><parent link="a"/><child link="b"/>'
            '<axis xyz="0 0 1"/><limit lower="-1" upper="1" velocity="%s"/></joint></robot>')
    with pytest.warns(UserWarning, match="'j'.*velocity"):
        arm = AK.arm_from_urdf(text % "0")
    assert np.isinf(arm["speed"]).all() and arm["speed_unknown"] == ("j",)
    assert AK.arm_from_urdf(text % "2")["speed_unknown"] == ()
    with pytest.raises(ValueError):
        AK.arm_from_urdf(text % "-1")


# 15
def test_15_no_points_is_said_in_words():
    arm = AK.arm_preset()
    with pytest.raises(ValueError, match="points_m has no points"):
        AK.arm_ik_pen(arm, np.zeros((0, 3)), (0, 0, -1))
    with pytest.raises(ValueError, match="q_rad has no rows"):
        AP.arm_clearance(arm, np.zeros((0, 6)), floor_z_m=0.0)


# missing: where the base stands
def test_the_base_can_be_placed():
    B = np.eye(4)
    B[:3, :3] = [[1, 0, 0], [0, -1, 0], [0, 0, -1]]                  # hangs from the ceiling
    B[:3, 3] = [0.2, 0.3, 1.5]
    a, b = AK.arm_preset(), AK.arm_preset(base_pose=B)
    assert AK.arm_fk(b, Q)["tip"] == pytest.approx(B @ AK.arm_fk(a, Q)["tip"], abs=1e-14)
    r = AK.arm_ik(b, AK.arm_fk(b, Q)["tip"])
    assert r["count"] > 0
    gap = AP.arm_clearance(b, D([0, -90, 0, -90, 0, 0]), floor_z_m=0.0)["floor"]
    assert gap["gap_m"] > 0 and gap["parts"] != "base"                  # the base is at the top now
    rows = [(0, 0.3, 0, 0)]
    c = AK.arm_from_dh(rows, convention="standard", length_unit="mm", angle_unit="deg", base_pose=B)
    assert AK.arm_fk(c, [0])["tip"][:3, 3] == pytest.approx([0.2, 0.3, 1.5 - 0.0003])
    with pytest.raises(ValueError, match="base_pose"):
        AK.arm_preset(base_pose=2 * np.eye(4))


def test_all_checks_of_the_clearance_in_one_call():
    H = np.eye(4)
    H[:3, 3] = [0.3, -0.2, 0.02]
    r = AP.arm_clearance(_pen(), [Q, Q + 0.1], floor_z_m=0.0, sheet_pose=H, sheet_size_m=((0, .4), (0, .3)), mounted="base")
    assert all(isinstance(r[k], dict) for k in ("floor", "sheet", "self")) and r["fixed"]
