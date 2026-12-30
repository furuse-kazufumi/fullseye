# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Region operations built on runs: boundaries, holes, clipping, selection by point or by
border, run-length filtering and statistics, exact boundary measure and moments, and
partition into cells (fixed or cut where the region is thinnest).

Every operation takes a single region (:class:`~realrun.runset.RunSet`) or, where it says
so, a family with ``family="each"`` / ``family="union"`` (the type rules of
:mod:`realrun.family`).  Results are exact on the quantum lattice: nothing is rasterised.
Coordinates are run coordinates (a leading row ``c`` is the band ``[c, c + 1)``, the last
axis is real), as for :func:`realrun.family.bbox` and :func:`realrun.family.centroid`.

Kinds (see the family module): :func:`boundary`, :func:`gradient`, :func:`fill_up`,
:func:`fill_up_shape`, :func:`clip`, :func:`rectangle`, :func:`select_runs` keep the
family with ``family="each"``; :func:`holes`, :func:`partition` and :func:`partition_dynamic` split
one region into a family; :func:`select_point`, :func:`select_shape_std` and
:func:`clear_border` restructure a family;
:func:`contains`, :func:`run_stats` (with :func:`run_lengths` and
:func:`runlength_distribution`), :func:`boundary_measure` and :func:`moments` are
features (one value, or one per element with ``family="each"``).
"""
from __future__ import annotations

import numpy as np

from . import family as FM
from . import se as S
from .morph import dilate, erode
from .runset import (RunSet, _to_units, _units_per_pixel, difference, symmetric_difference,
                     translate, union)


def _dispatch(X, family, name):
    """``(X, each)`` as in morph: a family needs ``family=``; ``"union"`` merges first."""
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


def _unit_cross(ndim):
    return S.cross((1,) * ndim)


# ------------------------------------------------------------------- boundaries ---
def boundary(X, kind="inner", se=None, *, border="ignore", family=None, native="auto"):
    """Boundary of a region.

    ``kind="inner"``: ``X - erode(X, se)`` (the part of ``X`` within reach of the
    outside); ``kind="outer"``: ``dilate(X, se) - X`` (clipped to the extent).  The default
    element is the unit cross, so on pixel sets the inner boundary is the pixels with a
    4- (6-) neighbour outside ``X``, an 8- (26-) connected contour.  ``border`` is the
    erosion's border rule: with the default ``"ignore"`` a pixel on the extent's edge is
    not boundary just because the extent ends there; ``"background"`` makes it boundary."""
    if kind not in ("inner", "outer"):
        raise ValueError("kind must be 'inner' or 'outer', got %r" % (kind,))
    X, each = _dispatch(X, family, "boundary")
    fam = "each" if each else None
    se = _unit_cross(X.ndim) if se is None else se
    if kind == "inner":
        return difference(X, erode(X, se, border=border, family=fam, native=native), family=fam,
                          native=native)
    return difference(dilate(X, se, family=fam, native=native), X, family=fam, native=native)


def gradient(X, se=None, *, border="ignore", family=None, native="auto"):
    """Morphological gradient ``dilate(X, se) - erode(X, se)`` (default: unit cross)."""
    X, each = _dispatch(X, family, "gradient")
    fam = "each" if each else None
    se = _unit_cross(X.ndim) if se is None else se
    return difference(dilate(X, se, family=fam, native=native),
                      erode(X, se, border=border, family=fam, native=native), family=fam,
                      native=native)


# ------------------------------------------------------------------------ holes ---
def _dual(ndim, connectivity):
    k = FM._conn_k(ndim - 1, connectivity)
    return ndim if k == 1 else 1


def _squeeze_rows(X):
    """``X`` with every gap of empty rows along each leading axis shortened to one row,
    and the maps ``[(old, new), ...]`` of the occupied coordinates per axis (``None`` when
    nothing moved).  An empty hyperplane of the box separates the same parts and touches
    the box's border whether it is one row or many, and a 3 x 3 neighbourhood never sees
    past it, so holes and the skeleton are the same on the squeezed set."""
    R = X.rows()
    newR = np.empty_like(R)
    maps = []
    moved = False
    for a in range(R.shape[1]):
        u = np.unique(R[:, a])
        nu = u.copy()
        if len(u) > 1:
            nu[1:] = u[0] + np.cumsum(np.minimum(np.diff(u), 2))
        moved |= not np.array_equal(u, nu)
        newR[:, a] = nu[np.searchsorted(u, R[:, a])]
        maps.append((u, nu))
    if not moved:
        return X, None
    Y = RunSet.from_rows(newR, X.starts, X.ends, ndim=X.ndim, frame=X.frame,
                         quantum=X.quantum)
    return Y, maps


def _unsqueeze_coords(C, maps):
    """Leading coordinates on the squeezed set back to the original ones (they all lie
    on occupied rows)."""
    out = np.empty_like(C)
    for a, (u, nu) in enumerate(maps):
        k = np.searchsorted(nu, C[:, a])
        out[:, a] = u[k]
    return out


def _unsqueeze(Z, maps, like):
    """A RunSet or RunFamily on the squeezed set back on the original rows."""
    if maps is None:
        return Z
    if FM.is_family(Z):
        return FM._build(FM._Meta(like.ndim, like.frame, like.quantum, None),
                         FM.count(Z), Z.elem, _unsqueeze_coords(Z.coords, maps),
                         Z.ustarts, Z.uends)
    if not len(Z):
        return Z
    return RunSet.from_rows(_unsqueeze_coords(Z.rows(), maps), Z.starts, Z.ends,
                            ndim=Z.ndim, frame=Z.frame, quantum=Z.quantum)


def _padded_box(X):
    """The bounding box grown by one pixel on every side (last axis to whole pixels)."""
    bb = X.bbox()
    lead = [(int(lo) - 1, int(hi) + 1) for lo, hi in bb[:-1]]
    x0, x1 = bb[-1]
    return tuple(lead) + ((float(np.floor(x0)) - 1.0, float(np.ceil(x1)) + 1.0),)


def holes(X, connectivity=None, native="auto"):
    """Holes of a region as a family: the components of the background that do not reach
    the outside.  ``connectivity`` is the region's (default 8 in 2-D, 26 in 3-D); the
    background uses the dual one (4 with 8, 8 with 4; 6 with 26 or 18, 26 with 6).  In
    3-D the holes are the enclosed cavities.  The extent plays no part: background that
    leaves the region's bounding box is outside, also where the extent cuts it."""
    if FM.is_family(X):
        raise TypeError("holes takes a single region (it splits it into a family)")
    if not isinstance(X, RunSet):
        raise TypeError("holes takes a RunSet")
    if not len(X):
        return FM.RunFamily.empty(0, X.ndim, extent=X.extent, frame=X.frame,
                                  quantum=X.quantum)
    Xs, maps = _squeeze_rows(X.with_extent(None))
    out = _holes_squeezed(Xs, connectivity, native)
    return _unsqueeze(out, maps, X).with_extent(X.extent)


