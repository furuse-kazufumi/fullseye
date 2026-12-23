# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""非共軸のリリース回帰 / Release regressions for non-coaxial tracing."""

import math

import numpy as np
import pytest

import raytrace3d as R3


def _lens(ap=8.0, image=None):
    return [{"R": 51.68, "t": 5.0, "n": "BK7", "ap": ap, "label": "L1"},
            {"R": math.inf, "t": image, "n": 1.0}]


def _fold(gap, ap=300.0):
    return {"type": "fold_mirror", "ap": ap, "t": gap}


def _check_folded_spot(prefix, lens):
    unfolded = R3.noncoaxial_spot(R3.noncoaxial_system(lens, stop="L1"), rings=3)
    folded = R3.noncoaxial_spot(R3.noncoaxial_system(prefix + lens, stop="L1"), rings=3)
    assert (folded["n_rays"], folded["n_vignetted"]) == (37, 0)
    assert folded["rms_radius"] == pytest.approx(unfolded["rms_radius"], abs=1e-9, rel=0)
    return folded, unfolded


@pytest.mark.parametrize("gap,ap", [(5.0, 4.0), (30.0, 8.0), (50.0, 8.0), (60.0, 8.0), (100.0, 8.0)])
def test_nc1_lens_stop_after_fold(gap, ap):
    folded, unfolded = _check_folded_spot([_fold(gap)], _lens(ap))
    assert folded["image_mm"] == pytest.approx(unfolded["image_mm"], abs=1e-6, rel=0)


@pytest.mark.parametrize("gap", [5.0, 15.0, 40.0])
@pytest.mark.parametrize("radius", [math.inf, -80.0])
def test_nc1_plane_and_concave_stop_after_fold(gap, radius):
    stop = [dict(_lens(ap=3.0)[0], R=radius, n=1.0, t=20.0)]
    _check_folded_spot([_fold(gap)], stop)


def test_nc1_stop_after_reflecting_beamsplitter():
    plate = {"type": "plate", "branch": "reflect", "beamsplitter": 0.5, "ap": 300.0, "t": 100.0}
    _check_folded_spot([plate], _lens())


@pytest.mark.parametrize(
    "gap,image,rms",
    [(None, 96.70356550460947, 0.04066488295327206),
     (30.0, 96.70356550461136, 0.04066488295338030),
     (50.0, 96.70356550460941, 0.04066488295325942)],
)
def test_nc1_previously_working_focus(gap, image, rms):
    elements = _lens() if gap is None else [_fold(gap)] + _lens()
    spot = R3.noncoaxial_spot(R3.noncoaxial_system(elements, stop="L1"), rings=3)
    assert (spot["n_rays"], spot["n_vignetted"]) == (37, 0)
    assert spot["image_mm"] == pytest.approx(image, abs=1e-12, rel=0)
    assert spot["rms_radius"] == pytest.approx(rms, abs=1e-12, rel=0)


def test_nc1_short_gap_keeps_wrong_side_of_mirror_invalid():
    gap, ap, radius = 5.0, 8.0, 51.68
    system = R3.noncoaxial_system([_fold(gap)] + _lens(ap), stop="L1")
    rays = R3.noncoaxial_trace(system, rings=3)["fields"][0]
    x, y = np.asarray(R3._pupil(3)) * ap
    # 絞りの y は入射側で -y / Stop-local y maps to -y on the incoming beam.
    sag = radius - np.sqrt(radius**2 - x**2 - y**2)
    ref = gap + sag >= -y
    assert (rays["n_rays"], rays["n_vignetted"]) == (32, 5)
    np.testing.assert_array_equal(rays["valid"], ref)


def test_nc1_physical_mirror_aperture_still_clips():
    system = R3.noncoaxial_system([_fold(100.0, ap=4.0)] + _lens(image=96.0), stop="L1")
    rays = R3.noncoaxial_trace(system, rings=3)["fields"][0]
    x, y = np.asarray(R3._pupil(3)) * 8.0
    # 鏡面上では y 成分が伸びる / The mirror-plane y coordinate is stretched by 1/cos(45°).
    np.testing.assert_array_equal(rays["valid"], x*x + 2*y*y <= 4.0**2)
    assert 0 < rays["n_vignetted"] < len(x)
