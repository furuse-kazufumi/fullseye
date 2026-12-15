#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Region-family benchmark: per-element operations on many regions at once.

    python3 rrb_family.py [--suite quick|standard] [--cases REGEX] [--threads 1,4]
        [--repeat 3] [--slow-ms 2000] [--methods batched,numpy,loop,label]
        [--loop-mem-gb 2]
        [--out family.jsonl] [--table family.txt] [--root DIR]

Inputs (seeded): blobs on a jittered grid (each blob a perturbed ellipse / ellipsoid in its
own cell, so blobs never touch) -- 2-D 2048^2 with 1k / 10k / 100k blobs and 8 large
ones, 3-D 256^3 with 1k / 10k blobs and 4 large ones.  The family is the label image read
with ``from_labels`` (untimed).

Operations: ``connection`` (of the union), per-element ``dilate`` / ``erode`` /
``opening`` with box r = 1, 3, 7 and disc / ball (polygonal) r = 3, 7, per-element
``features`` (area, bounding box, centroid), element-wise ``intersection`` of the family
with a copy shifted by one pixel on every axis.

Methods (each timed on its own):

* ``batched`` -- the family operation (one call; native layer when built), at every
  thread count;
* ``numpy`` -- the same call with the native layer off (single thread);
* ``loop`` -- the single-region operation in a Python loop over the elements (elements
  taken out of the family untimed), at every thread count.  A single region with an
  extent keeps its row pointers over the whole extent box, so the loop needs about
  ``elements * extent rows * 8`` bytes for the elements and as much again per result
  list; above ``--loop-mem-gb`` for one such array the loop is skipped (a ``skipped``
  record says so);
* ``label`` -- numpy on the label image, done fairly: per label, the bounding box
  (computed once, untimed, like ``find_objects``) grown by the element's reach is cut out
  and the dense decomposed morphology is applied to ``crop == label`` (an erosion of a
  crop that meets the image edge pads it with foreground there: the outside is ignored); features with
  ``bincount``; intersection as ``(L == L2) & (L > 0)``; connection by label propagation
  over the dense image (min over the neighbours with pointer jumping until stable).

