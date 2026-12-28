"""R087 CHAMFER: lens_element_drawing warns when the chamfer does not fit in the edge thickness.

With an edge thinner than the two chamfers, the front and back chamfer lines of the drawing cross. The
drawing is left as it is; the warning names the edge thickness and the largest chamfer that fits.
"""
import warnings

import numpy as np
import pytest

import optdraw as OD
import raytrace as RT


def _biconvex(t):
    return RT.lens_system([{"R": 40.0, "t": t, "n": 1.6, "ap": 9.0}, {"R": -40.0, "t": 40.0, "n": 1.0}],
                          stop=0, wavelength_um=0.55)


def _segments(d, tag):
    return [np.array(e["points"], float) for e in d["entities"] if e.get("tag") == tag]


def _crosses(a, b):
    def o(p, q, r):
        return np.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]))
    return o(a[0], a[1], b[0]) * o(a[0], a[1], b[1]) < 0 and o(b[0], b[1], a[0]) * o(b[0], b[1], a[1]) < 0


def _draw(t, chamfer_mm=0.2):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        d = OD.lens_element_drawing(_biconvex(t), trials=5, outer_diameter_mm=20.0, chamfer_mm=chamfer_mm)
    return d, [w for w in caught if issubclass(w.category, RuntimeWarning) and "chamfer" in str(w.message)]


def test_a_thin_edge_warns_and_its_chamfer_lines_cross():
    d, caught = _draw(2.8)
    edge = d["values"]["edge_thickness"]
    assert 0.0 < edge < 0.4
    lines = _segments(d, "chamfer")
    assert len(lines) > 1
    assert any(_crosses(a, b) for i, a in enumerate(lines) for b in lines[i + 1:])
    assert len(caught) == 1 and "chamfer_mm below" in str(caught[0].message)


def test_a_smaller_chamfer_does_not_warn():
    d, caught = _draw(2.8, chamfer_mm=0.5 * _draw(2.8)[0]["values"]["edge_thickness"] * 0.9)
    assert caught == []


def test_a_normal_edge_does_not_warn():
    d, caught = _draw(5.0)
    assert d["values"]["edge_thickness"] > 0.4
    assert caught == []


def test_a_cemented_group_warns_when_its_end_lens_is_thinner_than_the_chamfer():
    group = RT.example_system("doublet")
    edge = OD.lens_element_drawing(group)["values"]["edge_thickness"]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        OD.lens_element_drawing(group, chamfer_mm=0.5 * (edge[0] + min(edge[1], 2 * edge[0])))
    msgs = [str(w.message) for w in caught if issubclass(w.category, RuntimeWarning) and "chamfer" in str(w.message)]
    assert len(msgs) == 1 and "lens 1 of the group" in msgs[0]
