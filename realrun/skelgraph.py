# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Points of a thin 2-D line set and its branches: end points, junction points and the
split into branches between junctions (the post-processing of a skeleton).

The tests look at the 3 x 3 neighbourhood of every point (unit lattice steps, rows going
down), with the eight neighbours ``N, NE, E, SE, S, SW, W, NW`` taken round a ring.
``b`` is the number of neighbours in the set and ``c`` the crossing number, the number of
runs of set neighbours going round the ring (background-to-set steps):

* end point: ``b == 1``, or ``b == 2`` with the two neighbours next to each other on the
  ring (a line ending in a two-pixel step, e.g. ``N`` and ``NE``);
* junction point: ``c >= 3`` (three or more branches meet; a straight or bent line has
  ``c <= 2``).  Where branches meet in a small cluster, several neighbouring points of
  the cluster can be junction points;
* isolated point: ``b == 0`` (neither an end point nor a junction).

Each test is matched as a union of intersections of shifted copies of the set and of its
complement (the neighbourhood patterns come from the exact predicate over all 256
neighbourhoods), so the results are exact on runs and equal the same tests on pixel masks
for pixel-boundary sets.  Outside the set's bounding box (and its extent) is background.
"""
from __future__ import annotations

import itertools

import numpy as np

from . import family as FM
from .runset import RunSet, complement, difference, intersection, translate, union

__all__ = ["skeleton_endpoints", "skeleton_junctions", "split_skeleton"]

# neighbours in ring order, clockwise from north (rows going down): N NE E SE S SW W NW
_NB = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))


def _groups(p):
    """Runs of consecutive set neighbours going round the ring (the crossing number: the
    number of background-to-set steps; ``0`` when all or none are set)."""
    return sum(1 for k in range(8) if p[k] == 0 and p[(k + 1) % 8] == 1)


def _is_end(p):
    b = sum(p)
    if b == 1:
        return True
    if b == 2:
        k = [i for i in range(8) if p[i]]
        return (k[1] - k[0]) in (1, 7)
    return False


def _is_junction(p):
    return _groups(p) >= 3


def _cover(pred):
    """Patterns (tuples of 1, 0 or None for either) whose union is exactly the
    neighbourhoods where ``pred`` holds: prime implicants by merging, then a greedy cover."""
    ms = {b for b in itertools.product((0, 1), repeat=8) if pred(b)}
    terms, primes = set(ms), set()
    while terms:
        merged, used = set(), set()
        for x in terms:
            for k in range(8):
                if x[k] is None:
                    continue
                y = x[:k] + (1 - x[k],) + x[k + 1:]
                if y in terms:
                    merged.add(x[:k] + (None,) + x[k + 1:])
                    used.add(x)
        primes |= terms - used
        terms = merged

    def covers(p, m):
        return all(v is None or v == w for v, w in zip(p, m))

    left, cover = set(ms), []
    order = sorted(primes, key=lambda p: tuple(-1 if v is None else v for v in p))
    while left:
        best = max(order, key=lambda p: sum(covers(p, m) for m in left))
        cover.append(best)
        left = {m for m in left if not covers(best, m)}
    return tuple(cover)


_PATTERNS = {}


def _patterns(name):
    if name not in _PATTERNS:
        _PATTERNS[name] = _cover(_is_end if name == "end" else _is_junction)
    return _PATTERNS[name]


def _check(X, name):
    if not isinstance(X, RunSet):
        raise TypeError("%s takes a RunSet or a RunFamily" % name)
    if X.ndim != 2:
        raise ValueError("%s is defined for 2-D regions, got ndim=%d" % (name, X.ndim))


def _boxed(X):
    """``X`` without its extent, on a box one row and one pixel larger on every side."""
    r = X.rows()[:, 0]
    box = ((int(r.min()) - 1, int(r.max()) + 2),
           (float(np.floor(X.starts.min())) - 1.0, float(np.ceil(X.ends.max())) + 1.0))
    return X.with_extent(None).with_extent(box)


def _match(X, name):
    """Points of ``X`` whose neighbourhood matches the patterns of ``name``."""
    from .region import _squeeze_rows, _unsqueeze
    if not len(X):
        return X
    Xs, maps = _squeeze_rows(X.with_extent(None))
    Xp = _boxed(Xs)
    C = complement(Xp)
    one = [translate(Xp, (-dy, -dx)) for dy, dx in _NB]
    zero = [translate(C, (-dy, -dx)) for dy, dx in _NB]
    D = None
    for pat in _patterns(name):
        h = Xp
        for k in range(8):
            if pat[k] is None or not len(h):
                continue
            h = intersection(h, one[k] if pat[k] == 1 else zero[k])
        D = h if D is None else union(D, h)
    D = D.with_extent(None)
    return _unsqueeze(D, maps, X).with_extent(X.extent)


def _each(X, family, name, fn):
    FM.check_mode(family)
    if FM.is_family(X):
        if family is None:
            FM.refuse(name)
        if family == "union":
            X = FM.union_all(X)
        else:
            if X.ndim != 2:
                raise ValueError("%s is defined for 2-D regions, got ndim=%d" % (name, X.ndim))
            return FM.family_of(*[fn(e) for e in X]) if X.count() else X
    _check(X, name)
    return fn(X)


def skeleton_endpoints(X, *, family=None):
    """End points of a thin line set (see the module notes): points with one neighbour,
    or two neighbours next to each other on the ring.  ``family="each"``: per element."""
    return _each(X, family, "skeleton_endpoints", lambda e: _match(e, "end"))


def skeleton_junctions(X, *, family=None):
    """Junction points of a thin line set: points whose crossing number is three or more
    (three or more runs of neighbours round the ring).  ``family="each"``: per element."""
    return _each(X, family, "skeleton_junctions", lambda e: _match(e, "junction"))


def split_skeleton(X, *, native="auto"):
    """Branches of a thin line set between its junctions: ``(branches, junctions)``.

    ``junctions`` is :func:`skeleton_junctions`.  The branches are found in two steps, so
    that branches that meet at a junction stay apart even where they touch each other
    diagonally beside it: the 8-connected components of ``X`` without the junction points
    and their eight neighbours, then each 4-connected piece of those neighbours (junction
    points excluded) joins the one component of the first step it touches, or is a branch of its own when it
    touches none or several.  The family is ordered by each branch's first run (row, then
    column); the branches and the junctions are disjoint and together give ``X``."""
    from .morph import dilate
    from .se import box
    _check(X, "split_skeleton")
    J = _match(X, "junction")
    if not len(J):
        return FM.connection(X, connectivity=8, native=native), J
    Xn = X.with_extent(None)
    near = dilate(J.with_extent(None), box((1, 1.0)))
    rest = difference(Xn, near)
    ring = difference(intersection(Xn, near), J.with_extent(None))
    base = list(FM.connection(rest, connectivity=8, native=native)) if len(rest) else []
    comps = list(base)
    alone = []
    for piece in (FM.connection(ring, connectivity=4, native=native) if len(ring) else []):
        grown = dilate(piece, box((1, 1.0)))
        hit = [i for i, c in enumerate(base) if len(intersection(grown, c))]
        if len(hit) == 1:
            comps[hit[0]] = union(comps[hit[0]], piece)
        else:
            alone.append(piece)
    parts = [c.with_extent(X.extent) for c in comps + alone]
    if not parts:
        return FM.connection(RunSet.empty(2, extent=X.extent, frame=X.frame,
                                          quantum=X.quantum)), J
    order = sorted(range(len(parts)),
                   key=lambda i: (int(parts[i].rows()[0, 0]), float(parts[i].starts[0])))
    return FM.family_of(*[parts[i] for i in order]), J
