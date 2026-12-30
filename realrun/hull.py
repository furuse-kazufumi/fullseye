# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Convex hull of 2-D (and 3-D) real-run regions and the shape features built on it.

The region is taken as a solid, as in :func:`realrun.region.moments`: each run is the box
``[row, row + 1) x [start, end)`` in run coordinates.  :func:`convex_hull` is the exact
hull of that set, a convex polygon whose vertices are run corners (integer rows, lattice
x).  Everything is computed in integer arithmetic on the quantum lattice.

:func:`convex_fill` turns the hull back into runs.  A row band crosses the hull in a
trapezoid, which runs cannot hold, so a rule picks one interval per row:

* ``rule="inner"`` (default): the longest interval whose box ``[row, row + 1) x
  [start, end)`` lies in the hull (the shorter of the chords on the row's two edges),
  rounded inward to the quantum.  It contains the region, its hull is the region's hull,
  so filling it again changes nothing.
* ``rule="pixel"``: the pixels whose centres lie in the hull of the region's pixel
  centres -- the usual convex region of a pixel set (``shape_trans(..., 'convex')``).
  Needs pixel-boundary endpoints.

Features (run coordinates, rows down, like the moments): :func:`hull_area`,
:func:`convexity` (region area over hull area), :func:`diameter` (the longest distance
between two points of the region, with its end points), :func:`smallest_rectangle2`
(the smallest rotated rectangle around it) and :func:`smallest_circle`.  Because they are
taken on the solid, a single pixel has diameter ``sqrt(2)`` and not 0.

In 3-D, :func:`convex_hull3` gives the exact hull of the solid (boxes ``[row0, row0 + 1) x
[row1, row1 + 1) x [start, end)``) as outward triangles, :func:`hull_volume` its volume
and :func:`convexity` the volume over it; :func:`diameter` takes 3-D regions too.
Exact on the quantum lattice; in NumPy.

Every function takes ``family="each"`` (one result per element) or ``family="union"``.
"""
from __future__ import annotations

import math

import numpy as np

from . import _keys as K
from . import family as FM
from .runset import RunSet, _units_per_pixel


def _dispatch(X, family, name):
    FM.check_mode(family)
    if FM.is_family(X):
        if family is None:
            FM.refuse(name)
        if family == "union":
            return FM.union_all(X), False
        return X, True
    if not isinstance(X, RunSet):
        raise TypeError("%s takes a RunSet or a RunFamily" % name)
    return X, False


def _check2d(X, name):
    if X.ndim != 2:
        raise ValueError("%s is defined for 2-D regions only for now (got %d-D)"
                         % (name, X.ndim))


def _row_extremes(X):
    """Rows with runs and their smallest start / largest end (units)."""
    r = X.rows()[:, 0]
    us, ue = X.ustarts, X.uends
    order = np.argsort(r, kind="stable")
    r, us, ue = r[order], us[order], ue[order]
    head = np.flatnonzero(np.r_[True, r[1:] != r[:-1]])
    return r[head], np.minimum.reduceat(us, head), np.maximum.reduceat(ue, head)


def _chain(hs, xs, lower):
    """Convex minorant (``lower``) or concave majorant of points sorted by height."""
    out = []
    for h, x in zip(hs.tolist(), xs.tolist()):
        while len(out) >= 2:
            (h0, x0), (h1, x1) = out[-2], out[-1]
            cr = (h1 - h0) * (x - x0) - (x1 - x0) * (h - h0)
            if (cr <= 0) if lower else (cr >= 0):
                out.pop()
            else:
                break
        out.append((h, x))
    return np.asarray(out, np.int64).reshape(-1, 2)


def _side_points(r, v, pick):
    """Points ``(2h, 2x)`` of one side for the solid: heights ``r`` and ``r + 1``."""
    h = np.concatenate([2 * r, 2 * r + 2])
    x = np.concatenate([2 * v, 2 * v])
    order = np.lexsort((x if pick is np.minimum else -x, h))
    h, x = h[order], x[order]
    head = np.flatnonzero(np.r_[True, h[1:] != h[:-1]])
    return h[head], x[head]


def _chains(X):
    r, a, b = _row_extremes(X)
    hl, xl = _side_points(r, a, np.minimum)
    hr, xr = _side_points(r, b, np.maximum)
    return _chain(hl, xl, True), _chain(hr, xr, False)


def _eval(chain, H):
    """``(num, den)`` with ``num / den`` the chain's x (doubled units) at doubled heights
    ``H``, ``den > 0``."""
    hs, xs = chain[:, 0], chain[:, 1]
    if len(hs) == 1:
        return np.full(len(H), xs[0], np.int64), np.ones(len(H), np.int64)
    j = np.clip(np.searchsorted(hs, H, "right") - 1, 0, len(hs) - 2)
    h0, h1, x0, x1 = hs[j], hs[j + 1], xs[j], xs[j + 1]
    den = h1 - h0
    return x0 * den + (x1 - x0) * (H - h0), den


def _polygon(X):
    L, Rc = _chains(X)
    pts = np.concatenate([L, Rc[::-1]]).astype(np.float64) / 2.0
    pts[:, 1] *= X.quantum
    keep = np.r_[True, np.any(pts[1:] != pts[:-1], axis=1)]
    pts = pts[keep]
    if len(pts) > 1 and np.array_equal(pts[0], pts[-1]):
        pts = pts[:-1]
    return pts


def convex_hull(X, *, family=None):
    """Vertices ``(k, 2)`` (row, x) of the exact convex hull of the region taken as a
    solid, going down the left side and up the right side.  Empty: ``(0, 2)``.
    ``family="each"``: a list, one array per element."""
    X, each = _dispatch(X, family, "convex_hull")
    _check2d(X, "convex_hull")
    if each:
        return [convex_hull(r) for r in X]
    if not len(X):
        return np.zeros((0, 2))
    return _polygon(X)


def _fill_rows(X, rule):
    q = X.quantum
    upp = _units_per_pixel(q)
    r, a, b = _row_extremes(X)
    K.check_rows(int(r[-1]) - int(r[0]) + 1, "the convex fill")
    rows = np.arange(int(r[0]), int(r[-1]) + 1, dtype=np.int64)
    if rule == "inner":
        L, Rc = _chains(X)
        s = e = None
        for H in (2 * rows, 2 * rows + 2):
            nl, dl = _eval(L, H)
            nr, dr = _eval(Rc, H)
            sh = -((-nl) // (2 * dl))
            eh = nr // (2 * dr)
            s = sh if s is None else np.maximum(s, sh)
            e = eh if e is None else np.minimum(e, eh)
        ok = e > s
        return rows[ok], s[ok].astype(np.float64) * q, e[ok].astype(np.float64) * q
    if not X.on_pixel_boundaries():
        raise ValueError("rule='pixel' needs pixel-boundary endpoints (snap the region first)")
    hc = 2 * r + 1
    L = _chain(hc, 2 * a + upp, True)
    Rc = _chain(hc, 2 * b - upp, False)
    H = 2 * rows + 1
    nl, dl = _eval(L, H)
    nr, dr = _eval(Rc, H)
    c0 = -((-(nl - upp * dl)) // (2 * upp * dl))
    c1 = (nr - upp * dr) // (2 * upp * dr)
    ok = c1 >= c0
    return rows[ok], c0[ok].astype(np.float64), (c1[ok] + 1).astype(np.float64)


def convex_fill(X, rule="inner", *, family=None):
    """The hull as runs (see the module notes for ``rule``)."""
    if rule not in ("inner", "pixel"):
        raise ValueError("rule must be 'inner' or 'pixel', got %r" % (rule,))
    X, each = _dispatch(X, family, "convex_fill")
    _check2d(X, "convex_fill")
    if each:
        return FM.RunFamily.from_runsets([convex_fill(r, rule) for r in X], ndim=2,
                                         extent=X.extent, frame=X.frame, quantum=X.quantum)
    if not len(X):
        return X
    rows, s, e = _fill_rows(X, rule)
    return RunSet.from_rows(rows, s, e, extent=X.extent, frame=X.frame, quantum=X.quantum)


def _area(P):
    if len(P) < 3:
        return 0.0
    r, x = P[:, 0], P[:, 1]
    return abs(float(np.dot(r, np.roll(x, -1)) - np.dot(np.roll(r, -1), x))) / 2.0


def _feature(X, family, name, fn, empty):
    X, each = _dispatch(X, family, name)
    _check2d(X, name)
    if each:
        return [fn(r) if len(r) else empty for r in X]
    return fn(X) if len(X) else empty


def hull_area(X, *, family=None):
    """Area of the convex hull (run coordinates); 0 for an empty region."""
    return _feature(X, family, "hull_area", lambda r: _area(_polygon(r)), 0.0)


def convexity(X, *, family=None):
    """Region area over hull area (volume over hull volume in 3-D; 1 for a convex
    region); NaN for an empty region."""
    if getattr(X, "ndim", 2) == 3:
        X, each = _dispatch(X, family, "convexity")
        if each:
            return [convexity(r) if len(r) else float("nan") for r in X]
        if not len(X):
            return float("nan")
        return int(np.sum(X.uends - X.ustarts)) * X.quantum / hull_volume(X)

    def fn(r):
        a = int(np.sum(r.uends - r.ustarts)) * r.quantum
        return a / _area(_polygon(r))
    return _feature(X, family, "convexity", fn, float("nan"))


def _pairs_max(P):
    best, bi, bj = -1.0, 0, 0
    for k in range(0, len(P), 1024):
        d = P[k:k + 1024, None, :] - P[None, :, :]
        d2 = np.einsum("ijk,ijk->ij", d, d)
        i, j = np.unravel_index(int(np.argmax(d2)), d2.shape)
        if d2[i, j] > best:
            best, bi, bj = float(d2[i, j]), k + i, j
    return math.sqrt(best), bi, bj


def diameter(X, *, family=None):
    """``{"length", "p0", "p1"}``: the longest distance between two points of the region
    (two hull vertices) and those points (row, x; in 3-D (row0, row1, x), from the
    vertices of :func:`convex_hull3`).  Empty: NaN."""
    if getattr(X, "ndim", 2) == 3:
        nan3 = {"length": float("nan"), "p0": np.full(3, np.nan),
                "p1": np.full(3, np.nan)}
        X, each = _dispatch(X, family, "diameter")
        if each:
            return [diameter(r) if len(r) else nan3 for r in X]
        if not len(X):
            return nan3
        V, _ = convex_hull3(X)
        d, i, j = _pairs_max(V)
        return {"length": d, "p0": V[i].copy(), "p1": V[j].copy()}
    nan = {"length": float("nan"), "p0": np.full(2, np.nan), "p1": np.full(2, np.nan)}

    def fn(r):
        P = _polygon(r)
        d, i, j = _pairs_max(P)
        return {"length": d, "p0": P[i].copy(), "p1": P[j].copy()}
    return _feature(X, family, "diameter", fn, nan)


def _angle(d):
    a = math.atan2(-d[0], d[1])
    if a <= -math.pi / 2:
        a += math.pi
    elif a > math.pi / 2:
        a -= math.pi
    return a


def smallest_rectangle2(X, *, family=None):
    """Smallest-area rotated rectangle around the region (one side lies on a hull edge):
    ``{"center", "angle", "half_lengths"}`` -- centre (row, x), the long side's angle in
    the moments' convention (``(-pi/2, pi/2]``, against the last axis, counter-clockwise
    with rows down) and the half lengths, long first. Empty: NaN.
    Discs can have several equally small boxes. A box with equal sides has two choices of long axis.
    円では最小面積の外接矩形が複数あり、正方形の外接矩形では長辺の向きを一つに決められない。
    """
    nan = {"center": np.full(2, np.nan), "angle": float("nan"),
           "half_lengths": np.full(2, np.nan)}

    def fn(r):
        P = _polygon(r)
        E = np.roll(P, -1, axis=0) - P
        n = np.hypot(E[:, 0], E[:, 1])
        U = E[n > 0] / n[n > 0, None]
        V = np.stack([-U[:, 1], U[:, 0]], 1)
        best = None
        for k in range(0, len(U), 512):
            pu = U[k:k + 512] @ P.T
            pv = V[k:k + 512] @ P.T
            wu = pu.max(1) - pu.min(1)
            wv = pv.max(1) - pv.min(1)
            area = wu * wv
            i = int(np.argmin(area))
            if best is None or area[i] < best[0]:
                best = (float(area[i]), k + i, pu[i].min(), pu[i].max(), pv[i].min(),
                        pv[i].max())
        _, i, u0, u1, v0, v1 = best
        u, v = U[i], V[i]
        c = u * (u0 + u1) / 2.0 + v * (v0 + v1) / 2.0
        hu, hv = (u1 - u0) / 2.0, (v1 - v0) / 2.0
        if hv > hu:
            u, hu, hv = v, hv, hu
        return {"center": c, "angle": _angle(u), "half_lengths": np.array([hu, hv])}
    return _feature(X, family, "smallest_rectangle2", fn, nan)


def _circle2(a, b):
    c = (a + b) / 2.0
    return c, float(np.hypot(*(a - c)))


def _circle3(a, b, c):
    ax, ay = a
    bx, by = b
    cx, cy = c
    d = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if d == 0:
        pts = [a, b, c]
        best = max(((p, q) for i, p in enumerate(pts) for q in pts[i + 1:]),
                   key=lambda t: float(np.hypot(*(t[0] - t[1]))))
        return _circle2(*best)
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay)
          + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx)
          + (cx * cx + cy * cy) * (bx - ax)) / d
    o = np.array([ux, uy])
    return o, float(np.hypot(*(a - o)))


def _inside(c, r, p):
    return float(np.hypot(*(p - c))) <= r * (1 + 1e-12) + 1e-12


def _welzl(P):
    P = P[np.random.default_rng(0).permutation(len(P))]
    c, r = P[0].copy(), 0.0
    for i in range(1, len(P)):
        if _inside(c, r, P[i]):
            continue
        c, r = P[i].copy(), 0.0
        for j in range(i):
            if _inside(c, r, P[j]):
                continue
            c, r = _circle2(P[i], P[j])
            for k in range(j):
                if not _inside(c, r, P[k]):
                    c, r = _circle3(P[i], P[j], P[k])
    return c, r


def smallest_circle(X, *, family=None):
    """``{"center", "radius"}`` of the smallest circle around the region (row, x).
    Empty: NaN."""
    nan = {"center": np.full(2, np.nan), "radius": float("nan")}

    def fn(r):
        c, rad = _welzl(_polygon(r))
        return {"center": c, "radius": rad}
    return _feature(X, family, "smallest_circle", fn, nan)


# ------------------------------------------------------------------------ 3-D hull ---
def _corner_points3(X):
    """Integer candidates ``(row0, row1, x units)`` for the 3-D hull of the solid: at each
    corner of the row grid the smallest start and the largest end of the rows around it,
    then only the points on the 2-D hull of their slice along each leading axis."""
    rows = X.rows().astype(np.int64)
    s, e = X.ustarts.astype(np.int64), X.uends.astype(np.int64)
    first = np.r_[True, np.any(rows[1:] != rows[:-1], axis=1)]
    rr = rows[first]
    smin = np.minimum.reduceat(s, np.flatnonzero(first))
    emax = np.maximum.reduceat(e, np.flatnonzero(first))
    pts = []
    for d0 in (0, 1):
        for d1 in (0, 1):
            c = rr + np.array([d0, d1])
            pts.append(np.column_stack([c, smin]))
            pts.append(np.column_stack([c, emax]))
    P = np.unique(np.concatenate(pts), axis=0)
    for ax in (0, 1):
        P = _slice_hull_points(P, ax)
    return P


def _slice_hull_points(P, ax):
    """Keep the points of ``P`` that are vertices of the 2-D hull of their slice
    ``P[:, ax] == const`` (an extreme point of ``P`` is one of those)."""
    other = 1 - ax
    order = np.lexsort((P[:, 2], P[:, other], P[:, ax]))
    P = P[order]
    cut = np.flatnonzero(np.r_[True, P[1:, ax] != P[:-1, ax], True])
    keep = []
    for a, b in zip(cut[:-1], cut[1:]):
        Q = [(int(u), int(x)) for u, x in zip(P[a:b, other], P[a:b, 2])]
        h = _hull2_int(Q)
        K3 = np.zeros((len(h), 3), np.int64)
        K3[:, ax] = P[a, ax]
        K3[:, other] = [u for u, _ in h]
        K3[:, 2] = [x for _, x in h]
        keep.append(K3)
    return np.concatenate(keep)


def _hull2_int(Q):
    """Vertices of the 2-D hull of sorted integer points (monotone chain, collinear points
    dropped)."""
    if len(Q) <= 2:
        return Q

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in Q:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(Q):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _hull3_int(P):
    """Incremental 3-D hull of integer points with exact orientation tests.  Returns
    ``(vertex indices into P, triangles (m, 3) of those indices, outward)``.  Points in
    the plane of a face are not added, so a flat face comes as coplanar triangles."""
    n = len(P)
    big = int(np.abs(P - P.min(axis=0)).max()) + 1
    exact = big ** 3 * 8 < 2 ** 62
    A = (P - P.min(axis=0)).astype(np.int64) if exact else \
        (P - P.min(axis=0)).astype(object)

    def plane(i, j, k):
        u, v = A[j] - A[i], A[k] - A[i]
        nrm = np.array([u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
                        u[0] * v[1] - u[1] * v[0]], dtype=A.dtype)
        return nrm, np.dot(nrm, A[i])

    i0 = int(np.lexsort(A.T[::-1].astype(np.float64))[0])
    d = A - A[i0]
    i1 = int(np.argmax(np.array([int(np.dot(t, t)) for t in d], dtype=object)))
    u = A[i1] - A[i0]
    cr = [np.array([u[1] * t[2] - u[2] * t[1], u[2] * t[0] - u[0] * t[2],
                    u[0] * t[1] - u[1] * t[0]], dtype=object) for t in d]
    i2 = int(np.argmax(np.array([int(np.dot(c, c)) for c in cr], dtype=object)))
    nrm, off = plane(i0, i1, i2)
    vol = np.array([int(np.dot(nrm, A[t]) - off) for t in range(n)], dtype=object)
    i3 = int(np.argmax(np.abs(vol)))
    if vol[i3] == 0:
        raise ValueError("the points are coplanar")
    if vol[i3] > 0:
        i1, i2 = i2, i1
    faces = [(i0, i1, i2), (i0, i3, i1), (i1, i3, i2), (i2, i3, i0)]
    N, D = [], []
    for f in faces:
        a, b = plane(*f)
        N.append(a)
        D.append(b)
    N = np.array(N, dtype=A.dtype)
    D = np.array(D, dtype=A.dtype)
    F = np.array(faces, np.int64)
    rest = np.setdiff1d(np.arange(n), [i0, i1, i2, i3])
    rest = rest[np.random.default_rng(0).permutation(len(rest))]
    for p in rest:
        vis = (N @ A[p] - D) > 0
        if not vis.any():
            continue
        V = F[vis]
        edges = set()
        for a, b, c in V.tolist():
            edges.update(((a, b), (b, c), (c, a)))
        horizon = [(a, b) for a, b in edges if (b, a) not in edges]
        newF = np.array([(a, b, int(p)) for a, b in horizon], np.int64)
        nN, nD = [], []
        for f in newF:
            a, b = plane(*f)
            nN.append(a)
            nD.append(b)
        F = np.concatenate([F[~vis], newF])
        N = np.concatenate([N[~vis], np.array(nN, dtype=A.dtype)])
        D = np.concatenate([D[~vis], np.array(nD, dtype=A.dtype)])
    used = np.unique(F)
    return used, F


def convex_hull3(X, *, family=None):
    """Exact convex hull of a 3-D region taken as a solid (the boxes ``[row0, row0 + 1) x
    [row1, row1 + 1) x [start, end)``): ``(vertices (k, 3) as (row0, row1, x), triangles
    (m, 3) indices into vertices, wound outward)``.  A flat face comes as several coplanar
    triangles.  Exact (integer arithmetic on the quantum lattice).  Empty: ``(0, 3)`` and
    ``(0, 3)``.  ``family="each"``: a list of pairs."""
    X, each = _dispatch(X, family, "convex_hull3")
    if X.ndim != 3:
        raise ValueError("convex_hull3 takes a 3-D region (got %d-D)" % X.ndim)
    if each:
        return [convex_hull3(r) for r in X]
    if not len(X):
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    P = _corner_points3(X)
    used, F = _hull3_int(P)
    remap = np.full(len(P), -1, np.int64)
    remap[used] = np.arange(len(used))
    V = P[used].astype(np.float64)
    V[:, 2] *= X.quantum
    return V, remap[F]


def _volume3(V, F):
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    return float(np.sum(np.einsum("ij,ij->i", a, np.cross(b, c)))) / 6.0


def hull_volume(X, *, family=None):
    """Volume of the 3-D convex hull (run coordinates); 0 for an empty region."""
    X, each = _dispatch(X, family, "hull_volume")
    if X.ndim != 3:
        raise ValueError("hull_volume takes a 3-D region (got %d-D)" % X.ndim)
    if each:
        return [hull_volume(r) for r in X]
    if not len(X):
        return 0.0
    return _volume3(*convex_hull3(X))
