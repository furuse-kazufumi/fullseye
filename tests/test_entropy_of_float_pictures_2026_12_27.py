"""sk_entropy_feat: entropy of the grey-level histogram"""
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


def test_known_histograms():
    rng = np.random.default_rng(0)
    assert ap(0.5 + 1e-9 * rng.random((64, 64)), "sk_entropy_feat") == 0.0
    four = np.repeat([0.1, 0.3, 0.6, 0.9], 1024).reshape(64, 64)            # 4 equal levels = 2 bit
    assert abs(ap(four, "sk_entropy_feat") - 2.0) < 1e-12
    assert ap(rng.random((256, 256)), "sk_entropy_feat") <= 8.0


def test_eight_bit_picture_is_unchanged():
    u = np.random.default_rng(1).binomial(255, 0.4, (128, 128))
    p = np.unique(u, return_counts=True)[1] / u.size
    assert abs(ap(u / 255.0, "sk_entropy_feat") - -(p * np.log2(p)).sum()) < 1e-12
