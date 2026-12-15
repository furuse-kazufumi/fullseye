# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Optional native layer (ctypes) -- the C engines in ``realrun/csrc/realrun_fast.c``.

The numpy code is the source of truth.  The compiled library is used only when

1. it is found (``$REALRUN_NATIVE_LIB`` or ``<repo>/build/realrun_native/librealrun_fast.so``;
   ``librealrun_fast.dll`` on Windows),
2. it loads, exposes the expected symbols and reports the expected version, and
3. a self-check on fixed random inputs matches the numpy reference exactly (binary
   dilation/erosion with every engine, set operations, dense conversions, grey morphology
   in a Domain, the family entry points).

Otherwise every caller silently falls back to numpy; :func:`status` says why.  Build the
library with ``python3 tools/build_realrun_native.py`` (output in ``build/``, git-ignored,
never committed).

What the native layer covers:

* binary dilation/erosion by any element (every decomposition factor), with three
  engines: ``runs`` (row-parallel run lists), ``bits`` (padded bitset; pixel-aligned data
  and element) and ``dist`` (exact digital disc/ball through capped squared distances);
* union / intersection / difference / symmetric difference of run sets in one key space;
* dense <-> runs conversion for pixel-boundary data;
* grey dilation/erosion by a box inside a Domain;
* region families: building the per-element row index, exact per-element moments,
  element-wise (and broadcast) set operations, union of every element, connected
  components, and label image conversions.

Threads: :func:`set_threads` (``0`` = the OpenMP default, normally every core).  Small jobs
run on one thread whatever the setting.

