#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Scenes for choosing the core structure of real runs (design memo 0007).

    python3 rrb_core.py [--scenes REGEX] [--repeat 3] [--out core.jsonl]

Each scene times what one candidate structure would change, on the present core:

* ``sparse`` -- two discs of radius 200 with ``gap`` empty rows between them (0, 1e5,
  1e7 and 1e9).  The present dense row table spans the gap (8 bytes a row); past
  ``MAX_ROWS`` rows the NumPy engines run instead of C.  Operations: ``dilate`` by
  ``disc(3)``, ``connection``, ``holes``, ``union`` with a shifted copy, ``area``.
* ``polyline`` -- a star polygon with ``v`` vertices and radius 2000, painted at the
  row centres into runs (one sweep in NumPy, timed as ``paint``).  It records the runs
  and the bytes of both forms, then times an affine change both ways: on the runs
  (``translate`` then ``zoom`` by 2) and on the vertices followed by one paint.
* ``chain`` -- a 2048^2 machined-part region through translate, mirror, zoom and
  translate: four calls, against the same map composed and applied to the runs once.
  Both results are compared.
* ``bits`` -- a half-filled 2048^2 speckle: ``dilate`` by a 3x3 box on runs against
  the same on rows packed as bits (shift-or on uint64 words), with the dense result
  compared.

Timing: one warm-up, then the best of ``--repeat``.  Output: one JSON line a
measurement (scene, case, op, seconds, and the scene's sizes).  NumPy and the standard
library only, besides ``realrun``.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import realrun as R  # noqa: E402
from realrun.runset import RunSet  # noqa: E402

try:
    from rrb_cases import part_2d, speckle_2d  # noqa: E402
except ImportError:                           # run from the repository root
    from tools.realrun_bench.rrb_cases import part_2d, speckle_2d  # noqa: E402


def _best(fn, repeat):
    fn()
    best = float("inf")
    out = None
    for _ in range(repeat):
        t = time.perf_counter()
        out = fn()
        best = min(best, time.perf_counter() - t)
    return best, out


def _disc_rows(cy, cx, r):
    y = np.arange(int(cy - r), int(cy + r) + 1)
    h = np.sqrt(np.maximum(r * r - (y + 0.5 - cy) ** 2, 0.0))
    ok = h > 0
    return y[ok], cx - h[ok], cx + h[ok]


def scene_sparse(repeat):
    for gap in (0, 10 ** 5, 10 ** 7, 10 ** 9):
        y1, s1, e1 = _disc_rows(0, 300, 200)
        y2, s2, e2 = _disc_rows(400 + gap, 300, 200)
        X = RunSet.from_rows(np.r_[y1, y2], np.r_[s1, s2], np.r_[e1, e2])
        Y = R.translate(X, (3, 2.5))
        span = int(X.rows()[:, 0].max() - X.rows()[:, 0].min() + 1)
        base = dict(scene="sparse", case="gap=%d" % gap, runs=len(X),
                    occupied_rows=int(len(np.unique(X.rows()[:, 0]))), row_span=span,
                    dense_row_table_mb=round(span * 8 / 2 ** 20, 1))
        for op, fn in (("dilate", lambda: R.dilate(X, R.disc(3))),
                       ("connection", lambda: R.connection(X)),
                       ("holes", lambda: R.holes(X)),
                       ("union", lambda: X | Y),
                       ("area", lambda: R.area(X))):
            t, _ = _best(fn, repeat)
            yield dict(base, op=op, seconds=t)


def _star(v, r=2000.0, c=(2500.0, 2500.0)):
    a = np.arange(v) * (2 * np.pi / v)
    rr = np.where(np.arange(v) % 2 == 0, r, 0.55 * r)
    return np.column_stack([c[0] + rr * np.sin(a), c[1] + rr * np.cos(a)])


def paint(P):
    """Runs of a closed polygon (row, x) at the row centres, even-odd rule (NumPy)."""
    y0, y1 = P[:, 0], np.roll(P[:, 0], -1)
    x0, x1 = P[:, 1], np.roll(P[:, 1], -1)
    lo = np.ceil(np.minimum(y0, y1) - 0.5).astype(np.int64)
    hi = np.ceil(np.maximum(y0, y1) - 0.5).astype(np.int64)      # rows lo..hi-1 cross
    n = np.maximum(hi - lo, 0)
    e = np.repeat(np.arange(len(P)), n)
    row = np.repeat(lo, n) + (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n))
    yc = row + 0.5
    x = x0[e] + (yc - y0[e]) * (x1[e] - x0[e]) / (y1[e] - y0[e])
    o = np.lexsort((x, row))
    row, x = row[o], x[o]
    return row[0::2], x[0::2], x[1::2]