def _holes_squeezed(Xs, connectivity, native):
    """Holes of a non-empty region whose empty rows are already squeezed (no extent)."""
    box = _padded_box(Xs)
    Y = Xs.with_extent(box)
    bg = FM.connection(Y.complement(), _dual_conn(Xs.ndim, connectivity), native=native)
    lo, hi = FM.bbox(bg, family="each")
    blo = np.array([b[0] for b in box], np.float64)
    bhi = np.array([b[1] for b in box], np.float64)
    outer = np.any((lo <= blo) | (hi >= bhi), axis=1)
    return FM.select(bg, ~outer).with_extent(None)


def _fill_selected(X, connectivity, native, pick=None):
    """``X`` with its holes filled, on the squeezed rows so that a region whose parts
    lie far apart never needs a row table over the whole gap; ``pick`` maps the holes
    (on the original rows) to the boolean mask of the ones to fill."""
    if not len(X):
        return X
    Xs, maps = _squeeze_rows(X.with_extent(None))
    H = _holes_squeezed(Xs, connectivity, native)
    if pick is not None and FM.count(H):
        H = FM.select(H, pick(_unsqueeze(H, maps, X)))
    if not FM.count(H):
        return X
    Z = union(Xs, FM.union_all(H, native), native=native)
    return _unsqueeze(Z, maps, X).with_extent(X.extent)


def _dual_conn(ndim, connectivity):
    """The background connectivity, in the form :func:`connection` takes."""
    k = _dual(ndim, connectivity)
    table = {2: {1: 4, 2: 8}, 3: {1: 6, 3: 26}}
    return table[ndim][k] if ndim in table else k


def fill_up(X, connectivity=None, *, family=None, native="auto"):
    """Region with its holes filled (see :func:`holes`)."""
    X, each = _dispatch(X, family, "fill_up")
    if each:
        return FM.RunFamily.from_runsets([fill_up(r, connectivity, native=native)
                                          for r in X], ndim=X.ndim, extent=X.extent,
                                         frame=X.frame, quantum=X.quantum)
    return _fill_selected(X, connectivity, native)


def fill_up_shape(X, feature, lo, hi, connectivity=None, *, family=None, native="auto"):
    """Region with the holes whose ``feature`` (a :func:`realrun.family.features` name,
    e.g. ``"area"``) lies in ``[lo, hi]`` filled."""
    X, each = _dispatch(X, family, "fill_up_shape")
    if each:
        return FM.RunFamily.from_runsets(
            [fill_up_shape(r, feature, lo, hi, connectivity, native=native) for r in X],
            ndim=X.ndim, extent=X.extent, frame=X.frame, quantum=X.quantum)
    if lo > hi:
        raise ValueError("select_shape: lo > hi (%r > %r)" % (lo, hi))

    def pick(Hu):
        v = FM._feature_values(Hu, feature)
        return (v >= lo) & (v <= hi)
    return _fill_selected(X, connectivity, native, pick)


# ------------------------------------------------------------- clip and boxes ---
def clip(X, box, *, family=None):
    """Part of the region inside ``box`` (one ``(lo, hi)`` pair per axis in run
    coordinates; leading bounds integers, the last pair real).  The extent is kept."""
    X, _ = _dispatch(X, family, "clip")
    return X.with_extent(box).with_extent(X.extent)


def rectangle(X, *, family=None):
    """Smallest axis-parallel box holding the region, as a region (empty stays empty)."""
    X, each = _dispatch(X, family, "rectangle")
    if each:
        return FM.RunFamily.from_runsets([rectangle(r) for r in X], ndim=X.ndim,
                                         extent=X.extent, frame=X.frame, quantum=X.quantum)
    if not len(X):
        return X
    return RunSet.full(X.bbox(), frame=X.frame, quantum=X.quantum).with_extent(X.extent)


# ------------------------------------------------------------------ point tests ---
def _hits(coords, s, e, q, point, ndim):
    p = tuple(point)
    if len(p) != ndim:
        raise ValueError("point needs %d coordinates" % ndim)
    ok = np.ones(len(s), bool)
    for a in range(ndim - 1):
        ok &= coords[:, a] == int(np.floor(p[a]))
    x = float(p[-1])
    return ok & (s * q <= x) & (x < e * q)


