# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Binary morphology on real-endpoint runs (numpy reference), with the dense switch.

Border convention: **outside the extent is background**.  Dilation results are clipped to
the extent; erosion treats rows and x positions outside the extent (or with no runs) as
background.  Without an extent the operations are unbounded (no clipping).

Real endpoints: an element row ``(offset, [lo, hi])`` maps the half-open run ``[s, e)`` to
``[s + lo, e + hi)`` in row ``key + offset`` (dilation) and to ``[s - lo, e - hi)`` in row
``key - offset`` (erosion; empty results dropped).  Element values are rounded to the run
set's quantum lattice once.

Dense switch (H-2, first version, thresholds provisional)
---------------------------------------------------------
At the entry of every operation the path is chosen once:

* ``path="runs"`` / ``"dense"`` force a path (``"dense"`` raises if it would be lossy);
* ``path="auto"`` takes the dense path when the input has an extent, every endpoint, the
  extent and the element lie on pixel boundaries (so the switch is lossless), and the mean
  number of runs per occupied row is at least ``dense_threshold``
  (default :data:`DENSE_RUNS_PER_ROW`).

The choice and its reason are written to ``info`` (if a dict is passed) and to the
module-level record read by :func:`last_path`.  Per-tile mixing (H-3) is an extension
point: :func:`_choose_path` is the single place that decides, and a tiled engine would
plug in next to :func:`_run_dense`.
"""
from __future__ import annotations

import numpy as np

from . import _dense
from . import _keys as K
from . import _native
from .runset import (RunSet, _merge_sorted, _normalize, _sweep, _to_units, complement,
                     difference, intersection)
from .se import StructElem

#: PROVISIONAL: mean runs per occupied row at or above which ``path="auto"`` goes dense.
DENSE_RUNS_PER_ROW = 16.0

_LAST = {}


def last_path() -> dict:
    """Copy of the record of the most recent operation's path choice."""
    return dict(_LAST)


# ------------------------------------------------------------------- path choice ---
def _choose_path(A: RunSet, se: StructElem, path, threshold, op):
    threshold = DENSE_RUNS_PER_ROW if threshold is None else float(threshold)
    rows = A.occupied_rows()
    rpr = (len(A) / rows) if rows else 0.0
    lossless = (A.extent is not None and A.on_pixel_boundaries() and se.is_integer())
    rec = {"op": op, "runs": len(A), "occupied_rows": rows, "runs_per_row": rpr,
           "threshold": threshold, "lossless": lossless}
    if path not in ("auto", "runs", "dense"):
        raise ValueError("path must be 'auto', 'runs' or 'dense'")
    if path == "dense":
        if not lossless:
            raise ValueError("dense path requested but the switch would be lossy "
                             "(needs an extent and pixel-boundary endpoints and element)")
        chosen, reason = "dense", "forced"
    elif path == "runs":
        chosen, reason = "runs", "forced"
    elif A.extent is None:
        chosen, reason = "runs", "no extent (dense needs a box)"
    elif not lossless:
        chosen, reason = "runs", "not lossless: endpoints or element off pixel boundaries"
    elif rpr >= threshold:
        chosen, reason = "dense", "runs_per_row %.2f >= %.2f" % (rpr, threshold)
    else:
        chosen, reason = "runs", "runs_per_row %.2f < %.2f" % (rpr, threshold)
    rec["path"] = chosen
    rec["reason"] = reason
    return chosen, rec


def _record(rec, info, native_used=None):
    if native_used is not None:
        rec["native"] = native_used
    _LAST.clear()
    _LAST.update(rec)
    if info is not None:
        info.clear()
        info.update(rec)


def _check(A, se):
    if not isinstance(A, RunSet):
        raise TypeError("expected a RunSet")
    if not isinstance(se, StructElem):
        raise TypeError("expected a StructElem")
    if se.ndim != A.ndim:
        raise ValueError("element ndim %d != run set ndim %d" % (se.ndim, A.ndim))


# ------------------------------------------------------------------- dense engine ---
def _run_dense(A: RunSet, se: StructElem, erode: bool) -> RunSet:
    m = A.to_dense()
    out = _dense.morph(m, se, erode)
    return _from_dense_in_extent(out, A)


def _from_dense_in_extent(mask, A):
    r = RunSet.from_dense(mask, frame=A.frame, quantum=A.quantum, extent=False)
    lo = tuple(lo for lo, _ in A.extent)
    if any(lo):
        r = r.translate(lo)
    return r.with_extent(A.extent)


# -------------------------------------------------------------------- runs engine ---
class _Work:
    """Run lists in a fixed work key space grown by the element's reach, so every shift is
    key arithmetic and intermediate states are never clipped."""

    def __init__(self, A: RunSet, se: StructElem):
        lead_r, xr = se.reach()
        self.space = K.grow(A.space, lead_r, lead_r)
        self.k = K.recode(A.keys, A.space, self.space)
        self.s = A.ustarts
        self.e = A.uends
        self.q = A.quantum


def _shift(space, k, s, e, off, dx):
    return K.shift_keys(k, space, off), s + dx, e + dx


def _union2(a, b):
    k = np.concatenate([a[0], b[0]])
    s = np.concatenate([a[1], b[1]])
    e = np.concatenate([a[2], b[2]])
    return _normalize(k, s, e)


def _inter2(a, b):
    return _sweep([(a[0], a[1], a[2], 1), (b[0], b[1], b[2], 1)], lambda c: c == 2)


