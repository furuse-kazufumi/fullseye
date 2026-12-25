"""R136 ZC-TIE: zero_crossing does not hang on the last bits of the Laplacian.

The Laplacian's last bits change with the NumPy and SciPy versions (the mean
that is taken off, the kernel sums). On a step edge both pixels of a crossing
pair have the same magnitude, so which one was marked was decided by rounding.
"""
import numpy as np
import pytest

import backends_auto as BA
import fullseye


def _images():
    yy, xx = np.mgrid[0:40, 0:48]
    yield "step", (xx >= 24).astype(float)
    yield "row step", (yy >= 17).astype(float) * 0.6 + 0.2
    yield "square", ((abs(xx - 23.5) < 10) & (abs(yy - 19.5) < 10)).astype(float)
    yield "flat", np.full((16, 16), 0.3)
    yield "random", np.random.default_rng(4).random((32, 36))


@pytest.mark.parametrize("label,x", list(_images()), ids=[k for k, _ in _images()])
def test_last_bit_changes_do_not_move_the_line(label, x, monkeypatch):
    pytest.importorskip("scipy.ndimage")
    keep = BA._log_dc_free
    want = np.asarray(fullseye.apply(x, "zero_crossing", a=0.5, b=0.5, on_error="raise"))
    rng = np.random.default_rng(12)
    for _ in range(6):
        noise = rng.uniform(-4e-16, 4e-16, x.shape)
        tiny = rng.uniform(-1e-17, 1e-17, x.shape)

        def nudged(img, sigma, noise=noise, tiny=tiny):
            lap = keep(img, sigma)
            return lap * (1.0 + noise) + tiny * float(np.abs(lap).max())

        monkeypatch.setattr(BA, "_log_dc_free", nudged)
        got = np.asarray(fullseye.apply(x, "zero_crossing", a=0.5, b=0.5, on_error="raise"))
        np.testing.assert_array_equal(got, want)


def test_flat_image_has_no_crossing():
    out = np.asarray(fullseye.apply(np.full((12, 9), 0.7), "zero_crossing", a=0.5, b=0.5, on_error="raise"))
    assert not out.any()
