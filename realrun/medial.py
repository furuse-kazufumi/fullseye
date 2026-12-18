# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Medial axis and the split of touching blobs, on real runs.

Both start from the euclidean distance transform (:mod:`.distance`) of the pixel
centres of a box (``rule="center"``).  ``D2(p)`` is the squared distance from pixel
``p`` of the region to the nearest pixel outside it, so the open ball
``{q : |q - p|**2 < D2(p)}`` lies inside the region.

:func:`medial_axis` keeps the centres of balls that are needed to cover the region:
every pixel ``q`` of the region is given the pixel ``p`` that minimises
``|q - p|**2 - D2(p)`` (one lower-envelope scan per axis, the same scan as the distance
transform), and the axis is the set of pixels given to some ``q``.
:func:`medial_axis_reconstruct` computes the union of their balls the same way.
At pitches such as 0.1, floating-point errors can affect the transform and
the reconstruction (see Known issues in the changelog).
0.1 などの pitch では、丸め誤差が変換と復元に影響することがあります。
Ties are broken by the order of
the scan, so the result is reproducible but not the unique minimal axis.

:func:`split_touching` cuts blobs that touch through a narrow neck (the binary
watershed): the markers are the regional maxima of the distance after removing peaks
lower than ``h`` (the h-maxima), and the region is flooded from them in order of
decreasing distance.  A pixel reached from two markers at once is left out, so the
pieces are separated by a one-pixel line, as in ``expand_regions``.
"""
from __future__ import annotations

import heapq
import itertools

import numpy as np

from . import family as FM
from .distance import _lead_pass, _one, distance_transform
from .runset import RunSet, _norm_extent, intersection, translate

__all__ = ["medial_axis", "medial_axis_reconstruct", "split_touching"]


def _box(X, box):
    if box is not None:
        return _norm_extent(box, X.ndim, X.quantum)
    if X.extent is not None:
        return X.extent
    if not len(X):
        raise ValueError("an empty region without an extent needs a box")
    r = X.rows()
    lo, hi = r.min(axis=0), r.max(axis=0)
    return tuple((int(a) - 1, int(b) + 2) for a, b in zip(lo, hi)) + (
        (float(np.floor(X.starts.min())) - 1.0, float(np.ceil(X.ends.max())) + 1.0),)


def _pixels(mask, box, like):
    """Pixels of ``mask`` (on ``box``) as a run set with ``like``'s extent."""
    lo = [int(b[0]) for b in box]
    P = RunSet.from_dense(mask, frame=like.frame, quantum=like.quantum, extent=False)
    return translate(P, lo).with_extent(like.extent)


def _envelope(src, val, pitch):
    """``min_p |q - p|**2 - val(p)`` over the pixels ``p`` with ``src``, and the minimiser."""
    big = 4.0 * sum((n * float(w)) ** 2 for n, w in zip(src.shape, pitch)) + 1.0
    big += float(val[src].max()) if src.any() else 0.0
    g = np.where(src, -val, big)
    idx = [np.indices(src.shape)[a] for a in range(src.ndim)]
    for a in range(src.ndim - 1, -1, -1):
        g, idx = _lead_pass(g, a, "euclidean", float(pitch[a]), idx)
    return g, idx


def _check_border(border):
    if border not in ("ignore", "background"):
        raise ValueError("border must be 'ignore' or 'background', got %r" % (border,))


def _medial_one(X, border, box, return_distance, squared):
    box = _box(X, box)
    # squared distances straight from the scans, not a square root squared again
    D2 = _one(X, "euclidean", "inside", border, box, False, False, root=False)
    inside = D2 > 0
    if np.isinf(D2).any():
        raise ValueError("no pixel of the box lies outside the region; use "
                         "border='background' or a larger box")
    keep = np.zeros(D2.shape, bool)
    if inside.any():
        _, idx = _envelope(inside, D2, X.frame.pitch)
        keep[tuple(a[inside] for a in idx)] = True
    M = _pixels(keep, box, X)
    if not return_distance:
        return M
    return M, (D2 if squared else np.sqrt(D2))


