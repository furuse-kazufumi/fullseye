"""lens_file_drawing after the review of round 127: the side of image-height fields, angle fields with a finite
object, keywords in any case (R127 DRAW-LENS-1, DRAW-LENS-2, DRAW-MISSED-3)."""
import math
import os

import pytest

import lensfiledraw as Z
import raytrace as RT

D = os.path.join(os.path.dirname(__file__), "data", "lensfile")
TRIPLET = os.path.join(D, "triplet_const.zmx")


def _file(ftyp, ys, obj="200", image="57.82273555806308"):
    """The triplet with the object at *obj* mm, the image at its paraxial distance, and y fields *ys*."""
    with open(TRIPLET, encoding="ascii") as fh:
        t = fh.read()
    t = t.replace("FTYP 0 0 3 3", "FTYP %d 0 %d 3" % (ftyp, len(ys)))
    t = t.replace("YFLN 0 14 20", "YFLN " + " ".join(str(y) for y in ys))
    t = t.replace("  DISZ INFINITY", "  DISZ %s" % obj, 1)
    return t.replace("DISZ 42.20778", "DISZ %s" % image) if image else t


def _landings(text):
    r = Z.lens_file_drawing(text)
    return [(f["y"], RT.chief_ray(r["system"], field=f["drawn"])) for f in r["fields"]], r


@pytest.mark.parametrize("ys", [[0, -3, -5], [0, 5, -5]])
def test_an_image_height_field_with_a_finite_object_lands_on_its_own_side(ys):
    """R127 DRAW-LENS-1: with magnification -0.31, image heights -3 and -5 landed at +3 and +5 (and +5 at -5)."""
    land, _ = _landings(_file(2, ys))
    for y, c in land:
        assert c["image_y"] == pytest.approx(y, abs=0.02 * max(1.0, abs(y)))


def test_an_angle_field_with_a_finite_object_leaves_the_object_at_that_angle():
    """R127 DRAW-MISSED-3: 5 deg with the object at 200 mm was drawn as an object height of 5 mm (chief ray -1.35 deg)."""
    land, r = _landings(_file(0, [0, 5, -5], image=None))
    for y, c in land:
        d = c["dirs"][0]
        assert math.degrees(math.atan2(d[1], d[2])) == pytest.approx(y, abs=0.01)
    assert any("ANGLE 5 DEG WITH THE OBJECT AT 200 mm" in n for n in r["notes"])


def test_angle_fields_at_infinity_and_object_heights_are_as_before():
    land, _ = _landings(_file(0, [0, 5, -5], obj="INFINITY", image=None))
    assert [round(f, 9) for f in (c["field"] for _, c in land)] == [0.0, 5.0, -5.0]
    land, _ = _landings(_file(1, [0, 5, -5], image=None))
    assert [c["field"] for _, c in land] == [0.0, 5.0, -5.0]


def test_an_image_height_field_with_a_negative_focal_length_is_turned():
    """R127 DRAW-LENS-1: with the object at infinity the side follows the sign of the focal length."""
    f = {"x": 0.0, "y": -2.0, "field": 1.5}
    sysd = {"object_mm": RT.INF}
    assert Z._drawn_field(f, "paraxial_image_height", sysd, {"efl": 40.0}) == -1.5
    assert Z._drawn_field(f, "paraxial_image_height", sysd, {"efl": -40.0}) == 1.5


@pytest.mark.parametrize("word", ["mnum", "Mnum"])
def test_the_configuration_limit_reads_the_keyword_in_any_case(word):
    """R127 DRAW-LENS-2: 'mnum 1000000 1' passed the limit and ate memory, as 'MNUM' did before the limit."""
    with open(TRIPLET, encoding="ascii") as fh:
        t = fh.read()
    with pytest.raises(ValueError, match="configurations"):
        Z.lens_file_drawing(t + "%s 13000 1\n" % word)


def test_the_surface_limit_reads_the_keyword_in_any_case():
    with open(TRIPLET, encoding="ascii") as fh:
        t = fh.read()
    head, tail = t.split("SURF 7")
    plate = "surf %d\n  TYPE STANDARD\n  CURV 0 0 0 0 0 \"\"\n  DISZ 1\n"
    extra = "".join(plate % (7 + i) for i in range(Z.MAX_SURFACES))
    with pytest.raises(ValueError, match="surfaces"):
        Z.lens_file_drawing(head + extra + "SURF 7" + tail)
