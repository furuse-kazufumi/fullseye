# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
import math

import numpy as np
import pytest

import raytrace as rt


def _system(obj, aim, field=3.):
    return rt.lens_system([{"f": 50., "t": 60.}, {"R": math.inf, "t": None, "n": 1., "ap": 2.}],
                          stop=1, object_mm=obj, field=field, aim=aim)


@pytest.mark.parametrize("aim", ["paraxial", "stop"])
def test_finite_object_in_front_of_entrance_pupil(aim):
    system = _system(200., aim)
    chief = rt.chief_ray(system)
    assert chief["valid"]
    assert chief["image_y"] == pytest.approx(-1., abs=1e-12)
    assert chief["points"][1, 1] == pytest.approx(9., abs=1e-10)
    assert chief["points"][2, 1] == pytest.approx(0., abs=1e-10)
    bundle = rt.ray_bundle(system, rings=3)
    assert len(bundle["valid"]) == 37 and bundle["valid"].all()
    assert np.all(bundle["dirs"][:, 0, 2] > 0.)
    assert rt.spot_stats(system, rings=3)["n_rays"] == 37


@pytest.mark.parametrize("aim", ["paraxial", "stop"])
def test_entrance_pupil_at_object(aim):
    # 球面屈折のガウス像は絞り面。 / The spherical surface images the object onto the stop in first order.
    system = rt.lens_system([(50., 300., 1.5, 0, 20.), (math.inf, None, 1.5, 0, 0.1)],
                            stop=1, object_mm=200., aim=aim)
    chief = rt.chief_ray(system)
    assert chief["valid"]
    np.testing.assert_allclose(chief["dirs"][0], [0., 0., 1.], atol=1e-12)
    np.testing.assert_allclose(chief["points"][2], [0., 0., 300.], atol=1e-12)
    bundle = rt.ray_bundle(system, rings=1)
    assert bundle["valid"][bundle["chief_index"]]
    assert np.isnan(bundle["image_xy"][~bundle["valid"]]).all()


@pytest.mark.parametrize("aim", ["paraxial", "stop"])
@pytest.mark.parametrize("obj,expected", [(400., -0.428571428571432), (math.inf, 2.6203889641520597)])
def test_forward_pupil_launch_controls(aim, obj, expected):
    chief = rt.chief_ray(_system(obj, aim))
    assert chief["valid"]
    assert chief["image_y"] == pytest.approx(expected, rel=0, abs=1e-12)
