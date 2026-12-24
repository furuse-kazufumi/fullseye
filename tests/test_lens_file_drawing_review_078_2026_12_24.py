"""Review 078 of lens_file_drawing: notes inside the frame, signed fields, size limits."""
import os

import pytest

import lensfiledraw as L
import optdraw as OD

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "lensfile")


def _text(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as fh:
        return fh.read()


@pytest.mark.parametrize("name", ["cb_fold_two_axis.zmx", "cb_three_mirrors.zmx", "cb_tilted_plate.zmx"])
def test_every_note_line_fits_in_the_frame(name):
    """R120_LENSDRAW-1: the note lines ran up to 10 mm past the frame and were cut off in the PNG."""
    d = L.lens_file_drawing(os.path.join(DATA, name))["drawing"]
    fx0, fy0, fx1, fy1 = d["frame"]
    notes = [e for e in d["entities"] if e.get("tag") == "note:lens_file"]
    assert notes
    for e in notes:
        assert e["at"][0] + OD.CHAR_W * e["height"] * len(e["text"]) <= fx1 + 1e-9, e["text"]


def test_a_field_below_the_axis_is_drawn_below_it():
    """R120_LENSDRAW-2: +10 and -10 were both drawn at +10, so one bundle hid the other."""
    r = L.lens_file_drawing(_text("triplet_catalog.zmx").replace("YFLN 0 14 20 0", "YFLN 0 10 -10 20"))
    assert [f["drawn"] for f in r["fields"]] == [0.0, 10.0, -10.0]
    pts = {e["tag"]: e["points"] for e in r["drawing"]["entities"] if str(e.get("tag", "")).startswith("ray:")}
    assert pts["ray:1:1"] != pts["ray:2:1"]


def test_too_many_surfaces_are_refused_before_reading():
    """R120_LENSDRAW-3: 100000 surfaces ran past a 60 s watchdog."""
    t = _text("triplet_catalog.zmx")
    head = t[:t.index("SURF 0")]
    body = "".join("SURF %d\n  CURV 0\n  DISZ %s\n%s" % (i, "INFINITY" if i == 0 else "0.01", "  STOP\n" if i == 1 else "")
                   for i in range(L.MAX_SURFACES + 2))
    with pytest.raises(ValueError, match="surfaces"):
        L.lens_file_drawing(head + body)


def test_a_huge_mnum_is_refused_before_reading():
    """Missed in review 078: one 'MNUM 1000000 1' line made the reader build a million systems."""
    with pytest.raises(ValueError, match="MNUM"):
        L.lens_file_drawing(_text("triplet_const.zmx") + "MNUM 1000000 1\n")
