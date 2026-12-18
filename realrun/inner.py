# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Largest shapes inside a 2-D region: the inner circle and the largest axis-parallel
rectangle.

:func:`inner_rectangle1` is exact on real runs: the region is the union of its run boxes,
and the rectangle is the largest box ``[r0, r1) x [a, b)`` (integer rows, lattice
columns) that lies in it.  The columns are cut at every run endpoint, so the search runs
on the cells between consecutive endpoints, the largest-rectangle-in-a-histogram scan
row by row.

:func:`inner_circle` works on pixel centres, as :func:`realrun.distance.distance_transform`
does: the centre is the pixel of ``X`` whose centre is farthest from every pixel centre
outside ``X`` (beyond the region's bounding box counts as outside), and the radius is
that distance, so every pixel centre closer to the centre than the radius is in ``X``.
"""
from __future__ import annotations

import math

import numpy as np

from . import family as FM
from .distance import distance_transform
from .runset import RunSet

__all__ = ["inner_circle", "inner_rectangle1"]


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


def _circle_one(X):
    _check2d(X, "inner_circle")
    nan = {"center": (math.nan, math.nan), "radius": math.nan}
    if not len(X):
        return nan
    r = X.rows()[:, 0]
    box = ((int(r.min()), int(r.max()) + 1),
           (int(math.floor(X.starts.min())), int(math.ceil(X.ends.max()))))
    d = distance_transform(X.with_extent(None), border="background", box=box)
    k = int(np.argmax(d))
    if d.flat[k] <= 0:
        return nan                         # no pixel centre lies in X
    y, x = np.unravel_index(k, d.shape)
    return {"center": (float(box[0][0] + y + 0.5), float(box[1][0] + x + 0.5)),
            "radius": float(d.flat[k])}


def inner_circle(X, *, family=None):
    """The largest circle of pixel centres inside a 2-D region (see the module):
    ``{"center": (row, column), "radius": r}`` in run coordinates (the centre is a pixel
    centre; ``r`` is in the frame's physical units, pixels at the default pitch).  Ties go
    to the first pixel in row-major order.  A region with no pixel centre gets NaN.
    ``family="each"``: a list, one per element."""
    X, each = _dispatch(X, family, "inner_circle")
    if each:
        _check2d(X, "inner_circle")
        return [_circle_one(e) for e in X]
    return _circle_one(X)


def _largest_in_histogram(h, xs):
    """Largest ``height * width`` over the bars ``h`` (cells between ``xs[j]`` and
    ``xs[j+1]``): ``(area_units, j0, j1, height)`` with the cells ``j0..j1-1``; among equal
    areas the tallest, then the leftmost."""
    best = (0, 0, 0, 0)
    stack = []                            # (start cell, height)
    n = len(h)
    for j in range(n + 1):
        hj = int(h[j]) if j < n else 0
        start = j
        while stack and stack[-1][1] >= hj:
            s, hs = stack.pop()
            if hs:
                a = hs * int(xs[j] - xs[s])
                if a > best[0] or (a == best[0] and a and (-hs, s) < (-best[3], best[1])):
                    best = (a, s, j, hs)
            start = s
        stack.append((start, hj))
    return best


def _rect_one(X):
    _check2d(X, "inner_rectangle1")
    nan = {"rows": (math.nan, math.nan), "cols": (math.nan, math.nan), "area": 0.0}
    if not len(X):
        return nan
    U = X.with_extent(None)
    rows = U.rows()[:, 0].astype(np.int64)
    s, e = U.ustarts, U.uends
    xs = np.unique(np.concatenate([s, e]))
    r0 = int(rows.min())
    nr = int(rows.max()) - r0 + 1
    nc = len(xs) - 1
    if nr * nc > 50_000_000:
        raise MemoryError("inner_rectangle1: %d rows x %d cells is too large" % (nr, nc))
    cover = np.zeros((nr, nc + 1), np.int8)
    a = np.searchsorted(xs, s)
    b = np.searchsorted(xs, e)
    np.add.at(cover, (rows - r0, a), 1)
    np.add.at(cover, (rows - r0, b), -1)
    filled = np.cumsum(cover, axis=1)[:, :nc] > 0
    h = np.zeros(nc, np.int64)
    best = None                           # (area, -top row, -left cell, r_top, r_end, j0, j1)
    for i in range(nr):
        h = np.where(filled[i], h + 1, 0)
        area, j0, j1, hh = _largest_in_histogram(h, xs)
        if not area:
            continue
        top = i - hh + 1
        key = (area, -top, -j0)
        if best is None or key > best[0]:
            best = (key, top, i + 1, j0, j1)
    (area, _, _), top, end, j0, j1 = best
    q = U.quantum
    return {"rows": (r0 + top, r0 + end),
            "cols": (float(xs[j0]) * q, float(xs[j1]) * q),
            "area": float(area) * q}


def inner_rectangle1(X, *, family=None):
    """The largest axis-parallel rectangle inside a 2-D region, exact on real runs:
    ``{"rows": (r0, r1), "cols": (a, b), "area": A}`` for the box ``[r0, r1) x [a, b)`` in
    run coordinates (``A`` in run units, rows times columns).  Ties go to the topmost,
    then leftmost box.  An empty region gets NaN bounds and area 0.
    ``family="each"``: a list, one per element."""
    X, each = _dispatch(X, family, "inner_rectangle1")
    if each:
        _check2d(X, "inner_rectangle1")
        return [_rect_one(e) for e in X]
    return _rect_one(X)
