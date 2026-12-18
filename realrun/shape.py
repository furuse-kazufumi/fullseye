# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Shape features of 2-D real-run regions taken as solids (the union of their run boxes):
circularity, roundness, third-order central moments and Hu's invariants.

All of them are computed from exact quantities of the solid region: the area and
centroid, the farthest point of the region from the centroid, the outline of
:func:`realrun.contour.contours` (integrated in closed form along each edge) and the
integrals of polynomials over the run boxes.  Coordinates are run coordinates
``(row, column)``; the pitch is not applied.  These are the solid-region definitions, so
values differ from HALCON's, which measure on contour pixels: a pixel square has
circularity ``2 / pi`` here.

:func:`perimeter_crofton` is the perimeter by the Cauchy-Crofton formula on 8 lattice
directions, computed with set operations on the runs; it converges on discs, unlike the
length of the staircase outline (:func:`realrun.region.boundary_measure`).
"""
from __future__ import annotations

import math

import numpy as np

from . import family as FM
from .contour import contours
from .runset import RunSet, symmetric_difference, translate

__all__ = ["circularity", "roundness", "central_moments", "hu_moments", "perimeter_crofton"]


def _dispatch(X, family, name):
    FM.check_mode(family)
    if not FM.is_family(X):
        if not isinstance(X, RunSet):
            raise TypeError("%s takes a RunSet or a RunFamily" % name)
        return X, False
    if family is None:
        FM.refuse(name)
    if family == "union":
        return FM.union_all(X), False
    return X, True


def _check2d(X, name):
    if X.ndim != 2:
        raise ValueError("%s is defined for 2-D regions, got ndim=%d" % (name, X.ndim))


def _boxes(X):
    """Row and column bounds of every run, shifted by ``(y0, x0)`` for accuracy."""
    r = X.rows()[:, 0].astype(np.float64)
    y0 = float(r.min())
    x0 = float(np.floor(X.starts.min()))
    return r - y0, r + 1.0 - y0, X.starts - x0, X.ends - x0, y0, x0


def _raw(X, order):
    """Raw moments ``m[p][q] = sum of integral y**p x**q`` over the boxes (shifted)."""
    ya, yb, xa, xb, y0, x0 = _boxes(X)
    m = np.zeros((order + 1, order + 1))
    for p in range(order + 1):
        fy = (yb ** (p + 1) - ya ** (p + 1)) / (p + 1)
        for q in range(order + 1 - p):
            fx = (xb ** (q + 1) - xa ** (q + 1)) / (q + 1)
            m[p, q] = float(np.sum(fy * fx))
    return m, y0, x0


def _central(X, order=3):
    m, y0, x0 = _raw(X, order)
    a = m[0, 0]
    cy, cx = m[1, 0] / a, m[0, 1] / a
    mu = np.zeros_like(m)
    for p in range(order + 1):
        for q in range(order + 1 - p):
            s = 0.0
            for i in range(p + 1):
                for j in range(q + 1):
                    s += (math.comb(p, i) * math.comb(q, j) * (-cy) ** (p - i)
                          * (-cx) ** (q - j) * m[i, j])
            mu[p, q] = s
    return mu, (cy + y0, cx + x0)


_NAN_MOM = {"mu20": math.nan, "mu11": math.nan, "mu02": math.nan, "mu30": math.nan,
            "mu21": math.nan, "mu12": math.nan, "mu03": math.nan}


def _moments_one(X):
    _check2d(X, "central_moments")
    if not len(X):
        return dict(_NAN_MOM)
    mu, _ = _central(X)
    return {"mu20": mu[2, 0], "mu11": mu[1, 1], "mu02": mu[0, 2], "mu30": mu[3, 0],
            "mu21": mu[2, 1], "mu12": mu[1, 2], "mu03": mu[0, 3]}


def central_moments(X, *, family=None):
    """Central moments of order 2 and 3 of the solid region, exact up to rounding:
    ``mu_pq`` is the integral of ``(row - row_c)**p (column - column_c)**q`` over the
    region (``p`` counts rows, ``q`` columns).  Keys ``mu20, mu11, mu02, mu30, mu21,
    mu12, mu03``; NaN for an empty region.  ``family="each"``: a dict of arrays."""
    X, each = _dispatch(X, family, "central_moments")
    if each:
        _check2d(X, "central_moments")
        rows = [_moments_one(e) for e in X]
        return {k: np.array([r[k] for r in rows]) for k in _NAN_MOM}
    return _moments_one(X)


def _hu_one(X):
    _check2d(X, "hu_moments")
    if not len(X):
        return np.full(7, math.nan)
    mu, _ = _central(X)
    a = mu[0, 0]

    def eta(p, q):                         # p: power of x (columns), q: power of y (rows)
        return mu[q, p] / a ** (1 + (p + q) / 2)

    n20, n02, n11 = eta(2, 0), eta(0, 2), eta(1, 1)
    n30, n03, n21, n12 = eta(3, 0), eta(0, 3), eta(2, 1), eta(1, 2)
    h1 = n20 + n02
    h2 = (n20 - n02) ** 2 + 4 * n11 ** 2
    h3 = (n30 - 3 * n12) ** 2 + (3 * n21 - n03) ** 2
    h4 = (n30 + n12) ** 2 + (n21 + n03) ** 2
    h5 = ((n30 - 3 * n12) * (n30 + n12) * ((n30 + n12) ** 2 - 3 * (n21 + n03) ** 2)
          + (3 * n21 - n03) * (n21 + n03) * (3 * (n30 + n12) ** 2 - (n21 + n03) ** 2))
    h6 = ((n20 - n02) * ((n30 + n12) ** 2 - (n21 + n03) ** 2)
          + 4 * n11 * (n30 + n12) * (n21 + n03))
    h7 = ((3 * n21 - n03) * (n30 + n12) * ((n30 + n12) ** 2 - 3 * (n21 + n03) ** 2)
          - (n30 - 3 * n12) * (n21 + n03) * (3 * (n30 + n12) ** 2 - (n21 + n03) ** 2))
    return np.array([h1, h2, h3, h4, h5, h6, h7])


def hu_moments(X, *, family=None):
    """Hu's seven moment invariants (1962) of the solid region, from the normalised central
    moments with ``x`` the column and ``y`` the row (the convention of OpenCV's
    ``HuMoments``).  Invariant under moving, scaling and rotating; a mirror image flips the
    sign of the seventh.  Array of 7 (NaN when empty); ``family="each"``: ``(count, 7)``."""
    X, each = _dispatch(X, family, "hu_moments")
    if each:
        _check2d(X, "hu_moments")
        return np.array([_hu_one(e) for e in X]).reshape(-1, 7)
    return _hu_one(X)


def _circ_one(X):
    _check2d(X, "circularity")
    if not len(X):
        return math.nan
    _, (cy, cx) = _central(X, 1)
    r = X.rows()[:, 0].astype(np.float64)
    dy = np.maximum(np.abs(r - cy), np.abs(r + 1.0 - cy))
    dx = np.maximum(np.abs(X.starts - cx), np.abs(X.ends - cx))
    rmax2 = float(np.max(dy * dy + dx * dx))
    return float(X.area() / (math.pi * rmax2))


def circularity(X, *, family=None):
    """``area / (pi * R**2)`` with ``R`` the largest distance from the centroid to a point
    of the solid region (a corner of a run box): 1 for a disc, less for every other
    shape.  NaN for an empty region; ``family="each"``: an array."""
    X, each = _dispatch(X, family, "circularity")
    if each:
        _check2d(X, "circularity")
        return np.array([_circ_one(e) for e in X], np.float64)
    return _circ_one(X)


def _seg_integrals(A, B, c):
    """Per segment from ``A[k]`` to ``B[k]``: the length and the integrals of ``|p - c|``
    and ``|p - c|**2`` along it (closed forms)."""
    d = B - A
    L = np.hypot(d[:, 0], d[:, 1])
    u = d / L[:, None]
    w = A - c
    t0 = np.einsum("ij,ij->i", w, u)        # signed position of A along the line
    h = np.abs(w[:, 0] * u[:, 1] - w[:, 1] * u[:, 0])   # distance from c to the line
    t1 = t0 + L
    h2 = h * h
    safe = np.where(h > 0, h, 1.0)

    def F(t):
        return np.where(h > 0, 0.5 * (t * np.sqrt(t * t + h2) + h2 * np.arcsinh(t / safe)),
                        0.5 * t * np.abs(t))

    return L, F(t1) - F(t0), (t1 ** 3 - t0 ** 3) / 3.0 + h2 * L


def _round_one(X):
    _check2d(X, "roundness")
    nan = {"distance": math.nan, "sigma": math.nan, "roundness": math.nan}
    if not len(X):
        return nan
    _, (cy, cx) = _central(X, 1)
    P = contours(X)
    A = np.concatenate(P)
    B = np.concatenate([np.roll(p, -1, axis=0) for p in P])
    L, i1, i2 = _seg_integrals(A, B, np.array([cy, cx]))
    total = float(L.sum())
    mu = float(i1.sum()) / total
    sigma = math.sqrt(max(float(i2.sum()) / total - mu * mu, 0.0))
    return {"distance": mu, "sigma": sigma, "roundness": 1.0 - sigma / mu}


def roundness(X, *, family=None):
    """Roundness from the distance between the centroid and the outline (outer and hole
    contours of :func:`realrun.contour.contours`), averaged along the outline's length:
    ``{"distance": mean, "sigma": standard deviation, "roundness": 1 - sigma / mean}``.
    The integrals along each edge are in closed form.  NaN when empty;
    ``family="each"``: a list of dicts."""
    X, each = _dispatch(X, family, "roundness")
    if each:
        _check2d(X, "roundness")
        return [_round_one(e) for e in X]
    return _round_one(X)


# Cauchy-Crofton in the plane: for a step ``v`` the area of X symmetric-difference X moved
# by ``v`` is ``integral |n . v| ds`` over the boundary, and the mean of ``|cos|`` over
# the half circle is ``2 / pi``.  The 8 directions are the axes, the diagonals and the
# knight steps, each weighted by the arc of the half circle nearest to it (axes
# 26.57/180, knight steps 22.5/180, diagonals 18.43/180), so straight edges of every
# orientation are measured within -1.5 % to +1.3 %.
_CROFTON2_DIRS = [(0, 1), (1, 2), (1, 1), (2, 1), (1, 0), (2, -1), (1, -1), (1, -2)]


def _crofton2_weights():
    ang = [math.atan2(r, c) for r, c in _CROFTON2_DIRS]          # increasing, in [0, pi)
    w = []
    for i, a in enumerate(ang):
        prev = ang[i - 1] - (math.pi if i == 0 else 0.0)
        nxt = ang[i + 1] if i + 1 < len(ang) else ang[0] + math.pi
        w.append(((nxt - prev) / 2) / math.pi)
    return tuple(w)


_CROFTON2_W = _crofton2_weights()


def _perimeter_one(X):
    _check2d(X, "perimeter_crofton")
    if not len(X):
        return 0.0
    Y = X.with_extent(None)
    tot = 0.0
    for w, v in zip(_CROFTON2_W, _CROFTON2_DIRS):
        tot += w * symmetric_difference(Y, translate(Y, v)).area() / math.hypot(*v)
    return math.pi / 2 * tot


def perimeter_crofton(X, *, family=None):
    """Perimeter by the Cauchy-Crofton formula on 8 lattice directions (run coordinates).

    For each direction ``v`` the area of ``X`` symmetric-difference ``X`` moved by ``v`` is
    measured exactly on the runs (so real endpoints count), divided by ``|v|`` and
    averaged with fixed weights; the result is ``pi / 2`` times that mean.  Same input,
    same value.  Discs converge to ``2 pi r`` (within 0.4 % from radius 5, 0.05 % from
    radius 20); a long straight edge between -1.5 % and +1.3 % depending on its angle,
    and with the corners a square of side 200 between -1.8 % and +1.2 % (side 80: -2.3 %
    to +1.2 %).  Parts thinner than two pixels are undercounted.  0 for an empty region;
    ``family="each"``: an array.  The staircase length stays
    :func:`realrun.region.boundary_measure`."""
    X, each = _dispatch(X, family, "perimeter_crofton")
    if each:
        _check2d(X, "perimeter_crofton")
        return np.array([_perimeter_one(e) for e in X], np.float64)
    return _perimeter_one(X)