def medial_axis(X, *, border="ignore", box=None, return_distance=False, squared=False,
                family=None):
    """Centres of the inscribed balls that cover ``X`` (see the module notes), as pixels.

    ``box`` (default: the extent, or the bounding box plus one pixel) is where the
    distance is sampled; ``border`` is as in :func:`distance_transform`.
    ``return_distance=True`` also returns the distance array on the box (squared with
    ``squared=True``), the input of :func:`medial_axis_reconstruct`.
    ``family="each"``: one axis per element (``return_distance`` is not allowed)."""
    _check_border(border)
    FM.check_mode(family)
    if FM.is_family(X):
        if family is None:
            FM.refuse("medial_axis")
        if family == "union":
            X = FM.union_all(X)
        else:
            if return_distance:
                raise ValueError("return_distance needs a single region")
            out = [_medial_one(e, border, box, False, False) for e in X]
            return FM.family_of(*out) if out else X
    if not isinstance(X, RunSet):
        raise TypeError("medial_axis takes a RunSet or a RunFamily")
    return _medial_one(X, border, box, return_distance, squared)


def medial_axis_reconstruct(M, distance, *, box=None, squared=False):
    """The union of the balls centred on the pixels of ``M`` with the radii read from
    ``distance`` (the array :func:`medial_axis` returns, on the same ``box``).  With
    ``squared=True`` the radii are squared distances. The round trip can differ
    from the original region at some pitches (see Known issues in the changelog).
    pitch によっては元の領域と一致しないことがあります（既知の問題を参照）。"""
    if not isinstance(M, RunSet):
        raise TypeError("medial_axis_reconstruct takes a RunSet")
    box = _box(M, box)
    d = np.asarray(distance, float)
    shape = tuple(int(b - a) for a, b in box)
    if d.shape != shape:
        raise ValueError("distance has shape %s, the box %s" % (d.shape, shape))
    # A square root squared can land one unit in the last place above an integer; pull
    # it back so that a lattice point at exactly the radius stays outside.
    r2 = d if squared else d * d * (1.0 - 1e-12)
    src = M.to_dense(box, rule="center") & (r2 > 0)
    h, _ = _envelope(src, np.where(src, r2, 0.0), M.frame.pitch)
    return _pixels(h < 0, box, M)


def _offsets(ndim, connectivity):
    full = 3 ** ndim - 1
    if connectivity is None:
        connectivity = full
    if connectivity == 2 * ndim:
        return [o for o in itertools.product((-1, 0, 1), repeat=ndim)
                if sum(map(abs, o)) == 1]
    if connectivity == full:
        return [o for o in itertools.product((-1, 0, 1), repeat=ndim) if any(o)]
    raise ValueError("connectivity must be %d or %d in %d-D, got %r"
                     % (2 * ndim, full, ndim, connectivity))


def _neighbour_max(a, offs):
    p = np.pad(a, 1, constant_values=-np.inf)
    out = a.copy()
    for o in offs:
        out = np.maximum(out, p[tuple(slice(1 + k, p.shape[i] - 1 + k)
                                      for i, k in enumerate(o))])
    return out


def _hmax_markers(D, inside, h, offs):
    """Regional maxima of the reconstruction by dilation of ``D - h`` under ``D``."""
    R = np.where(inside, D - h, -np.inf)
    cap = np.where(inside, D, -np.inf)
    while True:
        nxt = np.minimum(_neighbour_max(R, offs), cap)
        if np.array_equal(nxt, R):
            break
        R = nxt
    mk = inside & (_neighbour_max(R, offs) == R)
    while True:  # drop plateau pixels that touch an equal pixel outside the marker
        p = np.pad(R, 1, constant_values=-np.inf)
        pm = np.pad(mk, 1)
        leak = np.zeros_like(mk)
        for o in offs:
            sl = tuple(slice(1 + k, p.shape[i] - 1 + k) for i, k in enumerate(o))
            leak |= (p[sl] == R) & ~pm[sl]
        nxt = mk & ~leak
        if np.array_equal(nxt, mk):
            return mk
        mk = nxt


