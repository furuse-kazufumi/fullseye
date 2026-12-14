# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Structuring elements for run morphology.

Canonical form: a set of **rows** ``(offset, lo, hi)``.  ``offset`` is an integer vector
over the leading axes; ``[lo, hi]`` is a *closed* segment along the last axis (real
values allowed).  Dilation of a half-open run ``[s, e)`` by one row gives
``[s + lo, e + hi)`` in the row ``key + offset``; erosion gives ``[s - lo, e - hi)`` in the
row ``key - offset`` (exact because runs are maximal and separated by gaps > 0).  When
endpoints and ``lo``/``hi`` are integers this is exactly digital morphology with the
pixel offsets ``lo..hi`` (pixel ``c`` covers ``[c, c + 1)``).

For speed an element also carries a **decomposition**: a union of terms, each term a
Minkowski sum of factors:

* ``("x", lo, hi)``                        -- widen/shrink along the last axis;
* ``("line", vlead, vx, n_lo, n_hi)``      -- the digital segment ``{t * v : n_lo <= t <= n_hi}``
  (computed with shifted unions/intersections and doubling: 1, 2, 4, ... steps);
* ``("rows", offsets, lo, hi)``            -- a general row set, applied in one pass.

``element.rows()`` always gives the exact row form of the whole element (the set the
decomposition applies, also on real-endpoint runs: pieces that are only lattice-adjacent
are kept apart); the decomposition is only a faster route to the same set.
"""
from __future__ import annotations

import functools
import itertools
import math
from fractions import Fraction

import numpy as np


class StructElem:
    """Structuring element (see module docstring).  Build with the module functions."""

    def __init__(self, ndim, terms, name, params=None):
        self.ndim = int(ndim)
        self.terms = [list(t) for t in terms]
        self.name = name
        self.params = dict(params or {})
        self._rows = None

    def __repr__(self):
        return "StructElem(%s, ndim=%d, %r)" % (self.name, self.ndim, self.params)

    @property
    def nlead(self):
        return self.ndim - 1

    # -- exact row form --------------------------------------------------------
    def rows(self):
        """``(offsets (m, nlead) int64, lo (m,) float64, hi (m,) float64)``, merged per offset."""
        if self._rows is None:
            acc_o, acc_lo, acc_hi = [], [], []
            for term in self.terms:
                o, lo, hi = _point_rows(self.nlead)
                for f in term:
                    o, lo, hi = _minkowski(o, lo, hi, *_factor_rows(f, self.nlead))
                acc_o.append(o)
                acc_lo.append(lo)
                acc_hi.append(hi)
            self._rows = _merge_rows(np.concatenate(acc_o), np.concatenate(acc_lo),
                                     np.concatenate(acc_hi))
        return self._rows

    def count_rows(self) -> int:
        return len(self.rows()[0])

    def is_integer(self) -> bool:
        """True when every x value (segment bounds and line steps) is an integer."""
        cached = self.__dict__.get("_is_integer")
        if cached is not None:
            return cached
        self.__dict__["_is_integer"] = self._is_integer()
        return self.__dict__["_is_integer"]

    def _is_integer(self) -> bool:
        for term in self.terms:
            for f in term:
                if f[0] == "x":
                    vals = [f[1], f[2]]
                elif f[0] == "line":
                    vals = [f[2]]
                else:
                    vals = list(np.asarray(f[2])) + list(np.asarray(f[3]))
                if any(float(v) != math.floor(float(v)) for v in vals):
                    return False
        return True

    def contains_origin(self) -> bool:
        """True when the element contains the origin (cached; from the exact row form)."""
        cached = self.__dict__.get("_has_origin")
        if cached is not None:
            return cached
        o, lo, hi = self.rows()
        if len(o):
            z = np.all(o == 0, axis=1)
            ok = bool(np.any(z & (lo <= 0) & (hi >= 0)))
        else:
            ok = False
        self.__dict__["_has_origin"] = ok
        return ok

    def x_centred(self) -> bool:
        """True when every row of the element spans x = 0 (``lo <= 0 <= hi``; cached)."""
        cached = self.__dict__.get("_x_centred")
        if cached is not None:
            return cached
        o, lo, hi = self.rows()
        ok = bool(len(o)) and bool(np.all((lo <= 0) & (hi >= 0)))
        self.__dict__["_x_centred"] = ok
        return ok

    def reach(self):
        """Per-axis bound ``(lead_reach (nlead,), x_reach)`` on the displacement of any point
        (from the decomposition, so it never needs the full row form)."""
        return self.factor_reach()

    def factor_reach(self):
        """Per-axis bound on the displacement of every *intermediate* state of the
        decomposition (doubling starts from the shifted base, so it can wander)."""
        lead = np.zeros(self.nlead, np.int64)
        xr = 0.0
        for term in self.terms:
            tl = np.zeros(self.nlead, np.int64)
            tx = 0.0
            for f in term:
                if f[0] == "x":
                    tx += max(abs(f[1]), abs(f[2]))
                elif f[0] == "line":
                    m = max(abs(f[3]), abs(f[4]))
                    tl += np.abs(np.asarray(f[1], np.int64)) * m
                    tx += abs(f[2]) * m
                else:
                    tl += np.abs(np.asarray(f[1], np.int64)).max(axis=0) if len(f[1]) else 0
                    tx += float(max(np.abs(f[2]).max(), np.abs(f[3]).max())) if len(f[2]) else 0
            lead = np.maximum(lead, tl)
            xr = max(xr, tx)
        return lead, xr

    def footprint(self):
        """Dense boolean footprint and the index of the origin (integer elements only)."""
        if not self.is_integer():
            raise ValueError("footprint needs an integer element")
        o, lo, hi = self.rows()
        lr = np.abs(o).max(axis=0) if len(o) and self.nlead else np.zeros(self.nlead, np.int64)
        xlo = int(math.floor(lo.min())) if len(lo) else 0
        xhi = int(math.floor(hi.max())) if len(hi) else 0
        xr = max(abs(xlo), abs(xhi))
        shape = tuple(2 * int(r) + 1 for r in lr) + (2 * xr + 1,)
        fp = np.zeros(shape, bool)
        for off, a, b in zip(o, lo, hi):
            idx = tuple(int(v) + int(r) for v, r in zip(off, lr))
            fp[idx + (slice(int(a) + xr, int(b) + xr + 1),)] = True
        return fp, tuple(int(r) for r in lr) + (xr,)

    def reflected(self) -> "StructElem":
        terms = []
        for term in self.terms:
            nt = []
            for f in term:
                if f[0] == "x":
                    nt.append(("x", -f[2], -f[1]))
                elif f[0] == "line":
                    nt.append(("line", f[1], f[2], -f[4], -f[3]))
                else:
                    nt.append(("rows", -np.asarray(f[1]), -np.asarray(f[3]),
                               -np.asarray(f[2])))
            terms.append(nt)
        return StructElem(self.ndim, terms, self.name + "_reflected", self.params)


# ------------------------------------------------------------------ row helpers ---
def _point_rows(nlead):
    return np.zeros((1, nlead), np.int64), np.zeros(1), np.zeros(1)


def _factor_rows(f, nlead):
    if f[0] == "x":
        return np.zeros((1, nlead), np.int64), np.array([float(f[1])]), np.array([float(f[2])])
    if f[0] == "line":
        _, vl, vx, a, b = f
        t = np.arange(int(a), int(b) + 1)
        off = t[:, None] * np.asarray(vl, np.int64)[None, :]
        return off.reshape(len(t), nlead).astype(np.int64), t * float(vx), t * float(vx)
    _, off, lo, hi = f
    return (np.asarray(off, np.int64).reshape(-1, nlead), np.asarray(lo, np.float64),
            np.asarray(hi, np.float64))


def _minkowski(o1, lo1, hi1, o2, lo2, hi2):
    o = (o1[:, None, :] + o2[None, :, :]).reshape(-1, o1.shape[1])
    lo = (lo1[:, None] + lo2[None, :]).reshape(-1)
    hi = (hi1[:, None] + hi2[None, :]).reshape(-1)
    return _merge_rows(o, lo, hi)


def _merge_rows(o, lo, hi):
    """Sort rows by (offset, lo); join closed segments that overlap or share an end point.

    Segments that are only lattice-adjacent (``hi + 1 == lo``, e.g. the single points
    ``{0}`` and ``{1}``) stay apart: on real-endpoint runs they are different elements
    (``[0, 0.5)`` dilated by ``{0} | {1}`` is ``[0, 0.5) | [1, 1.5)``, by ``[0, 1]`` it is
    ``[0, 1.5)``), and the decomposition applies them apart.  On pixel-boundary runs the
    two forms give the same result."""
    if not len(lo):
        return o, lo, hi
    gap = 0.0
    order = np.lexsort((lo,) + tuple(o[:, i] for i in reversed(range(o.shape[1]))))
    o, lo, hi = o[order], lo[order], hi[order]
    if o.shape[1]:
        newo = np.ones(len(lo), bool)
        newo[1:] = np.any(o[1:] != o[:-1], axis=1)
    else:
        newo = np.zeros(len(lo), bool)
        newo[0] = True
    bounds = list(np.flatnonzero(newo)) + [len(lo)]
    cm = np.empty_like(hi)
    for a, b in zip(bounds[:-1], bounds[1:]):
        cm[a:b] = np.maximum.accumulate(hi[a:b])
    new = newo.copy()
    new[1:] |= lo[1:] > cm[:-1] + gap
    idx = np.flatnonzero(new)
    return o[idx], lo[idx], np.maximum.reduceat(hi, idx)


def _unit(nlead, axis):
    v = [0] * nlead
    v[axis] = 1
    return tuple(v)


# -------------------------------------------------------------------- builders ---
def box(radii) -> StructElem:
    """Box with half-widths ``radii`` (one per axis; leading ints, last axis real).
    Separable: x widening plus one line per leading axis (doubling)."""
    radii = tuple(radii)
    ndim = len(radii)
    nlead = ndim - 1
    if ndim < 1:
        raise ValueError("box needs at least one radius")
    lead = [_int_radius(r) for r in radii[:-1]]
    rx = _finite(radii[-1], "x radius")
    if rx < 0:
        raise ValueError("radius must be >= 0")
    term = [("x", -rx, rx)]
    for a, r in enumerate(lead):
        if r:
            term.append(("line", _unit(nlead, a), 0.0, -r, r))
    return StructElem(ndim, [term], "box", {"radii": radii})


def cross(radii) -> StructElem:
    """Union of axis segments with half-lengths ``radii`` (the digital "plus")."""
    radii = tuple(radii)
    ndim = len(radii)
    nlead = ndim - 1
    if ndim < 1:
        raise ValueError("cross needs at least one radius")
    rx = _finite(radii[-1], "x radius")
    if rx < 0:
        raise ValueError("radius must be >= 0")
    terms = [[("x", -rx, rx)]]
    for a, r in enumerate(radii[:-1]):
        r = _int_radius(r)
        if r:
            terms.append([("line", _unit(nlead, a), 0.0, -r, r)])
    return StructElem(ndim, terms, "cross", {"radii": radii})


def line(vector, n_lo, n_hi) -> StructElem:
    """Digital segment ``{t * vector : n_lo <= t <= n_hi}`` (leading components integer)."""
    vector = tuple(vector)
    ndim = len(vector)
    if ndim < 1:
        raise ValueError("line needs a vector with at least one component")
    n_lo = _integer(n_lo, "n_lo")
    n_hi = _integer(n_hi, "n_hi")
    if n_lo > n_hi:
        raise ValueError("line needs n_lo <= n_hi, got %d > %d (an empty element)"
                         % (n_lo, n_hi))
    for v in vector[:-1]:
        _integer(v, "leading component of the line vector")
    vl = tuple(_int_radius(abs(v)) * (1 if v >= 0 else -1) for v in vector[:-1])
    vx = _finite(vector[-1], "x component of the line vector")
    if ndim == 1 or not any(vl):
        lo, hi = sorted((n_lo * vx, n_hi * vx))
        return StructElem(ndim, [[("x", lo, hi)]], "line", {"vector": vector})
    return StructElem(ndim, [[("line", vl, vx, int(n_lo), int(n_hi))]], "line",
                      {"vector": vector, "n": (int(n_lo), int(n_hi))})


def from_rows(offsets, lo, hi, ndim=None) -> StructElem:
    """General element from explicit rows."""
    raw = np.asarray(offsets)
    if raw.size and (raw.dtype.kind not in "iub"):
        f = raw.astype(np.float64)
        if not np.all(np.isfinite(f)) or np.any(f != np.floor(f)):
            raise ValueError("row offsets must be integers")
    offsets = raw.astype(np.int64)
    if offsets.ndim == 1:
        offsets = offsets[:, None]
    nd = offsets.shape[1] + 1 if ndim is None else int(ndim)
    offsets = offsets.reshape(-1, nd - 1)
    lo = np.asarray(lo, np.float64).reshape(-1)
    hi = np.asarray(hi, np.float64).reshape(-1)
    if not (len(offsets) == len(lo) == len(hi)):
        raise ValueError("offsets, lo and hi need the same number of rows (%d, %d, %d)"
                         % (len(offsets), len(lo), len(hi)))
    if not len(lo):
        raise ValueError("a structuring element needs at least one row")
    if not (np.all(np.isfinite(lo)) and np.all(np.isfinite(hi))):
        raise ValueError("row bounds must be finite")
    if np.any(lo > hi):
        raise ValueError("every row needs lo <= hi (closed segment [lo, hi])")
    return StructElem(nd, [[("rows", offsets, lo, hi)]], "rows")


def from_footprint(fp, center=None) -> StructElem:
    """General element from a dense boolean footprint (``center`` defaults to the middle)."""
    fp = np.asarray(fp, bool)
    center = tuple(n // 2 for n in fp.shape) if center is None else tuple(center)
    nlead = fp.ndim - 1
    offs, los, his = [], [], []
    for idx in itertools.product(*[range(n) for n in fp.shape[:-1]]):
        row = fp[idx]
        if not row.any():
            continue
        d = np.diff(np.concatenate([[0], row.astype(np.int8), [0]]))
        for s, e in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)):
            offs.append([i - c for i, c in zip(idx, center[:-1])])
            los.append(float(s - center[-1]))
            his.append(float(e - 1 - center[-1]))
    if not los:
        raise ValueError("a structuring element needs at least one set pixel")
    off = np.asarray(offs, np.int64).reshape(-1, nlead)
    return StructElem(fp.ndim, [[("rows", off, np.asarray(los), np.asarray(his))]],
                      "footprint")


def disc(r, exact=None, lengths=None) -> StructElem:
    """2-D disc of radius ``r``.  Default: the exact digital disc
    ``{(dy, dx) : dy**2 + dx**2 <= r**2}`` in row form -- the same footprint as the existing
    ``*_circle`` ops.  ``exact=False``, or ``lengths`` given: a polygon -- a small exact
    digital disc (radius ``r0``) Minkowski-summed with axis and diagonal digital segments,
    parameters chosen by :func:`polygon_lengths` so that it lies inside the digital disc and
    is close to it."""
    return sphere(2, r, exact=exact, lengths=lengths)


def ball(r, exact=None, lengths=None) -> StructElem:
    """3-D ball of radius ``r``.  Default: the exact digital ball
    ``{d : |d|**2 <= r**2}`` in row form (the dense engines handle it in time nearly
    independent of ``r``).  ``exact=False``, or ``lengths`` given: a polyhedron -- a small
    exact digital ball Minkowski-summed with axis, face-diagonal and body-diagonal digital
    segments (see :func:`polygon_lengths`); it lies inside the digital ball."""
    return sphere(3, r, exact=exact, lengths=lengths)


def sphere(ndim, r, exact=None, lengths=None) -> StructElem:
    """Disc/ball in ``ndim`` dimensions.  ``exact=None`` (default) picks the default form,
    the exact digital disc/ball ``{d : |d|**2 <= r**2}``; ``exact=False`` or giving
    ``lengths`` (``(r0, n_axis, n_diag[, n_body])``, overriding the automatic choice
    of the polygonal form) selects the polygonal form.  ``exact=True`` with ``lengths`` is
    an error."""
    if exact is None:
        exact = lengths is None
    elif exact and lengths is not None:
        raise ValueError("lengths selects the polygonal form; it cannot be used with exact=True")
    r = _finite(r, "radius")
    if r < 0:
        raise ValueError("radius must be >= 0")
    if exact:
        return _digital_sphere(ndim, r)
    if ndim not in (2, 3):
        raise ValueError("the polygonal/polyhedral approximation exists for 2-D and 3-D; "
                         "use exact=True")
    params = polygon_lengths(ndim, r) if lengths is None else tuple(int(v) for v in lengths)
    if len(params) != len(_POLY_GROUPS[ndim]) + 1:
        raise ValueError("lengths needs (r0,) + one half-length per direction group")
    r0, lens = params[0], params[1:]
    dirs = _POLY_DIRS[ndim]
    term = []
    if r0 > 0:
        base = _digital_sphere(ndim, float(r0))
        term.append(base.terms[0][0])
    for gi, members in enumerate(_POLY_GROUPS[ndim]):
        n = lens[gi]
        if not n:
            continue
        for d in members:
            v = dirs[d]
            if not any(v[:-1]):
                term.append(("x", -float(n * abs(v[-1])), float(n * abs(v[-1]))))
            else:
                term.append(("line", tuple(v[:-1]), float(v[-1]), -n, n))
    if not term:
        term = [("x", 0.0, 0.0)]
    name = "polygon_disc" if ndim == 2 else "polyhedral_ball"
    return StructElem(ndim, [term], name, {"r": r, "lengths": params})


def _digital_sphere(ndim, r):
    nlead = ndim - 1
    R = int(math.floor(r))
    offs, los, his = [], [], []
    # exact r**2 (a float squared can round up onto an integer: r = sqrt(26) - 1 ulp)
    r2 = Fraction(r) ** 2
    for idx in itertools.product(range(-R, R + 1), repeat=nlead):
        s = sum(v * v for v in idx)
        if s > r2:
            continue
        h = math.isqrt(math.floor(r2 - s))
        offs.append(idx)
        los.append(-float(h))
        his.append(float(h))
    off = np.asarray(offs, np.int64).reshape(-1, nlead)
    name = "digital_disc" if ndim == 2 else ("digital_ball" if ndim == 3 else "digital_sphere")
    return StructElem(ndim, [[("rows", off, np.asarray(los), np.asarray(his))]], name,
                      {"r": r, "exact": True})


def _int_radius(r):
    if not math.isfinite(float(r)) or float(r) != int(r) or int(r) < 0:
        raise ValueError("leading-axis radii must be non-negative integers, got %r" % (r,))
    return int(r)


def _finite(x, what):
    x = float(x)
    if not math.isfinite(x):
        raise ValueError("%s must be finite, got %r" % (what, x))
    return x


def _integer(n, what):
    if isinstance(n, (bool, np.bool_)) or not math.isfinite(float(n)) or float(n) != int(n):
        raise ValueError("%s must be an integer, got %r" % (what, n))
    return int(n)


# -------------------------------------------------- polygonal / polyhedral lengths ---
# Directions are (leading..., x).  Groups share one half-length.
_POLY_DIRS = {
    2: [(0, 1), (1, 0), (1, 1), (1, -1)],
    3: [(0, 0, 1), (0, 1, 0), (1, 0, 0),
        (0, 1, 1), (0, 1, -1), (1, 0, 1), (1, 0, -1), (1, 1, 0), (1, -1, 0),
        (1, 1, 1), (1, 1, -1), (1, -1, 1), (1, -1, -1)],
}
_POLY_GROUPS = {
    2: [(0, 1), (2, 3)],                      # axis, diagonal
    3: [(0, 1, 2), (3, 4, 5, 6, 7, 8), (9, 10, 11, 12)],   # axis, face diag, body diag
}


#: PROVISIONAL: largest radius of the exact digital base of the polygonal form.
POLY_MAX_BASE = 3

#: Error budget of the polygonal disc / polyhedral ball (``exact=False``) against the exact
#: digital disc/ball of the same radius, per dimension: ``(r_max, hausdorff_px, min_ratio)``
#: bands -- for every radius up to ``r_max`` the Hausdorff distance (pixels) from the exact
#: form to the polygon is at most ``hausdorff_px`` and the polygon keeps at least
#: ``min_ratio`` of the exact form's cells.  The polygon always lies inside the exact form,
#: and the two are equal for ``r <= POLY_MAX_BASE``.  Measured for every radius up to 31
#: (2026-12-13): 2-D Hausdorff 1 for r = 4..15 and at most 3 up to 31, cell ratio 0.918 or
#: more; 3-D Hausdorff 1 for r = 4..5, at most 2 up to 15 and at most 3 up to 31, cell
#: ratio 0.696 at r = 4, 0.755 at 5 and 0.872 or more from 6 to 31.  A test checks the
#: bands (2-D up to r = 31, 3-D up to r = 15); changing ``polygon_lengths`` must keep them.
POLY_ERROR_BUDGET = {
    2: ((15, 1.0, 0.91), (31, 3.0, 0.91)),
    3: ((5, 1.0, 0.69), (15, 2.0, 0.87), (31, 3.0, 0.87)),
}


@functools.lru_cache(maxsize=64)
def polygon_lengths(ndim, r):
    """Parameters ``(r0, n_axis, n_diag[, n_body])`` of the polygonal/polyhedral form
    (chosen with ``exact=False``; the default disc and ball are exact).

    The form is ``digital_ball(r0) ⊕ Σ segments`` (one half-length per direction group:
    axis, (face) diagonal, body diagonal).  Rule (documented choice, provisional): among
    ``r0 <= min(r, POLY_MAX_BASE)`` and integer half-lengths whose sum lies inside the
    digital ball ``|p|**2 <= r**2``, take the one with the most lattice points; ties go to
    the smaller base, then the longer axis segment, then the longer diagonals.  The segments
    make the cost grow like ``log r`` per direction; the small exact base fills the corners
    that segments alone cannot reach for small ``r``.  Cached per ``(ndim, r)``."""
    r = float(r)
    dirs = np.asarray(_POLY_DIRS[ndim], np.float64)
    groups = _POLY_GROUPS[ndim]
    R = int(math.floor(r))
    if R == 0:
        return (0,) * (len(groups) + 1)
    grid = np.indices((2 * R + 1,) * ndim) - R
    norm2 = np.sum(grid * grid, axis=0)
    inside = norm2 <= r * r + 1e-9
    signs = np.asarray(list(itertools.product((-1.0, 1.0), repeat=len(dirs))))
    cands = []
    for lens in itertools.product(range(R + 1), repeat=len(groups)):
        n = np.zeros(len(dirs))
        for g, members in enumerate(groups):
            n[list(members)] = lens[g]
        verts = (signs * n) @ dirs
        if np.max(np.sum(verts * verts, axis=1)) <= r * r + 1e-9:   # necessary condition
            cands.append(lens)
    cands.sort(key=sum)
    best_key, best = None, None
    for r0 in range(0, min(R, POLY_MAX_BASE) + 1):
        base = norm2 <= r0 * r0
        failed = []
        for lens in cands:
            if any(all(f <= l for f, l in zip(fl, lens)) for fl in failed):
                continue
            fp = _zonotope(base, _POLY_DIRS[ndim], groups, lens)
            if np.any(fp & ~inside):
                failed.append(lens)
                continue
            key = (int(fp.sum()), -r0) + tuple(lens)
            if best_key is None or key > best_key:
                best_key, best = key, (r0,) + tuple(lens)
    return best


def _zonotope(base, dirs, groups, lens):
    """Dense footprint of ``base ⊕ Σ segments`` on the base's grid (no wrap: callers only
    keep footprints inside the grid's ball)."""
    nd = base.ndim
    fp = base.copy()
    for g, members in enumerate(groups):
        n = lens[g]
        for d in members:
            acc = fp.copy()
            for t in range(1, n + 1):
                for sgn in (1, -1):
                    sh = tuple(sgn * t * v for v in dirs[d])
                    acc |= _shift_nowrap(fp, sh)
            fp = acc
    return fp


def _shift_nowrap(m, off):
    out = np.zeros_like(m)
    src, dst = [], []
    for d, n in zip(off, m.shape):
        if abs(d) >= n:
            return out
        src.append(slice(max(0, -d), n - max(0, d)))
        dst.append(slice(max(0, d), n - max(0, -d)))
    out[tuple(dst)] = m[tuple(src)]
    return out
