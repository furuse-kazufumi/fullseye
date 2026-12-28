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
    assert arm["speed"].tolist() == [None] and arm["speed_unknown"] == ("j",)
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


# ================================================================ 2 回目の点検(8 件)
def _slide(lo):
    return AK.arm_from_dh([(0, 0, 0, 90), (0, 0, 0, 90), (0, 0, .45, 0)], convention="standard", length_unit="m", angle_unit="deg",
                          prismatic=[False, True, False], limits=[(-180, 180), (lo, .6), (-180, 180)])


def test_2_01_a_sliding_rod_is_compared_wherever_it_is_long_enough():
    """前: 滑る範囲の下限が 0 だと、伸びていても組が全部の行から消え、self は None、fixed も空。"""
    for lo in (0.0, 0.2):
        r = AP.arm_clearance(_slide(lo), [0, .5, D(-90)], radius_m=.03)
        assert r["self"]["gap_m"] == pytest.approx(-0.06, abs=1e-9)
    r = AP.arm_clearance(_slide(0.0), [[0, .01, D(-90)], [0, .5, D(-90)]], radius_m=.03)
    assert r["self"]["index"] == 1 and r["left_out"] == [{"parts": ("joint 2 - 3", "joint 3 - 4"), "rows": 1}]
    r = AP.arm_clearance(_slide(0.0), [0, .01, D(-90)], radius_m=.03)
    assert r["self"] is None and r["left_out"][0]["rows"] == 1


def test_2_01_no_pair_disappears_without_a_word():
    """どの腕でも、比べた組 + 変わらない組 + 除いた組 = 全部の組。"""
    rng = np.random.default_rng(3)
    arms = [(_pen(), {}), (_pen(), {"radius_m": 0.05}), (_planar(4), {"radius_m": 0.05}), (_slide(0.0), {"radius_m": 0.03})]
    for _ in range(40):
        n = int(rng.integers(1, 8))
        rows = np.column_stack([rng.uniform(-3, 3, n), rng.uniform(-.3, .3, n), rng.uniform(-.4, .4, n), rng.uniform(-2, 2, n)])
        rows[rng.random((n, 4)) < 0.3] = 0
        slide = rng.random(n) < 0.3
        arms.append((AK.arm_from_dh(rows, convention=str(rng.choice(["standard", "modified"])), length_unit="m", angle_unit="rad",
                                    prismatic=slide, limits=[(0, .5) if x else (-3, 3) for x in slide]), {"radius_m": 0.04}))
    for arm, kw in arms:
        q = rng.uniform(*np.clip(AK._check_arm(arm)["limits"], -3, 3).T, (3, arm["n"]))
        r = AP.arm_clearance(arm, q, **kw)
        c, m = r["pairs"], len(r["parts"])
        assert c["compared"] + c["fixed"] + c["apart"] + c["left_out"] == c["all"] == m * (m - 1) // 2
        assert c["fixed"] == len(r["fixed"]) and c["left_out"] == sum(x["rows"] == 3 for x in r["left_out"])
        assert (r["self"] is None) == (c["compared"] == 0)


def test_2_02_only_marks_are_joined_and_old_forms_of_a_character_stay(tmp_path):
    """前: 神・福・都の旧字体(CJK 互換漢字)が新字体に替わった。"""
    bar = [(100, 0, 200, 800)]
    f = _font(tmp_path, {"\ufa19": bar, "\ufa1b": bar, "\ufa26": bar, "\u795e": bar * 1 + [(400, 0, 500, 800)], "\ud55c": bar,
                         "\u1ebf": bar})
    r = SF.text_strokes("\ufa19\ufa1b\ufa26", 1.0, font_path=f)
    assert r["text"] == "\ufa19\ufa1b\ufa26" and len(r["strokes"]) == 3
    kept = "".join(chr(c) for c in [*range(0xf900, 0xfb00), *range(0x2f800, 0x2fa20)] if unicodedata.category(chr(c)) == "Lo")
    assert SF._joined(kept) == kept
    assert SF._joined("\u1112\u1161\u11ab") == "\ud55c"                  # Hangul in parts, as macOS writes it
    assert SF._joined("e\u0302\u0301x") == "\u1ebfx" and SF._joined("a\u0323\u0302") == "\u1ead"
    with pytest.raises(ValueError, match="no glyph"):
        SF.text_strokes("\ufa1c", 1.0, font_path=f)
    with pytest.raises(ValueError, match="U\\+3099"):
        SF.text_strokes("\ufa19\u3099", 1.0, font_path=f)


