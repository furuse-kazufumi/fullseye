#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Fit the cost model of ``realrun.morph`` (:data:`realrun.morph.COSTS`) on this machine.

Times every applicable engine on the benchmark inputs (median of ``--repeat`` runs, one
thread unless ``--threads``), fits each engine's per-unit costs by relative least squares
(non-negative), then prints the fitted table and, per case, how much slower the engine the
model picks is than the fastest one ("regret").

    python3 tools/calibrate_realrun_costs.py [--repeat 5] [--threads 1] [--numpy]

Paste the printed ``COSTS`` into ``realrun/morph.py`` to adopt it.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

from realrun import _native, morph as M, se as S  # noqa: E402
from realrun.runset import RunSet  # noqa: E402
import realrun_cases as C  # noqa: E402


def median_ms(fn, repeat):
    t = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        fn()
        t.append(time.perf_counter() - t0)
    return float(np.median(t)) * 1e3


def nnls_rel(F, t):
    """min sum(((F c - t) / t)^2), c >= 0 (active set by dropping negative terms)."""
    F = np.asarray(F, float)
    t = np.asarray(t, float)
    A = F / t[:, None]
    b = np.ones(len(t))
    act = list(range(F.shape[1]))
    while True:
        c = np.zeros(F.shape[1])
        sol, *_ = np.linalg.lstsq(A[:, act], b, rcond=None)
        c[act] = sol
        neg = [i for i in act if c[i] < 0]
        if not neg:
            return c
        act.remove(min(neg, key=lambda i: c[i]))


def cases(numpy_engines):
    out = [("2D 1024 part", C.part_2d(1024)), ("2D 1024 text", C.text_2d(1024)),
           ("2D 1024 lines", C.thin_lines_2d(1024)),
           ("2D 512 speckle 10%", C.speckle_2d(512, 0.1)),
           ("2D 512 speckle 50%", C.speckle_2d(512, 0.5)),
           ("2D 2048 speckle 10%", C.speckle_2d(2048, 0.1)),
           ("3D 128 ball+axes", C.ball_axes_3d(128)), ("3D 128 porous", C.porous_3d(128))]
    if not numpy_engines:
        out += [("2D 2048 speckle 50%", C.speckle_2d(2048, 0.5)),
                ("3D 256 ball+axes", C.ball_axes_3d(256))]
    return out


def elements(nd):
    return [("box1", S.box((1,) * nd)), ("box3", S.box((3,) * nd)), ("box7", S.box((7,) * nd)),
            ("box15", S.box((15,) * nd)), ("poly3", S.sphere(nd, 3, exact=False)), ("poly7", S.sphere(nd, 7, exact=False)),
            ("poly15", S.sphere(nd, 15, exact=False)), ("exact3", S.sphere(nd, 3, exact=True)),
            ("exact7", S.sphere(nd, 7, exact=True)), ("exact15", S.sphere(nd, 15, exact=True)),
            ("poly4", S.sphere(nd, 4, exact=False)), ("poly31", S.sphere(nd, 31, exact=False)),
            ("exact4", S.sphere(nd, 4, exact=True)), ("exact31", S.sphere(nd, 31, exact=True))]


def fit(raw, native_ok):
    """Per-engine costs (relative NNLS) and the runs-vs-bits log-ratio (least squares)."""
    costs = {}
    data = {}
    ratio_x, ratio_y = [], []
    for r in raw:
        f = M._features_from(r["counts"], r["erode"], native_ok)
        ms = r["ms"]
        for eng, fv in f.items():
            if eng == "runs-vs-bits":
                if "native-bits" in ms and "native-runs" in ms:
                    ratio_x.append(fv)
                    ratio_y.append(np.log(ms["native-bits"] / ms["native-runs"]))
            elif eng in ms:
                data.setdefault(eng, []).append((fv, ms[eng] * 1e6))
    for eng, rows in data.items():
        F = [fv for fv, _ in rows]
        t = np.array([v for _, v in rows])
        c = nnls_rel(F, t)
        err = np.abs(np.asarray(F) @ c / t - 1.0)
        costs[eng] = [float("%.3g" % v) for v in c]
        print("%-13s n=%3d  %s  rel.err median %.2f max %.2f"
              % (eng, len(t), costs[eng], np.median(err), err.max()))
    if ratio_x:
        c, *_ = np.linalg.lstsq(np.asarray(ratio_x), np.asarray(ratio_y), rcond=None)
        res = np.asarray(ratio_x) @ c - np.asarray(ratio_y)
        costs["runs-vs-bits"] = [float("%.3g" % v) for v in c]
        print("%-13s n=%3d  %s  log-ratio residual sd %.2f"
              % ("runs-vs-bits", len(ratio_y), costs["runs-vs-bits"], np.std(res)))
    return costs