def _apply_factor(space, cur, f, q, erode):
    k, s, e = cur
    if f[0] == "x":
        lo, hi = _to_units([f[1], f[2]], q, "element")
        if erode:
            s2, e2 = s - lo, e - hi
            keep = e2 > s2
            return k[keep], s2[keep], e2[keep]
        return _merge_sorted(k, s + lo, e + hi)
    if f[0] == "line":
        _, vl, vx, n_lo, n_hi = f
        dx = int(_to_units([vx], q, "element")[0])
        sgn = -1 if erode else 1
        base = _shift(space, k, s, e, tuple(sgn * n_lo * c for c in vl), sgn * n_lo * dx)
        count = n_hi - n_lo + 1
        L = 1
        while L < count:
            step = min(L, count - L)
            sh = _shift(space, *base, tuple(sgn * step * c for c in vl), sgn * step * dx)
            base = _inter2(base, sh) if erode else _union2(base, sh)
            L += step
        return base
    _, off, lo, hi = f
    lo_u = _to_units(lo, q, "element")
    hi_u = _to_units(hi, q, "element")
    if erode:
        parts = []
        for o, a, b in zip(off, lo_u, hi_u):
            kk = K.shift_keys(k, space, -o)
            s2, e2 = s - a, e - b
            keep = e2 > s2
            parts.append((kk[keep], s2[keep], e2[keep], 1))
        m = len(parts)
        return _sweep(parts, lambda c: c == m)
    ks, ss, es = [], [], []
    for o, a, b in zip(off, lo_u, hi_u):
        ks.append(K.shift_keys(k, space, o))
        ss.append(s + a)
        es.append(e + b)
    if not ks:
        z = np.zeros(0, np.int64)
        return z, z.copy(), z.copy()
    return _normalize(np.concatenate(ks), np.concatenate(ss), np.concatenate(es))


def _run_runs(A: RunSet, se: StructElem, erode: bool) -> RunSet:
    w = _Work(A, se)
    out = None
    for term in se.terms:
        cur = (w.k, w.s, w.e)
        for f in term:
            cur = _apply_factor(w.space, cur, f, w.q, erode)
            if erode and not len(cur[0]):
                break
        if out is None:
            out = cur
        else:
            out = _inter2(out, cur) if erode else _union2(out, cur)
    k, s, e = out
    return A._like(k, s, e, w.space, normalized=True)


# ---------------------------------------------------------------------- public ops ---
def _op(A, se, erode, path, dense_threshold, native, info, name):
    _check(A, se)
    chosen, rec = _choose_path(A, se, path, dense_threshold, name)
    native_used = False
    if chosen == "dense":
        out = _run_dense(A, se, erode)
    else:
        out = None
        if native != "off":
            out = _native.try_binary(A, se, erode, require=(native == "on"))
            native_used = out is not None
        if out is None:
            out = _run_runs(A, se, erode)
    _record(rec, info, native_used)
    return out


def dilate(A, se, *, path="auto", dense_threshold=None, native="auto", info=None) -> RunSet:
    """Binary dilation (Minkowski sum) of ``A`` by ``se``; clipped to the extent."""
    return _op(A, se, False, path, dense_threshold, native, info, "dilate")


def erode(A, se, *, path="auto", dense_threshold=None, native="auto", info=None) -> RunSet:
    """Binary erosion (Minkowski difference); outside the extent is background."""
    return _op(A, se, True, path, dense_threshold, native, info, "erode")


def _pair(A, se, first_erode, path, dense_threshold, native, info, name):
    _check(A, se)
    chosen, rec = _choose_path(A, se, path, dense_threshold, name)
    sub = {}
    mid = _op(A, se, first_erode, chosen, None, native, sub, name)
    out = _op(mid, se, not first_erode, chosen, None, native, sub, name)
    _record(rec, info, sub.get("native"))
    return out


def opening(A, se, *, path="auto", dense_threshold=None, native="auto", info=None) -> RunSet:
    """Erosion then dilation (path chosen once at entry)."""
    return _pair(A, se, True, path, dense_threshold, native, info, "opening")


def closing(A, se, *, path="auto", dense_threshold=None, native="auto", info=None) -> RunSet:
    """Dilation (clipped to the extent) then erosion with background outside."""
    return _pair(A, se, False, path, dense_threshold, native, info, "closing")


def top_hat(A, se, **kw) -> RunSet:
    """White top-hat: ``A - opening(A)``."""
    info = kw.pop("info", None)
    sub = {}
    o = opening(A, se, info=sub, **kw)
    if info is not None:
        info.clear()
        info.update(sub)
    return difference(A, o)


def bottom_hat(A, se, **kw) -> RunSet:
    """Black top-hat: ``closing(A) - A``."""
    info = kw.pop("info", None)
    sub = {}
    c = closing(A, se, info=sub, **kw)
    if info is not None:
        info.clear()
        info.update(sub)
    return difference(c, A)


def hit_or_miss(A, se_hit, se_miss, **kw) -> RunSet:
    """``erode(A, hit) & erode(complement(A), miss)``; the complement is taken inside the
    extent, so the background does not continue past the extent (needs an extent)."""
    if A.extent is None:
        raise ValueError("hit_or_miss needs an extent for the background")
    return intersection(erode(A, se_hit, **kw), erode(complement(A), se_miss, **kw))