def test_2_03_an_answer_within_the_tolerances_is_returned_with_its_nearness():
    """前: 肘 1e-4 rad の 100 姿勢のうち 74 が singular。"""
    two = _planar(2)
    for x in np.random.default_rng(0).uniform(-3, 3, 40):
        r = AK.arm_ik_numeric(two, AK.arm_fk(two, [x, 1e-4])["tip"], task="position")
        assert r["ok"] and r["error_m"] <= 1e-7 and r["smallest"] < 1e-3
    X = np.eye(4)
    X[0, 3] = 2.0                                                        # stretched: singular, and the only answer
    r = AK.arm_ik_numeric(two, X, task="position")
    assert r["why"] == "ok" and r["smallest"] < 1e-3 and r["error_m"] <= 1e-7
    X[0, 3] = 2.1
    r = AK.arm_ik_numeric(two, X, task="position")
    assert not r["ok"] and math.isnan(r["smallest"])
    assert AK.arm_ik_numeric(AK.arm_preset(), AK.arm_fk(AK.arm_preset(), D([20, -70, 90, -50, 0, 10]))["tip"])["smallest"] > 1e-4


def test_2_04_turns_are_followed_only_for_the_joints_that_need_it(monkeypatch):
    """前: 5 関節の範囲が ±720 度だと 5^5 = 3125 とおりの回転を全部の点で持った。答えは全部を持った時と同じ。"""
    rows = [(0, .1625, 0, 90), (0, 0, -.425, 0), (0, 0, -.3922, 0), (0, .1333, 0, 90), (0, .0997, 0, -90), (0, .0996, 0, 0)]
    t = D(np.linspace(0, 342, 60))
    P = np.c_[.5 * np.cos(t), .5 * np.sin(t), np.full(60, .2)]
    used = []
    real = AP._turn_states

    def count(*a):
        out = real(*a)
        used.append(len(out[0]))
        return out
    monkeypatch.setattr(AP, "_turn_states", count)
    for wide in (360, 720):
        arm = AK.arm_with_tool(AK.arm_from_dh(rows, convention="standard", length_unit="m", angle_unit="deg",
                                              limits=[(-185, 185)] + [(-wide, wide)] * 5), .15)
        r = AP.arm_path(arm, P, (0, 0, -1), rolls=6, max_jump_rad=0.6)
        if r["ok"]:
            assert AK.arm_fk(arm, r["q_rad"])["within_limits"].all()
    assert used and max(used) <= 25


def test_2_04_the_answer_is_the_one_of_the_full_search():
    rng = np.random.default_rng(5)
    met = 0
    for k in range(12):
        arm = _pen(elbow_deg=360)
        arm["limits"] = D(np.array([[-200, 200], [-360, 360], [-200, 200], [-360, 360], [-190, 190], [-360, 360.0]]))
        t = np.linspace(0, rng.uniform(3, 6), 40) + rng.uniform(-3, 3)
        P = np.c_[.5 * np.cos(t), .5 * np.sin(t), np.full(40, .2)]
        C = AK.arm_ik_pen(arm, P, (0, 0, -1), rolls=2)["candidates_rad"]
        node = np.where(np.isnan(C[:, :, 0]), np.inf, 0.0)
        for start in (None, C[0][np.flatnonzero(np.isfinite(node[0]))[0]]):
            lazy, i, _ = AP._with_turns(arm, C, node, 0.6, np.ones(6), start)
            full, j, _ = AP._with_turns(arm, C, node, 0.6, np.ones(6), start, follow=range(6))
            assert (lazy is None) == (full is None)
            if full is not None:
                met += 1
                assert np.array_equal(lazy[0], full[0]) and np.array_equal(lazy[1], full[1])
    assert met >= 6


