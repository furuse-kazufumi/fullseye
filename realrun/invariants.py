# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Moment invariants in HALCON's published forms, and the thickness along the main axis, of
2-D real-run regions.

Moments are taken in one of two samplings:

* ``sampling="area"`` (the default, as everywhere in :mod:`realrun.shape`): integrals over
  the solid region, exact up to rounding for any real endpoints.
* ``sampling="pixels"``: sums over the centres of the pixels of the region, the way HALCON
  sums ``(Z0 - Z)**i (S0 - S)**j`` over the pixels.  The region must lie on pixel
  boundaries (``ValueError`` otherwise).  The two samplings differ only by the terms of a
  pixel's own extent (for example ``area / 12`` in ``mu20``).

Indices follow HALCON: in ``M_ij`` the first index counts rows (``line-dependent``), the
second columns.  ``F`` is the area (the number of pixels with ``"pixels"``).

* :func:`moments_2nd_invar`: ``M11, M20, M02`` with ``M_ij = mu_ij / F**2``.
* :func:`moments_2nd_rel_invar`: ``PHI1 = M20 + M02``, ``PHI2 = (M20 - M02)**2 + 4 * M11**2``
  from the ``M_ij`` of :func:`moments_2nd_invar`, as printed in HALCON's reference from version 13 on.
  (Version 12 printed ``(M20 + M02)**2 + M11**2``, which changes when the region is turned; Fullseye
  computed that up to 1.3.5.)
* :func:`moments_3rd_invar`: ``M21, M12, M03, M30`` scale-normalised,
  ``M_ij = mu_ij / F**(1 + (i + j) / 2) = mu_ij / F**2.5``.  HALCON's reference prints ``mu_ij / F**3``
  (versions 12 to 25.11), which still changes with the size; multiply by ``F**-0.5`` for that value.
* :func:`moments_central_invar`: ``PSI1 = I1 / F**4``, ``PSI2 = I2 / F**10``,
  ``PSI3 = I3 / F**7``, ``PSI4 = I4 / F**11`` with Flusser and Suk's affine invariants
  ``I1 .. I4`` of the central moments (invariant under moving and any regular linear map).
