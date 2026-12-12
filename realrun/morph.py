# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Binary morphology on real-endpoint runs, with the engine choice (dense switch).

Border convention: **outside the extent is background**.  Dilation results are clipped to
the extent; erosion treats rows and x positions outside the extent (or with no runs) as
background.  Without an extent the operations are unbounded (no clipping).

Real endpoints: an element row ``(offset, [lo, hi])`` maps the half-open run ``[s, e)`` to
``[s + lo, e + hi)`` in row ``key + offset`` (dilation) and to ``[s - lo, e - hi)`` in row
``key - offset`` (erosion; empty results dropped).  Element values are rounded to the run
set's quantum lattice once.

Engines
-------
All engines give the same result (tested against each other and a brute-force reference).

* ``runs``  -- the run lists themselves: the C run engine when the native layer is loaded,
  else the numpy run engine.  Works for every input (real endpoints, no extent).
* ``dense`` -- a pixel grid: the C bitset engine (``bits``), or for an exact digital
  disc/ball the C capped squared-distance engine (``dist``); without the native layer the
  numpy dense engine.  Needs an extent, and endpoints, extent and element on pixel
  boundaries (so that the switch is lossless).

Path choice (cost model)
------------------------
At the entry of every operation (each half of an opening / closing separately):

* ``path="runs"`` / ``"dense"`` force a path (``"dense"`` raises if it would be lossy);
* ``path="auto"``: every applicable engine gets an estimated time **including the
  conversions** (the bitset and distance engines read and write runs themselves), and the
  cheapest one runs.  Inputs of the estimate: run count, the runs left after the element's
  x reach (merged gaps for dilation, dropped short runs for erosion; from a sample of at
  most 4096 runs), work rows, bitset words, pixels and the decomposition passes.  The
  coefficients (:data:`COSTS`) were fitted on the benchmark inputs with
  ``tools/calibrate_realrun_costs.py``; on those inputs the engine picked was the fastest
  one or within x1.04 of it on average (worst case x2.0).
* ``dense_threshold=<x>`` keeps the first version's rule (dense when the runs per occupied
  row reach ``x``), for callers that want a fixed switch.

The choice, the engine and the estimates are written to ``info`` (if a dict is passed) and
to the module-level record read by :func:`last_path`.
"""
from __future__ import annotations

import math

import numpy as np

from . import _dense
from . import family as FM
from . import _keys as K
from . import _native
from .runset import (RunSet, _extent_x_units, _merge_sorted, _normalize, _sweep, _to_units,
                     _units_per_pixel, complement, difference, intersection)
from .se import StructElem

#: Legacy rule (first version): mean runs per occupied row at or above which a fixed switch
#: goes dense.  Used only when ``dense_threshold`` is passed; ``path="auto"`` uses the cost
#: model otherwise.
DENSE_RUNS_PER_ROW = 16.0

#: Cost model (fitted by ``tools/calibrate_realrun_costs.py`` on the benchmark inputs, one
#: thread; see that script for the procedure).  ``native-bits`` / ``native-dist`` /
#: ``numpy-*``: time (ns) = dot(costs, features); ``runs-vs-bits``: coefficients of
#: log(time bits / time runs) -- the run engine's time is far from linear in simple counts
#: (runs merge or vanish pass by pass), but its ratio to the bitset engine follows the run
#: density per bitset word closely.  Features: :func:`_features_from`.
COSTS = {
    "native-bits": [41600.0, 0.688, 1.03, 12.6],
    "native-dist": [97700.0, 0.0218, 0.0208, 12.6, 34.6],
    "runs-vs-bits": [-1.03, -0.39, -0.168, -0.513, 0.594, 0.0614],
    "numpy-runs": [0.0, 8.09, 37.6],
    "numpy-dense": [0.0, 1.85],
}

_LAST = {}


def last_path() -> dict:
    """Copy of the record of the most recent operation's path choice."""
    return dict(_LAST)


# ------------------------------------------------------------------ cost model ---
def _passes(count):
    return max(1, int(math.ceil(math.log2(max(count, 1)))))