def test_2_05_an_elbow_range_that_may_be_radians_is_refused():
    """前: 2.79(ラジアンのつもり)や True が ±2.79 度・±1 度として通った。線 = 2 pi: 許される最大の 360 度をラジアンで書いた値。"""
    for bad in (math.radians(160), 2 * math.pi, True, "160"):
        with pytest.raises(ValueError, match="elbow_deg"):
            AK.arm_preset(elbow_deg=bad)
    assert np.degrees(AK.arm_preset(elbow_deg=10)["limits"][2]) == pytest.approx([-10, 10])


def test_2_06_the_turn_of_the_pen_fits_at_every_point():
    """前: 2 点目が near そのものでも 1.8 度ずれた(1 点目の向きだけで合わせた)。"""
    pen = _pen()
    q = np.random.default_rng(8).uniform(-2.5, 2.5, (3, 6))
    T = AK.arm_fk(pen, q)["tip"]
    for i in range(3):
        r = AK.arm_ik_pen(pen, T[:, :3, 3], T[:, :3, 2], near_rad=q[i])
        assert r["q_rad"][i] == pytest.approx(q[i], abs=1e-6)
        assert r["roll_rad"].shape == r["candidates_rad"].shape[:2]


def test_2_07_a_joint_without_a_limit_has_no_known_speed():
    text = ('<robot name="r"><link name="a"/><link name="b"/><joint name="j" type="continuous"><parent link="a"/><child link="b"/>'
            '<axis xyz="0 0 1"/></joint></robot>')
    with pytest.warns(UserWarning, match="'j'"):
        assert AK.arm_from_urdf(text)["speed_unknown"] == ("j",)


def test_2_08_mounted_none_is_nothing():
    a, b = (AP.arm_clearance(_pen(), Q, floor_z_m=0.0, **kw) for kw in ({"mounted": None}, {}))
    assert a == b
    with pytest.raises(ValueError, match="mounted"):
        AP.arm_clearance(_pen(), Q, floor_z_m=0.0, mounted=3)


# ---------------------------------------------------------------- 3 回目(3 件)
def test_r3_1_the_pen_answer_says_how_near_a_singular_position_is():
    """直す前: 答えに smallest が無く、肘が伸び切った 5 軸の答えが知らせなしの ok。"""
    h = math.pi / 2
    five = AK.arm_from_dh([(0, .3, 0, h), (0, 0, .4, 0), (0, 0, .3, 0), (0, 0, 0, h), (0, .1, 0, 0)],
                          convention="standard", length_unit="m", angle_unit="rad")
    for elbow, near in ((0.0, True), (1.0, False)):
        T = AK.arm_fk(five, [.3, .5, elbow, .8, .1])["tip"]
        k = AK.arm_ik_pen(five, T[:3, 3], T[:3, 2])
        assert k["ok"] and isinstance(k["smallest"], float) and (k["smallest"] < 1e-3) == near
    arm = _pen()                                       # the closed form too: one per point, nan without an answer
    P, d = _line(arm, Q)
    P = np.concatenate([P, [[9.0, 0, 0]]])
    for start in (None, Q):
        k = AK.arm_ik_pen(arm, P, d, near_rad=start)
        assert k["smallest"].shape == (len(P),) and np.isnan(k["smallest"][-1])
        assert len(k["q_rad"]) == len(P) > 1
        for q, s in zip(k["q_rad"][:-1], k["smallest"][:-1]):    # independently: the pen direction and the tip, by differences
            def task(x):
                T = AK.arm_fk(arm, x)["tip"]
                return np.concatenate([T[:3, 3] / AK._char_length(arm), T[:3, 2]])
            J = np.stack([(task(q + e) - task(q - e)) / 2e-6 for e in 1e-6 * np.eye(6)], 1)
            assert s == pytest.approx(np.linalg.svd(J, compute_uv=False)[4], abs=1e-8)


