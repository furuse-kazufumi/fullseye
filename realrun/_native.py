# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Optional native layer (ctypes) -- the C engines in ``realrun/csrc/realrun_fast.c``.

The numpy code is the source of truth.  The compiled library is used only when

1. it is found (``$REALRUN_NATIVE_LIB`` or ``<repo>/build/realrun_native/librealrun_fast.so``),
2. it loads, exposes the expected symbols and reports the expected version, and
3. a self-check on fixed random inputs matches the numpy reference exactly (binary
   dilation/erosion with every engine, set operations, dense conversions, grey morphology
   in a Domain).

Otherwise every caller silently falls back to numpy; :func:`status` says why.  Build the
library with ``python3 tools/build_realrun_native.py`` (output in ``build/``, git-ignored,
never committed).

What the native layer covers:

* binary dilation/erosion by any element (every decomposition factor), with three
  engines: ``runs`` (row-parallel run lists), ``bits`` (padded bitset; pixel-aligned data
  and element) and ``dist`` (exact digital disc/ball through capped squared distances);
* union / intersection / difference of run sets in one key space;
* dense <-> runs conversion for pixel-boundary data;
* grey dilation/erosion by a box inside a Domain.

Threads: :func:`set_threads` (``0`` = the OpenMP default, normally every core).  Small jobs
run on one thread whatever the setting.
"""
from __future__ import annotations

import ctypes as ct
import os
import weakref

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
DEFAULT_LIB = os.path.join(_REPO, "build", "realrun_native", "librealrun_fast.so")
SOURCE = os.path.join(_HERE, "csrc", "realrun_fast.c")
EXPECTED_VERSION = 5

ENGINE_RUNS, ENGINE_BITS, ENGINE_DIST = 0, 1, 2
ENGINE_NAMES = {ENGINE_RUNS: "runs", ENGINE_BITS: "bits", ENGINE_DIST: "dist"}
OP_UNION, OP_INTER, OP_DIFF = 0, 1, 2

_VP = ct.c_void_p
_I64 = ct.c_int64
_INT = ct.c_int


class _Out(ct.Structure):
    _fields_ = [("n", _I64), ("keys", _VP), ("s", _VP), ("e", _VP)]


_STATE = {"tried": False, "lib": None, "path": None, "ok": False, "reason": "not loaded"}


def status() -> dict:
    """``{'ok', 'path', 'reason', 'threads', 'openmp'}`` of the native layer."""
    lib = _load()
    st = {k: _STATE[k] for k in ("ok", "path", "reason")}
    if lib is not None:
        st["threads"] = int(lib.rr_get_threads())
        st["openmp"] = bool(lib.rr_has_openmp())
    return st


def reset(path=None):
    """Forget the loaded library (tests); the next use loads ``path`` or the default."""
    _STATE.update({"tried": False, "lib": None, "path": path, "ok": False,
                   "reason": "not loaded"})


def disable(reason="disabled"):
    _STATE.update({"tried": True, "lib": None, "ok": False, "reason": reason})


def available() -> bool:
    return _load() is not None


def set_threads(n: int):
    """Threads for the native engines (``0``: OpenMP default)."""
    lib = _load()
    if lib is not None:
        lib.rr_set_threads(int(n))


def get_threads() -> int:
    lib = _load()
    if lib is None:
        return 1
    return int(lib.rr_get_threads())


def _declare(lib):
    P = _VP
    lib.rr_version.restype = _INT
    lib.rr_set_threads.argtypes = [_INT]
    lib.rr_get_threads.restype = _INT
    lib.rr_has_openmp.restype = _INT
    lib.rr_free.argtypes = [P]
    lib.rr_morph.argtypes = [_I64, P, P, P, _INT, P, P, _INT, _I64, _I64, P, _I64, _INT, _INT,
                             _I64, _I64, P]
    lib.rr_morph.restype = _INT
    lib.rr_setop.argtypes = [_I64, P, P, P, _I64, P, P, P, _INT, P]
    lib.rr_setop.restype = _INT
    lib.rr_from_dense.argtypes = [P, _I64, _I64, _I64, P]
    lib.rr_from_dense.restype = _INT
    lib.rr_to_dense.argtypes = [_I64, P, P, P, _I64, _I64, _I64, _I64, P]
    lib.rr_to_dense.restype = _INT
    lib.rr_grey.argtypes = [P, _INT, P, _I64, _I64, _I64, P, P, P, P, P, P, P, _I64, P, P, P,
                            P, _INT, P]
    lib.rr_grey.restype = _INT
    lib.rr_copy.argtypes = [P, P, _I64]
    lib.rr_copy_f32.argtypes = [P, P, _I64]
    lib.rr_alloc_f64.argtypes = [_I64]
    lib.rr_alloc_f64.restype = P
    lib.rr_set_cache_limit.argtypes = [_I64]
    lib.rr_release_workspace.argtypes = []


def _load():
    if _STATE["tried"]:
        if _STATE["ok"]:
            return _STATE["lib"]
        return None
    _STATE["tried"] = True
    path = _STATE["path"] or os.environ.get("REALRUN_NATIVE_LIB") or DEFAULT_LIB
    _STATE["path"] = path
    if not os.path.isfile(path):
        _STATE["reason"] = "library not found"
        return None
    try:
        lib = ct.CDLL(path)
        _declare(lib)
        ver = int(lib.rr_version())
    except (OSError, AttributeError) as exc:
        _STATE["reason"] = "load failed: %s" % exc
        return None
    if ver != EXPECTED_VERSION:
        _STATE["reason"] = "library version %d != %d (rebuild it)" % (ver, EXPECTED_VERSION)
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


# --------------------------------------------------------------------- helpers ---
def _p(a):
    return a.ctypes.data


def _c64(a):
    a = np.asarray(a)
    if a.dtype != np.int64 or not a.flags.c_contiguous:
        a = np.ascontiguousarray(a, np.int64)
    return a


def _take(lib, out):
    """Hand the malloc'd result arrays to numpy without copying (freed with the arrays)."""
    n = int(out.n)
    arrs = []
    for ptr in (out.keys, out.s, out.e):
        if n == 0 or not ptr:
            if ptr:
                lib.rr_free(ptr)
            arrs.append(np.zeros(0, np.int64))
            continue
        buf = (ct.c_int64 * n).from_address(ptr)
        weakref.finalize(buf, lib.rr_free, ptr)
        arrs.append(np.frombuffer(buf, np.int64))
    return arrs


