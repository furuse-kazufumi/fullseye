"""Inpainting: a hole at one image edge must not see the opposite edge.

Truth 1: the known neighbours of the hole decide; repainting the far edge changes nothing, not even one bit.
Truth 2: an image that only varies along the edge is its own harmonic fill (no flow through the edge)."""
import numpy as np
import pytest

import color_pca
import filters_flow
import filters_freq

FUNCS = [filters_freq.harmonic_interpolation, filters_flow.inpainting_ct, filters_flow.inpainting_aniso,
         color_pca.inpainting_ced, color_pca.inpainting_mcf]


@pytest.mark.parametrize("axis", [0, 1])
@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("fn", FUNCS)
def test_far_edge_has_no_influence(fn, side, axis):
    ramp = np.tile(np.linspace(0.3, 0.6, 40)[:, None], (1, 40))
    hole = np.zeros((40, 40), bool)
    hole[17:23, :5] = True
    far = ramp.copy()
    far[:, -6:] = np.random.default_rng(0).random((40, 6))
    views = []
    for im in (ramp, far):
        z, h = (im, hole) if side == 0 else (im[:, ::-1], hole[:, ::-1])
        z, h = (z, h) if axis == 1 else (z.T, h.T)
        views.append(np.asarray(fn(z.copy(), h))[h])
    assert np.array_equal(*views)
    truth = ramp if side == 0 else ramp[:, ::-1]
    h = hole if side == 0 else hole[:, ::-1]
    truth, h = (truth, h) if axis == 1 else (truth.T, h.T)
    assert np.abs(views[0] - truth[h]).max() < 2e-3