def _label(mk, offs):
    """Connected components of ``mk`` numbered 1.. in scan order."""
    lab = np.zeros(mk.shape, np.int64)
    flat = lab.reshape(-1)
    shape = mk.shape
    n = 0
    for start in np.flatnonzero(mk):
        if flat[start]:
            continue
        n += 1
        flat[start] = n
        stack = [start]
        while stack:
            c = np.unravel_index(stack.pop(), shape)
            for o in offs:
                q = tuple(a + b for a, b in zip(c, o))
                if all(0 <= v < s for v, s in zip(q, shape)) and mk[q] and not lab[q]:
                    lab[q] = n
                    stack.append(int(np.ravel_multi_index(q, shape)))
    return lab, n


def _flood(D, inside, lab, offs):
    """Flood ``inside`` from the labels in order of decreasing ``D`` (ties: first queued
    first); pixels reached by two labels become -1 and stop the flood.  Works on flat
    indices of the arrays padded by one pixel, so no bounds are checked."""
    shape = D.shape
    pad = tuple(n + 2 for n in shape)
    ins = np.pad(inside, 1).reshape(-1)
    lb = np.pad(lab, 1).reshape(-1)
    dd = np.pad(D, 1).reshape(-1)
    st = np.cumprod((1,) + pad[:0:-1])[::-1]
    dl = [int(np.dot(o, st)) for o in offs]
    queued = lb != 0
    heap = []
    tick = itertools.count()
    push, pop = heapq.heappush, heapq.heappop

    def grow(c):
        for d in dl:
            q = c + d
            if ins[q] and not queued[q]:
                queued[q] = True
                push(heap, (-dd[q], next(tick), q))

    for c in np.flatnonzero(lb > 0).tolist():
        grow(c)
    while heap:
        c = pop(heap)[2]
        first = 0
        for d in dl:
            v = lb[c + d]
            if v > 0:
                if not first:
                    first = v
                elif v != first:
                    first = -1
                    break
        lb[c] = first if first else -1
        if first > 0:
            grow(c)
    core = tuple(slice(1, n + 1) for n in shape)
    return lb.reshape(pad)[core]


def split_touching(X, h=1.0, connectivity=None, *, border="ignore", box=None):
    """Cut the blobs of ``X`` that touch through narrow necks; returns a family with one
    element per marker, in scan order of the markers.

    ``h`` (physical units, like the distance): a distance peak counts as its own blob
    only when it stands at least ``h`` above the saddle to a higher one; ``h=0`` keeps
    every regional maximum.  ``connectivity`` (default: all neighbours, 8 in 2-D) is used
    for the markers and the flood.  Each element is ``X`` on its pixels, so real
    endpoints on the outline are kept; the cut lines, and the slivers of ``X`` in
    pixels whose centre lies outside ``X``, belong to no element."""
    _check_border(border)
    if FM.is_family(X):
        FM.refuse("split_touching")
    if not isinstance(X, RunSet):
        raise TypeError("split_touching takes a RunSet")
    if not h >= 0:
        raise ValueError("h must be >= 0, got %r" % (h,))
    offs = _offsets(X.ndim, connectivity)
    if not len(X):
        return FM.family_of(ndim=X.ndim)
    box = _box(X, box)
    D = distance_transform(X, side="inside", border=border, box=box)
    inside = D > 0
    if np.isinf(D).any():
        raise ValueError("no pixel of the box lies outside the region; use "
                         "border='background' or a larger box")
    # The blobs do not touch one another, so each is done alone in its own box.
    parts = []
    for C in FM.connection(RunSet.from_dense(inside, extent=False), len(offs)):
        (lo, hi) = zip(*C.bbox())
        sl = tuple(slice(int(a), int(np.ceil(b))) for a, b in zip(lo, hi))
        parts.append((sl, C.to_dense(tuple((t.start, t.stop) for t in sl))))
    mk = np.zeros(D.shape, bool)
    for sl, m in parts:
        mk[sl] |= _hmax_markers(D[sl], m, float(h), offs)
    lab, n = _label(mk, offs)
    for sl, m in parts:
        lab[sl] = np.where(m, _flood(D[sl], m, np.where(m, lab[sl], 0), offs), lab[sl])
    lo = [int(b[0]) for b in box]
    F = FM.from_labels(np.maximum(lab, 0), count=n, frame=X.frame, quantum=X.quantum,
                       extent=False)
    return FM.family_of(*[intersection(X, translate(P, lo).with_extent(X.extent))
                          for P in F], ndim=X.ndim)
