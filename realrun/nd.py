"""Moving between dimensions on real runs: shadows, sections and extrusion.

* :func:`project` -- the shadow of an n-D region along one axis, an (n-1)-D region.
  Along a leading axis the runs keep their real endpoints (the union of the runs over
  that axis); along the last axis every row that holds a run becomes one pixel.
* :func:`slice_at` -- the section of an n-D region at one coordinate of an axis.  At an
  integer index of a leading axis the section keeps the real runs; at a real position
  ``x`` on the last axis it holds the rows whose runs cover ``x``.
* :func:`extrude` -- an n-D region repeated over the integers ``lo .. hi - 1`` of a new
  leading axis, an (n+1)-D region (a 2-D mask -> a 3-D Domain, for instance).

Coordinates are run coordinates (row indices, lattice x).  The frame, quantum and
extent follow the axes: a dropped axis takes its entries with it, a new axis gets pitch
1, the default origin and the extent ``(lo, hi)``.  Every function takes
``family="each"`` (a family of results) or ``family="union"``.
"""

from __future__ import annotations

import numpy as np

from . import family as FM
from .runset import Frame, RunSet

__all__ = ["project", "slice_at", "extrude"]


def _dispatch(X, family, name, fn):
    FM.check_mode(family)
    if FM.is_family(X):
        if family is None:
            FM.refuse(name)
        if family == "union":
            return fn(FM.union_all(X))
        out = [fn(r) for r in X]
        if not out:
            raise ValueError("%s of an empty family has no dimension to report" % name)
        return FM.RunFamily.from_runsets(out)
    if not isinstance(X, RunSet):
        raise TypeError("%s takes a RunSet or a RunFamily" % name)
    return fn(X)


def _axis(X, axis, name):
    if X.ndim < 3:
        raise ValueError("%s needs a region of 3 or more axes (got %d-D)" % (name, X.ndim))
    a = int(axis)
    if a != axis:
        raise ValueError("axis must be a whole number, got %r" % (axis,))
    if a < 0:
        a += X.ndim
    if not 0 <= a < X.ndim:
        raise ValueError("axis %r out of range for a %d-D region" % (axis, X.ndim))
    return a


def _drop(X, a):
    fr = Frame(tuple(v for i, v in enumerate(X.frame.pitch) if i != a),
               tuple(v for i, v in enumerate(X.frame.origin) if i != a))
    ext = None if X.extent is None else tuple(v for i, v in enumerate(X.extent) if i != a)
    return fr, ext


def _pixels(R, nd, fr, q, ext):
    """Rows ``R`` (n, nd) as unit pixels of an nd-D region (last column on the run axis)."""
    if not len(R):
        return RunSet.empty(nd, extent=ext, frame=fr, quantum=q)
    x = R[:, -1].astype(np.float64)
    return RunSet.from_rows(R[:, :-1], x, x + 1.0, ndim=nd, extent=ext, frame=fr,
                            quantum=q)


def project(X, axis, *, family=None):
    """Shadow of the region along ``axis`` (an (n-1)-D region; see the module doc)."""
    def fn(r):
        a = _axis(r, axis, "project")
        fr, ext = _drop(r, a)
        rows = r.rows()
        if a == r.ndim - 1:
            return _pixels(np.unique(rows, axis=0), r.ndim - 1, fr, r.quantum, ext)
        if not len(r):
            return RunSet.empty(r.ndim - 1, extent=ext, frame=fr, quantum=r.quantum)
        return RunSet.from_rows(np.delete(rows, a, axis=1), r.starts, r.ends,
                                ndim=r.ndim - 1, extent=ext, frame=fr, quantum=r.quantum)
    return _dispatch(X, family, "project", fn)


def slice_at(X, axis, value, *, family=None):
    """Section of the region at ``value`` on ``axis`` (an (n-1)-D region): an integer
    row index on a leading axis, a real position on the last axis (runs ``start <= value
    < end`` count)."""
    def fn(r):
        a = _axis(r, axis, "slice_at")
        fr, ext = _drop(r, a)
        rows = r.rows()
        if a == r.ndim - 1:
            v = float(value)
            hit = (r.starts <= v) & (v < r.ends)
            return _pixels(np.unique(rows[hit], axis=0), r.ndim - 1, fr, r.quantum, ext)
        c = int(value)
        if c != value:
            raise ValueError("a leading axis is sliced at a whole row index, got %r"
                             % (value,))
        hit = rows[:, a] == c
        if not hit.any():
            return RunSet.empty(r.ndim - 1, extent=ext, frame=fr, quantum=r.quantum)
        return RunSet.from_rows(np.delete(rows[hit], a, axis=1), r.starts[hit],
                                r.ends[hit], ndim=r.ndim - 1, extent=ext, frame=fr,
                                quantum=r.quantum)
    return _dispatch(X, family, "slice_at", fn)


def extrude(X, lo, hi, axis=0, *, family=None):
    """The region repeated on rows ``lo .. hi - 1`` of a new leading axis inserted at
    position ``axis`` (an (n+1)-D region).  ``lo == hi`` gives an empty region."""
    lo_i, hi_i = int(lo), int(hi)
    if lo_i != lo or hi_i != hi or hi_i < lo_i:
        raise ValueError("extrude needs whole numbers lo <= hi, got %r, %r" % (lo, hi))

    def fn(r):
        a = int(axis)
        if a != axis or not 0 <= a < r.ndim:
            raise ValueError("the new axis goes before the last axis: 0 <= axis < %d, "
                             "got %r" % (r.ndim, axis))
        fr = Frame(r.frame.pitch[:a] + (1.0,) + r.frame.pitch[a:],
                   r.frame.origin[:a] + (-0.5,) + r.frame.origin[a:])
        ext = None if r.extent is None else r.extent[:a] + ((lo_i, hi_i),) + r.extent[a:]
        n = hi_i - lo_i
        if not len(r) or not n:
            return RunSet.empty(r.ndim + 1, extent=ext, frame=fr, quantum=r.quantum)
        rows = r.rows().reshape(len(r), -1)
        layer = np.repeat(np.arange(lo_i, hi_i, dtype=np.int64), len(r))
        R = np.insert(np.tile(rows, (n, 1)), a, layer, axis=1)
        return RunSet.from_rows(R, np.tile(r.starts, n), np.tile(r.ends, n),
                                ndim=r.ndim + 1, extent=ext, frame=fr, quantum=r.quantum)
    return _dispatch(X, family, "extrude", fn)
