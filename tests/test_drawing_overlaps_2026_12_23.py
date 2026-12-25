"""optdraw._drawing_overlaps: 図の重なり(文字どうし・文字と線・枠の外)を表で返す検査(2026-12-23)。

★なぜ: 断面図・折り返した系・設置図・製作図で、名前どうしが重なって読めない(「BS:front」と「L2」)、
題名が表題欄からはみ出す、寸法の文字が線を横切る、が例外にならずに出ていた。描いた後の画素からは
「重なり」を判定できないので、図の dict の座標から描く前に見つける。

例の図の試験は**歯止め**: 今ある重なりの一覧(_KNOWN)より増えたら落ちる。重なりを直したら、その行を
_KNOWN から消す(消し忘れると、直したことが記録に残らない)。
"""

import os

import numpy as np
import pytest

import optdraw as OD
import optscene as OS
import raytrace as RT
import raytrace3d as R3


def _drawing(entities, frame=(0.0, 0.0, 100.0, 100.0)):
    return {"kind": "optdraw", "entities": entities, "frame": list(frame), "scale": 1.0}


def _text(at, s, h=3.5, align="left", angle=0.0, tag="t"):
    return {"type": "text", "layer": "TEXT", "at": list(at), "text": s, "height": h, "align": align,
            "angle": angle, "tag": tag}


def _line(a, b, tag="l"):
    return {"type": "line", "layer": "THIN", "points": [list(a), list(b)], "tag": tag}


def _kinds(d, **kw):
    return sorted((i["kind"], i["tag"], i["other_tag"]) for i in OD._drawing_overlaps(d, **kw)["issues"])


def test_overlapping_texts_are_reported_and_separated_ones_are_not():
    w = len("ABCD") * OD.CHAR_W * 3.5
    d = _drawing([_text((10, 10), "ABCD", tag="a"), _text((10 + 0.5 * w, 11), "EFGH", tag="b"),
                  _text((10 + w + 0.5, 10), "IJ", tag="c")])
    assert _kinds(d) == [("text_overlap", "a", "b"), ("text_overlap", "b", "c")]
    d = _drawing([_text((10, 10), "ABCD", tag="a"), _text((10, 10 + 3.6), "ABCD", tag="b")])
    assert _kinds(d) == []


def test_descenders_extend_the_box_only_when_present():
    a = _text((10, 10), "ABC", tag="a")
    assert _kinds(_drawing([a, _line((5, 9.9), (30, 9.9), tag="dimline")])) == []
    g = _text((10, 10), "gap", tag="g")
    assert _kinds(_drawing([g, _line((5, 9.5), (30, 9.5), tag="dimline")])) == [("text_crosses_line", "g", "dimline")]


def test_a_line_through_the_text_is_reported_a_grazing_one_is_not():
    t = _text((10, 10), "STOP", tag="t")
    assert _kinds(_drawing([t, _line((12, 0), (12, 30), tag="cut")])) == [("text_crosses_line", "t", "cut")]
    assert _kinds(_drawing([t, _line((5, 10.2), (40, 10.2), tag="graze")])) == []
    assert _kinds(_drawing([t, _line((5, 20), (40, 20), tag="far")])) == []


def test_rotated_text_and_arcs():
    t = _text((50, 50), "IMH 18.14", angle=90.0, tag="v")
    assert _kinds(_drawing([t, _line((40, 55), (60, 55), tag="h")])) == [("text_crosses_line", "v", "h")]
    assert _kinds(_drawing([t, _line((40, 45), (60, 45), tag="h")])) == []
    arc = {"type": "arc", "layer": "THIN", "center": [50.0, 30.0], "r": 21.0, "start_deg": 60.0,
           "end_deg": 120.0, "tag": "arc"}
    assert _kinds(_drawing([_text((44, 50), "ABC", tag="a"), arc])) == [("text_crosses_line", "a", "arc")]


def test_text_outside_the_frame_and_the_sheet_border_is_ignored():
    border = {"type": "polyline", "layer": "FRAME", "points": [[0, 0], [100, 0], [100, 100], [0, 100]],
              "closed": True, "fill": False, "tag": "frame"}
    assert _kinds(_drawing([border, _text((98, 50), "LONG LABEL", tag="x")])) == [("text_outside_frame", "x", None)]
    assert _kinds(_drawing([border, _text((50, 50), "OK", tag="y")])) == []


def test_wide_characters_take_a_full_em():
    w_ascii = len("AB") * OD.CHAR_W * 3.5
    d = _drawing([_text((10, 10), "日本", tag="j"), _text((10 + w_ascii + 0.3, 10), "X", tag="x")])
    assert _kinds(d) == [("text_overlap", "j", "x")]


def test_arguments_and_the_drawing_are_checked_and_not_changed():
    d = _drawing([_text((10, 10), "A")])
    before = repr(d)
    OD._drawing_overlaps(d)
    assert repr(d) == before
    with pytest.raises(ValueError):
        OD._drawing_overlaps({"kind": "other"})
    with pytest.raises(ValueError):
        OD._drawing_overlaps(d, text_gap=-1.0)
    with pytest.raises(ValueError):
        OD._drawing_overlaps(d, line_clear=float("nan"))


