"""Cubic B-spline coefficients for ``scipy.ndimage`` interpolation, the same on every SciPy and CPU.

``scipy.ndimage`` interpolates with order 3 by first turning the samples into
B-spline coefficients (its "prefilter"). For the border mode ``"reflect"``
(half-sample symmetric) SciPy 1.17 computed the start value of that recursion
inaccurately on short sides, SciPy 1.18 exactly, and older versions also
rounded the affine coordinates differently, so the rotate and zoom ops gave
results that depended on the SciPy version (up to 5.7e-4 on a 1 x 2 image).

Here the coefficients come from the exact linear system of the cubic spline
with that border, solved by the Thomas algorithm with only + - * /, and SciPy
is then called with ``prefilter=False``. On ordinary images the result differs
from SciPy's own prefilter only in the last bits.
"""
import numpy as np

__all__: list = []          # internal: the rotate and zoom ops use it


def _cubic_coefficients_reflect(x, axes=None):
    """B-spline coefficients of order 3 for ``mode="reflect"``, along *axes* (default: every axis).

    *axes* must be the axes that are interpolated: a rotation of an H x W x 3 image works in the plane of the first
    two, and coefficients taken along the colour axis as well would mix the colours.

    For samples ``f`` of length ``n`` the coefficients ``c`` solve
    ``c[i-1] + 4 c[i] + c[i+1] = 6 f[i]`` with ``c[-1] = c[0]`` and
    ``c[n] = c[n-1]`` (the half-sample symmetric border). An axis of length 1
    is constant, and its coefficient is the sample itself.
    """
    c = np.array(x, dtype=np.float64)
    import native_kernels
    if c.ndim == 2 and (axes is None or tuple(axes) == (0, 1)):
        done = native_kernels.try_picture("cubic_coefficients", c, ())
        if done is not None:
            return done
    for axis in (range(c.ndim) if axes is None else axes):
        n = c.shape[axis]
        if n == 1:
            continue
        y = np.moveaxis(c, axis, 0) * 6.0
        d = np.full(n, 4.0)
        d[0] = d[-1] = 5.0
        for i in range(1, n):
            w = 1.0 / d[i - 1]
            d[i] -= w
            y[i] -= w * y[i - 1]
        y[-1] /= d[-1]
        for i in range(n - 2, -1, -1):
            y[i] = (y[i] - y[i + 1]) / d[i]
        c = np.moveaxis(y, 0, axis)
    return np.ascontiguousarray(c)
