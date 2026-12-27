"""R087 R04: a curved image surface after an odd number of mirrors.

A lens file keeps one frame through a mirror; the tracer intersects the image surface in the frame of the
travel direction. The radius was taken over without a sign change, so after a mirror the image surface was
bent the wrong way. Test case: a spherical mirror (R -200 mm) with the stop at its centre of curvature and an
image surface concentric with it (CURV -0.01), so every field must give the same spot.
"""
import pytest

import lensfile as LF
import raytrace as RT

ZMX = """VERS 0
MODE SEQ
NAME concentric mirror
UNIT MM X W X CM MR CPMM
ENPD 20
FTYP 0 0 2 1 0 0 0
XFLN 0 0
YFLN 0 5
FWGN 1 1
WAVM 1 0.58756 1
PWAV 1
SURF 0
  TYPE STANDARD
  CURV 0 0 0 0 0 ""
  DISZ INFINITY
SURF 1
  STOP
  TYPE STANDARD
  CURV 0 0 0 0 0 ""
  DISZ 200
SURF 2
  TYPE STANDARD
  CURV -0.005 0 0 0 0 ""
  DISZ -100
  GLAS MIRROR 0 0 1.5 40 0 0 0 0 0 0
SURF 3
  TYPE STANDARD
  CURV -0.01 0 0 0 0 ""
  DISZ 0
"""


def _spot(system, field):
    return RT.spot_stats(system, field=field, rings=6)["rms_radius"]


def test_a_concentric_image_after_a_mirror_gives_the_same_spot_on_and_off_axis():
    p = LF.lens_file_read(ZMX)
    s = LF.lens_file_system(p)
    assert p["approximate"] is False
    assert s["image_R"] == pytest.approx(100.0, rel=1e-12)          # travel-direction frame after one mirror
    on, off = _spot(s, 0.0), _spot(s, 5.0)
    assert off == pytest.approx(on, rel=0.02)
    assert on < 0.01


def test_the_image_curvature_is_written_back_in_the_file_frame():
    p = LF.lens_file_read(ZMX)
    text = LF.lens_file_write(p)["text"]
    assert [ln.split()[1] for ln in text.splitlines() if ln.strip().startswith("CURV")][-1] == "-0.01"
    s2 = LF.lens_file_system(LF.lens_file_read(text))
    assert s2["image_R"] == pytest.approx(100.0, rel=1e-12)


def test_without_a_mirror_the_image_radius_keeps_its_sign():
    text = ZMX.replace("  GLAS MIRROR 0 0 1.5 40 0 0 0 0 0 0\n", "").replace("DISZ -100", "DISZ 100")
    text = text.replace("CURV -0.005 0 0 0 0", "CURV 0 0 0 0 0")
    s = LF.lens_file_system(LF.lens_file_read(text))
    assert s["image_R"] == pytest.approx(-100.0, rel=1e-12)
