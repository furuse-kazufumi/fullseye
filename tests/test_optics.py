# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""optics — closed-form ground truth, sign conventions, and the fail-closed contract.

Every operator in :mod:`optics` is a *calculation with a known answer*, so this
suite is built around exact identities rather than golden files: the thin-lens
reciprocal, ``det(ABCD) = 1`` in a single medium, the first Airy zero at
``1.2197*lambda*N``, the diffraction MTF's textbook 0.391 at half cutoff, a
Gaussian PSF's ``exp(-2*pi^2*sigma^2*f^2)``, Malus's law, and — the check that
actually catches sign slips — the Jones and Mueller families agreeing on the
same Stokes vector for every element kind.

Scale invariance is tested in two independent ways wherever the physics has a
scale (two f-numbers, two wavelengths, two pixel pitches, two grid sizes), so a
unit mix-up cannot hide behind a single lucky constant.

The classes at the end pin the bugs the 2026-09-01 adversarial pass found, each
with the minimal reproduction that exposed it.
"""
import os
import sys
import warnings

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import optics as O  # noqa: E402
import opsoptics  # noqa: E402

from conftest import requires_backend


# --------------------------------------------------------------------------- #
# geometric: thin lens                                                         #
# --------------------------------------------------------------------------- #
def test_thin_lens_reproduces_the_gaussian_conjugate_equation():
    r = O.thin_lens(50.0, 200.0)
    assert r["image_mm"] == pytest.approx(200.0 / 3.0, rel=1e-12)
    assert r["magnification"] == pytest.approx(-1.0 / 3.0, rel=1e-12)
    assert r["working_distance_mm"] == pytest.approx(200.0 + 200.0 / 3.0, rel=1e-12)


@pytest.mark.parametrize("f", [10.0, 50.0, 135.0])
@pytest.mark.parametrize("ratio", [1.5, 2.0, 3.0, 10.0, 100.0])
def test_thin_lens_satisfies_1_over_f_at_every_scale(f, ratio):
    """1/f = 1/s_o + 1/s_i to machine precision, for two decades of focal length."""
    s_o = f * ratio
    r = O.thin_lens(f, s_o)
    assert 1.0 / f - 1.0 / s_o - 1.0 / r["image_mm"] == pytest.approx(0.0, abs=1e-12)


def test_thin_lens_1to1_conjugate_is_at_2f():
    r = O.thin_lens(50.0, 100.0)
    assert r["image_mm"] == pytest.approx(100.0, rel=1e-12)
    assert r["magnification"] == pytest.approx(-1.0, rel=1e-12)


def test_thin_lens_sign_convention_virtual_images():
    """Negative image distance = virtual image; positive magnification = upright."""
    diverging = O.thin_lens(-50.0, 200.0)          # a negative lens: always virtual
    assert diverging["image_mm"] == pytest.approx(-40.0, rel=1e-12)
    assert diverging["magnification"] > 0          # upright
    magnifier = O.thin_lens(50.0, 25.0)            # object inside the focal length
    assert magnifier["image_mm"] == pytest.approx(-50.0, rel=1e-12)
    assert magnifier["magnification"] == pytest.approx(2.0, rel=1e-12)


def test_thin_lens_refuses_the_degenerate_cases():
    with pytest.raises(ValueError, match="focal_mm must not be 0"):
        O.thin_lens(0.0, 200.0)
    with pytest.raises(ValueError, match="images at infinity"):
        O.thin_lens(50.0, 50.0)                    # object at the front focus
    with pytest.raises(ValueError, match="object_mm must be > 0"):
        O.thin_lens(50.0, 0.0)
    with pytest.raises(ValueError, match="must be finite"):
        O.thin_lens(50.0, float("nan"))


# --------------------------------------------------------------------------- #
# geometric: ABCD ray transfer                                                 #
# --------------------------------------------------------------------------- #
def test_abcd_free_space_is_the_textbook_matrix():
    m = O.abcd_matrix([("free", 100.0)])
    assert np.allclose(m, [[1.0, 100.0], [0.0, 1.0]], atol=0)


@pytest.mark.parametrize("system", [
    [("free", 100.0)],
    [("lens", 50.0), ("free", 50.0)],
    [("free", 25.0), ("lens", -75.0), ("free", 10.0), ("mirror", 200.0)],
    [("interface", 1.0, 1.5), ("free", 10.0), ("interface", 1.5, 1.0)],
])
def test_abcd_determinant_is_one_in_a_single_medium(system):
    """det(M) = n_in/n_out, so it is exactly 1 whenever the system starts and
    ends in the same medium — the cheapest self-check an ABCD matrix has."""
    m = O.abcd_matrix(system)
    assert float(np.linalg.det(m)) == pytest.approx(1.0, abs=1e-12)


def test_abcd_determinant_reports_the_index_ratio_across_an_interface():
    for n2 in (1.33, 1.5, 2.4):
        m = O.abcd_matrix([("interface", 1.0, n2)])
        assert float(np.linalg.det(m)) == pytest.approx(1.0 / n2, rel=1e-12)
        m2 = O.abcd_matrix([("curved", 1.0, n2, 50.0)])
        assert float(np.linalg.det(m2)) == pytest.approx(1.0 / n2, rel=1e-12)


@pytest.mark.parametrize("f1,f2,d", [(100.0, 200.0, 50.0), (-80.0, 40.0, 12.5)])
def test_abcd_two_lenses_compose_to_the_classical_combined_power(f1, f2, d):
    m = O.abcd_matrix([("lens", f1), ("free", d), ("lens", f2)])
    assert -float(m[1, 0]) == pytest.approx(
        1.0 / f1 + 1.0 / f2 - d / (f1 * f2), rel=1e-12)


def test_abcd_lens_between_two_focal_lengths_is_the_fourier_geometry():
    f = 50.0
    m = O.abcd_matrix([("free", f), ("lens", f), ("free", f)])
    assert np.allclose(m, [[0.0, f], [-1.0 / f, 0.0]], atol=1e-12)


def test_abcd_element_order_is_the_order_light_meets_them():
    """A lens then 100 mm of glass-free space is not the same as the reverse."""
    a = O.abcd_matrix([("lens", 50.0), ("free", 100.0)])
    b = O.abcd_matrix([("free", 100.0), ("lens", 50.0)])
    assert not np.allclose(a, b)
    assert np.allclose(a, np.array([[1.0, 100.0], [0.0, 1.0]])
                       @ np.array([[1.0, 0.0], [-1.0 / 50.0, 1.0]]))


def test_abcd_refuses_malformed_systems():
    with pytest.raises(ValueError, match="system is empty"):
        O.abcd_matrix([])
    with pytest.raises(ValueError, match="unknown kind"):
        O.abcd_matrix([("prism", 1.0)])
    with pytest.raises(ValueError, match="takes 1 parameter"):
        O.abcd_matrix([("free", 1.0, 2.0)])
    with pytest.raises(ValueError, match="must be >= 0"):
        O.abcd_matrix([("free", -1.0)])
    with pytest.raises(ValueError, match="must not be 0"):
        O.abcd_matrix([("lens", 0.0)])
    with pytest.raises(ValueError, match="must be > 0"):
        O.abcd_matrix([("interface", 1.0, 0.0)])
    with pytest.raises(ValueError, match="exceeds the 1024 cap"):
        O.abcd_matrix([("free", 1.0)] * 5000)
    with pytest.raises(ValueError, match="must be a sequence"):
        O.abcd_matrix("free")


def test_abcd_trace_free_space_and_lens_behave_as_rays_do():
    free = O.abcd_matrix([("free", 100.0)])
    r = O.abcd_trace(free, height_mm=1.0, angle_mrad=10.0)
    assert r["height_mm"] == pytest.approx(1.0 + 100.0 * 0.010, rel=1e-12)
    assert r["angle_mrad"] == pytest.approx(10.0, rel=1e-12)
    assert r["determinant"] == pytest.approx(1.0, abs=1e-12)
    lens = O.abcd_matrix([("lens", 50.0)])
    r2 = O.abcd_trace(lens, height_mm=2.0, angle_mrad=0.0)
    assert r2["height_mm"] == pytest.approx(2.0, rel=1e-12)
    # a ray parallel to the axis is bent by -y/f, so it crosses at exactly f
    assert r2["angle_mrad"] * 1e-3 == pytest.approx(-2.0 / 50.0, rel=1e-12)


def test_abcd_trace_flags_a_conjugate_plane():
    imaging = O.abcd_matrix([("free", 100.0), ("lens", 50.0), ("free", 100.0)])
    assert O.abcd_trace(imaging)["imaging"] is True
    assert O.abcd_trace(imaging, 1.0, 0.0)["height_mm"] == pytest.approx(-1.0, rel=1e-12)
    assert O.abcd_trace(O.abcd_matrix([("free", 10.0)]))["imaging"] is False


def test_abcd_trace_refuses_non_2x2_and_singular_matrices():
    with pytest.raises(ValueError, match=r"must be \(2, 2\)"):
        O.abcd_trace(np.eye(3))
    with pytest.raises(ValueError, match="singular"):
        O.abcd_trace(np.zeros((2, 2)))


# --------------------------------------------------------------------------- #
# geometric: depth of field, relative illumination                             #
# --------------------------------------------------------------------------- #
def test_depth_of_field_hyperfocal_matches_the_closed_form():
    r = O.depth_of_field(50.0, 8.0, 2000.0, 0.03)
    h = 50.0 ** 2 / (8.0 * 0.03) + 50.0
    assert r["hyperfocal_mm"] == pytest.approx(h, rel=1e-12)
    assert r["near_mm"] < 2000.0 < r["far_mm"]
    assert r["depth_mm"] == pytest.approx(r["far_mm"] - r["near_mm"], rel=1e-12)


@pytest.mark.parametrize("f,n,c", [(50.0, 8.0, 0.03), (12.0, 2.8, 0.005)])
def test_depth_of_field_near_limit_at_the_hyperfocal_is_exactly_half(f, n, c):
    """Focus at H and everything from H/2 to infinity is acceptably sharp."""
    h = f * f / (n * c) + f
    r = O.depth_of_field(f, n, h, c)
    assert r["near_mm"] == pytest.approx(h / 2.0, rel=1e-12)
    assert r["far_is_infinite"] is True
    assert np.isinf(r["far_mm"]) and np.isinf(r["depth_mm"])   # documented contract


def test_depth_of_field_halving_the_circle_of_confusion_doubles_the_hyperfocal():
    a = O.depth_of_field(50.0, 8.0, 2000.0, 0.03)
    b = O.depth_of_field(50.0, 8.0, 2000.0, 0.015)
    assert (b["hyperfocal_mm"] - 50.0) == pytest.approx(
        2.0 * (a["hyperfocal_mm"] - 50.0), rel=1e-12)
    assert b["depth_mm"] < a["depth_mm"]


def test_depth_of_field_refuses_impossible_geometry():
    with pytest.raises(ValueError, match="must be greater than focal_mm"):
        O.depth_of_field(50.0, 8.0, 50.0, 0.03)
    with pytest.raises(ValueError, match="f_number must be > 0"):
        O.depth_of_field(50.0, 0.0, 2000.0, 0.03)


def test_relative_illumination_is_the_cosine_fourth_law():
    curve = O.relative_illumination(60.0, 7, 4.0)
    assert curve.shape == (7, 2)
    assert curve[0, 0] == 0.0 and curve[0, 1] == pytest.approx(1.0, abs=0)
    assert curve[-1, 0] == pytest.approx(60.0)
    assert curve[-1, 1] == pytest.approx(1.0 / 16.0, rel=1e-12)   # cos^4(60) = 1/16
    at45 = O.relative_illumination(45.0, 2, 4.0)
    assert at45[-1, 1] == pytest.approx(0.25, rel=1e-12)          # cos^4(45) = 1/4
    assert np.all(np.diff(curve[:, 1]) < 0)                       # monotone


def test_relative_illumination_exponent_selects_the_falloff_law():
    cos3 = O.relative_illumination(60.0, 2, 3.0)[-1, 1]
    assert cos3 == pytest.approx(0.125, rel=1e-12)                # cos^3(60) = 1/8
    assert O.relative_illumination(60.0, 2, 0.0)[-1, 1] == pytest.approx(1.0)


def test_relative_illumination_refuses_the_degenerate_field():
    with pytest.raises(ValueError, match=r"must be in \(0, 90\)"):
        O.relative_illumination(90.0)
    with pytest.raises(ValueError, match=r"must be in \[2, 4096\]"):
        O.relative_illumination(20.0, 10 ** 9)
    with pytest.raises(ValueError, match="exponent must be >= 0"):
        O.relative_illumination(20.0, 8, -1.0)


# --------------------------------------------------------------------------- #
# wave: Airy, angular spectrum, Fraunhofer, Gaussian beam                      #
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("lam,fn", [(0.55, 5.6), (1.064, 2.8), (0.4, 11.0)])
def test_airy_first_dark_ring_is_at_1p2197_lambda_f(lam, fn):
    """The first zero of J1 at 3.8317 puts the ring at 1.2197*lambda*N — checked
    at three wavelength/aperture combinations so no single constant can hide a
    unit error."""
    expect = 1.2197 * lam * fn
    pitch = expect / 40.0                       # ~40 samples to the first ring
    img = O.airy_pattern(401, lam, fn, pitch)
    row = img[200, 200:]
    mins = [i for i in range(1, 120) if row[i] < row[i - 1] and row[i] < row[i + 1]]
    assert mins, "no dark ring found"
    assert mins[0] * pitch == pytest.approx(expect, rel=0.02)


def test_airy_peak_is_analytically_one_and_the_pattern_is_symmetric():
    img = O.airy_pattern(65, 0.55, 5.6, 0.05)
    assert img[32, 32] == 1.0                   # the v -> 0 limit, not 0/0
    assert np.isfinite(img).all()
    assert np.abs(img - img[::-1, :]).max() < 1e-15
    assert np.abs(img - img[:, ::-1]).max() < 1e-15
    assert img.max() == 1.0


def test_airy_refuses_oversized_grids_and_bad_units():
    with pytest.raises(ValueError, match=r"must be in \[2, 4096\]"):
        O.airy_pattern(10 ** 9)
    with pytest.raises(ValueError, match="wavelength_um must be > 0"):
        O.airy_pattern(16, 0.0)
    with pytest.raises(ValueError, match="pixel_pitch_um must be > 0"):
        O.airy_pattern(16, 0.55, 5.6, -1.0)


def _band_limited_field(n=64, seed=0):
    """A smooth complex field with no evanescent content at pitch=1um/550nm."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:n, 0:n] / n
    amp = np.exp(-((y - 0.5) ** 2 + (x - 0.5) ** 2) / 0.05)
    return amp * np.exp(2j * np.pi * (0.1 * x + 0.07 * y)) + 0.01 * rng.random((n, n))


