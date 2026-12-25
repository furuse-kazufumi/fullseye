"""Review 084 of lens_file_drawing: an angle field with a finite object in a folded file.

The folded drawing (raytrace3d) takes a finite object's field as the object point in mm, and the reader gives the
file's angle field in degrees, so a 3 deg field 200 mm away was drawn as a 3 mm object point (a chief ray of
-0.86 deg). Now the object point is the one whose chief ray, aimed at the stop centre, leaves at the file's angle.
"""
import math
import os

import numpy as np
import pytest

import lensfiledraw as L

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "lensfile")

FOLD45 = """VERS 0
MODE SEQ
NAME fold45
UNIT MM X W X CM MR CPMM
FLOA
FTYP 0 0 2 1 0 0 0
XFLN 0 0
YFLN 0 3
WAVM 1 0.55 1
SURF 0
  TYPE STANDARD
  CURV 0.0
  DISZ 200
SURF 1
  STOP
  TYPE STANDARD
  CURV 0.016666666666666666
  DISZ 5.0
  GLAS ___BLANK 1 0 1.5168 64.17 0 0 0 0 0 0
  DIAM 5.0 0 0 0 1 ""
SURF 2
  TYPE STANDARD
  CURV 0.0
  DISZ 20.0
SURF 3
  TYPE COORDBRK
  PARM 1 0
  PARM 2 0
  PARM 3 45.0
  PARM 4 0
  PARM 5 0
  PARM 6 0
  DISZ 0.0
SURF 4
  TYPE STANDARD
  CURV 0.0
  DISZ 0
  GLAS MIRROR 0 0 1.5 40 0 0 0 0 0 0
  DIAM 12.0 0 0 0 1 ""
SURF 5
  TYPE COORDBRK
  PARM 1 0
  PARM 2 0
  PARM 3 45.0
  PARM 4 0
  PARM 5 0
  PARM 6 0
  DISZ -60.0
SURF 6
  TYPE STANDARD
  CURV 0.0
  DISZ 0.0
"""

# the same fold with the stop behind the lens, so the lens bends the chief ray before the stop
FOLD45_STOP_BEHIND = (FOLD45.replace("SURF 1\n  STOP\n", "SURF 1\n")
                      .replace("SURF 2\n  TYPE STANDARD\n  CURV 0.0\n  DISZ 20.0",
                               'SURF 2\n  STOP\n  TYPE STANDARD\n  CURV 0.0\n  DISZ 20.0\n  DIAM 3.0 0 0 0 1 ""')
                      .replace("XFLN 0 0\nYFLN 0 3", "XFLN 0 1\nYFLN 0 3"))


def _chief_slopes(r, field_index):
    """Slopes of the drawn chief ray in object space: from the object point to the first point drawn."""
    fx, fy = r["fields"][field_index]["drawn"]
    obj = np.array([fx, fy, -r["system"]["object_mm"]])
    for ray in r["drawing"]["values"]["rays"]:
        if ray["field_index"] == field_index and ray["pupil"] == 0.0:
            d = np.asarray(ray["points"][0], float) - obj
            return d[0] / d[2], d[1] / d[2]
    raise AssertionError("no chief ray for field %d" % field_index)


def test_a_folded_file_draws_the_angle_field_at_its_angle():
    r = L.lens_file_drawing(FOLD45)
    assert len(r["fields"]) > 0
    assert r["noncoaxial"] is True
    sx, sy = _chief_slopes(r, 1)
    assert sx == pytest.approx(0.0, abs=1e-12)
    assert sy == pytest.approx(math.tan(math.radians(3.0)), rel=1e-9)
    assert r["fields"][1]["drawn"][1] == pytest.approx(-200.0 * math.tan(math.radians(3.0)), rel=1e-9)
    assert any("ANGLE (0, 3) DEG WITH THE OBJECT AT 200 mm" in n for n in r["notes"])


def test_lenses_before_the_stop_count():
    r = L.lens_file_drawing(FOLD45_STOP_BEHIND)
    sx, sy = _chief_slopes(r, 1)
    assert sx == pytest.approx(math.tan(math.radians(1.0)), rel=1e-9)
    assert sy == pytest.approx(math.tan(math.radians(3.0)), rel=1e-9)
    assert r["fields"][1]["drawn"][1] != pytest.approx(-200.0 * math.tan(math.radians(3.0)), rel=1e-3)


def test_a_folded_file_with_the_object_at_infinity_is_as_before():
    r = L.lens_file_drawing(os.path.join(DATA, "cb_fold_two_axis.zmx"))
    assert len(r["fields"]) > 0
    assert [f["drawn"] for f in r["fields"]] == [(f["x"], f["y"]) for f in r["fields"]]
    assert not any("IS DRAWN AS OBJECT POINT" in n for n in r["notes"])
