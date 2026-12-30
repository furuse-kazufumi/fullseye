"""Regression tests for ambiguous and multiple contacts. / 不確かな接触と多点接触の回帰試験。"""
import math
import re

import numpy as np
import pytest

import fullseye as fs


def test_a_sharp_middle_leg_does_not_supply_arc_samples():
    angles = np.deg2rad([0., 38., 76.])
    directions = np.c_[np.cos(angles), np.sin(angles)]
    normals = np.c_[-directions[:, 1], directions[:, 0]]
    centres = np.vstack([[0., 0.], np.cumsum(32*directions, axis=0)])
    miters = (normals[:-1]+normals[1:])/(1+np.sum(normals[:-1]*normals[1:], axis=1))[:, None]
    offsets = np.vstack([normals[0], miters, normals[-1]])
    vertices = np.vstack([centres+offsets, (centres-offsets)[::-1]])
    # 中脚の実測点は弦上に並ぶ。 / The measurements on the middle leg lie along a straight chord.
    samples = np.vstack([np.linspace(a, b, 12, endpoint=False)
                         for a, b in zip(vertices, np.roll(vertices, -1, axis=0))])
    with pytest.raises(ValueError, match="sharp corner"):
        fs.bent_sheet([samples], noise_mm=0., k_factor=.4)


def test_disk_at_a_tee_can_touch_two_inside_corners():
    t, w = 1., 1.66
    ring = [[-8, 0], [8, 0], [8, t], [w/2, t], [w/2, 5], [-w/2, 5], [-w/2, t], [-8, t]]
    # 二つの凹角と底面に接する円。 / The junction disk touches both inner corners and the bottom.
    diameter = t+w*w/(4*t)
    for a in (0., .73, 2.34):
        c, s = math.cos(a), math.sin(a)
        pts = np.asarray(ring) @ [[c, s], [-s, c]]
        out = fs.section_wall_thickness([pts], noise_mm=0.)
        assert out["max_mm"] == pytest.approx(diameter, abs=1e-9)
        assert np.linalg.norm(np.subtract(*out["max_at"])) == pytest.approx(w)


@pytest.mark.parametrize("opening", [119.8, 120.2, 134.])
def test_corner_opening_covers_a_missed_tip(opening):
    angle = math.radians(180-opening)
    corners = np.array([[0., 0.], [12., 0.], [12., 1.], [1/math.tan(angle), 1.]])
    p = np.vstack([np.linspace(a, b, max(5, math.ceil(np.linalg.norm(b-a)/.2))+1)[1:-1]
                   for a, b in zip(corners, np.roll(corners, -1, axis=0))])
    sigma = .003
    p += np.random.default_rng(18971).normal(0., sigma, p.shape)
    out = fs.section_wall_thickness([p], noise_mm=sigma)
    low = out["min_mm"]-out["uncertainty"]["min_mm"]
    high = out["min_mm"]+out["uncertainty"]["min_mm"]
    assert low <= 1e-12
    if opening < 121.:
        assert high >= 1.


def test_bend_rejects_a_resolved_thinner_middle():
    theta, thickness, radius = np.pi/2, 1.3, 2.2
    angle = np.linspace(0., theta, 31)
    ray = np.c_[np.cos(angle), np.sin(angle)]
    outer = ray*(radius+thickness-.09*thickness*np.sin(2*angle)**2)[:, None]
    inner = radius*ray
    faces = []
    for arc in (outer, inner):
        faces.append(np.vstack([np.linspace(arc[0]-[0., 5.], arc[0], 23)[:-1], arc,
                                np.linspace(arc[-1], arc[-1]-[5., 0.], 23)[1:]]))
    a, b = faces
    ring = np.vstack([a, (a[-1]+b[-1])/2, b[::-1], (a[0]+b[0])/2])
    with pytest.raises(ValueError, match="thickness varies at the bend.*Mid-bend thickness") as exc:
        fs.bent_sheet([ring], noise_mm=.003, k_factor=.4)
    measured, half = map(float, re.search(r"is ([\d.]+) mm ± ([\d.]+) mm", str(exc.value)).groups())
    assert abs(measured-.91*thickness) <= half < thickness
