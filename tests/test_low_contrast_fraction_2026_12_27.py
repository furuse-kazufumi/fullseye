"""xsk3_is_low_contrast: fraction of the range 0..1, as the text says"""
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


@pytest.mark.parametrize("a", [0.0, 0.25, 0.5, 1.0])
def test_fraction(a):
    frac = 0.05 + 0.4 * a
    ramp = np.tile(np.linspace(0, 1, 101), (64, 1))
    for used in (0.5, 0.9, 1.1, 1.5, 1.9):                                  # times the fraction
        x = 0.1 + ramp * min(frac * used / 0.98, 0.9)                       # 1..99 % percentiles span 0.98
        span = np.ptp(np.percentile(x, [1, 99]))
        assert ap(x, "xsk3_is_low_contrast", a) == float(span < frac)
