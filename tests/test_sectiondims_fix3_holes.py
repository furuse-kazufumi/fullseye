"""Bore and slot drawing dimensions on mesh sections. / メッシュ断面の丸穴と長穴の図面寸法。"""
import math

import numpy as np
import pytest

import fullseye as fs
from test_sectiondims_115 import circle


@pytest.mark.parametrize("declared", [False, True])
def test_mesh_chord_samples_bound_diameter_and_ligament(declared):
    plate = [[0, 0], [20, 0], [20, 12], [0, 12]]
    mesh = fs.mesh_extrude_polygon([plate, circle((5, 6), 2, 16), circle((14, 6), 3, 16)], 4.)
    frame = fs.plane_frame(point=[0, 0, 1.5], normal=[0, 0, 1], x_axis=[1, 0, 0])
    cut = fs.mesh_cut_by_plane(mesh, frame)
    rng = np.random.default_rng(901)
    sigma = .004
    cut["rings"] = [r + rng.normal(0, sigma, r.shape) for r in cut["rings"]]
    kwargs = {"noise_mm": sigma} if declared else {}
    sag = 3*(1-math.cos(math.pi/16))
    for measured in ({}, {"chord_error_mm": sag}):
        result = fs.section_holes(cut, **measured, **kwargs)
        errors = result["uncertainty"]
        pairs = sorted(zip(result["holes"], errors["holes"]), key=lambda item: item[0]["centre_mm"][0])
        assert len(pairs) == 2
        for (bore, half), diameter in zip(pairs, (4., 6.)):
            assert abs(bore["diameter_mm"]-diameter) <= half["diameter_mm"]
            if measured:
                assert bore["chord_error_mm"] == sag
            else:
                assert bore["chord_error_mm"] >= diameter/2*(1-math.cos(math.pi/16))
        assert abs(result["ligament_mm"][0][1]-4.) <= errors["ligament_mm"][0][1]


def test_unresolved_bore_asks_for_mesh_sag():
    plate = [[-8, -6], [8, -6], [8, 6], [-8, 6]]
    bore = circle((0, 0), 2, 6)
    bore[0, 0] -= .01
    with pytest.raises(ValueError, match="Supply the mesh sag as chord_error_mm"):
        fs.section_holes([plate, bore], noise_mm=.01)
    sag = 2*(1-math.cos(math.pi/6))
    result = fs.section_holes([plate, bore], noise_mm=.01, chord_error_mm=sag)
    assert result["holes"][0]["chord_error_mm"] == sag
    assert abs(result["holes"][0]["diameter_mm"]-4) <= result["uncertainty"]["holes"][0]["diameter_mm"]