def contains(X, point, *, family=None):
    """True when ``point`` (run coordinates) lies in the region: its row is
    ``floor(point[:-1])`` and ``start <= x < end`` there.  ``family="each"``: one bool per
    element."""
    X, each = _dispatch(X, family, "contains")
    if each:
        hit = _hits(X.coords, X.ustarts, X.uends, X.quantum, point, X.ndim)
        out = np.zeros(X.count(), bool)
        out[X.elem[hit]] = True
        return out
    return bool(np.any(_hits(X.rows(), X.ustarts, X.uends, X.quantum, point, X.ndim)))


def select_point(F, point):
    """Elements of a family that contain ``point`` (order kept)."""
    if not FM.is_family(F):
        raise TypeError("select_point takes a region family")
    return FM.select(F, contains(F, point, family="each"))


def _touches_border(F):
    if F.extent is None:
        raise ValueError("clear_border needs an extent")
    lo, hi = FM.bbox(F, family="each")
    elo = np.array([b[0] for b in F.extent], np.float64)
    ehi = np.array([b[1] for b in F.extent], np.float64)
    return np.any((lo <= elo) | (hi >= ehi), axis=1)


def clear_border(X, connectivity=None, native="auto"):
    """Without what touches the extent's edge.  A family: the elements that do not touch
    it (order kept).  A single region: the union of its components (``connectivity``)
    that do not touch it."""
    if FM.is_family(X):
        return FM.select(X, ~_touches_border(X))
    C = FM.connection(X, connectivity, native=native)
    keep = FM.select(C, ~_touches_border(C))
    if not FM.count(keep):
        return RunSet.empty(X.ndim, extent=X.extent, frame=X.frame, quantum=X.quantum)
    return FM.union_all(keep, native)


# ------------------------------------------------------------------- run lengths ---
def select_runs(X, lo=0.0, hi=np.inf, *, family=None):
    """Only the runs whose length (run coordinates along the last axis) lies in
    ``[lo, hi]``; the others are removed (HALCON's eliminate_runs keeps the complement
    of the two tails in the same way)."""
    if lo > hi:
        raise ValueError("select_runs: lo > hi (%r > %r)" % (lo, hi))
    X, each = _dispatch(X, family, "select_runs")
    ln = (X.uends - X.ustarts) * X.quantum
    keep = (ln >= lo) & (ln <= hi)
    if each:
        return FM._build(FM._meta(X), X.count(), X.elem[keep], X.coords[keep],
                         X.ustarts[keep], X.uends[keep])
    return X._like(X.keys[keep], X.ustarts[keep], X.uends[keep], X.space, normalized=True)


def run_stats(X, *, family=None):
    """Run-length statistics: ``runs``, ``rows`` (rows holding runs), ``mean_length``,
    ``min_length``, ``max_length`` (run coordinates), ``runs_per_row`` and ``k_factor``
    (runs over the square root of the summed length).  ``family="each"``: arrays."""
    X, each = _dispatch(X, family, "run_stats")
    F = X if each else FM.family_of(X)
    m = F.count()
    ln = (F.uends - F.ustarts) * F.quantum
    el = F.elem
    runs = np.bincount(el, minlength=m).astype(np.float64)
    tot = np.bincount(el, ln, minlength=m)
    rows = np.zeros(m)
    if len(el):
        newrow = np.ones(len(el), bool)
        same = (el[1:] == el[:-1]) & np.all(F.coords[1:] == F.coords[:-1], axis=1)
        newrow[1:] = ~same
        rows = np.bincount(el[newrow], minlength=m).astype(np.float64)
    mn = np.full(m, np.nan)
    mx = np.full(m, np.nan)
    ne = runs > 0
    if ne.any():
        idx = F.elem_ptr[:-1][ne]
        mn[ne] = np.minimum.reduceat(ln, idx)
        mx[ne] = np.maximum.reduceat(ln, idx)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = {"runs": runs, "rows": rows, "mean_length": np.where(ne, tot / runs, np.nan),
               "min_length": mn, "max_length": mx,
               "runs_per_row": np.where(ne, runs / rows, np.nan),
               "k_factor": np.where(ne, runs / np.sqrt(tot), np.nan)}
    if each:
        return out
    return {k: float(v[0]) for k, v in out.items()}


def _lengths(F, gaps):
    """``(element, length)`` of every run (or of every gap between two runs of one row),
    in run coordinates, from a family's sorted runs."""
    el = F.elem
    if not gaps:
        return el, (F.uends - F.ustarts) * F.quantum
    if len(el) < 2:
        return el[:0], np.zeros(0)
    same = (el[1:] == el[:-1]) & np.all(F.coords[1:] == F.coords[:-1], axis=1)
    return el[1:][same], (F.ustarts[1:][same] - F.uends[:-1][same]) * F.quantum


def run_lengths(X, *, gaps=False, family=None):
    """Lengths of the runs along the last axis (``gaps=True``: of the gaps between two
    runs of the same row; the space before the first and after the last run of a row is
    not a gap), in run coordinates and in row order.  Real endpoints give real lengths.
    ``family="each"``: a list with one array per element.

    On 2-D pixel regions the mean and variance of these lengths are those of the old
    ``r2_runlength_features`` and ``r3_runlength_distribution``.  In 3-D they differ: the
    old operators flatten ``(z, y, x)`` to ``(z, y*x)`` and so join the runs of adjacent
    rows, while these count each row on its own (a full 2x3x4 box: old mean 12, here 4)."""
    X, each = _dispatch(X, family, "run_lengths")
    F = X if each else FM.family_of(X)
    el, ln = _lengths(F, gaps)
    if not each:
        return ln
    cut = np.searchsorted(el, np.arange(1, F.count()))
    return np.split(ln, cut)


