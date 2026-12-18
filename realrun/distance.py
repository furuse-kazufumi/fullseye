# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Distance transforms of real-run regions.

:func:`distance_transform` gives, for every pixel of a box, the distance from its centre
to the nearest pixel centre on the other side of the region (``side="inside"``: pixels of
the region measure to the nearest pixel outside it; ``side="outside"``: pixels outside
measure to the nearest pixel of the region).  A pixel belongs to the region when its
centre does (``to_dense(rule="center")``), so on sets whose endpoints lie on pixel
boundaries this computes the classical transform (``distance_transform_edt`` and
its city-block and chessboard counterparts).  Distances are physical: the step along axis
``a`` is ``frame.pitch[a]``.

:func:`signed_distance` puts both sides in one array, and ``return_indices=True`` also
gives the nearest pixel itself (the closest-point transform).  :func:`hausdorff_distance` compares two
regions by the same transform (the farthest, or a quantile, of the distances from the
pixel centres of one region to the other); :func:`min_distance` gives the shortest distance
between two regions and the two pixels, and :func:`nearest_element` the nearest other
element of every element of a family, each transforming only a box as wide as the answer.

The transform is separable.  The last axis is done in one vectorised pass over all rows
(the nearest target to the left and to the right of every pixel); each leading axis is a
lower-envelope scan (Meijster, Roerdink and Hesselink 2000) run in lock step over all
columns for the euclidean and chessboard metrics, and a forward and backward running
minimum for the city-block metric. Unit pitch and other dyadic pitches give
exact results in the checked cases. Pitches such as 0.1 can give incorrect
distances or nearest pixels (see Known issues in the changelog).
単位 pitch と他の二進で割り切れる pitch では検証例で正確。0.1 などは既知の問題を参照。
``border`` says what lies outside the
box: ``"ignore"`` (nothing: only pixels in the box are measured to, the default, as for
the other operations) or ``"background"`` (pixels outside the region, so ``side="inside"``
distances never exceed the distance to the box's edge plus one step).  A pixel with
nothing to measure to gets ``inf``.
"""
from __future__ import annotations

import math

import numpy as np

from . import family as FM
from .runset import RunSet, _norm_extent

METRICS = ("euclidean", "cityblock", "chessboard")


def _sep(metric, gi, gu, i, u, w):
    """Largest integer ``x`` at which source ``i`` is no worse than source ``u > i``."""
    with np.errstate(divide="ignore", invalid="ignore"):
        if metric == "euclidean":
            x = (i + u) / 2.0 + (gu - gi) / (2.0 * w * w * (u - i))
        else:
            a, b = gi / w, gu / w
            mid = np.floor((i + u) / 2.0)
            x = np.where(a <= b, np.maximum(np.floor(i + b), mid),
                         np.minimum(np.floor(u - a), mid))
    return np.floor(x)


def _f(metric, x, i, gi, w):
    d = w * np.abs(x - i)
    if metric == "euclidean":
        return d * d + gi
    if metric == "cityblock":
        return d + gi
    return np.maximum(d, gi)


def _l1_pass(g, axis, w, idx):
    """City-block pass along ``axis``: a forward and a backward running minimum."""
    g = np.moveaxis(g, axis, 0).copy()
    src = np.broadcast_to(np.arange(g.shape[0]).reshape((-1,) + (1,) * (g.ndim - 1)),
                          g.shape).copy()
    for order in (range(1, g.shape[0]), range(g.shape[0] - 2, -1, -1)):
        step = 1 if order.step == 1 else -1
        for u in order:
            cand = g[u - step] + w
            better = cand < g[u]
            g[u] = np.where(better, cand, g[u])
            src[u] = np.where(better, src[u - step], src[u])
    out = np.moveaxis(g, 0, axis)
    if idx is not None:
        sr = np.moveaxis(src, 0, axis)
        idx = [np.take_along_axis(a, sr, axis=axis) for a in idx]
    return out, idx


def _lead_pass(g, axis, metric, w, idx):
    """One lower-envelope scan along ``axis`` of ``g`` (squared values for euclidean)."""
    if metric == "cityblock":
        return _l1_pass(g, axis, w, idx)
    g = np.moveaxis(g, axis, 0)
    m = g.shape[0]
    rest = g.shape[1:]
    g2 = np.ascontiguousarray(g).reshape(m, -1)
    C = g2.shape[1]
    out = np.empty_like(g2)
    src = np.empty((m, C), np.int64)
    if m == 0 or C == 0:
        return np.moveaxis(out.reshape((m,) + rest), 0, axis), idx
    cols = np.arange(C)
    s = np.zeros((m, C), np.int64)
    t = np.zeros((m, C), np.int64)
    q = np.zeros(C, np.int64)
    for u in range(1, m):
        gu = g2[u]
        while True:
            qq = np.maximum(q, 0)
            sq = s[qq, cols]
            tq = t[qq, cols]
            pop = (q >= 0) & (_f(metric, tq, sq, g2[sq, cols], w) > _f(metric, tq, u, gu, w))
            if not pop.any():
                break
            q = q - pop
        neg = q < 0
        if neg.any():
            q[neg] = 0
            s[0, cols[neg]] = u
            t[0, cols[neg]] = 0
        pos = ~neg
        if pos.any():
            cp = cols[pos]
            qp = q[pos]
            sp = s[qp, cp]
            wv = 1.0 + _sep(metric, g2[sp, cp], gu[cp], sp, u, w)
            push = wv < m
            if push.any():
                cq = cp[push]
                qn = qp[push] + 1
                q[cq] = qn
                s[qn, cq] = u
                t[qn, cq] = np.maximum(wv[push], 0).astype(np.int64)
    for u in range(m - 1, -1, -1):
        sq = s[q, cols]
        out[u] = _f(metric, u, sq, g2[sq, cols], w)
        src[u] = sq
        q = q - (t[q, cols] == u)
    out = np.moveaxis(out.reshape((m,) + rest), 0, axis)
    if idx is not None:
        sr = np.moveaxis(src.reshape((m,) + rest), 0, axis)
        idx = [np.take_along_axis(a, sr, axis=axis) for a in idx]
    return out, idx


def _x_pass(target, metric, w, want_idx):
    """Distance along the last axis to the nearest target (vectorised over all rows)."""
    W = target.shape[-1]
    pos = np.arange(W)
    left = np.where(target, pos, -1)
    left = np.maximum.accumulate(left, axis=-1)
    right = np.where(target, pos, W)
    right = np.flip(np.minimum.accumulate(np.flip(right, -1), axis=-1), -1)
    dl = np.where(left >= 0, pos - left, np.iinfo(np.int64).max).astype(np.float64)
    dr = np.where(right < W, right - pos, np.iinfo(np.int64).max).astype(np.float64)
    useleft = dl <= dr
    d = np.where(useleft, dl, dr)
    none = (left < 0) & (right >= W)
    d = d * w
    if metric == "euclidean":
        d = d * d
    d[none] = np.inf
    nearest = np.where(useleft, left, right) if want_idx else None
    return d, nearest


def _samples(X, box):
    if X.on_pixel_boundaries():
        return X.to_dense(box)
    return X.to_dense(box, rule="center")


def _transform(target, metric, pitch, want_idx, root=True):
    """Exact separable transform of a boolean ``target`` array (distance to the nearest
    True), with ``inf`` where there is none."""
    nd = target.ndim
    pitch = [float(p) for p in pitch]
    if not target.size:
        d = np.zeros(target.shape)
        return d, ([np.zeros(target.shape, np.int64)] * nd if want_idx else None)
    g, near = _x_pass(target, metric, pitch[-1], want_idx)
    idx = None
    if want_idx:
        idx = [np.broadcast_to(np.arange(n).reshape((-1,) + (1,) * (nd - 1 - a)),
                               target.shape).copy() for a, n in enumerate(target.shape[:-1])]
        idx.append(np.where(near < 0, 0, np.minimum(near, target.shape[-1] - 1)))
    if nd > 1:
        span = sum(n * p for n, p in zip(target.shape, pitch))
        big = 4.0 * span * span + 1.0 if metric == "euclidean" else 2.0 * span + 1.0
        g = np.where(np.isinf(g), big, g)
        for a in range(nd - 2, -1, -1):
            g, idx = _lead_pass(g, a, metric, pitch[a], idx)
        g = np.where(g >= big, np.inf, g)
    if metric == "euclidean" and root:
        g = np.sqrt(g)
    return g, idx


def _box_of(X, box):
    box = X.extent if box is None else _norm_extent(box, X.ndim, X.quantum)
    if box is None:
        raise ValueError("a distance transform needs an extent or an explicit box")
    x0, x1 = box[-1]
    if float(x0) != int(x0) or float(x1) != int(x1):
        raise ValueError("the box must have integer last-axis bounds")
    return box


def _one(X, metric, side, border, box, squared, return_indices, root=True):
    box = _box_of(X, box)
    inside = _samples(X, box)
    target = ~inside if side == "inside" else inside
    pad = border == "background" and side == "inside"
    if pad:
        target = np.pad(target, 1, constant_values=True)
    d, idx = _transform(target, metric, X.frame.pitch, return_indices, root)
    if pad:
        core = tuple(slice(1, -1) for _ in range(target.ndim))
        d = d[core]
        if idx is not None:
            idx = [a[core] - 1 for a in idx]
    zero = ~inside if side == "inside" else inside
    d = np.where(zero, 0.0, d)
    if squared:
        d = d * d if metric == "euclidean" else d
    if not return_indices:
        return d
    lo = np.array([int(b[0]) for b in box], np.int64)
    coords = np.stack([a + lo[k] for k, a in enumerate(idx)])
    own = np.indices(d.shape) + lo.reshape((-1,) + (1,) * d.ndim)
    coords = np.where(zero[None], own, coords)
    coords = np.where(np.isinf(d)[None], -1, coords)
    return d, coords


def _check(metric, side, border):
    if metric not in METRICS:
        raise ValueError("metric must be one of %s, got %r" % (METRICS, metric))
    if side not in ("inside", "outside"):
        raise ValueError("side must be 'inside' or 'outside', got %r" % (side,))
    if border not in ("ignore", "background"):
        raise ValueError("border must be 'ignore' or 'background', got %r" % (border,))


def distance_transform(X, metric="euclidean", *, side="inside", border="ignore", box=None,
                       squared=False, return_indices=False, family=None):
    """Distance from every pixel centre of ``box`` (default: the extent) to the nearest
    pixel centre on the other side of ``X`` (see the module notes).

    ``metric``: ``"euclidean"`` (default), ``"cityblock"`` or ``"chessboard"``.
    ``side="inside"``: pixels of ``X`` get their distance to the nearest pixel outside it,
    the rest 0; ``side="outside"``: the reverse.  ``squared=True`` returns squared
    euclidean distances (ignored for the other metrics).  ``return_indices=True`` also
    returns the nearest pixel, an integer array ``(ndim, *shape)`` of pixel coordinates
    (row numbers and last-axis pixel numbers, as in ``to_dense``); a pixel that measures
    0 points to itself, one with nothing to measure to gets ``-1``.

    With a family, ``family="union"`` transforms the union and ``family="each"`` stacks one
    transform per element (shape ``(count, *shape)``)."""
    _check(metric, side, border)
    if FM.is_family(X):
        FM.check_mode(family)
        if family is None:
            FM.refuse("distance_transform")
        if family == "union":
            X = FM.union_all(X)
        else:
            res = [_one(r, metric, side, border, box, squared, return_indices) for r in X]
            if not res:
                raise ValueError("distance_transform of an empty family has no shape")
            if return_indices:
                return np.stack([r[0] for r in res]), np.stack([r[1] for r in res])
            return np.stack(res)
    if not isinstance(X, RunSet):
        raise TypeError("distance_transform takes a RunSet or a RunFamily")
    return _one(X, metric, side, border, box, squared, return_indices)


def signed_distance(X, metric="euclidean", *, border="ignore", box=None):
    """Signed distance: ``-`` (distance to the nearest pixel outside ``X``) on pixels of
    ``X`` and ``+`` (distance to the nearest pixel of ``X``) elsewhere, so the inside is
    negative as in ITK's signed Maurer map by default.  Neither side is 0: a pixel next
    to the boundary measures one step.  ``border`` applies to the inside distances."""
    _check(metric, "inside", border)
    if not isinstance(X, RunSet):
        raise TypeError("signed_distance takes a RunSet")
    din = distance_transform(X, metric, side="inside", border=border, box=box)
    dout = distance_transform(X, metric, side="outside", box=box)
    return np.where(din > 0, -din, dout)


def _point_one(X, p, rule):
    if not len(X):
        return math.nan, math.nan
    nl = X.nlead
    pitch = np.asarray(X.frame.pitch, np.float64)
    lo = np.empty((len(X), X.ndim))
    hi = np.empty((len(X), X.ndim))
    rows = X.rows().astype(np.float64).reshape(len(X), nl)
    if rule == "solid":
        lo[:, :nl] = rows
        hi[:, :nl] = rows + 1.0
        lo[:, nl] = X.starts
        hi[:, nl] = X.ends
        dmin = np.maximum(np.maximum(lo - p, p - hi), 0.0)
    else:                                  # pixel centres inside the runs
        first = np.ceil(X.starts - 0.5)
        last = np.ceil(X.ends - 0.5) - 1.0
        ok = first <= last
        if not ok.any():
            return math.nan, math.nan
        rows, first, last = rows[ok], first[ok], last[ok]
        lo = np.empty((len(rows), X.ndim))
        hi = np.empty((len(rows), X.ndim))
        lo[:, :nl] = rows + 0.5
        hi[:, :nl] = rows + 0.5
        lo[:, nl] = first + 0.5
        hi[:, nl] = last + 0.5
        near = np.clip(np.floor(p[nl]) + 0.5, lo[:, nl], hi[:, nl])
        dmin = np.abs(lo - p)
        dmin[:, nl] = np.abs(near - p[nl])
    dmax = np.maximum(np.abs(lo - p), np.abs(hi - p))
    dmin = np.sqrt(np.min(np.sum((dmin * pitch) ** 2, axis=1)))
    dmax = np.sqrt(np.max(np.sum((dmax * pitch) ** 2, axis=1)))
    return float(dmin), float(dmax)


def point_distance(X, point, *, rule="solid", family=None):
    """Shortest and longest euclidean distance from a point to a region:
    ``{"min": dmin, "max": dmax}`` in the frame's physical units (pitch applied).

    ``point`` is in run coordinates (``(row, column)`` in 2-D; a pixel's centre is
    ``(r + 0.5, c + 0.5)``).  ``rule="solid"`` (default) measures to the region taken as the
    union of its run boxes, exactly (``min`` is 0 when the point lies in it);
    ``rule="pixel"`` measures to the centres of the pixels whose centre lies in the region
    (HALCON's ``distance_pr`` on pixel regions).  An empty region, or no pixel centre with
    ``"pixel"``, gives NaN.  ``family="each"``: arrays, one value per element."""
    if rule not in ("solid", "pixel"):
        raise ValueError("rule must be 'solid' or 'pixel', got %r" % (rule,))
    each = False
    if FM.is_family(X):
        FM.check_mode(family)
        if family is None:
            FM.refuse("point_distance")
        if family == "union":
            X = FM.union_all(X)
        else:
            each = True
    elif not isinstance(X, RunSet):
        raise TypeError("point_distance takes a RunSet or a RunFamily")
    p = np.asarray(point, np.float64).reshape(-1)
    if len(p) != X.ndim or not np.all(np.isfinite(p)):
        raise ValueError("point needs %d finite coordinates" % X.ndim)
    if each:
        res = [_point_one(r, p, rule) for r in X]
        return {"min": np.array([a for a, _ in res]), "max": np.array([b for _, b in res])}
    a, b = _point_one(X, p, rule)
    return {"min": a, "max": b}


def _pixel_box(*xs):
    """Smallest whole-pixel box holding every given non-empty region."""
    bbs = [x.bbox() for x in xs if len(x)]
    lo = [min(b[a][0] for b in bbs) for a in range(xs[0].ndim)]
    hi = [max(b[a][1] for b in bbs) for a in range(xs[0].ndim)]
    return tuple((int(math.floor(a)), int(math.ceil(b))) for a, b in zip(lo, hi))


def _directed(X, Y, metric, box):
    """Distances from the pixel centres of ``X`` to the nearest pixel centre of ``Y``."""
    d = _one(Y, metric, "outside", "ignore", box, False, False)
    return d[_samples(X, _box_of(X, box))]


def _hd(X, Y, metric, directed, quantile, box):
    if X.ndim != Y.ndim or X.quantum != Y.quantum or X.frame != Y.frame:
        raise ValueError("hausdorff_distance needs two regions on the same frame and lattice")
    if box is None:
        if not (len(X) or len(Y)):
            return 0.0
        box = _pixel_box(X, Y)
    parts = [_directed(X, Y, metric, box)]
    if not directed:
        parts.append(_directed(Y, X, metric, box))
    out = 0.0
    for v in parts:
        if not len(v):
            continue
        out = max(out, float(v.max() if quantile is None
                             else np.quantile(v, quantile, method="higher")))
    return out


def hausdorff_distance(X, Y, metric="euclidean", *, directed=False, quantile=None,
                       box=None, family=None):
    """Hausdorff distance between the pixel centres of two regions (a pixel belongs to a
    region when its centre does, as in :func:`distance_transform`), in physical units.

    ``directed=True`` gives ``max over x in X`` of the distance from ``x`` to ``Y`` only;
    otherwise the larger of the two directions.  ``quantile`` (for example 0.95) takes that
    quantile of each direction's distances instead of the maximum (the ``HD95`` of
    segmentation checks; the value is one of the measured distances).  Pass the
    boundaries (:func:`realrun.region.boundary`) to compare outlines instead of areas.
    A region with no pixel centre adds nothing, so two such regions give 0; if only ``Y``
    is empty the distance is ``inf``.  ``box`` (default: the smallest whole-pixel box
    holding both regions) bounds the pixels measured.  Families: ``family="each"``
    compares element ``i`` with element ``i`` (equal counts), ``"union"`` merges first."""
    _check(metric, "outside", "ignore")
    if quantile is not None and not (0.0 <= float(quantile) <= 1.0):
        raise ValueError("quantile must be in [0, 1], got %r" % (quantile,))
    fx, fy = FM.is_family(X), FM.is_family(Y)
    if fx or fy:
        FM.check_mode(family)
        if family is None:
            FM.refuse("hausdorff_distance")
        if family == "union":
            X = FM.union_all(X) if fx else X
            Y = FM.union_all(Y) if fy else Y
        else:
            if not (fx and fy) or X.count() != Y.count():
                raise ValueError("hausdorff_distance with family='each' needs two families "
                                 "of equal counts")
            return np.array([_hd(a, b, metric, directed, quantile, box)
                             for a, b in zip(X, Y)])
    if not (isinstance(X, RunSet) and isinstance(Y, RunSet)):
        raise TypeError("hausdorff_distance takes two RunSets")
    return _hd(X, Y, metric, directed, quantile, box)


def _lower(ga, pitch, metric):
    """Least distance between pixel centres whose index gaps are at least ``ga``."""
    v = ga * pitch
    if metric == "euclidean":
        return np.sum(v * v, axis=-1)            # squared, as the transform below
    if metric == "cityblock":
        return np.sum(v, axis=-1)
    return np.max(v, axis=-1)


def _gaps(lo, hi, LO, HI):
    """Index gaps between the pixel box ``[lo, hi)`` and the boxes ``[LO, HI)``."""
    return np.maximum(np.maximum(LO - (hi - 1), lo - (HI - 1)), 0)


def _reach(R, pitch, metric):
    """Pixels to go along each axis to cover every displacement of measure ``<= R``."""
    r = math.sqrt(R) if metric == "euclidean" else R
    return np.floor(r / pitch * (1.0 + 1e-12) + 1e-9).astype(np.int64)


def _pair(X, Y, bx, by, R, metric, pitch):
    """Smallest measure (squared for euclidean) from a pixel centre of ``X`` to one of ``Y``
    when it is ``<= R``, with the two pixels; ``(inf, None, None)`` otherwise."""
    k = _reach(R, pitch, metric)
    lo1, hi1 = np.maximum(by[0] - k, bx[0]), np.minimum(by[1] + k, bx[1])   # X near Y
    lo2, hi2 = np.maximum(bx[0] - k, by[0]), np.minimum(bx[1] + k, by[1])   # Y near X
    if np.any(hi1 <= lo1) or np.any(hi2 <= lo2):
        return math.inf, None, None
    lo, hi = np.minimum(lo1, lo2), np.maximum(hi1, hi2)
    box = tuple((int(a), int(b)) for a, b in zip(lo, hi))
    d, coords = _one(Y, metric, "outside", "ignore", box, False, True, root=False)
    mask = _samples(X, box)
    if not mask.any():
        return math.inf, None, None
    flat = np.where(mask, d, np.inf).ravel()
    at = int(np.argmin(flat))
    best = float(flat[at])
    if not best <= R * (1.0 + 1e-12):
        return math.inf, None, None
    pos = np.unravel_index(at, d.shape)
    px = tuple(int(p + b[0]) for p, b in zip(pos, box))
    py = tuple(int(c[pos]) for c in coords)
    return best, px, py


def _root(v, metric):
    return math.sqrt(v) if metric == "euclidean" and math.isfinite(v) else v


def _start(X, Y, metric, pitch):
    """An upper bound of the measure between ``X`` and ``Y``: from one pixel centre of
    ``X`` to the nearest pixel centre of ``Y``."""
    first = np.ceil(X.starts - 0.5)
    ok = first < np.ceil(X.ends - 0.5)
    if not ok.any():
        return None
    j = int(np.argmax(ok))
    p = np.empty(X.ndim)
    p[:X.nlead] = X.rows().reshape(len(X), X.nlead)[j] + 0.5
    p[X.nlead] = first[j] + 0.5
    e, _ = _point_one(Y, p, "pixel")
    if not math.isfinite(e):
        return None
    if metric == "euclidean":
        return e * e * (1.0 + 1e-9) + 1e-12
    return e * (math.sqrt(X.ndim) if metric == "cityblock" else 1.0) * (1.0 + 1e-9) + 1e-12


def _min_one(X, Y, metric):
    if X.ndim != Y.ndim or X.quantum != Y.quantum or X.frame != Y.frame:
        raise ValueError("min_distance needs two regions on the same frame and lattice")
    if not (len(X) and len(Y)):
        return math.inf, None, None
    pitch = np.asarray(X.frame.pitch, np.float64)
    R = _start(X, Y, metric, pitch)
    if R is None:
        return math.inf, None, None
    bx = np.array(_pixel_box(X), np.int64).T
    by = np.array(_pixel_box(Y), np.int64).T
    v, px, py = _pair(X, Y, bx, by, R, metric, pitch)
    return _root(v, metric), px, py


def min_distance(X, Y, metric="euclidean", *, return_points=False, family=None):
    """Shortest distance between the pixel centres of two regions (a pixel belongs to a
    region when its centre does, as in :func:`distance_transform`), in physical units:
    HALCON's ``distance_rr_min``.  Regions that share a pixel give 0; a region with no
    pixel centre gives ``inf``.

    ``return_points=True`` also returns the two pixels, as pixel coordinates (row numbers
    and the last-axis pixel number, as in ``to_dense``), or ``None`` when there are none;
    of several closest pairs it gives the first pixel of ``X`` in row order.  Only the part
    of the two regions' boxes within an upper bound of the answer of each other is
    transformed (for two small regions far apart that is still the box holding both).
    Families: ``family="each"`` pairs element ``i`` with element
    ``i`` (equal counts) or every element with one region ``Y``; ``"union"`` merges first."""
    _check(metric, "outside", "ignore")
    fx, fy = FM.is_family(X), FM.is_family(Y)
    if fx or fy:
        FM.check_mode(family)
        if family is None:
            FM.refuse("min_distance")
        if family == "union":
            X = FM.union_all(X) if fx else X
            Y = FM.union_all(Y) if fy else Y
        else:
            if not fx or (fy and X.count() != Y.count()):
                raise ValueError("min_distance with family='each' needs a family and either "
                                 "a family of equal count or one region")
            res = [_min_one(a, b, metric) for a, b in zip(X, Y if fy else [Y] * X.count())]
            d = np.array([r[0] for r in res], np.float64)
            return (d, [(r[1], r[2]) for r in res]) if return_points else d
    if not (isinstance(X, RunSet) and isinstance(Y, RunSet)):
        raise TypeError("min_distance takes two RunSets")
    d, px, py = _min_one(X, Y, metric)
    return (d, px, py) if return_points else d


def nearest_element(F, metric="euclidean"):
    """For every element of a family, the shortest distance (as :func:`min_distance`) to
    any other element and which one: ``{"distance": array, "index": array}``.  Of several
    elements at the same distance the lowest index is given; an element with no pixel
    centre, or with no other element to measure to, gets ``inf`` and ``-1``.

    Each element is measured only against the elements whose boxes can still be closer
    than the best found so far, nearest boxes first, each in a box no wider than that
    best, so the cost follows the neighbourhood of each element rather than the family."""
    _check(metric, "outside", "ignore")
    if not FM.is_family(F):
        raise TypeError("nearest_element takes a RunFamily")
    els = list(F)
    n = len(els)
    dist = np.full(n, np.inf)
    index = np.full(n, -1, np.int64)
    if n < 2:
        return {"distance": dist, "index": index}
    pitch = np.asarray(F.frame.pitch, np.float64)
    nd = F.ndim
    has = np.array([bool(len(r)) and bool(np.any(np.ceil(r.starts - 0.5)
                                                  < np.ceil(r.ends - 0.5))) for r in els])
    LO = np.zeros((n, nd), np.int64)
    HI = np.zeros((n, nd), np.int64)
    for i, r in enumerate(els):
        if has[i]:
            b = np.array(_pixel_box(r), np.int64)
            LO[i], HI[i] = b[:, 0], b[:, 1]
    for i in range(n):
        if not has[i]:
            continue
        lb = _lower(_gaps(LO[i], HI[i], LO, HI), pitch, metric)
        lb[i] = np.inf
        lb[~has] = np.inf
        order = np.lexsort((np.arange(n), lb))
        best, who = math.inf, -1
        bx = np.stack([LO[i], HI[i]])
        for j in order:
            j = int(j)
            if not math.isfinite(lb[j]):
                break
            if best < math.inf and lb[j] > best * (1.0 + 1e-9) + 1e-12:
                break
            R = best if best < math.inf else _start(els[i], els[j], metric, pitch)
            if R is None:
                continue
            v, _, _ = _pair(els[i], els[j], bx, np.stack([LO[j], HI[j]]), R, metric, pitch)
            if v < best or (v == best and j < who):
                best, who = v, j
        dist[i] = _root(best, metric)
        index[i] = who
    return {"distance": dist, "index": index}
