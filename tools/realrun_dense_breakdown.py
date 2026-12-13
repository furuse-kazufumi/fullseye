#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Where the time of a runs -> dense conversion goes, on this machine.

    python3 tools/realrun_dense_breakdown.py                      # 3d256_porous, 2d2048_speckle50
    python3 tools/realrun_dense_breakdown.py --input 2d1024_part --repeat 31 --json out.jsonl

For each benchmark input (``tools/realrun_bench``) it times, median of ``--repeat`` runs:

``total``          ``RunSet.to_dense()`` as the benchmark calls it (allocation + kernel)
``alloc``          only the allocation of the result (``_native.empty_bool``)
``first_touch``    writing zeros into fresh memory from the system (``np.empty`` + fill):
                   page faults; on Windows every large allocation is fresh, zero-filled
``fill_warm``      the same write into memory already touched (memory bandwidth, 1 thread)
``kernel_warm``    the C painter into a warm, reused buffer (endpoints known aligned)
``kernel_check``   the same with the endpoint check (``checked=False``)
``kernel_fresh``   the painter into a fresh ``np.empty`` each time (kernel + page faults)
``kernel_1t``      ``kernel_warm`` on one thread
``kernel_noruns``  the painter with every row empty (only the row clears + thread start)
``call_tiny``      the painter on one short row (ctypes + argument checks + thread start)

plus how many rows take each path of the painter (``memset`` per run, or boundary bits
and a prefix-xor) and the machine (platform, threads, OpenMP, SIMD copy).  Compare two
machines line by line: the line that differs most is where the gap comes from.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, "tools", "realrun_bench")):
    if p not in sys.path:
        sys.path.insert(0, p)

from realrun import _native  # noqa: E402
from realrun.runset import RunSet  # noqa: E402
import rrb_cases as C  # noqa: E402

DEFAULT_INPUTS = ("3d256_porous", "2d2048_speckle50")
TD_RUNS_PER_BYTE = 3          # the painter's path switch (rr_to_dense in realrun_fast.c)


def median_ms(fn, repeat, setup=None):
    t = []
    for _ in range(repeat):
        arg = setup() if setup else None
        t0 = time.perf_counter()
        fn(arg) if setup else fn()
        t.append(time.perf_counter() - t0)
    return float(np.median(t)) * 1e3


def painter_args(rs):
    """The arguments ``RunSet.to_dense`` passes to the painter (captured from one call)."""
    seen = {}
    real = _native.to_dense

    def spy(*a):
        seen["a"] = a
        return real(*a)

    _native.to_dense = spy
    try:
        rs.to_dense()
    finally:
        _native.to_dense = real
    if "a" not in seen:
        raise RuntimeError("to_dense did not call the native painter")
    ptr, s, e, rows, W, upp, x0, out, _ = seen["a"]
    return (_native._c64(ptr), _native._c64(s), _native._c64(e), int(rows), int(W), int(upp),
            int(x0), out.shape)


def breakdown(input_id, repeat):
    rs = RunSet.from_dense(C.make_binary(input_id))
    ptr, s, e, rows, W, upp, x0, shape = painter_args(rs)
    n = rows * W
    cnt = np.diff(ptr)
    row = {"input": input_id, "rows": rows, "W": W, "runs": int(cnt.sum()),
           "rows_empty": int((cnt == 0).sum()),
           "rows_memset": int(((cnt > 0) & (cnt * TD_RUNS_PER_BYTE <= W)).sum()),
           "rows_bits": int((cnt * TD_RUNS_PER_BYTE > W).sum()),
           "bytes": n}
    warm = np.empty((rows, W), bool)
    warm.fill(0)

    def paint(out, checked=True, p=ptr):
        _native.to_dense(p, s, e, rows, W, upp, x0, out, checked)

    rs.to_dense()                                          # warm the library and its cache
    t = {}
    t["total"] = median_ms(rs.to_dense, repeat)
    t["alloc"] = median_ms(lambda: _native.empty_bool(shape), repeat)
    t["first_touch"] = median_ms(lambda b: b.fill(0), repeat,
                                 setup=lambda: np.empty(n, np.uint8))
    t["fill_warm"] = median_ms(lambda: warm.fill(0), repeat)
    t["kernel_warm"] = median_ms(lambda: paint(warm), repeat)
    t["kernel_check"] = median_ms(lambda: paint(warm, checked=False), repeat)
    t["kernel_fresh"] = median_ms(paint, repeat, setup=lambda: np.empty((rows, W), bool))
    old = _native.get_threads()
    try:
        _native.set_threads(1)
        t["kernel_1t"] = median_ms(lambda: paint(warm), repeat)
    finally:
        _native.set_threads(old)
    zero = np.zeros(rows + 1, np.int64)
    t["kernel_noruns"] = median_ms(lambda: paint(warm, p=zero), repeat)
    tiny = np.zeros((1, 64), bool)
    tp, ts, te = (np.array([0, 1], np.int64), np.array([0], np.int64),
                  np.array([upp], np.int64))
    t["call_tiny"] = median_ms(
        lambda: _native.to_dense(tp, ts, te, 1, 64, upp, 0, tiny, True), repeat)
    row.update({k: round(v, 4) for k, v in t.items()})
    return row


def machine():
    st = _native.status()
    return {"platform": platform.platform(), "machine": platform.machine(),
            "python": platform.python_version(), "numpy": np.__version__,
            "threads": st.get("threads"), "openmp": st.get("openmp"), "simd": st.get("simd"),
            "native": st["reason"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", action="append", default=[],
                    help="benchmark input id (repeatable; default: %s)" % ", ".join(DEFAULT_INPUTS))
    ap.add_argument("--repeat", type=int, default=21)
    ap.add_argument("--threads", type=int, default=0, help="0 = the OpenMP default")
    ap.add_argument("--json", default=None, help="also write the rows here (JSON lines)")
    a = ap.parse_args(argv)
    if not _native.available():
        print("native layer unavailable: %s" % _native.status()["reason"], file=sys.stderr)
        return 1
    if a.threads:
        _native.set_threads(a.threads)
    mach = machine()
    print(json.dumps(mach, ensure_ascii=False))
    rows = [breakdown(i, a.repeat) for i in (a.input or DEFAULT_INPUTS)]
    keys = ("total", "alloc", "first_touch", "fill_warm", "kernel_warm", "kernel_check",
            "kernel_fresh", "kernel_1t", "kernel_noruns", "call_tiny")
    print("%-14s" % "ms" + "".join("%18s" % r["input"] for r in rows))
    for k in keys:
        print("%-14s" % k + "".join("%18.3f" % r[k] for r in rows))
    for k in ("rows", "W", "runs", "rows_empty", "rows_memset", "rows_bits"):
        print("%-14s" % k + "".join("%18d" % r[k] for r in rows))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(mach, kind="machine"), ensure_ascii=False) + "\n")
            for r in rows:
                fh.write(json.dumps(dict(r, kind="breakdown")) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
