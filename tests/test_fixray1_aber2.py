# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
import math

import pytest

import raytrace as rt


def _singlet(obj, image=None):
    return rt.lens_system([(51.68, 5., (1.5168, 64.17), 0, 5.), (math.inf, image, 1.)], stop=0, object_mm=obj)


def test_chromatic_spot_uses_finite_conjugate_image_plane():
    system = _singlet(300.)
    result = rt.chromatic_shift(system)
    f = 51.68 / (1.5168 - 1.)
    expected = 1. / (1. / f - 1. / 300.) - 5. / 1.5168
    assert result["reference_image_mm"] == pytest.approx(expected, abs=1e-12)
    d_line = result["per_wavelength"][1]
    assert d_line["wavelength_um"] == rt.WL_D
    assert d_line["rms_spot"] == pytest.approx(rt.spot_stats(system, rings=6)["rms_radius"], abs=1e-12)


@pytest.mark.parametrize("obj,plane,rms", [(math.inf, None, 0.029395970228032135),
                                          (300., 146.7035864978903, 0.03794884095596659)])
def test_chromatic_reference_plane_controls(obj, plane, rms):
    result = rt.chromatic_shift(_singlet(obj, plane))
    if plane is None:
        plane = 51.68 / (1.5168 - 1.) - 5. / 1.5168
    assert result["reference_image_mm"] == pytest.approx(plane, abs=1e-12)
    assert result["rms_polychromatic"] == pytest.approx(rms, rel=1e-12)
