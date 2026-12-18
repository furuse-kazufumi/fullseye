# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Thinning and thickening by hit-or-miss pairs on real runs, with Golay letters on the
square grid, and the parallel skeleton of Zhang and Suen (:func:`skeleton`).

``thinning(X, hit, miss) = X - hit_or_miss(X, hit, miss)`` and
``thickening(X, hit, miss) = X | hit_or_miss(X, hit, miss)``, with the border rule of
:func:`realrun.morph.hit_or_miss` (default ``"ignore"``: positions outside the extent
are not looked at, so the extent's edge counts as neither foreground nor background).
Both need an extent (the background of the hit-or-miss transform is taken inside it).

A Golay letter is a 3 x 3 pair (``1`` foreground, ``0`` background, ``.`` either), turned
in steps of 45 degrees by moving the eight outer cells one place clockwise (rows going
down, as on an image).  The letters defined here, at rotation 0::

    l  (thinning to an 8-connected skeleton)   e  (end points)   i  (isolated points)
       0 0 0                                      . . .            0 0 0
       . 1 .                                      0 1 0            0 1 0
       1 1 1                                      0 0 0            0 0 0

``l`` and ``e`` have 8 rotations, ``i`` one.  The thickening functions use each letter
with its two parts exchanged (the dual), so thickening ``X`` by a letter adds what
thinning the complement by that letter removes.  :func:`thinning_golay` applies one rotation
or every rotation in turn (each on the result of the one before);
:func:`thinning_seq` repeats full passes until nothing changes (or ``iterations``
passes): with ``"l"`` that is the classic sequential thinning to a skeleton, with ``"e"``
pruning of branches.  On pixel-boundary regions the results equal the same operations on
pixel masks; on regions with real endpoints the 3 x 3 cells are unit steps of the
lattice, as for every footprint element (:func:`realrun.se.from_footprint`).
"""
from __future__ import annotations

import numpy as np

from . import family as FM
from . import se as S
from .morph import hit_or_miss
from .runset import RunSet, difference, translate, union

__all__ = ["golay_elements", "thinning", "thickening", "thinning_golay",
           "thickening_golay", "thinning_seq", "thickening_seq", "GOLAY_LETTERS", "skeleton"]

_LETTERS = {
    "l": ("000", ".1.", "111"),
    "e": ("...", "010", "000"),
    "i": ("000", "010", "000"),
}
_ROTATIONS = {"l": 8, "e": 8, "i": 1}
GOLAY_LETTERS = tuple(sorted(_LETTERS))

# the eight outer cells, clockwise from the top-left (rows down)
_RING = ((0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (2, 1), (2, 0), (1, 0))


def _grid(letter, rotation):
    rows = _LETTERS[letter]
    g = [list(r) for r in rows]
    if rotation:
        vals = [g[a][b] for a, b in _RING]
        k = rotation % 8
        vals = vals[-k:] + vals[:-k]
        for (a, b), v in zip(_RING, vals):
            g[a][b] = v
    return g


def _check_letter(letter):
    if not isinstance(letter, str) or letter.lower() not in _LETTERS:
        raise ValueError("Golay letter must be one of %s, got %r" % (GOLAY_LETTERS, letter))
    return letter.lower()


def _rotations(letter, rotation):
    n = _ROTATIONS[letter]
    if rotation == "all":
        return list(range(n))
    if isinstance(rotation, (bool, np.bool_)) or not isinstance(rotation, (int, np.integer)):
        raise ValueError("rotation must be 'all' or an integer, got %r" % (rotation,))
    if not 0 <= int(rotation) < n:
        raise ValueError("letter %r has rotations 0..%d, got %r" % (letter, n - 1, rotation))
    return [int(rotation)]


def golay_elements(letter, rotation=0):
    """``(hit, miss)`` structuring elements of a Golay letter at ``rotation`` (0..7, steps
    of 45 degrees clockwise on an image; ``"i"`` has rotation 0 only)."""
    letter = _check_letter(letter)
    (r,) = _rotations(letter, rotation)
    g = _grid(letter, r)
    hit = np.array([[c == "1" for c in row] for row in g])
    miss = np.array([[c == "0" for c in row] for row in g])
    return S.from_footprint(hit), S.from_footprint(miss)


def _dispatch(X, family, name):
    FM.check_mode(family)
    if not FM.is_family(X):
        if not isinstance(X, RunSet):
            raise TypeError("%s takes a RunSet or a RunFamily" % name)
        return X, None
    if family is None:
        FM.refuse(name)
    if family == "union":
        return FM.union_all(X), None
    return X, "each"


def _check2d(X, name):
    if X.ndim != 2:
        raise ValueError("%s is defined for 2-D regions, got ndim=%d" % (name, X.ndim))


def thinning(X, hit, miss, *, border="ignore", family=None, native="auto"):
    """``X - hit_or_miss(X, hit, miss)``.  ``family="each"`` thins every element."""
    X, fam = _dispatch(X, family, "thinning")
    h = hit_or_miss(X, hit, miss, family=fam, border=border, native=native)
    return difference(X, h, family=fam)


def thickening(X, hit, miss, *, border="ignore", family=None, native="auto"):
    """``X | hit_or_miss(X, hit, miss)``.  ``family="each"`` thickens every element."""
    X, fam = _dispatch(X, family, "thickening")
    h = hit_or_miss(X, hit, miss, family=fam, border=border, native=native)
    return union(X, h, family=fam)


def _golay_pass(X, letter, rots, op, border, fam, native):
    for r in rots:
        hit, miss = golay_elements(letter, r)
        if op is thickening:              # the dual: grow where the background matches
            hit, miss = miss, hit
        X = op(X, hit, miss, border=border, family=fam, native=native)
    return X


def _same(A, B, fam):
    if fam == "each":
        return A.count() == B.count() and all(a.equals(b) for a, b in zip(A, B))
    return A.equals(B)


def _golay(name, X, letter, rotation, family):
    X, fam = _dispatch(X, family, name)
    _check2d(X, name)
    letter = _check_letter(letter)
    return X, fam, letter, _rotations(letter, rotation)


def thinning_golay(X, letter="l", rotation="all", *, border="ignore", family=None,
                   native="auto"):
    """Thin by a Golay letter: one rotation, or (``"all"``) every rotation in turn."""
    X, fam, letter, rots = _golay("thinning_golay", X, letter, rotation, family)
    return _golay_pass(X, letter, rots, thinning, border, fam, native)


def thickening_golay(X, letter="l", rotation="all", *, border="ignore", family=None,
                     native="auto"):
    """Thicken by a Golay letter: one rotation, or (``"all"``) every rotation in turn."""
    X, fam, letter, rots = _golay("thickening_golay", X, letter, rotation, family)
    return _golay_pass(X, letter, rots, thickening, border, fam, native)


def _seq(name, op, X, letter, iterations, border, family, native):
    X, fam, letter, rots = _golay(name, X, letter, "all", family)
    if iterations is not None:
        if isinstance(iterations, (bool, np.bool_)) or \
                not isinstance(iterations, (int, np.integer)) or iterations < 0:
            raise ValueError("iterations must be None or a non-negative integer")
    k = 0
    while iterations is None or k < iterations:
        Y = _golay_pass(X, letter, rots, op, border, fam, native)
        k += 1
        if _same(X, Y, fam):
            break
        X = Y
    return X


def thinning_seq(X, letter="l", iterations=None, *, border="ignore", family=None,
                 native="auto"):
    """Repeat full :func:`thinning_golay` passes until nothing changes (``iterations=None``)
    or for ``iterations`` passes.  With ``"l"``: the sequential skeleton; ``"e"``: pruning."""
    return _seq("thinning_seq", thinning, X, letter, iterations, border, family, native)


def thickening_seq(X, letter="l", iterations=None, *, border="ignore", family=None,
                   native="auto"):
    """Repeat full :func:`thickening_golay` passes until nothing changes or for
    ``iterations`` passes."""
    return _seq("thickening_seq", thickening, X, letter, iterations, border, family,
                native)


# ------------------------------------------------------------------ skeleton ---
# neighbours P2..P9 of Zhang and Suen: N, NE, E, SE, S, SW, W, NW (rows going down)
_NB = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))


def _zs_deletable(p, sub):
    b = sum(p)
    a = sum(1 for k in range(8) if p[k] == 0 and p[(k + 1) % 8] == 1)
    p2, _, p4, _, p6, _, p8, _ = p
    if not (2 <= b <= 6 and a == 1):
        return False
    if sub == 0:
        return p2 * p4 * p6 == 0 and p4 * p6 * p8 == 0
    return p2 * p4 * p8 == 0 and p2 * p6 * p8 == 0


def _zs_patterns(sub):
    """Neighbourhood patterns (tuples of 1, 0 or None for either) whose union is the
    deletable configurations of sub-iteration ``sub``: prime implicants by merging, then
    a greedy cover (an exact cover of the same set; fewer patterns, fewer intersections)."""
    import itertools
    ms = {b for b in itertools.product((0, 1), repeat=8) if _zs_deletable(b, sub)}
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


_ZS = (_zs_patterns(0), _zs_patterns(1))


def _intersect_all(sets):
    from .runset import intersection
    out = sets[0]
    for s in sets[1:]:
        if not len(out):
            break
        out = intersection(out, s)
    return out


def _zs_step(Xp, sub):
    from .runset import complement
    C = complement(Xp)
    one = [translate(Xp, (-dr, -dc)) for dr, dc in _NB]
    zero = [translate(C, (-dr, -dc)) for dr, dc in _NB]
    D = None
    for pat in _ZS[sub]:
        parts = [Xp] + [one[k] for k in range(8) if pat[k] == 1] + \
                [zero[k] for k in range(8) if pat[k] == 0]
        h = _intersect_all(parts)
        D = h if D is None else union(D, h)
    return difference(Xp, D), len(D) > 0


def _skeleton_one(X, max_iterations):
    _check2d(X, "skeleton")
    if not len(X):
        return X
    from .region import _squeeze_rows, _unsqueeze
    Xs, maps = _squeeze_rows(X.with_extent(None))
    r = Xs.rows()[:, 0]
    box = ((int(r.min()) - 1, int(r.max()) + 2),
           (float(np.floor(Xs.starts.min())) - 1.0, float(np.ceil(Xs.ends.max())) + 1.0))
    Xp = Xs.with_extent(box)
    k = 0
    while max_iterations is None or k < max_iterations:
        Xp, c0 = _zs_step(Xp, 0)
        Xp, c1 = _zs_step(Xp, 1)
        k += 1
        if not (c0 or c1):
            break
    return _unsqueeze(Xp.with_extent(None), maps, X).with_extent(X.extent)


def skeleton(X, *, max_iterations=None, family=None):
    """8-connected skeleton of a 2-D region by the parallel thinning of Zhang and Suen
    (1984): each iteration has two sub-iterations, and each deletes at once every point of
    the region whose 3 x 3 neighbourhood has 2 to 6 points of the region, one 0-to-1 step
    going round, and (first sub-iteration) no north-east-south / east-south-west triple,
    (second) no north-east-west / north-south-west triple.  Repeated until nothing changes
    (or ``max_iterations`` iterations).  Outside the region, the extent included, is
    background.  The deletable neighbourhoods are matched as intersections of shifted
    copies of the region and of its complement, so the result is exact on runs and equals
    the same algorithm on pixel masks for pixel-boundary regions.  It is not HALCON's
    ``skeleton`` algorithm; shapes can differ by a pixel along diagonals.
    ``family="each"``: one skeleton per element."""
    if max_iterations is not None:
        if isinstance(max_iterations, (bool, np.bool_)) or \
                not isinstance(max_iterations, (int, np.integer)) or max_iterations < 0:
            raise ValueError("max_iterations must be None or a non-negative integer")
    X, fam = _dispatch(X, family, "skeleton")
    if fam == "each":
        _check2d(X, "skeleton")
        return FM.family_of(*[_skeleton_one(e, max_iterations) for e in X]) if X.count() \
            else X
    return _skeleton_one(X, max_iterations)