# ----------------------------------------------------------- element program ---
def program(se, q, nlead):
    """``(prog int64 array, stats)`` for element ``se`` in lattice units of ``q`` (cached).

    stats: per term ``{'x': bool, 'lines': [count, ...], 'rows': [(m, distinct_widths)]}``.
    """
    cache = se.__dict__.setdefault("_native_prog", {})
    key = (q, nlead)
    if key in cache:
        return cache[key]
    from .runset import _to_units
    out = [len(se.terms)]
    stats = []
    for term in se.terms:
        out.append(len(term))
        st = {"x": False, "lines": [], "rows": []}
        for f in term:
            if f[0] == "x":
                lo, hi = _to_units([f[1], f[2]], q, "element")
                out += [0, int(lo), int(hi)]
                st["x"] = True
            elif f[0] == "line":
                _, vl, vx, n_lo, n_hi = f
                dx = int(_to_units([vx], q, "element")[0])
                out += [1] + [int(v) for v in vl] + [dx, int(n_lo), int(n_hi)]
                st["lines"].append(int(n_hi) - int(n_lo) + 1)
            else:
                _, off, lo, hi = f
                off = np.asarray(off, np.int64).reshape(-1, nlead)
                lo_u = _to_units(lo, q, "element")
                hi_u = _to_units(hi, q, "element")
                out += [2, len(lo_u)]
                rows = np.concatenate([off, lo_u[:, None], hi_u[:, None]], axis=1)
                out += rows.reshape(-1).tolist()
                st["rows"].append((len(lo_u), len(set(zip(lo_u.tolist(), hi_u.tolist())))))
        stats.append(st)
    res = (np.asarray(out, np.int64), stats)
    cache[key] = res
    return res


def sphere_r2(se):
    """``floor(r**2)`` when ``se`` is an exact digital disc/ball usable by the dist engine."""
    if se.name not in ("digital_disc", "digital_ball") or not se.params.get("exact"):
        return None
    if se.ndim not in (2, 3):
        return None
    r = float(se.params["r"])
    r2 = int(np.floor(r * r))
    if r2 >= 16000:
        return None
    return r2