def test_r3_2_self_says_when_not_everything_was_compared():
    """直す前: 一部の行だけ外れた組があっても pairs は「全部見た」と読めた。"""
    d = math.pi / 2
    slide = AK.arm_from_dh([(0, 0, 0, 90), (0, 0, 0, 90), (0, 0, .45, 0)], convention="standard", length_unit="m",
                           angle_unit="deg", prismatic=[False, True, False], limits=[(-180, 180), (0, .6), (-180, 180)])
    c = AP.arm_clearance(slide, [[0, .5, d], [0, .05, -d]], radius_m=.03)
    assert c["self_complete"] is False and c["pairs"]["left_out_in_some_rows"] == 1
    assert c["left_out"] == [{"parts": ("joint 2 - 3", "joint 3 - 4"), "rows": 1}]
    c = AP.arm_clearance(slide, [[0, .5, d]], radius_m=.03)
    assert c["self_complete"] is True and c["pairs"]["left_out_in_some_rows"] == 0
    short = AK.arm_from_dh([(0, 0, .5, 0), (0, 0, .5, 0), (0, 0, .09, 0)], convention="standard", length_unit="m",
                           angle_unit="rad")
    c = AP.arm_clearance(short, [0, 0, math.pi], radius_m=.05)
    assert c["self"]["gap_m"] > 0 and c["self_complete"] is False
    assert c["pairs"]["left_out"] == 1 and c["pairs"]["left_out_in_some_rows"] == 0


def test_r3_3_the_path_says_when_full_turns_were_counted_only_to_four():
    """直す前: ±3600 度の関節が 1800 度にある時、1 回転よけいに戻る事が黙っていた。"""
    def arm(j1):
        return AK.arm_with_tool(AK.arm_from_dh(
            [(0, .1625, 0, 90), (0, 0, -.425, 0), (0, 0, -.3922, 0), (0, .1333, 0, 90), (0, .0997, 0, -90), (0, .0996, 0, 0)],
            convention="standard", length_unit="m", angle_unit="deg",
            limits=[(-j1, j1), (-360, 360), (-160, 160), (-360, 360), (-360, 360), (-185, 185)]), .15)
    wide, narrow = arm(3600), arm(720)
    rng, seen = np.random.default_rng(1), 0
    for _ in range(40):
        q = rng.uniform(-2.5, 2.5, 6)
        q[0] = D(1800) + rng.uniform(-1, 1)
        q[5] = rng.choice([-1, 1]) * rng.uniform(2.9, 3.2)
        T = AK.arm_fk(wide, q)["tip"]
        s = rng.normal(size=3)
        P = T[:3, 3] + np.linspace(0, 1, 40)[:, None] * s * .3 / np.linalg.norm(s)
        r = AP.arm_path(wide, P, T[:3, 2], rolls=2, start_rad=q)
        assert r["turns_capped"].shape == (6,) and not r["turns_capped"][1:].any()
        if r["ok"] and abs(r["start_move_rad"][0]) > 6:
            assert r["turns_capped"][0]
            seen += 1
        q[0] -= D(1800)
        assert not AP.arm_path(narrow, P, T[:3, 2], rolls=2, start_rad=q)["turns_capped"].any()
    assert seen
    assert "four" in AP.arm_path.__doc__ and "turns_capped" in AP.arm_path.__doc__


def test_r3_4_limit_does_not_hide_a_singular_branch():
    """直す前: 特異な枝と範囲外の枝が両方あると why は limit だけで、探索なら届く答えが隠れた。"""
    arm = _pen()
    arm["limits"] = arm["limits"].copy()
    arm["limits"][0] = D([-60, 60])
    T = AK.arm_fk(arm, D([20, -70, 90, -110, 0, 10]))["tip"]     # axis 4 parallel to axis 6
    far = T.copy()
    far[0, 3] += 9
    k = AK.arm_ik(arm, T)
    assert k["why"] == "limit" and k["try_search"] is True
    assert k["reason_count"] == {"ok": 0, "unreachable": 0, "singular": 4, "limit": 4, "not_found": 0}
    assert AK.arm_ik_numeric(arm, T)["ok"]             # the hint is true here
    many = AK.arm_ik(arm, np.stack([T, far, AK.arm_fk(arm, D([20, -70, 90, -110, -90, 10]))["tip"]]))
    assert many["try_search"].tolist() == [True, False, False]
    assert len(many["reason_count"]) == 5
    for word, count in many["reason_count"].items():
        assert count.tolist() == [sum(x == word for x in row) for row in many["reason"]]
    # the pen: one turn, along the same singular direction
    R = AK._z_to(T[:3, 2])
    p = AK.arm_ik_pen(arm, T[:3, 3], T[:3, 2], rolls=1)
    G = np.eye(4)
    G[:3, :3], G[:3, 3] = R, T[:3, 3]
    one = AK.arm_ik(arm, G)
    assert p["reason_count"] == one["reason_count"] and p["try_search"] == one["try_search"] is True
    p = AK.arm_ik_pen(arm, np.stack([T[:3, 3], far[:3, 3]]), T[:3, 2], rolls=3)
    assert p["try_search"].tolist() == [True, False] and sum(p["reason_count"].values()).tolist() == [24, 24]
    five = AK.arm_from_dh([(0, .3, 0, math.pi / 2), (0, 0, .4, 0), (0, 0, .3, 0)], convention="standard", length_unit="m",
                          angle_unit="rad")
    p = AK.arm_ik_pen(five, [9.0, 0, 0], [0, 0, 1])    # already a search
    assert p["try_search"] is False and p["reason_count"]["unreachable"] == 1


