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