def _cooke():
    c = [{"R": 22.01359, "t": 3.25896, "n": "N-SK16"}, {"R": -435.76044, "t": 6.00755, "n": 1.0},
         {"R": -22.21328, "t": 0.99997, "n": "N-F2"}, {"R": 20.29192, "t": 4.75041, "n": 1.0, "ap": 4.6},
         {"R": 79.68360, "t": 2.95208, "n": "N-SK16"}, {"R": -18.39533, "t": 42.20778, "n": 1.0}]
    return RT.lens_system(c, stop=3, wavelength_um=0.55, field=20.0)


def _setup(kind):
    sensor = OS.sensor_spec(pixel_um=3.45, resolution=(1024, 768))
    lens = OS.lens_spec(focal_mm=25.0, f_number=4.0, working_distance_mm=200.0)
    return OS.vision_layout(sensor, lens, [OS.light_spec(kind, radius_mm=60.0, height_mm=40.0, n=12)])


CASES = {
    "section_singlet": lambda: OD.lens_section_drawing(RT.example_system("singlet"), declutter=False),
    "section_doublet": lambda: OD.lens_section_drawing(RT.example_system("doublet"), declutter=False),
    "section_cooke": lambda: OD.lens_section_drawing(_cooke(), rays=5, declutter=False),
    "element_cooke0": lambda: OD.lens_element_drawing(_cooke(), element=0),
    "element_long_title": lambda: OD.lens_element_drawing(
        _cooke(), element=0, title="FRONT POSITIVE ELEMENT OF THE COOKE TRIPLET, PROTOTYPE LOT 2026-12"),
    "folded_epi": lambda: OD.noncoaxial_drawing(R3.noncoaxial_example("epi_beamsplitter"), declutter=False),
    "setup_dome": lambda: OD.vision_setup_drawing(_setup("dome")),
}

