# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Layout comparison of the run kernels (measurement only; ``realrun/csrc/rr_layouts.c``).

The same row-parallel run engine instantiated for several storage layouts of a run set.
Used by the benchmark's ``layout_lab`` adapter; not part of the public API.

Layouts (``LAYOUTS``):

* ``keys64``   -- int64 key per run + int64 lattice-unit start / end (the 2.0 public layout
  before the change; the row index is rebuilt on entry, keys are written on exit);
* ``csr64``    -- CSR row index + int64 start / end (separate arrays);
* ``csr32``    -- CSR row index + int32 start / end (lattice units: real endpoints kept up to
  about 8.3 M pixels per row at the default quantum);
* ``csr16``    -- CSR row index + int16 start / end (pixel units, rows < 32768 pixels);
* ``aos32`` / ``aos64`` -- CSR row index + packed ``{start, end}`` records;
* ``aosrow32`` -- packed ``{row, start, end}`` int32 records, no row index;
* ``coo32``    -- int32 row per run + int32 start / end (flat; the index is rebuilt);
* ``runimg32`` / ``runimg16`` -- run image: count per row + start / end planes with a fixed
  capacity per row (``nrows x cap``).
"""
from __future__ import annotations

import ctypes as ct
import os
import weakref

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)
DEFAULT_LIB = os.path.join(_REPO, "build", "realrun_native",
                           "librr_layouts" + (".dll" if os.name == "nt" else ".so"))
SOURCE = os.path.join(_HERE, "csrc", "rr_layouts.c")

#: name -> (coordinate dtype, kind, unit) ; kind: csr | aos | aosrow | keys | coo | runimg
LAYOUTS = {
    "keys64": (np.int64, "keys", "lattice"),
    "csr64": (np.int64, "csr", "lattice"),
    "csr32": (np.int32, "csr", "lattice"),
    "csr16": (np.int16, "csr", "pixel"),
    "aos32": (np.int32, "aos", "lattice"),
    "aos64": (np.int64, "aos", "lattice"),
    "aosrow32": (np.int32, "aosrow", "lattice"),
    "coo32": (np.int32, "coo", "lattice"),
    "runimg32": (np.int32, "runimg", "lattice"),
    "runimg16": (np.int16, "runimg", "pixel"),
}

LATTICE_UPP = 256          # lattice units per pixel (quantum 2**-8)


class _Store(ct.Structure):
    _fields_ = [("nrows", ct.c_int64), ("n", ct.c_int64), ("ptr", ct.c_void_p),
                ("cnt", ct.c_void_p), ("cap", ct.c_int64), ("s", ct.c_void_p),
                ("e", ct.c_void_p), ("key", ct.c_void_p)]


_LIB = {}


def lib():
    if "lib" in _LIB:
        return _LIB["lib"]
    path = os.environ.get("REALRUN_LAYOUTS_LIB") or DEFAULT_LIB
    from . import _native
    _native._add_dll_dirs()
    L = ct.CDLL(path)
    P, I64, INT = ct.c_void_p, ct.c_int64, ct.c_int
    L.lab_free.argtypes = [P]
    L.rr_set_threads.argtypes = [INT]
    for name in LAYOUTS:
        getattr(L, "lab_morph_" + name).argtypes = [P, INT, P, P, P, I64, INT, I64, I64, P]
        getattr(L, "lab_setop_" + name).argtypes = [P, P, I64, INT, P]
        getattr(L, "lab_from_dense_" + name).argtypes = [P, I64, I64, I64, P]
        getattr(L, "lab_to_dense_" + name).argtypes = [P, I64, I64, I64, P]
    _LIB["lib"] = L
    return L


def set_threads(n):
    lib().rr_set_threads(int(n))


def _wrap(L, ptr, dtype, n):
    if not ptr or n <= 0:
        if ptr:
            L.lab_free(ptr)
        return np.zeros(0, dtype)
    nb = int(n) * np.dtype(dtype).itemsize
    buf = (ct.c_char * nb).from_address(ptr)
    weakref.finalize(buf, L.lab_free, ptr)
    return np.frombuffer(buf, dtype)


class LRuns:
    """A run set in one layout.  ``shape``: dense shape (rows..., W); ``upp``: units per
    pixel of the endpoints; ``a``: dict of arrays."""
    __slots__ = ("layout", "shape", "upp", "n", "a", "cap")

    def __init__(self, layout, shape, upp, n, arrays, cap=0):
        self.layout = layout
        self.shape = tuple(shape)
        self.upp = upp
        self.n = int(n)
        self.a = arrays
        self.cap = int(cap)

    @property
    def nrows(self):
        return int(np.prod(self.shape[:-1], dtype=np.int64))

    def nbytes(self):
        return sum(v.nbytes for v in self.a.values())

    def struct(self):
        st = _Store()
        st.nrows = self.nrows
        st.n = self.n
        st.cap = self.cap
        for f in ("ptr", "cnt", "s", "e", "key"):
            v = self.a.get(f)
            addr = None
            if v is not None and v.size:
                addr = v.ctypes.data
            setattr(st, f, addr)
        return st


def _take(layout, shape, upp, st):
    L = lib()
    dt, kind, _ = LAYOUTS[layout]
    nrows = int(st.nrows)
    n = int(st.n)
    a = {}
    if kind == "runimg":
        cap = int(st.cap)
        a["cnt"] = _wrap(L, st.cnt, np.int32, nrows + 1)[:nrows]
        a["s"] = _wrap(L, st.s, dt, nrows * cap + 1)[:nrows * cap].reshape(nrows, cap)
        a["e"] = _wrap(L, st.e, dt, nrows * cap + 1)[:nrows * cap].reshape(nrows, cap)
        return LRuns(layout, shape, upp, n, a, cap)
    if st.ptr:
        a["ptr"] = _wrap(L, st.ptr, np.int64, nrows + 1)
    if kind in ("aos", "aosrow"):
        rec = 2
        if kind == "aosrow":
            rec = 3
        a["s"] = _wrap(L, st.s, dt, n * rec + 1)[:n * rec].reshape(n, rec)
    else:
        a["s"] = _wrap(L, st.s, dt, n + 1)[:n]
        a["e"] = _wrap(L, st.e, dt, n + 1)[:n]
    if kind == "keys":
        a["key"] = _wrap(L, st.key, np.int64, n + 1)[:n]
    elif kind == "coo":
        a["key"] = _wrap(L, st.key, np.int32, n + 1)[:n]
    return LRuns(layout, shape, upp, n, a)


def upp_of(layout):
    if LAYOUTS[layout][2] == "pixel":
        return 1
    return LATTICE_UPP


def from_dense(mask, layout):
    m = np.ascontiguousarray(mask)
    if m.dtype != np.uint8:
        m = m.view(np.uint8)
    W = m.shape[-1]
    nrows = m.size // W
    upp = upp_of(layout)
    st = _Store()
    getattr(lib(), "lab_from_dense_" + layout)(m.ctypes.data, nrows, W, upp, ct.byref(st))
    return _take(layout, mask.shape, upp, st)


def to_dense(A):
    out = np.empty(A.shape, np.uint8)
    st = A.struct()
    W = A.shape[-1]
    getattr(lib(), "lab_to_dense_" + A.layout)(ct.byref(st), A.nrows, W, A.upp,
                                                out.ctypes.data)
    return out.view(bool)


def setop(A, B, op):
    """op: 0 union, 1 intersection, 2 difference."""
    sa, sb = A.struct(), B.struct()
    st = _Store()
    getattr(lib(), "lab_setop_" + A.layout)(ct.byref(sa), ct.byref(sb), A.nrows, int(op),
                                            ct.byref(st))
    return _take(A.layout, A.shape, A.upp, st)


def program(se, upp, nlead):
    """Element program in endpoint units (one term), padding per leading axis."""
    from . import _native
    prog, _ = _native.program(se, 1.0 / upp, nlead)
    lead_r, _ = se.reach()
    pad = np.ascontiguousarray(lead_r, np.int64).reshape(nlead)
    return np.ascontiguousarray(prog, np.int64), pad


def morph(A, prog, pad, erode):
    nl = len(A.shape) - 1
    shape = np.asarray(A.shape[:-1], np.int64)
    st_in = A.struct()
    st = _Store()
    rc = getattr(lib(), "lab_morph_" + A.layout)(
        ct.byref(st_in), nl, shape.ctypes.data, pad.ctypes.data, prog.ctypes.data, len(prog),
        int(bool(erode)), 0, A.shape[-1] * A.upp, ct.byref(st))
    if rc:
        raise RuntimeError("lab_morph failed (%d)" % rc)
    return _take(A.layout, A.shape, A.upp, st)
