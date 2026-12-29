"""Work limits and drawing dimensions for sections. / 断面の処理時間と図面寸法。"""
from time import perf_counter

import numpy as np
import pytest

import _sectionwall
import fullseye as fs


@pytest.mark.parametrize("measure", [fs.section_holes, fs.section_wall_thickness, fs.bent_sheet])
def test_public_section_calls_refuse_when_the_deadline_expires(monkeypatch, measure):
    clock = iter([10., 11., 15.])
    monkeypatch.setattr(_sectionwall, "monotonic", lambda: next(clock))
    outline = [[0, 0], [12, 0], [12, 2], [0, 2]]
    with pytest.raises(ValueError, match="geometry search ran out of time.*work limit is 5 s"):
        measure([outline], noise_mm=0.)


def _missed_tip(height):
    nose = np.array([7., height])
    shoulder = np.array([7-height+4, 4.]), np.array([7+height-4, 4.])
    right = np.linspace(shoulder[0], nose, 7)[:-2]
    left = np.linspace(nose, shoulder[1], 7)[2:]
    return np.vstack([[0., 0.], [14., 0.], [14., 4.], right, left, [0., 4.]])


def test_wall_covers_both_the_missed_corner_and_an_observed_chamfer():
    outline = _missed_tip(1.4)
    reconstructed = fs.section_wall_thickness([outline], noise_mm=0.)
    chord_height = outline[7, 1]
    assert reconstructed["min_mm"] == pytest.approx(1.4, abs=1e-10)
    half = reconstructed["uncertainty"]["min_mm"]
    assert abs(reconstructed["min_mm"]-chord_height) <= half < reconstructed["min_mm"]


def test_unbounded_missed_corner_can_open_the_wall():
    with pytest.raises(ValueError, match="plausible corners change boundary topology"):
        fs.section_wall_thickness([_missed_tip(-.1)], noise_mm=0.)


@pytest.mark.parametrize("top, minimum", [([[7.2, 2.5], [6.8, 2.5]], .4), ([[7., 2.6]], 0.)])
def test_burr_is_located_and_the_minimum_is_reported_both_ways(top, minimum):
    outline = [[0, 0], [14, 0], [14, 2], [7.2, 2], *top, [6.8, 2], [0, 2]]
    out = fs.section_wall_thickness([outline], noise_mm=0.)
    assert out["dimension"] == "shape_width"
    assert out["burrs"][0]["ring"] == 0
    assert any(np.allclose(out["burrs"][0]["at_mm"], p) for p in top)
    assert out["burrs"][0]["height_mm"] == pytest.approx(top[0][1]-2)
    assert out["min_mm"] == out["min_with_burr_mm"] == pytest.approx(minimum, abs=1e-10)
    assert out["min_without_burr_mm"] == pytest.approx(2., abs=1e-10)


def test_solid_rectangular_section_has_a_width_and_no_burr():
    out = fs.section_wall_thickness([[[0, 0], [12, 0], [12, 4], [0, 4]]], noise_mm=0.)
    assert out["dimension"] == "shape_width"
    assert out["burrs"] == []
    assert out["min_mm"] == pytest.approx(4.)


def _sparse_bend():
    t, r, a, b = 1.8, 2.7, 16., 12.
    faces = []
    for rad, theta in ((r+t, .61), (r, .88)):
        straight1 = np.column_stack([np.full(18, rad), -a+a*(np.arange(18)+.17)/18])
        straight2 = np.column_stack([-b*(np.arange(15)+.34)/15, np.full(15, rad)])
        arc = rad*np.array([[np.cos(theta), np.sin(theta)]])
        faces.append(np.vstack([straight1, arc, straight2]))
    cap1 = [[r+f*t, -a] for f in (.2, .5, .85)]
    cap2 = [[-b, r+f*t] for f in (.77, .43, .16)]
    return np.vstack([faces[0], cap2, faces[1][::-1], cap1]), t


@pytest.mark.parametrize("sigma", [0., .01])
def test_bend_thickness_uses_the_resolved_faces_across_a_missing_arc(sigma):
    ring, thickness = _sparse_bend()
    ring += np.random.default_rng(42).normal(0., sigma, ring.shape)
    result = fs.section_wall_thickness([ring], noise_mm=sigma)
    assert result["dimension"] == "wall_thickness"
    largest = result["max_mm"]
    assert abs(largest-thickness) <= result["uncertainty"]["max_mm"]
    assert largest == pytest.approx(thickness, abs=max(2*sigma, 1e-9))
    a, b = result["max_at"]
    assert np.linalg.norm(np.subtract(a, b)) == pytest.approx(largest)


@pytest.mark.parametrize("decimals", [3, 4, 5])
def test_bent_sheet_allows_rounded_file_coordinates_with_zero_noise(decimals):
    ring, thickness = _sparse_bend()
    c, s = np.cos(.41), np.sin(.41)
    ring = (ring @ [[c, s], [-s, c]] + [12., -27.]).round(decimals)
    k = .37
    result = fs.bent_sheet([ring], noise_mm=0., k_factor=k)
    assert result["noise_mm"] == 0.
    assert result["rounding_mm"] == pytest.approx(np.sqrt(2)*.5*10**-decimals)
    error = result["uncertainty"]
    assert abs(result["thickness_mm"]-thickness) <= error["thickness_mm"]
    radius = 2.7
    assert abs(result["bends"][0]["inner_radius_mm"]-radius) <= error["bends"][0]["inner_radius_mm"]
    assert abs(result["flat_length_mm"]-(28+np.pi/2*(radius+k*thickness))) <= error["flat_length_mm"]


def test_dense_gear_refuses_before_the_general_disk_search():
    angles = np.linspace(0., 2*np.pi, 10_000, endpoint=False)
    radii = 15.+1.4*np.tanh(3*np.cos(71*angles))
    outline = radii[:, None]*np.column_stack([np.cos(angles), np.sin(angles)])
    start = perf_counter()
    with pytest.raises(ValueError, match="too many edges for the general disk search"):
        fs.section_wall_thickness([outline], noise_mm=0.)
    assert perf_counter()-start < 5.


def test_two_chords_per_corner_allow_for_sag_between_paired_fillets():
    def outline(x, y, r):
        a = np.linspace(0., np.pi/2, 3)
        centres = ((x-r, y-r), (r-x, y-r), (r-x, r-y), (x-r, r-y))
        return np.vstack([c+r*np.c_[np.cos(a+i*np.pi/2), np.sin(a+i*np.pi/2)] for i, c in enumerate(centres)])

    t, rad = .68, 2.54
    out = fs.section_wall_thickness([outline(8., 6., rad), outline(8.-t, 6.-t, rad-t)], noise_mm=0.)
    assert abs(out["min_mm"]-t) <= out["uncertainty"]["min_mm"]
    assert abs(out["max_mm"]-t) <= out["uncertainty"]["max_mm"]
