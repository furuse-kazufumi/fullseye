"""Release-candidate lens-file regressions / リリース候補版のレンズファイル回帰テスト。"""

from time import perf_counter

import pytest

import lensconfig as LC
import lensfile as L
import raytrace as RT


SINGLET = """VERS 0
MODE SEQ
NAME t
UNIT MM X W X CM MR CPMM
ENPD 10
FTYP 0 0 1 1 0 0 0
XFLN 0
YFLN 0
WAVM 1 0.58756 1
PWAV 1
SURF 0
  TYPE STANDARD
  CURV 0
  DISZ INFINITY
SURF 1
  STOP
  TYPE STANDARD
  CURV 0.02
  DISZ 5
  GLAS ___BLANK 1 0 1.5 0
SURF 2
  TYPE STANDARD
  CURV -0.02
  DISZ 40
SURF 3
  TYPE STANDARD
  CURV 0
  DISZ 0
"""


def _vignetted_singlet(y, vdy, van=None):
    text = SINGLET.replace("ENPD 10", "ENPD 16").replace("FTYP 0 0 1 1", "FTYP 0 0 2 1")
    text = text.replace("XFLN 0", "XFLN 0 0").replace("YFLN 0", f"YFLN 0 {y}\nVCXN 0 0.1\nVCYN 0 0.3")
    if vdy is not None:
        text += f"VDYN 0 {vdy}\n"
    if van is not None:
        text += f"VANN 0 {van}\n"
    return text


@pytest.mark.parametrize("van", [None, 23])
def test_lf1_negative_y_vignetting_matches_mirror(van):
    text = _vignetted_singlet(-10, 0.3, van)
    mirrored = _vignetted_singlet(10, -0.3, -van if van is not None else None)
    if van is None:
        text, mirrored = (s.replace("VCXN 0 0.1\n", "") for s in (text, mirrored))
    p, q = map(L.lens_file_read, (text, mirrored))
    a, b = (RT.spot_stats(L.lens_file_system(r, 1), rings=8) for r in (p, q))
    assert a["rms_radius"] == pytest.approx(b["rms_radius"], abs=1e-12)
    assert abs(a["centroid_y"]) == pytest.approx(abs(b["centroid_y"]), abs=1e-12)
    if van is None:
        assert a["rms_radius"] == pytest.approx(0.583996, abs=5e-7)
        assert abs(a["centroid_y"]) == pytest.approx(7.253669, abs=5e-7)
    assert p["system"]["vignetting"] == q["system"]["vignetting"]
    assert p["fields"][1]["vdy"] == 0.3
    assert not p["approximate"] and p["report"]["unsupported"] == []
    plain = L.lens_file_write(p)["text"]
    edited = L.lens_file_write(p, system=p["system"])["text"]
    assert plain == edited
    assert L.lens_file_read(plain)["system"]["vignetting"] == p["system"]["vignetting"]


@pytest.mark.parametrize(("y", "vdy", "van"), [(10, 0.3, 23), (-10, None, None)])
def test_lf1_unaffected_meridional_fields(y, vdy, van):
    p = L.lens_file_read(_vignetted_singlet(y, vdy, van))
    assert p["fields"][1]["y"] == y
    assert p["system"]["vignetting"][1] == {
        "field": 10.0, "vdx": 0.0, "vdy": vdy or 0.0, "vcx": 0.1, "vcy": 0.3, "van": van or 0.0,
    }


def test_lf1_opposite_vdy_fields_share_a_radial_record():
    text = (_vignetted_singlet(-10, 0.3)
            .replace("YFLN 0 -10", "YFLN 10 -10").replace("VDYN 0 0.3", "VDYN -0.3 0.3")
            .replace("VCXN 0 0.1", "VCXN 0.1 0.1").replace("VCYN 0 0.3", "VCYN 0.3 0.3"))
    p = L.lens_file_read(text)
    assert [f["field"] for f in p["fields"]] == [10, 10]
    assert len(p["system"]["vignetting"]) == 1
    assert p["system"]["vignetting"][0]["vdy"] == -0.3


def test_lf1_off_meridian_vignetting_still_requires_allow_partial():
    text = _vignetted_singlet(-10, 0.3).replace("XFLN 0 0", "XFLN 0 5")
    with pytest.raises(ValueError, match="off-meridian"):
        L.lens_file_read(text)
    p = L.lens_file_read(text, allow_partial=True)
    assert p["approximate"] and p["report"]["unsupported"][0]["approximable"]
