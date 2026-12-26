"""Data, edits, undo, commands, words and files. No Qt."""
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

import fullseye_view_lens_draw as draw
import fullseye_view_lens_trace as tracing
import fullseye_view_lens_words as words
import _lens_tables as T
from fullseye_view_lens_data import LensError
from fullseye_view_lens_model import LensModel, pack, unpack

HERE = Path(words.__file__).resolve().parent / "tests"


def test_the_model_needs_no_qt():
    code = "import sys; sys.path.insert(0, %r); import fullseye_view_lens_model as m; x = m.LensModel(); x.picture('svg'); assert not [n for n in sys.modules if n.startswith('PySide')]" % str(HERE.parent)
    assert subprocess.run([sys.executable, "-W", "ignore", "-c", code]).returncode == 0


# -- wrong input ------------------------------------------------------------------------ #
@pytest.mark.parametrize("value", [
    {"surfaces": []}, {"surfaces": [{"R": math.nan, "t": 1.0, "n": 1.5}]}, {"surfaces": [{"R": 10.0, "t": math.nan, "n": 1.5}]}, {"surfaces": "abc"},
    {"surfaces": [{"R": 10.0, "t": 1.0, "n": "NO-SUCH-GLASS"}]}, {"surfaces": [{"R": 0.0, "t": 1.0, "n": 1.5}]}, {"surfaces": [{"R": 10.0, "t": -1.0, "n": 1.5}]},
    {"surfaces": [{"R": 10.0, "t": 1.0, "n": 1.5}] * 1000}, {"surfaces": [{"R": 10.0, "t": 1.0, "n": 1.5}], "fields": [math.inf]},
    {"surfaces": [{"R": 10.0, "t": 1.0, "n": 1.5}], "wavelengths": []}, np.zeros((0, 5)), np.full((3, 5), np.nan), np.zeros((3, 2)), 5, "no_such_file.zmx", {"surfaces": [None]},
    {"surfaces": [{"R": 1e300, "t": 1e300, "n": 1.5}]}, {"surfaces": [{"R": 10.0, "t": 1.0, "n": 1.5}], "stop": 7}])
def test_wrong_input_gives_a_sentence(value):
    with pytest.raises((ValueError, TypeError, FileNotFoundError)) as info:
        assert LensModel(value).result is None
    assert len(str(info.value)) > 10 and "\n" not in str(info.value).strip()


def test_other_things_are_left_to_the_other_kinds():
    for value in (np.zeros((4, 4)), "picture.png", {"image": np.zeros((4, 4))}, None, 3, [1, 2]):
        assert pack(value) is None


def test_message_survives_json():
    item = pack({**T.GAUSS_1})
    item["meta"] = json.loads(json.dumps(item["meta"], allow_nan=False))
    assert unpack(item).now == LensModel(T.GAUSS_1).now
    assert item["arrays"][0].shape == (12, 5)


@pytest.mark.parametrize("surface, what, value", [(1, "radius", "abc"), (1, "radius", math.nan), (1, "radius", 0), (2, "thickness", -1), (9, "radius", 5), (0, "radius", 5),
                                                  (1, "glass", "XX99"), (4, "diameter", "auto"), (1, "colour", 3), (1, "diameter", 0), (True, "radius", 5)])
def test_wrong_edit_changes_nothing(surface, what, value):
    m = LensModel()
    before = m.now
    with pytest.raises(ValueError):
        m.set(surface, what, value)
    assert m.now is before and not m.can_undo()


# -- edits --------------------------------------------------------------------------------- #
def test_the_original_never_changes():
    given = {"surfaces": [{"R": 50.0, "t": 5.0, "n": 1.5, "ap": 5.0}, {"R": -50.0, "t": None, "n": 1.0}], "stop": 0}
    kept = json.dumps(given)
    m = LensModel(given)
    start = json.dumps(m.start, default=str)
    m.command("set S1 radius 40; set S2 thickness 30; move S2 1; bend S1 4 0.2; object 300")
    assert json.dumps(given) == kept and json.dumps(m.start, default=str) == start and m.changed


def test_undo_redo_reset():
    m = LensModel()
    values = [m.numbers()["focal_length"]]
    for r in (23, 24, 25):
        m.set(1, "radius", r)
        values.append(m.numbers()["focal_length"])
    for v in values[-2::-1]:
        assert m.undo() and m.numbers()["focal_length"] == v
    assert not m.undo() and not m.changed
    for v in values[1:]:
        assert m.redo() and m.numbers()["focal_length"] == v
    assert not m.redo()
    m.reset()
    assert not m.changed and m.undo() and m.numbers()["focal_length"] == values[-1]