def runlength_distribution(X, edges, *, gaps=False, family=None):
    """Histogram of :func:`run_lengths` over the increasing bin ``edges`` (as
    :func:`numpy.histogram`: ``[e_i, e_{i+1})`` with the last bin closed; lengths outside
    are not counted).  Real-endpoint lengths fall between whole-pixel edges, so pick the
    edges for the lengths you expect, e.g. ``np.arange(0, 33) + 0.5``.
    ``family="each"``: one row per element."""
    e = np.asarray(edges, np.float64).reshape(-1)
    if len(e) < 2 or not np.all(np.isfinite(e)) or np.any(np.diff(e) <= 0):
        raise ValueError("edges must be at least two increasing finite numbers")
    X, each = _dispatch(X, family, "runlength_distribution")
    F = X if each else FM.family_of(X)
    el, ln = _lengths(F, gaps)
    nb = len(e) - 1
    b = np.searchsorted(e, ln, side="right") - 1
    b[ln == e[-1]] = nb - 1
    ok = (b >= 0) & (b < nb)
    h = np.bincount(el[ok] * nb + b[ok], minlength=F.count() * nb).reshape(F.count(), nb)
    return h if each else h[0]


# ------------------------------------------------------------- exact measures ---
def boundary_measure(X, *, family=None, native="auto"):
    """Exact measure of the region's boundary (perimeter in 2-D, surface area in 3-D):
    the region is the union of its run boxes, so the boundary is the faces where coverage
    changes.  Faces across leading axis ``a`` come from ``X ^ translate(X, e_a)``, faces
    across the last axis are the two ends of every run.  Pitches are applied (physical
    units).  This is the length of the staircase outline, not of a smoothed contour."""
    X, each = _dispatch(X, family, "boundary_measure")
    fam = "each" if each else None
    U = X.with_extent(None)
    pitch = U.frame.pitch
    nruns = U.run_counts() if each else len(U)
    total = 2.0 * np.asarray(nruns, np.float64) * float(np.prod(pitch[:-1]))
    for a in range(U.ndim - 1):
        off = tuple(1 if i == a else 0 for i in range(U.ndim))
        d = symmetric_difference(U, translate(U, off, family=fam), family=fam, native=native)
        total = total + np.asarray(FM.area(d, family=fam), np.float64) / pitch[a]
    return total if each else float(total)


def moments(X, *, family=None):
    """Exact first and second moments of the region taken as a solid (each run is the
    box ``row band x [start, end)``): ``area`` (sum of lengths, run coordinates),
    ``center`` (as :func:`realrun.family.centroid`), ``cov`` (``ndim x ndim`` covariance
    in run coordinates), ``radii`` (``2 sqrt`` of the covariance's eigenvalues, largest
    first: the semi-axes of the ellipse / ellipsoid with the same second moments) and,
    in 2-D, ``angle``: the major axis against the last axis, counter-clockwise with the
    first axis pointing down, in ``(-pi/2, pi/2]`` (HALCON's orientation convention).
    Coincident or nearly coincident eigenvalues can give a sampling-dependent angle.
    固有値が等しいか近い場合、画素化や丸めで角度が変わる。
    Empty regions get NaN.  ``family="each"``: arrays with a leading element axis."""
    X, each = _dispatch(X, family, "moments")
    F = X if each else FM.family_of(X)
    m, nd, nl = F.count(), F.ndim, F.nlead
    q = F.quantum
    el = F.elem
    if len(el):
        ref_c = F.coords.min(axis=0)
        ref_x = int(F.ustarts.min())
    else:
        ref_c, ref_x = np.zeros(nl, np.int64), 0
    c = (F.coords - ref_c).astype(np.float64) if nl else np.zeros((len(el), 0))
    s = (F.ustarts - ref_x).astype(np.float64) * q
    e = (F.uends - ref_x).astype(np.float64) * q
    L = e - s
    mean = np.zeros((len(el), nd))
    mean[:, :nl] = c + 0.5
    mean[:, nl] = (s + e) / 2.0
    A = np.bincount(el, L, minlength=m)
    S1 = np.stack([np.bincount(el, L * mean[:, i], minlength=m) for i in range(nd)], 1)
    S2 = np.zeros((m, nd, nd))
    for i in range(nd):
        for j in range(i, nd):
            if i == j and i < nl:
                v = c[:, i] ** 2 + c[:, i] + 1.0 / 3.0
            elif i == j:
                v = (s * s + s * e + e * e) / 3.0
            else:
                v = mean[:, i] * mean[:, j]
            S2[:, i, j] = S2[:, j, i] = np.bincount(el, L * v, minlength=m)
    with np.errstate(invalid="ignore", divide="ignore"):
        mu = S1 / A[:, None]
        cov = S2 / A[:, None, None] - mu[:, :, None] * mu[:, None, :]
    ne = A > 0
    radii = np.full((m, nd), np.nan)
    angle = np.full(m, np.nan)
    if ne.any():
        w, v = np.linalg.eigh(cov[ne])
        radii[ne] = 2.0 * np.sqrt(np.maximum(w[:, ::-1], 0.0))
        if nd == 2:
            major = v[:, :, -1]                  # (row, x) components of the major axis
            ang = np.arctan2(-major[:, 0], major[:, 1])
            ang = np.where(ang <= -np.pi / 2, ang + np.pi, ang)
            ang = np.where(ang > np.pi / 2, ang - np.pi, ang)
            angle[ne] = ang
    center = mu.copy()
    center[:, :nl] += ref_c
    center[:, nl] += ref_x * q
    center[~ne] = np.nan
    cov[~ne] = np.nan
    out = {"area": A, "center": center, "cov": cov, "radii": radii}
    if nd == 2:
        out["angle"] = angle
    if each:
        return out
    return {k: v[0] for k, v in out.items()}


