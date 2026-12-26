"""Shape tables: 0-d arrays, tuple lists and the area of edited polygons (review 078, R121_SHAPE-08)."""
import copy
import math

import numpy as np
import pytest

import shapedraw as D
import shapefeat as F
from shapescene import Scene


@pytest.fixture(scope="module")
def hexagon():
    s = Scene(320, 320, 0.2)
    s.polygon([(160 + 50 * math.cos(math.radians(60 * k)), 160 + 50 * math.sin(math.radians(60 * k)))
               for k in range(6)], 0.9)
    img = np.clip(s.image(blur=0.7, noise=0.005), 0, 1)
    return img, F.detect_shapes(img)


def test_a_zero_d_array_is_a_number_and_a_tuple_is_a_list(hexagon):
    img, t = hexagon
    u = copy.deepcopy(t)
    u["shapes"][0]["fill"] = np.array(0.9)
    u["shapes"][0]["cy"] = np.array(float(u["shapes"][0]["cy"]))
    u["relations"] = ()
    D.annotate_shapes(img, u)
    for op in (D.shapes_drawing, D.shapes_text, D.shapes_image, D.annotate_shapes_layout):
        op(u)


@pytest.mark.parametrize("bad", [np.array([1.0]), np.array(np.nan), np.array(True)])
def test_other_arrays_are_still_not_numbers(hexagon, bad):
    u = copy.deepcopy(hexagon[1])
    u["shapes"][0]["cy"] = bad
    with pytest.raises(ValueError):
        D.shapes_drawing(u)


def test_an_edited_polygon_gets_the_area_of_its_vertices(hexagon):
    t = hexagon[1]
    u = copy.deepcopy(t)
    p = u["shapes"][0]
    V = np.array(p["vertices"])
    m = V.mean(0)
    p["vertices"] = (m + 1.5 * (V - m)).tolist()
    x, y = (m + 1.5 * (V - m)).T
    want = 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    row = F.shapes_relations(u)["shapes"][0]
    assert row["size"]["area"] == pytest.approx(want, rel=1e-6)
    assert row["size_sd"]["area"] is None


def test_an_unedited_polygon_keeps_the_detected_area(hexagon):
    t = hexagon[1]
    assert F.shapes_relations(copy.deepcopy(t))["shapes"][0]["size"]["area"] == t["shapes"][0]["size"]["area"]
