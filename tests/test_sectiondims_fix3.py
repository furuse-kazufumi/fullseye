"""Work limits and drawing dimensions for sections. / 断面の処理時間と図面寸法。"""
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