* :func:`region_thickness`: the thickness along the main axis.
"""
from __future__ import annotations

import math

import numpy as np

from . import family as FM
from .runset import RunSet
from .shape import _central, _check2d, _dispatch

__all__ = ["moments_2nd_invar", "moments_2nd_rel_invar", "moments_3rd_invar",
           "moments_central_invar", "region_thickness"]

_SAMPLINGS = ("area", "pixels")


def _power_sums(a, b, q):
    """``sum_{c=a}^{b-1} (c + 1/2)**q`` for integer arrays ``a <= b`` and ``q <= 3``."""
    n = (b - a).astype(np.float64)
    u = a.astype(np.float64) + 0.5             # first centre
    # moments of the centres u, u + 1, ..., u + n - 1 in closed form
    s1 = n * u + n * (n - 1) / 2.0
    if q == 0:
        return n
    if q == 1:
        return s1
    k2 = (n - 1) * n * (2 * n - 1) / 6.0       # sum of k**2, k = 0 .. n-1
    s2 = n * u * u + 2 * u * n * (n - 1) / 2.0 + k2
    if q == 2:
        return s2
    k3 = (n * (n - 1) / 2.0) ** 2
    return n * u ** 3 + 3 * u * u * n * (n - 1) / 2.0 + 3 * u * k2 + k3


def _central_pixels(X, order=3):
    """Central moments (``mu[p, q]``, ``p`` rows) summed over pixel centres."""
    if not X.on_pixel_boundaries():
        raise ValueError('sampling="pixels" needs a region on pixel boundaries; '
                         'use sampling="area" or snap the region first')
    r = X.rows()[:, 0].astype(np.int64)
    a = np.rint(X.starts).astype(np.int64)
    b = np.rint(X.ends).astype(np.int64)
    y0, x0 = int(r.min()), int(a.min())
    r, a, b = r - y0, a - x0, b - x0
    yc = r.astype(np.float64) + 0.5
    m = np.zeros((order + 1, order + 1))
    for q in range(order + 1):
        sq = _power_sums(a, b, q)
        for p in range(order + 1 - q):
            m[p, q] = float(np.sum(yc ** p * sq))
    F = m[0, 0]
    cy, cx = m[1, 0] / F, m[0, 1] / F
    mu = np.zeros_like(m)
    for p in range(order + 1):
        for q in range(order + 1 - p):
            s = 0.0
            for i in range(p + 1):
                for j in range(q + 1):
                    s += (math.comb(p, i) * math.comb(q, j) * (-cy) ** (p - i)
                          * (-cx) ** (q - j) * m[i, j])
            mu[p, q] = s
    return mu


def _mu(X, sampling, name):
    if sampling not in _SAMPLINGS:
        raise ValueError("sampling must be 'area' or 'pixels'")
    _check2d(X, name)
    if not len(X):
        return None
    if sampling == "pixels":
        return _central_pixels(X)
    return _central(X)[0]


def _feature(X, family, name, fn, keys, sampling):
    X, each = _dispatch(X, family, name)
    if each:
        _check2d(X, name)
        rows = [fn(_mu(e, sampling, name)) for e in X]
        return {k: np.array([r[k] for r in rows], np.float64) for k in keys}
    return fn(_mu(X, sampling, name))


_K2 = ("M11", "M20", "M02")


def _m2(mu):
    if mu is None:
        return {k: math.nan for k in _K2}
    F2 = mu[0, 0] ** 2
    return {"M11": mu[1, 1] / F2, "M20": mu[2, 0] / F2, "M02": mu[0, 2] / F2}


def moments_2nd_invar(X, *, sampling="area", family=None):
    """``{"M11", "M20", "M02"}`` with ``M_ij = mu_ij / F**2`` (HALCON's
    ``moments_region_2nd_invar``; first index rows).  NaN when empty;
    ``family="each"``: a dict of arrays."""
    return _feature(X, family, "moments_2nd_invar", _m2, _K2, sampling)


_KR = ("PHI1", "PHI2")


def _rel(mu):
    m = _m2(mu)
    return {"PHI1": m["M20"] + m["M02"], "PHI2": (m["M20"] - m["M02"]) ** 2 + 4 * m["M11"] ** 2}


def moments_2nd_rel_invar(X, *, sampling="area", family=None):
    """``{"PHI1", "PHI2"}``: ``PHI1 = M20 + M02`` and ``PHI2 = (M20 - M02)**2 + 4 * M11**2``
    from :func:`moments_2nd_invar`, the formulas printed in HALCON's reference (version 13 on) for
    ``moments_region_2nd_rel_invar``: Hu's first two invariants.  Both stay the same under
    moving, scaling and rotating.  NaN when empty; ``family="each"``: a dict of arrays."""
    return _feature(X, family, "moments_2nd_rel_invar", _rel, _KR, sampling)


_K3 = ("M21", "M12", "M03", "M30")


def _m3(mu):
    if mu is None:
        return {k: math.nan for k in _K3}
    F = mu[0, 0]
    return {"M21": mu[2, 1] / F ** 2.5, "M12": mu[1, 2] / F ** 2.5,
            "M03": mu[0, 3] / F ** 2.5, "M30": mu[3, 0] / F ** 2.5}


def moments_3rd_invar(X, *, sampling="area", family=None):
    """``{"M21", "M12", "M03", "M30"}``: third-order central moments made scale-invariant,
    ``M_ij = mu_ij / F**2.5`` (first index rows, as HALCON's ``moments_region_3rd_invar``
    names them; its reference divides by ``F**3``, which still changes with the size).  NaN when empty; ``family="each"``: a dict of arrays."""
    return _feature(X, family, "moments_3rd_invar", _m3, _K3, sampling)


_KP = ("PSI1", "PSI2", "PSI3", "PSI4")


def _affine(mu):
    """Flusser and Suk's affine invariants ``I1 .. I4`` (numerators) of the central
    moments, with ``x`` the column and ``y`` the row (any axis order gives the same
    values: every invariant has even weight)."""
    u20, u11, u02 = mu[0, 2], mu[1, 1], mu[2, 0]
    u30, u21, u12, u03 = mu[0, 3], mu[1, 2], mu[2, 1], mu[3, 0]
    I1 = u20 * u02 - u11 ** 2
    I2 = (u30 ** 2 * u03 ** 2 - 6 * u30 * u21 * u12 * u03 + 4 * u30 * u12 ** 3
          + 4 * u21 ** 3 * u03 - 3 * u21 ** 2 * u12 ** 2)
    I3 = (u20 * (u21 * u03 - u12 ** 2) - u11 * (u30 * u03 - u21 * u12)
          + u02 * (u30 * u12 - u21 ** 2))
    I4 = (u20 ** 3 * u03 ** 2 - 6 * u20 ** 2 * u11 * u12 * u03
          - 6 * u20 ** 2 * u02 * u21 * u03 + 9 * u20 ** 2 * u02 * u12 ** 2
          + 12 * u20 * u11 ** 2 * u21 * u03 + 6 * u20 * u11 * u02 * u30 * u03
          - 18 * u20 * u11 * u02 * u21 * u12 - 8 * u11 ** 3 * u30 * u03
          - 6 * u20 * u02 ** 2 * u30 * u12 + 9 * u20 * u02 ** 2 * u21 ** 2
          + 12 * u11 ** 2 * u02 * u30 * u12 - 6 * u11 * u02 ** 2 * u30 * u21
          + u02 ** 3 * u30 ** 2)
    return I1, I2, I3, I4


def _psi(mu):
    if mu is None:
        return {k: math.nan for k in _KP}
    F = mu[0, 0]
    I1, I2, I3, I4 = _affine(mu)
    return {"PSI1": I1 / F ** 4, "PSI2": I2 / F ** 10, "PSI3": I3 / F ** 7,
            "PSI4": I4 / F ** 11}


def moments_central_invar(X, *, sampling="area", family=None):
    """``{"PSI1", "PSI2", "PSI3", "PSI4"}``: Flusser and Suk's moment invariants under
    moving and any regular linear map (rotating, scaling, shearing, mirroring), divided by
    the powers of the area that HALCON's ``moments_region_central_invar`` prints
    (``F**4, F**10, F**7, F**11``).  With ``sampling="area"`` they are exact invariants of
    the solid region.  NaN when empty; ``family="each"``: a dict of arrays."""
    return _feature(X, family, "moments_central_invar", _psi, _KP, sampling)


# ---------------------------------------------------------------- thickness ---
def _thickness_one(X, chunk=1 << 20):
    from .region import moments
    _check2d(X, "region_thickness")
    if not len(X):
        return np.zeros(0), np.zeros(0, np.int64)
    mo = moments(X)
    cy, cx = (float(v) for v in mo["center"])
    a = float(mo["angle"])
    d = np.array([-math.sin(a), math.cos(a)])         # main axis (row, column)
    n = np.array([math.cos(a), math.sin(a)])          # perpendicular
    r = X.rows()[:, 0].astype(np.float64) - cy
    y0, y1 = r, r + 1.0
    x0, x1 = X.starts - cx, X.ends - cx
    proj = np.stack([y0 * d[0] + x0 * d[1], y0 * d[0] + x1 * d[1],
                     y1 * d[0] + x0 * d[1], y1 * d[0] + x1 * d[1]])
    pmin, pmax = proj.min(axis=0), proj.max(axis=0)
    k0, k1 = int(math.ceil(pmin.min())), int(math.floor(pmax.max()))
    ks = np.arange(k0, k1 + 1, dtype=np.float64)
    lo = np.full(len(ks), np.inf)
    hi = np.full(len(ks), -np.inf)
    # a point k d + u n of the line through k d lies in a box when both coordinates do;
    # each coordinate bound gives an interval for u (or all / nothing when n is parallel)
    step = max(1, chunk // max(1, len(ks)))
    for i in range(0, len(r), step):
        sl = slice(i, i + step)
        kk = ks[:, None]
        cand = (kk >= pmin[sl][None, :]) & (kk <= pmax[sl][None, :])
        if not cand.any():
            continue
        ulo = np.full(cand.shape, -np.inf)
        uhi = np.full(cand.shape, np.inf)
        for comp, b0, b1 in ((0, y0[sl], y1[sl]), (1, x0[sl], x1[sl])):
            base = kk * d[comp]
            if abs(n[comp]) > 1e-15:
                t0 = (b0[None, :] - base) / n[comp]
                t1 = (b1[None, :] - base) / n[comp]
                ulo = np.maximum(ulo, np.minimum(t0, t1))
                uhi = np.minimum(uhi, np.maximum(t0, t1))
            else:
                inside = (base >= b0[None, :]) & (base <= b1[None, :])
                cand &= inside
        ok = cand & (ulo <= uhi)
        lo = np.minimum(lo, np.where(ok, ulo, np.inf).min(axis=1))
        hi = np.maximum(hi, np.where(ok, uhi, -np.inf).max(axis=1))
    th = np.where(np.isfinite(lo), hi - lo, 0.0)
    hist = np.bincount(np.rint(th).astype(np.int64), minlength=int(np.rint(th).max()) + 1)
    return th, hist


def region_thickness(X, *, family=None):
    """Thickness of the solid region along its main axis (the major axis of the ellipse
    with the same second moments, through the centroid; :func:`realrun.region.moments`):
    for every point of the axis at an integer distance ``k`` from the centroid that a
    line perpendicular to the axis through it meets the region, the distance between the
    farthest-apart points of the region on that line (holes do not shorten it, as in
    HALCON's ``get_region_thickness``).  Returns ``(thickness, histogram)``: the
    thicknesses in order along the axis, and ``histogram[t]`` the number of them that
    round to ``t``. The profile depends on the sampled axis of a nearly isotropic region.
    等方に近い領域では、画素化に伴う主軸の変化で厚さの並びが変わる。
    Empty arrays when the region is empty; ``family="each"``: a list of
    pairs."""
    FM.check_mode(family)
    if FM.is_family(X):
        if family is None:
            FM.refuse("region_thickness")
        if family == "each":
            return [_thickness_one(e) for e in X]
        X = FM.union_all(X)
    elif not isinstance(X, RunSet):
        raise TypeError("region_thickness takes a RunSet or a RunFamily")
    return _thickness_one(X)
