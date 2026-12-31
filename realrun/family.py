# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Families of real-endpoint regions (領域の族): several run sets in one value.

A :class:`RunFamily` is a finite **sequence** ``(X_1, ..., X_m)`` of regions -- not a set:
order matters, the same region may appear twice, elements may overlap and an element may
be empty (``m = 0`` is the empty family).  All elements share one ``ndim``, frame, quantum
and extent (the extent may be ``None``).  A single region (:class:`~realrun.runset.RunSet`)
and a family of length one are different types and never convert implicitly.

Operations fall into four kinds:

* **keep the family** (count and order kept): ``dilate`` / ``erode`` / ``opening`` /
  ``closing`` / ``translate`` / set operations with ``family="each"``, per-element
  features (:func:`area`, :func:`bbox`, :func:`centroid`, :func:`features`);
* **merge** (family -> one region): :func:`union_all`, :func:`intersection_all`, and any
  single-region operation with ``family="union"`` (merge first, then the operation);
* **split** (one region -> family): :func:`connection`, :func:`from_labels`;
* **restructure** (count or order change): :func:`select`, :func:`select_shape`,
  :func:`sort_by`, :func:`concat`, :func:`drop_empty`, :func:`only`, :func:`family_of`;
* **predicates**: :func:`is_family`, :func:`count`, :func:`is_empty`,
  :func:`is_connected`, :func:`is_disjoint`;
* **between elements**: :func:`element_adjacency` (which elements touch or overlap, the
  measure of the faces between them and the volume they share).

Type rules
----------
1. A single-region operation given a family raises ``TypeError`` unless ``family=`` says
   how: ``"each"`` (element-wise; the result is a family of the same count and order) or
   ``"union"`` (merge with :func:`union_all` first; the result is one region).
2. ``family=`` on single-region inputs is allowed and changes nothing.
3. Element-wise binary operations between two families need equal counts (``ValueError``
   naming both counts otherwise); element ``i`` pairs with element ``i``.
4. Broadcast: in ``family="each"`` a **single region** on either side applies to every
   element.  A family of length one is *not* broadcast (count mismatch): use
   :func:`only` to take its region, or :func:`family_of` to make a family.
5. Operators (``|``, ``&``, ``-``, ``^``, ``~``) work on single regions only; on a family
   they raise ``TypeError``.  A family has no truth value (``bool(F)`` raises); use
   :func:`count` or :func:`is_empty`.  ``len(F)`` is the element count.
6. Operands must share frame, quantum and extent (both ``None`` or equal).

Per-element morphology (how it runs in one batch)
-------------------------------------------------
Every element is translated into its own slot of an *atlas*: a run set in which the
elements sit side by side along the last axis in *shelves*, and shelves are stacked along
the first axis.  A slot is the element's bounding box plus a margin of the element's reach
on every side (twice the reach for opening / closing) and one pixel of gap along the last
axis.  Separated by those margins, the elements cannot interact, so one dilation / erosion
of the atlas by the same element -- the same engines, cost model and semantics as a single
region -- is the per-element result for all of them; the shelves keep the rows long, which
the engines prefer.  Elements are grouped by the size class of their height and
cross-section so that one large element does not inflate the slots of many small ones.
Results are moved back and clipped to the family's extent.  Every element uses the
family's extent with the single-region border rule (``border="ignore"`` by default: the
erosion ignores element positions outside the extent): before an erosion the part of each
slot that lies outside the extent is filled as foreground (in C while the atlas is built or
cut, or in numpy without the native layer), the atlas is eroded with the background rule
(the slot margins and gaps keep the elements apart), and the fill is cut away again with
the extent.  An element that does not contain the origin can erode to
points far from its input (where the whole window lies outside the extent), which no slot
holds; such an element runs element by element instead.

Storage (structure of arrays, one store for all elements)
---------------------------------------------------------
* ``elem_ptr`` (int64, m + 1): element ``i`` owns runs ``[elem_ptr[i], elem_ptr[i+1])``;
* ``ustarts`` / ``uends`` (int64 lattice units), per element in ``(row, start)`` order,
  normalised (sorted, disjoint, touching runs joined);
* ``box_lo`` / ``box_shape`` (int64, ``(m, ndim - 1)``): tight leading-axis box per element
  (shape 0 for an empty element);
* ``row_off`` (int64, m + 1) and ``row_ptr``: a CSR row index per element over its own box
  -- element ``i`` uses ``row_ptr[row_off[i] : row_off[i] + rows_i + 1]`` (absolute run
  positions), so many small elements need few index entries.
