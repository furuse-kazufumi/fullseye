"""optdraw.drawing_overlaps: 図の重なり(文字どうし・文字と線・枠の外)を表で返す検査(2026-12-23)。

★なぜ: 断面図・折り返した系・設置図・製作図で、名前どうしが重なって読めない(「BS:front」と「L2」)、
題名が表題欄からはみ出す、寸法の文字が線を横切る、が例外にならずに出ていた。描いた後の画素からは
「重なり」を判定できないので、図の dict の座標から描く前に見つける。

例の図の試験は**歯止め**: 今ある重なりの一覧(_KNOWN)より増えたら落ちる。重なりを直したら、その行を
_KNOWN から消す(消し忘れると、直したことが記録に残らない)。
"""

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
    return sorted((i["kind"], i["tag"], i["other_tag"]) for i in OD.drawing_overlaps(d, **kw)["issues"])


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
    OD.drawing_overlaps(d)
    assert repr(d) == before
    with pytest.raises(ValueError):
        OD.drawing_overlaps({"kind": "other"})
    with pytest.raises(ValueError):
        OD.drawing_overlaps(d, text_gap=-1.0)
    with pytest.raises(ValueError):
        OD.drawing_overlaps(d, line_clear=float("nan"))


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
    "section_singlet": lambda: OD.lens_section_drawing(RT.example_system("singlet")),
    "section_doublet": lambda: OD.lens_section_drawing(RT.example_system("doublet")),
    "section_cooke": lambda: OD.lens_section_drawing(_cooke(), rays=5),
    "element_cooke0": lambda: OD.lens_element_drawing(_cooke(), element=0),
    "element_long_title": lambda: OD.lens_element_drawing(
        _cooke(), element=0, title="FRONT POSITIVE ELEMENT OF THE COOKE TRIPLET, PROTOTYPE LOT 2026-12"),
    "folded_epi": lambda: OD.noncoaxial_drawing(R3.noncoaxial_example("epi_beamsplitter")),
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
    'element_long_title': {
        ('text_crosses_line', 'titleblock:name', 'titleblock'),
    },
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
    got = {(i["kind"], i["tag"], i["other_tag"] or "") for i in OD.drawing_overlaps(CASES[name]())["issues"]}
    new = sorted(got - _KNOWN[name])
    assert not new, "new overlaps in %s: %r" % (name, new)
    gone = sorted(_KNOWN[name] - got)
    assert not gone, "overlaps fixed in %s — remove them from _KNOWN: %r" % (name, gone)


def test_the_known_label_collision_is_found():
    r = OD.drawing_overlaps(CASES["folded_epi"]())
    pairs = {(i["text"], i["other_text"]) for i in r["issues"] if i["kind"] == "text_overlap"}
    assert pairs == {("BS:front", "L2"), ("BS:back", "S5")}
    assert r["counts"]["text_overlap"] == 2
