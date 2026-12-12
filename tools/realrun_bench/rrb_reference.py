# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Dense numpy reference of every bench operation (numpy only).

Semantics (the contract every implementation is checked against):

* binary: outside the array is background.  Dilation ``out[x] = any(A[x - b], b in B)``,
  erosion ``out[x] = all(A[x + b], b in B)`` (a point whose window leaves the array is
  removed), both on the array box; ``open = dilate(erode(A))``, ``close = erode(dilate(A))``
  with the intermediate clipped to the array.  Every bench element is symmetric.
* set operations: element-wise or / and / and-not.
* conversions: dense <-> runs, lossless.
* grey: values float32, a Domain mask, box of half-width r on every axis.  On the Domain,
  ``out = max`` (dilate) / ``min`` (erode) of the values over the window intersected with
  the Domain; outside the Domain the input value is kept.  Compared as float64.
"""
from __future__ import annotations

import numpy as np

import rrb_cases as C


def _slices(off, shape):
    """(dst, src) slices for ``dst[x] = src[x - off]`` without wrap; None if empty."""
    dst, src = [], []
    for d, n in zip(off, shape):
        d = int(d)
        if abs(d) >= n:
            return None
        dst.append(slice(max(0, d), n - max(0, -d)))
        src.append(slice(max(0, -d), n - max(0, d)))
    return tuple(dst), tuple(src)


def _xwin(m, lo, hi, erode):
    """Last axis.  Dilation: any(m[x-hi .. x-lo]).  Erosion: all(m[x+lo .. x+hi])."""
    W = m.shape[-1]
    cs = np.zeros(m.shape[:-1] + (W + 1,), np.int32)
    np.cumsum(m, axis=-1, out=cs[..., 1:])
    x = np.arange(W)
    if erode:
        a = np.clip(x + lo, 0, W)
        b = np.clip(x + hi + 1, 0, W)
        return (cs[..., b] - cs[..., a]) == (hi - lo + 1)
    a = np.clip(x - hi, 0, W)
    b = np.clip(x - lo + 1, 0, W)
    return (cs[..., b] - cs[..., a]) > 0


def _axis_window(m, ax, r, erode):
    """Window [-r, r] along axis ``ax`` (box factor)."""
    mm = np.moveaxis(m, ax, -1)
    return np.moveaxis(_xwin(mm, -r, r, erode), -1, ax)


def binary(m, kind, r, erode):
    m = np.asarray(m, bool)
    if kind == "box":
        out = m
        for ax in range(m.ndim):
            out = _axis_window(out, ax, r, erode)
        return np.ascontiguousarray(out)
    fp = C.footprint(kind, m.ndim, r)
    rows = C.footprint_rows(fp)
    cache = {}
    if erode:
        out = np.ones(m.shape, bool)
    else:
        out = np.zeros(m.shape, bool)
    for off, lo, hi in rows:
        x = cache.get((lo, hi))
        if x is None:
            x = cache[(lo, hi)] = _xwin(m, lo, hi, erode)
        full = tuple(off) + (0,)
        if erode:
            # out[p] &= x[p + off]; where p + off leaves the array -> False
            sl = _slices(tuple(-v for v in full), m.shape)
            if sl is None:
                out[...] = False
                break
            dst, src = sl
            keep = np.zeros(m.shape, bool)
            keep[dst] = x[src]
            out &= keep
        else:
            sl = _slices(full, m.shape)
            if sl is None:
                continue
            dst, src = sl
            np.logical_or(out[dst], x[src], out=out[dst])
    return out


def binary_op(m, op, kind, r):
    if op == "dilate":
        return binary(m, kind, r, False)
    if op == "erode":
        return binary(m, kind, r, True)
    if op == "open":
        return binary(binary(m, kind, r, True), kind, r, False)
    if op == "close":
        return binary(binary(m, kind, r, False), kind, r, True)
    raise ValueError(op)


def setop(a, b, op):
    if op == "union":
        return a | b
    if op == "intersection":
        return a & b
    if op == "difference":
        return a & ~b
    raise ValueError(op)


def grey(values, dmask, r, erode):
    """Whole-array van Herk / Gil-Werman per axis, -inf (+inf) outside the Domain."""
    if erode:
        return -grey(-np.asarray(values, np.float64), dmask, r, False)
    v = np.where(dmask, np.asarray(values, np.float64), -np.inf)
    for ax in range(v.ndim - 1, -1, -1):
        k = 2 * r + 1
        a = np.moveaxis(v, ax, -1)
        n = a.shape[-1]
        nb = -(-(n + 2 * r) // k)
        buf = np.full(a.shape[:-1] + (nb * k + k,), -np.inf)
        buf[..., r:r + n] = a
        blk = buf[..., :nb * k].reshape(a.shape[:-1] + (nb, k))
        g = np.maximum.accumulate(blk, axis=-1).reshape(a.shape[:-1] + (nb * k,))
        h = np.maximum.accumulate(blk[..., ::-1], axis=-1)[..., ::-1].reshape(g.shape)
        g = np.concatenate([g, np.full(a.shape[:-1] + (k,), -np.inf)], axis=-1)
        v = np.moveaxis(np.maximum(h[..., :n], g[..., k - 1:k - 1 + n]), -1, ax)
    return np.where(dmask, v, np.asarray(values, np.float64))
