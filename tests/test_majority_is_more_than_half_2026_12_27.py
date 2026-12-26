"""xmh_majority: more than half of the window, up to the border"""
import warnings

import numpy as np
import pytest

pytest.importorskip("scipy")
import fullseye as fs


def ap(im, name, a=0.5, b=0.5):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(fs.apply(im, name, a, b, on_error="raise"))


def doc(name):
    import ops
    op = next(o for o in ops.REGISTRY if o.name == name)
    return op.doc or op.fn.__doc__ or ""


def test_all_ones():
    assert ap(np.ones((21, 21)), "xmh_majority").all()


@pytest.mark.parametrize("a", [0.0, 0.3, 0.5, 1.0])
def test_equals_counting(a):
    m = np.random.default_rng(0).random((40, 47)) < 0.5
    r = 1 + int(a * 4)
    p = np.pad(m, r, mode="symmetric")
    count = np.lib.stride_tricks.sliding_window_view(p, (2 * r + 1,) * 2).sum((2, 3))
    assert np.array_equal(ap(m * 1.0, "xmh_majority", a) > 0.5, 2 * count > (2 * r + 1) ** 2)
