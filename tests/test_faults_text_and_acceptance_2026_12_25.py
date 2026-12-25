# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Descriptions that did not match the function, and correct input that was refused, found by an outside review
of 1.3.3 (2026-12-25). No result that existed before changes here."""
from __future__ import annotations

import math

import numpy as np
import pytest

import api


def _doc(name):
    import ops
    return [o for o in ops.REGISTRY if o.name == name][-1].doc


# --- an image-space telecentric lens has a wavefront too --------------------------------------------------- #
INF = float("inf")


def _stop_before_ideal_lens(distance):
    """Stop *distance* in front of an ideal f = 50 lens; at 50 the exit pupil is at infinity."""
    import raytrace as RT
    return RT.lens_system([dict(R=INF, t=distance, n=1.0, ap=3.0), dict(f=50.0, t=None, ap=30.0)], stop=0)


def test_the_mtf_of_a_telecentric_ideal_lens_is_the_diffraction_limit():
    import lensimage
    nu = 50.0
    x = nu * 0.58756e-3 * 50.0 / 6.0                                   # frequency over cut-off, lambda * f-number
    want = 2.0 / math.pi * (math.acos(x) - x * math.sqrt(1.0 - x * x))
    got = lensimage.through_focus_mtf(_stop_before_ideal_lens(50.0), frequency_cpmm=[nu], defocus_mm=[0.0])
    assert float(got["tangential"][0, 0]) == pytest.approx(want, abs=1e-3)


def test_the_wavefront_at_the_telecentric_stop_is_the_limit_of_its_neighbours():
    """The stop is moved a little to both sides, where the exit pupil is finite but far away."""
    import raytrace as RT
    at = RT.opd_samples(_stop_before_ideal_lens(50.0), field=3.0, size=16)
    near = [RT.opd_samples(_stop_before_ideal_lens(50.0 + d), field=3.0, size=16) for d in (-1e-3, 1e-3)]
    ok = at[3]
    assert ok.sum() > 100 and all(np.array_equal(n[3], ok) for n in near)
    assert at[2][ok] == pytest.approx(0.5 * (near[0][2] + near[1][2])[ok], abs=1e-3)


def test_the_other_two_wavefront_routines_accept_it_as_well():
    import lensmerit
    import raytrace as RT
    s = _stop_before_ideal_lens(50.0)
    px, py, want, ok = RT.opd_samples(s, field=3.0, size=16)
    got, valid = lensmerit._opd_points(s, 3.0, s["wavelength_um"], px[ok], py[ok])
    assert valid.all() and got == pytest.approx(want[ok], abs=1e-6)
    pytest.importorskip("torch")
    import lens_gpu
    b = lens_gpu.opd_batch(lens_gpu.compile_lens(s), field=3.0, size=16)
    assert not bool(np.asarray(b["degenerate"]).any())
    assert np.asarray(b["opd"]).ravel()[ok] == pytest.approx(want[ok], abs=1e-6)
