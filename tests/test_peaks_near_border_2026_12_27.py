"""xsk3_peak_local_max: peaks near the picture border count"""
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


@pytest.mark.parametrize("a", [0.0, 0.5, 1.0])
def test_three_far_peaks(a):
    yy, xx = np.mgrid[:64, :64]
    at = [(6, 32), (32, 32), (32, 1)]
    x = sum(np.exp(-((yy - r) ** 2 + (xx - c) ** 2) / 4.0) for r, c in at)
    assert sorted(map(tuple, np.argwhere(ap(x, "xsk3_peak_local_max", a) > 0).tolist())) == sorted(at)
