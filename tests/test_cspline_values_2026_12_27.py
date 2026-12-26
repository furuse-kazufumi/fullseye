"""xsp_cspline_smooth: values of the smoothing spline, not its coefficients"""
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


@pytest.mark.parametrize("a", [0.0, 0.5, 1.0])
def test_against_smoothing_spline(a):
    # independent solver of  min sum (x - f)^2 + lam * int f''^2
    from scipy.interpolate import make_smoothing_spline
    t = np.arange(97.0)
    s = 0.5 + 0.3 * np.sin(t / 3) + 0.1 * np.sin(t * 1.7)
    true = make_smoothing_spline(t, s, lam=1 + 10 * a)(t)
    got = ap(np.tile(s, (97, 1)), "xsp_cspline_smooth", a)[48]
    assert np.abs(got - true)[25:-25].max() < 1e-4