# --------------------------------------------------------------------- partition ---
def partition(X, size):
    """Region cut into cells of ``size`` (one cell size per axis: leading sizes positive
    integers, the last a positive real on the quantum lattice), laid from the region's
    bounding-box corner.  Returns the non-empty cells as a family, in row-major cell
    order.  The cells are disjoint and their union is ``X``."""
    if FM.is_family(X):
        raise TypeError("partition takes a single region (it splits it into a family)")
    size = tuple(size)
    if len(size) != X.ndim:
        raise ValueError("size needs %d entries" % X.ndim)
    meta = FM._meta(X)
    if not len(X):
        return FM.RunFamily.empty(0, X.ndim, extent=X.extent, frame=X.frame,
                                  quantum=X.quantum)
    lead = []
    for v in size[:-1]:
        if float(v) != int(v) or int(v) < 1:
            raise ValueError("leading cell sizes must be positive integers, got %r" % (v,))
        lead.append(int(v))
    w = int(_to_units([size[-1]], X.quantum, "cell size")[0])
    if w <= 0 or w * X.quantum != float(size[-1]):
        raise ValueError("the last cell size must be positive and on the quantum lattice")
    coords = X.rows()
    s, e = X.ustarts, X.uends
    x0 = int(s.min())
    k0 = (s - x0) // w
    k1 = (e - x0 - 1) // w
    cnt = (k1 - k0 + 1).astype(np.int64)
    idx = np.repeat(np.arange(len(s)), cnt)
    k = np.repeat(k0, cnt) + FM._ranges(np.zeros(len(s), np.int64), cnt)
    ps = np.maximum(s[idx], x0 + k * w)
    pe = np.minimum(e[idx], x0 + (k + 1) * w)
    pc = coords[idx]
    lo = coords.min(axis=0)
    blk = (pc - lo) // np.asarray(lead, np.int64) if X.nlead else np.zeros((len(idx), 0),
                                                                           np.int64)
    cell = np.concatenate([blk, k[:, None]], axis=1)
    lin = np.zeros(len(idx), np.int64)
    for a in range(cell.shape[1]):     # row-major cell index; it fits in int64 because
        lin = lin * (int(cell[:, a].max()) + 1) + cell[:, a]     # each axis is a span
    uniq, elem = np.unique(lin, return_inverse=True)
    elem = elem.reshape(-1)
    order = np.lexsort(tuple(ps for _ in (0,)) + tuple(pc[:, a] for a in
                       reversed(range(X.nlead))) + (elem,))
    return FM._build(meta, len(uniq), elem[order], pc[order], ps[order], pe[order])


def partition_dynamic(X, distance, percent):
    """Region cut across the last axis into parts about ``distance`` wide, each cut put
    where the region is thinnest.  The cut after a part starting at ``x`` lies in
    ``[x + distance * (1 - percent / 100), x + distance * (1 + percent / 100)]`` on the
    quantum lattice, at the position that cuts the fewest runs (ties: nearest ``x +
    distance``, then left); the last part takes the rest once it is no wider than the
    window's far end.  Cuts fall on real positions, so a cut through a run splits it
    exactly.  Returns the non-empty parts as a family, left to right; they are disjoint
    and their union is ``X``."""
    if FM.is_family(X):
        raise TypeError("partition_dynamic takes a single region (it splits it into a "
                        "family)")
    p = float(percent)
    if not 0.0 <= p <= 100.0:
        raise ValueError("percent must lie in [0, 100], got %r" % (percent,))
    d = float(_to_units([distance], X.quantum, "distance")[0])
    if not d > 0:
        raise ValueError("distance must be positive, got %r" % (distance,))
    meta = FM._meta(X)
    if not len(X):
        return FM.RunFamily.empty(0, X.ndim, extent=X.extent, frame=X.frame,
                                  quantum=X.quantum)
    s, e = X.ustarts, X.uends
    x0, x1 = int(s.min()), int(e.max())
    P, inv = np.unique(np.concatenate([s, e]), return_inverse=True)
    n = len(s)
    ns = np.bincount(inv[:n], minlength=len(P))
    ne = np.bincount(inv[n:], minlength=len(P))
    cov = np.cumsum(ns - ne)              # runs covering [P[i], P[i + 1])
    at = cov - ns                         # runs cut at the event point P[i]
    lo_off = distance * (1.0 - p / 100.0) / X.quantum
    hi_off = distance * (1.0 + p / 100.0) / X.quantum
    cuts = [x0]
    cur = x0
    while x1 - cur > hi_off:
        wlo = max(int(np.ceil(cur + lo_off)), cur + 1)
        whi = max(int(np.floor(cur + hi_off)), wlo)
        target = cur + d
        i0 = max(int(np.searchsorted(P, wlo, "right")) - 1, 0)
        i1 = int(np.searchsorted(P, whi, "right"))
        best = None
        for i in range(i0, i1):
            if wlo <= P[i] <= whi:
                c = (int(at[i]), abs(P[i] - target), int(P[i]))
                if best is None or c < best:
                    best = c
            a = max(int(P[i]) + 1, wlo)
            b = min(int(P[i + 1]) - 1, whi) if i + 1 < len(P) else whi
            if a <= b:
                x = min(max(int(round(target)), a), b)
                c = (int(cov[i]), abs(x - target), x)
                if best is None or c < best:
                    best = c
        cur = best[2] if best is not None else wlo
        cuts.append(cur)
    cuts.append(x1)
    cuts = np.asarray(cuts, np.int64)
    k0 = np.searchsorted(cuts, s, "right") - 1
    k1 = np.searchsorted(cuts, e, "left") - 1
    cnt = (k1 - k0 + 1).astype(np.int64)
    idx = np.repeat(np.arange(n), cnt)
    k = np.repeat(k0, cnt) + FM._ranges(np.zeros(n, np.int64), cnt)
    ps = np.maximum(s[idx], cuts[k])
    pe = np.minimum(e[idx], cuts[k + 1])
    pc = X.rows()[idx]
    uniq, elem = np.unique(k, return_inverse=True)
    elem = elem.reshape(-1)
    order = np.lexsort((ps,) + tuple(pc[:, a] for a in reversed(range(X.nlead))) +
                       (elem,))
    return FM._build(meta, len(uniq), elem[order], pc[order], ps[order], pe[order])


