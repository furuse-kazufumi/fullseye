# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Binary morphology on real-endpoint runs, with the engine choice (dense switch).

Border convention: **outside the extent is ignored** (``border="ignore"``, the default) --
the same rule as grey morphology in a Domain.  Dilation results are clipped to the extent.
Erosion at a point of the extent reads only the element positions that fall inside the
extent: a position outside counts as neither foreground nor background (equivalently, the
outside is foreground for erosion and background for dilation)::

    erode(X) = {p in E : (p + B) & E <= X} = erode_unbounded(X | (outside of E)) & E

So the erosion of the whole extent is the whole extent, the closing contains its input,
erosion is the upper adjoint of the clipped dilation inside the extent, and erosion and
dilation are dual under the complement inside the extent (with the reflected element).
Rows and x positions of the extent that hold no runs are background as usual.  Without an
extent the operations are unbounded (no clipping, no edge) and ``border`` plays no part.

``border="background"`` keeps the earlier rule (outside the extent is background: erosion
shrinks at the extent's edge and the closing need not contain its input).

Implementation of ``"ignore"``: the native engines handle the rule themselves.  The run
and bitset engines read the outside of the extent within the element's reach as foreground
inside their work grid: a run touching the extent's x edge is read as reaching past it
(nothing is copied), and whole outside rows are added only around rows where a point can
survive the element's own row and its rows along each lead axis (when the element contains
the origin; every outside row and band otherwise).  Row-set erosion skips whole outside
rows and keeps only the x window that the rest of the term reads.  The distance engine
measures no distance across the extent's edge.  The output is the extent's rows, as with
the background rule.  Without the native layer the outside within the reach is added as
foreground runs in numpy (only near the input when the element contains the origin), the
set is eroded with the background rule in the extent grown by the reach, and the result is
cut back to the extent; when the element contains the origin and no window of a point of
the input leaves the extent, both rules agree and the input is eroded as it is.  Either
way the engine is chosen on the input; the record's ``border`` says which rule ran.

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

An opening or closing whose first half takes the bitset engine runs both halves on one
bitset (no runs in between), unless the first half leaves fewer runs than bitset words.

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
from .runset import (RunSet, _extent_space, _extent_x_units, _merge_sorted, _normalize,
                     _sparse, _sweep, _to_units, _units_per_pixel, complement, difference,
                     intersection)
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
def _se_record(se):
    """The element as the run record keeps it: its form (``digital_disc``, ``polygon_disc``,
    ``digital_ball``, ``polyhedral_ball``, ``box``, ...) and parameters, so that a record
    shows whether the exact or the approximate disc/ball was used."""
    return {"name": se.name, "params": dict(se.params)}


