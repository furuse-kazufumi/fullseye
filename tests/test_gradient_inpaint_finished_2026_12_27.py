"""iv_gradient_inpaint solves nabla^2 u = 0 (needs fix_04, which needs nothing).

Truth: a polynomial that satisfies the 5-point Laplace equation exactly is its own fill, at every size."""
import numpy as np
import pytest

from backends_inverse import iv_gradient_inpaint


@pytest.mark.parametrize("a", [0.0, 0.5, 1.0])
@pytest.mark.parametrize("shape", [(24, 24), (90, 140)])
def test_harmonic_image_is_returned(shape, a):
    y, x = np.mgrid[:shape[0], :shape[1]] / float(max(shape))
    scene = 0.4 + 0.3 * (x * x - y * y) + 0.2 * x * y
    assert 0.0 < scene.min() and scene.max() < 1.0
    assert np.abs(iv_gradient_inpaint(scene, a, 0.5) - scene).max() <= 1e-3
