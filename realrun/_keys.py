# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Row-key codec for run sets (internal).

A run lives in one row of the leading axes (every axis but the last).  The run set
stores that row as **one int64 key**: the row-major flattening of the row's integer
coordinates over a *key space* (an origin and a shape per leading axis).  2-D keys are
``y - y0``; 3-D keys are ``(z - z0) * H + (y - y0)`` -- the VolRLE layout with an
explicit origin, so negative rows and translated sets fit.

This choice (flattened key over a declared box) is kept behind the few functions here,
so it can be swapped for per-axis keys (an ``(n, nlead)`` coordinate array sorted
lexicographically) without touching the operations: callers only use ``encode``,
``decode``, ``axis_coord``, ``shift_keys``, ``grow`` and ``union``.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


#: Largest number of rows (the product of the leading-axis spans) that a CSR row table may
#: cover: the table holds one int64 per row of the key space, also where the rows are
#: empty, so 2**28 rows take 2 GiB.  A larger table is refused with MemoryError before it
#: is allocated; translate the region, or split it into parts that lie closer together.
MAX_ROWS = 1 << 28


def fits(nrows):
    """Whether a row table of ``nrows`` rows is within :data:`MAX_ROWS`."""
    return int(nrows) <= MAX_ROWS


def check_rows(nrows, what="a run set"):
    """Refuse a row table of more than :data:`MAX_ROWS` rows (``MemoryError``)."""
    if not fits(nrows):
        raise MemoryError("row table of %s: %d rows would need %.1f GiB "
                          "(limit MAX_ROWS=%d rows). Translate the region or split it "
                          "into parts that lie closer together"
                          % (what, int(nrows), (int(nrows) + 1) * 8 / 2 ** 30, MAX_ROWS))


@dataclass(frozen=True)
class KeySpace:
    """Box of leading-axis rows that keys are flattened over.

    ``origin[i]`` is the first row index on leading axis *i*; ``shape[i]`` the number of
    rows.  Keys are ``sum((c[i] - origin[i]) * stride[i])`` with row-major strides.
    """
    origin: tuple
    shape: tuple

    @property
    def nlead(self) -> int:
        return len(self.shape)

    @property
    def strides(self) -> tuple:
        out = []
        acc = 1
        for n in reversed(self.shape):
            out.append(acc)
            acc *= int(n)
        return tuple(reversed(out))

    @property
    def size(self) -> int:
        acc = 1
        for n in self.shape:
            acc *= int(n)
        return acc

    def contains(self, other: "KeySpace") -> bool:
        return all(o0 <= o1 and o0 + n0 >= o1 + n1 for o0, n0, o1, n1
                   in zip(self.origin, self.shape, other.origin, other.shape))


def empty_space(nlead: int) -> KeySpace:
    return KeySpace((0,) * nlead, (0,) * nlead)


def space_from_bounds(lo, hi) -> KeySpace:
    """Key space covering rows ``lo[i] <= c[i] < hi[i]``."""
    lo = tuple(int(v) for v in lo)
    hi = tuple(int(v) for v in hi)
    return KeySpace(lo, tuple(max(0, b - a) for a, b in zip(lo, hi)))


def encode(coords: np.ndarray, space: KeySpace) -> np.ndarray:
    """``(n, nlead)`` integer row coordinates -> int64 keys (coords must lie in the space)."""
    coords = np.asarray(coords, np.int64).reshape(-1, space.nlead)
    keys = np.zeros(len(coords), np.int64)
    for i, (o, st) in enumerate(zip(space.origin, space.strides)):
        keys += (coords[:, i] - o) * st
    return keys


def decode(keys: np.ndarray, space: KeySpace) -> np.ndarray:
    """int64 keys -> ``(n, nlead)`` integer row coordinates."""
    keys = np.asarray(keys, np.int64)
    out = np.empty((len(keys), space.nlead), np.int64)
    rest = keys
    for i, (o, st, n) in enumerate(zip(space.origin, space.strides, space.shape)):
        if i == 0:
            out[:, i] = rest // st + o
        else:
            out[:, i] = (rest // st) % n + o
    return out


def axis_coord(keys: np.ndarray, space: KeySpace, axis: int) -> np.ndarray:
    """Row coordinate along one leading axis, without decoding the others."""
    st = space.strides[axis]
    if axis == 0:
        return keys // st + space.origin[0]
    return (keys // st) % space.shape[axis] + space.origin[axis]


def bounds_of(keys: np.ndarray, space: KeySpace):
    """Tight ``(lo, hi)`` row bounds of the given keys (``hi`` exclusive)."""
    if not len(keys):
        return (0,) * space.nlead, (0,) * space.nlead
    lo, hi = [], []
    for a in range(space.nlead):
        c = axis_coord(keys, space, a)
        lo.append(int(c.min()))
        hi.append(int(c.max()) + 1)
    return tuple(lo), tuple(hi)


def union(a: KeySpace, b: KeySpace) -> KeySpace:
    if a.size == 0:
        return b
    if b.size == 0:
        return a
    lo = [min(x, y) for x, y in zip(a.origin, b.origin)]
    hi = [max(x + n, y + m) for x, n, y, m in zip(a.origin, a.shape, b.origin, b.shape)]
    return space_from_bounds(lo, hi)


def grow(space: KeySpace, lo_margin, hi_margin) -> KeySpace:
    """Space enlarged by ``lo_margin[i]`` rows below and ``hi_margin[i]`` above."""
    lo = [o - int(m) for o, m in zip(space.origin, lo_margin)]
    hi = [o + n + int(m) for o, n, m in zip(space.origin, space.shape, hi_margin)]
    return space_from_bounds(lo, hi)


def recode(keys: np.ndarray, src: KeySpace, dst: KeySpace) -> np.ndarray:
    """Re-express keys of ``src`` in ``dst`` (rows must lie in ``dst``)."""
    if src == dst:
        return keys
    return encode(decode(keys, src), dst)


def inside(keys: np.ndarray, src: KeySpace, box: KeySpace) -> np.ndarray:
    """Boolean mask: rows of ``keys`` (in ``src``) that lie in ``box``."""
    ok = np.ones(len(keys), bool)
    for a in range(src.nlead):
        c = axis_coord(keys, src, a)
        ok &= (c >= box.origin[a]) & (c < box.origin[a] + box.shape[a])
    return ok


def shift_keys(keys: np.ndarray, space: KeySpace, offset) -> np.ndarray:
    """Keys of rows moved by the integer ``offset`` -- only valid when the moved rows stay
    inside ``space`` (the callers grow the space first)."""
    d = 0
    for o, st in zip(offset, space.strides):
        d += int(o) * st
    return keys + d if d else keys
