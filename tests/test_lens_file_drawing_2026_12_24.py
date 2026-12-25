""".zmx のファイルから図まで 1 回で出す op(lensfiledraw.lens_file_drawing)。

図は、同じ系と視野で optdraw の op が描く物と同じ(下に書く注記を除く)。読めない物は断り、近似した物と図が
使わなかった物は、図の下と結果の notes の両方に書く。
"""
import os

import numpy as np
import pytest

import lensfile as LF
import lensfiledraw as Z
import optdraw as OD

D = os.path.join(os.path.dirname(__file__), "data", "lensfile")
TRIPLET = os.path.join(D, "triplet_const.zmx")


def _text():
    with open(TRIPLET, encoding="ascii") as fh:
        return fh.read()


def _strip_notes(d):
    """The drawing without the lines this op adds (and the frame those lines grew)."""
    return [e for e in d["entities"] if e.get("tag") not in ("note:lens_file", "frame")]


def _ray_layers(d):
    return {e["layer"] for e in d["entities"] if e["layer"].startswith("RAY_F")}


@pytest.mark.parametrize("name", sorted(f for f in os.listdir(D) if f.endswith(".zmx")))
def test_every_sample_is_drawn_as_the_drawing_op_draws_it(name):
    path = os.path.join(D, name)
    r = Z.lens_file_drawing(path)
    p = LF.lens_file_read(path)
    s = LF.lens_file_system(p)
    used = [f["field"] for f in p["fields"]]
    if p["noncoaxial"]:
        ref = OD.noncoaxial_drawing(s, fields=used, title=p["name"])
        assert r["drawing_op"] == "noncoaxial_drawing"
    else:
        ref = OD.lens_section_drawing(s, fields=used, title=p["name"])
        assert r["drawing_op"] == "lens_section_drawing"
    assert _strip_notes(r["drawing"]) == _strip_notes(ref)
    assert len(_ray_layers(r["drawing"])) == len(p["fields"])        # every field of the file, one colour each
    assert [f["index"] for f in r["fields"]] == list(range(len(p["fields"])))
    assert OD.dxf_entities(OD.drawing_dxf(r["drawing"]))                 # the notes are DXF-safe


@pytest.mark.parametrize("enc", ["utf-16", "utf-16-le", "utf-16-be", "utf-8"])
def test_the_encodings_give_the_same_drawing(enc):
    ref = Z.lens_file_drawing(TRIPLET)["drawing"]
    r = Z.lens_file_drawing(_text().encode(enc))
    assert _strip_notes(r["drawing"]) == _strip_notes(ref)
    assert r["encoding"].startswith(enc)


@pytest.mark.parametrize("ext", [".zar", ".zos"])
def test_undocumented_formats_are_refused_with_what_to_do(tmp_path, ext):
    f = tmp_path / ("lens" + ext)
    f.write_bytes(b"\x00\x01\x02")
    with pytest.raises(ValueError, match="not publicly documented.*save the lens as a .zmx"):
        Z.lens_file_drawing(str(f))


def test_a_zar_archive_given_as_bytes_is_refused_by_the_reader():
    with pytest.raises(ValueError, match="zar archive"):
        Z.lens_file_drawing(b"\xea\x00" + b"\x00" * 64)


def _seven_fields():
    t = _text().replace("FTYP 0 0 3 3", "FTYP 0 0 7 3")
    return t.replace("YFLN 0 14 20 0 0 0 0", "YFLN 0 3 6 9 12 16 20")


def test_more_fields_than_a_drawing_shows_are_refused_unless_picked():
    with pytest.raises(ValueError, match="7 fields.*at most 6.*fields="):
        Z.lens_file_drawing(_seven_fields())
    r = Z.lens_file_drawing(_seven_fields(), fields=[0, 3, 6])
    assert [f["drawn"] for f in r["fields"]] == [0.0, 9.0, 20.0]
    assert len(_ray_layers(r["drawing"])) == 3


def test_reader_notes_are_written_under_the_drawing_and_in_the_result():
    r = Z.lens_file_drawing(os.path.join(D, "cb_three_mirrors.zmx"))
    assert len(r["notes"]) > 0
    p = LF.lens_file_read(os.path.join(D, "cb_three_mirrors.zmx"))
    assert [n for n in r["notes"] if n.startswith("READER: ")] == ["READER: " + n for n in p["report"]["notes"]]
    assert any(n.startswith("THE LAYOUT IS NOT IN THE YZ PLANE") for n in r["notes"])
    drawn = " ".join(e["text"].strip() for e in r["drawing"]["entities"] if e.get("tag") == "note:lens_file")
    for n in r["notes"]:
        assert " ".join(n.split()) in " ".join(drawn.split())
    fx0, fy0, fx1, fy1 = r["drawing"]["frame"]
    for e in r["drawing"]["entities"]:
        if e.get("tag") == "note:lens_file":
            assert fy0 < e["at"][1] < fy1                                    # inside the frame


def test_what_the_drawing_does_not_apply_is_said():
    t = _text().replace("XFLN 0 0 0", "XFLN 0 0 3").replace("FWGN", "VDYN 0 0.2 0 0 0 0 0 0 0 0 0 0\nFWGN", 1)
    r = Z.lens_file_drawing(t)
    assert len(r["notes"]) > 0
    assert any("FIELD 3 (x 3, y 20)" in n for n in r["notes"])
    assert any("VIGNETTING" in n for n in r["notes"])
    radial = np.degrees(np.arctan(np.hypot(np.tan(np.radians(3.0)), np.tan(np.radians(20.0)))))
    assert r["fields"][2]["drawn"] == pytest.approx(radial, rel=1e-12)


