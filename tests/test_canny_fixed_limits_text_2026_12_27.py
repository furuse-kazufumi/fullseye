"""sk_canny: the text must say that the thresholds are fixed"""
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


def test_fixed_thresholds_and_text():
    def edges(h):
        x = np.full((64, 64), 0.3); x[:, 32:] += h
        return ap(x, "sk_canny").sum()
    assert edges(0.4) > 0 and edges(0.1) == 0                               # not scale-free: not estimated
    assert "自動推定した" not in doc("sk_canny") and "固定" in doc("sk_canny")
    assert "0.1 / 0.2" in doc("edges_image")
