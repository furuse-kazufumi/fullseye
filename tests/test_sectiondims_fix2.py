"""Section drawing dimensions with sparse and noisy samples. / 疎な標本と雑音で断面寸法を測る。"""
import math

import numpy as np
import pytest

import fullseye as fs


def test_slot_dimensions():
    r, run = 1.2, 3.
    a = np.linspace(-np.pi/2, np.pi/2, 4)
    cap = r*np.column_stack([np.cos(a), np.sin(a)])
    ring = np.vstack([[run, 0]+cap, [-run, 0]-cap])
    plate = [[-8, -6], [8, -6], [8, 6], [-8, 6]]
    holes = fs.section_holes([plate, ring], noise_mm=0)
    assert len(holes["slots"]) == 1 and not holes["holes"] and not holes["unresolved_inner_rings"]
    slot, u = holes["slots"][0], holes["uncertainty"]["slots"][0]
    assert np.all(np.abs(slot["centre_mm"]) <= u["centre_mm"])
    assert abs(slot["width_mm"]-2*r) <= u["width_mm"]
    assert abs(slot["length_mm"]-2*(r+run)) <= u["length_mm"]
    assert abs((slot["angle_deg"]+90) % 180-90) <= u["angle_deg"]


def test_holes_refuse_a_solid_outline():
    with pytest.raises(ValueError, match="Move the cut plane into the bore"):
        fs.section_holes([[[0, 0], [10, 0], [10, 10], [0, 10]]])
