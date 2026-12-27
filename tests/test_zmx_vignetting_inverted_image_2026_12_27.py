"""Fields given as image heights with an object at a finite distance: the vignetting factors act on the right side of the pupil."""
import pytest

import lensfile as LF

HEAD = "\n".join(["VERS 0", "MODE SEQ", "UNIT MM X W X CM MR CPMM", "ENPD 10", "FTYP %d 0 2 1 0 0 0", "XFLN 0 0", "YFLN 0 %g",
                  "FWGN 1 1", "VDYN 0 0.2", "VCYN 0 0.2", "WAVM 1 0.58756 1", "PWAV 1", "SURF 0", "  TYPE STANDARD", "  CURV 0",
                  "  DISZ %s", "SURF 1", "  STOP", "  TYPE STANDARD", "  CURV 0.02", "  DISZ 5",
                  "  GLAS ___BLANK 1 0 1.5168 64.17 0 0 0 0 0 0", "SURF 2", "  TYPE STANDARD", "  CURV -0.02", "  DISZ 90",
                  "SURF 3", "  TYPE STANDARD", "  CURV 0", "  DISZ 0"]) + "\n"


@pytest.mark.parametrize("kind,height,distance,vdy", [
    (1, 10.0, "200", 0.2), (1, -10.0, "200", -0.2),              # object heights: as before
    (2, 10.0, "INFINITY", 0.2),                                  # distant object: +y in the image is a +y direction
    (2, 10.0, "200", -0.2), (2, -10.0, "200", 0.2),              # real image of a near object: upside down
    (2, 10.0, "20", 0.2),                                        # inside the focal length: upright virtual image
])
def test_the_factor_follows_the_side_the_light_comes_from(kind, height, distance, vdy):
    p = LF.lens_file_read(HEAD % (kind, height, distance))
    assert p["system"]["vignetting"][-1]["vdy"] == pytest.approx(vdy)
    again = LF.lens_file_read(LF.lens_file_write(p)["text"])
    assert again["system"]["vignetting"] == p["system"]["vignetting"]
