# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""N-dimensional real-endpoint run set (実数ラン) -- the numpy reference implementation.

Layout
------
* A run is the half-open interval ``[start, end)`` along the **last axis** inside one
  row of the leading axes.  A row is the band ``[c, c + 1)`` on every leading axis (the
  band height is the row pitch), so the leading coordinates are integers and only the
  last axis is real.
* Rows are numbered row-major over the set's key space (:mod:`realrun._keys`).  Storage is
  structure-of-arrays with a CSR row index: ``row_ptr`` (int64, rows of the key space + 1;
  the runs of row ``r`` are ``[row_ptr[r], row_ptr[r + 1])``), ``ustarts`` / ``uends``
  (int64 lattice units), runs of a row sorted, non-overlapping and merged (touching runs
  are joined).  ``keys`` (int64 row per run) is derived on demand and kept; either form
  can be the one a set was built with, the other is computed on first use.  (Chosen by
  measurement on the fixed benchmark ``tools/realrun_bench``: the native engines read and
  write the row index directly, which is faster than a key per run on set operations,
  conversions and inputs with many runs.  Endpoints stay int64 lattice units: narrower
  int32 / int16 endpoints gained only a few per cent on the run kernels there.)
* 2-D and 3-D (and N-D) share this one implementation; ``ndim`` is a parameter.

Quantisation
------------
Endpoints are rounded **once**, on entry, to the lattice ``quantum * Z`` (round half to
even) and then compared exactly; runs never join by tolerance.  Runs that become empty
after rounding are dropped (``from_rows`` counts them, or refuses them with
``short_runs="error"``).  ``quantum`` is per object and must be a power of two, at most
one pixel, so that every lattice value is exact in float64; the default is ``2**-8``
(rounding error at most 1/512 pixel per endpoint).  Accuracy gates such as 1/32 pixel per
endpoint or 1/64 pixel per difference of two endpoints are test thresholds, not storage
steps; a finer step is used only when the caller asks for it.
Internally the endpoints are held as exact int64 lattice units (``start / quantum``);
``starts`` / ``ends`` are the float64 view of them.

Frame and extent
----------------
``frame`` carries a pitch and an origin per axis: physical coordinate
``origin[i] + pitch[i] * u`` for run coordinate ``u``.  Operations between run sets
refuse different frames or quanta.  ``extent`` is an optional box in run coordinates
(integer bounds on the leading axes, real bounds on the last axis).  Complement,
hit-or-miss backgrounds and a full Domain need it; results of every operation are
clipped to it (outside the extent is background).

Dense convention
----------------
Pixel index ``c`` covers ``[c, c + 1)`` in run coordinates, so endpoints on pixel
boundaries are integers and a dense mask converts both ways exactly.  Seen from outside,
a pixel is its centre plus or minus half a pitch: the default frame has
``origin = -0.5 * pitch`` on every axis, so the centre of pixel ``c`` is at the physical
coordinate ``c * pitch`` (pixel ``c`` covers ``[(c - 0.5) pitch, (c + 0.5) pitch)``, the
convention HALCON uses).  Run coordinates stay as they are; convert with
:meth:`Frame.to_physical` and :meth:`Frame.to_run`.
A run set whose endpoints are not all integers converts to dense only through
:meth:`RunSet.to_dense` with an explicit ``rule``.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from . import _keys as K

#: Default lattice step for endpoints (1/256 of a pixel).
DEFAULT_QUANTUM = 2.0 ** -8

_I64_SAFE = 2 ** 62


# --------------------------------------------------------------------------- frame ---
@dataclass(frozen=True)
class Frame:
    """Minimal frame: pitch and origin per axis (physical = origin + pitch * u).

    The default origin is ``-0.5 * pitch``: pixel centres fall on ``c * pitch``."""
    pitch: tuple
    origin: tuple

    @staticmethod
    def default(ndim: int) -> "Frame":
        return Frame((1.0,) * ndim, (-0.5,) * ndim)

    @staticmethod
    def make(ndim: int, pitch=None, origin=None) -> "Frame":
        """Frame with ``pitch`` (default 1) and ``origin`` (default ``-0.5 * pitch``, so
        pixel centres are at ``c * pitch``) per axis."""
        p = (1.0,) * ndim if pitch is None else tuple(float(v) for v in pitch)
        o = tuple(-0.5 * v for v in p) if origin is None else tuple(float(v) for v in origin)
        if len(p) != ndim or len(o) != ndim:
            raise ValueError("frame pitch/origin need %d entries" % ndim)
        if not all(math.isfinite(v) and v > 0 for v in p):
            raise ValueError("frame pitch must be finite and positive: %r" % (p,))
        if not all(math.isfinite(v) for v in o):
            raise ValueError("frame origin must be finite: %r" % (o,))
        return Frame(p, o)

    def to_physical(self, u) -> np.ndarray:
        """Run coordinates (last axis of length ``ndim``) -> physical coordinates."""
        u = np.asarray(u, np.float64)
        if u.shape[-1:] != (len(self.pitch),):
            raise ValueError("coordinates need %d entries on the last axis" % len(self.pitch))
        return np.asarray(self.origin) + np.asarray(self.pitch) * u

    def to_run(self, x) -> np.ndarray:
        """Physical coordinates -> run coordinates (the inverse of :meth:`to_physical`)."""
        x = np.asarray(x, np.float64)
        if x.shape[-1:] != (len(self.pitch),):
            raise ValueError("coordinates need %d entries on the last axis" % len(self.pitch))
        return (x - np.asarray(self.origin)) / np.asarray(self.pitch)