def test_r3_5_the_gap_to_a_sheet_is_never_too_large():
    """直す前: 棒を 101 点に刻んだ値で、すき間が大きめ(危ない側)に出た。"""
    arm, rng, worst = _pen(), np.random.default_rng(3), 0.0
    f = np.linspace(0, 1, 20001)[:, None]
    for q in rng.uniform(-1.5, 1.5, (25, 6)):
        H = np.eye(4)
        H[:3, :3], H[:3, 3] = AK._z_to(AK._unit("z", rng.normal(size=3))), rng.uniform(-.4, .4, 3)
        c = AP.arm_clearance(arm, q, sheet_pose=H, sheet_size_m=((-.02, .05), (-.01, .03)))["sheet"]
        k = AK.arm_fk(arm, q)
        frames = np.concatenate([np.eye(4)[None], k["link_poses"]])
        fine = np.inf
        for _, m, a, b, r in arm["body"]:
            a, b = (frames[m][:3, :3] @ np.array(x) + frames[m][:3, 3] for x in (a, b))
            p = (a + f * (b - a) - H[:3, 3]) @ H[:3, :3]
            side = np.maximum(np.abs(p[:, :2] - [.015, .01]) - [.035, .02], 0)
            fine = min(fine, np.sqrt((side ** 2).sum(1) + p[:, 2] ** 2).min() - r)
        assert fine - 2.5e-5 <= c["gap_m"] <= fine + 1e-12
    # straight through a sheet much smaller than the old distance of the places
    T = AK.arm_fk(arm, Q)["link_poses"][2]
    a, b = (T[:3, :3] @ np.array(x) + T[:3, 3] for x in next((v[2], v[3]) for v in arm["body"] if v[0] == "forearm"))
    H = np.eye(4)
    H[:3, :3], H[:3, 3] = AK._z_to((b - a) / np.linalg.norm(b - a)), a + .5037 * (b - a)
    c = AP.arm_clearance(arm, Q, sheet_pose=H, sheet_size_m=((-.001, .001), (-.001, .001)))["sheet"]
    assert c["gap_m"] == pytest.approx(-.06, abs=1e-12) or c["gap_m"] < -.03


