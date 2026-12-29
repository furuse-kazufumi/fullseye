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


def test_bend_uses_both_tangents_when_arc_only_radius_is_unresolved():
    rng = np.random.default_rng(42)
    t, r, a, b, k, sigma = 1.8, 2.7, 16., 12., .4, .01
    theta = np.pi/2
    faces = []
    for rad in (r+t, r):
        start = np.column_stack([np.full(18, rad), -a+a*(np.arange(18)+.17)/18])
        end = np.column_stack([-b*(np.arange(15)+.34)/15, np.full(15, rad)])
        mid = [[rad*math.cos(.61), rad*math.sin(.61)]]
        faces.append(np.vstack([start, mid, end]))
    cap1 = [[r+f*t, -a] for f in (.2, .5, .85)]
    cap2 = [[-b, r+f*t] for f in (.77, .43, .16)]
    ring = np.vstack([faces[0], cap2, faces[1][::-1], cap1])
    out = fs.bent_sheet([ring+rng.normal(0, sigma, ring.shape)], k_factor=k, noise_mm=sigma)
    bend, err = out["bends"][0], out["uncertainty"]
    assert bend["radius_source"] == "tangent-to-both-flats"
    assert abs(bend["inner_radius_mm"]-r) <= err["bends"][0]["inner_radius_mm"]
    assert abs(bend["angle_deg"]-90) <= err["bends"][0]["angle_deg"]
    assert abs(out["thickness_mm"]-t) <= err["thickness_mm"]
    assert abs(out["flat_length_mm"]-(a+b+theta*(r+k*t))) <= err["flat_length_mm"]