def select_shape_std(F, shape, percent=0.0):
    """Elements of a family picked by a standard shape test (order kept).
    ``"max_area"``: the element with the largest area (the first on a tie; ``percent``
    unused).  ``"rectangle1"``: the elements whose area is at least ``percent`` % of
    their bounding box.  ``"rectangle2"`` (2-D): the same against the smallest rotated
    rectangle (:func:`realrun.hull.smallest_rectangle2`).  Empty elements are never
    picked."""
    if not FM.is_family(F):
        raise TypeError("select_shape_std takes a region family")
    p = float(percent)
    if not 0.0 <= p <= 100.0:
        raise ValueError("percent must lie in [0, 100], got %r" % (percent,))
    a = np.asarray(FM.area(F, family="each"), np.float64)
    if shape == "max_area":
        if not len(a) or not np.any(a > 0):
            return FM.select(F, np.zeros(0, np.int64))
        return FM.select(F, [int(np.argmax(a))])
    if shape == "rectangle1":
        lo, hi = FM.bbox(F, family="each")
        ref = np.prod(hi - lo, axis=1)
    elif shape == "rectangle2":
        from .hull import smallest_rectangle2
        if F.ndim != 2:
            raise ValueError("rectangle2 is defined for 2-D regions only")
        ref = np.array([4.0 * r["half_lengths"][0] * r["half_lengths"][1] for r in
                        smallest_rectangle2(F, family="each")])
    else:
        raise ValueError("shape must be 'max_area', 'rectangle1' or 'rectangle2', got %r"
                         % (shape,))
    with np.errstate(invalid="ignore", divide="ignore"):
        ok = (a > 0) & (a * 100.0 >= p * ref * (1 - 1e-12))
    return FM.select(F, ok)


# ------------------------------------------------------------- topology / maps ---
def euler_number(X, connectivity=None, native="auto"):
    """Euler number.  2-D: components (``connectivity``, default 8) minus holes
    (background with the dual connectivity).  3-D: components minus tunnels plus
    cavities, for 26 (default) or 6; 18 has no matching cell complex and is refused.

    In 3-D the region is the solid of :func:`moments`: with 26 the union of the closed
    boxes ``[row, row + 1] x [start, end]`` (touching corners join), with 6 its interior
    (only shared faces join).  The count runs over the cells of the row grid, one sweep
    per cell along the last axis, so it holds for any lattice endpoints."""
    if FM.is_family(X):
        raise TypeError("euler_number takes a single region")
    if X.ndim == 3:
        k = FM._conn_k(2, connectivity)
        if k == 2:
            raise ValueError("euler_number in 3-D takes connectivity 26 or 6")
        return _euler_cells(X, closed=(k == 3))
    if X.ndim != 2:
        raise ValueError("euler_number is defined here for 2-D and 3-D regions only")
    return FM.count(FM.connection(X, connectivity, native=native)) - FM.count(
        holes(X, connectivity, native))


def _euler_cells(X, closed):
    """Euler characteristic of the solid of ``X`` (closed union of the run boxes, or its
    interior) from the cells of the leading grid.  A leading cell of dimension ``d``
    carries the fibre along the last axis: the union of the runs of the rows whose box
    holds the cell (closed), or the interior of their intersection (open).  Then
    ``chi = sum (-1)^d m`` with ``m`` the fibre's intervals (closed), and
    ``chi = (-1)^(n+1) sum (-1)^d m`` (open, by duality on the open n-manifold)."""
    import itertools
    if not len(X):
        return 0
    L = X.nlead
    rows = X.rows().astype(np.int64)
    s = X.ustarts.astype(np.int64)
    e = X.uends.astype(np.int64)
    offs = np.array(list(itertools.product(range(3), repeat=L)), np.int64)   # (3^L, L)
    sign = np.where((offs % 2 == 1).sum(axis=1) % 2 == 1, -1, 1).astype(np.int64)
    c = 2 * (rows - rows.min(axis=0))[:, None, :] + offs[None, :, :]        # (n, 3^L, L)
    span = 2 * (rows.max(axis=0) - rows.min(axis=0)) + 3
    cell = np.zeros(c.shape[:2], np.int64)
    for a in range(L):
        cell = cell * int(span[a]) + c[:, :, a]
    cell = cell.reshape(-1)
    sg = np.broadcast_to(sign, c.shape[:2]).reshape(-1)
    m = len(cell)
    ecell = np.concatenate([cell, cell])
    ex = np.concatenate([np.repeat(s, len(offs)), np.repeat(e, len(offs))])
    ed = np.concatenate([np.ones(m, np.int64), -np.ones(m, np.int64)])
    esg = np.concatenate([sg, sg])
    order = np.lexsort((ex, ecell))
    ecell, ex, ed, esg = ecell[order], ex[order], ed[order], esg[order]
    last = np.r_[(ecell[1:] != ecell[:-1]) | (ex[1:] != ex[:-1]), True]
    net = np.cumsum(ed)                       # every cell nets to 0: a per-cell count
    after = net[last]
    gstart = np.r_[0, np.flatnonzero(last)[:-1] + 1]
    before = net[gstart] - ed[gstart]
    gsg = esg[last]
    if closed:
        new = (before == 0) & (after > 0)
        return int(np.sum(gsg[new]))
    need = np.left_shift(1, L - (np.abs(offs) % 2 == 1).sum(axis=1))
    gneed = np.broadcast_to(need, c.shape[:2]).reshape(-1)
    gneed = np.concatenate([gneed, gneed])[order][last]
    new = (before < gneed) & (after == gneed)
    tot = int(np.sum(gsg[new]))
    return tot if (X.ndim + 1) % 2 == 0 else -tot


