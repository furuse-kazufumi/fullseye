"""xsitk_signed_maurer_dist: 0.5 on the border, as the text now says"""
import warnings

import numpy as np
import pytest

pytest.importorskip("SimpleITK")
import fullseye as fs


def ap(im, name, a=0.5, b=0.5):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(fs.apply(im, name, a, b, on_error="raise"))


def doc(name):
    import ops
    op = next(o for o in ops.REGISTRY if o.name == name)
    return op.doc or op.fn.__doc__ or ""


def test_direction_and_text():
    m = np.zeros((41, 41)); m[10:31, 10:31] = 1
    r = ap(m, "xsitk_signed_maurer_dist")
    assert abs(r[20, 10] - 0.5) < 1e-6 and r[20, 20] < 0.1 and r[20, 0] > 0.9
    d = doc("xsitk_signed_maurer_dist")
    assert "境界付近ほど 0.5 から離れる" not in d and "境界で 0.5" in d