# ---------------------------------------------------------------- binary morph ---
def morph(A, se, erode, engine):
    """Dilation/erosion of run set ``A`` by ``se`` with a native engine, or ``None``."""
    lib = _load()
    if lib is None or A.nlead < 1 or A.nlead > 8:
        return None
    from . import _keys as K
    from .runset import RunSet, _extent_x_units, _units_per_pixel
    q = A.quantum
    upp = _units_per_pixel(q)
    clip = A.extent is not None
    if engine != ENGINE_RUNS and not clip:
        return None
    r2 = -1
    if engine == ENGINE_DIST:
        r2 = sphere_r2(se)
        if r2 is None:
            return None
        prog = np.zeros(1, np.int64)
        pad = np.zeros(A.nlead, np.int64)
    else:
        prog, _ = program(se, q, A.nlead)
        lead_r, _ = se.reach()
        pad = np.ascontiguousarray(lead_r, np.int64).reshape(A.nlead)
    ishape = np.asarray(A.space.shape, np.int64)
    x0 = x1 = 0
    if clip:
        x0, x1 = _extent_x_units(A.extent, q)
    keys, s, e = _c64(A.keys), _c64(A.ustarts), _c64(A.uends)
    out = _Out()
    rc = lib.rr_morph(len(keys), _p(keys), _p(s), _p(e), A.nlead, _p(ishape), _p(pad),
                      int(clip), int(x0), int(x1), _p(prog), len(prog), int(bool(erode)),
                      int(engine), int(upp), int(r2), ct.byref(out))
    if rc != 0:
        _take(lib, out)
        return None
    k, us, ue = _take(lib, out)
    if clip:
        return RunSet(A.ndim, k, us, ue, A.space, A.frame, q, A.extent)
    space = K.KeySpace(tuple(o - int(p) for o, p in zip(A.space.origin, pad)),
                       tuple(int(n) + 2 * int(p) for n, p in zip(A.space.shape, pad)))
    return RunSet._finish(A.ndim, k, us, ue, space, A.frame, q, None, normalized=True)


# --------------------------------------------------------------- set operations ---
def setop(ka, sa, ea, kb, sb, eb, op):
    lib = _load()
    ka, sa, ea, kb, sb, eb = (_c64(a) for a in (ka, sa, ea, kb, sb, eb))
    out = _Out()
    lib.rr_setop(len(ka), _p(ka), _p(sa), _p(ea), len(kb), _p(kb), _p(sb), _p(eb), int(op),
                 ct.byref(out))
    return _take(lib, out)


# ------------------------------------------------------------ dense conversions ---
def from_dense(mask2d, upp):
    """``(rows, W)`` bool/uint8 C-contiguous array -> keys (= row index), starts, ends."""
    lib = _load()
    m = mask2d
    if m.dtype != np.uint8:
        m = m.view(np.uint8)
    out = _Out()
    lib.rr_from_dense(_p(m), m.shape[0], m.shape[1], int(upp), ct.byref(out))
    return _take(lib, out)


def to_dense(keys, s, e, rows, W, upp, x0px, out):
    """Paint runs (keys = rows of the box) into ``out`` (bool, rows x W).  Returns ``out``,
    or ``None`` (nothing written) when an endpoint is not on a pixel boundary."""
    lib = _load()
    keys, s, e = _c64(keys), _c64(s), _c64(e)
    rc = lib.rr_to_dense(len(keys), _p(keys), _p(s), _p(e), int(rows), int(W), int(upp),
                         int(x0px), _p(out.view(np.uint8)))
    if rc:
        return None
    return out


# ----------------------------------------------------------------------- grey ---
def grey(vals, lead, W, upp, dom, sups, outd, radii, erode, out):
    """Box grey dilation/erosion in a Domain (see ``rr_grey``).  ``dom``/``outd``/``sups[k]``
    are ``(keys, ustarts, uends)``; ``out`` already holds the input values."""
    lib = _load()
    lead = np.asarray(lead, np.int64)
    nl = len(lead)
    dk, ds, de = (_c64(a) for a in dom)
    ok_, os_, oe_ = (_c64(a) for a in outd)
    keep = [dk, ds, de, ok_, os_, oe_]
    nsup = np.zeros(nl + 1, np.int64)
    PK, PS, PE = (_VP * (nl + 1))(), (_VP * (nl + 1))(), (_VP * (nl + 1))()
    for i, sp in enumerate(sups):
        if sp is None:
            continue
        k, s, e = (_c64(a) for a in sp)
        keep += [k, s, e]
        nsup[i] = len(k)
        PK[i], PS[i], PE[i] = _p(k), _p(s), _p(e)
    rad = np.asarray(radii, np.int64)
    lib.rr_grey(_p(vals), nl, _p(lead), int(W), int(upp), len(dk), _p(dk), _p(ds), _p(de),
                _p(nsup), ct.addressof(PK), ct.addressof(PS), ct.addressof(PE), len(ok_),
                _p(ok_), _p(os_), _p(oe_), _p(rad), int(bool(erode)), _p(out))
    del keep
    return out


def copy_into(dst, src):
    lib = _load()
    lib.rr_copy(_p(dst), _p(src), dst.size)
    return dst