_KNOWN = {
    'section_singlet': {
        ('text_crosses_line', "label:H'", 'surface:0'),
        ('text_crosses_line', 'label:stop', 'ext:EFL'),
        ('text_crosses_line', 'label:stop', 'ext:OAL'),
    },
    'section_doublet': {
        ('text_crosses_line', "label:H'", 'surface:1'),
        ('text_crosses_line', 'label:stop', 'ext:OAL'),
    },
    'section_cooke': {
        ('text_crosses_line', 'label:stop', "H'"),
        ('text_crosses_line', 'label:surface', "H'"),
        ('text_overlap', "label:F'", 'dim:IMH'),
    },
    'element_cooke0': set(),
    'element_long_title': set(),
    'folded_epi': {
        ('text_crosses_line', 'label:surface', 'stop'),
        ('text_overlap', 'label:surface', 'label:surface'),
    },
    'setup_dome': {
        ('text_crosses_line', 'dim:DOF', 'side:light0'),
        ('text_crosses_line', 'dim:FOV_top_y', 'top:light0'),
        ('text_crosses_line', 'dim:L1_R', 'ext:WD'),
        ('text_crosses_line', 'dim:L1_R', 'side:ground'),
        ('text_crosses_line', 'dim:L1_R', 'side:light_side:ray:light0'),
        ('text_crosses_line', 'dim:L1_R', 'side:work_plane'),
    },
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_example_drawings_have_no_new_overlaps(name):
    got = {(i["kind"], i["tag"], i["other_tag"] or "") for i in OD._drawing_overlaps(CASES[name]())["issues"]}
    new = sorted(got - _KNOWN[name])
    assert not new, "new overlaps in %s: %r" % (name, new)
    gone = sorted(_KNOWN[name] - got)
    assert not gone, "overlaps fixed in %s — remove them from _KNOWN: %r" % (name, gone)


def test_the_known_label_collision_is_found():
    r = OD._drawing_overlaps(CASES["folded_epi"]())
    pairs = {(i["text"], i["other_text"]) for i in r["issues"] if i["kind"] == "text_overlap"}
    assert pairs == {("BS:front", "L2"), ("BS:back", "S5")}
    assert r["counts"]["text_overlap"] == 2


# --------------------------------------------------------------------------- #
# _drawing_declutter: 名前を重ならない位置へずらす(任意で使う配置の部品)
# --------------------------------------------------------------------------- #
def _label_issues(d):
    return [i for i in OD._drawing_overlaps(d)["issues"]
            if i["kind"] in ("text_overlap", "text_crosses_line") and i["tag"].startswith("label:")]


@pytest.mark.parametrize("name", ["section_singlet", "section_doublet", "section_cooke", "folded_epi"])
def test_declutter_removes_every_label_collision(name):
    d = CASES[name]()
    assert _label_issues(d)
    out = OD._drawing_declutter(d)
    assert _label_issues(out) == []
    assert out["meta"]["declutter"]["unplaced"] == []


def test_declutter_is_deterministic_and_leaves_the_input_alone():
    d = CASES["folded_epi"]()
    before = repr(d)
    a = OD._drawing_declutter(d)
    b = OD._drawing_declutter(d)
    assert repr(d) == before
    assert repr(a) == repr(b)


def test_declutter_moves_only_the_labels_and_adds_leaders_for_far_moves():
    d = CASES["folded_epi"]()
    out = OD._drawing_declutter(d)
    n = len(d["entities"])
    for e0, e1 in zip(d["entities"], out["entities"][:n]):
        if not str(e0.get("tag", "")).startswith("label:"):
            assert e0 == e1
    moved = out["meta"]["declutter"]["moved"]
    assert {m["text"] for m in moved} >= {"BS:front", "BS:back"}
    leaders = [e for e in out["entities"][n:] if e["tag"].startswith("leader:")]
    assert len(leaders) == sum(1 for m in moved if m["leader"] is not None)
    for m in moved:
        if m["leader"] is not None:
            e = next(x for x in d["entities"] if x.get("tag") == m["tag"] and x["text"] == m["text"])
            c = OD._text_box(e).mean(axis=0)
            assert m["leader"][0] == pytest.approx([float(c[0]), float(c[1])])
            q = OD._text_box(dict(e, at=m["to"]))
            assert OD._sat_depth(OD._text_box(e), q) == 0.0
    assert OD.svg_entities(OD.drawing_svg(out))["entities"]


def test_declutter_keeps_a_drawing_without_collisions():
    d = CASES["element_cooke0"]()
    out = OD._drawing_declutter(d)
    assert out["entities"] == d["entities"]
    assert out["meta"]["declutter"] == {"moved": [], "unplaced": []}


def test_declutter_says_so_when_a_label_has_no_free_place():
    walls = [_line((0, y), (100, y), tag="w%d" % k) for k, y in enumerate(range(1, 100, 2))]
    d = _drawing([_text((40, 50), "S1", tag="label:surface")] + walls)
    with pytest.raises(ValueError, match="no free place for 'S1'"):
        OD._drawing_declutter(d)
    out = OD._drawing_declutter(d, on_fail="keep")
    assert out["meta"]["declutter"]["unplaced"] == [{"tag": "label:surface", "text": "S1"}]
    assert out["entities"][0]["at"] == [40, 50]


def test_declutter_arguments_are_checked():
    d = CASES["section_singlet"]()
    for bad in ({"on_fail": "ignore"}, {"max_steps": 0}, {"gap": -1.0}, {"step": 0.0}):
        with pytest.raises(ValueError):
            OD._drawing_declutter(d, **bad)


def test_a_label_moved_far_gets_a_leader_from_its_old_place():
    walls = [_line((40, y), (70, y), tag="w%d" % y) for y in range(46, 61)]
    d = _drawing([_text((50, 50), "S1", tag="label:surface")] + walls)
    out = OD._drawing_declutter(d)
    (m,) = out["meta"]["declutter"]["moved"]
    assert m["to"][0] == 50 and (m["to"][1] > 60.0 or m["to"][1] + 3.5 < 46.0)
    leader = [e for e in out["entities"] if e["tag"] == "leader:label:surface"]
    assert len(leader) == 1 and leader[0]["layer"] == "THIN"
    c = OD._text_box(d["entities"][0]).mean(axis=0)
    assert leader[0]["points"][0] == pytest.approx([float(c[0]), float(c[1])])
    q = OD._text_box(out["entities"][0])
    end = leader[0]["points"][1]
    assert q[:, 1].min() - 1e-9 <= end[1] <= q[:, 1].max() + 1e-9
    assert [i for i in OD._drawing_overlaps(out)["issues"] if i["tag"] == "label:surface"] == []


@pytest.mark.parametrize("name", ["section_singlet", "section_doublet", "section_cooke", "folded_epi"])
def test_declutter_keeps_lines_clear_of_every_moved_label(name):
    out = OD._drawing_declutter(CASES[name]())
    segs = [(a, b) for e in out["entities"] if e["type"] != "text" and e.get("tag") != "frame"
            and not str(e.get("tag", "")).startswith("leader:") for a, b in OD._segments(e)]
    moved = {(m["tag"], m["text"]) for m in out["meta"]["declutter"]["moved"]}
    assert moved
    assert segs
    for e in out["entities"]:
        if e["type"] == "text" and (e["tag"], e["text"]) in moved:
            outer = OD._text_box(e, -0.15 * e["height"])
            assert not any(OD._seg_hits_poly(a, b, outer) for a, b in segs), (e["text"], e["at"])


def test_a_label_that_only_grazes_a_line_is_not_moved():
    """重なっていない名前は動かさない(線が枠の縁の近くを通るだけなら、_drawing_overlaps でも 0 件)。"""
    t = _text((10, 10), "S1", tag="label:surface")
    d = _drawing([t, _line((5, 10.2), (40, 10.2), tag="graze")])
    assert _kinds(d) == []
    out = OD._drawing_declutter(d)
    assert out["entities"] == d["entities"]
    assert out["meta"]["declutter"]["moved"] == []


# --------------------------------------------------------------------------- #
# 断面図・折り返した系は既定で名前をずらす(declutter=True)。重なっていない図は今と同じ。
# --------------------------------------------------------------------------- #
_DEFAULT_CASES = {
    "singlet": lambda **kw: OD.lens_section_drawing(RT.example_system("singlet"), **kw),
    "doublet": lambda **kw: OD.lens_section_drawing(RT.example_system("doublet"), **kw),
    "paraboloid": lambda **kw: OD.lens_section_drawing(RT.example_system("paraboloid"), **kw),
    "cooke": lambda **kw: OD.lens_section_drawing(_cooke(), rays=5, **kw),
    "epi": lambda **kw: OD.noncoaxial_drawing(R3.noncoaxial_example("epi_beamsplitter"), **kw),
    "folded_singlet": lambda **kw: OD.noncoaxial_drawing(R3.noncoaxial_example("folded_singlet"), **kw),
    "periscope": lambda **kw: OD.noncoaxial_drawing(R3.noncoaxial_example("periscope"), **kw),
    "scheimpflug": lambda **kw: OD.noncoaxial_drawing(R3.noncoaxial_example("scheimpflug"), **kw),
}


@pytest.mark.parametrize("name", sorted(_DEFAULT_CASES))
def test_default_drawings_move_exactly_the_colliding_labels(name):
    raw = _DEFAULT_CASES[name](declutter=False)
    out = _DEFAULT_CASES[name]()
    colliding = {(i["tag"], i["text"]) for i in OD._drawing_overlaps(raw)["issues"] if i["tag"].startswith("label:")}
    if not colliding:
        assert out == raw                       # 重なっていない図は、前と同じ dict(meta も同じ)
        return
    moved = {(m["tag"], m["text"]) for m in out["meta"]["declutter"]["moved"]}
    if name in ("epi",):
        # 折り返した系は、重なりがある時、面の名前を全部ふつうの位置の近くへ置き直す(第98回)
        assert all(tag == "label:surface" or (tag, text) in colliding for tag, text in moved)
    else:
        assert moved == colliding
    assert out["meta"]["declutter"]["unplaced"] == []
    assert _label_issues(out) == []
    n = len(raw["entities"])
    for e0, e1 in zip(raw["entities"], out["entities"][:n]):
        if (e0.get("tag"), e0.get("text")) not in moved:
            assert e0 == e1


def test_drawings_without_collisions_are_unchanged_by_default():
    same = [k for k in sorted(_DEFAULT_CASES) if _DEFAULT_CASES[k]() == _DEFAULT_CASES[k](declutter=False)]
    assert set(same) >= {"folded_singlet", "periscope", "scheimpflug"}


def test_declutter_false_gives_the_old_layout():
    raw = OD.noncoaxial_drawing(R3.noncoaxial_example("epi_beamsplitter"), declutter=False)
    assert "declutter" not in raw["meta"]
    pairs = {(i["text"], i["other_text"]) for i in OD._drawing_overlaps(raw)["issues"] if i["kind"] == "text_overlap"}
    assert pairs == {("BS:front", "L2"), ("BS:back", "S5")}


# ---- 表題欄の題名(第96回): 長い題名だけ縮めて枠に収める ----

def _name_entity(d):
    return next(e for e in d["entities"] if e.get("tag") == "titleblock:name")


@pytest.mark.parametrize("make", [
    lambda t: OD.lens_element_drawing(_cooke(), element=0, title=t),
    lambda t: OD.lens_element_drawing(RT.example_system("doublet"), element=0, title=t),
], ids=["element", "cemented"])
def test_a_long_title_is_shrunk_to_fit_the_title_block(make):
    short = _name_entity(make(None))
    for title in ("FRONT POSITIVE ELEMENT OF THE COOKE TRIPLET, PROTOTYPE LOT 2026-12",
                  "試作ロット 2026-12 のクック三枚玉の前群の正レンズ(研磨の前の受け入れ検査と面精度の確認に使う図)"):
        d = make(title)
        name = _name_entity(d)
        assert name["height"] < short["height"]
        assert not [i for i in OD._drawing_overlaps(d)["issues"] if "titleblock:name" in (i["tag"], i["other_tag"])]
        frame = next(e for e in d["entities"] if e.get("tag") == "titleblock")
        right = max(p[0] for p in frame["points"])
        assert OD._text_box(name)[:, 0].max() <= right


def test_a_title_that_fits_keeps_its_height():
    a = _name_entity(OD.lens_element_drawing(_cooke(), element=0))
    b = _name_entity(OD.lens_element_drawing(_cooke(), element=0, title="L1"))
    assert a["height"] == b["height"] == pytest.approx(a["height"])
    info = next(e for e in OD.lens_element_drawing(_cooke(), element=0)["entities"]
                if e.get("tag") == "titleblock:info")
    assert a["height"] > info["height"]


# ---- 寸法の数字(第96回): 自分の寸法線に沿ってだけずらす ----

def _line_dist(p, a, b):
    a, b, p = (np.asarray(v, float) for v in (a, b, p))
    u = (b - a) / np.linalg.norm(b - a)
    v = p - a
    return float(v[0] * u[1] - v[1] * u[0])


@pytest.mark.parametrize("kind", ["dome", "ring", "coaxial", "bar"])
def test_dimension_texts_slide_along_their_own_dimension_line(kind):
    d = OD.vision_setup_drawing(_setup(kind))
    assert OD._drawing_overlaps(d)["issues"]
    o = OD._drawing_declutter(d, tags=("dim:",))
    rec = o["meta"]["declutter"]
    assert rec["moved"] and not rec["unplaced"]
    assert OD._drawing_overlaps(o)["issues"] == []
    assert o["dimensions"] == d["dimensions"]
    for m in rec["moved"]:
        own = [e for e in d["entities"] if e.get("tag") == m["tag"] and e["type"] in ("line", "arc")]
        assert len(own) == 1
        f = own[0]
        # 引き出し線は、弧から外へ離した角度の数字を弧に結ぶ線だけ(PC-067 F2)
        assert m["leader"] is None or (f["type"] == "arc" and np.linalg.norm(
            np.asarray(m["leader"][0]) - np.asarray(f["center"])) == pytest.approx(f["r"]))
        if f["type"] == "line":
            a, b = f["points"]
            assert _line_dist(m["to"], a, b) == pytest.approx(_line_dist(m["from"], a, b), abs=1e-9)
            for x in o["entities"][len(d["entities"]):]:
                if x.get("tag") == m["tag"]:
                    for p in x["points"]:
                        assert _line_dist(p, a, b) == pytest.approx(0.0, abs=1e-9)
        else:                                   # 円弧に沿うか、円弧から外へ離す(第99回)
            c = np.asarray(f["center"])
            assert np.linalg.norm(np.asarray(m["to"]) - c) >= np.linalg.norm(np.asarray(m["from"]) - c) - 1e-9
    assert len([e for e in o["entities"] if str(e.get("tag", "")).startswith("leader:")]) == \
        sum(1 for m in rec["moved"] if m["leader"])


def test_dimension_texts_without_collisions_stay():
    d = OD.vision_setup_drawing(_setup("backlight"))
    o = OD._drawing_declutter(d, tags=("dim:",))
    assert o["meta"]["declutter"] == {"moved": [], "unplaced": []}
    assert o["entities"] == d["entities"]


# ---- 折り返した系の名前の引き出し線(第97回): 面の端から引く ----

def test_folded_labels_far_from_their_surface_get_a_leader_from_the_surface():
    raw = OD.noncoaxial_drawing(R3.noncoaxial_example("epi_beamsplitter"), declutter=False)
    d = OD.noncoaxial_drawing(R3.noncoaxial_example("epi_beamsplitter"))
    assert OD._drawing_overlaps(d)["issues"] == []
    texts = {e["text"]: e for e in d["entities"] if e["type"] == "text" and e["text"].strip()}
    tops = [f(map(tuple, e["points"]), key=lambda p: p[1]) for e in raw["entities"]
            if str(e.get("tag", "")).startswith("surface:") for f in (max, min)]   # 面の上の端か下の端
    got = {m["text"]: m["leader"] for m in d["meta"]["declutter"]["moved"] if m["leader"]}
    # 半透鏡の裏の名前と、レンズの間の面の名前(L2)は、線で面が分かる(PC-062・063)
    assert {"BS:back", "L2"} <= set(got)
    assert tops
    assert got
    for name, seg in got.items():
        assert any(abs(seg[0][0] - p[0]) < 1e-9 and abs(seg[0][1] - p[1]) < 1e-9 for p in tops), name
        box = OD._text_box(texts[name])
        assert box[:, 0].min() - 1e-9 <= seg[1][0] <= box[:, 0].max() + 1e-9
        h = texts[name]["height"]
        for other, e in texts.items():
            if other != name:                   # ほかの名前から 1 字以上離れて通る
                assert not OD._seg_hits_poly(seg[0], seg[1], OD._text_box(e, -OD.CHAR_W * h)), (name, other)
    n = sum(1 for e in d["entities"] if str(e.get("tag", "")).startswith("leader:"))
    assert n == len(got)


def test_re_placed_folded_names_keep_clear_of_the_rays():
    # 置き直した面の名前に光線がかすめない(PC-064): 線は名前の枠から高さ × 0.3 以上離れる
    d = OD.noncoaxial_drawing(R3.noncoaxial_example("epi_beamsplitter"))
    moved = {m["text"] for m in d["meta"]["declutter"]["moved"]}
    assert "S5" in moved
    segs = [(a, b) for e in d["entities"] if e["type"] != "text" and e.get("tag") != "frame"
            and not str(e.get("tag", "")).startswith("leader:") for a, b in OD._segments(e)]
    assert segs
    for e in d["entities"]:
        if e["type"] == "text" and e["tag"] == "label:surface" and e["text"] in moved:
            outer = OD._text_box(e, -0.3 * e["height"])
            assert not any(OD._seg_hits_poly(a, b, outer) for a, b in segs), e["text"]


@pytest.mark.parametrize("kind", ["dome", "ring", "coaxial", "bar"])
def test_dimension_texts_do_not_cross_the_work_plane(kind):
    # 寸法の数字は、ずらしても作業面の線の向こう側へ出ない(第99回)。角度の数字は円弧から文字 8 つ分まで外へ
    d = OD.vision_setup_drawing(_setup(kind))
    o = OD._drawing_declutter(d, tags=("dim:",))
    plane = next(e for e in d["entities"] if e.get("tag") == "side:work_plane")
    (x0, y0), (x1, _) = plane["points"]
    texts = {e["tag"]: e for e in o["entities"] if e["type"] == "text"}
    before = {e["tag"]: e for e in d["entities"] if e["type"] == "text"}
    for m in o["meta"]["declutter"]["moved"]:
        c0 = OD._text_box(before[m["tag"]]).mean(axis=0)
        c1 = OD._text_box(texts[m["tag"]]).mean(axis=0)
        own = [e for e in d["entities"] if e.get("tag") == m["tag"] and e["type"] == "line"]
        spans_plane = bool(own) and min(p[1] for p in own[0]["points"]) <= y0 <= max(p[1] for p in own[0]["points"])
        if not spans_plane and min(c0[0], c1[0]) <= max(x0, x1) and max(c0[0], c1[0]) >= min(x0, x1):
            assert (c0[1] - y0) * (c1[1] - y0) > 0 or abs(c0[1] - y0) < 1e-9, m["text"]
        arc = [e for e in d["entities"] if e.get("tag") == m["tag"] and e["type"] == "arc"]
        if arc:
            r = np.linalg.norm(np.asarray(m["to"]) - np.asarray(arc[0]["center"]))
            st = 0.6 * before[m["tag"]]["height"]      # 文字 8 つ分を歩(既定 0.6 × 高さ)に切り上げた所まで
            assert r <= np.linalg.norm(np.asarray(m["from"]) - np.asarray(arc[0]["center"])) \
                + 8.0 * before[m["tag"]]["height"] + st + 1e-9


def _epi(tilt, thick, t):
    return R3.noncoaxial_system([{"type": "plate", "thickness": thick, "n": "BK7", "tilt": (tilt, 0.0), "ap": 30.0,
                                  "beamsplitter": 0.5, "branch": "transmit", "t": t, "label": "BS"},
                                 {"R": 61.47, "t": 6.0, "n": "BK7", "ap": 12.5, "label": "L1"},
                                 {"R": -44.64, "t": 2.5, "n": "SF2", "label": "L2"},
                                 {"R": -129.94, "t": None, "n": 1.0}], stop="L1", object_mm=150.0, field=(0.0, 0.0))


@pytest.mark.parametrize("tilt,thick,t", [(30.0, 3.0, 30.0), (20.0, 1.0, 5.0)])
def test_re_placing_folded_names_never_adds_overlaps(tilt, thick, t):
    # PC-066 L-1: 板の傾き 30°(と 20°・厚さ 1・間隔 5)で、置き直しが前の自動配置に無かった重なりを作っていた
    s = _epi(tilt, thick, t)
    raw = OD.noncoaxial_drawing(s, declutter=False)
    plain = OD._drawing_declutter(raw, on_fail="keep")
    d = OD.noncoaxial_drawing(s)
    assert d["meta"]["declutter"]["unplaced"] == []
    assert len(_label_issues(d)) <= len(_label_issues(plain))
    assert _label_issues(d) == []


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
def test_re_placed_folded_names_are_not_inside_the_ray_bundle(rot):
    # PC-066 L-3: S5(と回した図の L1)が光線の束の中に置かれ、引き出し線が周辺光線を横切っていた
    d = OD.noncoaxial_drawing(R3.noncoaxial_example("epi_beamsplitter"), rotate_deg=rot)
    bundles = OD._ray_bundles(d["entities"])
    assert bundles
    for e in d["entities"]:
        if e["type"] == "text" and e["tag"] == "label:surface":
            assert not OD._in_bundle(OD._text_box(e), bundles), (rot, e["text"])
    if rot == 0:                                # 横向きの図では、どの引き出し線も光線を横切らない
        rays = [(a, b) for e in d["entities"] if str(e.get("layer", "")).startswith("RAY") for a, b in OD._segments(e)]
        assert rays
        for e in d["entities"]:
            if str(e.get("tag", "")).startswith("leader:"):
                (a, b) = e["points"]
                assert not any(OD._segs_cross(a, b, c, f) for c, f in rays), e["tag"]


def _find_font(filename):
    """フォントのファイルを探す(matplotlib に同梱の物、Linux・macOS・Windows のフォントの置き場所)。無ければ None。"""
    import glob
    dirs = []
    try:
        import matplotlib
        dirs.append(os.path.join(matplotlib.get_data_path(), "fonts", "ttf"))
    except Exception:
        pass
    home = os.path.expanduser("~")
    dirs += ["/usr/share/fonts", "/usr/local/share/fonts", os.path.join(home, ".fonts"),
             os.path.join(home, ".local", "share", "fonts"), "/Library/Fonts", os.path.join(home, "Library", "Fonts"),
             os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
             os.path.join(os.environ.get("LOCALAPPDATA", home), "Microsoft", "Windows", "Fonts")]
    for d in dirs:
        if os.path.isfile(os.path.join(d, filename)):
            return os.path.join(d, filename)
        hits = glob.glob(os.path.join(d, "**", filename), recursive=True)
        if hits:
            return hits[0]
    return None


def _drawn_width_em(title, mono, sans):
    """題を描いた時の幅(em): 等幅のフォントが持つ字はその字送り、持たない字は字送りの広い方のフォントの字送り。"""
    from PIL import Image, ImageDraw

    def glyph(ch):
        img = Image.new("L", (3 * mono.size, 2 * mono.size))
        ImageDraw.Draw(img).text((mono.size // 2, mono.size // 4), ch, font=mono, fill=255)
        return img.tobytes()
    missing = glyph("\uffff")
    w = 0.0
    for ch in title:
        has = glyph(ch) != missing
        w += mono.getlength(ch) if has else max(mono.getlength(ch), sans.getlength(ch))
    return w / mono.size


@pytest.mark.parametrize("title", ["FRONT POSITIVE ELEMENT OF THE COOKE TRIPLET, PROTOTYPE LOT 2026-12",
                                   "\u03a9\u00b1\u00b0\u00d7\u2192" * 20, "\u2300\u2205\u221e\u2248\u2260" * 20])
def test_a_shrunk_title_fits_with_the_real_font_advance(title):
    # PC-066 L-4: 等幅の見積もりだけで縮めると、描いた題が枠に届いた(66 字で 0.06 mm、記号 100 字で 2.09 mm)
    ImageFont = pytest.importorskip("PIL.ImageFont")
    mono, sans = _find_font("DejaVuSansMono.ttf"), _find_font("DejaVuSans.ttf")
    if not (mono and sans):
        pytest.skip("DejaVu fonts not found")
    mono, sans = ImageFont.truetype(mono, 100), ImageFont.truetype(sans, 100)
    d = OD.lens_element_drawing(_cooke(), element=0, title=title)
    name = _name_entity(d)
    frame = next(e for e in d["entities"] if e.get("tag") == "titleblock")
    right = max(p[0] for p in frame["points"])
    # 等幅のフォントに無い字は別のフォントで描かれ得るので、その字は等幅と字送りの広い方で測り、dpi 100 の
    # 1 画素(紙の 0.254 mm)の丸めを足しても枠に収まること
    width = _drawn_width_em(title, mono, sans) * name["height"] / OD.CAP_EM
    px = 25.4 / 100.0 / d["scale"]
    assert name["at"][0] + width + px <= right + 1e-9


@pytest.mark.parametrize("letters", ["\u03b1\u03b2\u03b3\u03b4\u0394\u03a3\u03a9\u03bb",      # ギリシャ文字
                                     "\u0416\u0428\u0449\u044e\u0431\u0434\u042f\u0444",      # キリル文字
                                     "\u00e9\u00e8\u00fc\u00f1\u00e7\u00e5\u00f8\u00df",      # アクセントつき
                                     "\uff76\uff9e\uff7d\uff83\uff70\uff8c\uff9f\uff9b"])     # 半角カナ
def test_a_title_of_half_width_letters_is_estimated_like_latin(letters):
    # PC-068 FOLDED-4: 全角と同じ 1 em と見ていたので、収まる題が最大 40 % ほど小さくなっていた
    for n in (8, 24, 64):
        h_latin = _name_entity(OD.lens_element_drawing(_cooke(), element=0, title="A" * (8 * (n // 8))))["height"]
        h = _name_entity(OD.lens_element_drawing(_cooke(), element=0, title=letters * (n // 8)))["height"]
        assert h == pytest.approx(h_latin), (n, h, h_latin)
    for ch in "\u5186\u3042\uff21":                      # 全角は 1 em のまま
        assert OD._title_em(ch) == 1.0


# ---- 折り返した系の名前(PC-068) ----

def test_names_that_were_re_placed_stay_when_another_name_cannot_be():
    # PC-068 FOLDED-1: 置き直せない名前が 1 つあると置き直し全体を捨て、回した図で名前が寸法の数字に重なった
    a = _text((20.0, 50.0), "AAAA", tag="label:surface")
    b = _text((22.0, 50.0), "BBBB", tag="label:surface")
    d = _drawing([a, b])
    anchors = [{"index": 0, "point": [20.0, 40.0], "home": [20.0, 50.0]},
               {"index": 1, "point": [22.0, 40.0], "home": [500.0, 500.0]}]     # B の置き場所は図の外だけ
    out = OD._drawing_declutter(d, on_fail="keep", anchors=anchors)
    assert out["entities"][0]["at"] == [20.0, 50.0]       # A は置き直した位置(ふつうの位置)のまま
    assert out["entities"][1]["at"] != [22.0, 50.0]       # B は普通のずらし方で動く
    assert not out["meta"]["declutter"]["unplaced"]
    assert not [i for i in OD._drawing_overlaps(out)["issues"] if i["kind"] == "text_overlap"]


def test_the_tilted_plate_turned_on_its_side_places_every_name():
    # PC-068 FOLDED-2: P:front が寸法の数字 'H 119.25' に重なっていた(面が横向きで、引き出し線を引く
    # 「もう一方の端」が同じ端になっていた)
    d = OD.noncoaxial_drawing(R3.noncoaxial_example("tilted_plate"), rotate_deg=90, scale=0.5, view="zx")
    assert not d["meta"]["declutter"]["unplaced"]
    assert not [i for i in OD._drawing_overlaps(d)["issues"]
                if "label:surface" in (i["tag"], i["other_tag"])]


@pytest.mark.parametrize("example,rot,scale,view", [("coaxial_doublet", 180, 0.5, "yz"),
                                                    ("coaxial_doublet", 180, 0.5, "zx"),
                                                    ("epi_beamsplitter", 90, None, "yz"),
                                                    ("scheimpflug", 270, None, "yz")])
def test_leaders_of_re_placed_names_do_not_cross(example, rot, scale, view):
    # PC-068 FOLDED-3: 置き直した名前の引き出し線どうしが交わっていた(回した図で、左の名前が右の面を指す)
    d = OD.noncoaxial_drawing(R3.noncoaxial_example(example), rotate_deg=rot, scale=scale, view=view)
    lead = [e["points"] for e in d["entities"] if str(e.get("tag", "")).startswith("leader:")]
    assert lead
    for i, (a, b) in enumerate(lead):
        for c, f in lead[i + 1:]:
            assert not OD._segs_cross(a, b, c, f), (a, b, c, f)


# ---- 寸法の数字(PC-067) ----

def _setup_bar(radius, height, wd):
    sensor = OS.sensor_spec(pixel_um=3.45, resolution=(1024, 768))
    lens = OS.lens_spec(focal_mm=25.0, f_number=4.0, working_distance_mm=wd)
    return OS.vision_layout(sensor, lens, [OS.light_spec("bar", radius_mm=radius, height_mm=height, n=12)])


def test_a_dimension_text_blocked_on_the_first_pass_is_placed_on_the_second():
    # PC-067 F1: 1 回の走査が順に依存し、後の数字がまだ動いていない位置を相手に「置けない」と決めていた
    d = OD.vision_setup_drawing(_setup_bar(30.0, 20.0, 60.0))
    o = OD._drawing_declutter(d, tags=("dim:",))               # 既定の on_fail="raise" で例外にならない
    assert not o["meta"]["declutter"]["unplaced"]


@pytest.mark.parametrize("radius,height,wd", [(60.0, 40.0, 200.0), (30.0, 20.0, 60.0), (90.0, 80.0, 120.0)])
def test_an_angle_text_moved_off_its_arc_has_no_other_line_between_or_is_linked(radius, height, wd):
    # PC-067 F2: 弧から外へ離した角度の数字と弧の間に H・WD の寸法線が入り、ほかの寸法の値に見えた
    d = OD.vision_setup_drawing(_setup_bar(radius, height, wd))
    o = OD._drawing_declutter(d, tags=("dim:",), on_fail="keep")
    segs = [(a, b) for e in o["entities"] if e["type"] != "text" and e.get("tag") != "frame"
            and not str(e.get("tag", "")).startswith("leader:") for a, b in OD._segments(e)]
    for m in o["meta"]["declutter"]["moved"]:
        arc = [e for e in o["entities"] if e.get("tag") == m["tag"] and e["type"] == "arc"]
        if not arc:
            continue
        te = next(e for e in o["entities"] if e["type"] == "text" and e.get("tag") == m["tag"])
        if OD._off_arc_blocked(OD._text_box(te), arc[0], segs, te["height"]):
            assert m["leader"] is not None, m["text"]
            c = np.asarray(arc[0]["center"])
            assert np.linalg.norm(np.asarray(m["leader"][0]) - c) == pytest.approx(arc[0]["r"])


@pytest.mark.parametrize("title", ["\u2300\u2205\u221e\u2248\u2260" * 13, "\u221a\u2211\u222b\u2202\u2206\u2192\u2190\u2191\u22a5" * 7])
def test_a_title_of_symbols_the_monospace_font_has_is_not_shrunk_more_than_letters(title):
    # R102_FOLDED-5 (a): 等幅のフォントにある記号は 0.6 em で描かれるのに 1 em と見て、収まる題を縮めすぎた
    h = _name_entity(OD.lens_element_drawing(_cooke(), element=0, title=title))["height"]
    h_latin = _name_entity(OD.lens_element_drawing(_cooke(), element=0, title="A" * len(title)))["height"]
    assert h == pytest.approx(h_latin)


def test_a_title_drawn_in_a_fallback_font_is_estimated_with_its_wider_letters():
    # R102_FOLDED-5 (b): 題全体が和文などの別のフォントで描かれる時、幅の広い英大文字を 0.6 em と見て、
    # 'WIDE MIRROR WINDOW MMWW ' の 63 字 + 1 字の漢字が枠から 11〜15 mm はみ出した
    for ch, least in (("W", 0.944), ("M", 0.833), ("m", 0.974), ("i", 0.5)):
        assert OD._title_em(ch, mono=False) >= least
    assert OD._title_em("W", mono=True) == pytest.approx(0.6)
    title = ("WIDE MIRROR WINDOW MMWW " * 3)[:63] + "\u56f3"
    d = OD.lens_element_drawing(_cooke(), element=0, title=title)
    name = _name_entity(d)
    frame = next(e for e in d["entities"] if e.get("tag") == "titleblock")
    right = max(p[0] for p in frame["points"])
    ImageFont = pytest.importorskip("PIL.ImageFont")
    found = [p for p in (_find_font(f) for f in ("meiryo.ttc", "YuGothM.ttc", "msgothic.ttc", "NotoSansCJK-Regular.ttc",
                                                  "ipagp.ttf", "ipag.ttf", "wqy-zenhei.ttc")) if p]
    if not found:
        pytest.skip("no CJK font found")
    assert found
    for path in found:
        f = ImageFont.truetype(path, 100)
        l, t, r, b = f.getbbox("H")
        width = f.getlength(title) / (b - t) * name["height"]        # 字の高さ = 大文字の高さ
        assert name["at"][0] + width <= right + 1e-9, path


@pytest.mark.parametrize("scale", [1.5, 2.0])
def test_a_leader_does_not_run_along_the_edge_of_a_part(scale):
    # R102_FOLDED-4: 板を立てた図で、P:back の引き出し線の 84〜88 % が板の縁の上にあり、名前が前の面を指して見えた
    d = OD.noncoaxial_drawing(R3.noncoaxial_example("tilted_plate"), rotate_deg=270, scale=scale, view="zx")
    solid = [(a, b) for e in d["entities"] if e["type"] != "text" and e.get("layer") in ("PART", "OUTLINE")
             for a, b in OD._segments(e)]
    leaders = [e for e in d["entities"] if str(e.get("tag", "")).startswith("leader:")]
    assert leaders
    for e in leaders:
        a, b = e["points"][0], e["points"][-1]
        length = float(np.hypot(b[0] - a[0], b[1] - a[1]))
        assert OD._leader_along((a, b), solid, 0.3) < 0.5 * length, e["points"]
