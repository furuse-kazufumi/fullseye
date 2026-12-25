"""sk_gabor on images smaller than its kernel: the mirrored border is exact and repeatable.

The convolution's own border handling gave values that changed between processes
when the kernel is much larger than the image.
"""
import numpy as np
import pytest

pytest.importorskip("skimage.filters")

import fullseye


def _mirror(i, n):
    """The index that the half-sample symmetric border reads at position i."""
    i %= 2 * n
    return i if i < n else 2 * n - 1 - i


def _brute(x, frequency):
    """|convolution with the real Gabor kernel|, summed directly, divided by its maximum."""
    from skimage.filters import gabor_kernel
    k = np.real(gabor_kernel(frequency=frequency))
    ry, rx = k.shape[0] // 2, k.shape[1] // 2
    h, w = x.shape
    out = np.zeros(x.shape)
    for r in range(h):
        for c in range(w):
            out[r, c] = sum(k[i, j] * x[_mirror(r + ry - i, h), _mirror(c + rx - j, w)]
                            for i in range(k.shape[0]) for j in range(k.shape[1]))
    return np.abs(out)


@pytest.mark.parametrize("shape", [(1, 1), (1, 2), (2, 1), (2, 2), (3, 3), (2, 7), (1, 31), (9, 8)])
@pytest.mark.parametrize("a", [0.0, 0.5])
def test_a_small_image_reads_the_mirrored_border(shape, a):
    x = np.random.default_rng(1225).random(shape)
    y = np.asarray(fullseye.apply(x, "sk_gabor", a=a, b=0.5, on_error="raise"))
    want = _brute(x, 0.1 + 0.3 * a)
    assert y.shape == shape
    np.testing.assert_allclose(y * want.max(), want * y.max(), rtol=0, atol=1e-6)


@pytest.mark.parametrize("a", [0.0, 0.5, 1.0])
def test_an_ordinary_image_is_scikit_images_result(a):
    from skimage import filters
    x = np.random.default_rng(7).random((80, 65))
    y = np.asarray(fullseye.apply(x, "sk_gabor", a=a, b=0.5, on_error="raise"))
    g = np.abs(filters.gabor(x, frequency=0.1 + 0.3 * a)[0])
    np.testing.assert_allclose(y, g / g.max(), rtol=0, atol=1e-12)