def float64_copy(values):
    """C-contiguous float64 copy of ``values`` in memory from the library's block cache
    (no page faults on repeated calls; freed with the array)."""
    lib = _load()
    v = np.asarray(values)
    n = v.size
    ptr = lib.rr_alloc_f64(max(n, 1))
    buf = (ct.c_double * max(n, 1)).from_address(ptr)
    weakref.finalize(buf, lib.rr_free, ptr)
    out = np.frombuffer(buf, np.float64)[:n].reshape(v.shape)
    if v.dtype == np.float64:
        lib.rr_copy(_p(out), _p(np.ascontiguousarray(v)), n)
    elif v.dtype == np.float32:
        lib.rr_copy_f32(_p(out), _p(np.ascontiguousarray(v)), n)
    else:
        out[...] = v
    return out


def release_cache():
    """Return the arrays kept for reuse to the system."""
    _load().rr_release_workspace()


def set_cache_limit(nbytes):
    """Bytes of freed large arrays kept for reuse (default 512 MiB; 0 keeps none)."""
    _load().rr_set_cache_limit(int(nbytes))


# ------------------------------------------------------------------- self-check ---
def _self_check():
    from . import grey as G
    from . import morph as M
    from . import se as S
    from .runset import RunSet, _sweep
    rng = np.random.default_rng(20261212)
    bad = []
    for shape in ((23, 37), (5, 9, 70)):
        m = rng.random(shape) < 0.35
        m[tuple(slice(1, n // 2) for n in shape)] = True
        A = RunSet.from_dense(m, native="off")
        if not RunSet.from_dense(m, native="on").equals(A):
            bad.append("from_dense %s" % (shape,))
        if not np.array_equal(A.to_dense(native="on"), m):
            bad.append("to_dense %s" % (shape,))
        nd = len(shape)
        els = [S.box((1,) * nd), S.box((2,) * (nd - 1) + (1,)), S.sphere(nd, 2, exact=True),
               S.sphere(nd, 3), S.cross((1,) * nd)]
        for el in els:
            for er in (False, True):
                ref = M._run_runs(A, el, er)
                for eng in (ENGINE_RUNS, ENGINE_BITS, ENGINE_DIST):
                    if eng == ENGINE_DIST and sphere_r2(el) is None:
                        continue
                    got = morph(A, el, er, eng)
                    if got is None or not ref.equals(got):
                        bad.append("%s %s %s %s" % (shape, el.name, ENGINE_NAMES[eng],
                                                    "erode" if er else "dilate"))
        B = RunSet.from_dense(rng.random(shape) < 0.5, native="off")
        for op, keep in ((OP_UNION, lambda c: c > 0), (OP_INTER, lambda c: c == 2)):
            k, s, e = setop(A.keys, A.ustarts, A.uends, B.keys, B.ustarts, B.uends, op)
            rk, rs, re_ = _sweep([(A.keys, A.ustarts, A.uends, 1),
                                  (B.keys, B.ustarts, B.uends, 1)], keep)
            if not (np.array_equal(k, rk) and np.array_equal(s, rs) and np.array_equal(e, re_)):
                bad.append("setop %d %s" % (op, shape))
        k, s, e = setop(A.keys, A.ustarts, A.uends, B.keys, B.ustarts, B.uends, OP_DIFF)
        rk, rs, re_ = _sweep([(A.keys, A.ustarts, A.uends, 1),
                              (B.keys, B.ustarts, B.uends, -2)], lambda c: c == 1)
        if not (np.array_equal(k, rk) and np.array_equal(s, rs) and np.array_equal(e, re_)):
            bad.append("setop diff %s" % (shape,))
        img = rng.random(shape) * 100
        dom = RunSet.from_dense(rng.random(shape) < 0.6, native="off")
        for radii in ((1,) * nd, (2,) * nd):
            for er in (False, True):
                a = G._grey(img, dom, radii, None, er, use_native=False)[0]
                b = G._grey(img, dom, radii, None, er, use_native=True)[0]
                if not np.array_equal(a, b):
                    bad.append("grey %s %s %s" % (shape, radii, er))
    # real endpoints through the run engine
    A = RunSet.from_rows([0, 1, 1], [0.25, 0.5, 3.0], [1.75, 2.0, 3.5], extent=((0, 3), (0, 6)))
    el = S.from_rows([[-1], [0], [1]], [-0.5, -0.25, 0.0], [0.5, 0.75, 0.0])
    for er in (False, True):
        got = morph(A, el, er, ENGINE_RUNS)
        if got is None or not got.equals(M._run_runs(A, el, er)):
            bad.append("real endpoints %s" % er)
    return ", ".join(bad)
