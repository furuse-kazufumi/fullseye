# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Geodesic morphology on real runs: dilation inside a mask, erosion above a mask, and
reconstruction.

``geodesic_dilate(X, mask, se, n)`` repeats ``X <- dilate(X, se) & mask`` ``n`` times
(starting from ``X & mask``); ``geodesic_erode(X, mask, se, n)`` repeats
``X <- erode(X, se) | mask`` (starting from ``X | mask``).  With ``iterations=None`` both
repeat until nothing changes.  :func:`reconstruct` is the dilation repeated until
nothing changes: the parts of the mask connected to the marker.  For the unit elements
(``connectivity`` 4 / 8 in 2-D, 6 / 26 in 3-D) it is computed in one step from the
connected components of the mask, so it costs one labelling however long the paths are.
The default element is the unit box (8- / 26-connected).
"""
from __future__ import annotations

import numpy as np

from . import family as FM
from . import se as S
from .morph import dilate, erode
from .runset import RunSet, difference, intersection, union

__all__ = ["geodesic_dilate", "geodesic_erode", "reconstruct"]


def _check(X, mask, name):
    for v, what in ((X, "marker"), (mask, "mask")):
        if FM.is_family(v):
            raise TypeError("%s takes single regions; merge a family with union_all first"
                            % name)
        if not isinstance(v, RunSet):
            raise TypeError("%s: the %s must be a RunSet" % (name, what))
    if X.ndim != mask.ndim:
        raise ValueError("%s: marker and mask differ in dimension" % name)


def _iters(n):
    if n is None:
        return None
    if isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)) or n < 0:
        raise ValueError("iterations must be None or a non-negative integer")
    return int(n)


def _elem(se, ndim):
    return S.box((1,) * ndim) if se is None else se


def geodesic_dilate(X, mask, se=None, iterations=1, *, native="auto"):
    """Dilation of ``X`` inside ``mask``, ``iterations`` times (``None``: until nothing
    changes)."""
    _check(X, mask, "geodesic_dilate")
    n = _iters(iterations)
    se = _elem(se, X.ndim)
    Y = intersection(X, mask, native=native)
    k = 0
    while n is None or k < n:
        Z = intersection(dilate(Y, se, native=native), mask, native=native)
        k += 1
        if Z.equals(Y):
            break
        Y = Z
    return Y


def geodesic_erode(X, mask, se=None, iterations=1, *, border="ignore", native="auto"):
    """Erosion of ``X`` above ``mask`` (the result always contains ``mask``),
    ``iterations`` times (``None``: until nothing changes).  ``border`` is the erosion's
    border rule."""
    _check(X, mask, "geodesic_erode")
    n = _iters(iterations)
    se = _elem(se, X.ndim)
    Y = union(X, mask, native=native)
    k = 0
    while n is None or k < n:
        Z = union(erode(Y, se, border=border, native=native), mask, native=native)
        k += 1
        if Z.equals(Y):
            break
        Y = Z
    return Y


_UNIT = {2: {4: 1, 8: 2}, 3: {6: 1, 18: 2, 26: 3}}


def reconstruct(marker, mask, connectivity=None, *, se=None, native="auto"):
    """Morphological reconstruction by dilation: the parts of ``mask`` reached from
    ``marker & mask`` by repeated dilation inside ``mask``.

    With ``se=None`` the element is the unit one for ``connectivity`` (default 8 in 2-D,
    26 in 3-D, as for :func:`realrun.family.connection`) and the result is the union of the
    connected components of ``mask`` that meet the marker (one labelling).  For
    pixel-boundary regions this equals repeating the dilation by the 3 x 3 box (8) or
    cross (4) until nothing changes.  With an explicit ``se`` the dilation is repeated."""
    _check(marker, mask, "reconstruct")
    if se is not None:
        return geodesic_dilate(marker, mask, se, None, native=native)
    nd = mask.ndim
    if connectivity is not None and nd in _UNIT and connectivity not in _UNIT[nd]:
        raise ValueError("connectivity for %d-D must be one of %s" % (nd, sorted(_UNIT[nd])))
    seed = intersection(marker, mask, native=native)
    if not len(seed):
        return difference(mask, mask, native=native)
    F = FM.connection(mask, connectivity)
    hit = FM.area(intersection(F, seed, family="each", native=native), family="each") > 0
    keep = [e for e, h in zip(F, np.asarray(hit)) if h]
    return FM.union_all(FM.family_of(*keep))
