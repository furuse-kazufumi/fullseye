# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Scan fill: polygons to runs at row centres (the core's paint entry).

Coordinates are the run set's own (before its frame): row ``k`` is the band
``k <= y < k + 1`` and holds the points of the filled polygons on its centre line
``y = k + 0.5``; ``x`` is the last axis, in the same units as run endpoints.  Each run
reaches from one crossing of the outline with the centre line to another, so its endpoints
are real (rounded once to the quantum lattice).

* ``rule``: ``"nonzero"`` (default; a point is inside when the rings wind around it a
  nonzero number of times, so an outline that overlaps itself stays filled and a hole is a
  ring of the other orientation) or ``"evenodd"`` (inside when a ray crosses the outline an
  odd number of times; any ring inside another is a hole).
* ``rounding`` of the run endpoints to the lattice: ``"nearest"`` (default, the same rule as
  everywhere else), ``"inner"`` (starts up, ends down: never more than the polygon) or
  ``"outer"`` (starts down, ends up: never less).
* An edge meets row ``k`` when ``min(y0, y1) <= k + 0.5 < max(y0, y1)``; horizontal edges
  meet none.  The crossing is ``x0 + (k + 0.5 - y0) * (x1 - x0) / (y1 - y0)`` with
  ``y0 < y1``, computed the same way in the C and numpy engines (the same result).

``info`` (a dict, if passed) gets the rule, the rounding, the crossings and the engine.
"""
from __future__ import annotations

import numpy as np

from . import _keys as K
from . import _native
from .runset import RunSet, _norm_extent

RULES = ("nonzero", "evenodd")
ROUNDINGS = ("nearest", "inner", "outer")


def _rings(rings):
    out = []
    if isinstance(rings, np.ndarray) and rings.ndim == 2:
        rings = [rings]
    for r in rings:
        a = np.asarray(r, np.float64)
        if a.ndim != 2 or a.shape[1] != 2:
            raise ValueError("a ring is an (n, 2) array of (y, x) vertices")
        if not np.all(np.isfinite(a)):
            raise ValueError("ring vertices must be finite")
        if len(a) >= 3:
            out.append(a)
    return out


def _edges(rings):
    """Non-horizontal edges as (ylo, xlo, yhi, xhi, dir) with ylo < yhi."""
    if not rings:
        z = np.zeros(0)
        return z, z, z, z, np.zeros(0, np.int64)
    a = np.concatenate(rings)
    b = np.concatenate([np.roll(r, -1, axis=0) for r in rings])
    keep = a[:, 0] != b[:, 0]
    a, b = a[keep], b[keep]
    up = a[:, 0] < b[:, 0]
    lo = np.where(up[:, None], a, b)
    hi = np.where(up[:, None], b, a)
    return lo[:, 0], lo[:, 1], hi[:, 0], hi[:, 1], np.where(up, 1, -1).astype(np.int64)


def _round(v, how):
    if how == "nearest":
        return np.rint(v)
    return np.ceil(v) if how == "up" else np.floor(v)


def _fill_numpy(edges, inv_q, rule, rounding):
    ylo, xlo, yhi, xhi, d = edges
    k0 = np.ceil(ylo - 0.5).astype(np.int64)
    k1 = np.ceil(yhi - 0.5).astype(np.int64)
    cnt = np.maximum(k1 - k0, 0)
    tot = int(cnt.sum())
    z = np.zeros(0, np.int64)
    if not tot:
        return z, z, z, 0
    e = np.repeat(np.arange(len(cnt)), cnt)
    k = k0[e] + (np.arange(tot) - np.repeat(np.cumsum(cnt) - cnt, cnt))
    yc = k.astype(np.float64) + 0.5
    x = xlo[e] + (yc - ylo[e]) * (xhi[e] - xlo[e]) / (yhi[e] - ylo[e])
    o = np.lexsort((x, k))
    k, x, w = k[o], x[o], d[e[o]]
    if rule == "nonzero":
        inside = np.cumsum(w) != 0
    else:
        # parity within the row: every row has an even number of crossings
        inside = (np.arange(tot) - np.searchsorted(k, k)) % 2 == 0
    # interval from crossing i to i + 1 of the same row, inside after crossing i
    nxt = np.arange(tot - 1)
    sel = inside[:-1] & (k[1:] == k[:-1]) & (x[1:] > x[:-1])
    i = nxt[sel]
    rows, s, en = k[i], x[i], x[i + 1]
    # merge intervals that touch (a crossing between two inside spans of one row)
    if len(rows):
        new = np.ones(len(rows), bool)
        new[1:] = (rows[1:] != rows[:-1]) | (s[1:] != en[:-1])
        st = np.flatnonzero(new)
        rows, s = rows[st], s[st]
        en = en[np.r_[st[1:] - 1, len(new) - 1]]
    lo_how = {"nearest": "nearest", "inner": "up", "outer": "down"}[rounding]
    hi_how = {"nearest": "nearest", "inner": "down", "outer": "up"}[rounding]
    us = _round(s * inv_q, lo_how)
    ue = _round(en * inv_q, hi_how)
    keep = ue > us
    return rows[keep], us[keep].astype(np.int64), ue[keep].astype(np.int64), tot


def scan_fill(rings, *, rule="nonzero", rounding="nearest", frame=None, quantum=None,
              extent=None, native="auto", info=None) -> RunSet:
    """Fill polygons (a list of rings, each an ``(n, 2)`` array of ``(y, x)`` vertices in
    the run set's coordinates, closed implicitly) into a 2-D run set by sampling every row
    at its centre line.  See the module text for the rules."""
    if rule not in RULES:
        raise ValueError("rule must be one of %s" % (RULES,))
    if rounding not in ROUNDINGS:
        raise ValueError("rounding must be one of %s" % (ROUNDINGS,))
    if native not in ("auto", "on", "off"):
        raise ValueError("native must be 'auto', 'on' or 'off'")
    empty = RunSet.empty(2, extent=extent, frame=frame, quantum=quantum)
    q = empty.quantum
    inv_q = 1.0 / q
    rr = _rings(rings)
    for r in rr:
        if np.abs(r[:, 1]).max() * inv_q >= 2.0 ** 62:
            raise OverflowError("x vertices too large for the quantum lattice")
        if np.abs(r[:, 0]).max() >= 2.0 ** 52:
            raise OverflowError("row vertices too large")
    edges = _edges(rr)
    if len(edges[0]):
        K.check_rows(int(np.ceil(edges[2].max() - 0.5)) - int(np.ceil(edges[0].min() - 0.5)))
    engine = "numpy"
    got = None
    if native != "off" and len(edges[0]):
        got = _native.scan_fill(edges, inv_q, RULES.index(rule), ROUNDINGS.index(rounding))
        if got is None and native == "on":
            raise RuntimeError("native layer unavailable: %s" % _native.status()["reason"])
        engine = "native" if got is not None else engine
    if got is None:
        got = _fill_numpy(edges, inv_q, rule, rounding)
    rows, us, ue, tot = got
    if info is not None:
        info.update(rule=rule, rounding=rounding, crossings=int(tot), engine=engine)
    if not len(rows):
        return empty
    X = RunSet.from_rows(rows, us * q, ue * q, ndim=2, frame=empty.frame, quantum=q)
    if extent is not None:
        X = X.with_extent(_norm_extent(extent, 2, q))
    return X
