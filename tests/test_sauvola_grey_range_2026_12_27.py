"""sk_sauvola / var_threshold: R = half of the grey range (128 of 256 levels)"""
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


@pytest.mark.parametrize("name", ["sk_sauvola", "var_threshold"])
def test_formula(name):
    from scipy import ndimage as nd
    rng = np.random.default_rng(0)
    x = np.clip(nd.gaussian_filter(rng.random((96, 96)), 1.0) * 3 - 1, 0, 1)
    m = nd.uniform_filter(x, 9, mode="mirror")
    s = np.sqrt(np.maximum(nd.uniform_filter(x * x, 9, mode="mirror") - m * m, 0))
    T = m * (1 + 0.2 * (s / 0.5 - 1))                                      # Sauvola & Pietikainen 2000
    sure = np.abs(x - T) > 1e-9
    assert np.array_equal((ap(x, name) > 0.5)[sure], (x > T)[sure])