def _choose_path(A: RunSet, se: StructElem, path, threshold, op, native, erode=False):
    lossless = (A.extent is not None and se.is_integer() and A.on_pixel_boundaries())
    lead_ok = 1 <= A.nlead <= _native.MAX_LEAD
    # the C engines read and write dense row tables over the grown key space; past
    # MAX_ROWS rows the NumPy engine (which needs none) gives the same result
    grown_shape = (np.asarray(A.space.shape, np.float64)
                   + 2 * np.abs(np.asarray(se.reach()[0], np.float64)))
    grown = float(math.prod(grown_shape))
    native_ok = (native != "off" and _native.available() and lead_ok
                 and K.fits(min(grown, 2.0 ** 62)))
    if native == "on" and not native_ok:
        if _native.available() and lead_ok:
            K.check_rows(min(grown, 2.0 ** 62), "the grown run set")
        if _native.available():
            raise ValueError("the native engines take 1 to %d leading axes" % _native.MAX_LEAD)
        raise RuntimeError("native layer unavailable: %s" % _native.status()["reason"])
    rec = {"op": op, "runs": len(A), "threshold": threshold, "lossless": lossless,
           "se": _se_record(se)}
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
    m = len(off)
    if not m:
        z = np.zeros(0, np.int64)
        return z, z.copy(), z.copy()
    # One shifted copy of the runs per element row: ``m * len(k)`` runs at once.  Past
    # WORK_RUNS the output rows are cut into key blocks, each built from the input rows that
    # reach it; the blocks share no key, so their results join in order unchanged.
    sgn = -1 if erode else 1
    deltas = [sgn * sum(int(c) * st for c, st in zip(o, space.strides)) for o in off]
    per = max(1, WORK_RUNS // m)
    if m > WORK_RUNS:
        raise MemoryError("a structuring element of %d rows needs more than WORK_RUNS=%d runs "
                          "of work memory" % (m, WORK_RUNS))
    if m * len(k) <= WORK_RUNS:
        return _rows_block(k, s, e, deltas, lo_u, hi_u, erode, 0, len(k), None, None)
    cuts = np.unique(k[per::per])
    edges = [None] + [int(c) for c in cuts] + [None]
    out = [_rows_block(k, s, e, deltas, lo_u, hi_u, erode, 0, len(k), edges[j], edges[j + 1])
           for j in range(len(edges) - 1)]
    return tuple(np.concatenate([o[i] for o in out]) for i in range(3))


#: Most runs the numpy run engine holds at once for one element factor (the shifted copies of
#: the input, one per element row).  Larger work is cut into blocks of output rows; a single
#: element of more rows than this is refused with MemoryError before any work.
WORK_RUNS = 1 << 22


def _rows_block(k, s, e, deltas, lo_u, hi_u, erode, i0, i1, ylo, yhi):
    """Output rows with keys in ``[ylo, yhi)`` (``None`` = open) of one row factor."""
    ks, ss, es = [], [], []
    for d, a, b in zip(deltas, lo_u, hi_u):
        j0 = i0 if ylo is None else int(np.searchsorted(k, ylo - d, "left"))
        j1 = i1 if yhi is None else int(np.searchsorted(k, yhi - d, "left"))
        if j1 <= j0:
            continue
        kk = k[j0:j1] + d if d else k[j0:j1]
        if erode:
            s2, e2 = s[j0:j1] - a, e[j0:j1] - b
        else:
            s2, e2 = s[j0:j1] + a, e[j0:j1] + b
        ks.append(kk)
        ss.append(s2)
        es.append(e2)
    if erode:
        if len(ks) < len(deltas):        # an element row with no input here: nothing stays
            z = np.zeros(0, np.int64)
            return z, z.copy(), z.copy()
        parts = []
        for kk, s2, e2 in zip(ks, ss, es):
            keep = e2 > s2
            parts.append((kk[keep], s2[keep], e2[keep], 1))
        m = len(parts)
        return _sweep(parts, lambda c: c == m)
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


# ------------------------------------------------------ border: outside is ignored ---
#: Border rules of erosion with an extent (see the module docstring).
BORDERS = ("ignore", "background")


def _check_border(border):
    if border not in BORDERS:
        raise ValueError("border must be 'ignore' or 'background', got %r" % (border,))


def _box_dilate(mask, r):
    """Boolean grid dilated by the box of half-widths ``r`` (one per axis), no wrap."""
    out = np.asarray(mask, bool)
    for ax, rr in enumerate(r):
        rr = int(rr)
        n = out.shape[ax]
        if rr <= 0 or n == 0:
            continue
        zshape = list(out.shape)
        zshape[ax] = rr
        f = np.concatenate([np.zeros(zshape, bool), out, np.zeros(zshape, bool)], axis=ax)
        f = np.moveaxis(f, ax, 0)
        # f[i] = any(padded[i .. i + w - 1]), w doubled up to the window 2 rr + 1
        w, L = 1, 2 * rr + 1
        while w < L:
            step = min(w, L - w)
            f[:-step] |= f[step:]
            w += step
        out = np.moveaxis(f[:n], 0, ax)
    return np.ascontiguousarray(out)


class _Pad:
    """The extent ``E`` of a run set, the extent grown by an element's reach (``outer``)
    and the rows of ``E`` inside the grown key space (``inner``)."""

    def __init__(self, A, se):
        E = A.extent
        q = A.quantum
        self.upp = _units_per_pixel(q)
        lead_r, xr = se.reach()
        self.pl = [int(v) for v in lead_r]
        self.xr = float(xr)
        self.padu = int(math.ceil(self.xr)) * self.upp
        self.x0u, self.x1u = _extent_x_units(E, q)
        self.E = E
        self.Es = A.space
        self.G = K.grow(self.Es, self.pl, self.pl)
        self.outer = tuple((lo - p, hi + p) for (lo, hi), p in zip(E[:-1], self.pl)) + \
            (((self.x0u - self.padu) * q, (self.x1u + self.padu) * q),)
        gst = self.G.strides
        idx = np.zeros((1,) * len(self.Es.shape), np.int64)
        for a, (n, p) in enumerate(zip(self.Es.shape, self.pl)):
            sh = [1] * len(self.Es.shape)
            sh[a] = int(n)
            idx = idx + ((np.arange(int(n), dtype=np.int64) + p) * gst[a]).reshape(sh)
        self.inner = idx.reshape(-1)


def _pad_outside(A, se, pd):
    """``A`` plus the outside of its extent (within the element's reach) as foreground
    runs, in the grown extent ``pd.outer``.  When the element contains the origin the
    erosion stays inside ``A``, so only the outside rows and edge bands that a point of
    ``A`` can read get runs."""
    nE = pd.Es.size
    gshape = tuple(int(n) for n in pd.G.shape)
    ptr = A.row_ptr
    cnt = np.diff(ptr)
    x0u, x1u, padu = pd.x0u, pd.x1u, pd.padu
    inside = np.zeros(pd.G.size, bool)
    inside[pd.inner] = True
    occ = cnt > 0
    first = ptr[:-1][occ]
    last = ptr[1:][occ] - 1
    s_first = A.ustarts[first]
    e_last = A.uends[last]
    if pd.contains_origin:
        xr_u = int(math.ceil(pd.xr * pd.upp))

        def near(rows):
            g = np.zeros(pd.G.size, bool)
            if rows.any():
                g[pd.inner] = rows
                g = _box_dilate(g.reshape(gshape), pd.pl).reshape(-1)
            return g

        full_rows = (near(occ) & ~inside) if any(pd.pl) else np.zeros(pd.G.size, bool)
        if padu and se.x_centred():
            return _pad_centred(A, pd, full_rows, occ, s_first, e_last, cnt)
        if padu:
            nl = np.zeros(nE, bool)
            nl[occ] = s_first < x0u + xr_u
            nr = np.zeros(nE, bool)
            nr[occ] = e_last > x1u - xr_u
            if any(pd.pl):
                band_l = near(nl)[pd.inner]
                band_r = near(nr)[pd.inner]
            else:
                band_l, band_r = nl, nr
        else:
            band_l = band_r = np.zeros(nE, bool)
    else:
        full_rows = ~inside
        band_l = band_r = np.full(nE, bool(padu))
    # the first (last) run touching the edge takes the band in; otherwise a band run
    m_l = np.zeros(nE, bool)
    m_l[occ] = s_first <= x0u
    m_l &= band_l
    m_r = np.zeros(nE, bool)
    m_r[occ] = e_last >= x1u
    m_r &= band_r
    add_l = band_l & ~m_l
    add_r = band_r & ~m_r
    gcnt = full_rows.astype(np.int64)
    gcnt[pd.inner] = cnt + add_l + add_r
    gptr = np.zeros(pd.G.size + 1, np.int64)
    np.cumsum(gcnt, out=gptr[1:])
    tot = int(gptr[-1])
    s = _native.int64_empty(tot)
    e = _native.int64_empty(tot)
    base = gptr[pd.inner]
    pos_f = gptr[:-1][full_rows]
    pos_l = base[add_l]
    pos_r = (base + add_l + cnt)[add_r]
    n = len(A)
    if tot > n:
        # the runs of A keep their order: one masked copy, then the added runs
        old = np.ones(tot, bool)
        old[pos_f] = False
        old[pos_l] = False
        old[pos_r] = False
        s[old] = A.ustarts
        e[old] = A.uends
    else:
        s[:] = A.ustarts
        e[:] = A.uends
    s[pos_f] = x0u - padu
    e[pos_f] = x1u + padu
    s[pos_l] = x0u - padu
    e[pos_l] = x0u
    s[pos_r] = x1u
    e[pos_r] = x1u + padu
    if n:
        s[base[m_l]] = x0u - padu
        e[(base + add_l + cnt - 1)[m_r]] = x1u + padu
    Y = RunSet(A.ndim, None, s, e, pd.G, A.frame, A.quantum, pd.outer, ptr=gptr)
    Y._pix = A._pix
    return Y


def _pad_centred(A, pd, full_rows, occ, s_first, e_last, cnt):
    """Padding for an element whose rows all span x = 0 (boxes, discs, balls).  A window
    that leaves the extent on the left in some row also covers the extent's first cell in
    that row; where that cell is background the window fails whatever lies outside, so the
    left band matters only in rows whose first run starts at the edge, and there it is
    joined to that run (the same on the right).  Only whole rows outside the extent are
    added: the runs of ``A`` are copied block by block."""
    x0u, x1u, padu = pd.x0u, pd.x1u, pd.padu
    gcnt = full_rows.astype(np.int64)
    gcnt[pd.inner] = cnt
    gptr = np.zeros(pd.G.size + 1, np.int64)
    np.cumsum(gcnt, out=gptr[1:])
    tot = int(gptr[-1])
    s = _native.int64_empty(tot)
    e = _native.int64_empty(tot)
    # blocks of rows in the grown space's order: runs of the extent's rows (contiguous in
    # A) and runs of whole outside rows
    rows = np.flatnonzero(gcnt)
    if len(rows):
        kind = full_rows[rows]
        cut = np.flatnonzero(kind[1:] != kind[:-1]) + 1
        b0 = np.concatenate(([0], cut))
        b1 = np.concatenate((cut, [len(rows)]))
        eidx = np.zeros(pd.G.size, np.int64)
        eidx[pd.inner] = np.arange(len(pd.inner), dtype=np.int64)
        ptr = A.row_ptr
        isf = kind[b0]
        k = int((b1 - b0)[isf].max()) if isf.any() else 0
        fs = np.full(k, x0u - padu, np.int64)
        fe = np.full(k, x1u + padu, np.int64)
        ra = ptr[eidx[rows[b0]]].tolist()
        rb = ptr[eidx[rows[b1 - 1]] + 1].tolist()
        sp, ep = [], []
        us, ue = A.ustarts, A.uends
        for f, i0, i1, a, b in zip(isf.tolist(), b0.tolist(), b1.tolist(), ra, rb):
            if f:
                sp.append(fs[:i1 - i0])
                ep.append(fe[:i1 - i0])
            else:
                sp.append(us[a:b])
                ep.append(ue[a:b])
        np.concatenate(sp, out=s)
        np.concatenate(ep, out=e)
        base = gptr[pd.inner][occ]
        s[base[s_first <= x0u]] = x0u - padu
        e[(base + cnt[occ] - 1)[e_last >= x1u]] = x1u + padu
    Y = RunSet(A.ndim, None, s, e, pd.G, A.frame, A.quantum, pd.outer, ptr=gptr)
    Y._pix = A._pix
    return Y


def _crop(out, pd):
    """Rows of the extent of ``out`` (a set over the grown space), clipped to the extent."""
    if out.space != pd.G:
        out = out.with_extent(pd.outer)
    ptr = out.row_ptr
    a = ptr[pd.inner]
    c = ptr[pd.inner + 1] - a
    tot = int(c.sum())
    if tot:
        off = np.zeros(len(c), np.int64)
        np.cumsum(c[:-1], out=off[1:])
        ri = np.repeat(a - off, c) + np.arange(tot, dtype=np.int64)
        s = np.maximum(out.ustarts[ri], pd.x0u)
        e = np.minimum(out.uends[ri], pd.x1u)
        keep = e > s
        if not keep.all():
            row = np.repeat(np.arange(len(c), dtype=np.int64), c)[keep]
            c = np.bincount(row, minlength=len(c))
            s, e = s[keep], e[keep]
    else:
        s = e = np.zeros(0, np.int64)
    ptr2 = np.zeros(len(c) + 1, np.int64)
    np.cumsum(c, out=ptr2[1:])
    R = RunSet(out.ndim, None, s, e, pd.Es, out.frame, out.quantum, pd.E, ptr=ptr2)
    R._pix = out._pix
    return R


def _inside_reach(A, se):
    """Whether every point of ``A`` keeps the element's reach box inside the extent (then
    both border rules give the same erosion, for an element containing the origin)."""
    if len(A) == 0:
        return True
    lead_r, xr = se.reach()
    ptr = A.row_ptr
    nz = np.flatnonzero(ptr[1:] != ptr[:-1])
    shape = A.space.shape
    for c, n, p in zip(np.unravel_index(nz, shape), shape, lead_r):
        p = int(p)
        if p and (int(c.min()) < p or int(c.max()) >= int(n) - p):
            return False
    x0u, x1u = _extent_x_units(A.extent, A.quantum)
    xr_u = int(math.ceil(float(xr) * _units_per_pixel(A.quantum)))
    # rows are sorted: the first and last run of each occupied row bound it
    return (int(A.ustarts[ptr[nz]].min()) >= x0u + xr_u
            and int(A.uends[ptr[nz + 1] - 1].max()) <= x1u - xr_u)


def _erosion_input(A, se, border):
    """``(Y, pad)``: the set the background-rule erosion runs on, and the crop to apply
    after it (``None`` when the erosion runs on ``A`` itself)."""
    if border == "background" or A.extent is None:
        return A, None
    if A.space != _extent_space(A.extent):
        A = A.with_extent(A.extent)
    if se.contains_origin() and _inside_reach(A, se):
        return A, None                   # no window of a point of A leaves the extent
    pd = _Pad(A, se)
    pd.contains_origin = se.contains_origin()
    if pd.Es.size == 0 or pd.x1u <= pd.x0u:
        return A, None                   # empty extent: every set is empty
    return _pad_outside(A, se, pd), pd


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


def _native_ignore(A, se, engine):
    """Erosion with the border rule ``"ignore"`` handled inside a native engine (no padding
    in numpy), or ``None`` when the native call is unavailable."""
    if A.space != _extent_space(A.extent):
        A = A.with_extent(A.extent)
    out = _native.morph(A, se, True, _NATIVE_ENGINE[engine], ignore=True)
    if out is not None and A._pix and se.is_integer():
        out._pix = True
    return out


def _squeeze_lead(A, reach):
    """``A`` with every gap of empty rows along each leading axis shortened to at most
    ``2 k + 1`` rows (``k``: the element's reach on that axis), and the maps
    ``[(old, new, k), ...]`` per axis.  Two rows that far apart never meet under the
    element, so the dilation (and the unbounded erosion) of the squeezed set is the same
    set on rows mapped one to one (:func:`_unsqueeze_lead`)."""
    R = A.rows()
    newR = np.empty_like(R)
    maps = []
    for a in range(R.shape[1]):
        k = int(reach[a])
        u = np.unique(R[:, a])
        nu = u.copy()
        if len(u) > 1:
            nu[1:] = u[0] + np.cumsum(np.minimum(np.diff(u), 2 * k + 1))
        newR[:, a] = nu[np.searchsorted(u, R[:, a])]
        maps.append((u, nu, k))
    Y = RunSet.from_rows(newR, A.starts, A.ends, ndim=A.ndim, frame=A.frame,
                         quantum=A.quantum)
    return Y, maps


def _unsqueeze_lead(Z, maps, extent):
    """Rows of a result on the squeezed set back on the original rows: a row within
    ``k`` of a squeezed occupied row keeps its offset from it (a gap of exactly
    ``2 k + 1`` rows splits evenly: the first ``k`` rows after a row follow it, the rest
    precede the next one)."""
    if not len(Z):
        return RunSet.empty(Z.ndim, extent=extent, frame=Z.frame, quantum=Z.quantum)
    C = Z.rows()
    out = np.empty_like(C)
    for a, (u, nu, k) in enumerate(maps):
        y = C[:, a]
        i = np.searchsorted(nu, y, side="right") - 1
        ic = np.clip(i, 0, len(u) - 1)
        nx = np.minimum(ic + 1, len(u) - 1)
        off = y - nu[ic]
        near = (i >= 0) & ((off <= k) | (ic == len(u) - 1))
        before = np.where(i < 0, 0, nx)
        out[:, a] = np.where(near, u[ic] + off, u[before] - (nu[before] - y))
    X = RunSet.from_rows(out, Z.starts, Z.ends, ndim=Z.ndim, frame=Z.frame,
                         quantum=Z.quantum)
    return X if extent is None else X.with_extent(extent)


def _half(A, se, erode, path, dense_threshold, native, name, border, squeeze=True):
    """One dilation or erosion with its own engine choice -> (result, record, native)."""
    # rows far apart: the engines (the C ones read row tables over the whole row box)
    # run on the set with long empty gaps shortened, and the rows are mapped back; the
    # result is the same (dilation clips to the extent afterwards; erosion needs no
    # extent, whose edge rule reads the gaps)
    if (squeeze and A.nlead and (not erode or A.extent is None)
            and _sparse(A.space.size, len(A))):
        Y, maps = _squeeze_lead(A.with_extent(None), se.reach()[0])
        out, rec, used = _half(Y, se, erode, path, dense_threshold, native, name, border,
                               squeeze=False)
        rec["rows"] = "squeezed"
        return _unsqueeze_lead(out, maps, A.extent), rec, used
    # the engine is chosen on the input itself: the few runs that the edge padding adds
    # would only blur the cost model's survivor estimate
    chosen, engine, rec = _choose_path(A, se, path, dense_threshold, name, native, erode)
    pd = None
    if erode and A.extent is not None:
        rec["border"] = border
        if border == "ignore" and engine in _NATIVE_ENGINE:
            out = _native_ignore(A, se, engine)
            if out is not None:
                return out, rec, True
            if native == "on":
                raise RuntimeError("native engine %s failed" % engine)
            engine = "numpy-runs"
    if erode:
        A, pd = _erosion_input(A, se, border)
    out, used = _apply(A, se, erode, engine, native)
    if pd is not None:
        out = _crop(out, pd)
    return out, rec, used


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


def _op(A, se, erode, path, dense_threshold, native, info, name, family=None,
        border="ignore"):
    _check_border(border)
    A, each = _family(A, family, name)
    if each:
        return FM.morph_each(A, se, ("erode" if erode else "dilate",), path=path,
                             dense_threshold=dense_threshold, native=native, info=info,
                             border=border)
    _check(A, se)
    out, rec, used = _half(A, se, erode, path, dense_threshold, native, name, border)
    _record(rec, info, used)
    return out


_FAMILY_DOC = """

    Region families: ``family="each"`` applies the operation to every element in one
    batch (a family of the same count and order; elements may come to overlap; every
    element uses the family's extent), ``family="union"`` merges the elements first (one
    region).  A family without ``family=`` raises ``TypeError``."""

_BORDER_DOC = """

    ``border``: ``"ignore"`` (default) -- element positions outside the extent are ignored
    by the erosion; ``"background"`` -- they count as background (the earlier rule).  No
    effect without an extent."""


def dilate(A, se, *, path="auto", dense_threshold=None, native="auto", info=None,
           family=None) -> RunSet:
    """Binary dilation (Minkowski sum) of ``A`` by ``se``; clipped to the extent."""
    return _op(A, se, False, path, dense_threshold, native, info, "dilate", family)


def erode(A, se, *, path="auto", dense_threshold=None, native="auto", info=None,
          family=None, border="ignore") -> RunSet:
    """Binary erosion (Minkowski difference) inside the extent: a point ``p`` stays when
    every position of ``p + se`` that lies inside the extent is in ``A``.  The whole
    extent erodes to itself."""
    return _op(A, se, True, path, dense_threshold, native, info, "erode", family, border)


def _pair_bits(A, se, first_erode, path, dense_threshold, native, info, name, border):
    """Opening / closing on the bitset of the extent in one native call (no runs between
    the halves), when the first half's choice is the bitset engine; ``None`` otherwise.
    The result is that of the two halves one by one (each clipped to the extent, the
    erosion with the same border rule).  When the first half leaves fewer runs than
    bitset words, the second half runs as usual on those runs."""
    if A.extent is None or native == "off" or not A.nlead:
        return None
    chosen, engine, rec = _choose_path(A, se, path, dense_threshold, name, native,
                                       first_erode)
    if engine != "native-bits":
        return None
    B = A if A.space == _extent_space(A.extent) else A.with_extent(A.extent)
    got = _native.morph_chain(B, se, (first_erode, not first_erode),
                              ignore=border == "ignore")
    if got is None:
        return None
    out, done = got
    if A._pix and se.is_integer():
        out._pix = True
    if done == 1:
        out, rec2, _ = _half(out, se, not first_erode, path, dense_threshold, native, name,
                             border)
        rec["second"] = {"path": rec2["path"], "engine": rec2["engine"],
                         "reason": rec2["reason"]}
    else:
        rec["second"] = {"path": rec["path"], "engine": engine, "reason": "same bitset"}
    rec["border"] = border
    _record(rec, info, True)
    return out


def _pair(A, se, first_erode, path, dense_threshold, native, info, name, family=None,
          border="ignore"):
    _check_border(border)
    A, each = _family(A, family, name)
    if each:
        seq = ("erode", "dilate") if first_erode else ("dilate", "erode")
        return FM.morph_each(A, se, seq, path=path, dense_threshold=dense_threshold,
                             native=native, info=info, border=border)
    _check(A, se)
    out = _pair_bits(A, se, first_erode, path, dense_threshold, native, info, name, border)
    if out is not None:
        return out
    # each half is chosen on its own input (the intermediate result can be far sparser)
    mid, rec, u1 = _half(A, se, first_erode, path, dense_threshold, native, name, border)
    out, rec2, u2 = _half(mid, se, not first_erode, path, dense_threshold, native, name,
                          border)
    rec["second"] = {"path": rec2["path"], "engine": rec2["engine"],
                     "reason": rec2["reason"]}
    if "border" in rec2:
        rec["border"] = rec2["border"]
    _record(rec, info, u1 or u2)
    return out


def opening(A, se, *, path="auto", dense_threshold=None, native="auto", info=None,
            family=None, border="ignore") -> RunSet:
    """Erosion then dilation (each half chooses its engine on its own input).  Idempotent,
    contained in ``A``, increasing."""
    return _pair(A, se, True, path, dense_threshold, native, info, "opening", family, border)


def closing(A, se, *, path="auto", dense_threshold=None, native="auto", info=None,
            family=None, border="ignore") -> RunSet:
    """Dilation (clipped to the extent) then erosion (outside the extent ignored).

    Idempotent, increasing and extensive: ``A`` is contained in its closing, also at the
    extent's edge.  With ``border="background"`` the erosion reads the outside as
    background and points of ``A`` within the element's reach of the edge can disappear
    (then ``closing(A) == closing_unbounded(A) & erode(full, se, border="background")``)."""
    return _pair(A, se, False, path, dense_threshold, native, info, "closing", family, border)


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
    """Black top-hat: ``closing(A) - A`` (the closing contains ``A``, so this is the set
    the closing adds)."""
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
    extent (needs an extent).

    At the extent's edge both erosions ignore the positions outside the extent (the
    default ``border="ignore"``): a pattern cut by the edge matches when its part inside
    the extent matches, so the background element is not required to find background
    beyond the edge.  With ``border="background"`` both erosions read the outside as
    background, so the foreground element fails there while the background element (an
    erosion of the complement) cannot find background beyond the edge either: no point
    whose pattern leaves the extent matches."""
    A, fam = _hat_family(A, family, "hit_or_miss")
    if A.extent is None:
        raise ValueError("hit_or_miss needs an extent for the background")
    return intersection(erode(A, se_hit, family=fam, **kw),
                        erode(complement(A, family=fam), se_miss, family=fam, **kw),
                        family=fam)


for _f in (dilate, erode, opening, closing, top_hat, bottom_hat, hit_or_miss):
    _f.__doc__ += _FAMILY_DOC
for _f in (erode, opening, closing, top_hat, bottom_hat, hit_or_miss):
    _f.__doc__ += _BORDER_DOC