#: 製造元の公開の形状(Universal_Robots_ROS2_Description、meshes/ur5e/visual、commit d2d53bb3dd、BSD-3-Clause)で、26 方向に一番外の点。
#: 腕の各リンクの座標で mm。0 = 基部。
UR5E_OUTERMOST = {
        0: [[-75.5, 0.0, 0.0], [-58.0, 0.0, 99.1], [-55.3, -51.4, 0.0], [-51.4, 55.3, 0.0], [-43.4, -38.5, 99.1], [-38.5,
        43.4, 99.1], [0.0, -75.5, 0.0], [0.0, -58.0, 99.1], [0.0, 58.0, 99.1], [0.0, 75.5, 0.0], [38.5, -43.4, 99.1], [43.4,
        38.5, 99.1], [51.4, -55.3, 0.0], [55.3, 51.4, 0.0], [58.0, 0.0, 99.1], [75.5, 0.0, 0.0]],
        1: [[-60.1, 37.2, 0.4], [-58.0, -63.9, 0.0], [-58.0, -0.5, 74.4], [-53.0, 62.5, 8.7], [-43.4, -39.0, 74.4], [-43.4,
        38.0, 74.4], [-42.7, 53.5, -33.5], [-42.2, 18.7, -42.8], [-38.5, -63.9, -43.4], [-2.8, 71.5, 52.4], [0.0, -63.9,
        -58.0], [0.0, -63.9, 58.0], [0.0, -58.5, 74.4], [0.0, 53.2, -51.5], [0.0, 57.5, 74.4], [0.3, 11.2, -60.1], [38.5,
        -43.9, 74.4], [41.9, 18.5, -43.1], [42.7, 53.5, -33.4], [43.4, -63.9, -38.5], [43.4, 38.0, 74.4], [53.0, 62.5, 8.8],
        [56.5, -13.7, 74.4], [58.0, -63.9, 0.0], [58.0, -0.5, 74.4], [60.1, 36.5, -1.4]],
        2: [[-59.6, 0.0, 149.5], [-57.3, -1.8, 60.2], [-51.0, 0.0, 191.5], [-46.9, 33.2, 60.2], [-43.7, 40.7, 156.4], [-42.2,
        -42.3, 157.1], [-42.2, 39.0, 60.2], [-39.8, -41.5, 60.3], [-33.0, -42.6, 191.8], [-32.7, 42.6, 192.1], [-3.1, 57.7,
        60.2], [0.4, -57.8, 60.2], [1.0, -60.1, 175.7], [9.2, -53.0, 200.8], [373.1, 2.0, 209.8], [416.8, 53.0, 200.8],
        [425.0, 60.1, 175.7], [458.9, -42.5, 192.0], [459.0, 42.6, 191.8], [468.2, 42.3, 157.1], [469.7, -40.7, 156.4],
        [469.9, -37.3, 74.4], [469.9, 37.3, 74.4], [477.0, 0.0, 191.5], [483.5, 0.0, 74.4], [485.6, 0.0, 149.5]],
        3: [[-38.9, 1.1, -3.1], [-36.6, 1.8, 60.4], [-33.1, 0.1, -44.2], [-27.8, 27.4, -7.5], [-27.7, -27.5, -7.5], [-26.1,
        26.4, 59.9], [-25.4, -27.2, 60.0], [-22.3, -24.7, -44.4], [-22.3, 24.7, -44.3], [-6.6, -36.4, 60.4], [3.1, -25.8,
        -49.5], [3.2, 32.9, -46.8], [3.4, -32.8, -46.9], [392.5, -57.8, 60.2], [395.3, -58.0, 54.1], [395.8, 57.8, 60.1],
        [414.6, -36.9, 7.2], [418.0, 37.3, 10.8], [428.6, 2.5, 2.2], [433.9, -40.7, 60.1], [433.9, 40.6, 49.9], [435.5,
        -39.3, 54.5], [435.6, 38.8, 60.2], [450.6, -1.9, 60.2]],
        4: [[-39.3, -0.7, -26.1], [-37.5, -73.6, -1.6], [-37.1, -0.7, 53.6], [-36.9, -73.6, -6.8], [-33.2, -3.5, -53.3],
        [-28.8, 26.1, -14.8], [-27.9, -73.6, -25.4], [-26.0, -73.6, 26.7], [-25.8, 26.0, 53.6], [-24.9, 22.3, -50.7], [-24.8,
        3.3, -56.3], [-2.6, -73.6, 37.1], [-0.2, 32.6, -51.3], [0.0, -73.6, -37.8], [1.2, -37.8, 53.6], [1.2, 36.4, 53.6],
        [1.4, 38.6, -9.9], [25.0, 22.3, -50.6], [26.0, -73.6, 26.7], [27.5, 24.2, 53.6], [27.9, -73.6, -25.4], [28.3, 26.7,
        -14.7], [33.3, -3.5, -53.3], [37.0, -3.2, 53.6], [37.5, -73.6, -1.6], [39.4, -0.4, -25.5]],
        5: [[-39.3, 0.3, -26.1], [-37.5, -1.1, 52.7], [-37.4, 46.1, 1.8], [-33.2, 4.2, -53.7], [-27.1, -28.2, -14.7], [-25.7,
        -27.0, 52.7], [-25.7, 27.5, 52.7], [-25.0, -22.8, -51.1], [-24.2, 25.8, -53.2], [-1.3, 46.1, 36.8], [0.0, -33.2,
        -51.6], [0.0, 35.5, -54.0], [0.5, -39.1, -10.4], [0.7, -37.2, 52.6], [0.7, 37.7, 52.6], [5.4, 4.2, -56.7], [24.2,
        25.8, -53.3], [24.9, -22.7, -51.2], [26.8, -26.0, 52.7], [26.8, 26.5, 52.7], [26.9, -28.4, -14.6], [33.1, 4.3,
        -53.8], [36.4, -3.8, 53.1], [37.5, 0.3, 52.7], [37.5, 46.1, -0.7], [39.3, 0.3, -26.1]],
        6: [[-37.6, 3.1, -45.8], [-31.5, 1.4, -1.0], [-29.0, -23.4, -45.8], [-28.6, -23.9, -9.0], [-22.9, 30.4, -9.0],
        [-22.4, 30.8, -45.8], [-20.9, 22.6, 0.0], [-20.7, -30.8, -45.8], [-3.9, 31.9, -1.0], [-3.6, -36.9, -45.8], [-2.2,
        38.1, -9.0], [-1.9, -43.5, -32.0], [2.0, -30.9, -1.0], [2.4, 38.0, -45.8], [21.9, 23.4, -1.0], [23.2, 30.2, -45.8],
        [24.4, -28.0, -9.0], [27.0, -25.5, -45.8], [30.5, 1.9, 0.0], [37.5, 0.2, -45.8]],
}


