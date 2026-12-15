# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Morphological skeleton by openings (Lantuejoul) and its reconstruction, on real runs
in any dimension.

With an element ``B`` and ``X (-) nB`` the erosion repeated ``n`` times::

    S_n = (X (-) nB)  -  open(X (-) nB, B)          n = 0, 1, ..., N
    X   = union over n of  S_n (+) nB               (exact reconstruction)

``N`` is the last ``n`` with ``X (-) nB`` non-empty.  The erosions, openings and
dilations are the run operations of :mod:`realrun.morph` taken without an extent (the
plane is unbounded, so the identity holds at every edge), which makes both directions
exact for any integer element and for real endpoints.  The usual element is the 3 x 3
box (``n`` then counts chessboard steps); the unit cross counts city-block steps, and a
disc or ball gives the skeleton of that element's multiples.
"""
from __future__ import annotations

import numpy as np

from . import family as FM
from .morph import dilate, erode, opening
from .runset import RunSet, difference, union

__all__ = ["morph_skeleton", "morph_skeleton_reconstruct"]


def _unit_box(ndim):
    from .se import box
    return box((1,) * (ndim - 1) + (1.0,))


def _single(X, family, name):
    FM.check_mode(family)
    if FM.is_family(X):
        if family is None:
            FM.refuse(name)
        if family == "each":
            raise ValueError("%s takes one region (family='union' merges first)" % name)
        X = FM.union_all(X)
    if not isinstance(X, RunSet):
        raise TypeError("%s takes a RunSet" % name)
    return X


def _check_n(v, name):
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) or v < 0:
        raise ValueError("%s must be None or a non-negative integer" % name)
    return int(v)


def morph_skeleton(X, se=None, *, max_n=None, family=None, native="auto"):
    """Skeleton subsets ``S_0 .. S_N`` of the region as a family (element ``n`` is ``S_n``;
    elements can be empty).  ``se`` defaults to the unit box (3 x 3 in 2-D, 3 x 3 x 3 in
    3-D).  ``max_n`` stops after ``S_max_n``; the last element then holds the whole
    remaining erosion, so :func:`morph_skeleton_reconstruct` still gives ``X``.  The
    union of the elements is the skeleton.  Every element keeps ``X``'s extent."""
    X = _single(X, family, "morph_skeleton")
    max_n = _check_n(max_n, "max_n")
    B = _unit_box(X.ndim) if se is None else se
    cur = X.with_extent(None)
    parts = []
    n = 0
    while len(cur):
        if max_n is not None and n == max_n:
            parts.append(cur)
            break
        parts.append(difference(cur, opening(cur, B, native=native), native=native))
        cur = erode(cur, B, native=native)
        n += 1
    if not parts:
        return FM.RunFamily.empty(0, X.ndim, extent=X.extent, frame=X.frame,
                                  quantum=X.quantum)
    return FM.family_of(*[p.with_extent(X.extent) for p in parts])


def morph_skeleton_reconstruct(S, se=None, *, n_min=0, native="auto"):
    """``union over n >= n_min of S_n (+) nB`` for the family from :func:`morph_skeleton`
    (the same ``se``).  ``n_min = 0`` gives the region back exactly; ``n_min = k`` gives
    the opening of the region by ``kB``."""
    if not FM.is_family(S):
        raise TypeError("morph_skeleton_reconstruct takes the family from morph_skeleton")
    n_min = _check_n(n_min, "n_min")
    m = FM.count(S)
    if not m:
        return RunSet.empty(S.ndim, extent=S.extent, frame=S.frame, quantum=S.quantum)
    B = _unit_box(S.ndim) if se is None else se
    parts = [p.with_extent(None) for p in S]
    R = parts[-1] if m - 1 >= n_min else parts[-1].difference(parts[-1])
    for k in range(m - 2, -1, -1):
        if len(R):
            R = dilate(R, B, native=native)
        if k >= n_min:
            R = union(R, parts[k], native=native)
    return R.with_extent(S.extent)