def report(raw, costs, native_ok):
    saved = dict(M.COSTS)
    M.COSTS.update(costs)
    try:
        print("\nregret (time of the model's pick / fastest measured), cases with > 25%:")
        reg = []
        for r in raw:
            ms = r["ms"]
            if not ms:
                continue
            est = M._estimate_from(M._features_from(r["counts"], r["erode"], native_ok))
            est = {k: v for k, v in est.items() if k in ms}
            if not est:
                continue
            pick = min(est, key=est.get)
            fast = min(ms, key=ms.get)
            q = ms[pick] / ms[fast]
            reg.append(q)
            if q > 1.25:
                print("  %-20s %-7s %-6s pick %s %.2f ms, best %s %.2f ms (x%.2f)"
                      % (r["case"], r["se"], "erode" if r["erode"] else "dilate", pick,
                         ms[pick], fast, ms[fast], q))
        print("regret median x%.3f, mean x%.3f, max x%.2f over %d cases"
              % (np.median(reg), np.mean(reg), max(reg), len(reg)))
    finally:
        M.COSTS.clear()
        M.COSTS.update(saved)
    print("\nCOSTS = {")
    for k, v in costs.items():
        print('    "%s": %s,' % (k, v))
    print("}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--numpy", action="store_true", help="fit the numpy engines instead")
    ap.add_argument("--save", default=None, help="write the raw measurements (json)")
    ap.add_argument("--load", default=None, help="refit saved measurements, no timing")
    ap.add_argument("--max-ms", type=float, default=400.0,
                    help="skip an engine on a case once one call takes longer")
    a = ap.parse_args(argv)
    native_ok = not a.numpy
    if a.load:
        with open(a.load) as fh:
            raw = json.load(fh)["rows"]
        report(raw, fit(raw, native_ok), native_ok)
        return 0
    if native_ok and not _native.available():
        print("native layer not available:", _native.status()["reason"])
        return 1
    _native.set_threads(a.threads)
    raw = []
    for name, m in cases(a.numpy):
        A = RunSet.from_dense(m)
        for lab, el in elements(m.ndim):
            cnt = M._counts(A, el, True)
            for erode in (False, True):
                engines = [k for k in M._estimate_from(M._features_from(cnt, erode, native_ok))]
                times = {}
                for eng in engines:
                    t0 = time.perf_counter()
                    M._apply(A, el, erode, eng, "auto")
                    if (time.perf_counter() - t0) * 1e3 > a.max_ms:
                        continue
                    times[eng] = median_ms(lambda: M._apply(A, el, erode, eng, "auto"), a.repeat)
                raw.append({"case": name, "se": lab, "erode": erode, "counts": cnt, "ms": times})
                print("%-20s %-7s %-6s %s" % (name, lab, "erode" if erode else "dilate",
                      "  ".join("%s %.2f" % (k, v) for k, v in times.items())), flush=True)
    if a.save:
        with open(a.save, "w") as fh:
            json.dump({"threads": a.threads, "rows": raw}, fh, indent=1)
    costs = fit(raw, native_ok)
    report(raw, costs, native_ok)
    return 0


if __name__ == "__main__":
    sys.exit(main())