def _counts(A: RunSet, se: StructElem, lossless: bool):
    """Raw work counts of an operation (inputs of the cost features)."""
    n = float(max(len(A), 1))
    nlead = A.nlead
    lead_r, xr = se.reach()
    shape = tuple(int(v) for v in A.space.shape)
    wrows = 1.0
    for s_, p_ in zip(shape, lead_r):
        wrows *= s_ + 2 * int(math.ceil(p_))
    _, stats = _native.program(se, A.quantum, nlead)
    ru_x = ru_line = ru_row = 0.0
    bit_units = 0.0
    for st in stats:
        if st["x"]:
            ru_x += 1.0
        for cnt in st["lines"]:
            ru_line += _passes(cnt)
            bit_units += _passes(cnt)
        for m, nv in st["rows"]:
            ru_row += m * (1.0 + 0.25 * math.log2(max(m, 2)))
            bit_units += m / 4.0 + nv * _passes(2 * xr + 1)
        bit_units += 1.0            # pack / accumulate
    c = {"n": n, "nlead": nlead, "wrows": wrows, "ru_x": ru_x, "ru_line": ru_line,
         "ru_row": ru_row, "bit_units": bit_units, "lossless": bool(lossless)}
    # runs left after the x reach: dilation merges runs whose gap is at most 2 xr, erosion
    # drops runs no longer than 2 xr; estimated on a sample of at most 8 x 512 runs
    c["n_dil"], c["n_ero"] = _survivors(A, 2.0 * float(xr) * _units_per_pixel(A.quantum))
    if lossless and A.extent is not None:
        upp = _units_per_pixel(A.quantum)
        x0, x1 = _extent_x_units(A.extent, A.quantum)
        W = (x1 - x0) // upp
        npx = float(W)
        for s_ in shape:
            npx *= s_
        c["npx"] = npx
        c["nw"] = float((W + 2 * int(math.ceil(xr)) + 63) // 64 + 1)
        r2 = _native.sphere_r2(se)
        if r2 is not None and nlead <= 2:
            c["R"] = float(math.isqrt(r2))
    return c


def _survivors(A: RunSet, width_units: float, chunks=8, size=512):
    n = len(A)
    if n == 0:
        return 1.0, 1.0
    if n <= chunks * size:
        idx = np.arange(n)
    else:
        starts = np.linspace(0, n - size, chunks).astype(np.int64)
        idx = (starts[:, None] + np.arange(size)[None, :]).ravel()
    k = A.rows_of(idx)
    s = A.ustarts[idx]
    e = A.uends[idx]
    same = (k[1:] == k[:-1]) & (idx[1:] == idx[:-1] + 1)
    merged = np.count_nonzero(same & (s[1:] - e[:-1] <= width_units))
    keep_d = 1.0 - merged / float(len(idx))
    keep_e = np.count_nonzero(e - s > width_units) / float(len(idx))
    return max(n * keep_d, 1.0), max(n * keep_e, 1.0)


def _features_from(c, erode, native_ok):
    """Cost features from :func:`_counts`: one vector per entry of :data:`COSTS` that
    applies (see there)."""
    n, wrows = c["n"], c["wrows"]
    ru = max(c["ru_x"] + c["ru_line"] + c["ru_row"], 1.0)
    if erode:
        n2 = c["n_ero"]
    else:
        n2 = c["n_dil"]
    f = {}
    if "npx" not in c:
        if not native_ok:
            f["numpy-runs"] = [1.0, n, n2 * ru]
        return f
    npx = c["npx"]
    if native_ok:
        words = wrows * c["nw"]
        f["native-bits"] = [1.0, words * (c["bit_units"] + 2.0), n, n2]
        # erosion: the run engine only carries the runs that survive, the bitset engine
        # still sweeps every word -- an indicator and the survivor share of the input
        e = 1.0 if erode else 0.0
        f["runs-vs-bits"] = [1.0, math.log(n2 / words + 0.003), math.log(n / words + 0.003),
                             math.log(ru / (c["bit_units"] + 2.0)),
                             e, e * math.log(c["n_ero"] / n)]
        if "R" in c:
            f["native-dist"] = [1.0, npx, npx * c["nlead"] * (2 * c["R"] + 1), n, n2]
    else:
        f["numpy-runs"] = [1.0, n, n2 * ru]
        f["numpy-dense"] = [1.0, npx * (ru + 4.0)]
    return f


def _features(A: RunSet, se: StructElem, lossless: bool, native_ok: bool, erode=False):
    """Work counts per applicable engine (see :data:`COSTS`)."""
    return _features_from(_counts(A, se, lossless), erode, native_ok)


def _estimate_from(feats):
    """Estimated time (ns) per engine from :func:`_features_from`."""
    out = {}
    for eng, fv in feats.items():
        if eng == "runs-vs-bits":
            continue
        out[eng] = float(sum(c * v for c, v in zip(COSTS[eng], fv)))
    if "runs-vs-bits" in feats:
        lr = sum(c * v for c, v in zip(COSTS["runs-vs-bits"], feats["runs-vs-bits"]))
        out["native-runs"] = out["native-bits"] / math.exp(lr)
    return out


def _estimate(A: RunSet, se: StructElem, lossless: bool, native_ok: bool, erode=False):
    """Estimated cost (ns) per applicable engine."""
    return _estimate_from(_features(A, se, lossless, native_ok, erode))


# ------------------------------------------------------------------- path choice ---
def _choose_path(A: RunSet, se: StructElem, path, threshold, op, native, erode=False):
    lossless = (A.extent is not None and se.is_integer() and A.on_pixel_boundaries())
    native_ok = native != "off" and _native.available() and 1 <= A.nlead <= 8
    if native == "on" and not native_ok:
        raise RuntimeError("native layer unavailable: %s" % _native.status()["reason"])
    rec = {"op": op, "runs": len(A), "threshold": threshold, "lossless": lossless}
    if path not in ("auto", "runs", "dense"):
        raise ValueError("path must be 'auto', 'runs' or 'dense'")
    est = None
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
    elif threshold is not None:
        threshold = float(threshold)
        rows = A.occupied_rows()
        rpr = (len(A) / rows) if rows else 0.0
        rec["occupied_rows"] = rows
        rec["runs_per_row"] = rpr
        if rpr >= threshold:
            chosen, reason = "dense", "runs_per_row %.2f >= %.2f" % (rpr, threshold)
        else:
            chosen, reason = "runs", "runs_per_row %.2f < %.2f" % (rpr, threshold)
    else:
        est = _estimate(A, se, lossless, native_ok, erode)
        best = min(est, key=est.get)
        if best.endswith("-runs"):
            chosen = "runs"
        else:
            chosen = "dense"
        reason = "cost model: %s" % ", ".join("%s %.3f ms" % (k, v / 1e6)
                                              for k, v in sorted(est.items()))
    engine = _engine_for(chosen, A, se, native_ok, est, erode)
    rec["path"] = chosen
    rec["engine"] = engine
    rec["reason"] = reason
    if est is not None:
        rec["estimates_ms"] = {k: v / 1e6 for k, v in est.items()}
    return chosen, engine, rec


def _engine_for(chosen, A, se, native_ok, est, erode=False):
    """Concrete engine name: native-runs / native-bits / native-dist / numpy-runs /
    numpy-dense."""
    if chosen == "runs":
        if native_ok:
            return "native-runs"
        return "numpy-runs"
    if not native_ok:
        return "numpy-dense"
    if est is None:
        est = _estimate(A, se, True, True, erode)
    if est.get("native-dist", float("inf")) <= est.get("native-bits", float("inf")):
        return "native-dist"
    return "native-bits"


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
def _run_dense(A: RunSet, se: StructElem, erode: bool, native="auto") -> RunSet:
    m = A.to_dense(native=native)
    out = _dense.morph(m, se, erode)
    return _from_dense_in_extent(out, A, native)


def _from_dense_in_extent(mask, A, native="auto"):
    r = RunSet.from_dense(mask, frame=A.frame, quantum=A.quantum, extent=False, native=native)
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
_NATIVE_ENGINE = {"native-runs": _native.ENGINE_RUNS, "native-bits": _native.ENGINE_BITS,
                  "native-dist": _native.ENGINE_DIST}


def _apply(A, se, erode, engine, native):
    out, used = _apply0(A, se, erode, engine, native)
    if A._pix and se.is_integer() and (A.extent is None or out.extent == A.extent):
        out._pix = True      # integer moves of pixel-aligned runs stay aligned
    return out, used


def _apply0(A, se, erode, engine, native):
    if engine in _NATIVE_ENGINE:
        out = _native.morph(A, se, erode, _NATIVE_ENGINE[engine])
        if out is not None:
            return out, True
        if native == "on":
            raise RuntimeError("native engine %s failed" % engine)
        engine = "numpy-runs"
    if engine == "numpy-dense":
        return _run_dense(A, se, erode, native), False
    return _run_runs(A, se, erode), False


def _family(A, family, name):
    """Family dispatch: ``(A, each)`` -- ``A`` merged for ``family="union"``, ``each`` True
    when the operation runs element-wise."""
    FM.check_mode(family)
    if not FM.is_family(A):
        return A, False
    if family is None:
        FM.refuse(name)
    if family == "union":
        return FM.union_all(A), False
    return A, True


def _op(A, se, erode, path, dense_threshold, native, info, name, family=None):
    A, each = _family(A, family, name)
    if each:
        return FM.morph_each(A, se, ("erode" if erode else "dilate",), path=path,
                             dense_threshold=dense_threshold, native=native, info=info)
    _check(A, se)
    chosen, engine, rec = _choose_path(A, se, path, dense_threshold, name, native, erode)
    out, used = _apply(A, se, erode, engine, native)
    _record(rec, info, used)
    return out


_FAMILY_DOC = """

    Region families: ``family="each"`` applies the operation to every element in one
    batch (a family of the same count and order; elements may come to overlap),
    ``family="union"`` merges the elements first (one region).  A family without
    ``family=`` raises ``TypeError``."""


def dilate(A, se, *, path="auto", dense_threshold=None, native="auto", info=None,
           family=None) -> RunSet:
    """Binary dilation (Minkowski sum) of ``A`` by ``se``; clipped to the extent."""
    return _op(A, se, False, path, dense_threshold, native, info, "dilate", family)


def erode(A, se, *, path="auto", dense_threshold=None, native="auto", info=None,
          family=None) -> RunSet:
    """Binary erosion (Minkowski difference); outside the extent is background."""
    return _op(A, se, True, path, dense_threshold, native, info, "erode", family)


def _pair(A, se, first_erode, path, dense_threshold, native, info, name, family=None):
    A, each = _family(A, family, name)
    if each:
        seq = ("erode", "dilate") if first_erode else ("dilate", "erode")
        return FM.morph_each(A, se, seq, path=path, dense_threshold=dense_threshold,
                             native=native, info=info)
    _check(A, se)
    # each half is chosen on its own input (the intermediate result can be far sparser)
    chosen, engine, rec = _choose_path(A, se, path, dense_threshold, name, native,
                                       first_erode)
    mid, u1 = _apply(A, se, first_erode, engine, native)
    chosen2, engine2, rec2 = _choose_path(mid, se, path, dense_threshold, name, native,
                                          not first_erode)
    out, u2 = _apply(mid, se, not first_erode, engine2, native)
    rec["second"] = {"path": chosen2, "engine": engine2, "reason": rec2["reason"]}
    _record(rec, info, u1 or u2)
    return out


def opening(A, se, *, path="auto", dense_threshold=None, native="auto", info=None,
            family=None) -> RunSet:
    """Erosion then dilation (each half chooses its engine on its own input)."""
    return _pair(A, se, True, path, dense_threshold, native, info, "opening", family)


def closing(A, se, *, path="auto", dense_threshold=None, native="auto", info=None,
            family=None) -> RunSet:
    """Dilation (clipped to the extent) then erosion with background outside.

    With an extent the closing is **not** extensive near the extent's edge: the erosion
    reads the outside as background, so points of ``A`` within the element's reach of the
    edge can disappear (``closing(A) == closing_unbounded(A) & erode(full, se)``).  Without
    an extent ``A`` is always contained in its closing."""
    return _pair(A, se, False, path, dense_threshold, native, info, "closing", family)


def _hat_family(A, family, name):
    A, each = _family(A, family, name)
    return A, ("each" if each else None)


def top_hat(A, se, family=None, **kw) -> RunSet:
    """White top-hat: ``A - opening(A)``."""
    A, fam = _hat_family(A, family, "top_hat")
    info = kw.pop("info", None)
    sub = {}
    o = opening(A, se, info=sub, family=fam, **kw)
    if info is not None:
        info.clear()
        info.update(sub)
    return difference(A, o, family=fam)


def bottom_hat(A, se, family=None, **kw) -> RunSet:
    """Black top-hat: ``closing(A) - A`` (near the extent's edge the closing need not
    contain ``A``, see :func:`closing`)."""
    A, fam = _hat_family(A, family, "bottom_hat")
    info = kw.pop("info", None)
    sub = {}
    c = closing(A, se, info=sub, family=fam, **kw)
    if info is not None:
        info.clear()
        info.update(sub)
    return difference(c, A, family=fam)


def hit_or_miss(A, se_hit, se_miss, family=None, **kw) -> RunSet:
    """``erode(A, hit) & erode(complement(A), miss)``; the complement is taken inside the
    extent, so the background does not continue past the extent (needs an extent)."""
    A, fam = _hat_family(A, family, "hit_or_miss")
    if A.extent is None:
        raise ValueError("hit_or_miss needs an extent for the background")
    return intersection(erode(A, se_hit, family=fam, **kw),
                        erode(complement(A, family=fam), se_miss, family=fam, **kw),
                        family=fam)


for _f in (dilate, erode, opening, closing, top_hat, bottom_hat, hit_or_miss):
    _f.__doc__ += _FAMILY_DOC
