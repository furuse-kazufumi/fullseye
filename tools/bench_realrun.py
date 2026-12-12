#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Time run morphology (``realrun``) against dense numpy on a few fixed inputs.

Every timed result is first checked for equality between the run path and the dense
path; a mismatch stops the script.  Times are the best of ``--repeat`` runs in ms,
single thread as numpy runs it, on whatever machine runs the script -- they are
reference figures for that machine only.

Columns:
* ``runs``    -- realrun numpy run engine (``path="runs", native="off"``);
* ``native``  -- the same with the optional ctypes layer, when it is built and covers the
  element (``-`` otherwise);
* ``dense``   -- dense numpy with the same element decomposition (``realrun._dense``),
  input already dense (conversion not timed);
* ``auto``    -- ``path="auto"`` (the dense switch decides; conversion included), with the
  chosen path.

Grey rows compare the Domain-restricted run passes with a dense van Herk / Gil-Werman
over the whole array (``-inf`` outside the Domain).

    python3 tools/bench_realrun.py [--repeat 3] [--build-native path/to/realrun_morph.c]
"""
from __future__ import annotations

import argparse
import os
import platform
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import realrun as R  # noqa: E402
from realrun import _dense, _native, se as S  # noqa: E402
from realrun.runset import RunSet  # noqa: E402


def best(fn, repeat):
    t = []
    out = None
    for _ in range(repeat):
        t0 = time.perf_counter()
        out = fn()
        t.append(time.perf_counter() - t0)
    return min(t) * 1e3, out


def part_2d(n=512):
    y, x = np.mgrid[0:n, 0:n]
    m = (np.abs(y - n / 2) < n * 0.35) & (np.abs(x - n / 2) < n * 0.4)
    for cy, cx, r in ((0.3, 0.3, 0.08), (0.3, 0.7, 0.08), (0.7, 0.5, 0.12)):
        m &= (y - cy * n) ** 2 + (x - cx * n) ** 2 > (r * n) ** 2
    m |= ((y - n / 2) ** 2 + (x - n / 2) ** 2 < (0.45 * n) ** 2) & \
         ((y - n / 2) ** 2 + (x - n / 2) ** 2 > (0.42 * n) ** 2)
    m[int(0.85 * n):int(0.88 * n), int(0.1 * n):int(0.9 * n)] = True
    return m


def ball_axes_3d(n=128):
    z, y, x = np.mgrid[0:n, 0:n, 0:n].astype(np.float32)
    c = n / 2.0
    m = ((z - c) ** 2 + (y - c) ** 2 + (x - c) ** 2) <= (n * 0.22) ** 2
    m |= ((y - c) ** 2 + (x - c) ** 2) <= (n * 0.06) ** 2
    return m


def dense_grey(values, dmask, radii):
    """Dense vHGW per axis over the whole array, -inf outside the Domain."""
    v = np.where(dmask, values, -np.inf)
    for ax in range(v.ndim - 1, -1, -1):
        r = radii[ax]
        if not r:
            continue
        k = 2 * r + 1
        a = np.moveaxis(v, ax, -1)
        n = a.shape[-1]
        nb = -(-(n + 2 * r) // k)
        buf = np.full(a.shape[:-1] + (nb * k + k,), -np.inf)
        buf[..., r:r + n] = a
        blk = buf[..., :nb * k].reshape(a.shape[:-1] + (nb, k))
        g = np.maximum.accumulate(blk, axis=-1).reshape(a.shape[:-1] + (nb * k,))
        h = np.maximum.accumulate(blk[..., ::-1], axis=-1)[..., ::-1].reshape(g.shape)
        g = np.concatenate([g, np.full(a.shape[:-1] + (k,), -np.inf)], axis=-1)
        out = np.maximum(h[..., :n], g[..., k - 1:k - 1 + n])
        v = np.moveaxis(out, -1, ax)
    return np.where(dmask, v, values)


def binary_rows(name, m, cases, repeat, rows):
    A = RunSet.from_dense(m)
    for label, el, erode in cases:
        op = R.erode if erode else R.dilate
        t_runs, r_runs = best(lambda: op(A, el, path="runs", native="off"), repeat)
        t_dense, d = best(lambda: _dense.morph(m, el, erode), repeat)
        if not np.array_equal(r_runs.to_dense(), d):
            raise SystemExit("MISMATCH runs vs dense: %s %s" % (name, label))
        t_nat = None
        if _native.available() and _native.try_binary(A, el, erode) is not None:
            t_nat, r_nat = best(lambda: op(A, el, path="runs", native="on"), repeat)
            if not r_nat.equals(r_runs):
                raise SystemExit("MISMATCH native vs numpy: %s %s" % (name, label))
        info = {}
        t_auto, r_auto = best(lambda: op(A, el, info=info), repeat)
        if not r_auto.equals(r_runs):
            raise SystemExit("MISMATCH auto vs runs: %s %s" % (name, label))
        rows.append((name, "%d" % len(A), label, t_runs, t_nat, t_dense,
                     "%.2f (%s)" % (t_auto, info["path"])))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--build-native", metavar="C_SOURCE",
                    help="compile the C prototype into build/realrun_native first")
    args = ap.parse_args()
    if args.build_native:
        print("built", _native.build(args.build_native))
        _native.reset()
    print("realrun benchmark -- measured in this container (reference figures only)")
    print("python %s, numpy %s, %s, %s, cpus=%s" % (
        platform.python_version(), np.__version__, platform.machine(),
        platform.processor() or platform.platform(), os.cpu_count()))
    print("native layer:", _native.status())
    print("dense switch threshold (runs per occupied row): %.1f (provisional)"
          % R.DENSE_RUNS_PER_ROW)
    print("best of %d, ms" % args.repeat)
    rows = []

    m2 = part_2d(512)
    binary_rows("2D 512^2 part", m2, [
        ("dilate box r=7", S.box((7, 7)), False),
        ("erode box r=7", S.box((7, 7)), True),
        ("dilate disc r=7 polygon", S.disc(7), False),
        ("dilate disc r=7 exact", S.disc(7, exact=True), False),
        ("erode disc r=7 exact", S.disc(7, exact=True), True),
    ], args.repeat, rows)

    rng = np.random.default_rng(0)
    sp = rng.random((512, 512)) < 0.5
    binary_rows("2D 512^2 speckle 50%", sp, [
        ("dilate box r=1", S.box((1, 1)), False),
        ("dilate box r=7", S.box((7, 7)), False),
        ("dilate disc r=1 exact", S.disc(1, exact=True), False),
        ("erode disc r=7 polygon", S.disc(7), True),
    ], args.repeat, rows)

    m3 = ball_axes_3d(128)
    binary_rows("3D 128^3 ball+axes", m3, [
        ("dilate box r=7", S.box((7, 7, 7)), False),
        ("erode box r=7", S.box((7, 7, 7)), True),
        ("dilate ball r=7 polyhedral", S.ball(7), False),
        ("dilate ball r=7 exact", S.ball(7, exact=True), False),
        ("erode ball r=7 exact", S.ball(7, exact=True), True),
    ], args.repeat, rows)

    w = max(len(r[0]) for r in rows)
    lw = max(len(r[2]) for r in rows)
    print()
    print("%-*s  %8s  %-*s  %9s  %9s  %9s  %s" % (w, "input", "runs#", lw, "op", "runs",
                                                  "native", "dense", "auto (path)"))
    for name, n, label, tr, tn, td, ta in rows:
        print("%-*s  %8s  %-*s  %9.2f  %9s  %9.2f  %s" % (
            w, name, n, lw, label, tr, "-" if tn is None else "%.2f" % tn, td, ta))

    # grey in a Domain
    print()
    print("grey dilation in a Domain (box), ms")
    print("%-28s  %6s  %3s  %9s  %9s  %9s" % ("input", "domain", "r", "runs", "native",
                                             "dense"))
    vals = rng.normal(size=m3.shape)
    dom = RunSet.from_dense(m3)
    frac = m3.mean()
    for r in (1, 7):
        img = R.DomainImage(vals, dom)
        t_runs, a = best(lambda: R.grey_dilate(img, (r, r, r), native="off"), args.repeat)
        t_dense, b = best(lambda: dense_grey(vals, m3, (r, r, r)), args.repeat)
        if not np.array_equal(a.values, b):
            raise SystemExit("MISMATCH grey runs vs dense r=%d" % r)
        t_nat = None
        if _native.available():
            t_nat, c = best(lambda: R.grey_dilate(img, (r, r, r), native="on"), args.repeat)
            if not np.array_equal(c.values, b):
                raise SystemExit("MISMATCH grey native vs dense r=%d" % r)
        print("%-28s  %5.1f%%  %3d  %9.2f  %9s  %9.2f" % (
            "3D 128^3 ball+axes", 100 * frac, r, t_runs,
            "-" if t_nat is None else "%.2f" % t_nat, t_dense))
    print()
    print("all timed results matched their dense reference")


if __name__ == "__main__":
    main()
