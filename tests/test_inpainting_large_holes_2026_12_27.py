"""Large holes are filled to the end.

Truth: x^2 - y^2 + x*y satisfies the 5-point Laplace equation exactly, so it is its own fill. No iteration involved."""
import warnings

import numpy as np
import pytest

import color_pca
import filters_flow
import filters_freq

N = 72
Y, X = (np.mgrid[:N, :N] - N / 2.0) / N
SCENE = 0.5 + X * X - Y * Y + X * Y
HOLE = np.zeros((N, N), bool)
HOLE[8:60, 10:66] = True
HOLE[30:34, 30:34] = False                     # an island of known pixels
DAMAGED = np.where(HOLE, 0.0, SCENE)
LAPLACE = [filters_freq.harmonic_interpolation, filters_flow.inpainting_ct, color_pca.inpainting_ced]


@pytest.mark.parametrize("fn", LAPLACE)
def test_large_hole_is_solved(fn):
    assert np.abs(fn(DAMAGED, HOLE) - SCENE).max() < 1e-9
    colour = np.stack([DAMAGED, 1.0 - np.where(HOLE, 1.0, SCENE)], -1)
    got = fn(colour, HOLE[..., None])
    assert np.abs(got - np.stack([SCENE, 1.0 - SCENE], -1)).max() < 1e-9


def test_mcf_starts_from_the_solved_fill():
    ramp = np.tile(np.linspace(0.2, 0.8, N), (N, 1))         # straight level lines: curvature flow keeps them
    out = [color_pca.inpainting_mcf(np.where(HOLE, c, ramp), HOLE) for c in (0.0, 1.0)]
    assert max(np.abs(o - ramp).max() for o in out) < 1e-3


@pytest.mark.parametrize("fn", LAPLACE[1:])
def test_iterations_given_by_the_caller_are_kept_but_not_silent(fn):
    with pytest.warns(RuntimeWarning, match="iterations"):
        got = fn(DAMAGED, HOLE, iterations=1)
    assert got[35, 20] == 0.0                                # one sweep only reaches the rim
    small = np.zeros((N, N), bool)
    small[30:35, 30:35] = True
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        fn(SCENE, small, iterations=300)


def test_nothing_known_is_not_silent():
    with pytest.warns(RuntimeWarning, match="no known pixel"):
        filters_freq.harmonic_interpolation(np.zeros((9, 9)), np.ones((9, 9), bool))