def test_the_rods_of_the_ur5e_enclose_the_published_shape():
    """直す前: 仮の半径は、公開の形状より最大 22 mm 細かった(危ない側)。"""
    body = AK.arm_preset("ur5e")["body"]
    for link, points in UR5E_OUTERMOST.items():
        p = np.array(points) / 1e3
        inside = np.zeros(len(p), bool)
        for _, k, a, b, r in body:
            if k == link:
                a, u = np.array(a), np.subtract(b, a)
                t = np.clip((p - a) @ u / max(u @ u, 1e-18), 0, 1)[:, None]
                inside |= np.linalg.norm(p - a - t * u, axis=1) <= r
        assert inside.all(), (link, p[~inside])


def test_neighbours_named_apart_never_touch():
    arm = AK.arm_preset("ur5e", elbow_deg=360)
    rods = {n: (k, np.array(a, float), np.array(b, float), r) for n, k, a, b, r in arm["body"]}
    t = np.linspace(-math.pi, math.pi, 73)
    for m, k in arm["apart"]:
        first, last = rods[m][0], rods[k][0]
        assert 0 < last - first <= 2
        g = np.meshgrid(*[t] * (last - first))
        q = np.zeros((g[0].size, 6))
        for j, x in enumerate(g):
            q[:, first + j] = x.ravel()
        L = np.concatenate([np.tile(np.eye(4), (len(q), 1, 1, 1)), AK._forward(arm, q)[1]], axis=1)
        ends = [L[:, i, :3, :3] @ x + L[:, i, :3, 3] for i, a, b, _ in (rods[m], rods[k]) for x in (a, b)]
        assert (AP._segments(*ends) > rods[m][3] + rods[k][3]).all(), (m, k)
    c = AP.arm_clearance(AK.arm_preset("ur5e"), Q)
    assert set(c["apart"]) == set(arm["apart"]) and tuple(c["self"]["parts"]) not in arm["apart"]


def test_r4_4_rows_outside_the_joint_ranges_are_named_and_compared():
    """4 回目の 4: 範囲の外の行を黙って受け取っていた。"""
    arm = AK.arm_from_dh([(0, 0, 0, 0), (0, 0, 0, 0)], convention="standard", length_unit="m", angle_unit="deg", limits=[(-180, 180), (-80, 80)])
    arm["body"] = [("post", 1, (.1, 0, 0), (.5, 0, 0), .02), ("lever", 2, (0, 0, .03), (-.5, 0, .03), .02)]
    c = AP.arm_clearance(arm, [[0, 0], [0, math.pi]])
    assert c["self"]["gap_m"] == pytest.approx(-.01) and c["rows_out_of_range"] == (1,)
    assert "joint 2, first in row 1" in c["notes"][0]
    c = AP.arm_clearance(arm, [[0, 0], [0, 1]])
    assert c["rows_out_of_range"] == () and c["notes"] == []
    # a pair that comes nearer only at the very end of a range is no pair with a fixed distance
    arm["limits"] = np.radians([(-180, 180), (-80, 90.5)])
    assert ("post", "lever") not in [x["parts"] for x in AP.arm_clearance(arm, [[0, 0]])["fixed"]]


