"""Review 078 of the drawings behind lens_file_drawing: image height of the largest field, mirrors over their
footprint."""
import os

import numpy as np

import lensfile as LF
import optdraw as OD

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "lensfile")


def _system(name):
    p = LF.lens_file_read(os.path.join(DATA, name))
    return p, LF.lens_file_system(p)


def _imh(d):
    return [e["text"] for e in d["entities"] if e["type"] == "text" and e["text"].startswith("IMH ")]


def test_the_image_height_is_that_of_the_largest_field_in_any_order():
    """Missed in review 078: IMH was the last field's, so (20, 14) printed the 14 degree height and (20, 14, 0) none."""
    _, s = _system("triplet_const.zmx")
    ref = OD.lens_section_drawing(s, fields=[0, 14, 20])
    for order in ([20, 14], [20, 14, 0], [0, 20, 14]):
        d = OD.lens_section_drawing(s, fields=order)
        assert _imh(d) == _imh(ref) and d["values"]["image_height"] == ref["values"]["image_height"], order
    assert ref["values"]["image_height"] is not None


def _length(d, tag):
    P = [np.asarray(e["points"], float) for e in d["entities"] if e["type"] == "polyline" and e.get("tag") == tag][0]
    return float(np.hypot(*(P[-1] - P[0])))


def test_a_mirror_without_an_aperture_is_drawn_over_its_footprint():
    """R120_LENSDRAW-4: the off-axis parabola's mirror was drawn 84 mm long for a beam a few mm wide around a point
    42 mm from the vertex, and the H dimension grew with it."""
    p, s = _system("cb_off_axis_parabola.zmx")
    d = OD.noncoaxial_drawing(s, fields=[f["field"] for f in p["fields"]])
    assert _length(d, "surface:2") < 30.0
    h = [e["text"] for e in d["entities"] if e["type"] == "text" and e["text"].startswith("H ")]
    assert h and float(h[0][2:]) < 70.0
