"""R136 FIT-FLAT: hx_fit_surface1/2 on a flat image give a flat (all-zero) surface.

Before, the least-squares fit of a constant varied only by rounding, and the
normalisation stretched that to a full 0..1 tilt whose direction changed with
the value, the size and the CPU.
"""
import numpy as np
import pytest

import fullseye


@pytest.mark.parametrize("op", ["hx_fit_surface1", "hx_fit_surface2"])
@pytest.mark.parametrize("value", [0.0, 0.3, 1.0 / 3.0, 0.7, 1.0])
@pytest.mark.parametrize("shape", [(1, 9), (7, 5), (32, 32), (9, 1)])
def test_flat_image_gives_flat_surface(op, value, shape):
    out = np.asarray(fullseye.apply(np.full(shape, value), op, a=0.5, b=0.5, on_error="raise"))
    assert out.shape == shape
    assert not out.any()


@pytest.mark.parametrize("op", ["hx_fit_surface1", "hx_fit_surface2"])
def test_a_real_ramp_is_still_stretched(op):
    yy, xx = np.mgrid[0:16, 0:20]
    out = np.asarray(fullseye.apply(0.4 + 1e-6 * xx, op, a=0.5, b=0.5, on_error="raise"))
    assert out.min() == 0.0 and out.max() == pytest.approx(1.0)
    assert np.all(np.diff(out, axis=1) > 0)