Instruction set: a portable x86 build made with gcc / clang carries baseline and AVX2 copies
of its hot row kernels and picks one from the CPU; :func:`status` reports it (``simd``),
:func:`set_simd` or ``$REALRUN_NATIVE_SIMD=baseline`` force the baseline copies (tests).
"""
from __future__ import annotations

import ctypes as ct
import os
import weakref

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
#: file suffix of a shared library on this platform (``.dll`` on Windows, else ``.so``)
LIB_SUFFIX = ".dll" if os.name == "nt" else ".so"
DEFAULT_LIB = os.path.join(_REPO, "build", "realrun_native", "librealrun_fast" + LIB_SUFFIX)
SOURCE = os.path.join(_HERE, "csrc", "realrun_fast.c")
EXPECTED_VERSION = 10

ENGINE_RUNS, ENGINE_BITS, ENGINE_DIST = 0, 1, 2
ENGINE_NAMES = {ENGINE_RUNS: "runs", ENGINE_BITS: "bits", ENGINE_DIST: "dist"}
OP_UNION, OP_INTER, OP_DIFF, OP_XOR = 0, 1, 2, 3

_VP = ct.c_void_p
_I64 = ct.c_int64
_INT = ct.c_int


class _Out(ct.Structure):
    _fields_ = [("n", _I64), ("ptr", _VP), ("s", _VP), ("e", _VP)]


class _FamIn(ct.Structure):
    _fields_ = [("m", _I64), ("nlead", _I64)] + [(k, _VP) for k in
                                                ("eptr", "s", "e", "blo", "bsh", "roff",
                                                 "rptr")]


class _FamOut(ct.Structure):
    _fields_ = [("m", _I64), ("n", _I64), ("nrp", _I64)] + [(k, _VP) for k in
                                                            ("eptr", "s", "e", "blo", "bsh",
                                                             "roff", "rptr")]


class _Atlas(ct.Structure):
    _fields_ = [("ptr", _VP), ("s", _VP), ("e", _VP), ("shape", _I64 * 8)]


class _AtlasFill(ct.Structure):
    _fields_ = [(k, _VP) for k in ("need", "xa", "xe", "bsh", "elo", "ehi")] + \
        [("x0", _I64), ("x1", _I64)]


_FAMILY_SYMBOLS = ("rr_atlas_build", "rr_atlas_clip", "rr_atlas_extract", "rr_fam_build", "rr_fam_moments", "rr_fam_setop", "rr_fam_union_all",
                   "rr_fam_to_labels", "rr_fam_from_labels", "rr_connection")


_STATE = {"tried": False, "lib": None, "path": None, "ok": False, "reason": "not loaded"}


SIMD_NAMES = {0: "baseline", 1: "avx2 (runtime dispatch)", 2: "avx2 (build)",
              3: "avx512bw (build)"}


def status() -> dict:
    """``{'ok', 'path', 'reason', 'threads', 'openmp', 'simd'}`` of the native layer
    (``simd``: instruction set of the row kernels, see :data:`SIMD_NAMES`)."""
    lib = _load()
    st = {k: _STATE[k] for k in ("ok", "path", "reason")}
    if lib is not None:
        st["threads"] = int(lib.rr_get_threads())
        st["openmp"] = bool(lib.rr_has_openmp())
        st["simd"] = SIMD_NAMES.get(int(lib.rr_simd_level()), "?")
    return st


def reset(path=None):
    """Forget the loaded library (tests); the next use loads ``path`` or the default."""
    _STATE.update({"tried": False, "lib": None, "path": path, "ok": False,
                   "reason": "not loaded"})


def disable(reason="disabled"):
    _STATE.update({"tried": True, "lib": None, "ok": False, "reason": reason})


def available() -> bool:
    return _load() is not None


MAX_LEAD = 8   # leading axes the native family entry points take (MAXLEAD in the C file)


def has_family(nlead=None) -> bool:
    """True when the loaded library has the batched family entry points (they are part
    of the expected version, so this is :func:`available`) and, when ``nlead`` is given,
    they take that many leading axes (1 to :data:`MAX_LEAD`)."""
    if nlead is not None and not 1 <= nlead <= MAX_LEAD:
        return False
    return _load() is not None


def set_threads(n: int):
    """Threads for the native engines (``0``: OpenMP default)."""
    lib = _load()
    if lib is not None:
        lib.rr_set_threads(int(n))


def set_simd(level: int) -> int:
    """Row kernels of a portable x86 build: ``-1`` by the CPU (default), ``0`` the baseline
    copies, ``1`` the AVX2 copies (if the CPU has AVX2).  ``$REALRUN_NATIVE_SIMD``
    (``auto`` / ``baseline`` / ``avx2``) sets it at load.  Returns the level in use (see
    :data:`SIMD_NAMES`); no effect on builds without runtime dispatch."""
    lib = _load()
    if lib is None:
        return 0
    return int(lib.rr_set_simd(int(level)))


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
    lib.rr_simd_level.restype = _INT
    lib.rr_set_simd.argtypes = [_INT]
    lib.rr_set_simd.restype = _INT
    lib.rr_morph.argtypes = [P, P, P, _INT, P, P, _INT, _I64, _I64, P, _I64, _INT, _INT,
                             _I64, _I64, _INT, P, P]
    lib.rr_morph.restype = _INT
    lib.rr_morph_chain.argtypes = [P, P, P, _INT, P, P, _I64, _I64, P, _I64, _I64, P, _I64,
                                   _INT, P, P]
    lib.rr_morph_chain.restype = _INT
    lib.rr_scan_fill.argtypes = [_I64, P, P, P, P, P, ct.c_double, _INT, _INT, P, P]
    lib.rr_scan_fill.restype = _INT
    lib.rr_setop.argtypes = [_I64, P, P, P, P, P, P, _INT, P]
    lib.rr_setop.restype = _INT
    lib.rr_from_dense.argtypes = [P, _I64, _I64, _I64, P]
    lib.rr_from_dense.restype = _INT
    lib.rr_to_dense.argtypes = [P, P, P, _I64, _I64, _I64, _I64, _INT, P]
    lib.rr_to_dense.restype = _INT
    lib.rr_grey.argtypes = [P, _INT, P, _I64, _I64, P, P, P, P, P, P, P, P, P, P, _INT, P]
    lib.rr_grey.restype = _INT
    lib.rr_copy.argtypes = [P, P, _I64]
    lib.rr_copy_f32.argtypes = [P, P, _I64]
    lib.rr_alloc_f64.argtypes = [_I64]
    lib.rr_alloc_f64.restype = P
    lib.rr_set_cache_limit.argtypes = [_I64]
    P2 = ct.POINTER(_FamIn)
    PO = ct.POINTER(_FamOut)
    lib.rr_fam_build.argtypes = [_I64, _INT, _I64, P, P, PO]
    lib.rr_fam_moments.argtypes = [P2, P, P, P]
    lib.rr_fam_setop.argtypes = [P2, _INT, P2, _INT, _I64, _INT, PO]
    lib.rr_fam_union_all.argtypes = [P2, P, P, ct.POINTER(_Out)]
    lib.rr_fam_to_labels.argtypes = [P2, P, P, _I64, _I64, _I64, _INT, _INT, P]
    lib.rr_fam_from_labels.argtypes = [P, _INT, _I64, _I64, _INT, P, _I64, _I64, PO]
    lib.rr_connection.argtypes = [P, P, P, _INT, P, P, _INT, PO]
    lib.rr_atlas_build.argtypes = [P2, _I64, P, P, P, P, P, _I64, P, P, ct.POINTER(_Out)]
    lib.rr_atlas_clip.argtypes = [P, P, P, _INT, P, P, P, P, P, P, P, P, _I64, _I64, _I64, P,
                                  P, P, P, ct.POINTER(_Out)]
    lib.rr_atlas_extract.argtypes = [P, _INT, _I64, P, P, P, P, P, P, P, P, _INT, P, P, _I64,
                                     _I64, PO]
    for name in _FAMILY_SYMBOLS:
        getattr(lib, name).restype = _INT
    lib.rr_release_workspace.argtypes = []
    # out of memory (or a size that would overflow) comes back as RR_ENOMEM / NULL
    for name in _GUARDED_SYMBOLS:
        fn = getattr(lib, name, None)
        if fn is not None:
            fn.errcheck = _check_rc
    lib.rr_alloc_f64.errcheck = _check_ptr


RR_ENOMEM = -12
_GUARDED_SYMBOLS = ("rr_morph", "rr_setop", "rr_from_dense", "rr_to_dense", "rr_grey",
                    "rr_fam_build", "rr_fam_moments", "rr_fam_setop", "rr_fam_union_all",
                    "rr_fam_to_labels", "rr_fam_from_labels", "rr_connection",
                    "rr_atlas_build", "rr_atlas_clip", "rr_atlas_extract")


def _check_rc(rc, func, args):
    if rc == RR_ENOMEM:
        raise MemoryError("%s: out of memory (or a size too large to allocate)"
                          % func.__name__)
    return rc


def _check_ptr(ptr, func, args):
    if not ptr:
        raise MemoryError("%s: out of memory (or a size too large to allocate)"
                          % func.__name__)
    return ptr


_DLL_DIRS = []


def dll_search_dirs(env=None, which=None):
    """Directories to add to the Windows DLL search path before loading a MinGW build:
    ``$REALRUN_DLL_PATH`` (``os.pathsep``-separated), then the directory of the ``gcc`` on
    ``PATH`` (the MinGW runtime DLLs -- libgomp, libwinpthread, libgcc_s -- sit next to it
    when the library was not linked with ``-static``).  Python 3.8+ no longer searches
    ``PATH`` for the dependencies of a DLL loaded by ctypes."""
    env = os.environ if env is None else env
    if which is None:
        import shutil
        which = shutil.which
    dirs = [d for d in env.get("REALRUN_DLL_PATH", "").split(os.pathsep) if d]
    gcc = which("gcc")
    if gcc:
        dirs.append(os.path.dirname(os.path.abspath(gcc)))
    out = []
    for d in dirs:
        if d not in out:
            out.append(d)
    return out


def _add_dll_dirs():
    """Windows only: make the MinGW runtime DLLs findable (once per process)."""
    if os.name != "nt" or _DLL_DIRS or not hasattr(os, "add_dll_directory"):
        return
    for d in dll_search_dirs():
        if os.path.isdir(d):
            try:
                _DLL_DIRS.append(os.add_dll_directory(d))   # keep the handle open
            except OSError:
                pass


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
    _add_dll_dirs()
    try:
        lib = ct.CDLL(path)
        _declare(lib)
        ver = int(lib.rr_version())
    except (OSError, AttributeError) as exc:
        hint = ""
        if os.name == "nt" and isinstance(exc, OSError):
            hint = (" (a MinGW build needs the runtime DLLs it imports -- libgomp-1, "
                    "libwinpthread-1, libgcc_s_seh-1, libdl, ...: tools/build_realrun_native.py "
                    "copies them next to the library and warns about any it cannot find; "
                    "or rebuild with --static-runtime, or set REALRUN_DLL_PATH to the "
                    "directory that holds them)")
        _STATE["reason"] = "load failed: %s%s" % (exc, hint)
        return None
    if ver != EXPECTED_VERSION:
        _STATE["reason"] = "library version %d != %d (rebuild it)" % (ver, EXPECTED_VERSION)
        return None
    simd = os.environ.get("REALRUN_NATIVE_SIMD", "auto").strip().lower()
    lib.rr_set_simd({"baseline": 0, "avx2": 1}.get(simd, -1))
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


def _wrap(lib, ptr, n):
    if n == 0 or not ptr:
        if ptr:
            lib.rr_free(ptr)
        return np.zeros(0, np.int64)
    buf = (ct.c_int64 * n).from_address(ptr)
    weakref.finalize(buf, lib.rr_free, ptr)
    return np.frombuffer(buf, np.int64)


def _take(lib, out, nrows):
    """Hand the result arrays (row index over ``nrows`` rows, starts, ends) to numpy without
    copying (freed with the arrays)."""
    n = int(out.n)
    ptr = _wrap(lib, out.ptr, int(nrows) + 1)
    if not len(ptr):
        ptr = np.zeros(int(nrows) + 1, np.int64)
    return ptr, _wrap(lib, out.s, n), _wrap(lib, out.e, n)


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
#: Flags of ``rr_morph``: border rule "ignore" (erosion with an extent reads the outside of
#: the extent as foreground) and two facts about the element that let the run and bitset
#: engines pad less (it contains the origin; every row spans x = 0).
BORDER_IGNORE, SE_ORIGIN, SE_CENTRED = 1, 2, 4


def own_reach(se, upp):
    """Lower bounds (units) on what a surviving point needs, for the padding of the border
    rule "ignore" (the engines pad only around rows where a point can survive; cached):
    ``[l, r, a_0, t_0, ..., a_n, t_n]`` -- the element's own row (lead offset 0, the
    interval holding x = 0) reaches l to the left and r to the right; along lead axis d it
    has rows holding x = 0 at every offset k e_d, |k| <= a_d, each needing a run longer
    than t_d."""
    key = "_own_reach_%d" % upp
    got = se.__dict__.get(key)
    if got is None:
        nl = se.nlead
        got = [-1, -1] + [0, -1] * nl
        o, lo, hi = se.rows()
        z = np.all(o == 0, axis=1) & (lo <= 0) & (hi >= 0) if len(o) else np.zeros(0, bool)
        if np.any(z):
            # one or two units less than the scaled reach: safe against any rounding of
            # the element's endpoints to units
            got[0] = int(np.floor(-float(np.min(lo[z])) * upp)) - 1
            got[1] = int(np.floor(float(np.max(hi[z])) * upp)) - 1
            w0 = float(np.max((hi - lo)[z]))
            for d in range(nl):
                # widest interval per offset k e_d; stop where a row is missing or where the
                # rows get narrower than half the own row (a longer line would only weaken
                # the bound t_d)
                width, k, a = [], 1, 0
                while True:
                    ok = []
                    for sg in (1, -1):
                        e = np.zeros(nl, np.int64)
                        e[d] = sg * k
                        # the interval holding x = 0 (one that does not may lie wholly
                        # outside the extent for points near its x edge: no bound)
                        m = np.all(o == e, axis=1) & (lo <= 0) & (hi >= 0)
                        if not np.any(m):
                            break
                        ok.append(float(np.max((hi - lo)[m])))
                    if len(ok) < 2 or min(ok) < 0.5 * w0:
                        break
                    width += ok
                    a = k
                    k += 1
                if a:
                    got[2 + 2 * d] = a
                    got[3 + 2 * d] = int(np.floor(min(width + [w0]) * upp)) - 2
        se.__dict__[key] = got
    return got


def morph(A, se, erode, engine, ignore=False):
    """Dilation/erosion of run set ``A`` by ``se`` with a native engine, or ``None``.

    ``ignore``: erosion with the border rule ``"ignore"`` (positions outside the extent
    are ignored), handled inside the engines; ``A``'s key space must be its extent's.
    Without it (or without an extent) the outside is background."""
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
    flags = 0
    own = np.zeros(2 + 2 * A.nlead, np.int64)
    own[:2] = -1
    if ignore and erode and clip:
        flags = BORDER_IGNORE
        if se.contains_origin():
            flags |= SE_ORIGIN
            if se.x_centred():
                flags |= SE_CENTRED
            own[:] = own_reach(se, upp)
    rp, s, e = _c64(A.row_ptr), _c64(A.ustarts), _c64(A.uends)
    out = _Out()
    rc = lib.rr_morph(_p(rp), _p(s), _p(e), A.nlead, _p(ishape), _p(pad),
                      int(clip), int(x0), int(x1), _p(prog), len(prog), int(bool(erode)),
                      int(engine), int(upp), int(r2), int(flags), _p(own),
                      ct.byref(out))
    if rc != 0:
        _take(lib, out, 0)
        return None
    if clip:
        p, us, ue = _take(lib, out, A.space.size)
        return RunSet(A.ndim, None, us, ue, A.space, A.frame, q, A.extent, ptr=p)
    space = K.KeySpace(tuple(o - int(p) for o, p in zip(A.space.origin, pad)),
                       tuple(int(n) + 2 * int(p) for n, p in zip(A.space.shape, pad)))
    p, us, ue = _take(lib, out, space.size)
    from .runset import _keys_from_ptr
    return RunSet._finish(A.ndim, _keys_from_ptr(p), us, ue, space, A.frame, q, None,
                          normalized=True)


def morph_chain(A, se, steps, ignore=True):
    """Dilations / erosions by ``se`` one after another on the bitset of ``A``'s extent
    (``steps``: True for an erosion), each clipped to the extent, without runs in between
    -> ``(result, steps done)``, or ``None``.  The chain stops early when a step leaves
    fewer runs than bitset words (the rest is cheaper on runs).  Same conditions as the
    bitset engine (an extent, pixel-aligned data and element); ``ignore``: erosions use
    the border rule ``"ignore"``.  ``A``'s key space must be its extent's."""
    lib = _load()
    if lib is None or A.nlead < 1 or A.nlead > 8 or A.extent is None:
        return None
    from .runset import RunSet, _extent_x_units, _units_per_pixel
    q = A.quantum
    upp = _units_per_pixel(q)
    prog, _ = program(se, q, A.nlead)
    lead_r, _ = se.reach()
    pad = np.ascontiguousarray(lead_r, np.int64).reshape(A.nlead)
    ishape = np.asarray(A.space.shape, np.int64)
    x0, x1 = _extent_x_units(A.extent, q)
    st = np.asarray([1 if v else 0 for v in steps], np.int64)
    flags = 0
    own = np.zeros(2 + 2 * A.nlead, np.int64)
    own[:2] = -1
    if ignore:
        flags = BORDER_IGNORE
        if se.contains_origin():
            flags |= SE_ORIGIN
            if se.x_centred():
                flags |= SE_CENTRED
            own[:] = own_reach(se, upp)
    rp, s, e = _c64(A.row_ptr), _c64(A.ustarts), _c64(A.uends)
    out = _Out()
    rc = lib.rr_morph_chain(_p(rp), _p(s), _p(e), A.nlead, _p(ishape), _p(pad), int(x0),
                            int(x1), _p(prog), len(prog), len(st), _p(st), int(upp),
                            int(flags), _p(own), ct.byref(out))
    if rc < 1:
        _take(lib, out, 0)
        return None
    p, us, ue = _take(lib, out, A.space.size)
    return RunSet(A.ndim, None, us, ue, A.space, A.frame, q, A.extent, ptr=p), int(rc)


def scan_fill(edges, inv_q, rule, rounding):
    """Polygon edges ``(ylo, xlo, yhi, xhi, dir)`` to runs at row centres (see
    ``realrun.scanfill``) -> ``(rows, starts, ends in lattice units, crossings)``, or
    ``None``."""
    lib = _load()
    if lib is None:
        return None
    ylo, xlo, yhi, xhi = (np.ascontiguousarray(a, np.float64) for a in edges[:4])
    d = _c64(edges[4])
    ncross = np.zeros(1, np.int64)
    out = _Out()
    rc = lib.rr_scan_fill(len(ylo), _p(ylo), _p(xlo), _p(yhi), _p(xhi), _p(d), float(inv_q),
                          int(rule), int(rounding), _p(ncross), ct.byref(out))
    if rc != 0:
        _take(lib, out, 0)
        return None
    n = int(out.n)
    return (_wrap(lib, out.ptr, n), _wrap(lib, out.s, n), _wrap(lib, out.e, n),
            int(ncross[0]))


# --------------------------------------------------------------- set operations ---
def setop(nrows, pa, sa, ea, pb, sb, eb, op):
    """Row-wise ``a op b`` of two sets indexed by the same ``nrows`` rows -> (ptr, s, e)."""
    lib = _load()
    pa, sa, ea, pb, sb, eb = (_c64(a) for a in (pa, sa, ea, pb, sb, eb))
    out = _Out()
    lib.rr_setop(int(nrows), _p(pa), _p(sa), _p(ea), _p(pb), _p(sb), _p(eb), int(op),
                 ct.byref(out))
    return _take(lib, out, nrows)


# ------------------------------------------------------------ dense conversions ---
def from_dense(mask2d, upp):
    """``(rows, W)`` bool/uint8 C-contiguous array -> row index (rows + 1), starts, ends."""
    lib = _load()
    m = mask2d
    if m.dtype != np.uint8:
        m = m.view(np.uint8)
    out = _Out()
    lib.rr_from_dense(_p(m), m.shape[0], m.shape[1], int(upp), ct.byref(out))
    return _take(lib, out, m.shape[0])


def to_dense(ptr, s, e, rows, W, upp, x0px, out, checked=False):
    """Paint runs (row index over the rows of the box) into ``out`` (bool, rows x W).
    Returns ``out``, or ``None`` (nothing written) when an endpoint is not on a pixel
    boundary.  ``checked``: the caller knows every endpoint is."""
    lib = _load()
    ptr, s, e = _c64(ptr), _c64(s), _c64(e)
    rc = lib.rr_to_dense(_p(ptr), _p(s), _p(e), int(rows), int(W), int(upp),
                         int(x0px), int(bool(checked)), _p(out.view(np.uint8)))
    if rc:
        return None
    return out


# ----------------------------------------------------------------------- grey ---
def grey(vals, lead, W, upp, dom, sups, outd, radii, erode, out):
    """Box grey dilation/erosion in a Domain (see ``rr_grey``).  ``dom``/``outd``/``sups[k]``
    are ``(row_ptr, ustarts, uends)`` over the rows of ``lead``; ``out`` already holds the
    input values."""
    lib = _load()
    lead = np.asarray(lead, np.int64)
    nl = len(lead)
    dk, ds, de = (_c64(a) for a in dom)
    ok_, os_, oe_ = (_c64(a) for a in outd)
    keep = [dk, ds, de, ok_, os_, oe_]
    PK, PS, PE = (_VP * (nl + 1))(), (_VP * (nl + 1))(), (_VP * (nl + 1))()
    for i, sp in enumerate(sups):
        if sp is None:
            continue
        k, s, e = (_c64(a) for a in sp)
        keep += [k, s, e]
        PK[i], PS[i], PE[i] = _p(k), _p(s), _p(e)
    rad = np.asarray(radii, np.int64)
    lib.rr_grey(_p(vals), nl, _p(lead), int(W), int(upp), _p(dk), _p(ds), _p(de),
                ct.addressof(PK), ct.addressof(PS), ct.addressof(PE),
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
    if v.dtype == np.float64 or v.dtype == np.float32:
        # Keep the contiguous source in a local: a temporary passed straight to ``_p``
        # is freed before the C call reads it.
        src = np.ascontiguousarray(v)
        if v.dtype == np.float64:
            lib.rr_copy(_p(out), _p(src), n)
        else:
            lib.rr_copy_f32(_p(out), _p(src), n)
    else:
        out[...] = v
    return out


def int64_empty(n):
    """Uninitialised int64 array of ``n`` items from the library's block cache when the
    library is loaded (no page faults on repeated calls; freed with the array), else
    ``np.empty``."""
    n = int(n)
    lib = _load() if available() else None
    if lib is None or n < 4096:
        return np.empty(n, np.int64)
    ptr = lib.rr_alloc_f64(n)
    buf = (ct.c_int64 * n).from_address(ptr)
    weakref.finalize(buf, lib.rr_free, ptr)
    return np.frombuffer(buf, np.int64)


#: dense results of at least this many bytes come from the library's block cache (see
#: :func:`empty_bool`): 256 KiB on Windows, where every large ``malloc`` is fresh memory;
#: 4 MiB elsewhere, where the few microseconds of the ctypes wrapper would show on small
#: arrays and glibc already reuses freed heap memory
EMPTY_FROM_CACHE_MIN = (1 << 18) if os.name == "nt" else (1 << 22)


def empty_bool(shape):
    """Uninitialised C-contiguous bool array for a dense result.  Large ones
    (:data:`EMPTY_FROM_CACHE_MIN`) live in a block of the library's cache, so a repeated
    conversion reuses the pages of a freed result instead of taking fresh memory from the
    system each time (on Windows every large ``malloc`` is fresh, zero-filled memory faulted
    in page by page).  Freed with the array; smaller ones are plain ``np.empty``."""
    n = 1
    for d in shape:
        n *= int(d)
    lib = _load()
    if lib is None or n < max(EMPTY_FROM_CACHE_MIN, 1 << 18):
        return np.empty(shape, bool)
    ptr = lib.rr_alloc_f64((n + 7) // 8)
    buf = (ct.c_uint8 * n).from_address(ptr)
    weakref.finalize(buf, lib.rr_free, ptr)
    return np.frombuffer(buf, np.bool_).reshape(shape)


def release_cache():
    """Return the arrays kept for reuse to the system."""
    _load().rr_release_workspace()


def set_cache_limit(nbytes):
    """Bytes of freed large arrays kept for reuse (default 512 MiB; 0 keeps none)."""
    _load().rr_set_cache_limit(int(nbytes))



# ---------------------------------------------------------------- region families ---
def _fam_in(F):
    """C view of a family (``F`` a RunFamily, or a RunSet as a family of one)."""
    keep = []
    if getattr(F, "sort", None) != "regionfamily":
        X = F
        nl = X.nlead
        n = len(X)
        sp = X.space
        rows = int(sp.size)
        eptr = np.array([0, n], np.int64)
        blo = np.array([list(sp.origin)], np.int64).reshape(1, nl)
        bsh = np.array([list(sp.shape)], np.int64).reshape(1, nl)
        if n == 0:
            bsh[:] = 0
            roff = np.array([0, 1], np.int64)
            rptr = np.zeros(1, np.int64)
        else:
            roff = np.array([0, rows + 1], np.int64)
            rptr = _c64(X.row_ptr)
        arrs = (eptr, _c64(X.ustarts), _c64(X.uends), blo, bsh, roff, rptr)
        m = 1
    else:
        nl = F.nlead
        arrs = tuple(_c64(a) for a in (F.elem_ptr, F.ustarts, F.uends, F.box_lo,
                                        F.box_shape, F.row_off, F.row_ptr))
        m = F.count()
    keep.extend(arrs)
    st = _FamIn(m, nl, *[_p(a) for a in arrs])
    return st, keep


def _fam_take(lib, out, nlead, s=None, e=None):
    m, n, nrp = int(out.m), int(out.n), int(out.nrp)
    eptr = _wrap(lib, out.eptr, m + 1)
    if not len(eptr):
        eptr = np.zeros(m + 1, np.int64)
    if s is None:
        s, e = _wrap(lib, out.s, n), _wrap(lib, out.e, n)
    blo = _wrap(lib, out.blo, m * nlead)
    bsh = _wrap(lib, out.bsh, m * nlead)
    if not len(blo):
        blo = np.zeros(m * nlead, np.int64)
        bsh = np.zeros(m * nlead, np.int64)
    roff = _wrap(lib, out.roff, m + 1)
    if not len(roff):
        roff = np.zeros(m + 1, np.int64)
    rptr = _wrap(lib, out.rptr, nrp)
    return (eptr, s, e, blo.reshape(m, nlead), bsh.reshape(m, nlead), roff, rptr)


def fam_build(m, nlead, elem, coords, s, e):
    """Family arrays from runs grouped by element (``elem`` non-decreasing)."""
    lib = _load()
    elem, coords = _c64(elem), _c64(coords)
    out = _FamOut()
    if lib.rr_fam_build(int(m), int(nlead), len(elem), _p(elem), _p(coords),
                        ct.byref(out)):
        return None
    return _fam_take(lib, out, nlead, _c64(s), _c64(e))


def fam_moments(F):
    """Exact per-element ``(area, sum (s + e) * len, sum row * len per axis)``."""
    lib = _load()
    st, keep = _fam_in(F)
    m = F.count()
    area = np.empty(m, np.int64)
    sx = np.empty(m, np.int64)
    sc = np.empty((m, F.nlead), np.int64)
    if m:
        if lib.rr_fam_moments(ct.byref(st), _p(area), _p(sx), _p(sc)):
            return None
    return area, sx, sc


def fam_setop(a, b, op):
    """Element-wise ``a op b``; one side may be a single region (broadcast)."""
    lib = _load()
    sa, ka = _fam_in(a)
    sb, kb = _fam_in(b)
    fa = getattr(a, "sort", None) == "regionfamily"
    fb = getattr(b, "sort", None) == "regionfamily"
    m = a.count() if fa else b.count()
    out = _FamOut()
    if lib.rr_fam_setop(ct.byref(sa), int(not fa), ct.byref(sb), int(not fb), int(m),
                        int(op), ct.byref(out)):
        return None
    return _fam_take(lib, out, a.nlead)


def fam_union_all(F, space):
    """Union of every element as ``(ptr, s, e)`` over ``space`` (holds every run)."""
    lib = _load()
    st, keep = _fam_in(F)
    lo = np.array(space.origin, np.int64)
    sh = np.array(space.shape, np.int64)
    out = _Out()
    if lib.rr_fam_union_all(ct.byref(st), _p(lo), _p(sh), ct.byref(out)):
        return None
    return _take(lib, out, int(space.size))


def connection(X, k):
    """Connected components of ``X`` (largest count ``k`` of differing leading axes)."""
    lib = _load()
    nl = X.nlead
    if nl > 4:
        return None
    sp = X.space
    ptr, s, e = _c64(X.row_ptr), _c64(X.ustarts), _c64(X.uends)
    lo = np.array(sp.origin, np.int64)
    sh = np.array(sp.shape, np.int64)
    out = _FamOut()
    if lib.rr_connection(_p(ptr), _p(s), _p(e), nl, _p(lo), _p(sh), int(k), ct.byref(out)):
        return None
    return _fam_take(lib, out, nl)


def from_labels(L2d, lead, upp, m):
    """``(rows, W)`` label image -> family arrays (element ``i`` = label ``i + 1``)."""
    lib = _load()
    if L2d.dtype == np.int64 or L2d.dtype == np.uint32 or L2d.dtype == np.uint64:
        if L2d.dtype != np.int64 and int(L2d.max(initial=0)) >= 2 ** 63:
            return None
        L2d, is64 = np.ascontiguousarray(L2d, np.int64), 1
    elif L2d.dtype == np.int32:
        L2d, is64 = np.ascontiguousarray(L2d), 0
    else:
        L2d, is64 = np.ascontiguousarray(L2d, np.int32), 0
    lead = np.array(lead, np.int64)
    out = _FamOut()
    rc = lib.rr_fam_from_labels(_p(L2d), is64, L2d.shape[0], L2d.shape[1], len(lead),
                                _p(lead), int(upp), int(m), ct.byref(out))
    if rc:
        return None
    return _fam_take(lib, out, len(lead))


def to_labels(F, lead_space, x0px, W, upp, overlap, dtype):
    """Paint ``F`` into a flat label image over ``lead_space`` x ``[x0px, x0px + W)``;
    returns the array, or an error message when elements overlap (``overlap='error'``)."""
    lib = _load()
    st, keep = _fam_in(F)
    lo = np.array(lead_space.origin, np.int64)
    sh = np.array(lead_space.shape, np.int64)
    img = np.zeros(int(lead_space.size) * int(W), dtype)
    mode = {"error": 0, "first": 1, "last": 2}[overlap]
    rc = lib.rr_fam_to_labels(ct.byref(st), _p(lo), _p(sh), int(x0px), int(W), int(upp),
                              mode, int(img.dtype == np.int64), _p(img))
    if rc:
        return "elements overlap; pass overlap='first' or 'last'"
    return img


def _atlas_fill(fill):
    """``(struct pointer or None, arrays to keep alive)`` for the atlas fill of the border
    rule "ignore": ``fill`` is ``None`` or ``(need, xa, xe, box_shape, elo, ehi, x0, x1)``
    (per position: whether the slot box reaches outside the extent, the slot's x range in
    atlas units without the gap; the family's box shapes; the family extent)."""
    if fill is None:
        return None, ()
    arrs = [_c64(a) for a in fill[:6]]
    st = _AtlasFill(*[_p(a) for a in arrs], int(fill[6]), int(fill[7]))
    return ct.byref(st), (arrs, st)


def atlas_build(F, ids, b0, xs, ml, ashape, shelf_ptr, fill=None):
    """Runs of the elements ``ids`` (shelf by shelf, ``shelf_ptr``) placed in one atlas ->
    ``(ptr, s, e)`` over its rows.  ``fill``: see :func:`_atlas_fill` (the part of the
    slots outside the family extent is added as foreground)."""
    lib = _load()
    st, keep = _fam_in(F)
    ids, b0, xs, ml, sp = (_c64(a) for a in (ids, b0, xs, ml, shelf_ptr))
    sh = np.array(ashape, np.int64)
    fp, keep2 = _atlas_fill(fill)
    out = _Out()
    lib.rr_atlas_build(ct.byref(st), len(ids), _p(ids), _p(b0), _p(xs), _p(ml), _p(sh),
                       len(sp) - 1, _p(sp), fp, ct.byref(out))
    return _take(lib, out, int(np.prod(sh, dtype=np.int64)))


def atlas_clip(ptr, s, e, ashape, ids, b0, xs, ml, blo, elo, ehi, x0, x1, shelf_ptr,
               shelf_start, xa, fill=None):
    """Atlas runs clipped to the family extent element by element -> ``(ptr, s, e)``;
    ``fill`` as in :func:`atlas_build` (for an erosion that follows)."""
    lib = _load()
    arrs = [_c64(a) for a in (ptr, s, e, ids, b0, xs, ml, blo, elo, ehi, shelf_ptr,
                              shelf_start, xa)]
    ptr, s, e, ids, b0, xs, ml, blo, elo, ehi, sp, ss, xa = arrs
    sh = np.array(ashape, np.int64)
    fp, keep2 = _atlas_fill(fill)
    out = _Out()
    lib.rr_atlas_clip(_p(ptr), _p(s), _p(e), len(sh), _p(sh), _p(ids), _p(b0), _p(xs), _p(ml),
                      _p(blo), _p(elo), _p(ehi), int(x0), int(x1), len(sp) - 1, _p(sp),
                      _p(ss), _p(xa), fp, ct.byref(out))
    return _take(lib, out, int(np.prod(sh, dtype=np.int64)))


def atlas_extract(atlases, nl, m, atl, b0, b1, xs, xa, xb, ml, blo, ext):
    """Family arrays of ``m`` elements from atlases ``[(ptr, s, e, shape), ...]``;
    ``ext``: ``None`` or ``(elo, ehi, x0, x1)``."""
    lib = _load()
    keep = []
    arr = (_Atlas * max(len(atlases), 1))()
    for i, (ptr, s, e, shape) in enumerate(atlases):
        ptr, s, e = _c64(ptr), _c64(s), _c64(e)
        keep.extend((ptr, s, e))
        arr[i].ptr, arr[i].s, arr[i].e = _p(ptr), _p(s), _p(e)
        for a, n in enumerate(shape):
            arr[i].shape[a] = int(n)
    atl, b0, b1, xs, xa, xb, ml, blo = (_c64(a) for a in (atl, b0, b1, xs, xa, xb, ml, blo))
    if ext is None:
        elo = ehi = np.zeros(max(nl, 1), np.int64)
        x0 = x1 = 0
    else:
        elo, ehi = _c64(ext[0]), _c64(ext[1])
        x0, x1 = ext[2], ext[3]
    out = _FamOut()
    lib.rr_atlas_extract(ct.byref(arr), int(nl), int(m), _p(atl), _p(b0), _p(b1), _p(xs),
                         _p(xa), _p(xb), _p(ml), _p(blo), int(ext is not None), _p(elo),
                         _p(ehi), int(x0), int(x1), ct.byref(out))
    return _fam_take(lib, out, nl)


# ------------------------------------------------------------------- self-check ---
def _family_check(A, B):
    """Family entry points against the numpy code on one pair of regions."""
    from . import family as FM
    bad = []
    nd = A.ndim

    def same(x, y):
        return all(np.array_equal(u, v) for u, v in zip(
            (x.elem_ptr, x.ustarts, x.uends, x.box_lo, x.box_shape, x.row_off, x.row_ptr),
            (y.elem_ptr, y.ustarts, y.uends, y.box_lo, y.box_shape, y.row_off, y.row_ptr)))

    for c in ((4, 8) if nd == 2 else (6, 18, 26)):
        F = FM.connection(A, c, native="off")
        if not same(FM.connection(A, c, native="on"), F):
            bad.append("connection %dD %d" % (nd, c))
    G = FM.translate_each(F, (1,) * (nd - 1) + (0,))
    for name in ("union", "intersection", "difference", "symmetric_difference"):
        for other in (G, B):
            if not same(FM.setop(name, F, other, "each", "on"),
                        FM.setop(name, F, other, "each", "off")):
                bad.append("family %s %dD" % (name, nd))
    if not FM.union_all(F, native="on").equals(A):
        bad.append("union_all %dD" % nd)
    if not all(np.array_equal(u, v) for u, v in zip(FM._moment_parts(F, "on"),
                                                    FM._moment_parts(F, "off"))):
        bad.append("moments %dD" % nd)
    L = FM.to_labels(F, native="off")
    if not np.array_equal(FM.to_labels(F, native="on"), L):
        bad.append("to_labels %dD" % nd)
    if not same(FM.from_labels(L, native="on"), FM.from_labels(L, native="off")):
        bad.append("from_labels %dD" % nd)
    from . import se as SE
    el = SE.box((1,) * nd)
    for seq in (("dilate",), ("erode",), ("dilate", "erode"), ("erode", "dilate")):
        if not same(FM.morph_each(F, el, seq, native="on"),
                    FM.morph_each(F, el, seq, native="off")):
            bad.append("morph_each %s %dD" % ("+".join(seq), nd))
    return bad


def _self_check():
    from . import grey as G
    from . import morph as M
    from . import se as S
    from .runset import RunSet, _ptr_from_keys, _sweep
    rng = np.random.default_rng(20261212)
    bad = []
    for shape in ((23, 37), (5, 9, 70)):
        m = rng.random(shape) < 0.35
        m[tuple(slice(1, n // 2) for n in shape)] = True
        A = RunSet.from_dense(m, native="off")
        m2 = m.copy()
        m2[tuple(slice(n // 2, n) for n in shape)] = True
        A2 = RunSet.from_dense(m2, native="off")
        if not RunSet.from_dense(m, native="on").equals(A):
            bad.append("from_dense %s" % (shape,))
        if not np.array_equal(A.to_dense(native="on"), m):
            bad.append("to_dense %s" % (shape,))
        nd = len(shape)
        els = [S.box((1,) * nd), S.box((2,) * (nd - 1) + (1,)), S.sphere(nd, 2, exact=True),
               S.sphere(nd, 3, exact=False), S.cross((1,) * nd)]
        # off-centre rows, with and without the origin
        els.append(S.from_rows([(0,) * (nd - 1), (1,) * (nd - 1)], [0.0, 1.0], [0.0, 2.0]))
        els.append(S.from_rows([(1,) * (nd - 1)], [1.0], [2.0]))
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
            # border rule "ignore" (the second input fills a corner of the extent):
            # against the padded numpy erosion
            for X in (A, A2):
                Y, pd = M._erosion_input(X, el, "ignore")
                ref = M._run_runs(Y, el, True)
                if pd is not None:
                    ref = M._crop(ref, pd)
                for eng in (ENGINE_RUNS, ENGINE_BITS, ENGINE_DIST):
                    if eng == ENGINE_DIST and sphere_r2(el) is None:
                        continue
                    got = morph(X, el, True, eng, ignore=True)
                    if got is None or not ref.equals(got):
                        bad.append("%s %s %s erode ignore" % (shape, el.name,
                                                             ENGINE_NAMES[eng]))
        B = RunSet.from_dense(rng.random(shape) < 0.5, native="off")
        nr = A.space.size
        for op, keep, wb in ((OP_UNION, lambda c: c > 0, 1), (OP_INTER, lambda c: c == 2, 1),
                             (OP_DIFF, lambda c: c == 1, -2), (OP_XOR, lambda c: c == 1, 1)):
            p, s, e = setop(nr, A.row_ptr, A.ustarts, A.uends, B.row_ptr, B.ustarts, B.uends,
                            op)
            rk, rs, re_ = _sweep([(A.keys, A.ustarts, A.uends, 1),
                                  (B.keys, B.ustarts, B.uends, wb)], keep)
            if not (np.array_equal(p, _ptr_from_keys(rk, nr)) and np.array_equal(s, rs)
                    and np.array_equal(e, re_)):
                bad.append("setop %d %s" % (op, shape))
        bad.extend(_family_check(A, B))
        img = rng.random(shape) * 100
        dom = RunSet.from_dense(rng.random(shape) < 0.6, native="off")
        for radii in ((1,) * nd, (2,) * nd):
            for er in (False, True):
                a = G._grey(img, dom, radii, None, er, use_native=False)[0]
                b = G._grey(img, dom, radii, None, er, use_native=True)[0]
                if not np.array_equal(a, b):
                    bad.append("grey %s %s %s" % (shape, radii, er))
                # values that are not C-contiguous go through a copy on the C side
                c = G._grey(np.asfortranarray(img), dom, radii, None, er, use_native=True)[0]
                if not np.array_equal(a, c):
                    bad.append("grey non-contiguous %s %s %s" % (shape, radii, er))
    # real endpoints through the run engine
    A = RunSet.from_rows([0, 1, 1], [0.25, 0.5, 3.0], [1.75, 2.0, 3.5], extent=((0, 3), (0, 6)))
    el = S.from_rows([[-1], [0], [1]], [-0.5, -0.25, 0.0], [0.5, 0.75, 0.0])
    for er in (False, True):
        got = morph(A, el, er, ENGINE_RUNS)
        if got is None or not got.equals(M._run_runs(A, el, er)):
            bad.append("real endpoints %s" % er)
    return ", ".join(bad)
