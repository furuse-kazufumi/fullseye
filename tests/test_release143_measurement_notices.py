# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Compatibility values with measurement notices / 測定値の互換性と警告."""
import warnings

import numpy as np
import pytest

import final_genuine2
import fullseye as fs
import geometry2d
import mathops
import measure
import pcseg
import volops
from backend_safe import FullseyeFallbackWarning


def test_xld_orientation_wrong_kind_warns_once_and_keeps_angle():
    with pytest.warns(FullseyeFallbackWarning, match="needs contours") as seen:
        assert fs.apply(np.full((6, 8), 0.5), "xg_orientation") == 0.0
    assert len(seen) == 1


def test_xld_orientation_empty_contour_keeps_its_measurement_notice():
    contour = {"shape": (6, 8), "cs": []}
    with pytest.warns(FullseyeFallbackWarning, match="point set is empty") as seen:
        assert fs.apply(contour, "xg_orientation", on_error="raise") == 0.0
    assert len(seen) == 1


@pytest.mark.parametrize("exposures", [[0., 1.], [0., 0.]])
def test_radiometric_zero_exposure_obeys_error_policy(exposures):
    image = np.linspace(0.125, 0.75, 48).reshape(6, 8)
    images = [image, image * 1.25]
    with fs.strict_mode(), warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(ValueError, match="zero exposure") as exc:
            final_genuine2.radiometric_self_calibration(images, exposures)
    assert type(exc.value) is ValueError

    with pytest.warns(FullseyeFallbackWarning, match="zero exposure") as seen:
        response = final_genuine2.radiometric_self_calibration(images, exposures, on_error="fallback")["response"]
    assert len(seen) == 1
    assert response.shape == (256,)
    assert np.isnan(response).all()


def test_granulometry_reports_diameter_uncertainty_with_legacy_values():
    volume = np.pad(np.ones((3, 3, 3), dtype=bool), 2)
    result = volops.vol_granulometry(volume, radii=[1, 1.5, 2])
    assert result["sizes"] == [2., 3., 4.]
    assert result["surviving_fraction"] == [1., 1., 1.]
    assert result["mean_size"] == result["d50"] == 4.
    assert result["diameter_uncertainty"] == 1.

    scaled = volops.vol_granulometry(volume, spacing=(2, 1, 1))
    assert scaled["d50"] == 4.
    assert scaled["diameter_uncertainty"] == 2.
    empty = volops.vol_granulometry(np.zeros_like(volume), spacing=(2, 1, 1))
    assert empty["diameter_uncertainty"] == 2.


@pytest.mark.parametrize("call, value", [
    (lambda: measure.angle((2, 3), (2, 3)), 0.),
    (lambda: measure.angle((2, 3), (2, 3), ref=360.), 360.),
    (lambda: geometry2d.angle_lx(2, 3, 2, 3), 0.),
    (lambda: geometry2d.angle_ll(2, 3, 2, 3, 1, 0, 2, 0), np.pi / 2),
    (lambda: geometry2d.angle_ll(2, 3, 2, 3, 1, 0, 1, 0), 0.),
])
def test_coincident_point_angles_warn_once(call, value):
    with pytest.warns(FutureWarning, match="coincident") as seen:
        assert call() == value
    assert len(seen) == 1


def test_sampling_warns_only_if_the_count_is_clamped():
    cloud = np.eye(3)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        np.testing.assert_array_equal(pcseg.farthest_point_sampling(cloud, 3), np.arange(3))
    with pytest.warns(UserWarning, match=r"5.*3") as seen:
        np.testing.assert_array_equal(pcseg.farthest_point_sampling(cloud, 5), np.arange(3))
    assert seen[0].filename == __file__


@pytest.mark.parametrize("axis", [0, 1])
def test_fringe_period_retains_the_projected_period_of_an_oblique_grating(axis):
    y, x = np.mgrid[:64, :64]
    image = 0.5 + 0.28 * np.cos(2 * np.pi * (4 * x + 3 * y) / 64) + 0.035 * x / 63
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert mathops.wave_fringe_period(image if axis == 1 else image.T, axis) == pytest.approx(42.782, abs=0.001)


@pytest.mark.parametrize("points", [
    np.zeros((12, 3)),
    np.column_stack((np.arange(12), np.zeros((12, 2)))),
])
def test_plane_fits_warn_and_keep_the_compatibility_plane(points):
    with pytest.warns(FutureWarning, match="do not determine a unique plane") as tls_notice:
        tls = pcseg.fit_plane(points)
    with pytest.warns(FutureWarning, match="fit_plane_ransac.*do not determine a unique plane") as notice:
        plane, inliers = pcseg.fit_plane_ransac(points, iters=8)
    assert tls_notice[0].filename == notice[0].filename == __file__
    np.testing.assert_allclose(points @ tls[:3] + tls[3], 0.)
    assert plane.tobytes() == tls.tobytes()
    np.testing.assert_array_equal(inliers, np.ones(len(points), dtype=bool))
    assert pcseg.fit_sphere_ransac(points, iters=8) is None


def test_plane_diagnostic_distinguishes_transverse_noise_from_a_strip():
    rng = np.random.default_rng(6102026)
    along = np.linspace(-5, 5, 64)
    jitter = rng.normal(0, 0.001, (64, 2))
    line = np.column_stack((along, jitter))
    strip = line.copy()
    strip[:, 1] += 0.012 * (-1.) ** np.arange(64)
    for fit, kwargs in ((pcseg.fit_plane, {}), (pcseg.fit_plane_ransac, {"iters": 32})):
        with pytest.warns(FutureWarning, match="collinear"):
            fit(line, **kwargs)
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            fit(strip, **kwargs)


@pytest.mark.parametrize("shift, peak", [(0, 10.), (.5, 8.)])
def test_ball_thickness_retains_sampling_phase_dependence(shift, peak):
    z, y, x = np.mgrid[-7:8, -7:8, -7:8]
    ball = (z - shift) ** 2 + (y - shift) ** 2 + (x - shift) ** 2 <= 25.
    assert volops.vol_local_thickness(ball).max() == peak
