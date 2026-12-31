"""A direction means the same whatever its length, and a decomposition gives back the exact factors."""
from __future__ import annotations

import warnings

import numpy as np
import pytest

import argcheck
import backend_safe
import match3d
import metrics3d
import pcseg
import photometric
import reconstruction
import symmetry3d
import tacsim
import transforms
import twoview

LENGTHS = [1e-12, 1e-9, 1e-6, 1.0, 1e6]
P = np.array([[1.0, 0.0, 0.0], [0.3, -2.0, 0.7]])
FLAT = np.tile([0.0, 0.0, 1.0], (4, 4, 1))
CLOUD = np.random.default_rng(0).normal(size=(20, 3))
F = np.array([[0, -1.0, 2], [1, 0, -3], [-2, 3, 0]])
X1, X2 = np.random.default_rng(1).normal(size=(2, 6, 2))

DIRECTIONS = {
    "rotate_points": lambda k: symmetry3d.rotate_points(P, [0, 0, 0], np.array([0, 0.6, 0.8]) * k, 1.1),
    "reflect_points": lambda k: symmetry3d.reflect_points(P, [0, 0, 0], np.array([0, 0.6, 0.8]) * k),
    "render_lambertian": lambda k: photometric.render_lambertian(FLAT, 1.0, np.array([0.6, 0, 0.8]) * k),
    "membrane_render_rgb": lambda k: tacsim.membrane_render_rgb(FLAT, np.eye(3) * k + 0.5 * k, noise=0.0),
    "normal_consistency": lambda k: metrics3d.normal_consistency(CLOUD, CLOUD * k, CLOUD, CLOUD * k),
    "photometric_stereo": lambda k: reconstruction.photometric_stereo(
        np.array([np.full((2, 2), v) for v in (0.8, 0.7, 0.9)]) * k, np.array([[0, 0, 1.0], [0.6, 0, 0.8], [0, 0.6, 0.8]]))["normals"],
    "sampson": lambda k: twoview.sampson_distance(F * k, X1, X2),
}


def test_enough_places_are_looked_at():
    assert len(DIRECTIONS) >= 7


@pytest.mark.parametrize("name", DIRECTIONS)
def test_the_length_of_a_direction_does_not_matter(name):
    want = np.asarray(DIRECTIONS[name](1.0))
    assert np.abs(want).max() > 0
    for k in LENGTHS:
        assert np.asarray(DIRECTIONS[name](k)) == pytest.approx(want, rel=1e-6, abs=1e-9), k


def test_rotation_keeps_lengths():
    for k in LENGTHS:
        q = symmetry3d.rotate_points([[1.0, 0, 0]], [0, 0, 0], [0, 0, k], np.pi / 2)
        assert q[0] == pytest.approx([0, 1, 0], abs=1e-15)


def test_axis_without_a_direction_says_so():
    backend_safe.clear_fallbacks(reset_warnings=True)
    with pytest.warns(backend_safe.FullseyeFallbackWarning, match="length 0"):
        q = symmetry3d.rotate_points(P, [0, 0, 0], [0, 0, 0], 0.5)
    assert q == pytest.approx(P * np.cos(0.5))                                  # the value of 1.4.3
    with pytest.warns(backend_safe.FullseyeFallbackWarning, match="length 0"):
        assert np.array_equal(symmetry3d.reflect_points(P, [0, 0, 0], [0, 0, 0]), P)


def test_affine_factors():
    for s in LENGTHS:
        got = transforms.hom_mat2d_to_affine_par(np.diag([s, 2 * s, 1.0]))
        assert (got["sx"], got["sy"], got["theta"]) == (s, 2 * s, 0.0)
    got = transforms.hom_mat2d_to_affine_par(np.zeros((3, 3)) + np.diag([0, 0, 1.0]))
    assert (got["sx"], got["sy"]) == (0.0, 0.0)


def test_unit_vectors():
    v = argcheck._unit_vectors(np.array([[3.0, 4.0], [0.0, 0.0], [3e-200 * 1e60, 4e-200 * 1e60]]))
    assert v == pytest.approx(np.array([[0.6, 0.8], [0, 0], [0.6, 0.8]]))