def mirror(X, axis, center=0.0, *, family=None):
    """Reflection across the plane ``u[axis] = center`` (run coordinates).  On a leading
    axis ``center`` must be an integer or a half-integer (rows stay rows: row ``c`` goes to
    ``2 center - 1 - c``); on the last axis it is real and rounded to the quantum lattice
    once (``[s, e)`` goes to ``[2 center - e, 2 center - s)``).  Exact; clipped to the
    extent."""
    X, each = _dispatch(X, family, "mirror")
    if each:
        return FM.RunFamily.from_runsets([mirror(r, axis, center) for r in X], ndim=X.ndim,
                                         extent=X.extent, frame=X.frame, quantum=X.quantum)
    ax = int(axis)
    if not 0 <= ax < X.ndim:
        raise ValueError("axis must be in 0..%d" % (X.ndim - 1))
    if not len(X):
        return X
    rows = X.rows()
    s, e = X.ustarts, X.uends
    if ax == X.ndim - 1:
        c2 = int(_to_units([2.0 * center], X.quantum, "mirror centre")[0])
        s, e = c2 - e, c2 - s
    else:
        two = 2.0 * float(center)
        if two != int(two):
            raise ValueError("a leading-axis mirror centre must be an integer or a "
                             "half-integer, got %r" % (center,))
        rows = rows.copy()
        rows[:, ax] = int(two) - 1 - rows[:, ax]
    return _from_parts(X, rows, s, e)


def _from_parts(X, rows, s, e):
    """Run set with ``X``'s frame, quantum and extent from rows and lattice endpoints."""
    lo = rows.min(axis=0) if len(rows) else np.zeros(X.nlead, np.int64)
    hi = rows.max(axis=0) + 1 if len(rows) else np.zeros(X.nlead, np.int64)
    from . import _keys as K
    space = K.space_from_bounds(lo, hi)
    keys = K.encode(rows, space)
    return RunSet._finish(X.ndim, keys, s.astype(np.int64), e.astype(np.int64), space,
                          X.frame, X.quantum, X.extent)


def zoom(X, factors, *, family=None):
    """Scaling about the run-coordinate origin.  Leading factors are positive integers
    (each row becomes that many rows); the last-axis factor is a positive real, and the
    scaled endpoints are rounded to the quantum lattice (to the nearest step; exact for a
    power-of-two factor whose steps stay on the lattice).  Clipped to the extent."""
    X, each = _dispatch(X, family, "zoom")
    if each:
        return FM.RunFamily.from_runsets([zoom(r, factors) for r in X], ndim=X.ndim,
                                         extent=X.extent, frame=X.frame, quantum=X.quantum)
    f = tuple(factors)
    if len(f) != X.ndim:
        raise ValueError("factors need %d entries" % X.ndim)
    lead = []
    for v in f[:-1]:
        if float(v) != int(v) or int(v) < 1:
            raise ValueError("leading zoom factors must be positive integers, got %r" % (v,))
        lead.append(int(v))
    fx = float(f[-1])
    if not np.isfinite(fx) or fx <= 0:
        raise ValueError("the last zoom factor must be positive")
    if not len(X):
        return X
    rows = X.rows()
    n = int(np.prod(lead)) if lead else 1
    if n > 1:
        import itertools
        sub = np.array(list(itertools.product(*[range(v) for v in lead])), np.int64)
        rows = (rows[:, None, :] * np.asarray(lead) + sub[None]).reshape(-1, X.nlead)
    s = _to_units(np.repeat(X.starts, n) * fx, X.quantum)
    e = _to_units(np.repeat(X.ends, n) * fx, X.quantum)
    keep = e > s
    return _from_parts(X, rows[keep], s[keep], e[keep])


def transpose(X):
    """Swap the two axes of a 2-D region on pixel boundaries (rows become columns).
    Real endpoints are refused: a column of a real run is not a run of whole rows; snap
    with ``RunSet.snap(rule)`` first."""
    if FM.is_family(X):
        raise TypeError("transpose takes a single region")
    if X.ndim != 2:
        raise ValueError("transpose takes a 2-D region")
    if not X.on_pixel_boundaries():
        raise ValueError("transpose needs endpoints on pixel boundaries; snap first")
    ext = None if X.extent is None else (X.extent[1], X.extent[0])
    if not len(X):
        return RunSet.empty(2, extent=ext, frame=_swap(X.frame), quantum=X.quantum)
    bb = X.bbox()
    box = (bb[0], (int(bb[1][0]), int(bb[1][1])))
    d = X.to_dense(box).T
    Y = RunSet.from_dense(d, frame=_swap(X.frame), quantum=X.quantum, extent=False)
    Y = translate(Y, (box[1][0], box[0][0]))
    return Y if ext is None else Y.with_extent(ext)


