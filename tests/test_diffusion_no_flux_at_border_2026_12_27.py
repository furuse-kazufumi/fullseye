"""Coherence-enhancing diffusion and TV flow: nothing flows through the image border.

Truth: a border without flux is a mirror. Diffusing the image next to its mirror image, where the border is an ordinary
interior line, must give the same picture. And what cannot leave stays: the mean is conserved."""
import numpy as np
import pytest

from backends_physics import ph_coherence_enhancing_diffusion, ph_total_variation_flow

Y, X = np.mgrid[:44, :44] / 43.0
DIAGONAL = np.where(X + Y > 1, 0.8, 0.2)
TEXTURE = 0.5 + 0.2 * np.sin(14 * X + 5 * Y) + 0.1 * np.random.default_rng(0).random((44, 44))
STRIP = np.where(X < 0.05, 0.8, 0.2)


@pytest.mark.parametrize("op", [ph_coherence_enhancing_diffusion, ph_total_variation_flow])
@pytest.mark.parametrize("x", [DIAGONAL, TEXTURE, STRIP], ids=["diagonal", "texture", "strip"])
def test_border_is_a_mirror(op, x):
    got = op(x, 0.5, 0.3)
    big = np.pad(x, 44, mode="symmetric")
    assert np.abs(got - op(big, 0.5, 0.3)[44:88, 44:88]).max() < 1e-4
    assert abs(got.mean() - x.mean()) < 1e-9


def test_no_dark_spots():
    r = ph_coherence_enhancing_diffusion(DIAGONAL, 1.0, 0.5)
    assert r.min() > 0.17 and r.max() < 0.83
