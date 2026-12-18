# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Morphological skeleton by openings (Lantuejoul) and its reconstruction, size
distributions (granulometry and pattern spectrum), area opening and closing, and
opening and closing by reconstruction, on real runs in any dimension.

With an element ``B`` and ``X (-) nB`` the erosion repeated ``n`` times::

    S_n = (X (-) nB)  -  open(X (-) nB, B)          n = 0, 1, ..., N
    X   = union over n of  S_n (+) nB               (exact reconstruction)

``N`` is the last ``n`` with ``X (-) nB`` non-empty.  The erosions, openings and
dilations are the run operations of :mod:`realrun.morph` taken without an extent (the
plane is unbounded, so the identity holds at every edge), which makes both directions
exact for any integer element and for real endpoints.  The usual element is the 3 x 3
box (``n`` then counts chessboard steps); the unit cross counts city-block steps, and a
disc or ball gives the skeleton of that element's multiples.

The size distribution measures the area left by the opening (or added by the closing)
with an element of growing size; with exact digital discs and balls on runs, the areas
are exact for real endpoints too.
"""
from __future__ import annotations

import numpy as np

from . import family as FM
from .morph import closing, dilate, erode, opening
from .runset import RunSet, complement, difference, intersection, union

__all__ = ["morph_skeleton", "morph_skeleton_reconstruct", "granulometry",
           "pattern_spectrum", "size_map", "area_open", "area_close",
           "opening_by_reconstruction", "closing_by_reconstruction"]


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


# ------------------------------------------------------------- size distributions ---
def _element(shape, ndim, r):
    from .se import box, sphere
    if callable(shape):
        return shape(r)
    if shape == "round":
        return sphere(ndim, r)
    if shape == "box":
        return box((int(r),) * (ndim - 1) + (float(r),))
    raise ValueError("shape must be 'round', 'box' or a callable size -> element, got %r"
                     % (shape,))


def _sizes(sizes, shape):
    v = np.asarray(sizes, np.float64).reshape(-1)
    if not len(v) or not np.all(np.isfinite(v)) or np.any(v < 0):
        raise ValueError("sizes must be non-negative finite numbers")
    if np.any(np.diff(v) <= 0):
        raise ValueError("sizes must increase")
    if shape == "box" and np.any(v != np.round(v)):
        raise ValueError("box sizes must be whole numbers")
    return v


def granulometry(X, sizes, *, shape="round", kind="opening", sieve=True,
                 border="ignore", family=None, native="auto"):
    """Areas of the sieve by each ``r`` in the increasing ``sizes``.  ``shape``:
    ``"round"`` (default; the exact digital disc in 2-D, ball in 3-D, radius ``r``),
    ``"box"`` (half-width ``r`` on every axis) or a callable ``r -> element``.  Size 0 is
    the region itself.

    Exact digital discs are not nested in the sense openings need (``opening(X,
    disc(5))`` can be larger than ``opening(X, disc(3.5))``), so with ``sieve=True``
    (default) the opening at ``r`` is the union of the openings at every listed size
    ``>= r`` -- itself an opening -- and the closing at ``r`` the intersection of the
    closings at every listed size ``>= r``.  The areas are then non-increasing
    (openings) or non-decreasing (closings) for any element.  ``sieve=False`` gives the
    plain areas of ``opening(X, B_r)`` / ``closing(X, B_r)``; for boxes the two agree.
    ``border`` as in :func:`realrun.morph.opening`.

    A family with ``family="each"`` gives one row per element (shape ``(count,
    len(sizes))``): each element is sieved on its own, so the size distribution of every
    grain comes from one batched opening per size.  ``family="union"`` merges first."""
    if kind not in ("opening", "closing"):
        raise ValueError("kind must be 'opening' or 'closing', got %r" % (kind,))
    each = FM.is_family(X) and family == "each"
    if each:
        FM.check_mode(family)
    else:
        X = _single(X, family, "granulometry")
    v = _sizes(sizes, shape)
    op = opening if kind == "opening" else closing
    acc = intersection if kind == "closing" else union
    fam = {"family": "each"} if each else {}
    out = np.empty((FM.count(X), len(v)) if each else len(v))
    run = None
    for i in range(len(v) - 1, -1, -1):
        r = v[i]
        Y = X if r == 0 else op(X, _element(shape, X.ndim, r), border=border,
                                native=native, **fam)
        if sieve:
            run = Y if run is None else acc(run, Y, native=native, **fam)
            Y = run
        out[..., i] = FM.area(Y, family="each", native=native) if each else Y.area()
    return out


def pattern_spectrum(X, sizes, *, shape="round", kind="opening", sieve=True,
                     border="ignore", family=None, native="auto"):
    """Area removed between consecutive sizes: ``A(r_i) - A(r_{i+1})`` for openings,
    ``A(r_{i+1}) - A(r_i)`` for closings (``len(sizes) - 1`` values, all ``>= 0`` with
    ``sieve=True``), from :func:`granulometry`; one row per element with
    ``family="each"``."""
    a = granulometry(X, sizes, shape=shape, kind=kind, sieve=sieve, border=border,
                     family=family, native=native)
    d = -np.diff(a, axis=-1) if kind == "opening" else np.diff(a, axis=-1)
    return d


def size_map(X, sizes, *, shape="round", border="ignore", family=None, native="auto"):
    """Split the region by size: element ``i`` of the returned family holds the points
    that the sieve of :func:`granulometry` keeps at ``sizes[i]`` but not at
    ``sizes[i + 1]`` (the last element: kept at the largest size).  A point's size is
    the largest listed ``r`` such that it lies in an opening by ``B_r`` -- for round
    elements the radius of the largest ball (disc) inside the region that covers it,
    so ``2 r`` is the local thickness (Hildebrand and Ruegsegger) on the listed sizes.
    Points that no opening at ``sizes[0]`` keeps belong to no element, so start with
    size 0 to cover the whole region.  ``area(F, family="each")`` is the pattern
    spectrum with the last area appended, and the elements are disjoint with real
    endpoints kept.  ``shape``, ``border``: as in :func:`granulometry`."""
    X = _single(X, family, "size_map")
    v = _sizes(sizes, shape)
    parts = [None] * len(v)
    run = None
    for i in range(len(v) - 1, -1, -1):
        r = v[i]
        Y = X if r == 0 else opening(X, _element(shape, X.ndim, r), border=border,
                                     native=native)
        nxt = run
        run = Y if run is None else union(run, Y, native=native)
        parts[i] = run if nxt is None else difference(run, nxt, native=native)
    return FM.family_of(*[p.with_extent(X.extent) for p in parts])


# ---------------------------------------------------------- area and reconstruction ---
def area_open(X, min_area, connectivity=None, *, family=None, native="auto"):
    """The connected components (``connectivity`` as in
    :func:`realrun.family.connection`) whose area is at least ``min_area``."""
    X = _single(X, family, "area_open")
    if not len(X):
        return X
    F = FM.connection(X, connectivity, native=native)
    a = FM.area(F, family="each")
    keep = FM.select(F, a >= min_area)
    if not FM.count(keep):
        return difference(X, X)
    return FM.union_all(keep).with_extent(X.extent)


def area_close(X, min_area, connectivity=None, *, family=None, native="auto"):
    """The region with every hole of area below ``min_area`` filled (holes as in
    :func:`realrun.region.holes`, ``connectivity`` that of the region)."""
    from .region import fill_up_shape
    X = _single(X, family, "area_close")
    if not len(X) or min_area <= 0:
        return X
    return fill_up_shape(X, "area", 0.0, float(np.nextafter(min_area, -np.inf)),
                         connectivity, native=native)


def opening_by_reconstruction(X, se, connectivity=None, *, border="ignore", family=None,
                              native="auto"):
    """The components of ``X`` (``connectivity``) that the erosion by ``se`` does not
    remove whole: ``reconstruct(erode(X, se), X)``.  Unlike the opening, what is kept
    keeps its exact shape."""
    from .geodesic import reconstruct
    X = _single(X, family, "opening_by_reconstruction")
    m = erode(X, se, border=border, native=native)
    return reconstruct(m, X, connectivity, native=native)


def closing_by_reconstruction(X, se, connectivity=None, *, border="ignore", family=None,
                              native="auto"):
    """The dual inside the extent: the background components (``connectivity``) that the
    dilation by ``se`` does not fill whole are kept as background, the others are filled:
    ``complement(reconstruct(complement(dilate(X, se)), complement(X)))``.  Needs an
    extent.  ``border`` is not used by the dilation; it is accepted for symmetry."""
    from .geodesic import reconstruct
    X = _single(X, family, "closing_by_reconstruction")
    if X.extent is None:
        raise ValueError("closing_by_reconstruction needs an extent for the background")
    C = complement(X)
    marker = complement(dilate(X, se, native=native))
    return complement(reconstruct(marker, C, connectivity, native=native))
