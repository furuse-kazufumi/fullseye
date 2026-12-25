"""Review 078 of lens_file_drawing (P3): a coaxial file with a mirror, vignetted rays, clear errors."""
import os

import pytest

import lensfiledraw as L

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "lensfile")

COAX_MIRROR = """VERS 190000 0 0
MODE SEQ
NAME COAXMIRROR
UNIT MM X W X CM MR CPMM
ENPD 20
FTYP 0 0 2 1 0 0 0
XFLN 0 0
YFLN 0 2
WAVM 1 0.55 1
SURF 0
  TYPE STANDARD
  CURV 0.0
  DISZ INFINITY
SURF 1
  STOP
  TYPE STANDARD
  CURV 0.0
  DISZ 50
SURF 2
  TYPE STANDARD
  CURV -0.005
  GLAS MIRROR 0 0 1.5 40 0 0 0 0 0 0
  DISZ -100
SURF 3
  TYPE STANDARD
  CURV 0.0
  DISZ 0
"""


def test_a_coaxial_file_with_a_mirror_is_drawn_and_named_as_folded():
    """R120_LENSDRAW-5: drawing_op said lens_section_drawing, and view='zx' was refused."""
    r = L.lens_file_drawing(COAX_MIRROR)
    assert r["noncoaxial"] is False and r["drawing_op"] == "noncoaxial_drawing"
    assert L.lens_file_drawing(COAX_MIRROR, view="zx")["drawing_op"] == "noncoaxial_drawing"


def test_a_coaxial_file_without_a_mirror_still_refuses_zx():
    with pytest.raises(ValueError, match="yz"):
        L.lens_file_drawing(os.path.join(DATA, "triplet_const.zmx"), view="zx")


def test_vignetted_rays_are_named_in_the_notes(monkeypatch):
    """R120_LENSDRAW-6: cb_three_mirrors drew 8 of 9 rays and the notes did not say so.

    R084: whether that file vignettes depends on how the ray tracer aims (a tracer that re-aims the rays brings all
    9 to the image), so the file only checks that the note follows the count, and a drawing that reports lost rays
    checks the wording."""
    r = L.lens_file_drawing(os.path.join(DATA, "cb_three_mirrors.zmx"))
    n = r["drawing"]["values"]["rays_vignetted"]
    noted = [x for x in r["notes"] if "DID NOT REACH THE IMAGE" in x]
    assert noted == ([] if n == 0 else ["%d RAY%s DID NOT REACH THE IMAGE AND %s NOT DRAWN"
                                        % (n, "" if n == 1 else "S", "IS" if n == 1 else "ARE")])

    keep = L.OD.noncoaxial_drawing

    def losing(*args, **kwargs):
        d = keep(*args, **kwargs)
        d["values"]["rays_vignetted"] = 2
        return d

    monkeypatch.setattr(L.OD, "noncoaxial_drawing", losing)
    r = L.lens_file_drawing(os.path.join(DATA, "cb_three_mirrors.zmx"))
    assert "2 RAYS DID NOT REACH THE IMAGE AND ARE NOT DRAWN" in r["notes"]


def test_a_huge_thickness_is_a_value_error():
    """R120_LENSDRAW-7: DISZ 1e308 raised a bare OverflowError."""
    with open(os.path.join(DATA, "triplet_catalog.zmx"), encoding="utf-8") as fh:
        t = fh.read()
    assert "DISZ 3.25896" in t
    # R084: the message is the reader's or the tracer's; what matters is a ValueError, not a bare OverflowError
    with pytest.raises(ValueError):
        L.lens_file_drawing(t.replace("DISZ 3.25896", "DISZ 1e308"))


def test_a_bad_output_path_is_refused_before_the_work(tmp_path):
    """R120_LENSDRAW-7: a folder or a missing folder gave PermissionError / FileNotFoundError after drawing."""
    src = os.path.join(DATA, "triplet_const.zmx")
    folder = tmp_path / "out.svg"
    folder.mkdir()
    with pytest.raises(ValueError, match="folder"):
        L.lens_file_drawing(src, path=str(folder))
    with pytest.raises(ValueError, match="does not exist"):
        L.lens_file_drawing(src, path=str(tmp_path / "missing" / "x.svg"))