def test_difference_from_the_start():
    m = LensModel()
    m.set("S1", "radius", 23)
    assert m.changes() == [("S1", "R", pytest.approx(22.0136, abs=1e-3), 23.0)]
    row = m.values()["rows"][0]
    assert row[2] == "%+.3f" % (m.numbers()["focal_length"] - m.numbers(m.first)["focal_length"])
    assert "S1 radius 22.0136 -> 23" in m.sentence()


def test_moving_keeps_the_neighbours():
    m = LensModel()
    z = m.result.z.copy()
    assert m.move(3, 0.5) == 0.5
    assert m.result.z[2] - z[2] == pytest.approx(0.5)
    assert np.delete(m.result.z, 2) == pytest.approx(np.delete(z, 2))
    rest = m.now["system"]["surfaces"][2]["t"]
    assert 0 < rest and m.move(3, 1000) == pytest.approx(rest)                 # not through the next surface
    assert m.now["system"]["surfaces"][2]["t"] == 0.0


def test_a_drag_is_one_step_and_does_not_drift():
    m = LensModel()
    m.grab("S3", "bend", (float(m.result.z[2]), 3.0))
    for z in np.linspace(0, 0.3, 30):
        m.drag_to(float(m.result.z[2]) + z)
        assert m.result.draft
    m.drag_to(float(m.result.z[2]) + 0.1)
    assert m.drop() and not m.result.draft
    other = LensModel()
    other.bend(3, 3.0, 0.1)
    assert m.now["system"]["surfaces"][2]["R"] == other.now["system"]["surfaces"][2]["R"]
    m.undo()
    assert not m.changed and not m.can_undo()


def test_bend_puts_the_surface_where_the_mouse_is():
    from fullseye_view_lens_result import sag
    m = LensModel()
    s = m.now["system"]["surfaces"][0]
    before = float(sag(s, 5.0))
    m.bend(1, 5.0, 0.2)
    assert float(sag(m.now["system"]["surfaces"][0], 5.0)) == pytest.approx(before + 0.2, abs=1e-5)


def test_cancel_a_drag():
    m = LensModel()
    before = m.now
    m.grab("S3", "move", (0, 0))
    m.drag_to(0.4)
    assert m.changed and m.cancel() and m.now is before and not m.can_undo()


def test_wrong_command_takes_all_of_them_back():
    m = LensModel()
    before = m.now
    with pytest.raises(ValueError, match="S9"):
        m.command("set S1 radius 30; set S9 radius 3")
    assert m.now == before
    for text in ("", ";;", "fly", None, 5, "set S1", "select ray 9 9 9", "stretch -1", "zoom banana"):
        with pytest.raises(ValueError):
            m.command(text)
    assert m.now == before


def test_every_command_of_the_list():
    m = LensModel()
    answer = m.command("set S3 radius -25.5; set S3 thickness 2; set S3 glass N-BK7; set S3 diameter 20; set S3 conic -1; move S3 0.5; bend S3 5 0.1; object 500; "
                       "image auto; image 48; stop S4; fields 0 -30 -60; wavelengths 0.486 0.588; select ray 2 1 21; side image; side object; zoom fit; zoom 1:1; zoom 4; "
                       "stretch 3; stretch 1; colour wavelength; colour field; lost off; lost on; field 2 off; field 2 on; wavelength 1 off; panel spots; select none; undo; redo; numbers")
    assert "object at 500 mm" in answer and "f' = " in answer
    m.command("reset; object inf")
    assert not m.changes()


def test_fields_keep_their_directions_when_the_object_comes_nearer():
    m = LensModel(T.DOUBLET)
    m.set_object(1e5)
    m.set_object("inf")
    assert m.now["fields"] == pytest.approx([0.0, 1.0, 2.0], abs=1e-6)


# -- losses ------------------------------------------------------------------------------------ #
def test_reasons_of_lost_rays():
    m = LensModel(T.REFLECTING)
    got = {why for why, _ in m.result.reasons}
    assert got == {tracing.TOTAL, tracing.CLIPPED}
    m = LensModel({"surfaces": [{"R": 10.0, "t": 30.0, "n": 1.5, "ap": 8.0}, {"R": -4.0, "t": 5.0, "n": 1.0}], "stop": 0, "fields": [0.0, 25.0]})
    assert tracing.MISSED in {why for why, _ in m.result.reasons}
    assert "misses S2" in m.sentence()
    assert np.isfinite(m.result.rays.y).all()                    # a lost ray ends where it was lost


