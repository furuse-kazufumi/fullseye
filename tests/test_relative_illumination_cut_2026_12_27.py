# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Brightness of a lens whose rear surface cuts the beam. Truth: the area of the pupil from a dense grid of traced rays."""
import math
import numpy as np
import pytest
import lensimage as LI
import raytrace as RT

FIELDS = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0]


def doublet(rear):
    return RT.lens_system([{"R": 61.47, "t": 6.0, "n": 1.5168, "ap": 10.0}, {"R": -44.64, "t": 2.5, "n": 1.6477},
                           {"R": -129.94, "t": None, "n": 1.0, "ap": rear}], stop=0)


def dense(s):
    g = (np.arange(301) - 150) / 150 * 12.0                     # wider than the stop, whose own aperture does the cutting
    X, Y = [v.ravel() for v in np.meshgrid(g, g)]
    out = []
    for f in FIELDS:
        a = math.radians(f)
        d = np.tile([0.0, math.sin(a), math.cos(a)], (X.size, 1))
        o = np.stack([X, Y, np.zeros(X.size)], 1) - 5.0 * d
        out.append(RT.trace_rays(s, o, d)["valid"].sum() * math.cos(a) ** 4)
    return np.array(out) / out[0]


@pytest.mark.parametrize("rear", [8.0, 8.5, 9.0, 9.3, 9.6, 10.0])
def test_cut_beam_against_a_dense_trace(rear):
    s = doublet(rear)
    got = np.array(LI._relative_illumination(s, RT.paraxial_trace(s), FIELDS, True))
    assert np.abs(got - dense(s)).max() < 0.04


def test_picture_is_not_brighter_at_the_edge():
    out = LI.render_through_lens(np.ones((33, 33)), doublet(8.5), pixel_pitch_um=700.0, zones=1)
    assert out[16, 28] < 1.02 * out[16, 16]


def test_uncut_lens_is_the_fourth_power_law_exactly():
    s = doublet(None)
    got = LI._relative_illumination(s, RT.paraxial_trace(s), FIELDS, True)
    assert got == pytest.approx([math.cos(math.radians(f)) ** 4 for f in FIELDS], rel=2.3e-10)