def test_same_shape_matches_itself_exactly():
    vol = np.zeros((12, 12, 12), np.float32)
    vol[4:8, 3:9, 5:8] = 1
    pytest.importorskip("torch")
    assert match3d.match_sh_descriptor(vol, vol, L=2, nradii=3) == pytest.approx(1.0, abs=1e-6)


@pytest.mark.parametrize("arc, before", [(2 * np.pi, 0.00257), (np.pi, 0.01436)])
def test_cylinder_is_measured_by_all_its_points(arc, before):
    errors = []
    for k in range(10):
        g = np.random.default_rng(k)
        a = g.uniform(0, arc, 500)
        n = np.c_[np.cos(a), np.sin(a), 0 * a]
        p = n * (1 + g.normal(0, 0.01, 500))[:, None] + np.c_[0 * a, 0 * a, g.uniform(-1, 1, 500)] + [3, 4, 5]
        point, axis, radius, inliers = pcseg.fit_cylinder_ransac(p, n + g.normal(0, 0.02, n.shape), 0.03, seed=k)
        errors.append(abs(radius - 1))
        d = np.linalg.norm(np.cross(p - point, axis), axis=1)
        assert np.array_equal(np.abs(d - radius) <= 0.03, inliers)
    assert np.mean(errors) < before / 2


def test_exact_cylinder_and_no_cylinder():
    a = np.linspace(0, 6, 60)
    n = np.c_[np.cos(a), np.sin(a), 0 * a]
    point, axis, radius, inliers = pcseg.fit_cylinder_ransac(2 * n + np.c_[0 * a, 0 * a, a], n, 1e-6)
    assert radius == pytest.approx(2.0, rel=2.3e-10) and abs(axis[2]) == pytest.approx(1.0) and inliers.all()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert pcseg.fit_cylinder_ransac(np.c_[a, 0 * a, 0 * a], np.tile([0, 0, 1.0], (60, 1)), 1e-6) is None


@pytest.mark.parametrize("length", [1e-300, 1e-170, 1e-9, 1.0, 1e170, 1e300])
def test_one_axis_may_have_any_length(length):
    import photometric
    import symmetry3d
    p = np.random.default_rng(0).random((5, 3))
    axis = np.array([1.0, 2.0, 2.0]) / 3
    for f in (lambda d: symmetry3d.rotate_points(p, [0, 0, 0], d, 0.7), lambda d: symmetry3d.reflect_points(p, [0, 0, 0], d),
              lambda d: photometric.render_lambertian(p[None], 1.0, d)):
        np.testing.assert_allclose(f(axis * length), f(axis), rtol=0, atol=1e-14)


@pytest.mark.parametrize("method", ["exact", "fast"])
@pytest.mark.parametrize("size", [64, 300])
@pytest.mark.parametrize("scale", [1.0, 255.0, 1e-6])
def test_a_black_pixel_has_no_normal(method, size, scale):
    import reconstruction
    y, x = (np.mgrid[:size, :size] - (size - 1) / 2) / (0.4 * size)
    z = np.sqrt(np.maximum(1 - x * x - y * y, 0))
    normals = np.dstack([x, y, z]) * (z > 0)[..., None]
    images = [np.clip(normals @ light, 0, None) * scale for light in ([0, 0, 1], [0.5, 0, 0.8], [0, 0.5, 0.8], [-0.5, -0.1, 0.8])]
    black = np.max(images, axis=0) == 0
    length = np.linalg.norm(reconstruction.uncalibrated_photometric_stereo(images, method=method)["normals"], axis=-1)
    assert black.sum() > 1000 and not length[black].any()
    np.testing.assert_allclose(length[~black], 1.0, atol=1e-14)


