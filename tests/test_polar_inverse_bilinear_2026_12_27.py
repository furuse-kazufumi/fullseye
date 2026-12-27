"""polar_trans_image_inv: bilinear like the forward direction"""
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


def test_ramp():
    n = 64
    p = np.tile(np.linspace(0, 1, n), (n, 1))                              # value = radius, linear
    yy, xx = np.mgrid[:n, :n]
    rr = np.hypot(yy - 31.5, xx - 31.5)
    got = ap(p, "polar_trans_image_inv")
    assert np.abs(got - rr * 2 / 63)[rr < 30].max() < 1e-5                 # radius 32 over 64 columns


def test_angle_seam_and_outside():
    n = 64
    th = np.arange(n) * 2 * np.pi / n
    p = np.tile(0.5 + 0.4 * np.cos(th)[:, None], (1, n))
    yy, xx = np.mgrid[:n, :n] - 31.5
    rr = np.hypot(yy, xx)
    got = ap(p, "polar_trans_image_inv")
    m = (rr > 3) & (rr < 30)
    assert np.abs(got - (0.5 + 0.4 * xx / np.maximum(rr, 1e-9)))[m].max() < 1e-3 and np.all(got[rr > 32] == 0)
