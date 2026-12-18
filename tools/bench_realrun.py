#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Benchmark of ``realrun`` against the current fullseye operations, dense numpy and the
first run version, on identical inputs.

Every timed result is checked against a dense reference before it is reported (binary:
``realrun._dense``; grey: dense van Herk / Gil-Werman with -inf / +inf outside the Domain;
set ops and conversions: numpy on the dense arrays); a mismatch stops the script.

Times are the **median** of ``--repeat`` runs after one untimed warm-up, in ms.  A call that
takes longer than ``--slow-ms`` is timed once and marked ``~``; a larger element of the same
family is then skipped for that column (``skip``).  Figures are for the machine that runs
the script only.

Columns
* ``master``  -- the operation of the current fullseye tree that does the same job, where one
  runs without optional packages (see the notes printed at the top);
* ``dense``   -- dense numpy on the dense array (same element decomposition; conversions not
  timed);
* ``v1 np`` / ``v1 C`` -- the first run version (``--first-version DIR``: a checkout of it;
  ``--first-version-lib``: its compiled C layer), numpy run engine / its C layer where it
  covers the case;
* ``new np``  -- this version without the native layer (``native="off"``, path ``auto``);
* ``new 1t`` / ``new Nt`` -- this version, path ``auto``, native layer with 1 / N threads;
  ``engine`` is the engine the cost model picked (1 thread).

    python3 tools/bench_realrun.py [--repeat 5] [--threads 4] [--first-version DIR]
                                   [--first-version-lib LIB] [--quick] [--out FILE]
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import os
import platform
import subprocess
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import realrun as R  # noqa: E402
from realrun import _dense, _native  # noqa: E402
from realrun.runset import RunSet  # noqa: E402
import realrun_cases as C  # noqa: E402

SKIP = "skip"


# ------------------------------------------------------------------------ timing ---
class Timer:
    def __init__(self, repeat, slow_ms):
        self.repeat = repeat
        self.slow_ms = slow_ms

    def __call__(self, fn):
        """(median ms, result, marker); marker '~' = timed once (slow)."""
        t0 = time.perf_counter()
        out = fn()
        first = (time.perf_counter() - t0) * 1e3
        if first > self.slow_ms:
            return first, out, "~"
        t = []
        for _ in range(self.repeat):
            t0 = time.perf_counter()
            out = fn()
            t.append(time.perf_counter() - t0)
        return float(np.median(t)) * 1e3, out, ""


def fmt(v):
    if v is None:
        return "-"
    if v == SKIP:
        return SKIP
    t, mark = v
    if t >= 100:
        return "%s%.0f" % (mark, t)
    if t >= 10:
        return "%s%.1f" % (mark, t)
    return "%s%.2f" % (mark, t)


def ratio(a, b):
    if not isinstance(a, tuple) or not isinstance(b, tuple) or b[0] <= 0:
        return "-"
    return "x%.1f" % (a[0] / b[0])


class Table:
    def __init__(self, out, cols):
        self.out = out
        self.cols = cols
        self.rows = []

    def add(self, *cells):
        self.rows.append([str(c) for c in cells])
        print("  " + " | ".join(str(c) for c in cells), file=sys.stderr, flush=True)

    def flush(self):
        w = [max([len(c)] + [len(r[i]) for r in self.rows]) for i, c in enumerate(self.cols)]
        line = "  ".join("%-*s" % (w[i], c) for i, c in enumerate(self.cols))
        print(line, file=self.out)
        print("-" * len(line), file=self.out)
        for r in self.rows:
            print("  ".join(("%-*s" if i < 3 else "%*s") % (w[i], c) for i, c in enumerate(r)),
                  file=self.out)
        print(file=self.out)


def check(ok, what):
    if not ok:
        raise SystemExit("MISMATCH: " + what)


def best_of(cells, keys):
    b = None
    for k in keys:
        v = cells.get(k)
        if isinstance(v, tuple) and (b is None or v[0] < b[0]):
            b = v
    return b