@pytest.mark.parametrize("exponent", [-150, -152, -155, -158, -160, -161, -162, -165, -170, -200, -292, -300, -308, -315, -320, -323])
def test_one_very_short_vector_in_a_list_becomes_a_unit_vector_or_zero(exponent):
    import metrics3d
    import photometric
    import reconstruction
    import tacsim
    from argcheck import _unit_vectors
    short = np.array([1.0, 2.0, 2.0]) / 3 * 10.0 ** exponent
    vectors = np.array([[0.0, 0.0, 1.0], short, [0.0, 0.0, 0.0], [3.0, 0.0, 4.0]])

    def unit_or_zero(v, axis=-1):
        length = np.linalg.norm(v, axis=axis)
        assert np.isfinite(v).all() and np.minimum(abs(length), abs(length - 1)).max() < 1e-12

    unit_or_zero(_unit_vectors(vectors))
    unit_or_zero(_unit_vectors(vectors.T, axis=0), axis=0)
    unit_or_zero(_unit_vectors(short))
    unit_or_zero(_unit_vectors(vectors[1:3], axis=None).ravel())
    points = np.arange(12.0).reshape(4, 3)
    same = metrics3d.normal_consistency(points[1:2], vectors[1:2], points[1:2], vectors[1:2])
    assert min(abs(same), abs(same - 1)) < 1e-12
    assert 0 <= metrics3d.normal_consistency(points, vectors, points, vectors) <= 1 + 1e-12
    lights = np.array([[0.0, 0.0, 1.0], short, [0.6, 0.0, 0.8]])
    rgb = tacsim.membrane_render_rgb(np.tile([0.0, 0.0, 1.0], (2, 2, 1)), lights)
    assert np.isfinite(rgb).all() and rgb.max() < 1.1
    light = np.array([[0, 0, 1], [0.5, 0, 0.8], [0, 0.5, 0.8], [-0.5, -0.1, 0.8]])
    images = list((light @ vectors.T).reshape(4, 2, 2))
    for chunk in ({}, {"chunk": 3}):
        unit_or_zero(reconstruction.photometric_stereo(images, light, **chunk)["normals"])
    for method in ("exact", "fast"):
        unit_or_zero(reconstruction.uncalibrated_photometric_stereo(images, method=method)["normals"])
    assert np.isfinite(photometric.render_lambertian(vectors[None], 1.0, short)).all()


def test_the_reported_short_normal():
    import metrics3d
    assert metrics3d.normal_consistency([[0, 0, 0]], [[0, 0, 1e-170]], [[0, 0, 0]], [[0, 0, 1]]) == 0.0


def test_a_light_given_as_a_column_is_one_light():
    import photometric
    normals = np.random.default_rng(0).random((4, 5, 3))
    np.testing.assert_array_equal(photometric.render_lambertian(normals, 1.0, [[1], [2], [2]]), photometric.render_lambertian(normals, 1.0, [1, 2, 2]))


@pytest.mark.parametrize("make", [
    np.ndarray.tolist, lambda a: tuple(map(tuple, a.tolist())), lambda a: np.c_[a, [5.0, 0, 9]], lambda a: np.c_[a, [5.0, 0, 9]].tolist(),
    lambda a: a.astype(np.float32), lambda a: a.astype(int), np.asfortranarray, np.ma.asarray, lambda a: a])
def test_contour_angles_take_the_same_inputs_as_before(make):
    import contours_xld
    line = np.array([[0.0, 0], [1, 1], [2, 2]])
    mixed = {"shape": (9, 9), "cs": [make(line), line[:, ::-1] * 2]}
    for angles in contours_xld.get_contour_angle_xld(mixed):
        np.testing.assert_allclose(angles, np.pi / 4)


@pytest.mark.parametrize("method", ["exact", "fast"])
@pytest.mark.parametrize("seed", range(3))
def test_black_pixels_of_a_large_picture_have_no_normal(method, seed):
    import reconstruction
    size = 900
    y, x = (np.mgrid[:size, :size] - (size - 1) / 2) / (0.4 * size)
    z = np.sqrt(np.maximum(1 - x * x - y * y, 0))
    lights = np.array([[0, 0, 1], [0.5, 0, 0.8], [0, 0.5, 0.8], [-0.5, -0.1, 0.8]]) + np.random.default_rng(seed).normal(0, 0.05, (4, 3))
    normals = np.dstack([x, y, z]) * (z > 0)[..., None]
    images = [np.clip(normals @ light, 0, None) for light in lights]
    out = reconstruction.uncalibrated_photometric_stereo(images, method=method)["normals"]
    assert not out[np.max(images, axis=0) == 0].any()
