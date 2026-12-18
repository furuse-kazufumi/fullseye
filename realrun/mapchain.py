"""Several lattice moves on a region in one pass.

``map_chain(X, stages)`` applies a list of moves, each written as a call:

* ``("translate", offset)`` as :func:`realrun.translate`;
* ``("mirror", axis, center)`` as :func:`realrun.mirror`;
* ``("zoom", factors)`` as :func:`realrun.zoom`.

The result is the same run set as calling them one after another, clipping included:
each step-by-step call clips to the extent, and the chain clips once to the extent seen
through the moves that come after each step.  Moves that keep every endpoint on the
quantum lattice without rounding the data (a translation, a mirror, a zoom whose
leading factors are integers and whose last factor is ``2**k`` with ``k >= 0``) are
folded into one row map and one endpoint map, so the runs are encoded and normalised
once.  Any other zoom (a last factor that rounds endpoints) is applied on its own, as a
plain call, between the folded groups.  ``info`` gets the groups that were folded.
"""
from __future__ import annotations

import itertools
import math

import numpy as np

from . import _keys as K
from . import family as FM
from .runset import RunSet, _extent_x_units, _to_units, translate
from .region import mirror, zoom

_KINDS = ("translate", "mirror", "zoom")


class _Map:
    """Composed exact map.  Leading axis ``i``: row ``r`` goes to the block of ``z[i]``
    rows starting at ``sg[i] * z[i] * r + b[i]``.  Last axis (units): ``u`` goes to
    ``sx * f * u + t`` (endpoints swap when ``sx`` is negative)."""

    def __init__(self, nlead):
        self.sg = [1] * nlead
        self.z = [1] * nlead
        self.b = [0] * nlead
        self.sx, self.f, self.t = 1, 1, 0

    def then_translate(self, lead, dx):
        self.b = [b + d for b, d in zip(self.b, lead)]
        self.t += dx

    def then_mirror(self, ax, c, last):
        if last:
            self.sx, self.t = -self.sx, c - self.t
        else:
            self.sg[ax] = -self.sg[ax]
            self.b[ax] = c - self.z[ax] - self.b[ax]

    def then_zoom(self, lead, fx):
        self.z = [z * k for z, k in zip(self.z, lead)]
        self.b = [b * k for b, k in zip(self.b, lead)]
        self.f *= fx
        self.t *= fx

    def box(self, lo, hi, x0, x1):
        """Image of the box ``[lo, hi)`` rows by ``[x0, x1)`` units."""
        rlo, rhi = [], []
        for sg, z, b, a, c in zip(self.sg, self.z, self.b, lo, hi):
            if sg > 0:
                rlo.append(z * a + b)
                rhi.append(z * c + b)
            else:
                rlo.append(-z * (c - 1) + b)
                rhi.append(-z * a + b + z)
        u0, u1 = self.f * x0 + self.t, self.f * x1 + self.t
        if self.sx < 0:
            u0, u1 = 2 * self.t - u1, 2 * self.t - u0
        return rlo, rhi, u0, u1


def _parse(stage, ndim, q):
    """``(kind, args, exact)`` with the arguments checked as the single calls check them."""
    if not isinstance(stage, (tuple, list)) or not stage or stage[0] not in _KINDS:
        raise ValueError("each stage is ('translate', offset), ('mirror', axis, center) "
                         "or ('zoom', factors), got %r" % (stage,))
    kind = stage[0]
    if kind == "translate":
        if len(stage) != 2:
            raise ValueError("('translate', offset) takes one argument")
        off = tuple(stage[1])
        if len(off) != ndim:
            raise ValueError("offset needs %d entries" % ndim)
        lead = []
        for v in off[:-1]:
            if float(v) != int(v):
                raise ValueError("leading-axis offsets must be integers, got %r" % (v,))
            lead.append(int(v))
        dx = int(_to_units([off[-1]], q, "offset")[0])
        return kind, (lead, dx), True
    if kind == "mirror":
        if len(stage) not in (2, 3):
            raise ValueError("('mirror', axis, center) takes one or two arguments")
        ax = int(stage[1])
        center = stage[2] if len(stage) == 3 else 0.0
        if not 0 <= ax < ndim:
            raise ValueError("axis must be in 0..%d" % (ndim - 1))
        if ax == ndim - 1:
            c = int(_to_units([2.0 * center], q, "mirror centre")[0])
        else:
            two = 2.0 * float(center)
            if two != int(two):
                raise ValueError("a leading-axis mirror centre must be an integer or a "
                                 "half-integer, got %r" % (center,))
            c = int(two)
        return kind, (ax, c, ax == ndim - 1), True
    if len(stage) != 2:
        raise ValueError("('zoom', factors) takes one argument")
    f = tuple(stage[1])
    if len(f) != ndim:
        raise ValueError("factors need %d entries" % ndim)
    lead = []
    for v in f[:-1]:
        if float(v) != int(v) or int(v) < 1:
            raise ValueError("leading zoom factors must be positive integers, got %r" % (v,))
        lead.append(int(v))
    fx = float(f[-1])
    if not np.isfinite(fx) or fx <= 0:
        raise ValueError("the last zoom factor must be positive")
    m, e = math.frexp(fx)
    exact = m == 0.5 and e >= 1
    return kind, (lead, int(fx) if exact else fx), exact


