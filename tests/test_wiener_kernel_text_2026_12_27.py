"""xsk2_wiener: the text gives the real width of the 5x5 kernel and the sense of balance"""
import warnings

import numpy as np
import pytest

pytest.importorskip("skimage")
import fullseye as fs


def ap(im, name, a=0.5, b=0.5):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(fs.apply(im, name, a, b, on_error="raise"))


def doc(name):
    import ops
    op = next(o for o in ops.REGISTRY if o.name == name)
    return op.doc or op.fn.__doc__ or ""


def test_effective_sigma_and_text():
    k = np.arange(-2, 3)
    d = doc("xsk2_wiener")
    for a, text in ((0.0, "0.46"), (0.5, "1.10"), (1.0, "1.29")):
        g = np.exp(-k ** 2 / (2 * (0.5 + 1.5 * a) ** 2)); g /= g.sum()
        assert abs(np.sqrt((g * k * k).sum()) - float(text)) < 0.006 and text in d
    assert "逆数" not in d
    x = np.random.default_rng(0).random((48, 48))
    assert ap(x, "xsk2_wiener", 0.5, 1.0).std() < ap(x, "xsk2_wiener", 0.5, 0.0).std()   # larger b = smoother