Timing: one untimed warm-up unless the first run is slower than ``--slow-ms`` (then that
run is the only one and the note says so), else best of ``--repeat``.  Every method's
result is checked against the batched one (per-element areas in lattice units, and the
element count); ``ok`` false marks a mismatch.
"""
from __future__ import annotations

import argparse
import gc
import json
import math
import os
import re
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = "rrbench-family"
CASE_SET = "rrbench-family-1"


# ===================================================================== inputs ===
def blob_labels(shape, n, seed, fill=0.32):
    """Label image of about ``n`` separated blobs on a jittered grid (int32, row-major
    labels from 1)."""
    rng = np.random.default_rng(seed)
    nd = len(shape)
    g = max(1, int(round(n ** (1.0 / nd))))
    cell = [s / g for s in shape]
    ncell = g ** nd
    jit = rng.uniform(-0.12, 0.12, (ncell, nd))
    rad = rng.uniform(0.55, 1.0, (ncell, nd)) * fill
    ph = rng.uniform(0, 2 * np.pi, ncell)
    k = rng.integers(2, 6, ncell)
    amp = rng.uniform(0.0, 0.18, ncell)
    grids = np.meshgrid(*[np.arange(s) for s in shape], indexing="ij", sparse=True)
    cidx = 0
    loc = []
    for a in range(nd):
        ca = np.minimum((grids[a] / cell[a]).astype(np.int64), g - 1)
        cidx = cidx * g + ca
        loc.append(ca)
    rr = 0.0
    ang = None
    u = []
    for a in range(nd):
        centre = (loc[a] + 0.5 + jit[cidx, a]) * cell[a]
        d = (grids[a] - centre) / (rad[cidx, a] * cell[a])
        u.append(d)
        rr = rr + d * d
    ang = np.arctan2(u[0], u[-1])
    lim = 1.0 + amp[cidx] * np.sin(k[cidx] * ang + ph[cidx])
    inside = rr <= lim * lim
    lab = np.where(inside, cidx + 1, 0)
    # renumber in first-pixel order so labels match connection()'s order
    flat = lab.reshape(-1)
    nz = np.flatnonzero(flat)
    vals = flat[nz]
    first = np.full(ncell + 1, np.iinfo(np.int64).max, np.int64)
    np.minimum.at(first, vals, nz)
    used = np.flatnonzero(first[1:] < np.iinfo(np.int64).max) + 1
    order = used[np.argsort(first[used], kind="stable")]
    remap = np.zeros(ncell + 1, np.int64)
    remap[order] = np.arange(1, len(order) + 1)
    return remap[lab].astype(np.int32)


INPUTS = {
    "2d2048_blobs1k": ((2048, 2048), 1000, 101),
    "2d2048_blobs10k": ((2048, 2048), 10000, 102),
    "2d2048_blobs100k": ((2048, 2048), 100000, 103),
    "2d2048_large8": ((2048, 2048), 8, 104),
    "3d256_blobs1k": ((256, 256, 256), 1000, 201),
    "3d256_blobs10k": ((256, 256, 256), 10000, 202),
    "3d256_large4": ((256, 256, 256), 4, 203),
}

OPS = (["connection"]
       + ["%s/box%d" % (op, r) for op in ("dilate", "erode", "opening") for r in (1, 3, 7)]
       + ["%s/disc%d" % (op, r) for op in ("dilate", "erode", "opening") for r in (3, 7)]
       + ["features", "intersection"])

SUITES = {
    "quick": (["2d2048_blobs10k", "3d256_blobs1k"],
              ["connection", "dilate/box3", "erode/box3", "opening/disc3", "features",
               "intersection"]),
    "standard": (list(INPUTS), OPS),
}


# ===================================================================== loading ===
def load_realrun(root):
    root = os.path.abspath(root or os.path.dirname(os.path.dirname(HERE)))
    if root not in sys.path:
        sys.path.insert(0, root)
    import realrun
    return realrun


def element(R, op_name, nd):
    kind, r = re.match(r"(box|disc)(\d+)", op_name.split("/")[1]).groups()
    r = int(r)
    if kind == "box":
        return R.se.box((r,) * nd)
    return R.se.sphere(nd, r, exact=False)


# ===================================================================== methods ===
def m_batched(R, ctx, op, native):
    F = ctx["F"]
    if op == "connection":
        return lambda: R.connection(ctx["X"], native=native)
    if op == "features":
        return lambda: R.features(F, native=native)
    if op == "intersection":
        return lambda: R.intersection(F, ctx["G"], family="each", native=native)
    fn = getattr(R, op.split("/")[0])
    el = element(R, op, F.ndim)
    return lambda: fn(F, el, family="each", native=native)


def m_loop(R, ctx, op):
    elems = ctx["elems"]
    if op == "connection":
        return None
    if op == "features":
        return lambda: [(r.area(), r.bbox(), R.centroid(r)) for r in elems]
    if op == "intersection":
        pairs = list(zip(elems, ctx["gelems"]))
        return lambda: [R.intersection(a, b) for a, b in pairs]
    fn = getattr(R, op.split("/")[0])
    el = element(R, op, ctx["F"].ndim)
    return lambda: [fn(r, el) for r in elems]


def _boxes(L, m):
    """Per-label bounding boxes ``(lo, hi)`` of shape ``(m, nd)`` (like find_objects)."""
    nd = L.ndim
    lo = np.full((m + 1, nd), np.iinfo(np.int64).max, np.int64)
    hi = np.full((m + 1, nd), -1, np.int64)
    nz = np.flatnonzero(L.reshape(-1))
    lab = L.reshape(-1)[nz]
    coords = np.unravel_index(nz, L.shape)
    for a in range(nd):
        np.minimum.at(lo[:, a], lab, coords[a])
        np.maximum.at(hi[:, a], lab, coords[a])
    return lo[1:], hi[1:] + 1


def m_label(R, ctx, op):
    L, m = ctx["L"], ctx["m"]
    from realrun import _dense
    if op == "features":
        def run():
            flat = L.reshape(-1)
            area = np.bincount(flat, minlength=m + 1)[1:]
            idx = np.arange(flat.size)
            nz = flat > 0
            labs = flat[nz]
            coords = np.unravel_index(idx[nz], L.shape)
            cen = [np.bincount(labs, c.astype(np.float64), minlength=m + 1)[1:] / area
                   for c in coords]
            lo = np.full((m + 1, L.ndim), np.iinfo(np.int64).max, np.int64)
            hi = np.full((m + 1, L.ndim), -1, np.int64)
            for a, c in enumerate(coords):
                np.minimum.at(lo[:, a], labs, c)
                np.maximum.at(hi[:, a], labs, c)
            return area, cen, lo, hi
        return run
    if op == "intersection":
        L2 = ctx["L2"]
        return lambda: np.where((L == L2) & (L > 0), L, 0)
    if op == "connection":
        if ctx["large"]:
            return None                  # propagation over very large blobs: too slow
        return lambda: _propagate(L > 0, 8 if L.ndim == 2 else 26)
    name = op.split("/")[0]
    el = element(R, op, L.ndim)
    seq = {"dilate": (False,), "erode": (True,), "opening": (True, False)}[name]
    lead_r, xr = el.reach()
    reach = np.array(list(lead_r) + [int(math.ceil(xr))], np.int64) * len(seq)
    step = np.array(list(lead_r) + [int(math.ceil(xr))], np.int64)
    lo, hi = ctx["boxes"]
    sl, pads = [], []
    for i in range(m):
        a = np.maximum(lo[i] - reach, 0)
        b = np.minimum(hi[i] + reach, L.shape)
        sl.append(tuple(slice(int(x), int(y)) for x, y in zip(a, b)))
        # erosion ignores the outside of the image: pad with foreground where the crop
        # meets the image edge (None: the crop is inside, nothing to pad)
        pw = [(int(s) if x == 0 else 0, int(s) if y == n else 0)
              for x, y, n, s in zip(a, b, L.shape, step)]
        pads.append(pw if any(u or v for u, v in pw) else None)

    def run():
        out = []
        for i in range(m):
            cur = L[sl[i]] == i + 1
            pw = pads[i]
            for er in seq:
                if er and pw is not None:
                    big = np.pad(cur, pw, constant_values=True)
                    big = _dense.morph(big, el, True)
                    cur = big[tuple(slice(u, u + n) for (u, _), n in zip(pw, cur.shape))]
                else:
                    cur = _dense.morph(cur, el, er)
            out.append(cur)
        return out
    return run


def _propagate(mask, conn):
    """Dense connected components: label = min flat index in the component (min over
    neighbours, then pointer jumping, until stable)."""
    nd = mask.ndim
    big = np.iinfo(np.int64).max
    idx = np.arange(mask.size, dtype=np.int64).reshape(mask.shape)
    lab = np.where(mask, idx, big)
    k = {8: 2, 26: 3, 4: 1, 6: 1, 18: 2}[conn]
    import itertools
    offs = [d for d in itertools.product((-1, 0, 1), repeat=nd) if 0 < sum(map(abs, d)) <= k]
    while True:
        new = lab.copy()
        for d in offs:
            src = tuple(slice(max(0, -o), n - max(0, o)) for o, n in zip(d, mask.shape))
            dst = tuple(slice(max(0, o), n - max(0, -o)) for o, n in zip(d, mask.shape))
            np.minimum(new[dst], lab[src], out=new[dst])
        new = np.where(mask, new, big)
        flat = new.reshape(-1)
        fm = flat < big
        while True:                       # pointer jumping
            j = flat.copy()
            j[fm] = flat[flat[fm]]
            if np.array_equal(j, flat):
                break
            flat = j
        new = flat.reshape(mask.shape)
        if np.array_equal(new, lab):
            return lab
        lab = new


# ====================================================================== checks ===
def areas_of(R, op, res, ctx):
    """Per-element areas in pixels (or units) for the cross-check, or the count."""
    if op == "connection":
        if isinstance(res, np.ndarray):
            return ("count", int(len(np.unique(res[res < np.iinfo(np.int64).max]))))
        return ("count", R.count(res))
    if op == "features":
        if isinstance(res, tuple) and isinstance(res[0], np.ndarray):
            return ("area", np.asarray(res[0], np.float64))
        if isinstance(res, dict):
            return ("area", np.asarray(res["area"], np.float64))
        return ("area", np.array([v[0] for v in res], np.float64))
    if isinstance(res, list):
        if res and isinstance(res[0], np.ndarray):
            return ("area", np.array([float(c.sum()) for c in res]))
        return ("area", np.array([r.area() for r in res], np.float64))
    if isinstance(res, np.ndarray):
        return ("area", np.bincount(res.reshape(-1), minlength=ctx["m"] + 1)[1:]
                .astype(np.float64))
    return ("area", np.asarray(R.area(res, family="each"), np.float64))


def same_check(a, b):
    if a[0] != b[0]:
        return False
    if a[0] == "count":
        return a[1] == b[1]
    return a[1].shape == b[1].shape and np.array_equal(a[1], b[1])


# ===================================================================== timing ===
def timed(fn, repeat, slow_ms):
    gc.collect()
    gc.disable()
    try:
        t0 = time.perf_counter()
        res = fn()
        first = (time.perf_counter() - t0) * 1e3
        if first >= slow_ms:
            return first, 1, res, "single run (first run %.0f ms >= %.0f ms)" % (first,
                                                                                 slow_ms)
        best = math.inf
        for _ in range(repeat):
            t0 = time.perf_counter()
            res = fn()
            best = min(best, (time.perf_counter() - t0) * 1e3)
        return best, repeat, res, ""
    finally:
        gc.enable()


# ======================================================================= main ===
def build_ctx(R, name):
    shape, n, seed = INPUTS[name]
    L = blob_labels(shape, n, seed)
    F = R.from_labels(L)
    m = F.count()
    nd = len(shape)
    L2 = np.zeros_like(L)
    L2[(slice(1, None),) * nd] = L[(slice(None, -1),) * nd]
    G = R.from_labels(L2, count=m)
    ctx = {"L": L, "L2": L2, "F": F, "G": G, "m": m, "X": R.union_all(F),
           "large": n < 100, "boxes": _boxes(L, m),
           "loop_bytes": m * (int(np.prod(shape[:-1], dtype=np.int64)) + 1) * 8}
    ctx["elems"] = list(F)
    ctx["gelems"] = list(G)
    return ctx


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--suite", default="standard", choices=sorted(SUITES))
    ap.add_argument("--cases", default=None, help="regex on 'input/op'")
    ap.add_argument("--threads", default="1,4")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--slow-ms", type=float, default=2000.0)
    ap.add_argument("--methods", default="batched,numpy,loop,label")
    ap.add_argument("--loop-mem-gb", type=float, default=2.0)
    ap.add_argument("--root", default=None, help="checkout that contains realrun/")
    ap.add_argument("--out", default=None)
    ap.add_argument("--table", default=None)
    args = ap.parse_args(argv)
    R = load_realrun(args.root)
    from realrun import _native
    threads = [int(t) for t in args.threads.split(",")]
    methods = args.methods.split(",")
    inputs, ops = SUITES[args.suite]
    out = open(args.out, "w") if args.out else None
    st = _native.status()
    head = {"type": "header", "bench": BENCH, "case_set": CASE_SET, "suite": args.suite,
            "threads": threads, "repeat": args.repeat, "slow_ms": args.slow_ms,
            "native": {k: st.get(k) for k in ("ok", "reason", "openmp")},
            "date": time.strftime("%Y-%m-%dT%H:%M:%S")}
    try:
        sys.path.insert(0, HERE)
        import rrbench
        head["machine"] = rrbench.machine_info()
    except Exception:                       # pragma: no cover - informational only
        pass
    if out:
        out.write(json.dumps(head) + "\n")
    rows = []
    for name in inputs:
        sel = [op for op in ops if not args.cases or re.search(args.cases, name + "/" + op)]
        if not sel:
            continue
        t0 = time.perf_counter()
        ctx = build_ctx(R, name)
        print("# %s: %d elements, %d runs (inputs %.1f s)" % (
            name, ctx["m"], ctx["F"].run_count(), time.perf_counter() - t0), flush=True)
        for op in sel:
            ref = None
            plan = []
            for meth in methods:
                if meth == "batched" and st["ok"]:
                    plan += [(meth, th, m_batched(R, ctx, op, "auto")) for th in threads]
                elif meth == "numpy":
                    plan.append((meth, 1, m_batched(R, ctx, op, "off")))
                elif meth == "loop" and ctx["loop_bytes"] > args.loop_mem_gb * 2**30:
                    rec = {"type": "skipped", "case_set": CASE_SET, "input": name,
                           "op": op, "method": meth,
                           "note": "per-element row pointers need %.1f GB" % (
                               ctx["loop_bytes"] / 2**30)}
                    if out:
                        out.write(json.dumps(rec) + "\n")
                    print("  %-16s %-12s %-8s skipped (%s)" % (name, op, meth, rec["note"]),
                          flush=True)
                elif meth == "loop":
                    fn = m_loop(R, ctx, op)
                    if fn is not None:
                        plan += [(meth, th, fn) for th in (threads if st["ok"] else [1])]
                elif meth == "label":
                    fn = m_label(R, ctx, op)
                    if fn is not None:
                        plan.append((meth, 1, fn))
            for meth, th, fn in plan:
                _native.set_threads(th)
                ms, rep, res, note = timed(fn, args.repeat, args.slow_ms)
                _native.set_threads(0)
                chk = areas_of(R, op, res, ctx)
                if ref is None:
                    ref = chk
                ok = same_check(chk, ref)
                rec = {"type": "result", "case_set": CASE_SET, "input": name, "op": op,
                       "method": meth, "threads": th, "ms": round(ms, 3), "repeat": rep,
                       "elements": ctx["m"], "runs": ctx["F"].run_count(), "ok": ok,
                       "note": note}
                rows.append(rec)
                if out:
                    out.write(json.dumps(rec) + "\n")
                    out.flush()
                print("  %-16s %-12s %-8s t=%d %10.2f ms %s%s" % (
                    name, op, meth, th, ms, "" if ok else "MISMATCH ", note), flush=True)
                del res
    if out:
        out.close()
    table = format_table(rows, threads)
    print(table)
    if args.table:
        with open(args.table, "w") as fh:
            fh.write(table + "\n")
    return 0


def format_table(rows, threads):
    cols = [("batched", t) for t in threads] + [("numpy", 1)] + \
        [("loop", t) for t in threads] + [("label", 1)]
    idx = {}
    order = []
    for r in rows:
        k = (r["input"], r["op"])
        if k not in idx:
            idx[k] = {}
            order.append(k)
        idx[k][(r["method"], r["threads"])] = r
    head = ["input", "op", "elements"] + ["%s@%d" % c for c in cols] + \
        ["loop/batched", "label/batched"]
    lines = [" | ".join(head), " | ".join("---" for _ in head)]
    for k in order:
        d = idx[k]
        cells = [k[0], k[1], str(next(iter(d.values()))["elements"])]
        for c in cols:
            r = d.get(c)
            if r is None:
                cells.append("-")
            else:
                cells.append("%.1f%s%s" % (r["ms"], "" if r["ok"] else "!",
                                           "*" if r["repeat"] == 1 else ""))
        best = [d[c]["ms"] for c in d if c[0] == "batched"]
        lp = [d[c]["ms"] for c in d if c[0] == "loop"]
        lb = d.get(("label", 1))
        b = min(best) if best else None
        cells.append("%.0fx" % (min(lp) / b) if b and lp else "-")
        cells.append("%.1fx" % (lb["ms"] / b) if b and lb else "-")
        lines.append(" | ".join(cells))
    lines.append("")
    lines.append("ms, best of repeat; * = single run (slow); ! = result differs from the "
                 "first method; ratios use the faster batched thread count")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