def _apply_one(X, stage):
    kind = stage[0]
    if kind == "translate":
        return translate(X, stage[1])
    if kind == "mirror":
        return mirror(X, *stage[1:])
    return zoom(X, stage[1])


def _fold(X, parsed):
    """Apply a group of exact moves at once (same result as one call per move)."""
    M = _Map(X.nlead)
    for kind, args, _ in parsed:
        getattr(M, "then_" + kind)(*args)
    if X.extent is not None:
        # the extent each step clips to, seen through the moves after it
        lo = [a for a, _ in X.extent[:-1]]
        hi = [b for _, b in X.extent[:-1]]
        x0, x1 = _extent_x_units(X.extent, X.quantum)
        blo, bhi, bx0, bx1 = list(lo), list(hi), x0, x1
        for i in range(len(parsed)):
            R = _Map(X.nlead)
            for kind, args, _ in parsed[i + 1:]:
                getattr(R, "then_" + kind)(*args)
            rlo, rhi, u0, u1 = R.box(lo, hi, x0, x1)
            blo = [max(a, c) for a, c in zip(blo, rlo)]
            bhi = [min(a, c) for a, c in zip(bhi, rhi)]
            bx0, bx1 = max(bx0, u0), min(bx1, u1)
    if not len(X):
        return RunSet.empty(X.ndim, extent=X.extent, frame=X.frame, quantum=X.quantum)
    rows = X.rows()
    z = np.asarray(M.z, np.int64)
    rows = rows * (np.asarray(M.sg, np.int64) * z) + np.asarray(M.b, np.int64)
    n = int(np.prod(z)) if len(z) else 1
    if n > 1:
        sub = np.array(list(itertools.product(*[range(v) for v in M.z])), np.int64)
        rows = (rows[:, None, :] + sub[None]).reshape(-1, X.nlead)
    s = np.repeat(X.ustarts, n) * M.f + M.t
    e = np.repeat(X.uends, n) * M.f + M.t
    if M.sx < 0:
        s, e = 2 * M.t - e, 2 * M.t - s
    if X.extent is not None:
        ok = (np.all(rows >= np.asarray(blo, np.int64), axis=1)
              & np.all(rows < np.asarray(bhi, np.int64), axis=1))
        s, e = np.maximum(s, bx0), np.minimum(e, bx1)
        ok &= e > s
        rows, s, e = rows[ok], s[ok], e[ok]
        if not len(rows):
            return RunSet.empty(X.ndim, extent=X.extent, frame=X.frame, quantum=X.quantum)
    lo = rows.min(axis=0)
    hi = rows.max(axis=0) + 1
    space = K.space_from_bounds(lo, hi)
    keys = K.encode(rows, space)
    return RunSet._finish(X.ndim, keys, s.astype(np.int64), e.astype(np.int64), space,
                          X.frame, X.quantum, X.extent)


def map_chain(X, stages, *, family=None, info=None):
    """Apply ``stages`` (see the module text) in order, folding the exact ones into one
    pass.  Same result as one call per stage.  A family needs ``family=`` (``"each"``
    maps every element, ``"union"`` merges first)."""
    FM.check_mode(family)
    if FM.is_family(X):
        if family is None:
            FM.refuse("map_chain")
        if family == "each":
            return FM.RunFamily.from_runsets([map_chain(r, stages) for r in X],
                                             ndim=X.ndim, extent=X.extent, frame=X.frame,
                                             quantum=X.quantum)
        X = FM.union_all(X)
    if not isinstance(X, RunSet):
        raise TypeError("map_chain takes a RunSet or a RunFamily")
    stages = list(stages)
    parsed = [_parse(s, X.ndim, X.quantum) for s in stages]
    groups, i = [], 0
    while i < len(parsed):
        j = i
        while j < len(parsed) and parsed[j][2]:
            j += 1
        if j > i:
            X = _fold(X, parsed[i:j])
            groups.append(("folded", j - i))
            i = j
        else:
            X = _apply_one(X, stages[i])
            groups.append(("single", 1))
            i += 1
    if info is not None:
        info["groups"] = groups
    return X