def test_vignetted_rays_do_not_count_in_the_spot():
    wide, narrow = LensModel(T.GAUSS_1), LensModel(T.GAUSS_1)
    narrow.set(12, "diameter", 30)
    assert narrow.result.lost > wide.result.lost
    assert narrow.numbers()["spot_rms"][0] < wide.numbers()["spot_rms"][0]


def test_everything_lost_is_no_crash():
    m = LensModel()
    m.set(1, "diameter", 0.001)
    assert m.result.lost >= 180 and ("no ray" in " ".join(str(o) for o in draw.spots(m, 400, 300)) or m.numbers()["spot_rms"])
    for part in (draw.section, draw.spots, draw.curves):
        part(m, 300, 200)


# -- view, selection ------------------------------------------------------------------------------ #
@pytest.mark.parametrize("size", [(480, 240), (900, 500), (1920, 900)])
def test_equal_scales_and_the_warning(size):
    m = LensModel()
    f = draw.Frame(m, *size)
    (x0, y0), (x1, y1) = f.px(0, 0), f.px(1, 1)
    assert x1 - x0 == pytest.approx(y0 - y1)
    text = [o[3] for o in draw.section(m, *size) if o[0] == "text"]
    assert text
    assert not any("NOT equal" in t for t in text)
    m.set_stretch(3)
    text = [o[3] for o in draw.section(m, *size) if o[0] == "text"]
    assert text and any("NOT equal" in t for t in text)
    f = draw.Frame(m, *size)
    assert f.mm(*f.px(3.0, 2.0)) == pytest.approx((3.0, 2.0))


def test_wheel_keeps_the_point_under_the_mouse():
    m, size = LensModel(), (900, 500)
    before = draw.Frame(m, *size).mm(200, 220)
    for factor in (1.25, 1.25, 0.8, 3.0):
        m.zoom_at(factor, 200, 220, size)
        assert draw.Frame(m, *size).mm(200, 220) == pytest.approx(before)


def test_pick_and_click():
    m, size = LensModel(), (900, 500)
    f = draw.Frame(m, *size)
    x, y = f.px(float(m.result.z[0]), 0.0)
    assert m.click(float(x), float(y) + 1, size) == ("surface", 0)
    points = draw.fans(m.result, f, 2, 1)[15]
    x, y = (points[-1] * 0.4 + points[-2] * 0.6)
    assert ("ray", 2, 1, 15) in m.pick(x, y, size)
    assert m.click(5, 60, size) is None


def test_new_lens_keeps_what_makes_sense():
    a, b = LensModel(), LensModel()
    a.command("select S5; zoom 5; field 2 off; panel spots; stretch 2")
    b.keep_from(a)
    assert b.selection == ("surface", 4) and b.view == a.view and b.hidden_fields == {1} and b.panel == "spots"
    c = LensModel(T.DOUBLET)
    c.keep_from(a)
    assert c.selection is None                                   # there is no S5
    d = LensModel(T.largest())
    d.keep_from(a)
    assert d.view["mode"] == "fit"                               # four times as long: the old part of the drawing would mean nothing


# -- words, files ------------------------------------------------------------------------------------- #
def test_every_word_in_seven_languages():
    assert words.LANGUAGES == ("en", "ja", "zh", "tw", "ko", "de", "fr")
    assert not any(words.REVIEWED[c] for c in words.LANGUAGES[1:])
    for key, row in words.WORDS.items():
        assert len(row) == 6 and all(row), key
        assert all(t.count("%s") == key.count("%s") for t in row), key


def test_every_word_that_is_used_is_in_the_table():
    import re
    used = set()
    for name in ("model", "draw", "pane"):
        text = (HERE.parent / ("fullseye_view_lens_%s.py" % name)).read_text("utf-8")
        used |= set(re.findall(r'"(drag: [^"]+)"', text))
        used |= set(re.findall(r'(?:\bt|self\.t|model\.t|pane\.t)\("([^"]+)"', text))
    assert used and used <= set(words.WORDS), used - set(words.WORDS)


