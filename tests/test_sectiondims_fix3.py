"""Work limits and drawing dimensions for sections. / 断面の処理時間と図面寸法。"""
from time import perf_counter

import numpy as np
import pytest

import _sectiongeom
import fullseye as fs


@pytest.mark.parametrize("measure", [fs.section_holes, fs.bent_sheet])
def test_public_section_calls_refuse_when_the_deadline_expires(monkeypatch, measure):
    clock = iter([10., 11., 15.])
    monkeypatch.setattr(_sectiongeom, "monotonic", lambda: next(clock))
    outline = [[0, 0], [12, 0], [12, 2], [0, 2]]
    with pytest.raises(ValueError, match="geometry search ran out of time.*work limit is 5 s"):
        measure([outline], noise_mm=0.)


def _missed_tip(height):
    nose = np.array([7., height])
    shoulder = np.array([7-height+4, 4.]), np.array([7+height-4, 4.])
    right = np.linspace(shoulder[0], nose, 7)[:-2]
    left = np.linspace(nose, shoulder[1], 7)[2:]
    return np.vstack([[0., 0.], [14., 0.], [14., 4.], right, left, [0., 4.]])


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
