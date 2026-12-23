# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
import math

import pytest

import lensfile
import raytrace as rt
import raytrace3d


def _front_plane(system, backend):
    if backend == "raytrace":
        return rt.paraxial_trace(system)["pp_front"]
    pytest.importorskip("torch")
    import lens_gpu

    return lens_gpu.paraxial_batch(lens_gpu.compile_lens(system, device="cpu"))["pp_front"].item()


@pytest.mark.parametrize("backend", ["raytrace", "lens_gpu"])
@pytest.mark.parametrize("name", ["mirror", "refraction", "immersion", "folded"])
def test_signed_front_principal_plane(backend, name):
    if name == "mirror":
        system = rt.lens_system([{"R": -100., "t": None, "n": 1., "mirror": True, "ap": 10.}])
        expected = 0.0
    elif name == "refraction":
        system = rt.lens_system([(50., None, 1.5, 0, 5)])
        expected = 0.0
    elif name == "immersion":
        n0, n, t = 1.33, 1.5, 5.
        system = rt.lens_system([(50., t, n, 0, 5), (-50., None, 1.)], index_object=n0)
        p1, p2 = (n - n0) / 50., (1. - n) / -50.
        power = p1 + p2 - t * p1 * p2 / n
        expected = n0 * t * p2 / (n * power)
    else:
        system = rt.lens_system([{"f": 50., "t": 20., "ap": 5.},
                                 {"R": math.inf, "t": 20., "n": 1., "mirror": True},
                                 {"f": 50., "t": None}])
        unfolded = rt.lens_system([{"f": 50., "t": 40., "ap": 5.}, {"f": 50., "t": None}])
        expected = (40. / 50.) / (2. / 50. - 40. / 50.**2)
        assert _front_plane(unfolded, backend) == pytest.approx(expected, abs=1e-12)
    assert _front_plane(system, backend) == pytest.approx(expected, rel=0, abs=1e-12)


@pytest.mark.parametrize("backend", ["raytrace", "lens_gpu"])
@pytest.mark.parametrize("name,expected", [("singlet", 0.), ("doublet", 1.5236732631947945),
                                           ("triplet", 12.641919064021621), ("two_mirror", -1499.9999999999977)])
def test_front_principal_plane_equal_indices(backend, name, expected):
    if name == "triplet":
        system = lensfile.lens_file_read()["system"]
    elif name == "two_mirror":
        system = rt.lens_system([{"R": -400., "t": 150., "n": 1., "mirror": True, "ap": 40.},
                                 {"R": -140., "t": 200., "n": 1., "mirror": True}])
    else:
        system = rt.example_system(name)
    assert _front_plane(system, backend) == pytest.approx(expected, rel=0, abs=1e-12)


def test_scheimpflug_uses_front_principal_plane():
    assert raytrace3d.scheimpflug_tilt()["front_principal_mm"] == pytest.approx(1.5236732631947945, abs=1e-12)