# ---------------------------------------------------------------- the ledger tests of 1.3.7
_DH = [[0, 0, 0.3, 0], [0, 0, 0.2, 0]]


def test_an_unlimited_joint_is_none_and_goes_through_json():
    import json
    dh = dict(convention="standard", length_unit="m", angle_unit="rad")
    arm = AK.arm_from_dh(_DH, **dh)
    assert arm["limits"].tolist() == [[None, None]] * 2 and arm["speed"].tolist() == [None, None]
    plain = json.loads(json.dumps({k: arm[k].tolist() for k in ("limits", "speed")}, allow_nan=False))
    back = AK.arm_from_dh(_DH, **dh, **plain)                                  # the form it is handed out in can be handed in
    wide = AK.arm_from_dh(_DH, **dh, limits=[[-np.inf, np.inf]] * 2, speed=[np.inf] * 2)
    listed = {**arm, **plain}
    for other in (back, wide, listed, AK.arm_with_tool(arm, 0.0)):
        assert np.asarray(other["limits"]).tolist() == [[None, None]] * 2 and list(other["speed"]) == [None, None]
        far = AK.arm_fk(other, [50.0, -70.0])
        assert far["within_limits"].tolist() == [True, True]
        assert far["tip"] == pytest.approx(AK.arm_fk(arm, [50.0, -70.0])["tip"], rel=2.3e-10)
    half = AK.arm_from_dh(_DH, **dh, limits=[[None, 1.0], [-2.0, 2.0]], speed=[None, 3.0])
    assert half["limits"].tolist() == [[None, 1.0], [-2.0, 2.0]] and half["speed"].tolist() == [None, 3.0]
    assert AK.arm_fk(half, [-99.0, 0.0])["within_limits"].tolist() == [True, True]
    assert AK.arm_fk(half, [1.1, 0.0])["within_limits"].tolist() == [False, True]
    assert AK.arm_preset()["limits"].dtype == float                            # all stated: plain numbers as before
    for bad in (dict(limits=[[np.nan, 1.0], [-1.0, 1.0]]), dict(speed=[np.nan, 1.0]), dict(speed=[-1.0, None])):
        with pytest.raises(ValueError):
            AK.arm_from_dh(_DH, **dh, **bad)


def test_every_op_gives_the_same_with_none_as_with_infinity():
    ur = AK.arm_with_tool(AK.arm_preset("ur5e"), 0.15)
    none = {**ur, "limits": np.full((6, 2), None), "speed": np.full(6, None)}
    inf = {**ur, "limits": np.tile([-np.inf, np.inf], (6, 1)), "speed": np.full(6, np.inf)}
    q = np.array([0.3, -1.2, 1.5, -0.8, -1.4, 0.2])
    T = AK.arm_fk(ur, q)["tip"]
    P = T[:3, 3] + np.linspace(0, 1, 5)[:, None] * [0.0, 0.02, 0.0]
    path = AP.arm_path(ur, P, T[:3, 2], rolls=4)["q_rad"]
    for run in (lambda a: AK.arm_ik(a, T), lambda a: AK.arm_ik_numeric(a, T), lambda a: AK.arm_jacobian(a, q),
                lambda a: AK.arm_manipulability(a, q), lambda a: AK.arm_ik_pen(a, P, T[:3, 2], rolls=4),
                lambda a: AP.arm_path(a, P, T[:3, 2], rolls=4, start_rad=q), lambda a: AP.arm_path_error(a, path, P),
                lambda a: AP.arm_clearance(a, path, floor_z_m=0.0)):
        np.testing.assert_equal(run(none), run(inf))
    assert none["limits"].tolist() == [[None, None]] * 6                       # the arm handed in is not changed


@pytest.mark.parametrize("text", ["", b"", "   ", "<robot", "<robot></wrong>", "no xml"])
def test_empty_or_broken_urdf_says_why(text):
    with pytest.raises(ValueError, match="arm_from_urdf.*(empty|not well-formed)"):
        AK.arm_from_urdf(text)
