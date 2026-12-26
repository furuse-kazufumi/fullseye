# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Wrapped phase is called wrapped, and never becomes a depth behind the camera."""
import warnings
import numpy as np
import pytest
import reconstruction as rc


def shots(phase, n=4):
    return [0.5 + 0.5 * np.cos(phase + 2 * np.pi * k / n) for k in range(n)]


def test_phase_is_the_true_phase_up_to_whole_fringes():
    true = np.tile(2 * np.pi * np.arange(64) / 8, (3, 1))
    d = (rc.decode_structured_light_pattern(shots(true), 8) - true) / (2 * np.pi)
    assert np.abs(d - np.round(d)).max() < 1e-12
    assert "wrapped" in rc.decode_structured_light_pattern.__doc__


def test_several_fringes_are_announced():
    I = [rc.gen_structured_light_pattern(64, 4, 8, 2 * np.pi * k / 4) for k in range(4)]
    with pytest.warns(UserWarning, match="wrapped"):
        assert (rc.reconstruct_surface_structured_light(I, 8)[:, 2] > 0).all()


def test_disparity_below_half_a_period_is_right():
    disp = np.linspace(1.0, 3.5, 40).reshape(5, 8)                 # period 8: phase below pi
    X = rc.reconstruct_surface_structured_light(shots(2 * np.pi * disp / 8), 8, focal=500.0, baseline=0.1)
    assert np.allclose(X[:, 2], 500.0 * 0.1 / disp.ravel(), rtol=1e-12)


# The whole fringe is usable, and one dark pixel does not cost the picture.
def test_disparity_up_to_one_period():
    disp = np.linspace(1.0, 7.5, 40).reshape(5, 8)                  # period 8
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        X = rc.reconstruct_surface_structured_light(shots(2 * np.pi * disp / 8), 8)
    assert np.allclose(X[:, 2], 500 * 0.1 / disp.ravel(), rtol=1e-12)


def test_one_dark_pixel():
    I = shots(np.full((6, 6), 1.0))
    for k, v in enumerate((0.02, 0.021, 0.02, 0.02)):
        I[k][2, 3] = v
    X = rc.reconstruct_surface_structured_light(I, 8)
    assert len(X) == 36 and np.isclose(X[:, 2], 50 / (8 / (2 * np.pi))).sum() == 35
