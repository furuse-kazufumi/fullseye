# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Exchange format for run sets (``rrbench-runs-1``): how the bench hands runs to an
implementation and how an implementation may hand them back.  numpy only.

A run set over a dense box of ``shape = (n0, ..., n_{d-2}, W)``:

* a *row* is one line along the last axis; rows are numbered in C order over
  ``shape[:-1]`` (``row = ((i0 * n1) + i1) * ... ``); a 2-D image has ``n0`` rows;
* a *run* is the half-open interval ``[start, end)`` on the last axis inside one row, in
  pixel units (pixel ``c`` covers ``[c, c + 1)``);
* ``row`` (int64), ``start`` (float64), ``end`` (float64): one entry per run, sorted by
  ``(row, start)``; runs of one row are disjoint and do not touch (``end < next start``);
  ``0 <= start < end <= W``;
* ``quantum``: every endpoint is a multiple of it (a power of two; ``1.0`` = pixel-aligned,
  which is all the bench itself produces);
* ``row_ptr`` (int64, ``n_rows + 1``): CSR index, runs of row ``i`` are
  ``[row_ptr[i], row_ptr[i + 1])`` -- derived from ``row``, provided for convenience.

Files (for implementations behind a subprocess): ``save(path, runs)`` writes an ``.npz``
with the arrays ``row``, ``start``, ``end``, ``shape`` (int64) and ``quantum`` (float64);
``load(path)`` reads it back.
"""
from __future__ import annotations

import numpy as np

FORMAT = "rrbench-runs-1"


class Runs:
    """A run set in the exchange format (see the module doc)."""
    __slots__ = ("shape", "quantum", "row", "start", "end", "_row_ptr")

    def __init__(self, shape, row, start, end, quantum=1.0):
        self.shape = tuple(int(n) for n in shape)
        self.quantum = float(quantum)
        self.row = np.ascontiguousarray(row, np.int64)
        self.start = np.ascontiguousarray(start, np.float64)
        self.end = np.ascontiguousarray(end, np.float64)
        self._row_ptr = None

    @property
    def n_rows(self):
        return int(np.prod(self.shape[:-1], dtype=np.int64))

    @property
    def row_ptr(self):
        if self._row_ptr is None:
            cnt = np.bincount(self.row, minlength=self.n_rows)
            rp = np.zeros(self.n_rows + 1, np.int64)
            np.cumsum(cnt, out=rp[1:])
            self._row_ptr = rp
        return self._row_ptr

    def __len__(self):
        return len(self.row)

    def __repr__(self):
        return "Runs(shape=%r, runs=%d, quantum=%r)" % (self.shape, len(self), self.quantum)

    def coords(self):
        """``(n, ndim-1)`` leading coordinates of every run."""
        return np.stack(np.unravel_index(self.row, self.shape[:-1]), axis=1)

    def validate(self):
        """Raise ValueError if the arrays break the format."""
        n = len(self.row)
        if len(self.start) != n or len(self.end) != n:
            raise ValueError("row/start/end lengths differ")
        if not n:
            return
        if self.row.min() < 0 or self.row.max() >= self.n_rows:
            raise ValueError("row out of range")
        if not np.all(self.end > self.start):
            raise ValueError("empty or reversed run")
        if self.start.min() < 0 or self.end.max() > self.shape[-1]:
            raise ValueError("run outside [0, W)")
        same = self.row[1:] == self.row[:-1]
        if np.any(self.row[1:] < self.row[:-1]) or np.any(same & (self.start[1:] <= self.end[:-1])):
            raise ValueError("runs not sorted, or overlapping / touching inside a row")
        q = self.quantum
        if np.any(np.mod(self.start, q)) or np.any(np.mod(self.end, q)):
            raise ValueError("endpoint not a multiple of the quantum")

    def equals(self, other):
        return (self.shape == other.shape and np.array_equal(self.row, other.row)
                and np.array_equal(self.start, other.start)
                and np.array_equal(self.end, other.end))


def from_dense(mask):
    """Dense boolean array (``ndim >= 1``) -> :class:`Runs` (pixel-aligned)."""
    m = np.asarray(mask, bool)
    W = m.shape[-1]
    flat = m.reshape(-1, W)
    pad = np.zeros((flat.shape[0], W + 2), np.int8)
    pad[:, 1:-1] = flat
    d = np.flatnonzero(np.diff(pad, axis=1))
    st = d[0::2]
    en = d[1::2]
    return Runs(m.shape, st // (W + 1), (st % (W + 1)).astype(np.float64),
                (en % (W + 1)).astype(np.float64))


def to_dense(runs):
    """:class:`Runs` (pixel-aligned) -> dense boolean array of ``runs.shape``."""
    W = runs.shape[-1]
    if np.any(np.mod(runs.start, 1)) or np.any(np.mod(runs.end, 1)):
        raise ValueError("to_dense needs pixel-aligned runs")
    acc = np.zeros(runs.n_rows * (W + 1), np.int8)
    base = runs.row * (W + 1)
    acc[base + runs.start.astype(np.int64)] = 1
    acc[base + runs.end.astype(np.int64)] = -1
    acc = acc.reshape(runs.n_rows, W + 1)[:, :W]
    return (np.cumsum(acc, axis=1, dtype=np.int8) > 0).reshape(runs.shape)


def save(path, runs):
    np.savez(path, row=runs.row, start=runs.start, end=runs.end,
             shape=np.asarray(runs.shape, np.int64), quantum=np.float64(runs.quantum))


def load(path):
    with np.load(path) as z:
        return Runs(tuple(int(v) for v in z["shape"]), z["row"], z["start"], z["end"],
                    float(z["quantum"]))
