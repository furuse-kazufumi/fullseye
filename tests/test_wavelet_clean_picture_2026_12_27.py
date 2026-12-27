"""sk_wavelet: a picture without noise comes back as it is"""
import warnings

import numpy as np
import pytest

pytest.importorskip("skimage")
pytest.importorskip("pywt")
import fullseye as fs


def ap(im, name, a=0.5, b=0.5):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(fs.apply(im, name, a, b, on_error="raise"))


def doc(name):
    import ops
    op = next(o for o in ops.REGISTRY if o.name == name)
    return op.doc or op.fn.__doc__ or ""


def test_noise_free():
    sq = np.full((64, 64), 0.3); sq[16:48, 16:48] = 0.7
    for x in (np.full((64, 64), 0.5), sq, np.tile(np.linspace(0, 1, 64), (64, 1)), np.full((33, 47), 0.2)):
        assert np.array_equal(ap(x, "sk_wavelet"), x)


def test_noise_is_still_removed():
    yy, xx = np.mgrid[:96, :96]
    clean = 0.5 + 0.2 * np.sin(xx / 15.0)
    noisy = clean + 0.05 * np.random.default_rng(0).standard_normal(clean.shape)
    assert np.std(ap(noisy, "sk_wavelet") - clean) < 0.6 * np.std(noisy - clean)
