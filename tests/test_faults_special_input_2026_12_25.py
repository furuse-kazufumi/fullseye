# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Faults met on special input, found by an outside review of 1.3.3 (2026-12-25).

Every truth here is independent of the function under test: a closed form, a finer copy of the same case, or
the input itself."""
from __future__ import annotations

import math

import numpy as np
import pytest

import api


# --- optics.pupil_psf: the side of the blur ------------------------------------------------------------ #
@pytest.mark.parametrize("shift_um", [150.0, -150.0])
def test_defocus_behind_the_focus_puts_the_light_of_the_upper_half_pupil_below(shift_um):
    """Geometry: a ray through pupil height y crosses the axis at the focus and lands at -y * shift / f."""
    import optics
    n = 128
    y, x = np.mgrid[:n, :n] - (n - 1) / 2.0
    pupil = ((x ** 2 + y ** 2 <= (n / 2.0) ** 2) & (y < 0)).astype(float)        # the half with the small row numbers
    w20 = optics.defocus_from_shift(shift_um, 0.55, 5.6)
    psf = np.asarray(optics.pupil_psf(pupil, w20, 0.55, 5.6))
    row = (psf * (np.arange(psf.shape[0]) - psf.shape[0] // 2)[:, None]).sum() * 0.55 * 5.6 * n / psf.shape[0]
    mean_height = -4.0 / (3.0 * math.pi)                                          # centroid of a half disc, in pupil radii
    assert row == pytest.approx(-mean_height * shift_um / (2 * 5.6), rel=0.03)


# --- seidel_coefficients: the Petzval radius in an image space that is not air ------------------------- #
@pytest.mark.parametrize("n_image", [1.0, 1.336, 1.5])
def test_the_petzval_radius_of_one_surface_is_the_closed_form(n_image):
    """One refracting sphere: 1 / R_petzval = -n' (n' - n) / (n n' R) -> R_petzval = -n R / (n' - n)."""
    import raytrace as RT
    inf = float("inf")
    if n_image == 1.0:                                     # a thick lens in air, against the sum over its surfaces
        s = RT.lens_system([dict(R=40.0, t=4.0, n=1.5, ap=5.0), dict(R=-60.0, t=None, n=1.0, ap=5.0)], stop=0)
        want = -1.0 / ((1.5 - 1.0) / (1.5 * 40.0) + (1.0 - 1.5) / (1.5 * -60.0))
    else:
        s = RT.lens_system([dict(R=20.0, t=None, n=n_image, ap=3.0)], stop=0, object_mm=inf)
        want = -20.0 / (n_image - 1.0)
    got = RT.seidel_coefficients(s, field=5.0)["petzval_radius"]
    assert got == pytest.approx(want, rel=1e-9)
    import lenssolve
    assert lenssolve.lens_petzval_radius(s)["radius"] == pytest.approx(got, rel=1e-9)


# --- raytrace: an object space with dispersion ---------------------------------------------------------- #
def _in_water(wavelength_um, **kw):
    import raytrace as RT
    surf = [dict(R=20.0, t=4.0, n="BK7", ap=3.0), dict(R=-20.0, t=None, n=1.0, ap=3.0)]
    return RT.lens_system(surf, stop=0, index_object="water", wavelength_um=wavelength_um, **kw)


@pytest.mark.parametrize("object_mm", [float("inf"), 300.0])
def test_another_wavelength_gives_the_lens_built_at_that_wavelength(object_mm):
    import raytrace as RT
    d = _in_water(0.5876, object_mm=object_mm)
    want = RT.paraxial_trace(_in_water(0.4861, object_mm=object_mm))
    for got in (RT.with_wavelength(d, 0.4861), RT.with_wavelength(RT.with_wavelength(d, 0.6563), 0.4861)):
        assert RT.paraxial_trace(got)["efl"] == pytest.approx(want["efl"], rel=1e-12)
        assert RT.paraxial_trace(got)["bfl"] == pytest.approx(want["bfl"], rel=1e-12)


@pytest.mark.parametrize("object_mm, field", [(float("inf"), 4.0), (300.0, 10.0)])
def test_a_trace_at_another_wavelength_gives_the_rays_and_phases_of_the_lens_built_there(object_mm, field):
    import raytrace as RT
    image = RT.paraxial_trace(_in_water(0.5876, object_mm=object_mm))["image_mm"]
    here = _in_water(0.5876, object_mm=object_mm, image_mm=image)
    there = _in_water(0.4861, object_mm=object_mm, image_mm=image)
    a, b = RT.ray_bundle(here, field=field, wavelength_um=0.4861), RT.ray_bundle(there, field=field)
    ok = np.asarray(b["valid"], bool)
    assert ok.sum() > 20
    assert np.asarray(a["image_xy"])[ok] == pytest.approx(np.asarray(b["image_xy"])[ok], abs=1e-9)
    wa, wb = (RT.opd_samples(s, field=field, size=16, **kw) for s, kw in ((here, {"wavelength_um": 0.4861}), (there, {})))
    assert np.array_equal(wa[3], wb[3]) and wb[3].sum() > 50
    assert wa[2][wa[3]] == pytest.approx(wb[2][wb[3]], abs=1e-6)


def test_a_number_for_the_object_space_stays_a_number():
    import raytrace as RT
    s = RT.lens_system([dict(R=20.0, t=None, n=1.5, ap=3.0)], stop=0, index_object=1.33)
    assert "index_object_medium" not in s
    assert RT.with_wavelength(s, 0.4861)["index_object"] == 1.33


def test_the_batched_trace_uses_the_same_object_space():
    pytest.importorskip("torch")
    import lens_gpu
    import raytrace as RT
    s = _in_water(0.5876)
    lens = lens_gpu.compile_lens(s, wavelengths=[0.4861, 0.5876])
    got = lens_gpu.opd_batch(lens, field=4.0, size=16)
    opd, valid = (np.asarray(got[k]).reshape(2, -1) for k in ("opd", "valid"))
    for i, wl in enumerate((0.4861, 0.5876)):
        px, py, want, ok = RT.opd_samples(s, field=4.0, size=16, wavelength_um=wl)
        assert np.array_equal(valid[i].astype(bool), ok) and ok.sum() > 50
        assert opd[i][ok] == pytest.approx(want[ok], abs=1e-6)


# --- camera.undistort_points: strong distortion --------------------------------------------------------- #
@pytest.mark.parametrize("dist, reach", [((-0.35, 0.12, 0.0, 0.0, 0.0), 0.9), ((0.6, 0.0, 0.0, 0.0, 0.0), 1.2),
                                         ((-0.28, 0.07, 0.002, -0.001, 0.0), 0.95), ((-0.1, 0.01, 0.0, 0.0, 0.0), 0.8)])
def test_undistort_is_the_inverse_of_distort(dist, reach):
    import camera
    K = np.array([[800.0, 0.0, 640.0], [0.0, 800.0, 360.0], [0.0, 0.0, 1.0]])
    r, t = np.meshgrid(np.linspace(0.05, reach, 20), np.linspace(0.0, 2 * np.pi, 24, endpoint=False))
    ideal = np.column_stack([640.0 + 800.0 * (r * np.cos(t)).ravel(), 360.0 + 800.0 * (r * np.sin(t)).ravel()])
    seen = np.asarray(camera.distort_points(ideal, K, dist))
    assert np.abs(np.asarray(camera.undistort_points(seen, K, dist)) - ideal).max() < 1e-6


def test_undistort_returns_a_finite_closest_point_where_no_inverse_exists():
    import camera
    K = np.array([[800.0, 0.0, 640.0], [0.0, 800.0, 360.0], [0.0, 0.0, 1.0]])
    out = np.asarray(camera.undistort_points(np.array([[2400.0, 360.0]]), K, (-0.35, 0.0, 0.0, 0.0, 0.0)))
    assert np.isfinite(out).all()


# --- fresnel_water_air: Brewster's angle from either side ---------------------------------------------- #
@pytest.mark.parametrize("direction", ["air_to_water", "water_to_air"])
def test_no_p_light_is_reflected_at_the_reported_brewster_angle(direction):
    import watermedia as WM
    b = WM.fresnel_water_air(10.0, 0.55, "p", direction)["brewster_deg"]
    assert float(np.asarray(WM.fresnel_water_air(b, 0.55, "p", direction)["R_p"])) < 1e-20


# --- equ_histo_image_rect: every pixel belongs to a block ----------------------------------------------- #
@pytest.mark.parametrize("shape", [(41, 47), (64, 65), (101, 103), (30, 50)])
@pytest.mark.parametrize("a", [0.0, 0.5, 1.0])
def test_the_last_rows_and_columns_are_equalised_too(shape, a):
    """A block of low contrast is stretched to the full range; the block at the far corner must be as well."""
    x = 0.4 + 0.1 * np.random.default_rng(3).random(shape)
    y = np.asarray(api.apply(x, "equ_histo_image_rect", a, 0.5, on_error="raise"))
    changed = np.abs(y - x) > 1e-12
    assert changed[-1].mean() > 0.5 and changed[:, -1].mean() > 0.5


# --- hx_smallest_rect2_xld, hx_fit_rectangle2_contour: a slim rectangle at any angle --------------------- #
@pytest.mark.parametrize("deg", [0.0, 3.0, 17.3, 45.0, 88.0])
@pytest.mark.parametrize("length, width", [(90.0, 2.0), (60.0, 30.0)])
def test_a_rectangle_is_its_own_smallest_rectangle(deg, length, width):
    u = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, -1]]) * [length / 2, width / 2]
    t = math.radians(deg)
    pts = np.column_stack([50 + u @ [math.sin(t), math.cos(t)], 60 + u @ [math.cos(t), -math.sin(t)]])
    c = {"shape": (101, 121), "cs": [pts]}
    area, aspect = (float(api.apply(c, n, 0.5, 0.5, on_error="raise")) for n in ("hx_smallest_rect2_xld", "hx_fit_rectangle2_contour"))
    assert area * 101 * 121 == pytest.approx(length * width, rel=1e-6)
    assert aspect == pytest.approx(width / length, rel=1e-6)


# --- equalize, equ_histo_image, equ_histo_image_rect: a uniform picture --------------------------------- #
@pytest.mark.parametrize("name", ["equalize", "equ_histo_image", "equ_histo_image_rect"])
def test_equalising_a_uniform_picture_returns_it(name):
    for c in np.linspace(0.0, 1.0, 21):
        x = np.full((40, 50), c)
        assert np.array_equal(api.apply(x, name, 0.5, 0.5, on_error="raise"), x), c


def test_the_batched_equalize_returns_a_uniform_picture_too():
    torch = pytest.importorskip("torch")
    import accel
    x = torch.stack([torch.full((1, 20, 30), 0.3), torch.linspace(0, 1, 600).view(1, 20, 30)])
    y = accel._equalize(x, 0.5, 0.5, "cpu")
    assert torch.equal(y[0], x[0]) and not torch.equal(y[1], x[1])


# --- it_crop_part: the middle stays the middle, and 1 is the whole picture ------------------------------- #
def _crop_backends():
    import backends_imgtools
    out = [("numpy", lambda x, a: np.asarray(backends_imgtools.it_crop_part(x, a, 0.5)))]
    try:
        import torch

        import accel
    except ImportError:
        return out
    return out + [("torch", lambda x, a: accel._crop_part(torch.as_tensor(x[None, None]), a, 0.5, "cpu").numpy()[0, 0])]


@pytest.mark.parametrize("shape", [(40, 41), (41, 40), (63, 64)])
def test_crop_part_keeps_the_symmetry_of_the_picture(shape):
    r, c = (np.arange(n) - (n - 1) / 2.0 for n in shape)
    x = np.exp(-(r[:, None] / 9.0) ** 2 - (c[None, :] / 9.0) ** 2)
    runs = _crop_backends()
    assert len(runs) >= 1
    for name, f in runs:
        for a in (0.3, 0.5, 0.77, 0.9):
            y = f(x, a)
            assert y == pytest.approx(y[::-1, ::-1], abs=1e-9), (name, a)
        assert np.array_equal(f(x, 1.0), x), name


# --- hx_move_region, hx_rectangle1_domain: whole pixels --------------------------------------------------- #
@pytest.mark.parametrize("a, want", [(0.6, 10), (0.4, -10), (0.7, 20), (0.8, 30), (0.55, 5), (0.507, 0)])
def test_move_region_moves_by_the_stated_number_of_pixels(a, want):
    m = np.zeros((100, 100))
    m[45:55, 45:55] = 1.0
    for ab, axis in (((a, 0.5), 1), ((0.5, a), 0)):
        y = np.asarray(api.apply(m, "hx_move_region", *ab, on_error="raise"))
        assert np.flatnonzero(y.any(axis=axis))[0] - 45 == want


@pytest.mark.parametrize("a, want", [(1.0, 90), (0.0, 20), (0.5, 55)])
def test_rectangle1_domain_has_the_stated_number_of_rows(a, want):
    y = np.asarray(api.apply(np.zeros((100, 100)), "hx_rectangle1_domain", a, a, on_error="raise"))
    assert (int(y.any(1).sum()), int(y.any(0).sum())) == (want, want)


# --- xsk_blob_doh: the edge of the picture is not a blob ---------------------------------------------------- #
@pytest.mark.parametrize("a", [0.0, 0.5])
@pytest.mark.parametrize("c", [0.3, 0.7, 1.0])
def test_a_uniform_picture_has_no_blobs(a, c):
    pytest.importorskip("skimage")
    for shape in ((40, 50), (64, 64), (41, 61)):
        assert float(api.apply(np.full(shape, c), "xsk_blob_doh", a, 0.5, on_error="raise")) == 0.0


@pytest.mark.parametrize("ground", [0.0, 0.4])
def test_five_spots_are_five_blobs_on_any_ground(ground):
    pytest.importorskip("skimage")
    r, c = np.mgrid[:120, :160]
    x = np.full((120, 160), ground)
    for y0, x0 in ((30, 30), (30, 120), (90, 40), (85, 125), (60, 80)):
        x = x + 0.5 * np.exp(-((r - y0) ** 2 + (c - x0) ** 2) / (2 * 4.0 ** 2))
    assert float(api.apply(x, "xsk_blob_doh", 0.5, 0.2, on_error="raise")) == 5.0


@pytest.mark.parametrize("centre", [(2, 40), (77, 40), (40, 1), (0, 0), (40, 78)])
def test_a_spot_on_the_border_is_one_blob(centre):
    pytest.importorskip("skimage")
    r, c = np.mgrid[:80, :80]
    x = 0.4 + 0.5 * np.exp(-((r - centre[0]) ** 2 + (c - centre[1]) ** 2) / (2 * 4.0 ** 2))
    assert float(api.apply(x, "xsk_blob_doh", 0.5, 0.2, on_error="raise")) == 1.0