"""
from __future__ import annotations

import itertools
import math

import numpy as np

from . import _keys as K
from . import _native
from .runset import (RunSet, _I64_SAFE, _check_quantum, _extent_space, _extent_x_units,
                     _normalize, _norm_extent, _sweep, _units_per_pixel)

FAMILY_MODES = (None, "each", "union")

_OPS = {"union": (0, lambda c: c > 0, 1), "intersection": (1, lambda c: c == 2, 1),
        "difference": (2, lambda c: c == 1, -2),
        "symmetric_difference": (3, lambda c: c == 1, 1)}


def is_family(x) -> bool:
    """True for a :class:`RunFamily`."""
    return isinstance(x, RunFamily)


def check_mode(family):
    if family not in FAMILY_MODES:
        raise ValueError("family must be None, 'each' or 'union', got %r" % (family,))


def refuse(name):
    raise TypeError("%s got a region family; say how to treat it: family='each' "
                    "(element-wise, keeps the count) or family='union' (merge first, one "
                    "region)" % name)


# ------------------------------------------------------------------------- type ---
class RunFamily:
    """Sequence of real-endpoint regions in one store (see the module docstring).

    Build with :func:`family_of`, :meth:`from_runsets`, :func:`from_labels`,
    :func:`connection` or :meth:`empty`."""
    __slots__ = ("ndim", "frame", "quantum", "extent", "elem_ptr", "ustarts", "uends",
                 "box_lo", "box_shape", "row_off", "row_ptr", "_elem", "_coords", "_pix",
                 "_xr")
    sort = "regionfamily"

    def __init__(self, ndim, frame, quantum, extent, elem_ptr, ustarts, uends, box_lo,
                 box_shape, row_off, row_ptr):
        # Private: the arrays are assumed consistent (see the module docstring).
        self.ndim = int(ndim)
        self.frame = frame
        self.quantum = quantum
        self.extent = extent
        self.elem_ptr = elem_ptr
        self.ustarts = ustarts
        self.uends = uends
        self.box_lo = box_lo
        self.box_shape = box_shape
        self.row_off = row_off
        self.row_ptr = row_ptr
        self._elem = None
        self._coords = None
        self._pix = None
        self._xr = None

    # -- construction -----------------------------------------------------------
    @classmethod
    def empty(cls, count=0, ndim=2, *, extent=None, frame=None, quantum=None):
        """Family of ``count`` empty elements."""
        ndim, fr, q, ext = RunSet._prepare(ndim, frame, quantum, extent)
        m = int(count)
        nl = ndim - 1
        z = np.zeros(0, np.int64)
        return cls(ndim, fr, q, ext, np.zeros(m + 1, np.int64), z, z.copy(),
                   np.zeros((m, nl), np.int64), np.zeros((m, nl), np.int64),
                   np.arange(m + 1, dtype=np.int64), np.zeros(m, np.int64))

    @classmethod
    def from_runsets(cls, regions, *, ndim=None, extent="same", frame=None, quantum=None):
        """Family of the given run sets, in order.  They must share ndim, frame, quantum
        and extent; an empty list needs ``ndim`` (and takes ``extent``/``frame``/
        ``quantum``, default no extent)."""
        regions = list(regions)
        for r in regions:
            if is_family(r):
                raise TypeError("family elements must be single regions (RunSet), not "
                                "families; use concat() to join families")
            if not isinstance(r, RunSet):
                raise TypeError("family elements must be RunSet, got %r" % type(r).__name__)
        if not regions:
            if ndim is None:
                raise ValueError("an empty family needs ndim")
            return cls.empty(0, ndim, extent=None if extent == "same" else extent,
                             frame=frame, quantum=quantum)
        r0 = regions[0]
        for r in regions[1:]:
            _check_meta(r0, r)
        if extent != "same":
            regions = [r.with_extent(extent) for r in regions]
            r0 = regions[0]
        m = len(regions)
        counts = np.array([len(r) for r in regions], np.int64)
        elem = np.repeat(np.arange(m, dtype=np.int64), counts)
        coords = np.concatenate([r.rows() for r in regions]) if counts.sum() else \
            np.zeros((0, r0.ndim - 1), np.int64)
        s = np.concatenate([r.ustarts for r in regions]) if m else np.zeros(0, np.int64)
        e = np.concatenate([r.uends for r in regions]) if m else np.zeros(0, np.int64)
        return _build(r0, m, elem, coords, s.astype(np.int64), e.astype(np.int64))

    # -- views ----------------------------------------------------------------------
    @property
    def nlead(self):
        return self.ndim - 1

    def count(self) -> int:
        return len(self.elem_ptr) - 1

    def __len__(self):
        return self.count()

    def __bool__(self):
        raise TypeError("a region family has no truth value; use count() or is_empty()")

    def __iter__(self):
        for i in range(self.count()):
            yield self[i]

    def __repr__(self):
        return "RunFamily(ndim=%d, count=%d, runs=%d, extent=%r, quantum=%r)" % (
            self.ndim, self.count(), self.run_count(), self.extent, self.quantum)

    def run_count(self) -> int:
        return int(len(self.ustarts))

    def run_counts(self) -> np.ndarray:
        """Runs per element."""
        return np.diff(self.elem_ptr)

    @property
    def elem(self) -> np.ndarray:
        """Element index of every run (derived, cached)."""
        if self._elem is None:
            self._elem = np.repeat(np.arange(self.count(), dtype=np.int64),
                                   np.diff(self.elem_ptr))
        return self._elem

    @property
    def coords(self) -> np.ndarray:
        """``(runs, ndim - 1)`` leading-axis row coordinates of every run (cached)."""
        if self._coords is None:
            self._coords = _coords_of(self)
        return self._coords

    def on_pixel_boundaries(self) -> bool:
        if self._pix is None:
            upp = _units_per_pixel(self.quantum)
            ok = True
            if len(self.ustarts):
                bits = (int(np.bitwise_or.reduce(self.ustarts))
                        | int(np.bitwise_or.reduce(self.uends)))
                ok = (bits & (upp - 1)) == 0
            if ok and self.extent is not None:
                x0, x1 = _extent_x_units(self.extent, self.quantum)
                ok = x0 % upp == 0 and x1 % upp == 0
            self._pix = bool(ok)
        return self._pix

    def x_ranges(self):
        """Per element ``(xmin, xmax)`` lattice units of its runs (0, 0 when empty)."""
        if self._xr is None:
            m = self.count()
            lo = np.zeros(m, np.int64)
            hi = np.zeros(m, np.int64)
            ne = np.flatnonzero(np.diff(self.elem_ptr))
            if len(ne):
                idx = self.elem_ptr[ne]
                lo[ne] = np.minimum.reduceat(self.ustarts, idx)
                hi[ne] = np.maximum.reduceat(self.uends, idx)
            self._xr = (lo, hi)
        return self._xr

    def __getitem__(self, i):
        if isinstance(i, (int, np.integer)):
            m = self.count()
            j = int(i)
            if j < 0:
                j += m
            if not 0 <= j < m:
                raise IndexError("element %d out of range for a family of %d" % (i, m))
            return _element(self, j)
        if isinstance(i, slice):
            return select(self, np.arange(self.count())[i])
        return select(self, i)

    def elements(self) -> list:
        return [self[i] for i in range(self.count())]

    def equals(self, other) -> bool:
        """Same count and element-wise equal runs (frame and quantum too; the extent is
        not compared, as for :meth:`RunSet.equals`)."""
        if not is_family(other) or other.ndim != self.ndim:
            return False
        if other.frame != self.frame or other.quantum != self.quantum:
            return False
        if other.count() != self.count():
            return False
        return (np.array_equal(self.elem_ptr, other.elem_ptr)
                and np.array_equal(self.ustarts, other.ustarts)
                and np.array_equal(self.uends, other.uends)
                and np.array_equal(self.box_lo[self.run_counts() > 0],
                                   other.box_lo[other.run_counts() > 0])
                and np.array_equal(self.box_shape, other.box_shape)
                and np.array_equal(self.row_ptr, other.row_ptr))

    def with_extent(self, extent) -> "RunFamily":
        """Same elements under another extent (each clipped to it); ``None`` drops it."""
        ext = _norm_extent(extent, self.ndim, self.quantum)
        out = _clip_parts(self, self.elem, self.coords, self.ustarts, self.uends, ext)
        return _build(_Meta(self.ndim, self.frame, self.quantum, ext), self.count(), *out)

    def to_dense(self, box=None):
        """``(m,) + shape`` boolean stack, one mask per element (small families / tests)."""
        return np.stack([r.to_dense(box) for r in self]) if self.count() else None

    # -- operators: single regions only ------------------------------------------
    def _no_operator(self, *_):
        raise TypeError("operators work on single regions; for a family use "
                        "union/intersection/difference/symmetric_difference with "
                        "family='each' or family='union'")

    __or__ = __and__ = __sub__ = __xor__ = __invert__ = _no_operator
    __ror__ = __rand__ = __rsub__ = __rxor__ = _no_operator


class _Meta:
    """ndim / frame / quantum / extent of a result."""
    __slots__ = ("ndim", "frame", "quantum", "extent")

    def __init__(self, ndim, frame, quantum, extent):
        self.ndim, self.frame, self.quantum, self.extent = ndim, frame, quantum, extent


def _meta(x):
    return _Meta(x.ndim, x.frame, x.quantum, x.extent)


def _check_meta(a, b):
    from .runset import _check_extents
    if a.ndim != b.ndim:
        raise ValueError("operands differ in ndim: %d vs %d" % (a.ndim, b.ndim))
    if a.frame != b.frame:
        raise ValueError("operands live in different frames; map one explicitly first")
    if a.quantum != b.quantum:
        raise ValueError("operands differ in quantum (%r vs %r)" % (a.quantum, b.quantum))
    _check_extents(a.extent, b.extent)


# ------------------------------------------------------------------ store helpers ---
def _no_native(nlead):
    """The error for ``native="on"`` when the native family path cannot run."""
    if _native.available() and not _native.has_family(nlead):
        return ValueError("the native family operations take 1 to %d leading axes"
                          % _native.MAX_LEAD)
    return RuntimeError("native layer unavailable: %s" % _native.status()["reason"])


def _build(meta, m, elem, coords, s, e, native="auto"):
    """Family from runs grouped by element: ``elem`` non-decreasing, runs of an element
    in ``(row, start)`` order and normalised; ``coords`` global leading coordinates.
    ``native="off"`` keeps it in numpy (so the numpy path of a family op is numpy only)."""
    nl = meta.ndim - 1
    m = int(m)
    n = len(s)
    if (m + 1) * max(nl, 1) > np.iinfo(np.intp).max // 8:
        raise MemoryError("a family of %d elements does not fit in memory" % m)
    if n:
        ends = np.flatnonzero(np.r_[elem[1:] != elem[:-1], True])
        starts = np.r_[0, ends[:-1] + 1]
        span = coords.max(axis=0) - coords.min(axis=0) + 1 if nl else None
        if nl and int(np.prod(span.astype(np.float64))) * len(starts) > K.MAX_ROWS:
            sp = (np.maximum.reduceat(coords, starts, axis=0)
                  - np.minimum.reduceat(coords, starts, axis=0) + 1)
            K.check_rows(int(np.prod(sp.astype(np.float64), axis=1).sum()),
                         "the element boxes of a family together")
    if native != "off" and _native.available() and n and _native.has_family(nl):
        out = _native.fam_build(m, nl, elem, coords, s, e)
        if out is not None:
            return RunFamily(meta.ndim, meta.frame, meta.quantum, meta.extent, *out)
    eptr = np.zeros(m + 1, np.int64)
    if n:
        np.cumsum(np.bincount(elem, minlength=m), out=eptr[1:])
    lo = np.zeros((m, nl), np.int64)
    shape = np.zeros((m, nl), np.int64)
    ne = np.flatnonzero(eptr[1:] > eptr[:-1])
    if len(ne):
        idx = eptr[ne]
        lo[ne] = np.minimum.reduceat(coords, idx, axis=0)
        shape[ne] = np.maximum.reduceat(coords, idx, axis=0) + 1 - lo[ne]
    nrows = np.prod(shape, axis=1, dtype=np.int64) if nl else np.ones(m, np.int64)
    nrows = np.where(eptr[1:] > eptr[:-1], nrows, 0).astype(np.int64)
    roff = np.zeros(m + 1, np.int64)
    np.cumsum(nrows + 1, out=roff[1:])
    if n:
        local = _local_rows(coords, lo[elem], shape[elem])
        cnt = np.bincount(roff[elem] + local + 1, minlength=int(roff[-1]))
        rptr = np.cumsum(cnt).astype(np.int64)
    else:
        rptr = np.zeros(int(roff[-1]), np.int64)
    return RunFamily(meta.ndim, meta.frame, meta.quantum, meta.extent, eptr, s, e, lo,
                     shape, roff, rptr)


def _local_rows(coords, lo, shape):
    """Row-major index of ``coords - lo`` in boxes of ``shape`` (per run)."""
    nl = coords.shape[1]
    local = np.zeros(len(coords), np.int64)
    for a in range(nl):
        local = local * shape[:, a] + (coords[:, a] - lo[:, a])
    return local


def _coords_of(F):
    """Global leading coordinates of every run from the per-element row index."""
    nl = F.nlead
    n = F.run_count()
    if not n:
        return np.zeros((0, nl), np.int64)
    rp = F.row_ptr
    pos = np.repeat(np.arange(len(rp) - 1, dtype=np.int64), np.diff(rp))
    elem = F.elem
    local = pos - F.row_off[elem]
    out = np.empty((n, nl), np.int64)
    shp = F.box_shape[elem]
    for a in reversed(range(nl)):
        out[:, a] = local % shp[:, a] + F.box_lo[elem, a]
        local = local // shp[:, a]
    return out


def _element(F, i) -> RunSet:
    a, b = int(F.elem_ptr[i]), int(F.elem_ptr[i + 1])
    nl = F.nlead
    lo = tuple(int(v) for v in F.box_lo[i])
    shp = tuple(int(v) for v in F.box_shape[i])
    s = F.ustarts[a:b]
    e = F.uends[a:b]
    if F.extent is None and b > a:
        r0 = int(F.row_off[i])
        nr = int(np.prod(shp)) if nl else 1
        ptr = F.row_ptr[r0:r0 + nr + 1] - a
        out = RunSet(F.ndim, None, s, e, K.KeySpace(lo, shp), F.frame, F.quantum, None,
                     ptr=ptr)
        return out
    if b == a:
        return RunSet.empty(F.ndim, extent=F.extent, frame=F.frame, quantum=F.quantum)
    coords = F.coords[a:b]
    space = K.KeySpace(lo, shp)
    keys = K.encode(coords, space)
    return RunSet._finish(F.ndim, keys, s, e, space, F.frame, F.quantum, F.extent,
                          normalized=True)


def _clip_parts(F, elem, coords, s, e, ext):
    """Runs (grouped by element) clipped to ``ext`` (``None``: unchanged)."""
    if ext is None or not len(s):
        return elem, coords, s, e
    keep = np.ones(len(s), bool)
    for a, (lo, hi) in enumerate(ext[:-1]):
        keep &= (coords[:, a] >= lo) & (coords[:, a] < hi)
    x0, x1 = _extent_x_units(ext, F.quantum)
    s2 = np.maximum(s, x0)
    e2 = np.minimum(e, x1)
    keep &= e2 > s2
    if keep.all():
        return elem, coords, s2, e2
    return elem[keep], coords[keep], s2[keep], e2[keep]


# --------------------------------------------------------------------- predicates ---
def count(F) -> int:
    """Element count of a family (a single region is refused: it is not a count)."""
    if not is_family(F):
        raise TypeError("count() takes a region family; a single region is not a family "
                        "(use family_of(region) to make one)")
    return F.count()


def is_empty(X, family=None):
    """Single region: no runs.  Family: ``family='each'`` -> boolean per element,
    ``family='union'`` -> whether every element is empty; ``None`` raises."""
    check_mode(family)
    if is_family(X):
        if family is None:
            refuse("is_empty")
        rc = X.run_counts() == 0
        return rc if family == "each" else bool(rc.all())
    return len(X) == 0


def is_disjoint(F) -> bool:
    """True when no two elements share a point of positive measure (then areas add up
    and the family converts to a label image without overlap)."""
    if not is_family(F):
        raise TypeError("is_disjoint takes a region family")
    if F.count() < 2:
        return True
    tot = int(np.sum(F.uends - F.ustarts))
    u = union_all(F)
    return tot == int(np.sum(u.uends - u.ustarts))


def is_connected(X, connectivity=None, family=None):
    """Exactly one connected component (an empty region is not connected).  Family:
    ``family='each'`` -> per element, ``'union'`` -> of the merged region."""
    check_mode(family)
    if is_family(X):
        if family is None:
            refuse("is_connected")
        if family == "union":
            return is_connected(union_all(X), connectivity)
        return np.array([is_connected(r, connectivity) for r in X], bool)
    return count(connection(X, connectivity)) == 1


# ------------------------------------------------------------------ restructure ---
def family_of(*regions, ndim=None):
    """Family of the given single regions, in order (``family_of(R)`` has length 1)."""
    if len(regions) == 1 and isinstance(regions[0], (list, tuple)):
        regions = tuple(regions[0])
    return RunFamily.from_runsets(regions, ndim=ndim)


def only(F) -> RunSet:
    """The one region of a family of length one (``ValueError`` otherwise)."""
    if not is_family(F):
        raise TypeError("only() takes a region family")
    if F.count() != 1:
        raise ValueError("only() needs a family of exactly one element, got %d" % F.count())
    return F[0]


def select(F, index) -> RunFamily:
    """Elements at ``index`` (integer array, or a boolean mask of length ``count``), in
    the order given (duplicates allowed)."""
    if not is_family(F):
        raise TypeError("select takes a region family")
    idx = np.asarray(index)
    m = F.count()
    if idx.dtype == bool:
        if idx.shape != (m,):
            raise ValueError("boolean selection needs %d entries, got %r" % (m, idx.shape))
        idx = np.flatnonzero(idx)
    idx = idx.astype(np.int64).reshape(-1)
    if len(idx) and (idx.min() < -m or idx.max() >= m):
        raise IndexError("selection out of range for a family of %d" % m)
    idx = np.where(idx < 0, idx + m, idx)
    return _gather(F, idx)


def _ranges(starts, lens):
    """Concatenated ``arange(starts[i], starts[i] + lens[i])``."""
    lens = np.asarray(lens, np.int64)
    tot = int(lens.sum())
    if not tot:
        return np.zeros(0, np.int64)
    off = np.zeros(len(lens), np.int64)
    np.cumsum(lens[:-1], out=off[1:])
    return np.repeat(np.asarray(starts, np.int64) - off, lens) + np.arange(tot)


def _gather(F, idx):
    ep = F.elem_ptr
    rl = np.diff(ep)[idx]
    ri = _ranges(ep[idx], rl)
    new_ep = np.zeros(len(idx) + 1, np.int64)
    np.cumsum(rl, out=new_ep[1:])
    rlen = (np.diff(F.row_off))[idx]
    pi = _ranges(F.row_off[idx], rlen)
    new_ro = np.zeros(len(idx) + 1, np.int64)
    np.cumsum(rlen, out=new_ro[1:])
    rp = F.row_ptr[pi] - np.repeat(ep[idx] - new_ep[:-1], rlen)
    out = RunFamily(F.ndim, F.frame, F.quantum, F.extent, new_ep, F.ustarts[ri],
                    F.uends[ri], F.box_lo[idx], F.box_shape[idx], new_ro, rp)
    out._pix = F._pix
    return out


def drop_empty(F) -> RunFamily:
    """The non-empty elements, in order."""
    return select(F, F.run_counts() > 0)


def concat(*families) -> RunFamily:
    """Elements of the families one after another (count = sum of counts)."""
    fams = list(families)
    if len(fams) == 1 and isinstance(fams[0], (list, tuple)):
        fams = list(fams[0])
    if not fams:
        raise ValueError("concat needs at least one family")
    for f in fams:
        if not is_family(f):
            raise TypeError("concat joins region families; wrap a region with family_of()")
    for f in fams[1:]:
        _check_meta(fams[0], f)
    f0 = fams[0]
    ep = [np.zeros(1, np.int64)]
    ro = [np.zeros(1, np.int64)]
    rp, s, e, lo, shp = [], [], [], [], []
    nrun = nrow = 0
    for f in fams:
        ep.append(f.elem_ptr[1:] + nrun)
        ro.append(f.row_off[1:] + nrow)
        rp.append(f.row_ptr + nrun)
        s.append(f.ustarts)
        e.append(f.uends)
        lo.append(f.box_lo)
        shp.append(f.box_shape)
        nrun += f.run_count()
        nrow += len(f.row_ptr)
    return RunFamily(f0.ndim, f0.frame, f0.quantum, f0.extent, np.concatenate(ep),
                     np.concatenate(s), np.concatenate(e), np.concatenate(lo),
                     np.concatenate(shp), np.concatenate(ro), np.concatenate(rp))


def sort_by(F, feature, reverse=False) -> RunFamily:
    """Elements ordered by a feature (name of :func:`features` or an array of ``count``
    values); stable, so ties keep their order.  Empty elements (NaN features) go last."""
    v = _feature_values(F, feature)
    key = -v if reverse else v
    order = np.argsort(np.where(np.isnan(key), np.inf, key), kind="stable")
    return select(F, order)


def select_shape(F, feature, lo, hi) -> RunFamily:
    """Elements whose feature lies in the closed range ``[lo, hi]`` (order kept;
    ``lo > hi`` raises; empty elements have NaN features and are never selected)."""
    if lo > hi:
        raise ValueError("select_shape: lo > hi (%r > %r)" % (lo, hi))
    v = _feature_values(F, feature)
    return select(F, (v >= lo) & (v <= hi))


# ----------------------------------------------------------------------- features ---
def _moment_parts(F, native="auto"):
    """Exact per-element sums: area (units), sum of (s + e)(e - s) (units^2) and per
    leading axis sum of row * length; ``None`` for the moments when int64 could
    overflow (then float sums are used, in run order)."""
    m = F.count()
    n = F.run_count()
    if not n:
        z = np.zeros(m, np.int64)
        return z, z.copy(), np.zeros((m, F.nlead), np.int64), True
    L = int(np.sum(F.uends - F.ustarts))
    M = int(max(np.abs(F.ustarts).max(), np.abs(F.uends).max()))
    C = 0
    for a in range(F.nlead):
        C = max(C, int(np.abs(F.box_lo[:, a]).max() + F.box_shape[:, a].max()))
    exact = 2 * M * L < _I64_SAFE and C * L < _I64_SAFE
    if exact and native != "off" and _native.available() and _native.has_family(F.nlead):
        out = _native.fam_moments(F)
        if out is not None:
            return out + (True,)
    ln = F.uends - F.ustarts
    ep = F.elem_ptr
    cs = np.zeros(n + 1, np.int64)
    np.cumsum(ln, out=cs[1:])
    area = cs[ep[1:]] - cs[ep[:-1]]
    if exact:
        mx = (F.ustarts + F.uends) * ln
        np.cumsum(mx, out=cs[1:])
        sx = cs[ep[1:]] - cs[ep[:-1]]
        sc = np.zeros((m, F.nlead), np.int64)
        for a in range(F.nlead):
            np.cumsum(F.coords[:, a] * ln, out=cs[1:])
            sc[:, a] = cs[ep[1:]] - cs[ep[:-1]]
        return area, sx, sc, True
    lf = ln.astype(np.float64)
    sx = np.bincount(F.elem, (F.ustarts.astype(np.float64) + F.uends) * lf, minlength=m)
    sc = np.stack([np.bincount(F.elem, F.coords[:, a] * lf, minlength=m)
                   for a in range(F.nlead)], axis=1).reshape(m, F.nlead)
    return area, sx, sc, False


def area(X, family=None, native="auto"):
    """Measure (sum of run lengths times the pitches).  Family: ``'each'`` -> array per
    element, ``'union'`` -> area of the merged region."""
    check_mode(family)
    if is_family(X):
        if family is None:
            refuse("area")
        if family == "union":
            return union_all(X).area()
        a = _moment_parts(X, native)[0]
        return a * (X.quantum * float(np.prod(X.frame.pitch)))
    return X.area()


def bbox(X, family=None):
    """Bounding box in run coordinates.  Single region: ``((lo, hi), ...)`` or ``None``.
    Family ``'each'``: arrays ``(lo, hi)`` of shape ``(count, ndim)``, NaN for empty
    elements; ``'union'``: the box of the merged region."""
    check_mode(family)
    if is_family(X):
        if family is None:
            refuse("bbox")
        if family == "union":
            return union_all(X).bbox()
        m = X.count()
        lo = np.full((m, X.ndim), np.nan)
        hi = np.full((m, X.ndim), np.nan)
        ne = X.run_counts() > 0
        lo[ne, :-1] = X.box_lo[ne]
        hi[ne, :-1] = X.box_lo[ne] + X.box_shape[ne]
        xl, xh = X.x_ranges()
        lo[ne, -1] = xl[ne] * X.quantum
        hi[ne, -1] = xh[ne] * X.quantum
        return lo, hi
    return X.bbox()


def _centroid_from(F, parts):
    area_u, sx, sc, _ = parts
    m = F.count()
    out = np.full((m, F.ndim), np.nan)
    ne = area_u > 0
    a = area_u[ne].astype(np.float64)
    for ax in range(F.nlead):
        out[ne, ax] = sc[ne, ax] / a + 0.5
    out[ne, -1] = sx[ne] / (2.0 * a) * F.quantum
    return out


def centroid(X, family=None, native="auto"):
    """Centre of mass in run coordinates (a row ``c`` is the band ``[c, c + 1)``, so its
    centre is ``c + 0.5``).  Family ``'each'``: ``(count, ndim)`` array, NaN rows for
    empty elements; ``'union'``: of the merged region.  Single region: tuple or None."""
    check_mode(family)
    if is_family(X):
        if family is None:
            refuse("centroid")
        if family == "union":
            return centroid(union_all(X))
        return _centroid_from(X, _moment_parts(X, native))
    F = family_of(X)
    c = _centroid_from(F, _moment_parts(F, native))[0]
    return None if np.isnan(c[0]) else tuple(float(v) for v in c)


def features(F, native="auto") -> dict:
    """Per-element features in one pass: ``area``, ``runs``, ``lo<i>`` / ``hi<i>`` /
    ``size<i>`` (bounding box along axis ``i``), ``center<i>`` (centroid).  Coordinates are
    run coordinates; empty elements get NaN (area 0, runs 0)."""
    if not is_family(F):
        raise TypeError("features() takes a region family")
    parts = _moment_parts(F, native)
    out = {"area": parts[0] * (F.quantum * float(np.prod(F.frame.pitch))),
           "runs": F.run_counts().astype(np.float64)}
    lo, hi = bbox(F, family="each")
    cen = _centroid_from(F, parts)
    for a in range(F.ndim):
        out["lo%d" % a] = lo[:, a]
        out["hi%d" % a] = hi[:, a]
        out["size%d" % a] = hi[:, a] - lo[:, a]
        out["center%d" % a] = cen[:, a]
    return out


def _feature_values(F, feature):
    if isinstance(feature, str):
        f = features(F)
        if feature not in f:
            raise ValueError("unknown feature %r (known: %s)" % (feature, ", ".join(sorted(f))))
        return f[feature]
    v = np.asarray(feature, np.float64).reshape(-1)
    if len(v) != F.count():
        raise ValueError("feature values need %d entries, got %d" % (F.count(), len(v)))
    return v


# -------------------------------------------------------------------- merge ops ---
def _space_of(*xs):
    """Common key space: the extent box, or the union of the boxes."""
    ext = xs[0].extent
    if ext is not None:
        return _extent_space(ext)
    lo, hi = None, None
    for x in xs:
        if is_family(x):
            ne = x.run_counts() > 0
            if not ne.any():
                continue
            l = x.box_lo[ne].min(axis=0)
            h = (x.box_lo[ne] + x.box_shape[ne]).max(axis=0)
        else:
            if not len(x):
                continue
            l, h = K.bounds_of(x.keys, x.space)
            l, h = np.asarray(l), np.asarray(h)
        lo = l if lo is None else np.minimum(lo, l)
        hi = h if hi is None else np.maximum(hi, h)
    if lo is None:
        return K.empty_space(xs[0].ndim - 1)
    return K.space_from_bounds(lo, hi)


def union_all(F, native="auto") -> RunSet:
    """Merge every element into one region (an empty family gives the empty region)."""
    if not is_family(F):
        raise TypeError("union_all takes a region family")
    if not F.run_count():
        return RunSet.empty(F.ndim, extent=F.extent, frame=F.frame, quantum=F.quantum)
    space = _space_of(F)
    # the C union reads a dense row table over ``space``; past MAX_ROWS rows the NumPy
    # sweep (which needs none) gives the same result
    if native != "off" and _native.available() and _native.has_family(F.nlead) \
            and K.fits(space.size):
        out = _native.fam_union_all(F, space)
        if out is not None:
            p, s, e = out
            r = RunSet(F.ndim, None, s, e, space, F.frame, F.quantum, F.extent, ptr=p)
            if F.extent is None:
                return RunSet._finish(F.ndim, r.keys, s, e, space, F.frame, F.quantum,
                                      None, normalized=True)
            return r
    keys = K.encode(F.coords, space)
    k, s, e = _normalize(keys, F.ustarts, F.uends)
    return RunSet._finish(F.ndim, k, s, e, space, F.frame, F.quantum, F.extent,
                          normalized=True)


def intersection_all(F) -> RunSet:
    """Points in every element.  An empty family gives the whole extent (raises without
    an extent: there is no whole space)."""
    if not is_family(F):
        raise TypeError("intersection_all takes a region family")
    m = F.count()
    if m == 0:
        if F.extent is None:
            raise ValueError("intersection_all of an empty family needs an extent")
        return RunSet.full(F.extent, frame=F.frame, quantum=F.quantum)
    space = _space_of(F)
    keys = K.encode(F.coords, space)
    k, s, e = _sweep([(keys, F.ustarts, F.uends, 1)], lambda c: c == m)
    return RunSet._finish(F.ndim, k, s, e, space, F.frame, F.quantum, F.extent,
                          normalized=True)


# ------------------------------------------------------------- element-wise set ops ---
def setop(name, a, b, family=None, native="auto"):
    """Dispatch of the binary set operations over regions and families (type rules)."""
    check_mode(family)
    fa, fb = is_family(a), is_family(b)
    if not (fa or fb):
        return None
    if family is None:
        refuse(name)
    if family == "union":
        ua = union_all(a, native) if fa else a
        ub = union_all(b, native) if fb else b
        from . import runset as RS
        return getattr(RS, name)(ua, ub, native=native)
    _check_meta(a, b)
    if fa and fb and a.count() != b.count():
        raise ValueError("element-wise %s needs equal counts, got %d and %d (a family of "
                         "one is not broadcast; use only() for its region)"
                         % (name, a.count(), b.count()))
    return _setop_each(name, a, b, native)


def _setop_each(name, a, b, native):
    op, keep, wb = _OPS[name]
    meta = _meta(a)
    if native != "off" and _native.available() and _native.has_family(a.nlead):
        out = _native.fam_setop(a, b, op)
        if out is not None:
            return RunFamily(meta.ndim, meta.frame, meta.quantum, meta.extent, *out)
    if native == "on":
        raise _no_native(a.nlead)
    m = a.count() if is_family(a) else b.count()
    space = _space_of(a, b)
    S = max(space.size, 1)
    if m * S >= _I64_SAFE:     # pragma: no cover - astronomically large
        raise ValueError("family too large for one composite key space")
    pa = _composite(a, b, m, space, S, name, left=True)
    pb = _composite(b, a, m, space, S, name, left=False)
    k, s, e = _sweep([pa + (1,), pb + (wb,)], keep)
    elem = k // S
    coords = K.decode(k % S, space)
    return _build(meta, m, elem, coords, s, e, native)


def _composite(x, other, m, space, S, name, left):
    """Composite keys ``element * S + row`` of one operand (a single region is repeated
    for every element: only the rows the result can use, for intersection and for the
    subtrahend of a difference)."""
    if is_family(x):
        return (x.elem * S + K.encode(x.coords, space), x.ustarts, x.uends)
    keys = K.recode(x.keys, x.space, space) if len(x) else np.zeros(0, np.int64)
    restrict = name == "intersection" or (name == "difference" and not left)
    if not restrict or not is_family(other):
        rep = np.repeat(np.arange(m, dtype=np.int64), len(keys))
        return (rep * S + np.tile(keys, m), np.tile(x.ustarts, m), np.tile(x.uends, m))
    # rows of the region inside each element's box (other is the family)
    rk = keys
    ne = np.flatnonzero(other.run_counts() > 0)
    el, ck, cs, ce = [], [], [], []
    rows = K.decode(rk, space) if len(rk) else np.zeros((0, space.nlead), np.int64)
    # sweep elements by their first-axis range: runs of x with row0 in [lo0, hi0)
    order = np.argsort(rows[:, 0], kind="stable") if len(rk) else np.zeros(0, np.int64)
    r0 = rows[order, 0] if len(rk) else np.zeros(0, np.int64)
    lo0 = other.box_lo[ne, 0]
    hi0 = lo0 + other.box_shape[ne, 0]
    a_ = np.searchsorted(r0, lo0, "left")
    b_ = np.searchsorted(r0, hi0, "left")
    idx = order[_ranges(a_, b_ - a_)]
    eid = np.repeat(ne, b_ - a_)
    if space.nlead > 1 and len(idx):
        ok = np.ones(len(idx), bool)
        for ax in range(1, space.nlead):
            c = rows[idx, ax]
            ok &= (c >= other.box_lo[eid, ax]) & (c < other.box_lo[eid, ax]
                                                  + other.box_shape[eid, ax])
        idx, eid = idx[ok], eid[ok]
    return (eid * S + rk[idx], x.ustarts[idx], x.uends[idx])


# --------------------------------------------------------------------- connection ---
def _conn_k(nlead, connectivity):
    """Connectivity -> the largest number of axes that may differ between adjacent
    pixels (2-D: 4 -> 1, 8 -> 2; 3-D: 6 -> 1, 18 -> 2, 26 -> 3)."""
    nd = nlead + 1
    if connectivity is None:
        return nd
    table = {2: {4: 1, 8: 2}, 3: {6: 1, 18: 2, 26: 3}}
    if nd in table:
        if connectivity not in table[nd]:
            raise ValueError("connectivity for %d-D must be one of %s"
                             % (nd, sorted(table[nd])))
        return table[nd][connectivity]
    k = int(connectivity)
    if not 1 <= k <= nd:
        raise ValueError("connectivity for %d-D: give the number of axes (1..%d)" % (nd, nd))
    return k


def _offsets(nlead):
    """Leading offsets in {-1, 0, 1}^nlead that are lexicographically positive."""
    import itertools
    out = []
    for d in itertools.product((-1, 0, 1), repeat=nlead):
        nz = [v for v in d if v]
        if nz and nz[0] > 0:
            out.append(d)
    return out


def element_adjacency(F, connectivity=None) -> dict:
    """Which elements of a family touch, and how much.

    Two elements are adjacent when a run of one and a run of the other are adjacent by
    the rule of :func:`connection` (``connectivity``, default all neighbours), or when
    they overlap.  Returns ``pairs`` (``(k, 2)``, ``i < j``, sorted), ``contact`` (the
    measure of the faces between the two solids: overlap lengths of runs in rows one
    step apart along a leading axis, plus 1 for each row where a run of one ends exactly
    where a run of the other starts; 0 for elements that meet only at an edge or a
    corner) and ``overlap`` (the volume of their intersection), in run coordinates.
    Exact on the runs, so real endpoints count."""
    if not is_family(F):
        raise TypeError("element_adjacency takes a region family")
    nl = F.nlead
    k = _conn_k(nl, connectivity)
    n = F.run_count()
    empty = {"pairs": np.zeros((0, 2), np.int64), "contact": np.zeros(0),
             "overlap": np.zeros(0)}
    if n == 0 or F.count() < 2:
        return empty
    elem = F.elem
    c = F.coords - F.coords.min(axis=0) + 1
    span = c.max(axis=0) + 2
    s = F.ustarts.astype(np.int64)
    e = F.uends.astype(np.int64)
    key = np.zeros(n, np.int64)
    for a in range(nl):
        key = key * int(span[a]) + c[:, a]
    order = np.lexsort((s, key))
    key, s, e, elem = key[order], s[order], e[order], elem[order]
    ukey, gstart = np.unique(key, return_index=True)
    gend = np.r_[gstart[1:], n]
    rank = np.searchsorted(ukey, key)
    lo_s = int(s.min())
    width = int(e.max()) - lo_s + 2
    pos = rank * width + (s - lo_s)          # sorted, so ranges are found by bisection
    maxlen = int((e - s).max())
    stride = np.array([int(np.prod(span[a + 1:])) for a in range(nl)], np.int64)
    out_i, out_j, out_c, out_o = [], [], [], []
    for off in itertools.product((-1, 0, 1), repeat=nl):
        m = sum(1 for v in off if v)
        nz = [v for v in off if v]
        if m > k or (nz and nz[0] < 0):
            continue
        tk = key + int(np.dot(off, stride))
        r = np.searchsorted(ukey, tk)
        r = np.minimum(r, len(ukey) - 1)
        ok = ukey[r] == tk
        closed = m < k
        lo = np.searchsorted(pos, r * width + (s - maxlen - lo_s), side="left")
        hi = np.searchsorted(pos, r * width + (e - lo_s), side="right" if closed else "left")
        lo = np.where(ok, np.maximum(lo, gstart[r]), 0)    # stay inside the target row
        hi = np.where(ok, np.minimum(hi, gend[r]), 0)
        if m == 0:
            lo = np.maximum(lo, np.arange(n) + 1)
        cnt = np.maximum(hi - lo, 0)
        a = np.repeat(np.arange(n), cnt)
        b = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt) + np.repeat(lo, cnt)
        meet = np.minimum(e[a], e[b]) - np.maximum(s[a], s[b])
        keep = (meet >= 0 if closed else meet > 0) & (elem[a] != elem[b])
        a, b, meet = a[keep], b[keep], meet[keep]
        if m == 0:
            con = ((e[a] == s[b]) | (e[b] == s[a])).astype(np.float64)
            ov = np.maximum(meet, 0) * F.quantum
        else:
            con = np.maximum(meet, 0) * F.quantum if m == 1 else np.zeros(len(a))
            ov = np.zeros(len(a))
        out_i.append(elem[a])
        out_j.append(elem[b])
        out_c.append(con)
        out_o.append(ov)
    i, j = np.concatenate(out_i), np.concatenate(out_j)
    if not len(i):
        return empty
    lo_e, hi_e = np.minimum(i, j), np.maximum(i, j)
    pk = lo_e * F.count() + hi_e
    up, inv = np.unique(pk, return_inverse=True)
    return {"pairs": np.stack([up // F.count(), up % F.count()], axis=1),
            "contact": np.bincount(inv, np.concatenate(out_c), len(up)),
            "overlap": np.bincount(inv, np.concatenate(out_o), len(up))}


def connection(X, connectivity=None, native="auto", family=None) -> RunFamily:
    """Connected components of a region as a family.

    Adjacency of two runs (real endpoints): their rows differ by at most 1 on every
    leading axis, ``m`` leading axes differ (``m >= 1``; runs of one row are never adjacent
    -- normal form keeps a positive gap between them), and with ``k`` the connectivity's
    axis count (2-D: 4 -> 1, 8 -> 2; 3-D: 6 -> 1, 18 -> 2, 26 -> 3): ``m < k`` needs the
    closed intervals to meet (``max(start) <= min(end)``, so runs that only touch at a real
    endpoint connect), ``m == k`` needs an overlap of positive length, ``m > k`` is never
    adjacent.  On pixel-boundary sets this is the usual 4/8 (6/18/26) connectivity.
    Default: 8 in 2-D, 26 in 3-D.

    Output order: by each component's first run (row-major leading coordinates, then
    start), i.e. ``(row, column)`` order in 2-D and ``(z, y, x)`` in 3-D.  The components
    are disjoint, non-adjacent and their union is ``X``.  An empty region gives an empty
    family.  A family input needs ``family='union'`` (merge, then split)."""
    check_mode(family)
    if is_family(X):
        if family is None:
            refuse("connection")
        if family == "each":
            raise ValueError("connection with family='each' would not keep the count; "
                             "use family='union' or split elements one by one")
        X = union_all(X, native)
    if not isinstance(X, RunSet):
        raise TypeError("connection takes a RunSet")
    k = _conn_k(X.nlead, connectivity)
    n = len(X)
    meta = _meta(X)
    if n == 0:
        return RunFamily.empty(0, X.ndim, extent=X.extent, frame=X.frame, quantum=X.quantum)
    if native != "off" and _native.available() and _native.has_family(X.nlead) \
            and K.fits(X.space.size):
        out = _native.connection(X, k)
        if out is not None:
            return RunFamily(meta.ndim, meta.frame, meta.quantum, meta.extent, *out)
    if native == "on":
        raise RuntimeError("native layer unavailable: %s" % _native.status()["reason"])
    lab = _components(X, k)
    roots = np.flatnonzero(lab == np.arange(n))
    comp = np.searchsorted(roots, lab)
    order = np.argsort(comp, kind="stable")
    coords = X.rows()
    out = _build(meta, len(roots), comp[order], coords[order], X.ustarts[order],
                 X.uends[order], native)
    out._pix = X._pix
    return out


def _adjacent_pairs(X, k):
    """Pairs ``(a, b)`` of adjacent runs (``a`` in the earlier row)."""
    keys = X.keys
    s, e = X.ustarts, X.uends
    space = X.space
    pmin = int(s.min())
    span = int(e.max()) - pmin + 2
    if (space.size + 1) * span >= _I64_SAFE:    # pragma: no cover
        raise ValueError("region too wide for the vectorised connection")
    ce = keys * span + (e - pmin)
    cs_ = keys * span + (s - pmin)
    coords = X.rows()
    A, B = [], []
    for d in _offsets(X.nlead):
        m = sum(1 for v in d if v)
        if m > k:
            continue
        touch = m < k
        tc = coords + np.asarray(d, np.int64)
        ok = np.ones(len(keys), bool)
        for ax in range(X.nlead):
            ok &= (tc[:, ax] >= space.origin[ax]) & (tc[:, ax] < space.origin[ax]
                                                     + space.shape[ax])
        ai = np.flatnonzero(ok)
        if not len(ai):
            continue
        tk = K.encode(tc[ai], space)
        if touch:
            lo = np.searchsorted(ce, tk * span + (s[ai] - pmin), "left")
            hi = np.searchsorted(cs_, tk * span + (e[ai] - pmin), "right")
        else:
            lo = np.searchsorted(ce, tk * span + (s[ai] - pmin), "right")
            hi = np.searchsorted(cs_, tk * span + (e[ai] - pmin), "left")
        cnt = np.maximum(hi - lo, 0)
        A.append(np.repeat(ai, cnt))
        B.append(_ranges(lo, cnt))
    if not A:
        z = np.zeros(0, np.int64)
        return z, z.copy()
    return np.concatenate(A), np.concatenate(B)


def _components(X, k):
    """Label per run = smallest run index of its component (hook and shortcut)."""
    n = len(X)
    a, b = _adjacent_pairs(X, k)
    lab = np.arange(n, dtype=np.int64)
    if not len(a):
        return lab
    while True:
        la, lb = lab[a], lab[b]
        mn = np.minimum(la, lb)
        new = lab.copy()
        np.minimum.at(new, la, mn)
        np.minimum.at(new, lb, mn)
        while True:
            nn = new[new]
            if np.array_equal(nn, new):
                break
            new = nn
        if np.array_equal(new, lab):
            return lab
        lab = new


# ------------------------------------------------------------------ label images ---
def from_labels(labels, *, count=None, frame=None, quantum=None, extent=True,
                native="auto") -> RunFamily:
    """Label image (non-negative integers, 0 = background) -> family.  Element ``i`` is
    label ``i + 1``; ``count`` defaults to the largest label, and labels with no pixel are
    empty elements, so ``to_labels(from_labels(L))`` gives ``L`` back.  The extent is the
    array box (``extent=False``: none)."""
    L = np.asarray(labels)
    if L.ndim < 2:
        raise ValueError("labels need at least two axes")
    if L.dtype.kind not in "iub":
        raise TypeError("labels must be an integer array")
    ext = tuple((0, n) for n in L.shape) if extent is True else (None if extent is False
                                                                  else extent)
    ndim, fr, q, ext = RunSet._prepare(L.ndim, frame, quantum, ext)
    meta = _Meta(ndim, fr, q, ext)
    mx = int(L.max()) if L.size else 0
    if L.size and int(L.min()) < 0:
        raise ValueError("labels must be non-negative")
    m = mx if count is None else int(count)
    if m < mx:
        raise ValueError("count %d is below the largest label %d" % (m, mx))
    W = L.shape[-1]
    upp = _units_per_pixel(q)
    lead = L.shape[:-1]
    if native != "off" and _native.available() and _native.has_family(len(lead)) and L.size:
        out = _native.from_labels(L.reshape(-1, W), lead, upp, m)
        if out is not None:
            fam = RunFamily(ndim, fr, q, ext, *out)
            fam._pix = True
            return fam if ext is None or ext == tuple((0, n) for n in L.shape) else \
                fam.with_extent(ext)
    if native == "on":
        raise _no_native(len(lead))
    flat = L.reshape(-1, W).astype(np.int64)
    rows = flat.shape[0]
    pad = np.zeros((rows, W + 2), np.int64)
    pad[:, 1:-1] = flat
    ch = pad[:, 1:] != pad[:, :-1]                 # boundary before padded column c + 1
    r, c = np.nonzero(ch)
    v = pad[r, c + 1]
    st = np.flatnonzero(v != 0)
    rr = r[st]
    xs = c[st]
    xe = c[st + 1]                                  # the next boundary is in the same row
    lab = v[st]
    order = np.argsort(lab, kind="stable")
    rr, xs, xe, lab = rr[order], xs[order], xe[order], lab[order]
    coords = np.stack(np.unravel_index(rr, lead), axis=1).astype(np.int64).reshape(-1,
                                                                                  len(lead))
    out = _build(meta, m, lab - 1, coords, xs.astype(np.int64) * upp,
                 xe.astype(np.int64) * upp, native)
    out._pix = True
    if ext is not None and ext != tuple((0, n) for n in L.shape):
        out = out.with_extent(ext)
    return out


def to_labels(F, overlap="error", box=None, native="auto") -> np.ndarray:
    """Family -> label image (element ``i`` painted with ``i + 1``, background 0) over
    ``box`` (default: the extent).  ``overlap``: ``"error"`` (default) raises when two
    elements share a pixel, ``"first"`` keeps the lowest element index, ``"last"`` the
    highest.  Endpoints must lie on pixel boundaries."""
    if not is_family(F):
        raise TypeError("to_labels takes a region family")
    if overlap not in ("error", "first", "last"):
        raise ValueError("overlap must be 'error', 'first' or 'last'")
    box = F.extent if box is None else _norm_extent(box, F.ndim, F.quantum)
    if box is None:
        raise ValueError("to_labels needs an extent or an explicit box")
    if not F.on_pixel_boundaries():
        raise ValueError("endpoints are not on pixel boundaries; snap the elements first")
    q = F.quantum
    upp = _units_per_pixel(q)
    bx0, bx1 = _extent_x_units(box, q)
    if bx0 % upp or bx1 % upp:
        raise ValueError("the box must have integer last-axis bounds")
    lead = _extent_space(box)
    W = (bx1 - bx0) // upp
    m = F.count()
    dt = np.int32 if m < 2 ** 31 - 1 else np.int64
    shape = tuple(lead.shape) + (W,)
    if native != "off" and _native.available() and _native.has_family(F.nlead) and m and W > 0:
        out = _native.to_labels(F, lead, bx0 // upp, W, upp, overlap, dt)
        if out is not None:
            if isinstance(out, str):
                raise ValueError(out)
            return out.reshape(shape)
    if native == "on":
        raise _no_native(F.nlead)
    lab = np.zeros(int(lead.size) * W, dt)
    if not F.run_count() or W <= 0:
        return lab.reshape(shape)
    coords = F.coords
    ok = np.ones(len(coords), bool)
    for a in range(F.nlead):
        ok &= (coords[:, a] >= lead.origin[a]) & (coords[:, a] < lead.origin[a]
                                                  + lead.shape[a])
    ps = np.clip(F.ustarts // upp - bx0 // upp, 0, W)
    pe = np.clip(F.uends // upp - bx0 // upp, 0, W)
    ok &= pe > ps
    rows = K.encode(coords[ok], lead)
    ps, pe, el = ps[ok], pe[ok], F.elem[ok]
    ln = pe - ps
    pix = _ranges(rows * W + ps, ln)
    val = np.repeat(el + 1, ln).astype(dt)
    if overlap == "error":
        if len(pix) and np.bincount(pix, minlength=len(lab)).max() > 1:
            raise ValueError("elements overlap; pass overlap='first' or 'last'")
        lab[pix] = val
        return lab.reshape(shape)
    order = np.argsort(pix, kind="stable")
    ps_ = pix[order]
    vs = val[order]
    if overlap == "first":
        keep = np.ones(len(ps_), bool)
        keep[1:] = ps_[1:] != ps_[:-1]
    else:
        keep = np.ones(len(ps_), bool)
        keep[:-1] = ps_[1:] != ps_[:-1]
    lab[ps_[keep]] = vs[keep]
    return lab.reshape(shape)


# ------------------------------------------------------------ per-element morph ---
#: Largest atlas (pixels of its box) handed to one engine call; bigger batches are split.
ATLAS_MAX_PIXELS = 1 << 24


def morph_each(F, se, seq, *, path="auto", dense_threshold=None, native="auto", info=None,
               border="ignore"):
    """Apply the single-region operations ``seq`` (tuple of ``"dilate"`` / ``"erode"``)
    to every element in one batch (see the module docstring).  Returns a family."""
    from . import morph as M
    from .se import StructElem
    if not isinstance(se, StructElem):
        raise TypeError("expected a StructElem")
    if se.ndim != F.ndim:
        raise ValueError("element ndim %d != family ndim %d" % (se.ndim, F.ndim))
    M._check_border(border)
    m = F.count()
    meta = _meta(F)
    fill = F.extent is not None and border == "ignore" and "erode" in seq
    rec = {"op": "+".join(seq), "count": m, "batches": 0, "engines": [],
           "se": M._se_record(se)}
    if fill:
        rec["border"] = "ignore"
        if not se.contains_origin():
            return _morph_each_loop(F, se, seq, path, dense_threshold, native, info, rec)
    ne = np.flatnonzero(F.run_counts() > 0)
    if not len(ne):
        if info is not None:
            info.clear()
            info.update(rec)
        return RunFamily.empty(m, F.ndim, extent=F.extent, frame=F.frame,
                               quantum=F.quantum)
    lead_r, xr = se.reach()
    k = len(seq)
    upp = _units_per_pixel(F.quantum)
    mlead = np.asarray(lead_r, np.int64) * k
    mx = int(math.ceil(float(xr))) * k
    layouts = _atlas_layouts(F, ne, mlead, mx, upp)
    use_c = native != "off" and _native.available() and _native.has_family(F.nlead)
    nl = F.nlead
    if use_c:
        atl = np.full(m, -1, np.int64)
        b0 = np.zeros(m, np.int64)
        b1 = np.zeros(m, np.int64)
        xs = np.zeros(m, np.int64)
        xa = np.zeros(m, np.int64)
        xb = np.zeros(m, np.int64)
        atlases = []
        if F.extent is not None:
            x0, x1 = _extent_x_units(F.extent, F.quantum)
            elo = np.array([lo for lo, _ in F.extent[:-1]], np.int64)
            ehi = np.array([hi for _, hi in F.extent[:-1]], np.int64)
    parts = []
    for li, lay in enumerate(layouts):
        shape = (lay["rows0"],) + tuple(lay["cross"])
        space = K.KeySpace((0,) * nl, shape)
        lxs = lay["xshift"] * upp
        # border rule "ignore": the part of the slots outside the family extent is
        # foreground before each erosion (added by the native atlas build / clip, or as a
        # union with the numpy code)
        cfill = outside = None
        if fill and use_c:
            cfill = _atlas_fill_args(F, lay, mlead, upp, (elo, ehi, x0, x1))
        elif fill:
            outside = _atlas_outside(F, lay, mlead, mx, shape)
        if use_c:
            A = _atlas_runset(F, shape, lay["W"],
                              *_native.atlas_build(F, lay["ids"], lay["bstart"], lxs, mlead,
                                                   shape, lay["shelf_ptr"],
                                                   cfill if seq[0] == "erode" else None))
        else:
            A = _atlas_build(F, lay)
        for i, op in enumerate(seq):
            sub = {}
            if op == "dilate":
                A = M.dilate(A, se, path=path, dense_threshold=dense_threshold,
                             native=native, info=sub)
            else:
                if outside is not None:
                    A = _union_atlas(A, outside, native)
                A = M.erode(A, se, path=path, dense_threshold=dense_threshold,
                            native=native, info=sub, border="background")
            rec["engines"].append(sub.get("engine"))
            if F.extent is not None and i + 1 < len(seq):
                if use_c:
                    A = _atlas_runset(F, shape, lay["W"], *_native.atlas_clip(
                        _ptr_in(A, space), A.ustarts, A.uends, shape, lay["ids"],
                        lay["bstart"], lxs, mlead, F.box_lo, elo, ehi, x0, x1,
                        lay["shelf_ptr"], lay["shelf_start"], lay["xoff"] * upp,
                        cfill if seq[i + 1] == "erode" else None))
                else:
                    A = _atlas_clip(A, F, lay)
        rec["batches"] += 1
        if use_c:
            ids = lay["ids"]
            atl[ids] = li
            b0[ids] = lay["bstart"]
            b1[ids] = lay["bend"]
            xs[ids] = lxs
            xa[ids] = lay["xoff"] * upp
            xb[ids] = (lay["xoff"] + lay["slot"]) * upp
            atlases.append((_ptr_in(A, space), A.ustarts, A.uends, shape))
        else:
            parts.append(_atlas_extract(A, F, lay))
    if info is not None:
        info.clear()
        info.update(rec)
    if use_c:
        ext = None if F.extent is None else (elo, ehi, x0, x1)
        out = _native.atlas_extract(atlases, nl, m, atl, b0, b1, xs, xa, xb, mlead, F.box_lo,
                                    ext)
        return RunFamily(meta.ndim, meta.frame, meta.quantum, meta.extent, *out)
    return _assemble(meta, m, parts, F, native)


def _morph_each_loop(F, se, seq, path, dense_threshold, native, info, rec):
    """Element by element (elements that do not contain the origin, see the module
    docstring): every element, empty ones included, through the single-region ops."""
    from . import morph as M
    out = []
    for i in range(F.count()):
        X = _element(F, i)
        for op in seq:
            fn = M.dilate if op == "dilate" else M.erode
            X = fn(X, se, path=path, dense_threshold=dense_threshold, native=native)
        out.append(X)
    rec["batches"] = 0
    rec["engines"] = ["per-element"]
    if info is not None:
        info.clear()
        info.update(rec)
    if not out:
        return RunFamily.empty(0, F.ndim, extent=F.extent, frame=F.frame, quantum=F.quantum)
    return RunFamily.from_runsets(out)


def _atlas_fill_args(F, lay, mlead, upp, ext):
    """Arguments of the native atlas fill (see ``_native.atlas_build``) for one layout, or
    ``None`` when no slot reaches outside the family extent ``ext = (elo, ehi, x0, x1)``."""
    elo, ehi, x0, x1 = ext
    ids = lay["ids"]
    lo = F.box_lo[ids] - mlead
    cs = F.box_shape[ids] + 2 * mlead
    xs = lay["xshift"] * upp
    xa = lay["xoff"] * upp
    xe = xa + (lay["slot"] - 1) * upp
    need = (xa + xs < x0) | (xe + xs > x1)
    for a in range(F.nlead):
        need |= (lo[:, a] < elo[a]) | (lo[:, a] + cs[:, a] > ehi[a])
    if not need.any():
        return None
    return need.astype(np.int64), xa, xe, F.box_shape, elo, ehi, x0, x1


def _atlas_outside(F, lay, mlead, mx, shape):
    """Runs (in atlas coordinates) covering the part of every slot of the layout that
    lies outside the family's extent, as one run set over the atlas, or ``None`` when no
    slot reaches the outside."""
    nl = F.nlead
    upp = _units_per_pixel(F.quantum)
    ids = lay["ids"]
    lo = F.box_lo[ids] - mlead                    # slot box, global rows
    cs = F.box_shape[ids] + 2 * mlead
    xshift = lay["xshift"] * upp
    cx0 = xshift + lay["xoff"] * upp              # slot x range, global units
    cx1 = cx0 + (lay["slot"] - 1) * upp
    elo = np.array([a for a, _ in F.extent[:-1]], np.int64)
    ehi = np.array([b for _, b in F.extent[:-1]], np.int64)
    x0, x1 = _extent_x_units(F.extent, F.quantum)
    need = (cx0 < x0) | (cx1 > x1)
    for a in range(nl):
        need |= (lo[:, a] < elo[a]) | (lo[:, a] + cs[:, a] > ehi[a])
    j = np.flatnonzero(need)
    if not len(j):
        return None
    cs_j = cs[j]
    tot = np.prod(cs_j, axis=1)
    pos = np.repeat(np.arange(len(j), dtype=np.int64), tot)
    t = _ranges(np.zeros(len(j), np.int64), tot)
    loc = np.empty((len(t), nl), np.int64)
    rest = t
    for a in range(nl - 1, -1, -1):
        n = cs_j[pos, a]
        loc[:, a] = rest % n
        rest = rest // n
    g = loc + lo[j][pos]
    inl = np.ones(len(t), bool)
    for a in range(nl):
        inl &= (g[:, a] >= elo[a]) & (g[:, a] < ehi[a])
    a0, a1 = cx0[j][pos], cx1[j][pos]
    # rows outside the extent: the whole slot row; rows inside: the bands beyond x0 / x1
    s_parts = [a0[~inl], a0[inl & (a0 < x0)], np.maximum(a0, x1)[inl & (a1 > x1)]]
    e_parts = [a1[~inl], np.minimum(a1, x0)[inl & (a0 < x0)], a1[inl & (a1 > x1)]]
    r_parts = [np.flatnonzero(~inl), np.flatnonzero(inl & (a0 < x0)),
               np.flatnonzero(inl & (a1 > x1))]
    r = np.concatenate(r_parts)
    s = np.concatenate(s_parts) - xshift[j][pos[r]]
    e = np.concatenate(e_parts) - xshift[j][pos[r]]
    key = lay["bstart"][j][pos[r]] + loc[r, 0]
    for a in range(1, nl):
        key = key * shape[a] + loc[r, a]
    k, s, e = _normalize(key, s, e)
    out = RunSet(F.ndim, k, s, e, K.KeySpace((0,) * nl, shape), F.frame, F.quantum,
                 tuple((0, n) for n in shape) + ((0, lay["W"]),))
    return out


def _union_atlas(A, P, native):
    from .runset import union
    out = union(A, P, native=native)
    out._pix = A._pix and P.on_pixel_boundaries()
    return out


def _atlas_runset(F, shape, W, ptr, s, e):
    nl = len(shape)
    ext = tuple((0, n) for n in shape) + ((0, W),)
    A = RunSet(F.ndim, None, s, e, K.KeySpace((0,) * nl, shape), F.frame, F.quantum, ext,
               ptr=ptr)
    A._pix = F._pix
    return A


def _ptr_in(A, space):
    """Row index of ``A`` over ``space`` (which holds every run of ``A``)."""
    if not len(A):
        return np.zeros(space.size + 1, np.int64)
    if tuple(A.space.origin) == tuple(space.origin) and \
            tuple(A.space.shape) == tuple(space.shape):
        return A.row_ptr
    from .runset import _ptr_from_keys
    return _ptr_from_keys(K.encode(A.rows(), space), space.size)


#: Target width (pixels) of one shelf of an atlas: elements are placed side by side along
#: the last axis up to about this width, so that the engines see long rows.
ATLAS_SHELF_WIDTH = 1024


def _size_class(v):
    return np.ceil(np.log2(np.maximum(v, 1))).astype(np.int64)


def _atlas_layouts(F, ne, mlead, mx, upp):
    """Place the non-empty elements ``ne`` in atlases.

    Elements are grouped by the size class of their band height and cross-section; within
    a group they are put side by side along the last axis in *shelves* (slots of width
    ``box + 2 * mx`` pixels plus one pixel of gap, about :data:`ATLAS_SHELF_WIDTH` per
    shelf), and shelves are stacked along the first axis (height of the tallest element
    plus ``2 * mlead[0]``).  Atlases are split so that none exceeds
    :data:`ATLAS_MAX_PIXELS`."""
    nl = F.nlead
    xl, xh = F.x_ranges()
    px0 = xl[ne] // upp                               # floor
    px1 = -((-xh[ne]) // upp)                         # ceil
    wpx = px1 - px0 + 2 * mx
    shp = F.box_shape[ne]
    band = shp[:, 0] + 2 * mlead[0]
    cross = [shp[:, a] + 2 * mlead[a] for a in range(1, nl)]
    cls_ = _size_class(band)
    for c in cross:
        cls_ = cls_ * 64 + _size_class(c)
    out = []
    order = np.argsort(cls_, kind="stable")
    bounds = np.flatnonzero(np.diff(cls_[order])) + 1
    for grp in np.split(order, bounds):
        grp = np.sort(grp)                            # element order within the group
        slot = wpx[grp] + 1
        wt = max(ATLAS_SHELF_WIDTH, int(slot.max()))
        before = np.zeros(len(grp), np.int64)
        np.cumsum(slot[:-1], out=before[1:])
        shelf = before // wt
        first = np.flatnonzero(np.r_[True, shelf[1:] != shelf[:-1]])
        sid = np.cumsum(np.r_[True, shelf[1:] != shelf[:-1]]) - 1
        xoff = before - before[first][sid]
        swidth = np.maximum.reduceat(xoff + slot, first)
        sband = np.maximum.reduceat(band[grp], first)
        cm = [int(c[grp].max()) for c in cross]
        cprod = int(np.prod(cm)) if cm else 1
        spix = sband * cprod * swidth
        cum = np.cumsum(spix)
        ns = len(first)
        start = 0
        while start < ns:
            lim = (cum[start - 1] if start else 0) + ATLAS_MAX_PIXELS
            stop = max(start + 1, int(np.searchsorted(cum, lim, "right")))
            e0 = first[start]
            e1 = first[stop] if stop < ns else len(grp)
            g = grp[e0:e1]
            lsid = sid[e0:e1] - start
            sstart = np.zeros(stop - start + 1, np.int64)
            np.cumsum(sband[start:stop], out=sstart[1:])
            sptr = np.r_[first[start:stop] - e0, e1 - e0].astype(np.int64)
            b0 = sstart[lsid]
            xo = xoff[e0:e1]
            out.append({"ids": ne[g], "shelf": lsid, "shelf_ptr": sptr, "shelf_start": sstart,
                        "bstart": b0, "bend": b0 + band[g], "rows0": int(sstart[-1]),
                        "cross": cm, "mlead": mlead, "xoff": xo,
                        "xshift": px0[g] - mx - xo, "slot": slot[e0:e1],
                        "W": int(swidth[start:stop].max())})
            start = stop
    return out


def _atlas_build(F, lay):
    nl = F.nlead
    ids = lay["ids"]
    ep = F.elem_ptr
    rl = ep[ids + 1] - ep[ids]
    ri = _ranges(ep[ids], rl)
    pos = np.repeat(np.arange(len(ids), dtype=np.int64), rl)
    c = F.coords[ri]
    lo = F.box_lo[ids][pos]
    mlead = lay["mlead"]
    shape = (lay["rows0"],) + tuple(lay["cross"])
    key = lay["bstart"][pos] + mlead[0] + (c[:, 0] - lo[:, 0])
    for a in range(1, nl):
        key = key * shape[a] + (mlead[a] + c[:, a] - lo[:, a])
    upp = _units_per_pixel(F.quantum)
    sh = lay["xshift"][pos] * upp
    s, e = F.ustarts[ri] - sh, F.uends[ri] - sh
    o = np.lexsort((s, key))
    ext = tuple((0, n) for n in shape) + ((0, lay["W"]),)
    A = RunSet(F.ndim, key[o], s[o], e[o], K.KeySpace((0,) * nl, shape), F.frame, F.quantum,
               ext)
    A._pix = F._pix if F._pix is not None else None
    return A


def _atlas_map(A, F, lay):
    """Element (position in the atlas) and global coordinates of every run of ``A``."""
    nl = F.nlead
    c = A.rows()
    upp = _units_per_pixel(F.quantum)
    big = (lay["W"] + 2) * upp
    shelf = np.searchsorted(lay["shelf_start"], c[:, 0], "right") - 1
    el_key = lay["shelf"] * big + lay["xoff"] * upp
    pos = np.searchsorted(el_key, shelf * big + A.ustarts, "right") - 1
    ids = lay["ids"]
    lo = F.box_lo[ids][pos]
    g = np.empty_like(c)
    g[:, 0] = c[:, 0] - lay["bstart"][pos] - lay["mlead"][0] + lo[:, 0]
    for a in range(1, nl):
        g[:, a] = c[:, a] - lay["mlead"][a] + lo[:, a]
    return pos, g


def _atlas_clip(A, F, lay):
    """Clip the atlas runs of every element to the family's extent (between the two
    halves of an opening / closing)."""
    if not len(A):
        return A
    pos, g = _atlas_map(A, F, lay)
    upp = _units_per_pixel(F.quantum)
    sh = lay["xshift"][pos] * upp
    keep = np.ones(len(A), bool)
    for a, (lo, hi) in enumerate(F.extent[:-1]):
        keep &= (g[:, a] >= lo) & (g[:, a] < hi)
    x0, x1 = _extent_x_units(F.extent, F.quantum)
    s = np.maximum(A.ustarts, x0 - sh)
    e = np.minimum(A.uends, x1 - sh)
    keep &= e > s
    out = RunSet(A.ndim, A.keys[keep], s[keep], e[keep], A.space, A.frame, A.quantum,
                 A.extent)
    out._pix = A._pix
    return out


def _atlas_extract(A, F, lay):
    if not len(A):
        z = np.zeros(0, np.int64)
        return z, np.zeros((0, F.nlead), np.int64), z.copy(), z.copy()
    pos, g = _atlas_map(A, F, lay)
    upp = _units_per_pixel(F.quantum)
    sh = lay["xshift"][pos] * upp
    return _clip_parts(F, lay["ids"][pos], g, A.ustarts + sh, A.uends + sh, F.extent)


def _assemble(meta, m, parts, F, native="auto"):
    parts = [p for p in parts if len(p[0])]
    if not parts:
        return RunFamily.empty(m, meta.ndim, extent=meta.extent, frame=meta.frame,
                               quantum=meta.quantum)
    # elements of one shelf share atlas rows: group by element (stable keeps each
    # element's runs in row order)
    elem = np.concatenate([p[0] for p in parts])
    coords = np.concatenate([p[1] for p in parts])
    s = np.concatenate([p[2] for p in parts])
    e = np.concatenate([p[3] for p in parts])
    order = np.argsort(elem, kind="stable")
    elem, coords, s, e = elem[order], coords[order], s[order], e[order]
    out = _build(meta, m, elem, coords, s, e, native)
    return out


def translate_each(F, offset) -> RunFamily:
    """Every element moved by ``offset`` (same rules as :func:`realrun.runset.translate`),
    clipped to the extent."""
    from .runset import _to_units
    off = tuple(offset)
    if len(off) != F.ndim:
        raise ValueError("offset needs %d entries" % F.ndim)
    lead = []
    for v in off[:-1]:
        if float(v) != int(v):
            raise ValueError("leading-axis offsets must be integers, got %r" % (v,))
        lead.append(int(v))
    dx = int(_to_units([off[-1]], F.quantum, "offset")[0])
    coords = F.coords + np.asarray(lead, np.int64)
    parts = _clip_parts(F, F.elem, coords, F.ustarts + dx, F.uends + dx, F.extent)
    return _build(_meta(F), F.count(), *parts)


def complement_each(F) -> RunFamily:
    """Every element's complement within the extent (needs an extent)."""
    if F.extent is None:
        raise ValueError("complement needs an extent (the family has none)")
    full = RunSet.full(F.extent, frame=F.frame, quantum=F.quantum)
    return setop("difference", full, F, family="each")


def _dispatch(X, family, name):
    check_mode(family)
    if not is_family(X):
        if not isinstance(X, RunSet):
            raise TypeError("%s takes a RunSet or a RunFamily" % name)
        return X, False
    if family is None:
        refuse(name)
    if family == "union":
        return union_all(X), False
    return X, True
