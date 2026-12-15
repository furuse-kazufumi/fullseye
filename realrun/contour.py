# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Exact outlines of 2-D real-run regions.

A 2-D region is the union of its run boxes (row band ``[r, r + 1)`` times ``[start,
end)``), so its outline is a set of closed rectilinear polygons whose vertices lie on
integer rows and on the quantum lattice in x.  :func:`contours` traces them without
rasterising: the vertical edges are the two ends of every run, the horizontal edges at
row ``r`` are where rows ``r - 1`` and ``r`` differ (``X - translate(X, (1, 0))`` and the
reverse), and every edge is followed to the next one by the edge that starts where it
ends.

Coordinates are run coordinates ``(row, column)``, as for :func:`realrun.family.bbox`.
Orientation: the region is on the left of each edge when the row axis is drawn upward
(on an image, with rows going down, outer contours run clockwise and hole contours
counter-clockwise).  So :func:`polygon_area` is positive for an outer contour and
negative for a hole, and the areas of all contours add up to the region's area.

At a point where two parts of the region meet only diagonally, ``connectivity`` decides:
with 8 (the default, as for :func:`realrun.family.connection`) the outline passes from
one part to the other, so every 8-connected component has one outer contour; with 4 the
parts get separate contours.
"""
from __future__ import annotations

import numpy as np

from . import family as FM
from .runset import RunSet, difference, translate

__all__ = ["contours", "polygon_area", "contour_length", "pixel_contour"]

# edge directions, counter-clockwise: +x, +row, -x, -row
_DX = np.array([1, 0, -1, 0], np.int64)
_DY = np.array([0, 1, 0, -1], np.int64)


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


def _conn(connectivity):
    if connectivity is None:
        return 8
    if connectivity not in (4, 8):
        raise ValueError("connectivity must be 4 or 8, got %r" % (connectivity,))
    return int(connectivity)


def _edges(U):
    """Directed edges ``(sx, sy, d)`` (start point in lattice units / rows, direction)
    with the region on the left (row axis up).  Every edge has unit length in rows or
    ``end - start`` units in x; the end point follows from the direction and length."""
    r = U.rows()[:, 0].astype(np.int64)
    s, e = U.ustarts, U.uends
    # left end of a run: down from (s, r + 1) to (s, r); right end: up from (e, r)
    sx = [s, e]
    sy = [r + 1, r]
    d = [np.full(len(s), 3, np.int64), np.full(len(e), 1, np.int64)]
    ln = [np.ones(len(s), np.int64), np.ones(len(e), np.int64)]
    down = translate(U, (1, 0))
    bottom = difference(U, down)          # row r covered, row r - 1 not: +x at y = r
    top = difference(down, U)             # row r - 1 covered, row r not: -x at y = r
    for part, dd in ((bottom, 0), (top, 2)):
        if len(part):
            pr = part.rows()[:, 0].astype(np.int64)
            a, b = part.ustarts, part.uends
            sx.append(a if dd == 0 else b)
            sy.append(pr)
            d.append(np.full(len(a), dd, np.int64))
            ln.append(b - a)
    return (np.concatenate(sx), np.concatenate(sy), np.concatenate(d),
            np.concatenate(ln))


def _point_ids(px, py):
    """Dense ids of the points ``(px, py)`` (one id per distinct point)."""
    o = np.lexsort((px, py))
    xs, ys = px[o], py[o]
    new = np.ones(len(o), bool)
    new[1:] = (xs[1:] != xs[:-1]) | (ys[1:] != ys[:-1])
    ids = np.empty(len(o), np.int64)
    ids[o] = np.cumsum(new) - 1
    return ids


def _trace(U, conn):
    sx, sy, d, ln = _edges(U)
    n = len(sx)
    ex = sx + _DX[d] * ln
    ey = sy + _DY[d]
    ids = _point_ids(np.concatenate([sx, ex]), np.concatenate([sy, ey]))
    sid, eid = ids[:n], ids[n:]
    order = np.lexsort((d, sid))          # outgoing edges grouped by start point
    cnt = np.bincount(sid, minlength=int(ids.max()) + 1)
    first = np.concatenate([[0], np.cumsum(cnt)[:-1]])
    if not np.array_equal(cnt, np.bincount(eid, minlength=len(cnt))):
        raise AssertionError("outline edges do not close (in/out degree differ)")
    c = cnt[eid]
    j0 = order[first[eid]]
    nxt = j0.copy()
    two = np.flatnonzero(c == 2)
    if len(two):
        if np.any(c > 2):
            raise AssertionError("outline vertex with more than two outgoing edges")
        j1 = order[first[eid[two]] + 1]
        want = 3 if conn == 8 else 1     # right turn joins the parts, left keeps them apart
        t0 = (d[j0[two]] - d[two]) % 4
        nxt[two] = np.where(t0 == want, j0[two], j1)
    # walk the cycles, each from its lowest (row, x) edge start
    start_order = np.lexsort((d, sx, sy)).tolist()
    nxt_l = nxt.tolist()
    seen = bytearray(n)
    seq = []
    heads = []
    for i in start_order:
        if seen[i]:
            continue
        heads.append(len(seq))
        j = i
        while not seen[j]:
            seen[j] = 1
            seq.append(j)
            j = nxt_l[j]
        if j != i:
            raise AssertionError("outline walk did not return to its start")
    seq = np.asarray(seq, np.int64)
    heads = np.asarray(heads, np.int64)
    tails = np.append(heads[1:], len(seq)) - 1
    prev = np.empty(len(seq), np.int64)
    prev[1:] = seq[:-1]
    prev[heads] = seq[tails]
    keep = d[seq] != d[prev]              # drop the middle of straight runs of edges
    v = seq[keep]
    pts = np.empty((len(v), 2), np.float64)
    pts[:, 0] = sy[v]
    pts[:, 1] = sx[v].astype(np.float64) * U.quantum
    cut = np.cumsum(keep)[tails][:-1]
    return np.split(pts, cut)


def _one(X, holes, conn):
    if X.ndim != 2:
        raise ValueError("contours are defined for 2-D regions, got ndim=%d" % X.ndim)
    U = X.with_extent(None)
    if not len(U):
        return []
    polys = _trace(U, conn)
    if not holes:
        polys = [p for p in polys if polygon_area(p) > 0]
    return polys


def contours(X, *, holes=True, connectivity=None, family=None):
    """Closed outlines of a 2-D region as a list of ``(n, 2)`` float arrays of vertices
    ``(row, column)`` in run coordinates (the last vertex joins back to the first; only
    corners are listed).

    ``holes=False`` keeps the outer contours only.  Order: by each contour's lowest vertex
    (row, then column); every contour starts there.  ``connectivity`` (4 or 8, default 8)
    decides how parts that touch only at a corner are traced (see the module).  The
    result is exact: vertices are integer rows and lattice columns, and
    :func:`polygon_area` of the contours adds up to the region's area.  The extent plays
    no part (the outline of a run on the extent's edge runs along that edge).
    ``family="each"``: one list per element."""
    X, each = _dispatch(X, family, "contours")
    conn = _conn(connectivity)
    if each:
        return [_one(e, holes, conn) for e in X]
    return _one(X, holes, conn)


def polygon_area(P):
    """Signed area of a closed polygon given as ``(n, 2)`` vertices ``(row, column)``:
    positive when the region is on the left with the row axis up (an outer contour of
    :func:`contours`), negative for a hole contour."""
    P = np.asarray(P, np.float64)
    if len(P) < 3:
        return 0.0
    y, x = P[:, 0], P[:, 1]
    return float(0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def contour_length(P, pitch=None):
    """Length of a closed polygon ``(row, column)``; ``pitch`` (row, column) scales the
    axes to physical units.  For the outlines of :func:`contours` the total over all
    contours equals :func:`realrun.region.boundary_measure` when the same pitch is used."""
    P = np.asarray(P, np.float64)
    if len(P) < 2:
        return 0.0
    dv = np.roll(P, -1, axis=0) - P
    if pitch is not None:
        dv = dv * np.asarray(pitch, np.float64)
    return float(np.sum(np.hypot(dv[:, 0], dv[:, 1])))


# ------------------------------------------------------------ pixel centres ---
# Moore neighbours clockwise on an image (rows down), starting east.
_MR = (0, 1, 1, 1, 0, -1, -1, -1)
_MC = (1, 1, 0, -1, -1, -1, 0, 1)


def _pixel_one(X):
    from .region import fill_up
    if X.ndim != 2:
        raise ValueError("pixel_contour is defined for 2-D regions, got ndim=%d" % X.ndim)
    U = X.with_extent(None)
    if not len(U):
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    if not U.on_pixel_boundaries():
        raise ValueError("pixel_contour needs a region on pixel boundaries "
                         "(snap the region first)")
    if FM.count(FM.connection(U, 8)) != 1:
        raise ValueError("pixel_contour takes one 8-connected region")
    U = fill_up(U, 8)                     # holes are ignored
    rows = U.rows()[:, 0].astype(np.int64)
    s = np.rint(U.starts).astype(np.int64)
    e = np.rint(U.ends).astype(np.int64)
    br = np.flatnonzero(np.r_[True, rows[1:] != rows[:-1]])
    bounds = {int(rows[i]): (s[i:j], e[i:j]) for i, j in zip(br, np.r_[br[1:], len(rows)])}

    def inside(r, c):
        b = bounds.get(r)
        if b is None:
            return False
        k = int(np.searchsorted(b[0], c, side="right")) - 1
        return k >= 0 and c < b[1][k]

    r0 = int(rows[0])
    c0 = int(e[br[1] - 1 if len(br) > 1 else len(rows) - 1]) - 1   # rightmost of top row
    out_r, out_c = [r0], [c0]
    first = None
    r, c, d = r0, c0, 0                   # search starts east (background at the top-right)
    while True:
        for k in range(8):
            dd = (d + k) % 8
            nr, nc = r + _MR[dd], c + _MC[dd]
            if inside(nr, nc):
                break
        else:
            break                         # a single pixel
        if first is None:
            first = dd
        elif r == r0 and c == c0 and dd == first:
            break                         # back at the start, leaving the same way
        r, c = nr, nc
        out_r.append(r)
        out_c.append(c)
        d = (dd + 6) % 8 if dd % 2 == 0 else (dd + 5) % 8
    if out_r[-1] != r0 or out_c[-1] != c0 or len(out_r) == 1:
        out_r.append(r0)
        out_c.append(c0)
    return np.array(out_r, np.int64), np.array(out_c, np.int64)


def pixel_contour(X, *, family=None):
    """The outer contour of one 8-connected region through the centres of its border
    pixels, as HALCON's ``get_region_contour`` gives it: ``(rows, columns)`` int64 pixel
    indices (the pixel ``[c, c + 1)`` is column ``c``), clockwise on an image (rows going
    down), starting at the rightmost pixel of the top row, and closed (the first pixel
    is repeated at the end).  Neighbouring points are 8-neighbours.  Holes are ignored.
    The region must lie on pixel boundaries and be one 8-connected component
    (``ValueError`` otherwise).  Empty arrays for an empty region; ``family="each"``: a
    list of pairs."""
    X, each = _dispatch(X, family, "pixel_contour")
    if each:
        return [_pixel_one(e) for e in X]
    return _pixel_one(X)