def scene_polyline(repeat):
    for v in (8, 64, 1024, 16384):
        P = _star(v)
        tp, (rows, s, e) = _best(lambda: paint(P), repeat)
        tb, X = _best(lambda: RunSet.from_rows(rows, s, e), repeat)
        base = dict(scene="polyline", case="v=%d" % v, vertices=v, runs=len(X),
                    run_bytes=int(len(X) * 16 + len(np.unique(X.rows()[:, 0])) * 8),
                    polyline_bytes=int(v * 16))
        yield dict(base, op="paint", seconds=tp)
        yield dict(base, op="from_rows", seconds=tb)
        t, A = _best(lambda: R.zoom(R.translate(X, (3, 2.5)), (2, 2.0)), repeat)
        yield dict(base, op="affine_on_runs", seconds=t)

        def on_poly():
            Q = (P + [3.0, 2.5]) * 2.0
            r2, s2, e2 = paint(Q)
            return RunSet.from_rows(r2, s2, e2)
        t, B = _best(on_poly, repeat)
        yield dict(base, op="affine_on_polyline", seconds=t,
                   area_runs=R.area(A), area_polyline=R.area(B))
        t, _ = _best(lambda: R.dilate(X, R.disc(5)), repeat)
        yield dict(base, op="dilate_disc5", seconds=t)


def scene_chain(repeat):
    X = RunSet.from_dense(part_2d(2048)).with_extent(None)     # no clipping on the way

    def four():
        Y = R.translate(X, (5, 2.25))
        Y = R.mirror(Y, 1, 1000.0)
        Y = R.zoom(Y, (2, 2.0))
        return R.translate(Y, (-3, 1.5))

    def once():
        q = X.quantum
        r = X.rows()[:, 0]
        s, e = X.ustarts * q, X.uends * q
        # x -> 2 (2000 - (x + 2.25)) + 1.5 ; row -> 2 (row + 5) + {0, 1} - 3
        ns, ne = 2 * (2000.0 - (e + 2.25)) + 1.5, 2 * (2000.0 - (s + 2.25)) + 1.5
        rr = np.repeat(2 * (r + 5) - 3, 2) + np.tile([0, 1], len(r))
        return RunSet.from_rows(rr, np.repeat(ns, 2), np.repeat(ne, 2))
    t4, A = _best(four, repeat)
    t1, B = _best(once, repeat)
    base = dict(scene="chain", case="part_2048", runs=len(X), same=bool(A.equals(B)))
    yield dict(base, op="four_calls", seconds=t4)
    yield dict(base, op="composed_once", seconds=t1)


def _bits_dilate(W):
    """3x3 box dilation on rows packed into uint64 words (bit j of word k = column
    64 k + j)."""
    left = (W << np.uint64(1)) | np.concatenate(
        [np.zeros((W.shape[0], 1), np.uint64), W[:, :-1] >> np.uint64(63)], axis=1)
    right = (W >> np.uint64(1)) | np.concatenate(
        [W[:, 1:] << np.uint64(63), np.zeros((W.shape[0], 1), np.uint64)], axis=1)
    H = W | left | right
    V = H.copy()
    V[1:] |= H[:-1]
    V[:-1] |= H[1:]
    return V


def scene_bits(repeat):
    m = speckle_2d(2048, 0.5)
    X = RunSet.from_dense(m)
    W = np.packbits(m, axis=1, bitorder="little").view(np.uint64)
    t, A = _best(lambda: R.dilate(X, R.box((1, 1))), repeat)
    tb, B = _best(lambda: _bits_dilate(W), repeat)
    same = bool(np.array_equal(
        np.unpackbits(B.view(np.uint8), axis=1, bitorder="little")[:, :2048].astype(bool),
        A.to_dense()[:2048, :2048] if A.to_dense().shape == m.shape else
        A.with_extent(((0, 2048), (0.0, 2048.0))).to_dense()))
    base = dict(scene="bits", case="speckle_2048_half", runs=len(X),
                run_bytes=int(len(X) * 16), bit_bytes=int(W.nbytes), same=same)
    yield dict(base, op="dilate_box1_runs", seconds=t)
    yield dict(base, op="dilate_box1_bits", seconds=tb)


SCENES = {"sparse": scene_sparse, "polyline": scene_polyline, "chain": scene_chain,
          "bits": scene_bits}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--scenes", default=".")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    out = open(a.out, "w") if a.out else None
    for name, fn in SCENES.items():
        if not re.search(a.scenes, name):
            continue
        for rec in fn(a.repeat):
            line = json.dumps(rec, sort_keys=True)
            print(line, flush=True)
            if out:
                out.write(line + "\n")
    if out:
        out.close()


if __name__ == "__main__":
    main()