# ----------------------------------------------------------------- first version ---
def load_first_version(path, lib):
    """Import the first version's package as ``realrun_v1`` (its own native state)."""
    pkg = os.path.join(path, "realrun")
    spec = importlib.util.spec_from_file_location(
        "realrun_v1", os.path.join(pkg, "__init__.py"), submodule_search_locations=[pkg])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["realrun_v1"] = mod
    spec.loader.exec_module(mod)
    nat = sys.modules["realrun_v1._native"]
    nat.reset(lib)
    return mod, nat


# ------------------------------------------------------------------- environment ---
def cpu_model():
    try:
        with open("/proc/cpuinfo") as fh:
            for line in fh:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def cc_version():
    try:
        r = subprocess.run(["gcc", "--version"], capture_output=True, text=True)
        return r.stdout.splitlines()[0]
    except (OSError, IndexError):
        return "unknown"


def optional_packages():
    notes = []
    for mod in ("scipy", "cv2", "skimage", "torch", "numba"):
        try:
            __import__(mod)
            notes.append("%s installed" % mod)
        except ImportError:
            notes.append("%s absent" % mod)
    return notes


# ----------------------------------------------------------------------- binary ---
ELEMS = [("box r=1", "box", 1), ("box r=3", "box", 3), ("box r=7", "box", 7),
         ("box r=15", "box", 15), ("poly r=3", "poly", 3), ("poly r=7", "poly", 7),
         ("poly r=15", "poly", 15), ("exact r=3", "exact", 3), ("exact r=7", "exact", 7),
         ("exact r=15", "exact", 15)]


def make_se(mod, nd, kind, r):
    if kind == "box":
        return mod.se.box((r,) * nd)
    return mod.se.sphere(nd, r, exact=(kind == "exact"))


def bench_binary(out, tm, v1, v1nat, threads, cases, elems, headline):
    print("== binary dilation / erosion (ms) ==", file=out)
    tab = Table(out, ["input", "element", "op", "dense", "v1 np", "v1 C", "new np", "new 1t",
                      "new %dt" % threads, "engine", "1t vs v1", "1t vs dense"])
    for name, m in cases:
        A = RunSet.from_dense(m)
        A1 = v1.RunSet.from_dense(m) if v1 else None
        slow = {}
        print("  %s: %d runs, %.1f%% set" % (name, len(A), 100 * m.mean()), file=out)
        for label, kind, r in elems:
            el = make_se(R, m.ndim, kind, r)
            el1 = make_se(v1, m.ndim, kind, r) if v1 else None
            for erode in (False, True):
                opn = "erode" if erode else "dilate"

                def timed(col, fn):
                    if slow.get((col, kind, opn)):
                        return SKIP, None
                    t, res, mark = tm(fn)
                    if mark:
                        slow[(col, kind, opn)] = True
                    return (t, mark), res

                op = R.erode if erode else R.dilate
                td, ref = timed("dense", lambda: _dense.morph(m, el, erode))
                if ref is None:
                    ref = op(A, el).to_dense()
                cells = {"dense": td}
                if v1:
                    op1 = v1.erode if erode else v1.dilate
                    t, res = timed("v1np", lambda: op1(A1, el1, path="runs", native="off"))
                    if res is not None:
                        check(np.array_equal(res.to_dense(), ref), "v1 np %s %s" % (name, label))
                    cells["v1np"] = t
                    if v1nat.available() and v1nat.try_binary(A1, el1, erode) is not None:
                        t, res = timed("v1c", lambda: op1(A1, el1, path="runs", native="on"))
                        if res is not None:
                            check(np.array_equal(res.to_dense(), ref), "v1 C %s %s" % (name, label))
                        cells["v1c"] = t
                t, res = timed("newnp", lambda: op(A, el, native="off"))
                if res is not None:
                    check(np.array_equal(res.to_dense(), ref), "new np %s %s" % (name, label))
                cells["newnp"] = t
                info = {}
                _native.set_threads(1)
                t, res = timed("new1", lambda: op(A, el, info=info))
                if res is not None:
                    check(np.array_equal(res.to_dense(), ref), "new 1t %s %s" % (name, label))
                cells["new1"] = t
                _native.set_threads(threads)
                t, res = timed("newN", lambda: op(A, el))
                if res is not None:
                    check(np.array_equal(res.to_dense(), ref), "new Nt %s %s" % (name, label))
                cells["newN"] = t
                v1best = best_of(cells, ("v1np", "v1c"))
                tab.add(name, label, opn, fmt(td), fmt(cells.get("v1np")),
                        fmt(cells.get("v1c")), fmt(cells["newnp"]), fmt(cells["new1"]),
                        fmt(cells["newN"]), info.get("engine", "?"),
                        ratio(v1best, cells["new1"]), ratio(td, cells["new1"]))
                if (name, label, opn) in headline:
                    headline[(name, label, opn)] = ("n/a", td, v1best, cells["new1"],
                                                    cells["newN"])
    tab.flush()


