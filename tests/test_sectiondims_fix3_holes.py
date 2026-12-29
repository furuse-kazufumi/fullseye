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
    for given in (0., .08*sag, sag):
        result = fs.section_holes(cut, chord_error_mm=given, **kwargs)
        errors = result["uncertainty"]
        pairs = sorted(zip(result["holes"], errors["holes"]), key=lambda item: item[0]["centre_mm"][0])
        assert len(pairs) == 2
        for (bore, half), diameter in zip(pairs, (4., 6.)):
            assert abs(bore["diameter_mm"]-diameter) <= half["diameter_mm"]
            assert bore["chord_error_mm"] >= max(given, diameter/2*(1-math.cos(math.pi/16)))
        assert abs(result["ligament_mm"][0][1]-4.) <= errors["ligament_mm"][0][1]


def test_unresolved_bore_asks_for_mesh_sag():
    plate = [[-8, -6], [8, -6], [8, 6], [-8, 6]]
    bore = circle((0, 0), 2, 6)
    bore[0, 0] -= .01
    with pytest.raises(ValueError, match="Supply the mesh sag as chord_error_mm"):
        fs.section_holes([plate, bore], noise_mm=.01)
    sag = 2*(1-math.cos(math.pi/6))
    result = fs.section_holes([plate, bore], noise_mm=.01, chord_error_mm=sag)
    assert result["holes"][0]["chord_error_mm"] >= sag
    assert abs(result["holes"][0]["diameter_mm"]-4) <= result["uncertainty"]["holes"][0]["diameter_mm"]


@pytest.mark.parametrize("edge_y", [1.25, 1.75])
def test_slot_clearance_uses_the_whole_axis_and_its_parent(edge_y):
    outer = np.array([[-8, -6], [8, -6], [8, 6], [1, 6], [0, edge_y], [-1, 6], [-8, 6]])
    angles = np.linspace(-np.pi/2, np.pi/2, 17)
    cap = 1.2*np.column_stack([np.cos(angles), np.sin(angles)])
    slot = np.vstack([[3, 0]+cap, [-3, 0]-cap])
    phi = .76
    rotation = np.array([[math.cos(phi), math.sin(phi)], [-math.sin(phi), math.cos(phi)]])
    result = fs.section_holes([r @ rotation+[3, 7] for r in (slot, outer)], noise_mm=0)
    measured = result["slots"][0]["edge_distance_mm"]
    assert measured == pytest.approx(edge_y-1.2, abs=1e-10)
    assert abs(measured-(edge_y-1.2)) <= result["uncertainty"]["slots"][0]["edge_distance_mm"]


def test_understated_sag_cannot_hide_a_circular_carrier_chord():
    radius, bore_radius, offset = 16., 2., 8.
    phase = math.pi/16
    carrier = circle((0, 0), radius, 16) @ [[math.cos(phase), math.sin(phase)],
                                           [-math.sin(phase), math.cos(phase)]]
    mesh = fs.mesh_extrude_polygon([carrier, circle((offset, 0), bore_radius, 12)], 4.)
    frame = fs.plane_frame(point=[0, 0, 1.5], normal=[0, 0, 1], x_axis=[1, 0, 0])
    cut = fs.mesh_cut_by_plane(mesh, frame)
    rng = np.random.default_rng(132)
    sigma = .003
    cut["rings"] = [r + rng.normal(0, sigma, r.shape) for r in cut["rings"]]
    given = .08*radius*(1-math.cos(phase))
    result = fs.section_holes(cut, noise_mm=sigma, chord_error_mm=given)
    clearance, = result["edge_distance_mm"]
    half, = result["uncertainty"]["edge_distance_mm"]
    assert clearance < radius-offset-bore_radius
    assert abs(clearance-(radius-offset-bore_radius)) <= half


def test_overstated_sag_cannot_turn_a_slot_into_a_bore():
    plate = [[-12, -8], [12, -8], [12, 8], [-12, 8]]
    angles = np.linspace(-np.pi/2, np.pi/2, 6)
    r, run = 1.5, 2.2
    cap = r*np.column_stack([np.cos(angles), np.sin(angles)])
    slot = np.vstack([[run, 0]+cap, [-run, 0]-cap])
    bore = circle((-7, 0), 2, 9)
    sag = 2*(1-math.cos(math.pi/9))
    result = fs.section_holes([plate, slot, bore], noise_mm=0, chord_error_mm=3*sag)
    assert [h["ring"] for h in result["holes"]] == [2]
    measured, = result["slots"]
    assert measured["ring"] == 1
    assert measured["width_mm"] == pytest.approx(2*r)
    assert abs(measured["length_mm"]-2*(run+r)) <= result["uncertainty"]["slots"][0]["length_mm"]


def test_declared_zero_noise_cannot_shrink_the_point_based_uncertainty():
    plate = [[-12, -8], [12, -8], [12, 8], [-12, 8]]
    rng = np.random.default_rng(90)
    bore = circle((0, 0), 2, 64) + rng.normal(0, .02, (64, 2))
    inferred = fs.section_holes([plate, bore])
    declared = fs.section_holes([plate, bore], noise_mm=0)
    assert declared["noise_mm"] == inferred["noise_mm"] > 0
    assert declared["uncertainty"] == inferred["uncertainty"]
    measured, = declared["holes"]
    assert abs(measured["diameter_mm"]-4.) <= declared["uncertainty"]["holes"][0]["diameter_mm"]
    larger = fs.section_holes([plate, bore], noise_mm=2*inferred["noise_mm"])
    assert larger["uncertainty"]["holes"][0]["diameter_mm"] >= declared["uncertainty"]["holes"][0]["diameter_mm"]


def test_unresolved_bound_reports_both_sag_values():
    plate = [[-12, -8], [12, -8], [12, 8], [-12, 8]]
    bore = circle((0, 0), 2, 64)
    with pytest.raises(ValueError, match=r"supplied sag 6 mm, point-based sag 0\.00\d+ mm"):
        fs.section_holes([plate, bore], noise_mm=0, chord_error_mm=6.)


def test_triangle_subdivisions_do_not_turn_a_rectangular_void_into_a_bore():
    def rectangle(x, y):
        return [[-x, -y], [x, -y], [x, y], [-x, y]]

    rings = [rectangle(20, 16), rectangle(14, 12), rectangle(10, 8), circle((0, 0), 2, 12)]
    mesh = fs.mesh_extrude_polygon(rings, 4.)
    frame = fs.plane_frame(point=[0, 0, 1.5], normal=[0, 0, 1], x_axis=[1, 0, 0])
    cut = fs.mesh_cut_by_plane(mesh, frame)
    rng = np.random.default_rng(94)
    sigma = .01
    cut["rings"] = [r + rng.normal(0, sigma, r.shape) for r in cut["rings"]]
    result = fs.section_holes(cut, noise_mm=sigma, chord_error_mm=2*(1-math.cos(math.pi/12)))
    bore, = result["holes"]
    assert abs(bore["diameter_mm"]-4) <= result["uncertainty"]["holes"][0]["diameter_mm"]
    assert result["other_inner_rings"] == 1