def test_angular_spectrum_zero_distance_is_the_exact_identity():
    f = _band_limited_field()
    out = O.angular_spectrum_propagate(f, 0.55, 0.0, 1.0)
    assert np.array_equal(out, f.astype(np.complex128))


def test_angular_spectrum_round_trip_returns_the_field():
    f = _band_limited_field()
    a = O.angular_spectrum_propagate(f, 0.55, 250.0, 1.0)
    b = O.angular_spectrum_propagate(a, 0.55, -250.0, 1.0)
    assert np.linalg.norm(b - f) / np.linalg.norm(f) < 1e-12
    assert not np.allclose(a, f)                 # it really did propagate


@pytest.mark.parametrize("lam,pitch", [(0.55, 1.0), (1.064, 2.0)])
def test_angular_spectrum_conserves_power_and_composes(lam, pitch):
    f = _band_limited_field()
    p0 = float((np.abs(f) ** 2).sum())
    one = O.angular_spectrum_propagate(f, lam, 300.0, pitch)
    assert float((np.abs(one) ** 2).sum()) == pytest.approx(p0, rel=1e-10)
    # two 150 um hops == one 300 um hop (the transfer function is a group)
    half = O.angular_spectrum_propagate(f, lam, 150.0, pitch)
    twice = O.angular_spectrum_propagate(half, lam, 150.0, pitch)
    assert np.linalg.norm(twice - one) / np.linalg.norm(one) < 1e-12


def test_angular_spectrum_refuses_degenerate_fields():
    with pytest.raises(ValueError, match="at least 2x2"):
        O.angular_spectrum_propagate(np.ones((1, 5), dtype=complex))
    with pytest.raises(ValueError, match="non-finite"):
        O.angular_spectrum_propagate(np.full((4, 4), np.nan, dtype=complex))
    with pytest.raises(ValueError, match="wavelength_um must be > 0"):
        O.angular_spectrum_propagate(np.ones((4, 4), dtype=complex), 0.0)


