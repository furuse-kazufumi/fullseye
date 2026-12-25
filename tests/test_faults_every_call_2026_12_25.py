# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Faults met on nearly every call, found by an outside review of 1.3.3 (2026-12-25).

Every truth here is independent of the function under test: a traced ray fan, the input itself, or the
half widths the description states."""
from __future__ import annotations

import numpy as np
import pytest

import api


# --- lensimage: the PSF is not mirrored ------------------------------------------------------------- #
def _spot_centroid_mm(system, field):
    import raytrace as RT
    b = RT.ray_bundle(system, field=field, rings=24)
    pts = np.asarray(b["image_xy"])[np.asarray(b["valid"], bool)]
    assert len(pts) > 500
    return pts.mean(axis=0) - [0.0, RT.chief_ray(system, field=field)["image_y"]]


def _psf_centroid_mm(psf, pitch_um):
    r, c = np.indices(psf.shape) - (np.array(psf.shape)[:, None, None] - 1) / 2.0
    return np.array([(psf * c).sum(), (psf * r).sum()]) / psf.sum() * pitch_um * 1e-3


@pytest.mark.parametrize("field", [1.0, 1.6, -1.6])
def test_the_coma_tail_of_the_psf_lies_where_the_rays_go(field):
    """A paraboloid mirror: pure coma. The centroid of the diffraction PSF is the centroid of the rays."""
    import lensimage as LI
    import raytrace as RT
    inf = float("inf")
    s = RT.lens_system([dict(R=-200.0, k=-1.0, t=None, n=1.0, mirror=True, ap=14.0)], stop=0, object_mm=inf)
    rays = _spot_centroid_mm(s, field)
    psf = np.asarray(LI.psf_from_opd(s, field=field, pixel_pitch_um=1.5))
    got = _psf_centroid_mm(psf, 1.5)
    assert abs(rays[1]) > 4e-3 and np.sign(rays[1]) == np.sign(field)          # a tail of several micrometres, outwards
    assert got == pytest.approx(rays, abs=6e-4)


@pytest.mark.parametrize("point", [(20, 20), (20, 108), (108, 64), (64, 20)])
def test_the_coma_tail_in_a_rendered_picture_points_the_way_the_rays_point(point):
    """The same through render_through_lens: the tail of an off-axis point goes outwards, in every direction."""
    import lensimage as LI
    import raytrace as RT
    s = RT.lens_system([dict(R=-200.0, k=-1.0, t=None, n=1.0, mirror=True, ap=14.0)], stop=0, object_mm=float("inf"))
    im = np.zeros((128, 128))
    im[point] = 1.0
    out = LI.render_through_lens(im, s, pixel_pitch_um=40.0, zones=3, noise=None)
    y = np.asarray(out["image"] if isinstance(out, dict) else out, float)
    near = np.zeros_like(y, bool)
    near[max(point[0] - 12, 0):point[0] + 13, max(point[1] - 12, 0):point[1] + 13] = True
    y = np.where(near, y, 0.0)
    assert y.sum() > 0
    r, c = np.indices(y.shape)
    peak = np.array(np.unravel_index(np.argmax(y), y.shape), float)
    tail = np.array([(y * r).sum(), (y * c).sum()]) / y.sum() - peak
    outward = np.array(point, float) - 63.5
    outward /= np.linalg.norm(outward)
    assert tail @ outward > 0.02
    across = tail @ [-outward[1], outward[0]]
    assert abs(across) < 0.25 * (tail @ outward)


# --- smooth_contours_xld: the ends stay on the contour ----------------------------------------------- #
@pytest.mark.parametrize("a", [0.0, 0.5, 1.0])
def test_smoothing_a_straight_contour_keeps_it_on_its_line(a):
    line = np.column_stack([np.full(41, 20.0), np.arange(40.0, 81.0)])
    out = np.asarray(api.apply({"shape": (100, 120), "cs": [line]}, "smooth_contours_xld", a, 0.5, on_error="raise")["cs"][0])
    assert out.shape == line.shape
    assert out[:, 0] == pytest.approx(20.0, abs=1e-12)
    assert out[:, 1].min() >= 40.0 and out[:, 1].max() <= 80.0
    assert (np.diff(out[:, 1]) > 0).all()


def test_smoothing_contours_moves_with_the_contours():
    t = np.linspace(0.0, 2.5, 60)
    c = np.column_stack([60 + 20 * np.sin(t), 60 + 20 * np.cos(t)])
    one, two = (np.asarray(api.apply({"shape": (300, 300), "cs": [p]}, "smooth_contours_xld", 0.5, 0.5,
                                     on_error="raise")["cs"][0]) for p in (c, c + [40.0, 70.0]))
    assert two - one == pytest.approx(np.tile([40.0, 70.0], (60, 1)), abs=1e-9)


def test_the_blur_of_focus_stack_keeps_a_uniform_picture_uniform():
    import focus_stack as FS
    assert FS._gauss(np.full((20, 24, 3), 0.7), 2.0) == pytest.approx(0.7, abs=1e-12)


# --- simulate_motion: the picture stays where it is -------------------------------------------------- #
@pytest.mark.parametrize("a", [0.0, 0.25, 0.5, 0.75])
def test_motion_blur_does_not_move_the_picture(a):
    im = np.zeros((61, 61))
    im[30, 30] = 1.0
    r, c = np.indices(im.shape)
    for b in np.linspace(0.0, 1.0, 11):
        y = np.asarray(api.apply(im, "simulate_motion", a, float(b), on_error="raise"))
        assert y.sum() == pytest.approx(1.0, abs=1e-9)
        assert [(y * r).sum(), (y * c).sum()] == pytest.approx([30.0, 30.0], abs=1e-9), b


# --- sk_hessian: the line is bright, the ground is 0 -------------------------------------------------- #
def test_sk_hessian_answers_on_the_dark_line_and_not_beside_it():
    pytest.importorskip("skimage")
    x = np.full((60, 80), 0.8)
    x[29:31, :] = 0.2
    y = np.asarray(api.apply(x, "sk_hessian", 0.5, 0.5, on_error="raise"))
    assert y[29:31, 10:70].min() > 0.5
    assert y[:20].max() < 1e-3 and y[40:].max() < 1e-3


@pytest.mark.parametrize("c", [0.0, 0.5, 1.0])
def test_sk_hessian_of_a_uniform_picture_is_zero(c):
    pytest.importorskip("skimage")
    assert np.abs(api.apply(np.full((40, 40), c), "sk_hessian", 0.5, 0.5, on_error="raise")).max() == 0.0


# --- hx_gen_ellipse / hx_gen_rectangle2: the half widths the description states ----------------------- #
@pytest.mark.parametrize("a, b", [(0.0, 1.0), (0.25, 0.75), (0.5, 0.5), (1.0, 0.0)])
def test_the_ellipse_has_the_half_axes_the_description_states(a, b):
    y = np.asarray(api.apply(np.zeros((201, 301)), "hx_gen_ellipse", a, b, on_error="raise")) > 0.5
    rows, cols = np.nonzero(y)
    assert (cols.max() - cols.min()) / 2.0 == pytest.approx((0.1 + 0.4 * a) * 301, abs=1.0)
    assert (rows.max() - rows.min()) / 2.0 == pytest.approx((0.1 + 0.4 * b) * 201, abs=1.0)


@pytest.mark.parametrize("a", [0.0, 0.5, 1.0])
def test_the_rectangle_has_the_half_sides_the_description_states(a):
    y = np.asarray(api.apply(np.zeros((201, 301)), "hx_gen_rectangle2", a, 0.0, on_error="raise")) > 0.5
    rows, cols = np.nonzero(y)
    assert (cols.max() - cols.min()) / 2.0 == pytest.approx((0.1 + 0.4 * a) * 301, abs=1.0)
    assert (rows.max() - rows.min()) / 2.0 == pytest.approx((0.06 + 0.24 * a) * 201, abs=1.0)


def test_circle_and_ellipse_of_the_same_setting_agree_on_a_square_frame():
    z = np.zeros((101, 101))
    circle, ellipse = (np.asarray(api.apply(z, n, 0.5, 0.5, on_error="raise")) for n in ("hx_gen_circle", "hx_gen_ellipse"))
    assert circle.sum() > 0 and np.abs(circle - ellipse).sum() <= 8


# --- robinson_dir: the numbers go round the compass -------------------------------------------------- #
@pytest.mark.parametrize("name", ["robinson_dir", "kirsch_dir"])
def test_the_direction_number_steps_by_one_for_every_45_degrees(name):
    r, c = np.indices((41, 41)) - 20.0
    got = []
    for k in range(8):                                        # an edge whose bright side turns by 45 degrees a step
        t = np.pi / 4 * k
        side = np.cos(t) * -r - np.sin(t) * c                 # up, up-left, left, ...
        x = np.clip(0.5 + 0.05 * side, 0.0, 1.0)
        got.append(int(round(float(api.apply(x, name, 0.5, 0.5, on_error="raise")[20, 20]) * 7)))
    assert len(got) == 8 and sorted(got) == list(range(8))
    assert set((np.diff(got + got[:1]) % 8).tolist()) == {1}


# --- xsp_wiener, xsk_richardson_lucy: the outside of the picture is not black ------------------------- #
@pytest.mark.parametrize("a", [0.0, 0.5, 1.0])
def test_wiener_keeps_a_ramp_at_the_border_as_bright_as_it_was(a):
    x = np.tile(np.linspace(0.7, 0.8, 64), (48, 1))
    x = x + 0.01 * np.random.default_rng(0).standard_normal(x.shape)
    y = np.asarray(api.apply(x, "xsp_wiener", a, 0.5, on_error="raise"))
    ring = np.ones_like(x, bool)
    ring[4:-4, 4:-4] = False
    assert np.abs(y - x)[ring].max() < 0.05


@pytest.mark.parametrize("c", [0.0, 0.5, 1.0])
def test_wiener_returns_a_uniform_picture_unchanged(c):
    x = np.full((24, 32), c)
    assert np.array_equal(api.apply(x, "xsp_wiener", 0.5, 0.5, on_error="raise"), x)


@pytest.mark.parametrize("a", [0.0, 0.5, 1.0])
def test_richardson_lucy_does_not_see_the_end_of_the_picture(a):
    """A uniform picture stays uniform, and a picture continued by its mirror image gives the same pixels."""
    pytest.importorskip("skimage")
    y = np.asarray(api.apply(np.full((40, 48), 0.5), "xsk_richardson_lucy", a, 0.5, on_error="raise"))
    assert y == pytest.approx(0.5, abs=1e-9)
    x = 0.2 + 0.6 * np.random.default_rng(1).random((40, 48))
    wide = np.pad(x, 40, mode="symmetric")
    one, two = (np.asarray(api.apply(p, "xsk_richardson_lucy", a, 0.5, on_error="raise")) for p in (x, wide))
    assert one == pytest.approx(two[40:-40, 40:-40], abs=1e-9)


# --- xpil_find_edges, xpil_emboss, xpil_contour: no frame of the photograph --------------------------- #
@pytest.mark.parametrize("name, flat", [("xpil_find_edges", 0.0), ("xpil_emboss", 0.5), ("xpil_contour", 1.0)])
def test_the_outermost_pixel_is_filtered_too(name, flat):
    pytest.importorskip("PIL")
    for c in (0.2, 0.8):
        y = np.asarray(api.apply(np.full((30, 40), c), name, 0.5, 0.5, on_error="raise"))
        assert y.shape == (30, 40)
        assert y == pytest.approx(flat, abs=0.01)
    x = np.random.default_rng(2).random((30, 40))
    one, two = (np.asarray(api.apply(p, name, 0.5, 0.5, on_error="raise")) for p in (x, np.pad(x, 5, mode="edge")))
    assert np.array_equal(one, two[5:-5, 5:-5])
