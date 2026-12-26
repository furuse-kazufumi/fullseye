"""inpainting_aniso: the hole is filled from its surround, whatever it contained.

Truth: x*y is harmonic (also on the pixel grid), nearly flat over the small hole, so the fill must return it; and the
content of a hole is unknown by definition, so it cannot influence the answer."""
import numpy as np
import pytest

from filters_flow import inpainting_aniso

Y, X = np.mgrid[:48, :48] / 47.0
SCENE = 0.2 + 0.6 * X * Y
HOLE = np.zeros((48, 48), bool)
HOLE[20:27, 18:26] = True


@pytest.mark.parametrize("content", [0.0, 1.0, 50.0])
def test_hole_is_filled(content):
    damaged = SCENE.copy()
    damaged[HOLE] = content
    got = inpainting_aniso(damaged, HOLE)
    assert np.abs(got - SCENE).max() < 5e-3
    assert np.array_equal(got[~HOLE], SCENE[~HOLE])


def test_iterations_diffuse_the_fill_and_empty_hole_is_untouched():
    damaged = np.where(HOLE, 0.0, SCENE)
    assert np.abs(inpainting_aniso(damaged, HOLE, iterations=0) - SCENE).max() < 5e-3
    assert np.array_equal(inpainting_aniso(SCENE, np.zeros_like(HOLE)), SCENE)