@pytest.mark.parametrize("n,w", [(64, 4), (64, 8), (128, 16)])
def test_fraunhofer_slit_zeros_land_on_the_dft_bins(n, w):
    """A boxcar of width w in an n-point DFT vanishes exactly at bins k*n/w."""
    ap = np.zeros((n, n))
    ap[:, (n - w) // 2:(n + w) // 2] = 1.0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        img = O.fraunhofer_pattern(ap, 0.55, 100.0, 10.0)
    centre = img[n // 2]
    assert centre[n // 2] == 1.0
    for k in (1, 2):
        if n // 2 + k * n // w < n:
            assert centre[n // 2 + k * n // w] == pytest.approx(0.0, abs=1e-24)
            assert centre[n // 2 - k * n // w] == pytest.approx(0.0, abs=1e-24)
    assert np.abs(img[:, 1:] - img[:, :0:-1]).max() < 1e-14      # symmetric


def test_fraunhofer_warns_when_the_far_field_condition_fails():
    ap = np.zeros((64, 64))
    ap[24:40, 24:40] = 1.0
    with pytest.warns(RuntimeWarning, match="Fresnel number"):
        O.fraunhofer_pattern(ap, 0.55, 0.01, 10.0)              # 10 um away
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        O.fraunhofer_pattern(ap, 0.55, 100000.0, 10.0)          # 100 m away: fine


def test_fraunhofer_refuses_an_opaque_or_negative_aperture():
    with pytest.raises(ValueError, match="entirely opaque"):
        O.fraunhofer_pattern(np.zeros((8, 8)))
    with pytest.raises(ValueError, match="negative value"):
        O.fraunhofer_pattern(-np.ones((8, 8)))


# --------------------------------------------------------------------------- #
# wave: pupil-shape PSF (any aperture + defocus), added 2026-09-15             #
# --------------------------------------------------------------------------- #
def _disc(n, frac=1.0):
    c = (n - 1) / 2.0
    y, x = np.mgrid[0:n, 0:n]
    return (np.hypot(y - c, x - c) <= frac * n / 2.0).astype(float)


def _w_band(n, thickness=0.18, amp=0.22, y0=0.15):
    """A W-shaped horizontal band inside the grid — the cuttlefish bright-light
    pupil (Mäthger et al., Vision Res. 83:19, 2013) as a structural, asymmetric
    test pupil: mirror-symmetric left/right, not top/bottom."""
    c = (n - 1) / 2.0
    y, x = np.mgrid[0:n, 0:n]
    u = (x - c) / (n / 2.0)
    v = (y - c) / (n / 2.0)
    tri = np.abs(np.abs(u) - 0.5) * 2.0
    top = y0 + amp * tri
    return ((v <= top) & (v >= top - thickness) & (np.hypot(u, v) <= 1.0)).astype(float)


def _first_radial_min_um(psf, dx_um):
    """First local minimum along the centre row, parabolically interpolated (the
    integer-sample search alone is 2.5 % coarse at oversample 8 — measured)."""
    c = psf.shape[0] // 2
    row = psf[c, c:]
    i = next(k for k in range(1, len(row) - 1) if row[k] < row[k - 1] and row[k] < row[k + 1])
    a, b, d = row[i - 1], row[i], row[i + 1]
    off = 0.5 * (a - d) / (a - 2.0 * b + d)
    return (i + off) * dx_um


@pytest.mark.parametrize("lam,fn", [(0.55, 5.6), (0.4, 11.0), (1.064, 2.8)])
def test_pupil_psf_of_a_full_circle_is_the_airy_pattern(lam, fn):
    """A circle filling the grid puts the first dark ring at 1.2197 lambda N, both
    on the fine grid (spacing lambda N n / M) and — the units check — after
    binning to a pixel pitch given in micrometres."""
    n, ov = 64, 16                 # ring at 19.5 samples: the parabolic minimum is
    psf = O.pupil_psf(_disc(n), 0.0, lam, fn, ov)   # exact here, 1.5 % biased at 8 (measured)
    assert psf.shape == (n * ov, n * ov) and psf.sum() == pytest.approx(1.0, abs=1e-12)
    dx = lam * fn * n / psf.shape[0]
    expect = 1.2197 * lam * fn
    assert _first_radial_min_um(psf, dx) == pytest.approx(expect, rel=0.005)
    pitch = lam * fn / 8.0
    binned = O.pupil_psf(_disc(n), 0.0, lam, fn, ov, pixel_pitch_um=pitch)
    assert binned.shape[0] % 2 == 1 and binned.sum() == pytest.approx(1.0, abs=1e-12)
    # the parabolic minimum on a 9.8-pixel ring is 2.1 % coarse (measured) — a
    # sampling effect, not a unit error (a unit slip is 10x+)
    assert _first_radial_min_um(binned, pitch) == pytest.approx(expect, rel=0.05)
    assert np.abs(binned - binned[::-1, ::-1]).max() < 1e-15     # area binning is symmetric
    # and it agrees with the closed-form Airy op at the same sampling
    airy = O.airy_pattern(binned.shape[0], lam, fn, pitch)
    assert np.corrcoef(airy.ravel(), binned.ravel())[0, 1] > 0.999


@pytest.mark.parametrize("w20,strehl", [(0.25, 0.8106), (0.5, 0.4053), (0.75, 0.0901), (1.0, 0.0)])
def test_pupil_psf_defocus_on_axis_intensity_is_sinc_squared(w20, strehl):
    """Pure defocus W20 rho^2 on a circular pupil: I(0)/I_unaberrated(0) =
    [sin(pi W20)/(pi W20)]^2 — 0 at exactly one wave (the dark-centred spot)."""
    ref = O.pupil_psf(_disc(64), 0.0, 0.55, 5.6, 8)
    out = O.pupil_psf(_disc(64), w20, 0.55, 5.6, 8)
    c = ref.shape[0] // 2
    assert out[c, c] / ref[c, c] == pytest.approx(strehl, abs=0.01)


def test_defocus_from_shift_is_the_seidel_w20_and_scales_correctly():
    lam, fn = 0.55, 5.6
    assert O.defocus_from_shift(8.0 * lam * fn * fn, lam, fn) == pytest.approx(1.0, rel=1e-12)
    assert O.defocus_from_shift(-8.0 * lam * fn * fn, lam, fn) == pytest.approx(-1.0, rel=1e-12)
    w = O.defocus_from_shift(100.0, lam, fn)
    assert O.defocus_from_shift(200.0, lam, fn) == pytest.approx(2.0 * w, rel=1e-12)
    assert O.defocus_from_shift(100.0, 2.0 * lam, fn) == pytest.approx(0.5 * w, rel=1e-12)
    assert O.defocus_from_shift(100.0, lam, 2.0 * fn) == pytest.approx(0.25 * w, rel=1e-12)
    assert O.defocus_from_shift(250.0, 0.55, 1.5) == pytest.approx(25.2525, rel=1e-4)
    with pytest.raises(ValueError, match="shift_um must be finite"):
        O.defocus_from_shift(float("nan"))
    with pytest.raises(ValueError, match="f_number must be > 0"):
        O.defocus_from_shift(10.0, 0.55, 0.0)


def test_pupil_psf_sign_of_defocus_mirrors_an_asymmetric_pupil_psf():
    """PSF(-W)(x) == PSF(+W)(-x) exactly (conjugate pupil function); for the W
    band the two differ (the blur shows which way the focus is off), for a
    circle they are identical (a symmetric pupil cannot tell). The grid centre
    is sample M//2, so the mirror is about that sample (index 0 has no partner)."""
    lam, fn = 0.55, 5.6
    wp = _w_band(128)
    plus = O.pupil_psf(wp, 2.0, lam, fn, 4)
    minus = O.pupil_psf(wp, -2.0, lam, fn, 4)
    assert np.abs(plus[1:, 1:] - minus[1:, 1:][::-1, ::-1]).max() < 1e-12
    assert np.abs(plus - minus).max() > 1e-6 * plus.max()
    cp = O.pupil_psf(_disc(128), 2.0, lam, fn, 4)
    cm = O.pupil_psf(_disc(128), -2.0, lam, fn, 4)
    assert np.abs(cp - cm).max() < 1e-15
    # the W is left/right symmetric, so its PSF is too; and not top/bottom
    assert np.abs(plus[1:, 1:] - plus[1:, 1:][:, ::-1]).max() < 1e-12
    assert np.abs(plus[1:, 1:] - plus[1:, 1:][::-1, :]).max() > 1e-6 * plus.max()


@pytest.mark.parametrize("k", [1, 2, 3])
def test_pupil_psf_rotating_the_pupil_rotates_the_psf(k):
    """Rotation gate (the asymmetry must be the pupil's, not the grid's): a
    90-degree rotation of the W pupil rotates its PSF by the same angle."""
    wp = _w_band(96)
    base = O.pupil_psf(wp, 1.5, 0.55, 5.6, 4)
    rot = O.pupil_psf(np.rot90(wp, k), 1.5, 0.55, 5.6, 4)
    assert np.abs(rot[1:, 1:] - np.rot90(base[1:, 1:], k)).max() < 1e-12


def test_pupil_psf_refuses_what_it_cannot_mean():
    with pytest.raises(ValueError, match="must be square"):
        O.pupil_psf(np.ones((8, 16)))
    with pytest.raises(ValueError, match="negative value"):
        O.pupil_psf(-np.ones((8, 8)))
    with pytest.raises(ValueError, match="entirely opaque"):
        O.pupil_psf(np.zeros((8, 8)))
    with pytest.raises(ValueError, match="aliased"):
        O.pupil_psf(_disc(32), 20.0)                 # 2.3 waves per sample at the edge
    with pytest.raises(ValueError, match="coarser than the pixel pitch"):
        O.pupil_psf(_disc(32), 0.0, 0.55, 5.6, 1, pixel_pitch_um=0.5)   # dx 3.08 um
    with pytest.raises(ValueError, match="MAX_PUPIL_FFT"):
        O.pupil_psf(_disc(512), 0.0, 0.55, 5.6, 64)
    with pytest.raises(ValueError, match="opd_waves must have the pupil's shape"):
        O.pupil_psf(_disc(16), 0.0, opd_waves=np.zeros((8, 8)))
    with pytest.raises(ValueError, match="defocus_waves must be finite"):
        O.pupil_psf(_disc(16), float("inf"))
    with pytest.raises(ValueError, match="oversample must be in"):
        O.pupil_psf(_disc(16), 0.0, oversample=0)
    # an OPD map is accepted and is what defocus_waves does by hand
    n = 32
    c = (n - 1) / 2.0
    ax = (np.arange(n) - c) * (2.0 / n)
    opd = 0.5 * (ax[:, None] ** 2 + ax[None, :] ** 2)
    a = O.pupil_psf(_disc(n), 0.5, 0.55, 5.6, 4)
    b = O.pupil_psf(_disc(n), 0.0, 0.55, 5.6, 4, opd_waves=opd)
    assert np.abs(a - b).max() < 1e-15


def test_pupil_blur_is_the_identity_at_focus_and_the_psf_for_a_delta():
    lam, fn, pitch, ov = 0.55, 1.5, 5.0, 8          # lambda N = 0.8 um on a 5 um pixel
    edge = np.zeros((40, 40))
    edge[:, 20:] = 1.0
    out = O.pupil_blur(edge, _disc(64), 0.0, lam, fn, pitch, ov)
    assert out.shape == edge.shape
    assert np.abs(out - edge).max() < 0.03                 # measured 0.021 (Airy tails)
    assert out.sum() == pytest.approx(edge.sum(), rel=1e-9)
    const = np.full((30, 30), 3.0)
    assert np.abs(O.pupil_blur(const, _disc(64), 3.0, lam, fn, pitch, ov) - 3.0).max() < 1e-12
    delta = np.zeros((41, 41))
    delta[20, 20] = 1.0
    kern = O.pupil_psf(_disc(64), 3.0, lam, fn, ov, pixel_pitch_um=pitch)
    resp = O.pupil_blur(delta, _disc(64), 3.0, lam, fn, pitch, ov)
    h = kern.shape[0] // 2
    assert h < 20
    assert np.abs(resp[20 - h:21 + h, 20 - h:21 + h] - kern).max() < 1e-12
    # defocus really blurs: the edge is no longer a step
    blurred = O.pupil_blur(edge, _disc(64), 3.0, lam, fn, pitch, ov)
    assert 0.2 < np.abs(np.diff(blurred[20])).max() < 0.9
    with pytest.raises(ValueError, match="non-finite"):
        O.pupil_blur(np.full((8, 8), np.nan), _disc(16))
    with pytest.raises(ValueError, match="entirely opaque"):
        O.pupil_blur(edge, np.zeros((8, 8)))


@pytest.mark.parametrize("w0,lam,n", [(100.0, 1.064, 1.0), (25.0, 0.633, 1.33)])
def test_gaussian_beam_rayleigh_range_identities(w0, lam, n):
    """At z = zR: spot sqrt(2)*w0, wavefront radius 2*zR, Gouy exactly 45 deg."""
    at0 = O.gaussian_beam(w0, lam, 0.0, n)
    zr = at0["rayleigh_mm"]
    assert zr == pytest.approx(np.pi * w0 * w0 * n / lam * 1e-3, rel=1e-12)
    assert at0["radius_um"] == pytest.approx(w0, rel=1e-12)
    assert np.isinf(at0["wavefront_radius_mm"])                  # documented
    assert at0["curvature_per_mm"] == 0.0
    assert at0["gouy_deg"] == pytest.approx(0.0, abs=1e-12)
    at = O.gaussian_beam(w0, lam, zr, n)
    assert at["radius_um"] == pytest.approx(np.sqrt(2.0) * w0, rel=1e-12)
    assert at["wavefront_radius_mm"] == pytest.approx(2.0 * zr, rel=1e-12)
    assert at["gouy_deg"] == pytest.approx(45.0, rel=1e-12)
    assert at["curvature_per_mm"] == pytest.approx(1.0 / (2.0 * zr), rel=1e-12)


def test_gaussian_beam_parameter_product_and_converging_side():
    for w0, lam, n in ((100.0, 1.064, 1.0), (25.0, 0.633, 1.33), (5.0, 0.4, 1.0)):
        g = O.gaussian_beam(w0, lam, 0.0, n)
        # w0 * theta = lambda / (pi * n), the diffraction-limited invariant
        assert w0 * g["divergence_mrad"] * 1e-3 == pytest.approx(
            lam / (np.pi * n), rel=1e-12)
    before = O.gaussian_beam(100.0, 1.064, -29.526246744264974, 1.0)
    assert before["wavefront_radius_mm"] < 0                     # converging
    assert before["gouy_deg"] < 0


def test_gaussian_beam_refuses_non_physical_parameters():
    with pytest.raises(ValueError, match="waist_um must be > 0"):
        O.gaussian_beam(0.0)
    with pytest.raises(ValueError, match="n_medium must be > 0"):
        O.gaussian_beam(100.0, 1.064, 0.0, 0.0)


# --------------------------------------------------------------------------- #
# imaging quality: MTF and wavefront                                           #
# --------------------------------------------------------------------------- #
def test_psf_to_mtf_of_a_delta_is_flat_at_one():
    psf = np.zeros((64, 64))
    psf[0, 0] = 1.0
    curve = O.psf_to_mtf(psf, 1.0)
    assert curve.shape[1] == 2
    assert np.abs(curve[:, 1] - 1.0).max() == 0.0


@pytest.mark.parametrize("n,sigma,tol", [(128, 2.0, 1e-3), (64, 1.5, 1e-3),
                                         (256, 3.0, 1e-3)])
def test_psf_to_mtf_of_a_gaussian_matches_the_closed_form(n, sigma, tol):
    """MTF of a Gaussian PSF is exp(-2*pi^2*sigma^2*f^2); checked at three
    (grid, sigma) scales so the radial averaging cannot pass by coincidence."""
    ax = np.fft.fftfreq(n) * n
    yy, xx = np.meshgrid(ax, ax, indexing="ij")
    psf = np.exp(-(yy ** 2 + xx ** 2) / (2.0 * sigma ** 2))
    psf /= psf.sum()
    curve = O.psf_to_mtf(psf, 1.0)
    f_per_px = curve[:, 0] / 1e3                # cycles/mm -> cycles/um == /px
    assert np.abs(curve[:, 1] - np.exp(-2.0 * np.pi ** 2 * sigma ** 2
                                       * f_per_px ** 2)).max() < tol


def test_psf_to_mtf_frequency_axis_scales_with_the_pixel_pitch():
    """Units regression: the frequency column is cycles/mm, so doubling the
    pitch (um) halves every frequency and leaves the MTF untouched."""
    ax = np.fft.fftfreq(128) * 128
    yy, xx = np.meshgrid(ax, ax, indexing="ij")
    psf = np.exp(-(yy ** 2 + xx ** 2) / 8.0)
    a = O.psf_to_mtf(psf, 1.0)
    b = O.psf_to_mtf(psf, 2.0)
    assert np.allclose(a[:, 0], 2.0 * b[:, 0], rtol=1e-12)
    assert np.array_equal(a[:, 1], b[:, 1])
    # Nyquist for a 1 um pitch is 500 cycles/mm
    assert a[:, 0].max() < 500.0 and a[:, 0].max() > 400.0


def test_psf_to_mtf_refuses_a_non_psf():
    with pytest.raises(ValueError, match="sums to 0"):
        O.psf_to_mtf(np.zeros((8, 8)))
    with pytest.raises(ValueError, match="sums to -64"):
        O.psf_to_mtf(-np.ones((8, 8)))
    with pytest.raises(ValueError, match="pixel_pitch_um must be > 0"):
        O.psf_to_mtf(np.ones((8, 8)), 0.0)


def test_psf_to_mtf_refuses_negative_samples_instead_of_exceeding_one():
    """A PSF with real negative samples passed the positive-sum test and the
    documented [0, 1] range broke: this 16x16 pair (1.0 beside -0.9) sums to
    0.1 and came back with a curve peaking at 13.97. ``|OTF| <= OTF(0)`` holds
    only for a non-negative PSF, so negative energy is now refused, with the
    same tolerance as mtf_tangential_sagittal."""
    dipole = np.zeros((16, 16))
    dipole[8, 8] = 1.0
    dipole[8, 9] = -0.9
    with pytest.raises(ValueError, match="negative samples"):
        O.psf_to_mtf(dipole)
    # A background-subtracted measurement whose noise dips below zero is
    # refused too: how to treat that noise is the caller's decision.
    n = 64
    ax = np.arange(n) - n // 2
    yy, xx = np.meshgrid(ax, ax, indexing="ij")
    spot = np.exp(-(yy ** 2 + xx ** 2) / (2.0 * 2.0 ** 2))
    noisy = spot + np.random.default_rng(0).normal(0.0, 0.01, spot.shape)
    assert noisy.min() < -1e-3
    with pytest.raises(ValueError, match="negative samples"):
        O.psf_to_mtf(noisy)
    # The caller's explicit choice (clip) goes through and stays in [0, 1].
    clipped = O.psf_to_mtf(np.clip(noisy, 0.0, None))
    assert clipped[:, 1].min() >= 0.0 and clipped[:, 1].max() <= 1.0


def test_psf_to_mtf_zeroes_round_off_negatives_like_the_other_psf_ops():
    """Round-off negatives (down to -1e-9 * max, what an FFT convolution
    leaves) are set to 0 rather than refused: the curve is the one of the
    clipped array, bit for bit, and within 1e-15 of what it was before."""
    n = 32
    ax = np.fft.fftfreq(n) * n
    yy, xx = np.meshgrid(ax, ax, indexing="ij")
    psf = np.exp(-(yy ** 2 + xx ** 2) / (2.0 * 1.5 ** 2))
    psf /= psf.sum()
    dirty = psf.copy()
    dirty[16, 3:9] = -1e-12 * psf.max()
    curve = O.psf_to_mtf(dirty, 2.0)
    assert np.array_equal(curve, O.psf_to_mtf(np.clip(dirty, 0.0, None), 2.0))
    assert curve[:, 1].min() >= 0.0 and curve[:, 1].max() <= 1.0
    assert np.abs(curve - O.psf_to_mtf(psf, 2.0)).max() < 1e-12


def test_psf_to_mtf_values_of_non_negative_psfs_are_unchanged():
    """Pinned values from before negative samples were refused: a normalised
    Gaussian (sigma 1.5 px, 32x32, pitch 2 um) and an off-centre two-pixel
    spot. A non-negative PSF never reaches the new branch."""
    n = 32
    ax = np.fft.fftfreq(n) * n
    yy, xx = np.meshgrid(ax, ax, indexing="ij")
    psf = np.exp(-(yy ** 2 + xx ** 2) / (2.0 * 1.5 ** 2))
    psf /= psf.sum()
    curve = O.psf_to_mtf(psf, 2.0)
    assert curve.shape == (16, 2)
    rows = [1, 4, 8, 15]
    assert np.allclose(curve[rows, 0], [18.86104345603981, 66.23209335508791,
                                        131.03564365471198, 240.438913657659],
                       rtol=1e-12, atol=0.0)
    assert np.allclose(curve[rows, 1], [9.3723305643215904e-01,
                                        4.5908440272306589e-01,
                                        4.8358837292310705e-02,
                                        3.8216292128748175e-05],
                       rtol=1e-12, atol=1e-17)
    spot = np.zeros((16, 16))
    spot[3, 5] = 2.0
    spot[3, 6] = 1.0
    assert np.allclose(O.psf_to_mtf(spot)[[0, 3, 7], 1],
                       [1.0, 0.9090382746243121, 0.6307855260639667],
                       rtol=1e-12, atol=0.0)


def test_mtf_diffraction_reproduces_the_textbook_curve():
    curve = O.mtf_diffraction(5.6, 0.55, 101)
    assert curve[0, 1] == pytest.approx(1.0, rel=1e-12)
    assert curve[-1, 1] == pytest.approx(0.0, abs=1e-12)
    # the classical value at half the cutoff
    exact = (2.0 / np.pi) * (np.arccos(0.5) - 0.5 * np.sqrt(0.75))
    assert curve[50, 1] == pytest.approx(exact, rel=1e-12)
    assert curve[50, 1] == pytest.approx(0.3910022, abs=1e-6)
    assert np.all(np.diff(curve[:, 1]) < 0)


@pytest.mark.parametrize("fn,lam", [(5.6, 0.55), (2.8, 0.55), (5.6, 1.064)])
def test_mtf_diffraction_cutoff_is_one_over_lambda_f_in_cycles_per_mm(fn, lam):
    """Units regression: nu_c = 1/(lambda*N) in cycles/um -> *1000 cycles/mm."""
    curve = O.mtf_diffraction(fn, lam, 32)
    assert curve[-1, 0] == pytest.approx(1e3 / (lam * fn), rel=1e-12)


def test_mtf_diffraction_refuses_bad_units():
    with pytest.raises(ValueError, match="f_number must be > 0"):
        O.mtf_diffraction(0.0)
    with pytest.raises(ValueError, match=r"must be in \[2, 4096\]"):
        O.mtf_diffraction(5.6, 0.55, 1)


def test_wavefront_stats_pure_defocus_matches_the_exact_pupil_rms():
    """Z(2,0) = 2*rho^2-1 has RMS 1/sqrt(3) and PV 2 over the unit pupil."""
    r = O.wavefront_stats({(2, 0): 0.1})
    assert r["rms_waves"] == pytest.approx(0.1 / np.sqrt(3.0), rel=2e-4)
    assert r["pv_waves"] == pytest.approx(0.2, rel=1e-12)
    assert r["strehl"] == pytest.approx(
        np.exp(-((2.0 * np.pi * 0.1 / np.sqrt(3.0)) ** 2)), rel=1e-4)
    assert r["marechal_valid"] is True
    assert r["terms"] == 1 and r["n_max"] == 2


@pytest.mark.parametrize("n", [2, 4, 6])
def test_wavefront_stats_rms_of_z_n_0_is_one_over_sqrt_n_plus_one(n):
    r = O.wavefront_stats({(n, 0): 0.1})
    assert r["rms_waves"] == pytest.approx(0.1 / np.sqrt(n + 1.0), rel=5e-3)


def test_wavefront_stats_quadrature_converges_as_the_grid_refines():
    exact = 0.1 / np.sqrt(3.0)
    errs = [abs(O.wavefront_stats({(2, 0): 0.1}, radial=nr)["rms_waves"] - exact)
            for nr in (64, 128, 256, 512)]
    assert errs == sorted(errs, reverse=True)
    assert errs[-1] / exact < 1e-5


def test_wavefront_stats_piston_is_not_an_aberration_and_rms_is_linear():
    assert O.wavefront_stats({(0, 0): 5.0})["rms_waves"] == pytest.approx(0.0, abs=1e-15)
    assert O.wavefront_stats({(0, 0): 5.0})["strehl"] == pytest.approx(1.0)
    one = O.wavefront_stats({(2, 0): 0.1})["rms_waves"]
    two = O.wavefront_stats({(2, 0): 0.2})["rms_waves"]
    assert two == pytest.approx(2.0 * one, rel=1e-12)


def test_wavefront_stats_consumes_fit_zernike_output():
    """The dict contract really is match3d.fit_zernike's — no adapter needed."""
    requires_backend('torch')
    from match3d import fit_zernike
    yy, xx = np.mgrid[0:64, 0:64]
    rho2 = ((yy - 31.5) ** 2 + (xx - 31.5) ** 2) / 31.0 ** 2
    coeffs = fit_zernike(0.1 * (2.0 * rho2 - 1.0), n_max=4)
    r = O.wavefront_stats(coeffs)
    assert 0.0 < r["rms_waves"] < 0.2
    assert r["n_max"] == 4 and r["terms"] == len(coeffs)


def test_wavefront_stats_refuses_bad_expansions():
    with pytest.raises(ValueError, match="must be a dict"):
        O.wavefront_stats([1.0, 2.0])
    with pytest.raises(ValueError, match="is empty"):
        O.wavefront_stats({})
    with pytest.raises(ValueError, match="not a valid Zernike index"):
        O.wavefront_stats({(1, 0): 1.0})
    with pytest.raises(ValueError, match=r"not an \(n, m\) pair"):
        O.wavefront_stats({"defocus": 1.0})
    with pytest.raises(ValueError, match="exceeds the 512 cap"):
        O.wavefront_stats({(2 * i, 0): 0.0 for i in range(600)})


# --------------------------------------------------------------------------- #
# polarisation                                                                 #
# --------------------------------------------------------------------------- #
def test_jones_crossed_polarisers_block_the_light_exactly():
    p0 = O.jones_element("polarizer", 0.0)
    p90 = O.jones_element("polarizer", 90.0)
    assert np.abs(p90 @ p0).max() < 1e-15
    out = O.jones_apply(p90 @ p0, np.array([1.0 + 0j, 0.0 + 0j]))
    assert np.abs(out).max() < 1e-15


@pytest.mark.parametrize("theta", [0.0, 15.0, 30.0, 45.0, 60.0, 90.0, 137.0])
def test_jones_reproduces_malus_law(theta):
    v = O.jones_apply(O.jones_element("polarizer", theta),
                      np.array([1.0 + 0j, 0.0 + 0j]))
    intensity = float(np.abs(v[0]) ** 2 + np.abs(v[1]) ** 2)
    assert intensity == pytest.approx(np.cos(np.radians(theta)) ** 2, abs=1e-14)


def test_jones_polariser_is_idempotent_and_identity_passes_through():
    p = O.jones_element("polarizer", 33.0)
    assert np.abs(p @ p - p).max() < 1e-15
    v = np.array([0.6 + 0.2j, -0.3 + 0.7j])
    assert np.array_equal(O.jones_apply(np.eye(2, dtype=complex), v), v)


def test_jones_quarter_wave_at_45_makes_circular_light():
    q = O.jones_element("quarter_wave", 45.0)
    s = O.stokes_from_jones(O.jones_apply(q, np.array([1.0 + 0j, 0.0 + 0j])))
    assert abs(s[3]) == pytest.approx(s[0], rel=1e-14)          # fully circular
    assert abs(s[1]) < 1e-14 and abs(s[2]) < 1e-14
    h = O.jones_element("half_wave", 45.0)
    # a half-wave plate at 45 deg maps horizontal to vertical
    out = O.jones_apply(h, np.array([1.0 + 0j, 0.0 + 0j]))
    assert abs(out[0]) < 1e-15 and abs(abs(out[1]) - 1.0) < 1e-15


def test_stokes_from_jones_pins_the_handedness_convention():
    """[1, -i]/sqrt(2) is right circular and must give S3 = +1 here."""
    rc = np.array([1.0, -1.0j]) / np.sqrt(2.0)
    assert O.stokes_from_jones(rc) == pytest.approx([1.0, 0.0, 0.0, 1.0], abs=1e-15)
    lc = np.array([1.0, +1.0j]) / np.sqrt(2.0)
    assert O.stokes_from_jones(lc) == pytest.approx([1.0, 0.0, 0.0, -1.0], abs=1e-15)
    assert O.stokes_from_jones([1.0, 0.0]) == pytest.approx([1, 1, 0, 0], abs=1e-15)
    lin45 = np.array([1.0, 1.0]) / np.sqrt(2.0)
    assert O.stokes_from_jones(lin45) == pytest.approx([1, 0, 1, 0], abs=1e-15)


def test_stokes_from_jones_is_always_fully_polarised():
    rng = np.random.default_rng(3)
    for _ in range(20):
        v = rng.standard_normal(2) + 1j * rng.standard_normal(2)
        s = O.stokes_from_jones(v)
        assert np.hypot(np.hypot(s[1], s[2]), s[3]) == pytest.approx(s[0], rel=1e-13)


def test_mueller_polariser_halves_unpolarised_light_and_polarises_it():
    m = O.mueller_element("polarizer", 0.0)
    s = O.mueller_apply(m, [1.0, 0.0, 0.0, 0.0])
    assert s[0] == pytest.approx(0.5, rel=1e-15)
    assert O.stokes_analyze(s)["dop"] == pytest.approx(1.0, rel=1e-14)


@pytest.mark.parametrize("theta", [0.0, 22.5, 45.0, 60.0, 90.0])
def test_mueller_two_polarisers_reproduce_malus_for_unpolarised_input(theta):
    m = O.mueller_element("polarizer", theta) @ O.mueller_element("polarizer", 0.0)
    s = O.mueller_apply(m, [1.0, 0.0, 0.0, 0.0])
    assert s[0] == pytest.approx(0.5 * np.cos(np.radians(theta)) ** 2, abs=1e-15)


def test_mueller_rotator_and_depolariser_behave_as_named():
    rot = O.mueller_element("rotator", 45.0)
    s = O.mueller_apply(rot, [1.0, 1.0, 0.0, 0.0])
    assert s == pytest.approx([1.0, 0.0, 1.0, 0.0], abs=1e-15)
    assert O.stokes_analyze(s)["azimuth_deg"] == pytest.approx(45.0, abs=1e-12)
    dep = O.mueller_apply(O.mueller_element("depolarizer"), [1.0, 1.0, 0.0, 0.0])
    assert dep == pytest.approx([1.0, 0.0, 0.0, 0.0], abs=0)


@pytest.mark.parametrize("kind", ["polarizer", "retarder", "quarter_wave",
                                  "half_wave", "rotator"])
@pytest.mark.parametrize("angle", [0.0, 17.0, 45.0, 90.0, 123.0])
def test_jones_and_mueller_agree_on_every_element(kind, angle):
    """The cross-check that actually catches a sign slip: the same physical
    element, built independently in the two calculi, must transform the same
    input into the same Stokes vector."""
    state = np.array([0.8 + 0.1j, -0.3 + 0.5j])
    via_jones = O.stokes_from_jones(
        O.jones_apply(O.jones_element(kind, angle, 63.0), state))
    via_mueller = O.mueller_apply(O.mueller_element(kind, angle, 63.0),
                                  O.stokes_from_jones(state))
    assert via_jones == pytest.approx(via_mueller, abs=1e-14)


def test_stokes_analyze_canonical_states():
    assert O.stokes_analyze([1, 1, 0, 0])["azimuth_deg"] == pytest.approx(0.0)
    assert O.stokes_analyze([1, -1, 0, 0])["azimuth_deg"] == pytest.approx(90.0)
    assert O.stokes_analyze([1, 0, 1, 0])["azimuth_deg"] == pytest.approx(45.0)
    assert O.stokes_analyze([1, 0, -1, 0])["azimuth_deg"] == pytest.approx(135.0)
    rc = O.stokes_analyze([1, 0, 0, 1])
    assert rc["docp"] == pytest.approx(1.0) and rc["handedness"] == "right"
    assert rc["ellipticity_deg"] == pytest.approx(45.0)
    assert O.stokes_analyze([1, 0, 0, -1])["handedness"] == "left"
    partial = O.stokes_analyze([2, 1, 0, 0])
    assert partial["dop"] == pytest.approx(0.5) and partial["intensity"] == 2.0


def test_stokes_analyze_reports_undefined_angles_as_none():
    """Unpolarised light has no orientation — 0.0 would be a fabricated angle."""
    unpol = O.stokes_analyze([1, 0, 0, 0])
    assert unpol["dop"] == 0.0
    assert unpol["azimuth_deg"] is None and unpol["ellipticity_deg"] is None
    circ = O.stokes_analyze([1, 0, 0, 1])
    assert circ["azimuth_deg"] is None            # circular: no linear axis
    assert circ["ellipticity_deg"] == pytest.approx(45.0)


def test_polarisation_ops_refuse_unphysical_input():
    with pytest.raises(ValueError, match="not physically realisable"):
        O.mueller_apply(np.eye(4), [1.0, 1.0, 1.0, 1.0])
    with pytest.raises(ValueError, match="negative intensity"):
        O.stokes_analyze([-1.0, 0.0, 0.0, 0.0])
    with pytest.raises(ValueError, match="there is no light"):
        O.stokes_analyze([0.0, 0.0, 0.0, 0.0])
    with pytest.raises(ValueError, match="unknown kind"):
        O.jones_element("brewster")
    with pytest.raises(ValueError, match="unknown kind"):
        O.mueller_element("brewster")
    with pytest.raises(ValueError, match="exactly 2 component"):
        O.stokes_from_jones([1.0, 0.0, 0.0])
    with pytest.raises(ValueError, match=r"must be a \(4, 4\) matrix"):
        O.mueller_apply(np.eye(3), [1.0, 0.0, 0.0, 0.0])


# --------------------------------------------------------------------------- #
# ledger / facade wiring                                                       #
# --------------------------------------------------------------------------- #
def _mueller_fit_args():
    """36 対(偏光板 6 角 × QWP あり/なし)の設計と、既知の M からの前向き強度。"""
    angs = [0.0, 30.0, 60.0, 90.0, 120.0, 150.0]
    gens, anas = [], []
    for a in angs:
        p = O.mueller_element("polarizer", a)
        gens += [p, O.mueller_element("quarter_wave", a + 20.0) @ p]
        anas += [p, p @ O.mueller_element("quarter_wave", a + 20.0)]
    psg = np.array([g for g in gens for _ in anas])
    psa = np.array([a for _ in gens for a in anas])
    m_true = O.mueller_element("retarder", 30.0, 70.0)
    inten = np.einsum("nj,jk,nk->n", psa[:, 0, :], m_true, psg[:, :, 0])
    return (inten, psg, psa)


def _ledger_args():
    """One valid call per registered op (also the fixture for the type check)."""
    field = _band_limited_field(16)
    ap = np.zeros((16, 16))
    ap[6:10, 6:10] = 1.0
    psf = np.zeros((16, 16))
    psf[8, 8] = 1.0
    return {
        "thin_lens": (), "abcd_matrix": ([("free", 100.0), ("lens", 50.0)],),
        "abcd_trace": (O.abcd_matrix([("free", 100.0)]),),
        "depth_of_field": (), "relative_illumination": (),
        "airy_pattern": (16,), "angular_spectrum_propagate": (field,),
        "fraunhofer_pattern": (ap,), "gaussian_beam": (),
        # 4f 光学プロセッサ(2026-09-26)。透過関数は場と同じ格子でなければ
        # ならないので、生成器の既定サイズを場に合わせて渡す。
        "fourier_plane_filter": (16,),
        "four_f_filter": (field, O.fourier_plane_filter(16, "identity")),
        "defocus_from_shift": (), "pupil_psf": (ap,), "pupil_blur": (psf, ap),
        "psf_to_mtf": (psf,), "mtf_diffraction": (),
        "encircled_energy": (psf,), "ensquared_energy": (psf,), "energy_radii": (psf,),
        "mtf_tangential_sagittal": (psf,),
        "wavefront_stats": ({(2, 0): 0.05},),
        "jones_element": (), "jones_apply": (O.jones_element("polarizer", 30.0),
                                             np.array([1.0 + 0j, 0.0 + 0j])),
        "stokes_from_jones": (np.array([1.0 + 0j, 0.0 + 0j]),),
        "mueller_element": (),
        "mueller_partial_polarizer": (),
        "mueller_apply": (O.mueller_element("polarizer"),
                          np.array([1.0, 0.0, 0.0, 0.0])),
        "stokes_analyze": (np.array([1.0, 1.0, 0.0, 0.0]),),
        "polarization_demosaic": (np.linspace(0.2, 0.8, 16 * 16).reshape(16, 16),),
        "polarization_demosaic_color": (np.linspace(0.2, 0.8, 16 * 16).reshape(16, 16),),
        "mueller_from_intensities": _mueller_fit_args(),
        "mueller_checks": (O.mueller_element("quarter_wave", 15.0),),
    }


def test_ledger_is_complete_and_every_op_has_an_implementation():
    assert opsoptics.missing() == []
    # optics 18 + raytrace "design" 15 + lensimage "imaging_sim" 5 + lensopt "optimization" 3
    # + illumdesign "illumination" 6
    # 2026-09-05: optscene "scene" 44 op を追加(80 → 124)。物理空間にシーンを組んで
    # 撮る層で、これで「レンダラを持てないので画像でなく限界を返す」線引きが外れた。
    # センサー/レンズ/光源/レイアウトの 4 オブジェクトもここに入る。
    # 2026-09-15: optics "wave" に瞳形状 PSF の 3 op(defocus_from_shift / pupil_psf /
    # pupil_blur)を追加(124 → 127)。
    # 2026-09-18: optics "polarization" に偏光カメラの 3 op(polarization_demosaic /
    # mueller_from_intensities / mueller_checks)を追加(127 → 130)。
    # 2026-10-01: imaging に edgesfr の 4 op(edge_spread / sfr_from_edge / mtf50 /
    # veiling_glare_index)を追加(133 → 137)。
    # 2026-10-01: sensorchar(EMVA 1288)10 op を新しい族として追加(137 → 147)。
    # 2026-10-13: coherent(コヒーレント結像とレーザースペックル)6 op を新しい族として追加(147 → 153)。
    # 2026-10-13: shape_from_polarization(偏光からの形状復元)8 op を新しい族として追加(153 → 161)。
    # 2026-10-13: light_transport(相互反射・直接/大域の分離・縞と ToF の多経路)11 op を新しい族として追加(161 → 172)。
    # 2026-10-13: sensorchar に EMVA 1288 Linear の残りの式など 9 op、新しい族 sensorgeneral(General)3 op(172 → 184)。
    # 2026-10-14: cavity(Fabry-Perot・Michelson・PDH・量子雑音、重力波望遠鏡の式)5 op を新しい族として追加(184 → 189)。
    # 2026-10-14: matprop(材料の物性ライブラリ、硝材・結晶・半導体・金属・液体・プラスチック 83 種)16 op を新しい族として追加(189 → 205)。
    # 2026-10-14: spectral(光源・フィルタ・センサの分光曲線、spectralrad)9 op を新しい族として追加(205 → 214)。
    # 2026-10-14: fiber(ステップ型ファイバとライトガイド、fiberoptics)7 op を新しい族として追加(214 → 221)。
    # 2026-10-15: moire_align(モアレによる位置合わせ、moirealign)8 op を新しい族として追加(221 → 229)、telecentric(テレセントリックレンズと寸法計測)7 op(229 → 236)、linescan(TDI ラインスキャンとラインスキャン用レンズ)6 op(236 → 242)、pixelshift(ピクセルシフト撮像)6 op(242 → 248)。
    # 2026-10-15: film(多層膜の分光反射率と膜厚、filmoptics)5 op を新しい族として追加(248 → 253)。
    # 2026-10-15: confocal(クロマティック共焦点、chromconf)6 op を新しい族として追加(253 → 259)。
    # 2026-10-15: 近赤外の分光撮像(食品の異物・樹脂の選別)で matprop に 3 op、spectral に 5 op(259 → 267)。
    # 2026-10-15: illumination に照明の円錐 5 op(solid_angle_*)を追加(267 → 272)。
    # 2026-10-15: oct(光干渉断層、octscan)13 op を新しい族として追加(272 → 285)。
    # 2026-10-15: drawing(光学系の図面、optdraw)8 op を新しい族として追加(285 → 293)。
    # 2026-10-15: itof(間接 ToF、itof)8 op を新しい族として追加(293 → 301)。
    # 2026-10-15: radiosity(3-D の形態係数・漸進ラジオシティ・検査用の多重反射描画、radiosity3d)7 op を新しい族として追加(301 → 308)。
    # 2026-10-18: lensfile(.zmx の処方の読み書き)4 op(338 → 342)。
    # 2026-10-18: spectrometer(回折格子と分光器、gratingspec)5 op + illumination の照明系 3 op(342 → 350)。
    # 2026-10-18: grating_interf(格子干渉の位相・暗視野、gratinginterf)8 op を新しい族として追加(350 → 358)。
    # 2026-10-15: matprop に電子線の物性(material_electron_properties、仮想 SEM が引く)1 op(308 → 309)。
    # 2026-10-15: tem(仮想の透過電子顕微鏡、temsim)11 op を新しい族として追加(309 → 320)。
    # 2026-10-15: noncoaxial(非共軸の光学系、raytrace3d)13 op を新しい族として追加、drawing に noncoaxial_drawing、
    #   design に未登録だった raytrace の 4 関数(chief_ray / ray_bundle / opd_samples / with_wavelength)(320 → 338)。
    # 2026-10-19: 逐次光学設計の第 3 弾(絞り照準・ケラレ係数)3 op(363 → 366)。
    # 2026-10-19: 逐次光学設計の第 4 弾(多構成: lensconfig)5 op(366 → 371)。
    # 2026-10-19: 逐次光学設計の第 5 弾(硝材の置き換えと大域探索: lensglobal)3 op(371 → 374)。
    # 2026-10-19: 画素ごとの直交復調(lockin)9 op(374 → 383)。
    # 2026-10-19: 逐次光学設計の第 6 弾(オペランド表のマージン関数: lensmerit)6 op(383 → 389)。
    # 2026-10-19: 水と透明媒質(watermedia)10 op(389 → 399)。
    # 2026-10-20: 逐次光学設計の第 7 弾(解・ピックアップ・afocal・曲面の像面: lenssolve)9 op(399 → 408)。
    # 2026-10-20: 水の検査画像(watervision)7 op(408 → 415)。
    # 2026-10-20: 3 次元のシーンを処方どおりのレンズ越しに撮る(lensrender)8 op(415 → 423)。
    # 2026-10-20: 製造公差・補償・歩留まり(lenstol)8 op(423 → 431)。
    # 2026-10-20: spectral_integral_table 1 op を追加。
    # 2026-10-23: 有限の消光比の偏光子 mueller_partial_polarizer 1 op(464 → 465)。
    # 2026-10-23: photoelastic(光弾性: 応力場の閉形式・応力光学則・立方晶・偏光器・偏光像の逆算・多波長)12 op(465 → 477)。
    # 2026-10-23: fpm(フーリエ・タイコグラフィ、fourierptycho)6 op を新しい族として追加(477 → 483)。
    # 2026-11-03: light_section(光切断、lightsection)13 op と hdr(HDR・露出融合、hdrfusion)8 op を新しい族として追加(483 → 504)。
    # 2026-11-11: watervision に bottle_background_map・bottle_fit_from_pattern を追加(504 → 506)。
    assert len(opsoptics.OPSOPTICS) == 506
    assert len(opsoptics.list_ops("light_section")) == 13
    assert len(opsoptics.list_ops("hdr")) == 8
    assert len(opsoptics.list_ops("photoelastic")) == 12
    assert len(opsoptics.list_ops("fpm")) == 6
    assert len(opsoptics.list_ops("tolerancing")) == 8
    assert len(opsoptics.list_ops("omni360")) == 24
    assert len(opsoptics.list_ops("grating_interf")) == 8
    assert len(opsoptics.list_ops("noncoaxial")) == 13
    assert len(opsoptics.list_ops("radiosity")) == 7
    assert len(opsoptics.list_ops("tem")) == 11
    assert len(opsoptics.list_ops("drawing")) == 9
    assert len(opsoptics.list_ops("confocal")) == 6
    assert len(opsoptics.list_ops("spectrometer")) == 5
    assert len(opsoptics.list_ops("film")) == 5
    assert len(opsoptics.list_ops("oct")) == 13
    assert len(opsoptics.list_ops("moire_align")) == 8
    assert len(opsoptics.list_ops("telecentric")) == 7
    assert len(opsoptics.list_ops("fiber")) == 7
    assert len(opsoptics.list_ops("telecentric")) == 7
    assert len(opsoptics.list_ops("linescan")) == 6
    assert len(opsoptics.list_ops("pixelshift")) == 6
    assert len(opsoptics.list_ops("itof")) == 8
    assert len(opsoptics.list_ops("matprop")) == 22      # + 音響物性 2 op(2026-10-22)
    assert len(opsoptics.list_ops("spectral")) == 15
    assert len(opsoptics.list_ops("sensorchar")) == 19 and len(opsoptics.list_ops("sensorgeneral")) == 3
    # 2026-09-26: wave に 4f 光学プロセッサ 2 op(fourier_plane_filter /
    # four_f_filter)を追加(7 → 9)。
    assert len(opsoptics.list_ops("wave")) == 9
    # 2026-09-04: 見え方の 5 族(33 op)を追加 —— matappear "appearance" 7 /
    # glassmirror "interface" 4・"mirror" 2・"glassbody" 4 / metalfinish "finish" 5 /
    # surfacelib "material" 6・"surface" 5。下の module 検査と同じ形で実装元も固定する。
    assert sorted(opsoptics.categories()) == [
        "appearance", "cavity", "coherent", "confocal", "design", "drawing", "fiber", "film", "finish", "fpm", "geometric", "glassbody", "grating_interf", "hdr", "illumination",
        "imaging", "imaging_sim", "interface", "itof", "lensconfig", "lensfile", "lensglobal", "lensmerit", "lensrender", "lenssolve", "light_section", "light_transport", "linescan", "lockin", "material", "matprop", "mirror", "moire_align", "noncoaxial", "oct", "omni360", "optimization",
            "photoelastic", "pixelshift", "plenoptic", "polarization", "radiosity", "scene", "sensorchar", "sensorgeneral", "shape_from_polarization", "spectral", "spectrometer", "surface", "telecentric", "tem", "tolerancing", "watermedia", "watervision", "wave"]
    assert len(opsoptics.list_ops("scene")) == 44
    # 同名 op は後勝ちで静かに上書きされる。2026-09-05 に optscene.depth_of_field が
    # optics.depth_of_field(被写界深度の数値)を潰していたのを取り逃していたので、
    # 台帳の定義そのものを突き合わせて機械で禁じる。
    seen = [n for entries in opsoptics._CATALOG.values() for n, *_ in entries]
    assert len(seen) == len(set(seen)), \
        f"duplicate op names in the ledger: {sorted({n for n in seen if seen.count(n) > 1})}"
    for cat, mod in (("appearance", "matappear"), ("interface", "glassmirror"),
                     ("mirror", "glassmirror"), ("glassbody", "glassmirror"),
                     ("finish", "metalfinish"), ("material", "surfacelib"),
                     ("surface", "surfacelib"), ("scene", "optscene"), ("coherent", "coherent"),
                     ("shape_from_polarization", "sfpolar"), ("light_transport", "lighttransport"),
                     ("radiosity", "radiosity3d"), ("lensfile", "lensfile"), ("lensconfig", "lensconfig"), ("lensglobal", "lensglobal"), ("lensmerit", "lensmerit"), ("lensrender", "lensrender"), ("lenssolve", "lenssolve"), ("lockin", "lockin"), ("watermedia", "watermedia"), ("watervision", "watervision"), ("photoelastic", "photoelastic")):
        assert all(m["module"] == mod for m in opsoptics.OPSOPTICS.values()
                   if m["category"] == cat), (cat, mod)
    # the optics-module half of the ledger is exactly optics.OPTICS; the design
    # half lives in raytrace (its own ledger checks are in tests/test_raytrace.py)
    from_optics = {n for n, m in opsoptics.OPSOPTICS.items() if m["module"] == "optics"}
    assert from_optics == set(O.OPTICS) == set(O.__all__) & set(O.OPTICS)
    assert len(from_optics) == 32                       # 18 + 3 pupil-shape (2026-09-15) + 4 polarisation camera (2026-09-18)
    #                                                   + 2 四f 光学プロセッサ (2026-09-26)
    #                                                   + 1 有限消光比の偏光子 (2026-10-23)
    assert all(m["module"] == "raytrace" for n, m in opsoptics.OPSOPTICS.items()
               if m["category"] == "design")
    assert all(m["module"] == "lensimage" for n, m in opsoptics.OPSOPTICS.items()
               if m["category"] == "imaging_sim")
    assert all(m["module"] == "lensopt" for n, m in opsoptics.OPSOPTICS.items()
               if m["category"] == "optimization")
    assert all(m["module"] == "illumdesign" for n, m in opsoptics.OPSOPTICS.items()
               if m["category"] == "illumination")
    for name, meta in opsoptics.OPSOPTICS.items():
        assert meta["doc"], f"{name} has no docstring summary line"
        if meta["module"] == "optics":
            assert "Raises" in (meta["func"].__doc__ or ""), \
                f"{name} docstring has no Raises section"


def test_ledger_call_returns_the_declared_type():
    """The same machine check that caught mat_svd's declared-table/actual-tuple
    lie in the maths ledger. optics has no RESULT_ADAPTERS on purpose, so this
    verifies the *raw* returns against the declarations."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from chain_fuzz import TYPE_CHECKS
    args = _ledger_args()
    assert not [n for n, m in opsoptics.OPSOPTICS.items()
                if m["module"] == "optics" and n not in args], "args missing"
    for name, a in args.items():
        out_t = opsoptics.OPSOPTICS[name]["out"]
        check = TYPE_CHECKS.get(out_t)
        assert check is not None, f"{name}: type {out_t!r} unknown to the fuzzer"
        val = opsoptics.call(name, *a)
        assert check(val), (name, out_t, type(val).__name__)
        assert val is not None
        raw = opsoptics.get(name)(*a)
        assert type(raw) is type(val), f"{name}: adapter changed the type"


def test_optics_ops_are_registered_in_the_chain_fuzzer():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import chain_fuzz
    names = {o[0] for o in chain_fuzz.catalog() if o[1] == "optics"}
    assert names == set(opsoptics.OPSOPTICS)


def test_facade_exports_every_optics_op():
    import api
    import fullseye
    for name in O.OPTICS:
        assert name in api.__all__, f"{name} missing from api.__all__"
        assert name in fullseye.__all__, f"{name} missing from fullseye.__all__"
        assert getattr(fullseye, name) is getattr(O, name)
    assert fullseye.optics is O


# --------------------------------------------------------------------------- #
# regressions from the 2026-09-01 adversarial pass                             #
# --------------------------------------------------------------------------- #
class TestAdversarialRegressions:
    """Each test is the minimal reproduction that exposed the bug."""

    def test_a_string_is_not_a_length(self):
        """``float("50")`` succeeds, so a string used to sail through as a
        millimetre value: thin_lens("50", "200") returned a plausible 66.667."""
        with pytest.raises(ValueError, match="is a string"):
            O.thin_lens("50", "200")
        with pytest.raises(ValueError, match="is a string"):
            O.abcd_matrix([("free", "100")])
        with pytest.raises(ValueError, match="is a string"):
            O.gaussian_beam("100")
        with pytest.raises(ValueError, match="is a bool"):
            O.thin_lens(True, 200.0)

    def test_an_overflowing_psf_no_longer_returns_a_column_of_nan(self):
        """A PSF of 1e308 overflows the FFT, so |OTF| and |OTF(0)| were both inf
        and the MTF came back NaN. The positive-sum guard does not catch it —
        the sum overflows to +inf, which is > 0."""
        with pytest.raises(ValueError, match="overflowed float64"):
            O.psf_to_mtf(np.full((8, 8), 1e308))

    def test_an_overflowing_determinant_is_not_reported_as_inf(self):
        """diag(1e200, 1e200) traces a finite ray while det overflows, so the
        returned dict carried a silent ``determinant: inf``."""
        with pytest.raises(ValueError, match="determinant overflowed"):
            O.abcd_trace(np.array([[1e200, 0.0], [0.0, 1e200]]))

    def test_high_zernike_orders_are_refused_not_silently_wrong(self):
        """The shared basis builder's factorial recurrence breaks its own
        |Z| <= 1 bound at n = 46 (measured 1.41; 71.5 at n = 50; 2.8e5 at 60),
        so a 60th-order 'wavefront' used to report an RMS of 3032 waves."""
        with pytest.raises(ValueError, match="exceeds the 40 cap"):
            O.wavefront_stats({(60, 0): 0.1})
        with pytest.warns(RuntimeWarning, match="under-sampled"):
            r = O.wavefront_stats({(40, 0): 0.1})
        assert r["rms_waves"] < 1.0             # bounded, not 3032 waves

    def test_a_small_call_cannot_ask_for_a_hundred_gigabytes(self):
        """wavefront_stats builds every (n, m) up to n_max on the whole polar
        grid: n_max=40 at 4096x4096 is 1.4e10 elements (108 GB) from a call
        whose arguments are one dict and two ints."""
        with pytest.raises(ValueError, match="over the .* cap"):
            O.wavefront_stats({(40, 0): 0.1}, radial=4096, angular=4096)

    def test_an_undersampled_quadrature_says_so(self):
        with pytest.warns(RuntimeWarning, match="under-sampled"):
            O.wavefront_stats({(20, 0): 0.1}, radial=128)
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            O.wavefront_stats({(6, 0): 0.1}, radial=128)

    def test_documented_infinities_are_the_only_infinities(self):
        """Only depth_of_field's far limit and gaussian_beam's waist curvature
        may be non-finite, and both advertise it with a companion field."""
        documented = {"depth_of_field", "gaussian_beam"}
        for name, a in _ledger_args().items():
            if name in documented:
                continue                        # their infinities are the contract
            val = opsoptics.call(name, *a)
            if isinstance(val, np.ndarray):
                assert np.isfinite(val).all(), name
            elif isinstance(val, dict):
                for k, v in val.items():
                    if isinstance(v, float):
                        assert np.isfinite(v), f"{name}[{k}] = {v}"
        beyond = O.depth_of_field(50.0, 8.0, 20000.0, 0.03)
        assert np.isinf(beyond["far_mm"]) and beyond["far_is_infinite"] is True
        waist = O.gaussian_beam(100.0, 1.064, 0.0)
        assert np.isinf(waist["wavefront_radius_mm"])
        assert waist["curvature_per_mm"] == 0.0     # the finite companion


# --------------------------------------------------------------------------- #
# Mueller を画像として通す(2026-09-06)                                          #
# --------------------------------------------------------------------------- #
# `examples/poc_photoelasticity.py` は画素ごとに位相差の変わる位相子を通す必要が
# あり、その口が無いために (H,W,4,4) の掛け算を PoC の側で手書きしていた。
# 4x4 そのものは正しい(暗視野円偏光系が教科書の I=sin²(δ/2) と 2.2e-16 で一致)
# ので、足りなかったのは形だけ。以下はその形の門。
def _retarder_field(delta, theta):
    """画素ごとの位相子 Mueller ``(H, W, 4, 4)``(教科書の閉形式)。"""
    c2, s2 = np.cos(2 * theta), np.sin(2 * theta)
    cd, sd = np.cos(delta), np.sin(delta)
    m = np.zeros(np.shape(delta) + (4, 4))
    m[..., 0, 0] = 1.0
    m[..., 1, 1] = c2 * c2 + s2 * s2 * cd
    m[..., 1, 2] = c2 * s2 * (1.0 - cd)
    m[..., 1, 3] = -s2 * sd
    m[..., 2, 1] = m[..., 1, 2]
    m[..., 2, 2] = s2 * s2 + c2 * c2 * cd
    m[..., 2, 3] = c2 * sd
    m[..., 3, 1] = s2 * sd
    m[..., 3, 2] = -c2 * sd
    m[..., 3, 3] = cd
    return m


def test_mueller_apply_broadcasts_over_an_image_of_matrices():
    """``(H,W,4,4)`` x ``(4,)`` —— 画素ごとに違う素子を通せること。"""
    d = np.linspace(0.0, 2 * np.pi, 5 * 7).reshape(5, 7)
    th = np.linspace(0.0, np.pi / 2, 5 * 7).reshape(5, 7)
    out = O.mueller_apply(_retarder_field(d, th), np.array([1.0, 0.0, 0.0, 1.0]))
    assert out.shape == (5, 7, 4)
    # 円偏光を入れると S3 = cos δ、(S1,S2) = sinδ·(-sin2θ, cos2θ)。閉形式と一致。
    assert np.allclose(out[..., 3], np.cos(d), atol=1e-12)
    assert np.allclose(out[..., 1], -np.sin(2 * th) * np.sin(d), atol=1e-12)
    assert np.allclose(out[..., 2], np.cos(2 * th) * np.sin(d), atol=1e-12)


def test_mueller_apply_broadcasts_over_an_image_of_stokes_vectors():
    """``(4,4)`` x ``(H,W,4)`` —— 素子は 1 つ、光が場所で変わる側。"""
    m = np.asarray(O.mueller_element("polarizer", 0.0))
    s = np.zeros((3, 4, 4))
    s[..., 0] = 1.0
    out = O.mueller_apply(m, s)
    assert out.shape == (3, 4, 4)
    assert np.allclose(out[..., 0], 0.5)          # 無偏光は半分になる


def test_mueller_apply_field_matches_the_scalar_path_pixel_by_pixel():
    """場の道と 1 本ずつの道が**同じ数**を返すこと(近道が別実装にならない)。"""
    d = np.linspace(0.2, 5.0, 6)
    th = np.linspace(0.0, 1.2, 6)
    field = O.mueller_apply(_retarder_field(d, th), np.array([1.0, 0.0, 0.0, 1.0]))
    for k in range(6):
        one = O.mueller_apply(_retarder_field(d[k:k + 1], th[k:k + 1])[0],
                              np.array([1.0, 0.0, 0.0, 1.0]))
        assert np.allclose(field[k], one, atol=0, rtol=0), k


def test_mueller_apply_field_refuses_an_unphysical_pixel():
    """1 画素でも実現不可能なら**場ごと拒否**(fail-closed)。"""
    m = np.broadcast_to(np.eye(4), (2, 3, 4, 4)).copy()
    s = np.zeros((2, 3, 4))
    s[..., 0] = 1.0
    s[1, 2, 1] = 2.0                               # 偏光度 2 —— ありえない
    with pytest.raises(ValueError, match="unphysical"):
        O.mueller_apply(m, s)


def test_mueller_apply_field_rejects_shapes_that_do_not_broadcast():
    m = np.broadcast_to(np.eye(4), (2, 3, 4, 4)).copy()
    s = np.zeros((5, 7, 4))
    s[..., 0] = 1.0
    with pytest.raises(ValueError, match="broadcast"):
        O.mueller_apply(m, s)


# --------------------------------------------------------------------------- #
# 偏光カメラ: モザイク → 4 枚 / 強度 → Mueller / Mueller → 物理性(2026-09-18)     #
# --------------------------------------------------------------------------- #
def _affine_fields(h=24, w=32):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    return [0.3 + 0.01 * xx + 0.02 * yy, 0.5 - 0.005 * xx + 0.01 * yy,
            0.2 + 0.02 * xx - 0.004 * yy, 0.7 + 0.003 * xx + 0.003 * yy]


def _mosaic(fields, layout=O.POLARIZATION_MOSAIC_LAYOUT):
    h, w = fields[0].shape
    raw = np.zeros((h, w))
    for r in range(2):
        for c in range(2):
            k = O.POLARIZATION_SWEEP_ANGLES.index(layout[r][c] % 180.0)
            raw[r::2, c::2] = fields[k][r::2, c::2]
    return raw


def test_polarization_demosaic_is_exact_on_affine_fields_and_keeps_the_angle_order():
    """★双線形は 1 次の場を厳密に戻す。4 枚の順序が (0, 45, 90, 135) で、既定の
    IMX250MZR 配列 [[90, 45], [135, 0]] を読み違えていれば別の場が返って割れる。"""
    fields = _affine_fields()
    out = O.polarization_demosaic(_mosaic(fields))
    assert len(out) == 4 and all(o.shape == fields[0].shape for o in out)
    for got, want in zip(out, fields):
        assert np.allclose(got[1:-1, 1:-1], want[1:-1, 1:-1], atol=1e-12)
    # 別の配列(0 が左上)を渡せば、その読みで元に戻る。
    lay = ((0.0, 45.0), (135.0, 90.0))
    out2 = O.polarization_demosaic(_mosaic(fields, lay), layout=lay)
    assert len(out2) == len(fields) == 4
    for got, want in zip(out2, fields, strict=True):
        assert np.allclose(got[1:-1, 1:-1], want[1:-1, 1:-1], atol=1e-12)


def test_polarization_demosaic_feeds_the_sweep_ops_without_an_argument():
    """demosaic の 4 枚をそのまま polarization_dolp_map に渡せる(角度の既定が一致)。
    一様に 30 度の直線偏光(DoLP 0.6)を Malus で 4 枚にしてモザイクにする。"""
    import specularity as S
    h, w = 16, 16
    s0, dolp, aolp = 1.0, 0.6, np.radians(30.0)
    fields = [0.5 * s0 * (1.0 + dolp * np.cos(2.0 * (np.radians(a) - aolp))) * np.ones((h, w))
              for a in O.POLARIZATION_SWEEP_ANGLES]
    d = S.polarization_dolp_map(O.polarization_demosaic(_mosaic(fields)))
    assert np.allclose(d, dolp, atol=1e-9)


def test_polarization_demosaic_refuses_bad_shapes_and_bad_layouts():
    with pytest.raises(ValueError, match="2-D"):
        O.polarization_demosaic(np.zeros((4, 4, 3)))
    with pytest.raises(ValueError, match="even"):
        O.polarization_demosaic(np.zeros((5, 4)))
    with pytest.raises(ValueError, match="non-finite"):
        O.polarization_demosaic(np.full((4, 4), np.nan))
    with pytest.raises(ValueError, match="exactly once"):
        O.polarization_demosaic(np.zeros((4, 4)), layout=((0, 0), (90, 135)))
    for bad in (((90, 45, 0), (135, 0, 90)), ((90, 45), (135, 0), 99),
                ((0, 45), (90, 90)), ((0, 45), (90, 0))):
        with pytest.raises(ValueError):
            O.polarization_demosaic(np.zeros((4, 4)), layout=bad)
    valid = ((90, 45), (135, 0))
    np.testing.assert_allclose(O.polarization_demosaic(np.zeros((4, 4)), valid), 0.0)


def _design(with_retarder=True):
    """PSG / PSA の Mueller 行列の列。偏光板 6 角 × (QWP あり/なし) で 36 対。"""
    angs = [0.0, 30.0, 60.0, 90.0, 120.0, 150.0]
    gens, anas = [], []
    for a in angs:
        p = O.mueller_element("polarizer", a)
        gens.append(p)
        if with_retarder:
            gens.append(O.mueller_element("quarter_wave", a + 20.0) @ p)
    for a in angs:
        p = O.mueller_element("polarizer", a)
        anas.append(p)
        if with_retarder:
            anas.append(p @ O.mueller_element("quarter_wave", a + 20.0))
    psg = np.array([g for g in gens for _ in anas])
    psa = np.array([a for _ in gens for a in anas])
    return psg, psa


def test_mueller_from_intensities_recovers_a_known_matrix():
    m_true = O.mueller_element("polarizer", 10.0) @ O.mueller_element("retarder", 30.0, 70.0)
    psg, psa = _design(True)
    inten = np.einsum("nj,jk,nk->n", psa[:, 0, :], m_true, psg[:, :, 0])
    m = O.mueller_from_intensities(inten, psg, psa)
    assert np.allclose(m, m_true, atol=1e-10), np.abs(m - m_true).max()
    # 画像ごと(同じ系を画素ごとに解く): (N, 2, 3) → (4, 4, 2, 3)
    stack = np.stack([inten * k for k in (1.0, 0.5, 2.0, 1.5, 0.25, 3.0)], axis=1).reshape(-1, 2, 3)
    mm = O.mueller_from_intensities(stack, psg, psa)
    assert mm.shape == (4, 4, 2, 3)
    assert np.allclose(mm[..., 0, 0], m_true, atol=1e-10)
    assert np.allclose(mm[..., 1, 2], 3.0 * m_true, atol=1e-9)


def test_mueller_from_intensities_refuses_a_design_that_cannot_see_s3():
    """★偏光板だけの設計は S3 の行と列が見えない(階数 9)。擬似逆行列で
    それらしい答えを返さず、階数を言って断る。"""
    m_true = O.mueller_element("quarter_wave", 30.0)
    psg, psa = _design(False)
    inten = np.einsum("nj,jk,nk->n", psa[:, 0, :], m_true, psg[:, :, 0])
    with pytest.raises(ValueError, match="rank 9"):
        O.mueller_from_intensities(inten, psg, psa)
    with pytest.raises(ValueError, match="at least 16"):
        O.mueller_from_intensities(inten[:10], psg[:10], psa[:10])
    with pytest.raises(ValueError, match="agree on N"):
        O.mueller_from_intensities(inten, psg[:-1], psa)


@pytest.mark.parametrize("kind", O.MUELLER_KINDS)
def test_mueller_checks_every_element_is_physical_and_passive(kind):
    m = O.mueller_element(kind, 25.0, 60.0)
    c = O.mueller_checks(m)
    assert c["physical"] and c["passive"], c
    if kind == "depolarizer":
        assert not c["pure"] and abs(c["depolarization_index"]) < 1e-12, c
    else:
        assert c["pure"], c
        ev = c["coherency_eigenvalues"]
        assert abs(ev[0] - m[0, 0]) < 1e-12 and max(abs(v) for v in ev[1:]) < 1e-12, ev
        assert abs(c["depolarization_index"] - 1.0) < 1e-12, c


def test_mueller_checks_refuses_the_unphysical_and_flags_gain():
    bad = np.eye(4); bad[1, 1] = 1.5                       # 入力より偏光した出力
    c = O.mueller_checks(bad)
    assert not c["physical"] and c["coherency_eigenvalues"][-1] < -1e-3, c
    gain = 2.0 * np.eye(4)
    c = O.mueller_checks(gain)
    assert c["physical"] and c["pure"] and not c["passive"], c
    assert c["transmittance_max"] == 2.0
    with pytest.raises(ValueError, match="M\\[0, 0\\]"):
        O.mueller_checks(np.zeros((4, 4)))
    with pytest.raises(ValueError, match="4, 4"):
        O.mueller_checks(np.eye(3))
    # 回復した行列も物理的(最小二乗が丸めで壊していない)。
    m_true = O.mueller_element("polarizer", 10.0) @ O.mueller_element("retarder", 30.0, 70.0)
    psg, psa = _design(True)
    inten = np.einsum("nj,jk,nk->n", psa[:, 0, :], m_true, psg[:, :, 0])
    assert O.mueller_checks(O.mueller_from_intensities(inten, psg, psa), tol=1e-8)["physical"]


def test_polarization_demosaic_color_is_exact_on_affine_planes_for_all_angles_and_channels():
    """★4x4 ブロック(Bayer の各色サイトが 2x2 の偏光子)。12 枚の 1 次平面を畳んで戻す。"""
    import gfx2d as G
    h, w = 32, 48
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    fields = {}
    for k, ang in enumerate(O.POLARIZATION_SWEEP_ANGLES):
        fields[ang] = np.stack([0.2 + 0.003 * xx + 0.004 * yy + 0.05 * k,
                                0.4 - 0.002 * xx + 0.003 * yy + 0.03 * k,
                                0.3 + 0.004 * xx - 0.001 * yy + 0.02 * k], axis=-1)
    lay = O.POLARIZATION_MOSAIC_LAYOUT
    pos = G._bayer_offsets("RGGB")
    raw = np.zeros((h, w))
    for r in range(2):
        for c in range(2):
            ang = lay[r][c]
            for ch, k in (("R", 0), ("G1", 1), ("G2", 1), ("B", 2)):
                br, bc = pos[ch]
                raw[r + 2 * br::4, c + 2 * bc::4] = fields[ang][r + 2 * br::4, c + 2 * bc::4, k]
    out = O.polarization_demosaic_color(raw)
    assert out.shape == (4, h, w, 3)
    for k, ang in enumerate(O.POLARIZATION_SWEEP_ANGLES):
        assert np.allclose(out[k][4:-4, 4:-4], fields[ang][4:-4, 4:-4], atol=1e-12), ang
    with pytest.raises(ValueError, match="multiples of 4"):
        O.polarization_demosaic_color(np.zeros((30, 48)))
    with pytest.raises(ValueError, match="pattern"):
        O.polarization_demosaic_color(raw, bayer="RGBW")
    for bad in (((90, 45, 0), (135, 0, 90)), ((90, 45), (135, 0), 99),
                ((0, 45), (90, 90)), ((0, 45), (90, 0))):
        with pytest.raises(ValueError):
            O.polarization_demosaic_color(raw, layout=bad)
