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
