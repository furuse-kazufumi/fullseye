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