# ------------------------------------------------------------------------- grey ---
def dense_grey(values, dmask, radii, erode):
    """Dense vHGW per axis over the whole array, -inf (+inf) outside the Domain."""
    if erode:
        return -dense_grey(-values, dmask, radii, False)
    v = np.where(dmask, values, -np.inf).astype(values.dtype)
    for ax in range(v.ndim - 1, -1, -1):
        r = radii[ax]
        if not r:
            continue
        k = 2 * r + 1
        a = np.moveaxis(v, ax, -1)
        n = a.shape[-1]
        nb = -(-(n + 2 * r) // k)
        buf = np.full(a.shape[:-1] + (nb * k + k,), -np.inf, a.dtype)
        buf[..., r:r + n] = a
        blk = buf[..., :nb * k].reshape(a.shape[:-1] + (nb, k))
        g = np.maximum.accumulate(blk, axis=-1).reshape(a.shape[:-1] + (nb * k,))
        h = np.maximum.accumulate(blk[..., ::-1], axis=-1)[..., ::-1].reshape(g.shape)
        g = np.concatenate([g, np.full(a.shape[:-1] + (k,), -np.inf, a.dtype)], axis=-1)
        out = np.maximum(h[..., :n], g[..., k - 1:k - 1 + n])
        v = np.moveaxis(out, -1, ax)
    return np.where(dmask, v, values)


def bench_grey(out, tm, v1, v1nat, threads, cases, headline):
    print("== grey dilation / erosion by a box in a Domain (ms) ==", file=out)
    print("master: gray_dilation_rect / max_filter / gdilate use scipy.ndimage: not runnable "
          "here.  dense = whole-array vHGW, outside the Domain -inf / +inf.", file=out)
    tab = Table(out, ["input", "domain", "op", "dense", "v1 np", "v1 C", "new np", "new 1t",
                      "new %dt" % threads, "1t vs v1", "1t vs dense"])
    for name, vals, dmask in cases:
        dom = RunSet.from_dense(dmask)
        img = R.DomainImage(vals, dom)
        img1 = v1.DomainImage(vals, v1.RunSet.from_dense(dmask)) if v1 else None
        cov = "%.0f%%" % (100 * dmask.mean())
        for r in (3, 7):
            radii = (r,) * vals.ndim
            for erode in (False, True):
                opn = ("erode" if erode else "dilate") + " r=%d" % r
                t, ref, mark = tm(lambda: dense_grey(vals, dmask, radii, erode))
                cells = {"dense": (t, mark)}
                op = R.grey_erode if erode else R.grey_dilate
                if v1:
                    op1 = v1.grey_erode if erode else v1.grey_dilate
                    t, res, mark = tm(lambda: op1(img1, radii, native="off"))
                    check(np.array_equal(res.values, ref), "v1 grey np %s" % name)
                    cells["v1np"] = (t, mark)
                    if v1nat.available():
                        t, res, mark = tm(lambda: op1(img1, radii, native="on"))
                        check(np.array_equal(res.values, ref), "v1 grey C %s" % name)
                        cells["v1c"] = (t, mark)
                t, res, mark = tm(lambda: op(img, radii, native="off"))
                check(np.array_equal(res.values, ref), "new grey np %s" % name)
                cells["newnp"] = (t, mark)
                _native.set_threads(1)
                t, res, mark = tm(lambda: op(img, radii))
                check(np.array_equal(res.values, ref), "new grey 1t %s" % name)
                cells["new1"] = (t, mark)
                _native.set_threads(threads)
                t, res, mark = tm(lambda: op(img, radii))
                check(np.array_equal(res.values, ref), "new grey Nt %s" % name)
                cells["newN"] = (t, mark)
                v1best = best_of(cells, ("v1np", "v1c"))
                tab.add(name, cov, opn, fmt(cells["dense"]), fmt(cells.get("v1np")),
                        fmt(cells.get("v1c")), fmt(cells["newnp"]), fmt(cells["new1"]),
                        fmt(cells["newN"]), ratio(v1best, cells["new1"]),
                        ratio(cells["dense"], cells["new1"]))
                if (name, cov, opn) in headline:
                    headline[(name, cov, opn)] = ("n/a", cells["dense"], v1best,
                                                  cells["new1"], cells["newN"])
    tab.flush()


# ---------------------------------------------------------------------- set ops ---
def bench_setops(out, tm, v1, threads, pairs, headline):
    import regions_setops
    import volregion
    print("== set operations on run sets (ms) ==", file=out)
    print("master: 2-D regions_setops.union2 / intersection / difference (on dense masks); "
          "3-D volregion.vol_rle_union / intersect / difference (on runs).  dense = numpy "
          "boolean ops on the dense arrays.", file=out)
    tab = Table(out, ["input", "runs a+b", "op", "master", "dense", "v1 np", "new np",
                      "new 1t", "new %dt" % threads, "1t vs v1", "1t vs master"])
    for name, a, b in pairs:
        A, B = RunSet.from_dense(a), RunSet.from_dense(b)
        A1, B1 = (v1.RunSet.from_dense(a), v1.RunSet.from_dense(b)) if v1 else (None, None)
        va = vb = None
        if a.ndim == 3:
            va, vb = volregion.vol_rle_encode(a), volregion.vol_rle_encode(b)
        for opn, ref_fn, new_fn, m2, m3 in (
                ("union", np.logical_or, R.union, regions_setops.union2,
                 volregion.vol_rle_union),
                ("intersection", np.logical_and, R.intersection, regions_setops.intersection,
                 volregion.vol_rle_intersect),
                ("difference", lambda x, y: x & ~y, R.difference, regions_setops.difference,
                 volregion.vol_rle_difference)):
            ref = ref_fn(a, b)
            if a.ndim == 2:
                t, res, mark = tm(lambda: m2(a, b))
                check(np.array_equal(res, ref), "master setop %s" % name)
            else:
                t, res, mark = tm(lambda: m3(va, vb))
                check(np.array_equal(volregion.vol_rle_decode(res), ref), "master vol setop")
            cells = {"master": (t, mark)}
            t, res, mark = tm(lambda: ref_fn(a, b))
            cells["dense"] = (t, mark)
            if v1:
                f1 = getattr(v1, opn)
                t, res, mark = tm(lambda: f1(A1, B1))
                check(np.array_equal(res.to_dense(), ref), "v1 setop %s" % name)
                cells["v1"] = (t, mark)
            t, res, mark = tm(lambda: new_fn(A, B, native="off"))
            check(np.array_equal(res.to_dense(), ref), "new np setop %s" % name)
            cells["newnp"] = (t, mark)
            _native.set_threads(1)
            t, res, mark = tm(lambda: new_fn(A, B))
            check(np.array_equal(res.to_dense(), ref), "new 1t setop %s" % name)
            cells["new1"] = (t, mark)
            _native.set_threads(threads)
            t, res, mark = tm(lambda: new_fn(A, B))
            check(np.array_equal(res.to_dense(), ref), "new Nt setop %s" % name)
            cells["newN"] = (t, mark)
            tab.add(name, len(A) + len(B), opn, fmt(cells["master"]), fmt(cells["dense"]),
                    fmt(cells.get("v1")), fmt(cells["newnp"]), fmt(cells["new1"]),
                    fmt(cells["newN"]), ratio(cells.get("v1"), cells["new1"]),
                    ratio(cells["master"], cells["new1"]))
            if (name, opn) in headline:
                headline[(name, opn)] = (cells["master"], cells["dense"], cells.get("v1"),
                                         cells["new1"], cells["newN"])
    tab.flush()


# ------------------------------------------------------------------ conversions ---
def bench_convert(out, tm, v1, threads, cases, headline):
    import regions_setops
    import volregion
    print("== dense <-> runs conversion (ms) ==", file=out)
    print("master: 2-D regions_setops.get_region_runs (to runs; no inverse); 3-D "
          "volregion.vol_rle_encode / vol_rle_decode.", file=out)
    tab = Table(out, ["input", "runs", "direction", "master", "v1 np", "new np", "new 1t",
                      "new %dt" % threads, "1t vs v1", "1t vs master"])
    for name, m in cases:
        A = RunSet.from_dense(m)
        A1 = v1.RunSet.from_dense(m) if v1 else None
        cells = {}
        if m.ndim == 2:
            t, res, mark = tm(lambda: regions_setops.get_region_runs(m))
            check(len(res) == len(A), "master get_region_runs %s" % name)
        else:
            t, res, mark = tm(lambda: volregion.vol_rle_encode(m))
            check(len(res.starts) == len(A), "master vol_rle_encode %s" % name)
        cells["master"] = (t, mark)
        if v1:
            t, res, mark = tm(lambda: v1.RunSet.from_dense(m))
            check(len(res) == len(A), "v1 from_dense")
            cells["v1"] = (t, mark)
        t, res, mark = tm(lambda: RunSet.from_dense(m, native="off"))
        check(res.equals(A), "new np from_dense")
        cells["newnp"] = (t, mark)
        _native.set_threads(1)
        t, res, mark = tm(lambda: RunSet.from_dense(m))
        check(res.equals(A), "new 1t from_dense")
        cells["new1"] = (t, mark)
        _native.set_threads(threads)
        t, res, mark = tm(lambda: RunSet.from_dense(m))
        check(res.equals(A), "new Nt from_dense")
        cells["newN"] = (t, mark)
        tab.add(name, len(A), "dense->runs", fmt(cells["master"]), fmt(cells.get("v1")),
                fmt(cells["newnp"]), fmt(cells["new1"]), fmt(cells["newN"]),
                ratio(cells.get("v1"), cells["new1"]), ratio(cells["master"], cells["new1"]))
        if (name, "dense->runs") in headline:
            headline[(name, "dense->runs")] = (cells["master"], None, cells.get("v1"),
                                               cells["new1"], cells["newN"])
        cells = {}
        if m.ndim == 3:
            vr = volregion.vol_rle_encode(m)
            t, res, mark = tm(lambda: volregion.vol_rle_decode(vr))
            check(np.array_equal(res, m), "master vol_rle_decode")
            cells["master"] = (t, mark)
        if v1:
            t, res, mark = tm(lambda: A1.to_dense())
            check(np.array_equal(res, m), "v1 to_dense")
            cells["v1"] = (t, mark)
        t, res, mark = tm(lambda: A.to_dense(native="off"))
        check(np.array_equal(res, m), "new np to_dense")
        cells["newnp"] = (t, mark)
        _native.set_threads(1)
        t, res, mark = tm(lambda: A.to_dense())
        check(np.array_equal(res, m), "new 1t to_dense")
        cells["new1"] = (t, mark)
        _native.set_threads(threads)
        t, res, mark = tm(lambda: A.to_dense())
        check(np.array_equal(res, m), "new Nt to_dense")
        cells["newN"] = (t, mark)
        tab.add(name, len(A), "runs->dense", fmt(cells.get("master")), fmt(cells.get("v1")),
                fmt(cells["newnp"]), fmt(cells["new1"]), fmt(cells["newN"]),
                ratio(cells.get("v1"), cells["new1"]),
                ratio(cells.get("master"), cells["new1"]))
        if (name, "runs->dense") in headline:
            headline[(name, "runs->dense")] = (cells.get("master"), None, cells.get("v1"),
                                               cells["new1"], cells["newN"])
    tab.flush()


# ------------------------------------------------------------------------- main ---
HEADLINE = [("2D 1024 part", "box r=7", "dilate"), ("2D 1024 text", "exact r=7", "dilate"),
            ("2D 2048 speckle 50%", "box r=1", "dilate"),
            ("2D 2048 speckle 10%", "exact r=7", "dilate"),
            ("3D 256 ball+axes", "box r=7", "erode"),
            ("3D 256 ball+axes", "exact r=15", "dilate"),
            ("3D 128 porous", "poly r=7", "erode"),
            ("2D 1024 grey", "5%", "dilate r=3"), ("3D 128 grey", "50%", "dilate r=7"),
            ("3D 256 porous", "union"), ("2D 2048 speckle 50%", "dense->runs"),
            ("3D 256 porous", "runs->dense")]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--slow-ms", type=float, default=3000.0)
    ap.add_argument("--first-version", metavar="DIR",
                    help="checkout of the first run version (its realrun/ package)")
    ap.add_argument("--first-version-lib", metavar="LIB",
                    help="compiled C layer of the first version")
    ap.add_argument("--build-flags", default="",
                    help="how the native library was built (printed in the header)")
    ap.add_argument("--quick", action="store_true", help="small subset (smoke test)")
    ap.add_argument("--only", default="binary,grey,setops,convert")
    ap.add_argument("--out", default=None, help="also write the report to this file")
    a = ap.parse_args(argv)

    out = io.StringIO()
    tm = Timer(a.repeat, a.slow_ms)
    v1 = v1nat = None
    if a.first_version:
        v1, v1nat = load_first_version(a.first_version, a.first_version_lib)

    print("realrun benchmark -- measured in this container; reference figures for this "
          "machine only", file=out)
    print("date: %s" % time.strftime("%Y-%m-%d %H:%M"), file=out)
    print("cpu: %s, %d logical cores; python %s, numpy %s; %s"
          % (cpu_model(), os.cpu_count() or 0, platform.python_version(), np.__version__,
             cc_version()), file=out)
    st = _native.status()
    print("new native layer: %s (openmp %s, threads up to %s)"
          % (st["reason"], st.get("openmp"), st.get("threads")), file=out)
    if a.build_flags:
        print("new native build: %s" % a.build_flags, file=out)
    if v1:
        print("first version: numpy run engine; C layer: %s" % v1nat.status()["reason"],
              file=out)
    else:
        print("first version: not given (--first-version)", file=out)
    print("timing: median of %d runs after a warm-up; '~' = single run (> %.0f ms); "
          "'skip' = a smaller element of the family was already that slow"
          % (a.repeat, a.slow_ms), file=out)
    print("optional packages: " + ", ".join(optional_packages()), file=out)
    print("current fullseye morphology (ops.reg_dilate / reg_erode / reg_open, backends_auto "
          "dilation_rectangle1 / dilation_circle / ..., region_morph, volops vol_dilate / "
          "vol_dilation_ball, match3d morph_*) needs scipy or torch: not runnable here, so "
          "the morphology tables have no master column.", file=out)
    print(file=out)

    headline = {k: None for k in HEADLINE}
    if a.quick:
        bcases = [("2D 512 speckle 50%", C.speckle_2d(512, 0.5)),
                  ("3D 64 ball+axes", C.ball_axes_3d(64))]
        elems = [e for e in ELEMS if e[0] in ("box r=1", "poly r=3", "exact r=3")]
    else:
        bcases = [("2D 1024 part", C.part_2d(1024)), ("2D 1024 text", C.text_2d(1024)),
                  ("2D 1024 thin lines", C.thin_lines_2d(1024)),
                  ("2D 512 speckle 10%", C.speckle_2d(512, 0.1)),
                  ("2D 512 speckle 50%", C.speckle_2d(512, 0.5)),
                  ("2D 2048 speckle 10%", C.speckle_2d(2048, 0.1)),
                  ("2D 2048 speckle 50%", C.speckle_2d(2048, 0.5)),
                  ("3D 128 ball+axes", C.ball_axes_3d(128)),
                  ("3D 256 ball+axes", C.ball_axes_3d(256)),
                  ("3D 128 porous", C.porous_3d(128))]
        elems = ELEMS
    only = set(a.only.split(","))
    if "binary" in only:
        bench_binary(out, tm, v1, v1nat, a.threads, bcases, elems, headline)
    if "grey" in only:
        if a.quick:
            gshapes = [("2D 256 grey", (256, 256))]
        else:
            gshapes = [("2D 1024 grey", (1024, 1024)), ("3D 128 grey", (128, 128, 128))]
        gcases = []
        for name, shp in gshapes:
            vals = C.grey_values(shp)
            for cov in (0.05, 0.5):
                gcases.append((name, vals, C.coverage_mask(shp, cov)))
        bench_grey(out, tm, v1, v1nat, a.threads, gcases, headline)
    if "setops" in only:
        if a.quick:
            pairs = [("2D 512 speckle 50%", C.speckle_2d(512, 0.5, 1),
                      C.speckle_2d(512, 0.5, 2))]
        else:
            pairs = [("2D 2048 speckle 50%", C.speckle_2d(2048, 0.5, 1),
                      C.speckle_2d(2048, 0.5, 2)),
                     ("2D 1024 text", C.text_2d(1024, 1), C.text_2d(1024, 2)),
                     ("3D 256 ball+axes", C.ball_axes_3d(256),
                      np.roll(C.ball_axes_3d(256), 9, axis=2)),
                     ("3D 256 porous", C.porous_3d(256, 4), C.porous_3d(256, 7))]
        bench_setops(out, tm, v1, a.threads, pairs, headline)
    if "convert" in only:
        if a.quick:
            ccases = [("2D 512 speckle 50%", C.speckle_2d(512, 0.5))]
        else:
            ccases = [("2D 1024 part", C.part_2d(1024)),
                      ("2D 2048 speckle 50%", C.speckle_2d(2048, 0.5)),
                      ("3D 256 ball+axes", C.ball_axes_3d(256)),
                      ("3D 256 porous", C.porous_3d(256))]
        bench_convert(out, tm, v1, a.threads, ccases, headline)

    print("== headline (ms; speedup of the new version on 1 thread over each column) ==",
          file=out)
    tab = Table(out, ["case", "", "", "master", "dense", "v1 best", "new 1t",
                      "new %dt" % a.threads, "vs master", "vs dense", "vs v1"])
    for k, v in headline.items():
        if v is None:
            continue
        mast, den, v1b, n1, nN = v
        mcell = mast if isinstance(mast, str) else fmt(mast)
        cells = list(k) + [""] * (3 - len(k))
        tab.add(*cells, mcell, fmt(den), fmt(v1b), fmt(n1), fmt(nN),
                ratio(mast, n1), ratio(den, n1), ratio(v1b, n1))
    tab.flush()
    print("all timed results matched their dense reference", file=out)
    text = out.getvalue()
    print(text)
    if a.out:
        with open(a.out, "w") as fh:
            fh.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
