"""Gaussian smoothing whose weights are the same bits on every CPU.

``scipy.ndimage.gaussian_filter`` builds its kernel with ``numpy.exp``. NumPy picks its ``exp`` by the CPU's
instruction set, and on some CPUs a weight differs in its last bit. A pixel that lies exactly on a threshold
after smoothing then falls on the other side, so ``canny`` and ``local_threshold`` could give one pixel more or
less on another machine (R131 C review, PC report 082).

This module builds the same kernel as SciPy with a correctly rounded ``exp`` computed in decimal arithmetic
(:func:`_exp_fixed`), and smooths with ``scipy.ndimage.correlate1d`` axis by axis, as
``_gaussian_filter`` does. The kernel differs from SciPy's only where SciPy's ``exp`` and this one differ, by about
one unit in the last place of a weight; the filtered images differ from SciPy's by rounding only.
"""
from __future__ import annotations

import decimal
import functools
import math
import numbers

import numpy as np

_CTX = decimal.Context(prec=40, rounding=decimal.ROUND_HALF_EVEN, Emin=-999999, Emax=999999)


def _exp_fixed(x):
    """``exp(x)`` for an array of floats, correctly rounded, computed in decimal arithmetic (40 digits, then rounded
    once to the nearest float), so the result is the same on every CPU. ``numpy.exp`` differs from it in the last
    bit for a few per cent of arguments, by how much depends on the CPU. NaN stays NaN; -inf gives 0; values
    above 709.78 overflow to inf."""
    x = np.asarray(x, dtype=np.float64)
    out = np.empty(x.shape)
    flat, res = x.ravel(), out.ravel()
    for i, v in enumerate(flat.tolist()):
        res[i] = _exp1(v)
    return out


@functools.lru_cache(maxsize=4096)
def _exp1(v):
    if math.isnan(v):
        return math.nan
    if v == -math.inf:
        return 0.0
    if v > 709.8:
        return math.inf
    return float(_CTX.exp(decimal.Decimal(v)))          # Decimal(v) is the float's exact value


def _gaussian_kernel1d(sigma, order, radius):
    """The 1-D Gaussian kernel (or its *order*-th derivative) of half-width *radius*, as SciPy's
    ``_gaussian_kernel1d`` builds it, with :func:`_exp_fixed` and the polynomial evaluated in a fixed order."""
    return _kernel(float(sigma), int(order), int(radius)).copy()


@functools.lru_cache(maxsize=256)
def _kernel(sigma, order, radius):
    if order < 0:
        raise ValueError("order must be non-negative")
    sigma2 = sigma * sigma
    x = np.arange(-radius, radius + 1)
    phi_x = _exp_fixed(-0.5 / sigma2 * x ** 2)
    phi_x = phi_x / phi_x.sum()
    if order == 0:
        return phi_x
    # f(x) = q(x) * phi(x); q_{n+1}(x) = q_n'(x) - x q_n(x) / sigma^2, q_0 = 1 (coefficients, lowest power first)
    q = [1.0] + [0.0] * order
    for _ in range(order):
        nq = [0.0] * (order + 1)
        for i in range(order + 1):
            d = (i + 1) * q[i + 1] if i + 1 <= order else 0.0
            p = q[i - 1] * (1.0 / -sigma2) if i >= 1 else 0.0
            nq[i] = p + d
        q = nq
    xf = x.astype(np.float64)
    poly = np.zeros(xf.shape)
    xp = np.ones(xf.shape)
    for c in q:                                            # sum of q_i x^i, lowest power first
        poly = poly + xp * c
        xp = xp * xf
    return poly * phi_x


def _gaussian_filter1d(input, sigma, axis=-1, order=0, output=None, mode="reflect", cval=0.0, truncate=4.0, *,
                      radius=None):
    """``scipy.ndimage.gaussian_filter1d`` with the kernel of :func:`_gaussian_kernel1d`."""
    from scipy import ndimage
    sd = float(sigma)
    lw = int(truncate * sd + 0.5)
    if radius is not None:
        lw = radius
    if not isinstance(lw, numbers.Integral) or lw < 0:
        raise ValueError("Radius must be a nonnegative integer.")
    weights = _gaussian_kernel1d(sigma, order, lw)[::-1]
    return ndimage.correlate1d(input, weights, axis, output, mode, cval, 0)


def _per_axis(value, n, name):
    if isinstance(value, (str, bytes)) or not hasattr(value, "__len__"):
        return [value] * n
    value = list(value)
    if len(value) != n:
        raise RuntimeError("sequence argument must have length equal to input rank (%s)" % name)
    return value


def _gaussian_filter(input, sigma, order=0, output=None, mode="reflect", cval=0.0, truncate=4.0, *, radius=None):
    """``scipy.ndimage.gaussian_filter`` (all axes) with the kernel of :func:`_gaussian_kernel1d`.

    Same arguments and the same output type as SciPy's; the result differs from SciPy's by rounding only."""
    input = np.asarray(input)
    if output is None:
        output = np.zeros(input.shape, dtype=input.dtype.name)
    n = input.ndim
    orders = _per_axis(order, n, "order")
    sigmas = _per_axis(sigma, n, "sigma")
    modes = _per_axis(mode, n, "mode")
    radii = _per_axis(radius, n, "radius")
    axes = [(ii, sigmas[ii], orders[ii], modes[ii], radii[ii]) for ii in range(n) if sigmas[ii] > 1e-15]
    if axes:
        for axis, s, o, m, r in axes:
            _gaussian_filter1d(input, s, axis, o, output, m, cval, truncate, radius=r)
            input = output
    else:
        output[...] = input[...]
    return output
