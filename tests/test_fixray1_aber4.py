# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
import math

import numpy as np
import pytest

import lensimage as li
import raytrace as rt


def _immersed():
    return rt.lens_system([(math.inf, 15., 1.33, 0, 2.), (60., 4., 1.5168), (-200., None, 1.)],
                          stop=0, index_object=1.33)


def test_distortion_in_immersed_object_space():
    system = _immersed()
    fields = [0., 0.25, 0.5]
    result = li.distortion_map(system, fields=fields, order=1)
    p1, p2 = (1.5168 - 1.33) / 60., (1. - 1.5168) / -200.
    ideal = 1.33 / (p1 + p2 - 4. * p1 * p2 / 1.5168) * np.tan(np.deg2rad(fields))
    np.testing.assert_allclose(result["r_ideal_mm"], ideal, rtol=1e-12)
    assert max(abs(np.asarray(result["distortion_pct"]))) < 0.1


def test_distortion_default_fields_for_immersed_object_space():
    system = _immersed()
    result = li.distortion_map(system)
    assert result["r_ideal_mm"][-1] == pytest.approx(math.hypot(256, 256) * 5.5e-3 / 2., abs=1e-12)
    assert max(abs(np.asarray(result["distortion_pct"]))) < 0.1


def test_doublet_distortion_at_fifteen_degrees_in_air():
    result = li.distortion_map(rt.example_system("doublet"), fields=[0., 5., 10., 15.])
    assert result["distortion_pct"][-1] == pytest.approx(-0.28055181864736045, abs=1e-12)