def test_errors_in_the_language_of_the_window():
    m = LensModel(code="de")
    with pytest.raises(LensError) as info:
        m.set(1, "radius", "abc")
    assert "Zahl" in info.value.text("de") and "number" in str(info.value)


@pytest.mark.parametrize("ending", ["png", "svg", "csv", "lens.json", "zmx"])
def test_files(tmp_path, ending):
    m = LensModel(T.GAUSS_1)
    m.set(3, "radius", 38.5)
    path = tmp_path / ("lens." + ending)
    m.save(path, size=(700, 500))
    assert path.stat().st_size > 300 and len(list(tmp_path.iterdir())) == 1
    if ending in ("lens.json", "zmx"):
        again = LensModel(str(path))
        assert again.numbers()["focal_length"] == pytest.approx(m.numbers()["focal_length"], rel=1e-9)
        assert again.now["fields"] == m.now["fields"]
    if ending == "svg":
        import xml.etree.ElementTree as ET
        assert ET.parse(path).getroot().tag.endswith("svg")


def test_the_file_read_is_never_written(tmp_path):
    path = tmp_path / "a.zmx"
    LensModel().save(path)
    before, m = path.read_bytes(), LensModel(str(path))
    m.set(1, "radius", 30)
    with pytest.raises(ValueError, match="original"):
        m.save(path)
    link = tmp_path / "b.zmx"
    if os.name != "nt":
        link.symlink_to(path)
        with pytest.raises(ValueError):
            m.save(link)
    with pytest.raises(ValueError):
        m.save(tmp_path / "x.doc")
    assert path.read_bytes() == before


@pytest.mark.parametrize("what", ["surfaces", "rays", "spots", "curves"])
def test_csv(what):
    lines = LensModel().csv(what).splitlines()
    assert len(lines) > 6 and len({line.count(",") for line in lines}) == 1


def test_pictures_have_no_shapes_from_nowhere():
    for lens in (None, T.GAUSS_1, T.REFLECTING, T.largest()):
        m = LensModel(lens)
        for size in ((480, 360), (1280, 800)):
            for o in draw.report(m, *size):
                if o[0] in ("poly", "rays", "marks"):
                    assert np.isfinite(np.asarray(o[1], float)).all()
                if o[0] == "text":
                    assert math.isfinite(o[1]) and math.isfinite(o[2])


def test_labels_do_not_overlap():
    for lens in (None, T.GAUSS_1, T.largest()):
        m = LensModel(lens)
        for width in (250, 480, 900, 1500):
            m.select_surface(5)
            frame = draw.Frame(m, width, 500)
            names = [(o[1], draw.text_width(o[3], o[5], o[7]), o[3]) for o in draw.section(m, width, 500) if o[0] == "text" and o[2] == frame.names - 10 and o[3].startswith("S")]
            names.sort()
            assert "S5" in [n[2] for n in names]
            assert len(names) >= 2
            assert all(b[0] - a[0] >= (a[1] + b[1]) / 2 - 0.5 for a, b in zip(names, names[1:]))
            assert names[0][0] - names[0][1] / 2 >= -1 and names[-1][0] + names[-1][1] / 2 <= width + 1


def test_as_the_drawing_type_of_the_package_it_looks_the_same():
    import io

    from PIL import Image

    from fullseye_diagram_format import as_drawing
    from fullseye_diagram_model import DiagramModel
    m = LensModel()
    d = as_drawing(m)
    assert sum(e.id.startswith("ray ") for e in d.elements) > 20
    diagram = DiagramModel(d)
    x, y = (round(-v) for v in diagram.bounds[:2])
    other = np.asarray(diagram.picture(1.0, "light").convert("RGB")).astype(int)[y:y + 800, x:x + 1280]
    own = np.asarray(Image.open(io.BytesIO(m.picture("png", scale=1))).convert("RGB")).astype(int)
    assert own.shape == other.shape == (800, 1280, 3)
    assert (np.abs(own - other).max(axis=2) > 90).mean() < 0.02


def test_a_command_never_writes_a_file(tmp_path):
    with pytest.raises(ValueError, match="action save"):
        LensModel().command("save %s" % (tmp_path / "a.zmx"))
    assert not list(tmp_path.iterdir())
    LensModel().save(tmp_path / "a.drawing.json")
    from fullseye_diagram_format import Drawing
    assert Drawing.from_json((tmp_path / "a.drawing.json").read_bytes()).elements
