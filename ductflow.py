# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Slow (laminar, fully developed) flow of a liquid or a gas along a straight duct or groove of any cross-section.

``duct_flow`` solves ``mu (u_rr + u_cc) = -G`` on the cross-section with the fluid at rest on the walls: how much flows through for
a pressure drop, or which pressure drop a flow needs, and what wear, a deposit or a dent in the wall changes.

The cross-section is a picture (``section``, True = fluid) or its outline (``outline``, closed curves of (row, col) points). With a
picture the walls run along the outer edges of the pixels, a staircase, and the result says how much the flow changes when the walls
move by half a pixel. With an outline the wall lies where the curve is, between the pixel centres (Shortley and Weller 1938), and an opening
too narrow for the pixels is solved on a finer grid. A grey picture gives a better answer through its outline (``threshold_sub_pix``, at the
grey value half-way between fluid and wall) than through a mask.

What is assumed: a straight duct that keeps its cross-section, a fluid whose viscosity does not depend on the flow (water, oil, air; not
paint, grease or blood in thin tubes), a flow that has settled behind the inlet, and no turbulence. The last one is checked: with
``density_kg_m3`` by the Reynolds number, without it by the density above which the flow would no longer be laminar.
"""
from __future__ import annotations

import math
import warnings

import numpy as np

from lazy_optional import lazy_attribute
from lazy_scipy import ndimage, sparse

splu = lazy_attribute("scipy.sparse.linalg", "splu")
connected_components = lazy_attribute("scipy.sparse.csgraph", "connected_components")

__all__ = ["duct_flow"]

_RE_MAX = 2000.0
_MAX_FLUID = 2_000_000
_CELLS_ACROSS = 16               # an opening of an outline is solved with at least this many cells for 2 area / length of its wall
_MAX_FINE = 300_000              # cells of one opening solved on a finer grid than the picture
_MAX_FINER = 500                 # openings solved on so fine a grid; further, smaller ones with 6 cells
_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))          # north, south, west, east as (row, col) steps


def _shift(a, dr, dc):
    """b[r, c] = a[r + dr, c + dc], 0 outside."""
    H, W = a.shape
    b = np.zeros_like(a)
    rs = slice(max(dr, 0), H + min(dr, 0))
    rd = slice(max(-dr, 0), H + min(-dr, 0))
    cs = slice(max(dc, 0), W + min(dc, 0))
    cd = slice(max(-dc, 0), W + min(-dc, 0))
    b[rd, cd] = a[rs, cs]
    return b


def _crossings(loops, lines, axis):
    """Where the outlines cross the grid lines (rows when axis=0, columns when axis=1) at the sorted places ``lines``: the start of
    each line in the lists that follow, the positions along the line in order, and how squarely the line meets the wall there
    (1 = at a right angle)."""
    A = np.concatenate(loops)
    B = np.concatenate([np.roll(P, -1, axis=0) for P in loops])
    a, a2, b, b2 = A[:, axis], B[:, axis], A[:, 1 - axis], B[:, 1 - axis]
    first = np.searchsorted(lines, np.minimum(a, a2), "left")       # half-open: a vertex on a line counts once
    count = np.searchsorted(lines, np.maximum(a, a2), "left") - first
    k = np.repeat(np.arange(len(A)), count)
    i = first[k] + np.arange(len(k)) - np.repeat(np.cumsum(count) - count, count)
    pos = b[k] + (lines[i] - a[k]) / (a2[k] - a[k]) * (b2[k] - b[k])
    square = np.abs(a2[k] - a[k]) / np.hypot(a2[k] - a[k], b2[k] - b[k])
    o = np.lexsort((pos, i))
    return np.searchsorted(i[o], np.arange(len(lines) + 1)), pos[o], square[o]


def _curves(outline, shape):
    """The outlines as a list of checked (k, 2) polygons, without the repeated last point."""
    contours = isinstance(outline, dict) and "cs" in outline         # what threshold_sub_pix, edges_sub_pix, ... return
    border = [0.0, 0.0, np.nan, np.nan]                              # first row and col, last row and col of the photo, where known
    if contours:
        if outline.get("shape") is not None:
            border[2:] = [float(n) - 1 for n in tuple(outline["shape"])[:2]]
        outline = outline["cs"]
    elif shape is not None:
        border[2:] = [n - 1.0 for n in shape]
    try:
        one = np.ndim(outline[0][0]) == 0
    except (TypeError, IndexError, KeyError):
        raise ValueError("duct_flow: outline must be a closed curve of (row, col) points, a list of them, or the contours of "
                         "threshold_sub_pix") from None
    L = []
    for P in ([outline] if one else list(outline)):
        P = np.asarray(P, dtype=np.float64)
        if P.ndim != 2 or P.shape[1] != 2 or len(P) < 3 or not np.all(np.isfinite(P)):
            raise ValueError("duct_flow: each outline must be a finite (k, 2) polygon of (row, col) points, k >= 3")
        closed = np.allclose(P[0], P[-1], rtol=0, atol=1e-6)         # the first point again at the end: closed, whatever the last side
        P = P[np.r_[True, np.any(np.diff(P, axis=0) != 0, axis=1)]]
        if closed:
            P = P[:-1]
        if len(P) < 3:
            raise ValueError("duct_flow: each outline must be a finite (k, 2) polygon of (row, col) points, k >= 3")
        step = np.linalg.norm(np.diff(P, axis=0), axis=1)
        gap = float(np.linalg.norm(P[0] - P[-1]))
        # a drawn polygon may leave out its last side, which is then no longer than the others; a contour steps from pixel to pixel, and one
        # that begins and ends on the border of its photo is cut off there
        cut_off = all(np.any(np.abs(np.r_[e, e] - border) < 1e-6) for e in (P[0], P[-1])) and (contours or len(P) > 20 and gap > step.max())
        if not closed and (cut_off or gap > 1.5 * step.max() and (contours and gap > 2 or len(P) > 20 and gap > 3 * np.median(step)
                                                                  and gap > 0.02 * step.sum())):
            raise ValueError("duct_flow: an outline is open: its ends, at (%.4g, %.4g) and (%.4g, %.4g), are %.3g pixels apart. The opening may be cut "
                             "off by the edge of the picture: take a picture with the whole wall, or draw the missing wall. Where a straight wall is meant, "
                             "repeat the first point at the end" % (*P[0], *P[-1], gap))
        L.append(P)
    crossing, touching = _meet(L)
    if crossing:
        raise ValueError("duct_flow: the outline crosses itself or another one, so inside and outside are not clear (walls that touch? keep the "
                         "outer line only)")
    lo, hi = np.min([P.min(0) for P in L], axis=0), np.max([P.max(0) for P in L], axis=0)
    if contours and np.any(hi > np.array(border[2:]) + 1):
        raise ValueError("duct_flow: the contours reach row, col %.1f, %.1f, outside their own %d x %d picture" % (*hi, border[2] + 1, border[3] + 1))
    if shape is None:
        if np.any(lo < 0):
            raise ValueError("duct_flow: outline points must have row and col of 0 or more")
        if np.max(hi) > 20000:
            raise ValueError("duct_flow: the outline reaches row, col %.0f, %.0f; its points are in pixels, pixel_size_m apart" % tuple(hi))
        shape = (int(math.floor(hi[0])) + 2, int(math.floor(hi[1])) + 2)
    elif np.any(lo < -1) or hi[0] > shape[0] or hi[1] > shape[1]:
        raise ValueError("duct_flow: the outline (rows %.1f to %.1f, cols %.1f to %.1f) reaches past the %d x %d picture given as section; leave "
                         "section out or make it larger" % (lo[0], hi[0], lo[1], hi[1], shape[0], shape[1]))
    return L, shape, touching


def _lies_in(P, Q):
    """Is the curve P inside the curve Q (they do not cross)? The first point of P that is not on Q tells."""
    if np.any(P.min(0) < Q.min(0) - 1e-9) or np.any(P.max(0) > Q.max(0) + 1e-9):
        return False
    e = np.roll(Q, -1, axis=0) - Q
    ee = np.maximum(np.sum(e * e, 1), 1e-300)
    for pt in np.concatenate([P, 0.5 * (P + np.roll(P, -1, axis=0))]):
        t = np.clip(np.sum((pt - Q) * e, 1) / ee, 0, 1)
        if np.min(np.linalg.norm(Q + t[:, None] * e - pt, axis=1)) > 1e-9:
            return _inside(pt, Q)
    raise ValueError("duct_flow: the same outline is given twice, so inside and outside are not clear")


def _area(P):
    q = P - P[0]
    return 0.5 * abs(float(np.sum(q[:, 1] * np.roll(q[:, 0], -1) - np.roll(q[:, 1], -1) * q[:, 0])))


def _openings(L, touching):
    """The outlines sorted into openings, each its outer wall and the bodies in it -> [(curves, area, length of the wall, pieces)].

    Where walls touch, a body may part an opening in two: each part is then an opening with the ``pieces`` it is made of, else None.
    """
    for i, j in touching:                                            # curves that lie partly on each other without a clean crossing
        pair = [L[i]] if i == j else [L[i], L[j]]
        size = [_area(P) for P in pair]
        nested = i != j and (_lies_in(L[i], L[j]) or _lies_in(L[j], L[i]))
        want = abs(size[0] - size[1]) if nested else sum(size)
        odd = sum(0.5 * (y1 - y0) * (b0 - a0 + b1 - a1) for y0, y1, a0, b0, a1, b1 in _pieces(pair))
        if abs(odd - want) > 1e-5 * min(size):
            raise ValueError("duct_flow: outlines lie on each other or cross themselves, so inside and outside are not clear (area %.6g by the curves, "
                             "%.6g where they are inside an odd number of times)" % (want, odd))
    k = len(L)
    lo, hi = np.array([P.min(0) for P in L]), np.array([P.max(0) for P in L])
    inside = np.zeros((k, k), bool)                                  # i in j
    for j in range(k):
        for i in np.flatnonzero(np.all((lo >= lo[j] - 1e-9) & (hi <= hi[j] + 1e-9), axis=1)):
            if i != j:
                inside[i, j] = _lies_in(L[i], L[j])
    depth = inside.sum(1)
    out = []
    for j in np.flatnonzero(depth % 2 == 0):
        body = np.flatnonzero(inside[:, j] & (depth == depth[j] + 1))
        own = {int(j), *body.tolist()}
        curves = [L[j]] + [L[i] for i in body]
        if any(a in own and b in own for a, b in touching):
            out += [(curves,) + part for part in _parted(curves)]
        else:
            out.append((curves, _area(L[j]) - sum(_area(L[i]) for i in body), _outline_length(curves), None))
    return out


def _pieces(curves):
    """The inside of the curves cut at the rows of their points -> trapezoids (top row, bottom row, left and right at the top, at the bottom)."""
    A = np.concatenate(curves)
    B = np.concatenate([np.roll(P, -1, axis=0) for P in curves])
    up = A[:, 0] > B[:, 0]
    A, B = np.where(up[:, None], B, A), np.where(up[:, None], A, B)
    row = np.unique(A[:, 0].tolist() + B[:, 0].tolist())
    out = []
    for y0, y1 in zip(row[:-1], row[1:]):
        k = (A[:, 0] <= y0) & (B[:, 0] >= y1)
        a, d = A[k], B[k] - A[k]
        x0, x1 = (a[:, 1] + (y - a[:, 0]) / d[:, 0] * d[:, 1] for y in (y0, y1))
        o = np.argsort(x0 + x1, kind="stable")
        x0, x1 = x0[o], x1[o]
        out += [(y0, y1, a0, b0, a1, b1) for a0, b0, a1, b1 in zip(x0[::2], x0[1::2], x1[::2], x1[1::2]) if max(b0 - a0, b1 - a1) > 1e-9]
    return out


def _parted(curves):
    """The connected parts of an opening whose walls touch -> [(area, length of the wall, (trapezoids, turn))].

    It is cut into trapezoids after a turn that leaves no wall level, so walls lying on each other to rounding do not leave a gap between them.
    """
    d = np.concatenate([np.roll(P, -1, axis=0) - P for P in curves])
    way = np.unique(np.arctan2(d[:, 0], d[:, 1]) % math.pi)
    gap = np.diff(way, append=way[0] + math.pi)
    t = way[np.argmax(gap)] + gap.max() / 2                          # the direction furthest from all walls becomes level
    turn = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    T = _pieces([P @ turn.T for P in curves])
    least = 1e-8 / math.sin(gap.max() / 2)
    top, group = {}, list(range(len(T)))
    for n, q in enumerate(T):
        top.setdefault(q[0], []).append(n)

    def root(n):
        while group[n] != n:
            n = group[n]
        return n

    wall = [math.hypot(y1 - y0, a1 - a0) + math.hypot(y1 - y0, b1 - b0) for y0, y1, a0, b0, a1, b1 in T]
    for n, q in enumerate(T):
        for m in top.get(q[1], ()):
            if min(q[5], T[m][3]) - max(q[4], T[m][2]) > least:
                group[root(n)] = root(m)
    out = {}
    for n in range(len(T)):
        out.setdefault(root(n), []).append(n)
    parts = [(sum(0.5 * (T[n][1] - T[n][0]) * (T[n][3] - T[n][2] + T[n][5] - T[n][4]) for n in part), sum(wall[n] for n in part),
              ([T[n] for n in part], turn)) for part in out.values()]
    parts = [p for p in parts if p[0] > least * p[1]]                # not the slivers between walls that lie on each other

    def first(part):                                                 # the upper left corner of the part in the picture
        c = np.array([(y, x) for y0, y1, a0, b0, a1, b1 in part[2][0] for y, x in ((y0, a0), (y0, b0), (y1, a1), (y1, b1))])
        return min(np.round(c @ turn, 6).tolist())

    return sorted(parts, key=first)


def _covered(pieces, lo, k, H, W):
    """Which points of the grid (row, col) / k + lo lie in the trapezoids."""
    T, turn = pieces
    y, x = turn @ (np.indices((H, W)).reshape(2, -1) / k + np.asarray(lo, dtype=np.float64)[:, None])
    order = np.argsort(y)
    y, x = y[order], x[order]
    ok = np.zeros(H * W, bool)
    for y0, y1, a0, b0, a1, b1 in T:
        r = slice(*np.searchsorted(y, [y0, y1]))
        t = (y[r] - y0) / (y1 - y0)
        ok[order[r]] = (x[r] > a0 + t * (a1 - a0)) & (x[r] < b0 + t * (b1 - b0)) | ok[order[r]]
    return ok.reshape(H, W)


def _raster(L, H, W):
    """Pixel centres inside the outlines -> (fluid, distance to the wall in the four directions, how squarely each meets it)."""
    fluid = np.zeros((H, W), bool)
    far, square = np.full((4, H, W), np.inf), np.ones((4, H, W))
    at = np.arange(max(H, W), dtype=np.float64)
    for axis, n, m in ((0, H, W), (1, W, H)):
        start, pos, sq = _crossings(L, at[:n], axis)
        cc = at[:m]
        ok = np.zeros((n, m), bool)
        back, ahead = (2, 3) if axis == 0 else (0, 1)
        for r in np.flatnonzero(np.diff(start)):
            x, q = pos[start[r]:start[r + 1]], sq[start[r]:start[r + 1]]
            k = np.searchsorted(x, cc, side="right")
            i, j = np.maximum(k - 1, 0), np.minimum(k, len(x) - 1)
            db, da = np.where(k > 0, cc - x[i], np.inf), np.where(k < len(x), x[j] - cc, np.inf)
            line = (r, slice(None)) if axis == 0 else (slice(None), r)
            far[(back,) + line], far[(ahead,) + line] = db, da
            square[(back,) + line], square[(ahead,) + line] = q[i], q[j]
            ok[r] = (k % 2 == 1 if axis == 0 else True) & (db > 1e-9) & (da > 1e-9)
        if axis == 0:
            fluid |= ok
        else:
            fluid &= ok.T
    return fluid, far, square


def _meet(loops):
    """Do two sides of the outlines cross (by more than rounding)? And which outlines touch -> (crossing, {(i, j), ...}, i = j for one that touches itself)."""
    A = np.concatenate(loops)
    B = np.concatenate([np.roll(P, -1, axis=0) for P in loops])
    of = np.repeat(np.arange(len(loops)), [len(P) for P in loops])
    lo, hi = np.minimum(A, B) - 1e-9, np.maximum(A, B) + 1e-9
    touching = set()

    def side(a, b, c):                                               # -1, 0 (on the line, to rounding) or 1
        d = b - a
        s = (d[:, 0] * (c[:, 1] - a[:, 1]) - d[:, 1] * (c[:, 0] - a[:, 0])) / np.hypot(d[:, 0], d[:, 1])
        return np.where(np.abs(s) <= 1e-9, 0, np.sign(s))

    def on(p, i):
        d = B[i] - A[i]
        t = np.clip(np.sum((p - A[i]) * d, 1) / np.sum(d * d, 1), 0, 1)
        return np.linalg.norm(A[i] + t[:, None] * d - p, axis=1) <= 1e-9

    for s in range(0, len(A), 512):
        i, j = np.nonzero(np.all((lo[s:s + 512, None] < hi[None]) & (hi[s:s + 512, None] > lo[None]), axis=2))
        i = i + s
        i, j = i[i < j], j[i < j]
        if np.any((side(A[i], B[i], A[j]) * side(A[i], B[i], B[j]) < 0) & (side(A[j], B[j], A[i]) * side(A[j], B[j], B[i]) < 0)):
            return True, touching
        same = of[i] == of[j]                                        # neighbours along one outline share a point
        ab, ba = same & np.all(A[i] == B[j], axis=1), same & np.all(B[i] == A[j], axis=1)
        k = (on(A[i], j) & ~ab) | (on(B[i], j) & ~ba) | (on(A[j], i) & ~ba) | (on(B[j], i) & ~ab)
        touching |= set(zip(of[i[k]].tolist(), of[j[k]].tolist()))
    return False, touching


def _solve(fluid, th):
    """Solve -lap u = 1 on the fluid pixels (unit pixel, 0 on the wall) -> u."""
    nb = [_shift(fluid, dr, dc) for dr, dc in _DIRS]
    if th is None:                                                  # walls on the pixel edges, half a pixel away: a wall counts twice
        coef = [np.where(k, 1.0, 0.0) for k in nb]
        diag = sum(np.where(k, 1.0, 2.0) for k in nb)
    else:                                                           # Shortley-Weller: 2 / (t1 t2) in the middle, 2 / (t (t1 + t2)) beside
        tn, ts, tw, te = th
        coef = [np.where(nb[0] & (tn >= 1.0), 2.0 / (tn * (tn + ts)), 0.0), np.where(nb[1] & (ts >= 1.0), 2.0 / (ts * (tn + ts)), 0.0),
                np.where(nb[2] & (tw >= 1.0), 2.0 / (tw * (tw + te)), 0.0), np.where(nb[3] & (te >= 1.0), 2.0 / (te * (tw + te)), 0.0)]
        diag = 2.0 / (tn * ts) + 2.0 / (tw * te)
    n = int(fluid.sum())
    if n == 0:
        return np.zeros(fluid.shape)
    at = np.full(fluid.shape, -1, np.int64)
    at[fluid] = np.arange(n)
    I, J, X = [np.arange(n)], [np.arange(n)], [diag[fluid]]
    for c, (dr, dc) in zip(coef, _DIRS):
        k = fluid & (c > 0)
        I.append(at[k])
        J.append((_shift(at + 1, dr, dc) - 1)[k])
        X.append(-c[k])
    A = sparse.csc_matrix((np.concatenate(X), (np.concatenate(I), np.concatenate(J))), (n, n))
    lu = splu(A, permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options={"SymmetricMode": True})
    u = np.zeros(fluid.shape)
    u[fluid] = lu.solve(np.ones(n))
    return u


_CROFTON = ((0, 1), (1, 2), (1, 1), (2, 1), (1, 0), (2, -1), (1, -1), (1, -2))


def _perimeter_crofton(lab, n):
    """Length of the outline of each labelled region 1..n by Cauchy-Crofton with 8 directions (pixels): along each direction
    (a, b) count the neighbouring pairs p, p + (a, b) that differ; the lines are 1 / |(a, b)| apart, and each
    direction stands for the angles half-way to its neighbours."""
    m = np.pad(lab, 2)
    ang = np.array([math.atan2(a, b) % math.pi for a, b in _CROFTON])
    order = np.argsort(ang)
    a_s = ang[order]
    gaps = np.diff(np.concatenate([a_s[-1:] - math.pi, a_s, a_s[:1] + math.pi]))
    w = np.empty(len(ang))
    w[order] = (gaps[:-1] + gaps[1:]) / 2
    total = np.zeros(n + 1)
    H, W = m.shape
    for (a, b), wk in zip(_CROFTON, w):
        r0, r1 = 0, H - a
        c0, c1 = max(0, -b), W - max(0, b)
        p, q = m[r0:r1, c0:c1], m[r0 + a:r1 + a, c0 + b:c1 + b]
        k = p != q
        total += wk / math.hypot(a, b) * (np.bincount(p[k], minlength=n + 1) + np.bincount(q[k], minlength=n + 1))
    return 0.5 * total[1:]


def _outline_length(loops):
    return float(sum(np.sum(np.linalg.norm(np.roll(P, -1, axis=0) - P, axis=1)) for P in loops))


def _inside(pt, P):
    y, x = pt
    yy, xx = P[:, 0], P[:, 1]
    y2, x2 = np.roll(yy, -1), np.roll(xx, -1)
    cond = (yy > y) != (y2 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xc = xx + (y - yy) * (x2 - xx) / (y2 - yy)
    return bool(np.count_nonzero(cond & (x < xc)) % 2)


def _from_outline(openings, shape):
    """Solve each opening on its own grid -> the picture-sized maps (label, u, slope at the wall) and per opening the flow, the largest
    speed, the largest slope, the flow gained when the walls move out by one pixel, the openings too thin for their grid and those that fall
    apart on it.

    The grid of a narrow opening is finer than the picture by a whole number, so that the pixel centres stay on it. Everything for
    G / mu = 1 in pixels.
    """
    H, W = shape
    lab, u, tau = np.zeros(shape, np.int32), np.zeros(shape), np.zeros(shape)
    n = len(openings)
    q, top, steep, gain = (np.zeros(n) for _ in range(4))
    coarse, apart = [], []
    box = [np.ptp(o[0][0], axis=0) + 2 for o in openings]            # the grid must stay small too, not only the part inside
    want = np.array([min(math.ceil(_CELLS_ACROSS * length / (2 * a)), int(math.sqrt(_MAX_FINE / a)), int(math.sqrt(4e6 / (b[0] * b[1]))),
                         int(20000 / max(b))) for (_, a, length, _), b in zip(openings, box)])
    share = np.array([a ** 3 / length ** 2 for _, a, length, _ in openings])    # about in proportion to the flow
    small = np.argsort(-share)[_MAX_FINER:]
    want[small] = np.ceil(want[small] * (6 / _CELLS_ACROSS))
    for i, (curves, area, length, pieces) in enumerate(openings):
        k = max(int(want[i]), 1)
        lo = np.floor(np.min([P.min(0) for P in curves], axis=0)).astype(int) - 1
        size = np.ceil((np.max([P.max(0) for P in curves], axis=0) - lo) * k).astype(int) + 2
        fluid, far, square = _raster([(P - lo) * k for P in curves], *size)
        if pieces is not None:
            fluid &= _covered(pieces, lo, k, *size)
        ui = _solve(fluid, np.clip(far, 1e-3, 1.0))
        if _in_two(fluid, far, ui):
            apart.append(i)
        slope, ring = _wall_slope(fluid, far, square, ui)
        q[i], top[i], steep[i], gain[i] = ui.sum() / k ** 4, ui.max() / k ** 2, slope.max() / k, ring / k ** 3
        if 2 * area / length * k < 5:
            coarse.append(i)
            w = 2 * area / length
            if w * k < 1 or not fluid.any():                         # thinner than a cell: a long slot of this width
                q[i], top[i], steep[i], gain[i] = area * w * w / 12, w * w / 8, w / 2, length * w * w / 4
        r, c = (np.arange(max(-lo[d], 0), min((size[d] - 1) // k + 1, shape[d] - lo[d])) for d in (0, 1))
        rows, cols = slice(r[0] + lo[0], r[-1] + lo[0] + 1), slice(c[0] + lo[1], c[-1] + lo[1] + 1)
        inner = fluid[np.ix_(r * k, c * k)]
        lab[rows, cols][inner] = i + 1
        u[rows, cols][inner] = ui[np.ix_(r * k, c * k)][inner] / k ** 2
        a, b = np.nonzero(slope)
        ra, cb = np.clip((a + k // 2) // k + lo[0], 0, H - 1), np.clip((b + k // 2) // k + lo[1], 0, W - 1)
        for da, db in ((0, 0), (0, k - 1), (k - 1, 0), (k - 1, k - 1)):          # rather a neighbour that is fluid in the picture
            r2, c2 = np.clip((a + da) // k + lo[0], 0, H - 1), np.clip((b + db) // k + lo[1], 0, W - 1)
            miss = (lab[ra, cb] != i + 1) & (lab[r2, c2] == i + 1)
            ra, cb = np.where(miss, r2, ra), np.where(miss, c2, cb)
        np.maximum.at(tau, (ra, cb), slope[a, b] / k)
    return lab, u, tau, q, top, steep, gain, coarse, apart


def _in_two(fluid, far, u):
    """Does the grid part an opening that the outline does not, at a throat too narrow for it? Cells alone in a sharp corner do not count."""
    lab, n = ndimage.label(fluid)
    at = lab > 0
    down, right = (_shift(fluid, *d) & fluid for d in ((1, 0), (0, 1)))
    if n < 2 and not np.any(down & (far[1] < 1)) and not np.any(right & (far[3] < 1)):
        return False
    num = np.full(fluid.shape, -1, np.int64)
    num[at] = np.arange(int(at.sum()))
    d, r = down & (far[1] >= 1), right & (far[3] >= 1)
    a = np.r_[num[d], num[r]]
    b = np.r_[(_shift(num + 1, 1, 0) - 1)[d], (_shift(num + 1, 0, 1) - 1)[r]]
    m = int(at.sum())
    if m == 0:
        return False
    k, part = connected_components(sparse.coo_matrix((np.ones(len(a)), (a, b)), (m, m)), directed=False)
    flow = np.sort(np.bincount(part, u[at], k))
    return bool(k > 1 and flow[-2] > 1e-3 * flow[-1])


def _wall_slope(fluid, far, square, u):
    """How steeply u rises from the wall, at right angles to it, at each pixel beside the wall (0 elsewhere), and the sum of its square
    along the wall, which is what the flow gains when the wall moves out by one pixel (Hadamard).

    u is 0 all along the wall, so its slope along a grid line is the slope at right angles times how squarely the line meets the wall.
    """
    tau, best, ring = np.zeros(fluid.shape), np.full(fluid.shape, 0.3), 0.0
    for k, (dr, dc) in enumerate(_DIRS):
        d, other = far[k], far[k ^ 1]
        hit = fluid & (d <= 1 + 1e-9)
        d = np.where(hit, np.maximum(d, 1e-3), 1.0)
        one = _shift(fluid, -dr, -dc) & (other > 1)
        two = one & _shift(one, -dr, -dc)
        u1, u2 = _shift(u, -dr, -dc), _shift(_shift(u, -dr, -dc), -dr, -dc)
        near = two & (d < 0.3)                                       # the pixel hugs the wall: take the two behind it
        a, b, ua, ub = np.where(near, d + 1, d), np.where(near, d + 2, d + 1), np.where(near, u1, u), np.where(near, u2, u1)
        g = (ua * b * b - ub * a * a) / (a * b)                      # b - a = 1: second order through the wall and two pixels
        wall = np.where(hit & np.isfinite(other), np.maximum(other, 1e-3), 1.0)
        g = np.where(one, g, u * (d + wall) / (d * wall))            # walls on both sides: a parabola through both
        g = np.where(hit, np.abs(g), 0.0)
        ring += float(np.sum(g * g / np.maximum(square[k], 0.05)))
        k_best = hit & (square[k] > best)
        tau = np.where(k_best, g / square[k], tau)
        best = np.where(k_best, square[k], best)
    return tau, ring


def _mask_sensitivity(fluid, u):
    """The part by which the flow changes when all walls of a mask move by half a pixel at right angles: from the walls moved in and out by
    a step, and how far that step moved them on average (a diagonal wall moves less than an upright one)."""
    whole = np.pad(fluid, 1)
    base, area = float(u.sum()), int(fluid.sum())
    length = float(_perimeter_crofton(whole.astype(np.int8), 1)[0])
    less, more = ndimage.binary_erosion(whole), ndimage.binary_dilation(whole)
    change = []
    for moved, sign in ((less, -1), (more, 1)):
        far = max(abs(int(moved.sum()) - area) / length, 0.5)
        change.append(min(1.0, 0.5 / far) * sign * (float(_solve(np.pad(moved, 1), None).sum()) / base - 1))
    return max(change)


def _number(x, name, op, zero=False, sign=False):
    if isinstance(x, (bool, np.bool_)) or np.ndim(x) != 0:
        raise ValueError("%s: %s must be one number (got %r)" % (op, name, x))
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be one number (got %r)" % (op, name, x)) from None
    if not math.isfinite(v) or not (sign or v > 0 or zero and v == 0):
        raise ValueError("%s: %s must be %s (got %r)" % (op, name, "finite" if sign else "above 0", x))
    return v


def duct_flow(section=None, pixel_size_m=None, *, viscosity_pa_s, pressure_gradient_pa_m=None, flow_rate_m3_s=None, outline=None,
              density_kg_m3=None) -> dict:
    """断面の写真か輪郭から、管や溝をゆっくり流れる液体・気体の流量と圧力の落ちを求める(層流)。

    Slow flow along a straight duct or groove of any cross-section: the flow rate for a pressure drop, or the other way round -> dict.

    ``section`` (H, W): the cross-section as a picture, True (1, 255) = fluid. ``outline``: instead of it, or with it for the size of the
    picture, the walls as closed curves of (row, col) points in pixels, bodies in the flow included, or what ``threshold_sub_pix`` returns; more exact.
    Pass complete outlines. A plain point array can imply a closing edge even when part of the wall is missing.
    壁が一周見えている輪郭を渡す。点の配列では、壁の一部が欠けていても両端を結ぶ辺が補われることがある。
    ``pixel_size_m``: the size of a pixel in metres (0.02 mm = 2e-5). ``viscosity_pa_s``: the dynamic viscosity (water 1.0e-3, air 1.8e-5,
    oil 0.01 to 1). Give either ``pressure_gradient_pa_m`` (pressure drop per metre of duct, 1 bar over 2 m = 5e4) or ``flow_rate_m3_s``
    (1 l/min = 1.667e-5); the other one comes out. ``density_kg_m3``: water 1000, air 1.2, oil 900; needed for the Reynolds number.

    Returns ``flow_rate_m3_s``, ``pressure_gradient_pa_m``, ``axial_velocity_m_s`` (H, W) (the velocity along the duct, out of the picture; NaN in the
    wall), ``mean_velocity_m_s``, ``max_velocity_m_s`` (with an outline from the finer grid of a
    narrow channel, so it may be above the largest value of the picture), ``area_m2``, ``wetted_perimeter_m``, ``hydraulic_diameter_m``,
    ``poiseuille_number`` (friction factor times Reynolds number, 64 for a round pipe), ``wall_shear_mean_pa``,
    ``hydraulic_resistance_pa_s_m4`` (per metre of duct: ducts in a row add), ``n_regions`` and ``region_flow_m3_s`` (separate channels under
    the same pressure drop, numbered as ``regions`` (H, W); one narrower than a pixel has a flow but may have no pixel there). With an outline
    also ``wall_shear_max_pa`` and ``wall_shear_pa`` (H, W) at the pixels beside the wall (at a sharp corner that points into the flow the shear
    has no limit and grows with finer pixels); a picture's steps would put those off by half, so they are None.
    ``wall_half_pixel_sensitivity``: the part by which the flow changes when all walls move by half a pixel: about the most a picture can
    hide; for an outline that is right to 0.1 pixel take a fifth of it.

    ``laminar``: True, False, or None when ``density_kg_m3`` was not given; then ``density_limit_kg_m3`` is the density above which the first of
    the channels passes a Reynolds number of 2000. With the density, ``reynolds_number`` (the largest of the channels, each with its own mean
    velocity and width; all of them in ``region_reynolds_number``) and ``entrance_length_m`` (the first part of the duct, where the pressure
    drop is larger). A flow that would not be laminar gives a RuntimeWarning: its real pressure drop is higher. ``notes`` says what else to mind.

    From a mask the wetted perimeter, and what is made with it (hydraulic diameter, ``wall_shear_mean_pa``, Reynolds number), is right to about 5 %,
    and ``poiseuille_number``, which has its square, to 8 % (the worst is an upright square, whose corners it cuts). ``wall_shear_max_pa`` from the contour
    of a grey picture follows its small waves and may be tens of percent too high.
    """
    op = "duct_flow"
    if pixel_size_m is None:
        raise ValueError("%s: pixel_size_m is needed (metres per pixel)" % op)
    h = _number(pixel_size_m, "pixel_size_m", op)
    mu = _number(viscosity_pa_s, "viscosity_pa_s", op)
    if (pressure_gradient_pa_m is None) == (flow_rate_m3_s is None):
        raise ValueError("%s: give exactly one of pressure_gradient_pa_m and flow_rate_m3_s" % op)
    rho = None if density_kg_m3 is None else _number(density_kg_m3, "density_kg_m3", op)
    given = (_number(flow_rate_m3_s, "flow_rate_m3_s", op, sign=True) if pressure_gradient_pa_m is None else
             _number(pressure_gradient_pa_m, "pressure_gradient_pa_m", op, sign=True))
    notes = []
    if section is not None:
        s = np.asarray(section)
        if s.ndim != 2 or s.size == 0:
            raise ValueError("%s: section must be a 2-D picture (got shape %s)" % (op, s.shape))
    if outline is not None:
        curves, shape, touching = _curves(outline, None if section is None else s.shape)
        openings = _openings(curves, touching)
        areas, lengths = np.array([o[1] for o in openings]), np.array([o[2] for o in openings])
        n = areas.sum()
    else:
        if section is None:
            raise ValueError("%s: give section (a picture, True = fluid) or outline" % op)
        if s.dtype != bool and not (s.dtype.kind in "iuf" and (np.isin(s, (0, 1)).all() or np.isin(s, (0, 255)).all())):
            raise ValueError("%s: section must be a mask (True, 1 or 255 = fluid); for a grey picture pass outline=threshold_sub_pix(...)" % op)
        fluid = s.astype(bool)
        if fluid[0].any() or fluid[-1].any() or fluid[:, 0].any() or fluid[:, -1].any():
            notes.append("the fluid touches the edge of the picture: a wall is assumed there (cut off, or fluid and wall swapped?)")
        n = int(fluid.sum())
        if n == 0:
            raise ValueError("%s: the section has no fluid pixels" % op)
    if n > _MAX_FLUID:
        raise ValueError("%s: %d fluid pixels, more than %d; use a coarser picture" % (op, n, _MAX_FLUID))
    if outline is not None:
        lab, u1, slope, q, top, steep, gain, coarse, apart = _from_outline(openings, shape)
        ncomp = len(openings)
        for c in curves:
            sides = np.c_[c, np.roll(c, -1, axis=0)]
            if len(np.unique(np.r_[sides, sides[:, [2, 3, 0, 1]]], axis=0)) < 2 * len(sides):
                notes.append("an outline runs there and back along the same line: that line is taken as a thin wall across the flow. If it only leads to a "
                             "body inside, give the body as an outline of its own")
                break
        if coarse:
            notes.append("%d of %d channels are very thin for their length: their flow (about %.2g %% of all) may be off by tens of percent; pass them "
                         "one by one, with a finer pixel" % (len(coarse), ncomp, 100 * q[coarse].sum() / max(q.sum(), 1e-300)))
        if apart:
            notes.append("%d of %d channels narrow to a throat thinner than a cell of the grid and are solved as if closed there: the flow through the throat "
                         "is missing, and the Reynolds number is that of the rooms on both sides together; to see each room, close the throat in the "
                         "outline" % (len(apart), ncomp))
        # half a pixel outwards; the flow of a slot goes with the cube of its width
        sens = (1 + 0.5 * float(gain.sum()) / float(q.sum()) / 3) ** 3 - 1
    else:
        lab, ncomp = ndimage.label(fluid)
        u1 = _solve(fluid, None)
        q = np.bincount(lab.ravel(), u1.ravel(), ncomp + 1)[1:]
        top = u1.max()
        areas, lengths = np.bincount(lab.ravel(), minlength=ncomp + 1)[1:], _perimeter_crofton(lab, ncomp)
        sens = _mask_sensitivity(fluid, u1)
        deep = np.asarray(ndimage.maximum(ndimage.distance_transform_edt(np.pad(fluid, 1))[1:-1, 1:-1], lab, np.arange(1, ncomp + 1)))
        thin = int(np.count_nonzero(2 * deep - 1 < 6))
        if thin:
            notes.append("%d of %d channels are 6 or fewer pixels wide: their flow is off by tens of percent; use a finer picture, or the outline of a "
                         "grey picture" % (thin, ncomp))
        if sens > 0.01:
            notes.append("where the wall lies within its pixels is not known: half a pixel changes the flow by up to %.2g %%. A finer picture, or the "
                         "outline of a grey picture, is more exact" % (100 * sens))
    per_G = q * (h ** 4 / mu)                                        # flow of each opening for 1 Pa/m
    q1, area = float(per_G.sum()), float(areas.sum()) * h * h
    G = given if flow_rate_m3_s is None else given / q1
    Q, P = q1 * G, float(lengths.sum()) * h
    U, Dh = Q / area, 4 * area / P
    u = np.where(lab > 0, u1 * (G * h * h / mu), np.nan)
    out = {"flow_rate_m3_s": Q, "pressure_gradient_pa_m": G, "axial_velocity_m_s": u, "mean_velocity_m_s": U,
           "max_velocity_m_s": float(np.max(top)) * G * h * h / mu, "area_m2": area, "wetted_perimeter_m": P,
           "hydraulic_diameter_m": Dh, "poiseuille_number": 2 * Dh * Dh * area / (mu * q1), "wall_shear_mean_pa": abs(G) * area / P,
           "wall_shear_max_pa": None if outline is None else float(steep.max()) * abs(G) * h,
           "wall_shear_pa": None if outline is None else np.where(slope > 0, slope * (abs(G) * h), np.nan), "hydraulic_resistance_pa_s_m4": 1 / q1,
           "n_regions": int(ncomp), "regions": lab, "region_flow_m3_s": per_G * G, "wall_half_pixel_sensitivity": sens}
    if Dh > 2:
        notes.append("the duct is %.3g m wide: pixel_size_m is in metres" % Dh)
    if mu < 5e-6:
        notes.append("the viscosity is below that of any gas: viscosity_pa_s is the dynamic one (Pa s; water 1e-3), not the kinematic one (m2/s)")
    # each opening has its own Reynolds number: a wide one turns turbulent while the narrow ones beside it are still slow
    wide = 4 * areas / lengths * h
    each = np.abs(per_G * G) / (areas * h * h) * wide / mu           # Reynolds number per density
    fast = int(np.argmax(each))
    per_rho = float(each[fast])
    which = " in channel %d of %d" % (fast + 1, ncomp) if ncomp > 1 else ""
    limit = _RE_MAX / per_rho if per_rho > 0 else math.inf
    Re = None if rho is None else rho * per_rho
    out.update(laminar=None if rho is None else bool(Re <= _RE_MAX), reynolds_number=Re, density_limit_kg_m3=limit,
               region_reynolds_number=None if rho is None else rho * each,
               entrance_length_m=None if rho is None else float(np.max(0.05 * rho * each * wide)))
    if rho is None:
        kind = ("even a gas" if limit < 1.2 else "a liquid" if limit < 700 else None)
        notes.append("not checked for turbulence: laminar for a density up to %.3g kg/m3%s; pass density_kg_m3" %
                     (limit, "" if kind is None else ", so with %s this result does not hold" % kind))
        if limit < 1.2:
            warnings.warn("%s: this flow is too fast to be laminar for any usual fluid; the real pressure drop is higher" % op, RuntimeWarning,
                          stacklevel=2)
    elif Re > _RE_MAX:
        text = ("Reynolds number %.0f%s, above %.0f: the flow is not laminar and this result does not hold; the real pressure drop is higher"
                % (Re, which, _RE_MAX))
        notes.append(text)
        warnings.warn("%s: %s" % (op, text), RuntimeWarning, stacklevel=2)
    else:
        if Re > 1000:
            notes.append("Reynolds number %.0f%s: laminar only in a smooth duct with a quiet inflow" % (Re, which))
        if per_rho * rho * 0.05 > 10:
            notes.append("the flow settles only %.2g m behind the inlet; up to there the pressure drop is larger" % out["entrance_length_m"])
    out["notes"] = notes
    return out