def _swap(fr):
    from .runset import Frame
    return Frame(tuple(reversed(fr.pitch)), tuple(reversed(fr.origin)))


# ------------------------------------------------------------------- rank region ---
def _ceil_div(a, b):
    return -((-a) // b)


def rank_region(X, size, k, *, rule="exact", family=None):
    """Points whose window holds at least ``k`` of the region.

    The window of a point ``(row, x)`` is the rows ``row - h .. row + h`` (``size`` gives
    the full height per leading axis, an odd integer ``2h + 1``) times
    ``[x - w/2, x + w/2]`` (``w = size[-1]``, a positive length with ``w/2`` on the
    quantum lattice).  Its content is the region's length inside it summed over the rows
    (the area in run units); ``k > 0`` is a multiple of the quantum.  The content is
    piecewise linear in ``x``, so the result is computed exactly:

    * ``rule="exact"`` (default): the set where the content is at least ``k``, with each
      crossing rounded to the nearest lattice point (halves up).
    * ``rule="pixel"``: the pixels whose centre passes -- on pixel sets with odd sizes
      this counts the region's pixels in the ``height x width`` window around each pixel
      (HALCON's ``rank_region``).

    Nothing outside the region counts; the result is clipped to the extent."""
    if rule not in ("exact", "pixel"):
        raise ValueError("rule must be 'exact' or 'pixel', got %r" % (rule,))
    X, each = _dispatch(X, family, "rank_region")
    if each:
        return FM.RunFamily.from_runsets([rank_region(r, size, k, rule=rule) for r in X],
                                         ndim=X.ndim, extent=X.extent, frame=X.frame,
                                         quantum=X.quantum)
    size = tuple(size)
    if len(size) != X.ndim:
        raise ValueError("size needs %d entries" % X.ndim)
    half = []
    for v in size[:-1]:
        if float(v) != int(v) or int(v) < 1 or int(v) % 2 == 0:
            raise ValueError("leading window sizes must be odd positive integers, got %r"
                             % (v,))
        half.append(int(v) // 2)
    q = X.quantum
    upp = _units_per_pixel(q)
    a = float(size[-1]) / 2.0 / q
    if not np.isfinite(a) or a <= 0 or a != int(a):
        raise ValueError("the window width must be positive with its half on the quantum "
                         "lattice")
    K = float(k) / q
    if not np.isfinite(K) or K <= 0 or K != int(K):
        raise ValueError("k must be a positive multiple of the quantum, got %r" % (k,))
    a, K = int(a), int(K)
    if not len(X):
        return X
    import itertools
    off = np.array(list(itertools.product(*[range(-h, h + 1) for h in half])),
                   np.int64).reshape(-1, X.nlead)
    rows = (X.rows()[:, None, :] + off[None]).reshape(-1, X.nlead)
    s = np.repeat(X.ustarts, len(off))
    e = np.repeat(X.uends, len(off))
    lo = rows.min(axis=0)
    span = rows.max(axis=0) - lo + 1
    rid = np.ravel_multi_index(tuple((rows - lo).T), tuple(span))
    pos = np.concatenate([s - a, s + a, e - a, e + a])
    dlt = np.repeat(np.array([1, -1, -1, 1], np.int64), len(s))
    rid4 = np.tile(rid, 4)
    o = np.lexsort((pos, rid4))
    pos, dlt, rid4 = pos[o], dlt[o], rid4[o]
    S = np.cumsum(dlt)                              # slope after each event
    dp = np.diff(pos)
    V = np.concatenate([[0], np.cumsum(S[:-1] * dp)])  # content at each event
    p0, p1, v0, v1, sl = pos[:-1], pos[1:], V[:-1], V[1:], S[:-1]
    seg = (rid4[:-1] == rid4[1:]) & (p1 > p0)
    p0, p1, v0, v1, sl, r = p0[seg], p1[seg], v0[seg], v1[seg], sl[seg], rid4[:-1][seg]
    up, dn, flat = sl > 0, sl < 0, sl == 0
    if rule == "exact":
        sabs = np.where(sl == 0, 1, np.abs(sl))
        cross = p0 + np.where(up, (2 * (K - v0) + sabs) // (2 * sabs),
                              (2 * (v0 - K) + sabs) // (2 * sabs))
        ls = np.where(up, np.maximum(p0, cross), p0)
        le = np.where(dn, np.minimum(p1, cross), p1)
        ok = np.where(flat, v0 >= K, np.where(up, v1 >= K, v0 >= K)) & (le > ls)
        ls, le, r = ls[ok], le[ok], r[ok]
    else:
        # pixel c's centre in doubled units is 2*c*upp + upp
        c_lo = _ceil_div(2 * p0 - upp, 2 * upp)
        c_hi = (2 * p1 - upp) // (2 * upp)
        sabs = np.where(sl == 0, 1, np.abs(sl))
        num = 2 * (K - v0) + sl * (2 * p0 - upp)        # centre >= p0 + (K - v0) / sl
        c_up = _ceil_div(num, 2 * sl * upp + (sl == 0))
        num_d = -(2 * (K - v0) + sl * (2 * p0 - upp))
        c_dn = num_d // (2 * sabs * upp)
        c0 = np.where(up, np.maximum(c_lo, c_up), c_lo)
        c1 = np.where(dn, np.minimum(c_hi, c_dn), c_hi)
        ok = np.where(flat, v0 >= K, np.where(up, v1 >= K, v0 >= K)) & (c1 >= c0)
        ls, le, r = c0[ok] * upp, (c1[ok] + 1) * upp, r[ok]
    out_rows = np.stack(np.unravel_index(r, tuple(span)), 1) + lo
    return _from_parts(X, out_rows.reshape(-1, X.nlead), ls, le)
