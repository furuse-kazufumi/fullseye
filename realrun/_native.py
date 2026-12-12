# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Optional native layer (ctypes) for the run morphology hot loops.

The numpy code is the source of truth.  A compiled shared library is used only when

1. it is found (``$REALRUN_NATIVE_LIB`` or ``<repo>/build/realrun_native/librealrun_morph.so``),
2. it loads and exposes the expected symbols, and
3. a self-check on fixed random inputs matches the numpy reference exactly
   (binary dilation/erosion and grey dilation in a Domain).

Otherwise every caller silently falls back to numpy; :func:`status` says why.
The library is built from the C prototype (``realrun_morph.c``, kept outside the
repository) with ``realrun._native.build(source)`` (or ``tools/bench_realrun.py --build-native
<path>``); the output goes
to ``build/`` (git-ignored) and is never committed.

What the native layer covers (anything else stays in numpy):

* binary dilation/erosion by a single row-set element (exact disc/ball, footprints) and by
  a box (symmetric x part + axis lines), for run sets with an extent;
* the per-axis passes of grey dilation/erosion in a Domain.
"""
from __future__ import annotations

import ctypes as ct
import os
import shutil
import subprocess

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
DEFAULT_LIB = os.path.join(_REPO, "build", "realrun_native", "librealrun_morph.so")

_I64P = np.ctypeslib.ndpointer(np.int64, flags="C")
_F64P = np.ctypeslib.ndpointer(np.float64, flags="C")
_I64 = ct.c_int64
_RUN_ARGS = [_I64P, _I64P, _I64P, _I64, _I64P, ct.c_int, _I64, _I64P, _I64P, _I64P, _I64,
             _I64P, _I64P, _I64P, _I64]

_STATE = {"tried": False, "lib": None, "path": None, "ok": False, "reason": "not loaded"}


def status() -> dict:
    """``{'ok', 'path', 'reason'}`` of the native layer (loads it on first call)."""
    _load()
    return {k: _STATE[k] for k in ("ok", "path", "reason")}


def reset(path=None):
    """Forget the loaded library (tests); the next use loads ``path`` or the default."""
    _STATE.update({"tried": False, "lib": None, "path": path, "ok": False,
                   "reason": "not loaded"})


def disable(reason="disabled"):
    _STATE.update({"tried": True, "lib": None, "ok": False, "reason": reason})


def _load():
    if _STATE["tried"]:
        return _STATE["lib"] if _STATE["ok"] else None
    _STATE["tried"] = True
    path = _STATE["path"] or os.environ.get("REALRUN_NATIVE_LIB") or DEFAULT_LIB
    _STATE["path"] = path
    if not os.path.isfile(path):
        _STATE["reason"] = "library not found"
        return None
    try:
        lib = ct.CDLL(path)
        for name in ("rr_dilate", "rr_erode"):
            f = getattr(lib, name)
            f.argtypes, f.restype = _RUN_ARGS, _I64
        lib.rr_box_x.argtypes = [_I64P, _I64P, _I64P, _I64, _I64, _I64, _I64P, _I64P, _I64P]
        lib.rr_box_x.restype = _I64
        lib.grey_runs_x.argtypes = [_F64P, _I64, _I64P, _I64P, _I64P, _I64, _I64,
                                    _I64P, _I64P, _I64P, _I64, _I64, _F64P]
        lib.grey_runs_x.restype = None
        lib.grey_runs_lead.argtypes = [_F64P, _I64, _I64P, ct.c_int, ct.c_int,
                                       _I64P, _I64P, _I64P, _I64, _I64, _F64P]
        lib.grey_runs_lead.restype = None
    except (OSError, AttributeError) as exc:
        _STATE["reason"] = "load failed: %s" % exc
        return None
    _STATE["lib"] = lib
    _STATE["ok"] = True           # provisionally, so the self-check can call through
    try:
        bad = _self_check()
    except Exception as exc:      # pragma: no cover - defensive
        bad = "self-check raised %r" % (exc,)
    if bad:
        _STATE.update({"lib": None, "ok": False, "reason": "self-check mismatch: " + bad})
        return None
    _STATE["reason"] = "loaded and matched numpy on the self-check"
    return lib


# ------------------------------------------------------------------ binary runs ---
def _rows_call(fn, keys, s, e, lead, w, off, lo, hi):
    lead = np.ascontiguousarray(lead, np.int64)
    off = np.ascontiguousarray(off, np.int64).reshape(-1)
    lo = np.ascontiguousarray(lo, np.int64)
    hi = np.ascontiguousarray(hi, np.int64)
    keys, s, e = (np.ascontiguousarray(a, np.int64) for a in (keys, s, e))
    cap = max(16, len(keys) * max(len(lo), 1) + int(np.prod(lead)) + 1)
    while True:
        ok, os_, oe = (np.empty(cap, np.int64) for _ in range(3))
        n = fn(keys, s, e, len(keys), lead, len(lead), int(w), off, lo, hi, len(lo),
               ok, os_, oe, cap)
        if n >= 0:
            return ok[:n], os_[:n], oe[:n]
        cap *= 2


def _units(vals, q):
    from .runset import _to_units
    return _to_units(vals, q, "element")


def try_binary(A, se, erode, require=False):
    """Native binary morphology, or ``None`` when not applicable / not available."""
    lib = _load()
    if lib is None or A.extent is None or A.nlead < 1 or A.nlead > 8 or len(se.terms) != 1:
        if require:
            raise RuntimeError("native layer not applicable: %s" % _STATE["reason"])
        return None
    term = se.terms[0]
    q = A.quantum
    lead = np.asarray(A.space.shape, np.int64)
    x0u = int(round(A.extent[-1][0] / q))
    w = int(round(A.extent[-1][1] / q)) - x0u
    keys, s, e = A.keys, A.ustarts - x0u, A.uends - x0u
    fn = lib.rr_erode if erode else lib.rr_dilate
    if len(term) == 1 and term[0][0] == "rows":
        _, off, lo, hi = term[0]
        k, s2, e2 = _rows_call(fn, keys, s, e, lead, w, off, _units(lo, q), _units(hi, q))
    elif all(f[0] == "x" and f[1] == -f[2] or
             (f[0] == "line" and f[2] == 0.0 and f[3] == -f[4] and sorted(map(abs, f[1])) ==
              [0] * (A.nlead - 1) + [1]) for f in term):
        k, s2, e2 = keys, s, e
        for f in term:
            if f[0] == "x":
                d = int(_units([f[2]], q)[0])
                n = len(k)
                ok, os_, oe = (np.empty(max(n, 1), np.int64) for _ in range(3))
                m = lib.rr_box_x(np.ascontiguousarray(k), np.ascontiguousarray(s2),
                                 np.ascontiguousarray(e2), n, w, -d if erode else d,
                                 ok, os_, oe)
                k, s2, e2 = ok[:m], os_[:m], oe[:m]
            else:
                r = int(f[4])
                axis = [abs(v) for v in f[1]].index(1)
                off = np.zeros((2 * r + 1, A.nlead), np.int64)
                off[:, axis] = np.arange(-r, r + 1)
                z = np.zeros(2 * r + 1, np.int64)
                k, s2, e2 = _rows_call(fn, k, s2, e2, lead, w, off, z, z)
    else:
        if require:
            raise RuntimeError("native layer does not cover element %r" % (se,))
        return None
    return A._like(k.copy(), s2 + x0u, e2 + x0u, A.space, normalized=True)


# ------------------------------------------------------------------ grey passes ---
def grey_x(img_flat, w, dom, sup, rows, r, tmp):
    lib = _load()
    dk, ds, de = (np.ascontiguousarray(a, np.int64) for a in dom)
    sk, ss, se_ = (np.ascontiguousarray(a, np.int64) for a in sup)
    lib.grey_runs_x(img_flat, int(w), dk, ds, de, len(dk), int(rows), sk, ss, se_, len(sk),
                    int(r), tmp)


def grey_lead(prev, w, lead, axis, sup, r, out):
    lib = _load()
    sk, ss, se_ = (np.ascontiguousarray(a, np.int64) for a in sup)
    lead = np.ascontiguousarray(lead, np.int64)
    lib.grey_runs_lead(prev, int(w), lead, len(lead), int(axis), sk, ss, se_, len(sk),
                       int(r), out)


def available() -> bool:
    return _load() is not None


# ------------------------------------------------------------------- self-check ---
def _self_check():
    from . import grey as G
    from . import morph as M
    from . import se as S
    from .runset import RunSet
    rng = np.random.default_rng(20261211)
    cases = []
    for shape in ((23, 37), (5, 9, 17)):
        m = rng.random(shape) < 0.35
        m[tuple(slice(1, n // 2) for n in shape)] = True
        A = RunSet.from_dense(m)
        nd = len(shape)
        els = [S.box((1,) * nd), S.box((2,) * (nd - 1) + (1,)),
               S.sphere(nd, 2, exact=True)]
        for el in els:
            for er in (False, True):
                ref = M._run_runs(A, el, er)
                got = try_binary(A, el, er)
                if got is None or not ref.equals(got):
                    cases.append("%s %s %s" % (shape, el.name, "erode" if er else "dilate"))
        img = rng.random(shape) * 100
        dom = RunSet.from_dense(rng.random(shape) < 0.6)
        for radii in ((1,) * nd, (2,) * nd):
            a = G._grey(img, dom, radii, None, False, use_native=False)[0]
            b = G._grey(img, dom, radii, None, False, use_native=True)[0]
            if not np.array_equal(a, b):
                cases.append("grey %s %s" % (shape, radii))
    return ", ".join(cases)


# ----------------------------------------------------------------------- build ---
def build(source, outdir=None, cc=None) -> str:
    """Compile the C prototype into ``outdir`` (default ``<repo>/build/realrun_native``)."""
    outdir = outdir or os.path.dirname(DEFAULT_LIB)
    os.makedirs(outdir, exist_ok=True)
    cc = cc or shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not cc:
        raise RuntimeError("no C compiler found")
    out = os.path.join(outdir, "librealrun_morph.so")
    subprocess.run([cc, "-O3", "-std=c99", "-shared", "-fPIC", "-o", out,
                    os.path.abspath(source), "-lm"], check=True)
    return out
