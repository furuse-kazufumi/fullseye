"""xcv_watershed_markers: the picture frame is not a watershed line"""
import warnings

import numpy as np
import pytest

pytest.importorskip("cv2")
import fullseye as fs


def ap(im, name, a=0.5, b=0.5):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(fs.apply(im, name, a, b, on_error="raise"))


def doc(name):
    import ops
    op = next(o for o in ops.REGISTRY if o.name == name)
    return op.doc or op.fn.__doc__ or ""


def test_uniform_picture_has_no_line():
    assert ap(np.full((64, 64), 0.5), "xcv_watershed_markers").sum() == 0


def test_line_closes_around_the_disc_and_not_on_the_frame():
    yy, xx = np.mgrid[:64, :64]
    rr = np.hypot(yy - 32, xx - 32)
    r = ap(np.where(rr < 10, 0.9, 0.1), "xcv_watershed_markers") > 0.5
    assert r.any() and np.all((rr[r] > 7) & (rr[r] < 13))