def test_an_approximate_read_is_marked_on_the_drawing():
    t = _text().replace("GLAS ___BLANK 1 0 1.62041 0 0 0 0 0 0 0", "GLAS NOSUCHGLASS 0 0 1.62041 60.3 0 0 0 0 0 0", 1)
    with pytest.raises(ValueError):
        Z.lens_file_drawing(t)
    r = Z.lens_file_drawing(t, allow_partial=True)
    assert len(r["notes"]) > 0
    assert r["approximate"] and r["notes"][0].startswith("APPROXIMATE READ")
    assert any(e["text"].startswith("APPROXIMATE READ") for e in r["drawing"]["entities"]
               if e.get("tag") == "note:lens_file")


def test_a_name_a_dxf_cannot_hold_is_left_off_and_said():
    t = _text().replace("NAME Cooke triplet f/5 (constant indices)", "NAME トリプレット")
    r = Z.lens_file_drawing(t, format="dxf")
    assert len(r["notes"]) > 0
    assert r["name"] == "トリプレット"
    assert any("NOT ASCII" in n for n in r["notes"])
    assert "トリプレット" not in r["text"]


def test_outputs_and_files(tmp_path):
    r = Z.lens_file_drawing(TRIPLET, format="svg", path=str(tmp_path / "t.dxf"))
    assert r["text"].lstrip().startswith("<")
    assert (tmp_path / "t.dxf").read_text(encoding="ascii").startswith("  0\nSECTION")
    r = Z.lens_file_drawing(TRIPLET, path=str(tmp_path / "t.svg"))
    assert "text" not in r and OD.svg_entities((tmp_path / "t.svg").read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="path must end in"):
        Z.lens_file_drawing(TRIPLET, path=str(tmp_path / "t.pdf"))


def test_png_file(tmp_path):
    pytest.importorskip("matplotlib")
    r = Z.lens_file_drawing(TRIPLET, path=str(tmp_path / "t.png"), dpi=50)
    assert (tmp_path / "t.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and r["path"].endswith("t.png")


def test_png_bytes_are_a_valid_png():
    import zlib
    img = np.zeros((3, 4, 3), np.uint8)
    img[1, 2] = (10, 20, 30)
    b = Z._png_bytes(img)
    assert b[:8] == b"\x89PNG\r\n\x1a\n" and b[12:16] == b"IHDR"
    n = int.from_bytes(b[33:37], "big")
    raw = zlib.decompress(b[41:41 + n])
    rows = np.frombuffer(raw, np.uint8).reshape(3, 1 + 4 * 3)
    assert (rows[:, 0] == 0).all() and tuple(rows[1, 1 + 2 * 3:1 + 3 * 3]) == (10, 20, 30)


def test_element_drawing():
    r = Z.lens_file_drawing(TRIPLET, kind="element", element=1)
    p = LF.lens_file_read(TRIPLET)
    ref = OD.lens_element_drawing(LF.lens_file_system(p), element=1, title=p["name"] + " - element 2")
    assert r["drawing_op"] == "lens_element_drawing" and r["fields"] == []
    assert _strip_notes(r["drawing"]) == _strip_notes(ref)
    with pytest.raises(ValueError, match="coordinate breaks"):
        Z.lens_file_drawing(os.path.join(D, "cb_fold_two_axis.zmx"), kind="element")


@pytest.mark.parametrize("kw, msg", [
    ({"kind": "3d"}, "kind must be"), ({"format": "png"}, "format must be"), ({"fields": [0, 0]}, "twice"),
    ({"fields": [3]}, "0..2"), ({"wavelength_index": 3}, "0..2"), ({"configuration": 1}, "0..0"),
    ({"view": "zx"}, "folded system"), ({"fields": "all"}, "list of 0-based"),
])
def test_arguments_are_checked(kw, msg):
    with pytest.raises(ValueError, match=msg):
        Z.lens_file_drawing(TRIPLET, **kw)


def test_the_wavelength_and_the_folded_view_are_passed_on():
    assert Z.lens_file_drawing(TRIPLET, wavelength_index=0)["wavelength_um"] == pytest.approx(0.48613)
    path = os.path.join(D, "cb_fold_two_axis.zmx")
    r = Z.lens_file_drawing(path, view="zx")
    p = LF.lens_file_read(path)
    ref = OD.noncoaxial_drawing(LF.lens_file_system(p), fields=[f["field"] for f in p["fields"]], view="zx",
                                title=p["name"])
    assert _strip_notes(r["drawing"]) == _strip_notes(ref)


@pytest.mark.parametrize("name, view, out", [("cb_off_axis_parabola.zmx", "yz", False),
                                             ("cb_off_axis_parabola.zmx", "zx", True),
                                             ("cb_fold_two_axis.zmx", "yz", True)])
def test_a_folded_layout_that_leaves_the_plane_is_said(name, view, out):
    r = Z.lens_file_drawing(os.path.join(D, name), view=view)
    said = [n for n in r["notes"] if n.startswith("THE LAYOUT IS NOT IN THE")]
    assert bool(said) == out
    if out:
        v = r["drawing"]["values"]
        pts = np.array([q["vertex"] for q in v["surfaces"]] + [v["image_center"]])
        spread = np.ptp(pts[:, 0 if view == "yz" else 1])
        assert "SPREAD %.3g mm" % spread in said[0]