def _check_quantum(q) -> float:
    q = float(q)
    if not (math.isfinite(q) and q > 0):
        raise ValueError("quantum must be finite and positive, got %r" % q)
    m, _ = math.frexp(q)
    if m != 0.5:
        raise ValueError("quantum must be a power of two (exact lattice in float64), got %r" % q)
    if q > 1.0:
        # a pixel must hold a whole number of lattice units (units per pixel >= 1)
        raise ValueError("quantum must be at most one pixel (1, 1/2, 1/4, ...), got %r" % q)
    return q


def _to_units(x, q, what="endpoint") -> np.ndarray:
    x = np.asarray(x, np.float64)
    if x.size and not np.all(np.isfinite(x)):
        raise ValueError("%s values must be finite" % what)
    u = np.rint(x / q)
    if u.size and np.max(np.abs(u)) >= _I64_SAFE:
        raise ValueError("%s values exceed the lattice range for quantum %r" % (what, q))
    return u.astype(np.int64)


# ------------------------------------------------------------------- core (units) ---
def _order(k: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Permutation sorting by (k, p); one int64 argsort when the combined key fits."""
    if not len(k):
        return np.zeros(0, np.int64)
    kmin, kmax = int(k.min()), int(k.max())
    pmin, pmax = int(p.min()), int(p.max())
    span = pmax - pmin + 1
    if (kmax - kmin + 1) * span < _I64_SAFE:
        comb = (k - kmin) * span + (p - pmin)
        return np.argsort(comb, kind="stable")
    return np.lexsort((p, k))


def _merge_sorted(k, s, e):
    """Merge runs sorted by (key, start): join overlapping or touching runs per key."""
    n = len(k)
    if n == 0:
        return k, s, e
    newkey = np.empty(n, bool)
    newkey[0] = True
    np.not_equal(k[1:], k[:-1], out=newkey[1:])
    grp = np.cumsum(newkey, dtype=np.int64) - 1
    emin = int(e.min())
    span = int(e.max()) - emin + 1
    if (int(grp[-1]) + 1) * span < _I64_SAFE:
        off = grp * span
        cm = np.maximum.accumulate(off + (e - emin)) - off + emin
    else:  # pragma: no cover - only for astronomically wide sets
        cm = np.empty_like(e)
        starts = np.flatnonzero(newkey)
        bounds = list(starts) + [n]
        for a, b in zip(bounds[:-1], bounds[1:]):
            cm[a:b] = np.maximum.accumulate(e[a:b])
    new = newkey.copy()
    new[1:] |= s[1:] > cm[:-1]
    idx = np.flatnonzero(new)
    return k[idx], s[idx], np.maximum.reduceat(e, idx)


def _normalize(k, s, e):
    """Drop empty runs, sort by (key, start), merge.  Inputs are int64 lattice units."""
    keep = e > s
    if not keep.all():
        k, s, e = k[keep], s[keep], e[keep]
    if len(k) > 1:
        sorted_ = bool(np.all((k[1:] > k[:-1]) | ((k[1:] == k[:-1]) & (s[1:] >= s[:-1]))))
        if not sorted_:
            o = _order(k, s)
            k, s, e = k[o], s[o], e[o]
    return _merge_sorted(k, s, e)


def _sweep(parts, keep):
    """Event sweep over several run lists.

    ``parts`` is a list of ``(keys, starts, ends, weight)``; each list must be internally
    non-overlapping.  Coverage = sum of the weights of the lists covering a point;
    ``keep(coverage)`` selects the output.  Returns normalised (keys, starts, ends)."""
    ks, ps, ds = [], [], []
    for k, s, e, w in parts:
        if not len(k):
            continue
        ks += [k, k]
        ps += [s, e]
        ds += [np.full(len(k), w, np.int64), np.full(len(k), -w, np.int64)]
    if not ks:
        z = np.zeros(0, np.int64)
        return z, z.copy(), z.copy()
    k = np.concatenate(ks)
    p = np.concatenate(ps)
    d = np.concatenate(ds)
    o = _order(k, p)
    k, p, d = k[o], p[o], d[o]
    cov = np.cumsum(d)
    ok = (k[:-1] == k[1:]) & (p[1:] > p[:-1]) & keep(cov[:-1])
    return _merge_sorted(k[:-1][ok], p[:-1][ok], p[1:][ok])


# ------------------------------------------------------------------------ run set ---
#: A run set is "sparse" when its key space has more than SPARSE_FACTOR rows per run (and
#: more than SPARSE_MIN_ROWS rows); the C engines then walk only the rows that hold runs
#: (an index of those rows instead of a table over the whole box).
SPARSE_FACTOR = 4
SPARSE_MIN_ROWS = 4096


def _sparse(nrows, nruns):
    """Whether a row table over ``nrows`` rows for ``nruns`` runs is sparse (see
    :data:`SPARSE_FACTOR`); ``nruns`` bounds the rows that hold runs."""
    return nrows > SPARSE_MIN_ROWS and nrows > SPARSE_FACTOR * max(int(nruns), 1)


def _ptr_from_keys(keys, nrows):
    """CSR row index of sorted row keys over ``nrows`` rows."""
    K.check_rows(nrows)
    ptr = np.zeros(int(nrows) + 1, np.int64)
    if len(keys):
        np.cumsum(np.bincount(keys, minlength=int(nrows)), out=ptr[1:])
    return ptr


def _keys_from_ptr(ptr):
    """Row of every run from a CSR row index."""
    cnt = np.diff(ptr)
    rows = np.flatnonzero(cnt)
    return np.repeat(rows.astype(np.int64), cnt[rows])


class RunSet:
    """Real-endpoint run set.  Build with the ``from_*`` constructors.

    Attributes: ``ndim``, ``row_ptr`` (int64 CSR row index over the key space), ``keys``
    (int64 row per run, derived), ``starts`` / ``ends`` (float64 views of the exact
    lattice units ``ustarts`` / ``uends``), ``space`` (key space), ``frame``, ``quantum``,
    ``extent`` (or ``None``).
    """
    __slots__ = ("ndim", "_keys", "_ptr", "ustarts", "uends", "space", "frame", "quantum",
                 "extent", "_fs", "_fe", "_pix")

    # -- construction ---------------------------------------------------------
    def __init__(self, ndim, keys, ustarts, uends, space, frame, quantum, extent, ptr=None):
        # Private: arrays are assumed normalised and inside the extent.  Give ``keys`` or
        # ``ptr`` (a CSR row index over ``space``) or both.
        self.ndim = int(ndim)
        self._keys = keys
        self._ptr = ptr
        self.ustarts = ustarts
        self.uends = uends
        self.space = space
        self.frame = frame
        self.quantum = quantum
        self.extent = extent
        self._fs = None
        self._fe = None
        self._pix = None

    @staticmethod
    def _prepare(ndim, frame, quantum, extent):
        ndim = int(ndim)
        if ndim < 1:
            raise ValueError("ndim must be >= 1")
        q = _check_quantum(DEFAULT_QUANTUM if quantum is None else quantum)
        fr = Frame.default(ndim) if frame is None else frame
        if not isinstance(fr, Frame) or len(fr.pitch) != ndim:
            raise ValueError("frame must be a Frame with %d axes" % ndim)
        ext = _norm_extent(extent, ndim, q)
        return ndim, fr, q, ext

    @classmethod
    def _finish(cls, ndim, keys, us, ue, space, frame, q, extent, normalized=False):
        """Clip to the extent, normalise, and settle the key space (extent box or tight)."""
        if extent is not None:
            espace = _extent_space(extent)
            if space != espace:
                ok = K.inside(keys, space, espace)
                if not ok.all():
                    keys, us, ue = keys[ok], us[ok], ue[ok]
                keys = K.recode(keys, space, espace)
                space = espace
                normalized = False
            x0, x1 = _extent_x_units(extent, q)
            if len(us) and (us.min() < x0 or ue.max() > x1):
                us = np.maximum(us, x0)
                ue = np.minimum(ue, x1)
                normalized = False
        if not normalized:
            keys, us, ue = _normalize(keys, us, ue)
        if extent is None:
            lo, hi = K.bounds_of(keys, space)
            tight = K.space_from_bounds(lo, hi)
            if tight != space:
                keys = K.recode(keys, space, tight)
                space = tight
        return cls(ndim, keys, us, ue, space, frame, q, extent)

    @classmethod
    def from_rows(cls, rows, starts, ends, *, ndim=None, extent=None, frame=None,
                  quantum=None, short_runs="drop", info=None):
        """Build from row coordinates (``(n, ndim-1)`` ints, or ``(n,)`` for 2-D) and real
        ``starts`` / ``ends``.  Endpoints are quantised, empties dropped, runs merged.

        A run of positive length that rounding makes empty is dropped
        (``short_runs="drop"``, the default) or refused (``short_runs="error"``).  When
        ``info`` is a dict, ``info["short_runs_dropped"]`` is set to the number dropped."""
        if short_runs not in ("drop", "error"):
            raise ValueError("short_runs must be 'drop' or 'error'")
        starts = np.asarray(starts, np.float64).reshape(-1)
        ends = np.asarray(ends, np.float64).reshape(-1)
        rows = np.asarray(rows)
        if ndim is None:
            ndim = 2 if rows.ndim <= 1 else rows.shape[1] + 1
        ndim, fr, q, ext = cls._prepare(ndim, frame, quantum, extent)
        nlead = ndim - 1
        rows = rows.reshape(len(starts), nlead) if len(starts) else np.zeros((0, nlead))
        if rows.size and not np.all(np.equal(np.mod(rows, 1), 0)):
            raise ValueError("leading-axis row coordinates must be integers")
        rows = rows.astype(np.int64)
        if len(ends) != len(starts):
            raise ValueError("starts and ends differ in length")
        us = _to_units(starts, q)
        ue = _to_units(ends, q)
        short = int(np.count_nonzero((ends > starts) & (ue <= us)))
        if short and short_runs == "error":
            raise ValueError("%d run(s) of positive length become empty on the quantum %g "
                             "lattice" % (short, q))
        if info is not None:
            info["short_runs_dropped"] = short
        lo = rows.min(axis=0) if len(rows) else np.zeros(nlead, np.int64)
        hi = rows.max(axis=0) + 1 if len(rows) else np.zeros(nlead, np.int64)
        space = K.space_from_bounds(lo, hi)
        keys = K.encode(rows, space)
        return cls._finish(ndim, keys, us, ue, space, fr, q, ext)

    @classmethod
    def empty(cls, ndim, *, extent=None, frame=None, quantum=None):
        ndim, fr, q, ext = cls._prepare(ndim, frame, quantum, extent)
        z = np.zeros(0, np.int64)
        space = _extent_space(ext) if ext is not None else K.empty_space(ndim - 1)
        return cls(ndim, z, z.copy(), z.copy(), space, fr, q, ext)

    @classmethod
    def full(cls, extent, *, frame=None, quantum=None):
        """Every row of the extent, covering its whole last-axis range."""
        ndim = len(extent)
        ndim, fr, q, ext = cls._prepare(ndim, frame, quantum, extent)
        space = _extent_space(ext)
        x0, x1 = _extent_x_units(ext, q)
        n = space.size if x1 > x0 else 0
        keys = np.arange(n, dtype=np.int64)
        return cls(ndim, keys, np.full(n, x0, np.int64), np.full(n, x1, np.int64), space,
                   fr, q, ext)

    @classmethod
    def from_dense(cls, mask, *, frame=None, quantum=None, extent=True, native="auto"):
        """Dense boolean mask -> run set.  Pixel ``c`` covers ``[c, c + 1)``.  The extent is
        the array box unless ``extent`` is ``False`` (no extent) or an explicit box.
        ``native``: ``"auto"`` uses the C converter when it is available, ``"on"`` requires
        it, ``"off"`` stays in numpy."""
        m = np.asarray(mask)
        if m.ndim < 1:
            raise ValueError("mask must have at least one axis")
        raw8 = None
        if m.dtype != bool:
            if m.dtype.kind in "iu" and m.dtype.itemsize == 1:
                # the native converter reads any non-zero byte as set: no dense temporary
                # (integers are always finite); numpy converts below if it is needed
                raw8 = m
            else:
                if m.dtype.kind not in "iu" and m.size and not np.all(np.isfinite(m)):
                    raise ValueError("mask values must be finite")
                if m.dtype.kind == "f":
                    m = m > 0.5
                else:
                    m = m != 0
        ndim = m.ndim
        if extent is True:
            ext = tuple((0, n) for n in m.shape)
        elif extent is False:
            ext = None
        else:
            ext = extent
        ndim, fr, q, ext = cls._prepare(ndim, frame, quantum, ext)
        W = m.shape[-1]
        lead = m.shape[:-1]
        upp = _units_per_pixel(q)
        space = K.KeySpace((0,) * (ndim - 1), tuple(lead))
        if native != "off" and m.size and W > 0:
            from . import _native
            if _native.available():
                flat = np.ascontiguousarray(m if raw8 is None else raw8).reshape(-1, W)
                ptr, us, ue = _native.from_dense(flat, upp)
                if ext is not None and ext == tuple((0, n) for n in m.shape):
                    out = cls(ndim, None, us, ue, space, fr, q, ext, ptr=ptr)
                    out._pix = True
                    return out
                return cls._finish(ndim, _keys_from_ptr(ptr), us, ue, space, fr, q, ext,
                                   normalized=True)
            if native == "on":
                raise RuntimeError("native layer unavailable: %s" % _native.status()["reason"])
        if raw8 is not None:
            m = raw8 != 0
        flat = m.reshape(-1, W)
        pad = np.zeros((flat.shape[0], W + 2), np.int8)
        pad[:, 1:-1] = flat
        d = pad[:, 1:] - pad[:, :-1]
        # changes alternate start/end within every row (the padding closes each row)
        nz = np.flatnonzero(d)
        rs = nz[0::2] // (W + 1)
        cs = nz[0::2] % (W + 1)
        ce = nz[1::2] % (W + 1)
        keys = rs.astype(np.int64)
        return cls._finish(ndim, keys, cs.astype(np.int64) * upp, ce.astype(np.int64) * upp,
                           space, fr, q, ext, normalized=True)

    # -- views ----------------------------------------------------------------
    @property
    def nlead(self) -> int:
        return self.ndim - 1

    @property
    def keys(self) -> np.ndarray:
        """int64 row (key) of every run; derived from ``row_ptr`` on first use."""
        if self._keys is None:
            self._keys = _keys_from_ptr(self._ptr)
        return self._keys

    @property
    def row_ptr(self) -> np.ndarray:
        """CSR row index over the key space (``space.size + 1`` entries)."""
        if self._ptr is None:
            self._ptr = _ptr_from_keys(self._keys, self.space.size)
        return self._ptr

    def rows_of(self, idx) -> np.ndarray:
        """Row (key) of the runs at positions ``idx`` (without building ``keys``)."""
        if self._keys is not None:
            return self._keys[idx]
        return np.searchsorted(self._ptr, idx, side="right") - 1

    @property
    def starts(self) -> np.ndarray:
        if self._fs is None:
            self._fs = self.ustarts.astype(np.float64) * self.quantum
        return self._fs

    @property
    def ends(self) -> np.ndarray:
        if self._fe is None:
            self._fe = self.uends.astype(np.float64) * self.quantum
        return self._fe

    def __len__(self) -> int:
        return len(self.ustarts)

    def __repr__(self) -> str:
        return "RunSet(ndim=%d, runs=%d, extent=%r, quantum=%r)" % (
            self.ndim, len(self), self.extent, self.quantum)

    def rows(self) -> np.ndarray:
        """``(n, ndim-1)`` integer row coordinates of the runs."""
        return K.decode(self.keys, self.space)

    def occupied_rows(self) -> int:
        if not len(self):
            return 0
        if self._ptr is not None:
            return int(np.count_nonzero(np.diff(self._ptr)))
        return int(np.count_nonzero(np.diff(self.keys)) + 1)

    def on_pixel_boundaries(self) -> bool:
        """True when every endpoint (and the extent's last-axis bounds) is an integer.
        Cached (run sets are immutable); producers that know the answer set it."""
        if self._pix is not None:
            return self._pix
        upp = _units_per_pixel(self.quantum)
        ok = True
        if len(self.ustarts):
            # upp is a power of two: one OR over all endpoints tests every remainder at once
            bits = int(np.bitwise_or.reduce(self.ustarts)) | int(np.bitwise_or.reduce(self.uends))
            ok = (bits & (upp - 1)) == 0
        if ok and self.extent is not None:
            x0, x1 = _extent_x_units(self.extent, self.quantum)
            ok = x0 % upp == 0 and x1 % upp == 0
        self._pix = bool(ok)
        return self._pix

    def area(self) -> float:
        """Exact measure: sum of run lengths times the pitches."""
        total = int(np.sum(self.uends - self.ustarts)) if len(self) else 0
        return total * self.quantum * float(np.prod(self.frame.pitch))

    def bbox(self):
        """Tight bounding box ``((lo, hi), ...)`` in run coordinates, or None if empty."""
        if not len(self):
            return None
        lo, hi = K.bounds_of(self.keys, self.space)
        q = self.quantum
        return tuple(zip(lo, hi)) + ((float(self.ustarts.min()) * q,
                                      float(self.uends.max()) * q),)

    def equals(self, other: "RunSet") -> bool:
        """Same runs (and same frame and quantum); the extent is not compared."""
        if not isinstance(other, RunSet) or other.ndim != self.ndim:
            return False
        if other.frame != self.frame or other.quantum != self.quantum:
            return False
        if len(self) != len(other):
            return False
        if not len(self):
            return True
        if not (np.array_equal(self.ustarts, other.ustarts)
                and np.array_equal(self.uends, other.uends)):
            return False
        if self.space == other.space:
            if self._ptr is not None and other._ptr is not None:
                return np.array_equal(self._ptr, other._ptr)
            return np.array_equal(self.keys, other.keys)
        return np.array_equal(self.rows(), other.rows())

    def with_extent(self, extent) -> "RunSet":
        """Same runs under another extent (clipped to it); ``None`` drops the extent."""
        ext = _norm_extent(extent, self.ndim, self.quantum)
        return RunSet._finish(self.ndim, self.keys, self.ustarts, self.uends, self.space,
                              self.frame, self.quantum, ext, normalized=True)

    def _like(self, keys, us, ue, space, normalized=False, extent="same"):
        ext = self.extent if extent == "same" else extent
        return RunSet._finish(self.ndim, keys, us, ue, space, self.frame, self.quantum,
                              ext, normalized=normalized)

    # -- dense ----------------------------------------------------------------
    def to_dense(self, box=None, rule=None, native="auto") -> np.ndarray:
        """Paint into a boolean array covering ``box`` (default: the extent).

        Lossless only when every endpoint is on a pixel boundary; otherwise ``rule`` must
        say how to round: ``"center"`` (pixel ``c`` is set iff ``c + 0.5`` is inside a run),
        ``"any"`` (any overlap of positive length) or ``"all"`` (pixel fully covered)."""
        box = self.extent if box is None else _norm_extent(box, self.ndim, self.quantum)
        if box is None:
            raise ValueError("to_dense needs an extent or an explicit box")
        q = self.quantum
        upp = _units_per_pixel(q)
        bx0, bx1 = _extent_x_units(box, q)
        if bx0 % upp or bx1 % upp:
            raise ValueError("the box must have integer last-axis bounds for a dense array")
        lead_box = _extent_space(box)
        W = (bx1 - bx0) // upp
        shape = tuple(lead_box.shape) + (W,)
        if not len(self) or W <= 0 or lead_box.size == 0:
            return np.zeros(shape, bool)
        us, ue = self.ustarts, self.uends
        if native != "off" and self.space == lead_box:
            from . import _native
            if _native.available():
                # the native painter checks pixel alignment itself (no pass in numpy); the
                # array comes from the library's block cache (see _native.empty_bool)
                out = _native.empty_bool(shape)
                if _native.to_dense(self.row_ptr, us, ue, lead_box.size, W, upp, bx0 // upp,
                                    out.reshape(-1, W), self._pix is True) is not None:
                    return out
            elif native == "on":
                raise RuntimeError("native layer unavailable: %s" % _native.status()["reason"])
        out = np.zeros(shape, bool)
        exact = bool(np.all(us % upp == 0) and np.all(ue % upp == 0))
        if not exact:
            if rule is None:
                raise ValueError(
                    "run endpoints are not on pixel boundaries; to_dense needs an explicit "
                    "rule ('center', 'any' or 'all')")
            if rule == "center":
                half = upp // 2
                ps = -((-(us - half)) // upp)          # ceil((s - 0.5) / 1)
                pe = -((-(ue - half)) // upp)
            elif rule == "any":
                ps = us // upp
                pe = -((-ue) // upp)
            elif rule == "all":
                ps = -((-us) // upp)
                pe = ue // upp
            else:
                raise ValueError("unknown rule %r" % (rule,))
        else:
            ps, pe = us // upp, ue // upp
        ok = K.inside(self.keys, self.space, lead_box)
        keys = K.recode(self.keys[ok], self.space, lead_box)
        ps = np.clip(ps[ok] - bx0 // upp, 0, W)
        pe = np.clip(pe[ok] - bx0 // upp, 0, W)
        good = pe > ps
        keys, ps, pe = keys[good], ps[good], pe[good]
        size = lead_box.size * (W + 1)
        if exact:
            # merged runs of one row never share a start or an end: plain assignment
            acc = np.zeros(size, np.int8)
            acc[keys * (W + 1) + ps] = 1
            acc[keys * (W + 1) + pe] = -1
        else:
            # rounding may make runs overlap or touch: count them
            acc = (np.bincount(keys * (W + 1) + ps, minlength=size)
                   - np.bincount(keys * (W + 1) + pe, minlength=size)).astype(np.int32)
        acc = acc.reshape(lead_box.size, W + 1)[:, :W]
        return (np.cumsum(acc, axis=1, dtype=np.int32) > 0).reshape(shape)

    # -- other run formats ------------------------------------------------------
    @classmethod
    def from_region_tuples(cls, runs, shape, *, frame=None, quantum=None):
        """2-D ``[(row, col_start, col_end_inclusive), ...]`` (regions_setops.get_region_runs
        format) -> run set with the extent ``shape``."""
        arr = np.asarray(list(runs), np.int64).reshape(-1, 3)
        H, W = (int(v) for v in shape)
        return cls.from_rows(arr[:, 0], arr[:, 1], arr[:, 2] + 1, ndim=2,
                             extent=((0, H), (0, W)), frame=frame, quantum=quantum)

    def to_region_tuples(self):
        """Inverse of :meth:`from_region_tuples` (2-D, pixel-boundary endpoints only)."""
        if self.ndim != 2:
            raise ValueError("region tuples are 2-D")
        if not self.on_pixel_boundaries():
            raise ValueError("endpoints are not on pixel boundaries; snap first")
        upp = _units_per_pixel(self.quantum)
        rows = self.rows()[:, 0]
        return [(int(r), int(s // upp), int(e // upp) - 1)
                for r, s, e in zip(rows, self.ustarts, self.uends)]

    @classmethod
    def from_volrle(cls, rle, *, frame=None, quantum=None):
        """``volregion.VolRLE`` (3-D, half-open int runs) -> run set with its volume as extent."""
        D, H, W = (int(v) for v in rle.shape)
        rows = np.asarray(rle.rows, np.int64)
        coords = np.stack([rows // H, rows % H], axis=1)
        return cls.from_rows(coords, np.asarray(rle.starts, np.float64),
                             np.asarray(rle.ends, np.float64), ndim=3,
                             extent=((0, D), (0, H), (0, W)), frame=frame, quantum=quantum)

    def to_volrle(self):
        """Run set (3-D, pixel-boundary endpoints, extent starting at 0) -> ``VolRLE``."""
        from volregion import VolRLE
        if self.ndim != 3 or self.extent is None:
            raise ValueError("to_volrle needs a 3-D run set with an extent")
        if not self.on_pixel_boundaries():
            raise ValueError("endpoints are not on pixel boundaries; snap first")
        (z0, D), (y0, H), (x0, W) = self.extent
        if (z0, y0, x0) != (0, 0, 0):
            raise ValueError("to_volrle needs an extent starting at the origin")
        upp = _units_per_pixel(self.quantum)
        c = self.rows()
        rows = (c[:, 0] * int(H) + c[:, 1]).astype(np.int32)
        return VolRLE(rows, (self.ustarts // upp).astype(np.int32),
                      (self.uends // upp).astype(np.int32), (int(D), int(H), int(W)))

    def snap(self, rule="center") -> "RunSet":
        """Explicitly round every endpoint to pixel boundaries with ``rule`` (see to_dense)."""
        q = self.quantum
        upp = _units_per_pixel(q)
        us, ue = self.ustarts, self.uends
        if rule == "center":
            half = upp // 2
            ps, pe = -((-(us - half)) // upp), -((-(ue - half)) // upp)
        elif rule == "any":
            ps, pe = us // upp, -((-ue) // upp)
        elif rule == "all":
            ps, pe = -((-us) // upp), ue // upp
        else:
            raise ValueError("unknown rule %r" % (rule,))
        return self._like(self.keys, ps * upp, pe * upp, self.space)

    # -- set operations ---------------------------------------------------------
    def union(self, other) -> "RunSet":
        return union(self, other)

    def intersection(self, other) -> "RunSet":
        return intersection(self, other)

    def difference(self, other) -> "RunSet":
        return difference(self, other)

    def symmetric_difference(self, other) -> "RunSet":
        return symmetric_difference(self, other)

    def complement(self) -> "RunSet":
        return complement(self)

    def translate(self, offset) -> "RunSet":
        return translate(self, offset)

    __or__ = union
    __and__ = intersection
    __sub__ = difference
    __xor__ = symmetric_difference
    __invert__ = complement


# ------------------------------------------------------------------- extent helpers ---
def _units_per_pixel(q: float) -> int:
    return int(round(1.0 / q))


def _norm_extent(extent, ndim, q):
    if extent is None:
        return None
    ext = tuple(tuple(p) for p in extent)
    if len(ext) != ndim or any(len(p) != 2 for p in ext):
        raise ValueError("extent needs one (lo, hi) pair per axis (%d axes)" % ndim)
    out = []
    for i, (lo, hi) in enumerate(ext):
        if i < ndim - 1:
            if float(lo) != int(lo) or float(hi) != int(hi):
                raise ValueError("leading-axis extent bounds must be integers")
            lo, hi = int(lo), int(hi)
        else:
            lo = float(_to_units([lo], q)[0]) * q
            hi = float(_to_units([hi], q)[0]) * q
        if hi < lo:
            raise ValueError("extent bound hi < lo on axis %d" % i)
        out.append((lo, hi))
    return tuple(out)


def _extent_space(extent) -> K.KeySpace:
    lead = extent[:-1]
    return K.space_from_bounds([lo for lo, _ in lead], [hi for _, hi in lead])


def _extent_x_units(extent, q):
    lo, hi = extent[-1]
    return int(round(lo / q)), int(round(hi / q))


def _check_extents(ea, eb):
    """Both operands of a binary operation carry the same extent, or neither has one.

    A mixed pair (one extent, one none) is refused: clipping the result to the one extent
    silently maps two carriers onto one and breaks the lattice laws (absorption
    ``A & (A | B) == A`` fails when only ``B`` is bounded).  Give both the same extent
    explicitly with :meth:`RunSet.with_extent` (or drop it with ``with_extent(None)``)."""
    if (ea is None) != (eb is None):
        raise ValueError("one operand has an extent and the other has none (%r vs %r); "
                         "align them with with_extent() first" % (ea, eb))
    if ea is not None and ea != eb:
        raise ValueError("run sets have different extents: %r vs %r" % (ea, eb))


def _check_pair(a: RunSet, b: RunSet):
    if not isinstance(a, RunSet) or not isinstance(b, RunSet):
        raise TypeError("expected RunSet operands")
    if a.ndim != b.ndim:
        raise ValueError("run sets differ in ndim: %d vs %d" % (a.ndim, b.ndim))
    if a.frame != b.frame:
        raise ValueError("run sets live in different frames; map one explicitly first")
    if a.quantum != b.quantum:
        raise ValueError("run sets differ in quantum (%r vs %r)" % (a.quantum, b.quantum))
    _check_extents(a.extent, b.extent)


def _combine(a: RunSet, b: RunSet):
    if not isinstance(a, RunSet) or not isinstance(b, RunSet):
        raise TypeError("expected RunSet operands")
    if a.ndim != b.ndim:
        raise ValueError("run sets differ in ndim: %d vs %d" % (a.ndim, b.ndim))
    if a.frame != b.frame:
        raise ValueError("run sets live in different frames; map one explicitly first")
    if a.quantum != b.quantum:
        raise ValueError("run sets differ in quantum (%r vs %r)" % (a.quantum, b.quantum))
    _check_extents(a.extent, b.extent)
    ext = a.extent if a.extent is not None else b.extent
    space = K.union(a.space, b.space)
    ka = K.recode(a.keys, a.space, space)
    kb = K.recode(b.keys, b.space, space)
    return ext, space, ka, kb


# ------------------------------------------------------------------ set operations ---
def _setop(a: RunSet, b: RunSet, op: int, keep, wb: int, native="auto") -> RunSet:
    from . import _native
    if native != "off" and _native.available():
        _check_pair(a, b)
        ext = a.extent
        if ext is None:
            ext = b.extent
        if a.space == b.space:
            space, ka = a.space, None
        else:
            _, space, ka, kb = _combine(a, b)
        # sparse rows: when the key space is far larger than the runs, the C engine walks
        # only the rows that hold runs (the same result: rows never interact)
        if _sparse(space.size, len(a) + len(b)):
            ra, rb = (a.keys, b.keys) if ka is None else (ka, kb)
            occ = np.union1d(ra, rb)
            pa = _ptr_from_keys(np.searchsorted(occ, ra), len(occ))
            pb = _ptr_from_keys(np.searchsorted(occ, rb), len(occ))
            p, s, e = _native.setop(len(occ), pa, a.ustarts, a.uends, pb, b.ustarts,
                                    b.uends, op)
            return a._like(occ[_keys_from_ptr(p)], s, e, space, normalized=True,
                           extent=ext)
        # the C engine reads dense row tables over ``space``; past MAX_ROWS rows the NumPy
        # sweep (which needs none) gives the same result, unless C was asked for by name
        if K.fits(space.size) or native == "on":
            if ka is None:
                pa, pb = a.row_ptr, b.row_ptr
            else:
                pa = _ptr_from_keys(ka, space.size)
                pb = _ptr_from_keys(kb, space.size)
            p, s, e = _native.setop(space.size, pa, a.ustarts, a.uends, pb, b.ustarts,
                                    b.uends, op)
            if ext is not None and space == _extent_space(ext):
                # both operands are clipped to the same extent, so the result is too
                return RunSet(a.ndim, None, s, e, space, a.frame, a.quantum, ext, ptr=p)
            return a._like(_keys_from_ptr(p), s, e, space, normalized=True, extent=ext)
    ext, space, ka, kb = _combine(a, b)
    if native == "on":
        raise RuntimeError("native layer unavailable: %s" % _native.status()["reason"])
    k, s, e = _sweep([(ka, a.ustarts, a.uends, 1), (kb, b.ustarts, b.uends, wb)], keep)
    return a._like(k, s, e, space, normalized=True, extent=ext)


def _is_family(x) -> bool:
    return getattr(x, "sort", None) == "regionfamily"


def _family_setop(name, a, b, native, family):
    from . import family as FM
    FM.check_mode(family)
    if _is_family(a) or _is_family(b):
        return FM.setop(name, a, b, family=family, native=native)
    return None


_FAMILY_DOC = """

    Region families: a family operand raises ``TypeError`` unless ``family=`` is given --
    ``"each"`` pairs element ``i`` with element ``i`` (equal counts, else ``ValueError``)
    or broadcasts a single region to every element, and returns a family; ``"union"``
    merges each family operand first and returns one region."""


def union(a: RunSet, b: RunSet, native="auto", family=None) -> RunSet:
    """Union.  ``native``: ``"auto"`` (C merge when built), ``"off"`` (numpy) or
    ``"on"``."""
    out = _family_setop("union", a, b, native, family)
    if out is not None:
        return out
    return _setop(a, b, 0, lambda c: c > 0, 1, native)


def intersection(a: RunSet, b: RunSet, native="auto", family=None) -> RunSet:
    """Intersection (see :func:`union` for ``native``)."""
    out = _family_setop("intersection", a, b, native, family)
    if out is not None:
        return out
    return _setop(a, b, 1, lambda c: c == 2, 1, native)


def difference(a: RunSet, b: RunSet, native="auto", family=None) -> RunSet:
    """``a`` minus ``b`` (see :func:`union` for ``native``)."""
    out = _family_setop("difference", a, b, native, family)
    if out is not None:
        return out
    return _setop(a, b, 2, lambda c: c == 1, -2, native)


def symmetric_difference(a: RunSet, b: RunSet, native="auto", family=None) -> RunSet:
    """Points in exactly one of ``a`` and ``b`` (``(a - b) | (b - a)``)."""
    out = _family_setop("symmetric_difference", a, b, native, family)
    if out is not None:
        return out
    return _setop(a, b, 3, lambda c: c == 1, 1, native)


for _f in (union, intersection, difference, symmetric_difference):
    _f.__doc__ += _FAMILY_DOC


def complement(a: RunSet, family=None) -> RunSet:
    """Extent minus the set.  Raises without an extent.  A family needs ``family=``
    (``"each"``: every element's complement; ``"union"``: complement of the merge)."""
    if _is_family(a):
        from . import family as FM
        FM.check_mode(family)
        if family is None:
            FM.refuse("complement")
        if family == "each":
            return FM.complement_each(a)
        a = FM.union_all(a)
    if a.extent is None:
        raise ValueError("complement needs an extent (the run set has none)")
    return difference(RunSet.full(a.extent, frame=a.frame, quantum=a.quantum), a)


def translate(a: RunSet, offset, family=None) -> RunSet:
    """Move by ``offset`` (one value per axis, in run coordinates).

    Leading offsets must be integers (rows are a lattice).  The last-axis offset is real:
    it is rounded to the quantum lattice **once** (ties to even), so the move is rigid and
    every run keeps its length; the result is clipped to the extent.  A family needs
    ``family=`` (``"each"`` moves every element, ``"union"`` merges first)."""
    if _is_family(a):
        from . import family as FM
        FM.check_mode(family)
        if family is None:
            FM.refuse("translate")
        if family == "each":
            return FM.translate_each(a, offset)
        a = FM.union_all(a)
    off = tuple(offset)
    if len(off) != a.ndim:
        raise ValueError("offset needs %d entries" % a.ndim)
    lead = []
    for v in off[:-1]:
        if float(v) != int(v):
            raise ValueError("leading-axis offsets must be integers, got %r" % (v,))
        lead.append(int(v))
    dx = int(_to_units([off[-1]], a.quantum, "offset")[0])
    space = K.KeySpace(tuple(o + d for o, d in zip(a.space.origin, lead)), a.space.shape)
    return a._like(a.keys, a.ustarts + dx, a.uends + dx, space, normalized=True)
