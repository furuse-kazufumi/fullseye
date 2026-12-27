"""Text only. Truth: the double sum written out with the origin and the border that each text states."""
import numpy as np
import filters_freq as fq


def direct(x, k, origin, outside):
    out = np.zeros_like(x)
    p = np.pad(x, 6, mode="constant") if outside == "zero" else np.pad(x, 6, mode="symmetric")
    for i in range(k.shape[0]):
        for j in range(k.shape[1]):
            r, c = 6 - (i - origin), 6 - (j - origin)
            out += k[i, j] * p[r:r + x.shape[0], c:c + x.shape[1]]
    return out


def test_text_is_true():
    g = np.random.default_rng(0); x = g.random((15, 15))
    for n in (3, 4, 5, 6):
        k = g.random((n, n))
        assert np.allclose(fq.convol_fft(x, k), direct(x, k, (n - 1) // 2, "zero"))
        assert np.allclose(fq.convol_image(x, k), direct(x, k, n // 2, "mirror"))
    assert "n/2 - 1" in fq.convol_fft.__doc__ and "鏡映" in fq.convol_image.__doc__
    assert "convol_fft" in fq.convol_image.__doc__
