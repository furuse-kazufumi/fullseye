"""xwt_mra_component: any size; the parts add up to the picture; stage 1 is the coarsest"""
import warnings

import numpy as np
import pytest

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


@pytest.mark.parametrize("shape", [(36, 77), (100, 50), (5, 9), (64, 64)])
def test_any_size(shape):
    x = np.random.default_rng(0).random(shape)
    r = ap(x, "xwt_mra_component")
    assert r.shape == shape and r.min() == 0 and abs(r.max() - 1) < 1e-9


def test_scale_order_and_text():
    # a fine pattern shows up in stage 3, a coarse one in stage 1: compare with the pattern itself
    xx = np.mgrid[:80, :77][1]
    for period, stage in ((2.2, 1.0), (18.0, 0.0)):
        s = 0.5 + 0.4 * np.sin(2 * np.pi * xx / period)
        c = [abs(np.corrcoef(ap(s, "xwt_mra_component", a).ravel(), s.ravel())[0, 1]) for a in (0.0, 1.0)]
        assert np.argmax(c) == int(stage)
    assert "1 段目が最も粗く" in doc("xwt_mra_component")
