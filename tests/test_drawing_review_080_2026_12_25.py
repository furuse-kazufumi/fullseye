"""IMH and mirror lines after the review of round 127 (R127 DRAW-DIM-1..4, DRAW-IMG-3, DRAW-MISSED-1/2/6,
DRAW-TEST-1)."""
import math

import numpy as np
import pytest

import optdraw as OD
import raytrace as RT
import raytrace3d as R3

INF = RT.INF


def _imh(d):
    return d["values"].get("image_height")


def test_imh_is_the_chief_ray_height_of_the_largest_field():
    s = RT.lens_system()
    assert _imh(OD.lens_section_drawing(s, fields=[0, 5])) == pytest.approx(RT.chief_ray(s, field=5.0)["image_y"],
                                                                           abs=1e-9)


def test_no_imh_when_the_largest_fields_chief_ray_is_cut():
    """R127 DRAW-DIM-1: the 14 degree height was printed as IMH under 'FIELD 0.0 / 14.0 / 20.0 deg'."""
    s = RT.lens_system([{"R": INF, "t": 20.0, "n": 1.0, "ap": 5.0}, {"R": 60.0, "t": 5.0, "n": (1.5168, 64.17), "ap": 7.0},
                        {"R": -60.0, "t": None, "n": 1.0, "ap": 7.0}], stop=0, field=20.0)
    d = OD.lens_section_drawing(s)
    assert _imh(d) is None
    texts = [e["text"] for e in d["entities"] if e["type"] == "text"]
    assert texts
    assert not any(t.startswith("IMH") for t in texts)


@pytest.mark.parametrize("fields, sign", [([-5, 0, 5], 1.0), ([5, 0, -5], -1.0), ([-5, 5], 1.0)])
def test_a_tie_of_largest_fields_takes_the_later_one(fields, sign):
    """R127 DRAW-DIM-2: [-5, 0, 5] gave -8.748 where 1.3.2 gave +8.748."""
    s = RT.lens_system()
    assert _imh(OD.lens_section_drawing(s, fields=fields)) == pytest.approx(
        sign * RT.chief_ray(s, field=5.0)["image_y"], abs=1e-9)


@pytest.mark.parametrize("rays", [2, 4, 6])
def test_imh_with_an_even_number_of_rays(rays):
    """R127 DRAW-MISSED-6: no IMH for every even number of rays."""
    s = RT.lens_system()
    assert _imh(OD.lens_section_drawing(s, fields=[0, 5], rays=rays)) == _imh(OD.lens_section_drawing(s, fields=[0, 5]))


def _mirror(d, label):
    return [x for x in d["values"]["surfaces"] if x["label"] == label][0]


def test_a_mirror_is_drawn_over_its_footprint_and_five_percent_each_side():
    s = R3.noncoaxial_system([{"R": INF, "t": 20.0, "n": 1.0, "ap": 5.0, "label": "STO"},
                              {"type": "fold_mirror", "tilt": (30.0, 0.0), "t": 30.0, "label": "M"}], stop=0)
    lo, hi = _mirror(OD.noncoaxial_drawing(s, fields=[0.0]), "M")["drawn_extent"]
    assert hi - lo == pytest.approx(1.1 * 2 * 5.0 / math.cos(math.radians(30.0)), rel=1e-9)


def test_a_deep_mirror_hit_near_its_edge_is_drawn():
    """R127 DRAW-DIM-3: 'sag is not finite inside its semi-diameter' (1.3.2 drew it)."""
    s = R3.noncoaxial_system([{"R": INF, "n": 1.0, "ap": 11.23, "t": 45.0, "label": "STO"},
                              {"R": -50.0, "mirror": True, "t": 50.0, "label": "M1"}], stop=0, object_mm=5.0)
    lo, hi = _mirror(OD.noncoaxial_drawing(s, fields=[0.0]), "M1")["drawn_extent"]
    assert -50.0 < lo < hi < 50.0


def test_the_axis_ray_is_part_of_a_mirrors_footprint():
    """R127 DRAW-MISSED-1: with only an 8 degree field the axis turned 12.8 mm beside the drawn mirror."""
    s = R3.noncoaxial_system([{"R": 51.68, "t": 5.0, "n": (1.5168, 64.17), "ap": 4.0, "label": "L1"},
                              {"R": INF, "t": 60.0, "n": 1.0},
                              {"type": "fold_mirror", "tilt": (45.0, 0.0), "t": None, "label": "M1"}], stop=0)
    lo, hi = _mirror(OD.noncoaxial_drawing(s, fields=[8.0]), "M1")["drawn_extent"]
    assert lo <= 0.0 <= hi                               # the axis ray meets this mirror at its vertex


def _length(d, tag):
    p = np.array([e for e in d["entities"] if e.get("tag") == tag][0]["points"])
    return float(np.hypot(*(p[-1] - p[0])))


def test_a_mirror_in_a_frame_rolled_about_the_axis_keeps_its_length():
    """R127 DRAW-MISSED-2: rolled by 90 degrees the second mirror was drawn 0.0014 mm long."""
    head = [{"R": 51.68, "t": 5.0, "n": (1.5168, 64.17), "ap": 4.0}, {"R": INF, "t": 40.0, "n": 1.0},
            {"type": "fold_mirror", "tilt": (45.0, 0.0), "t": 30.0, "label": "M1"}]
    rolled = R3.noncoaxial_system(head + [{"type": "break", "tilt": (0.0, 0.0, 90.0), "t": 0.0},
                                          {"type": "fold_mirror", "tilt": (45.0, 0.0), "t": None, "label": "M2"}], stop=0)
    plain = R3.noncoaxial_system(head + [{"type": "fold_mirror", "tilt": (0.0, 45.0), "t": None, "label": "M2"}], stop=0)
    a = OD.noncoaxial_drawing(rolled, fields=[0.0, 3.0])
    b = OD.noncoaxial_drawing(plain, fields=[0.0, 3.0])
    ka = "surface:%d" % _mirror(a, "M2")["record"]
    kb = "surface:%d" % _mirror(b, "M2")["record"]
    assert _length(a, ka) == pytest.approx(_length(b, kb), rel=1e-6) and _length(a, ka) > 5.0


def test_a_moved_image_line_through_the_vertex_says_so():
    """R127 DRAW-IMG-3: through_vertex was w == 0, False for a line that passes through the vertex."""
    s = R3.noncoaxial_system([{"R": 51.68, "t": 5.0, "n": (1.5168, 64.17), "ap": 12.5, "label": "L1"},
                              {"R": INF, "t": 50.0, "n": 1.0}, {"type": "break", "decenter": (0.0, 20.0), "t": 0.0},
                              {"R": INF, "t": 25.0, "n": 1.0, "label": "D"}])
    il = OD.noncoaxial_drawing(s, fields=[0.0, 2.0])["values"]["image_line"]
    assert il["offset_mm"][1] != 0.0 and il["through_vertex"] is True
