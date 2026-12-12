# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Dense numpy binary morphology with the same element decomposition (internal).

Used by the dense switch (H-2) and as an independent cross-check in the tests.
Arrays are boolean; outside the array is background.  Every routine pads by the
element's reach first, so intermediate states of a decomposition are never clipped,
and crops at the end.
"""
from __future__ import annotations

import numpy as np


def _shift(m, off):
    """Shift by integer ``off`` (one per axis); vacated cells are False."""
    out = np.zeros_like(m)
    src, dst = [], []
    for d, n in zip(off, m.shape):
        d = int(d)
        if abs(d) >= n:
            return out
        if d >= 0:
            src.append(slice(0, n - d))
            dst.append(slice(d, n))
        else:
            src.append(slice(-d, n))
            dst.append(slice(0, n + d))
    out[tuple(dst)] = m[tuple(src)]
    return out


def _x_window(m, lo, hi, erode):
    """Along the last axis: dilation -> any(m[x-hi .. x-lo]); erosion -> all(m[x+lo .. x+hi])."""
    W = m.shape[-1]
    cs = np.zeros(m.shape[:-1] + (W + 1,), np.int32)
    np.cumsum(m, axis=-1, out=cs[..., 1:])
    x = np.arange(W)
    if erode:
        a = np.clip(x + lo, 0, W)
        b = np.clip(x + hi + 1, 0, W)
        full = (x + lo >= 0) & (x + hi + 1 <= W)
        cnt = cs[..., b] - cs[..., a]
        return (cnt == (hi - lo + 1)) & full
    a = np.clip(x - hi, 0, W)
    b = np.clip(x - lo + 1, 0, W)
    return (cs[..., b] - cs[..., a]) > 0


def _line(m, vlead, vx, n_lo, n_hi, erode):
    v = tuple(vlead) + (int(vx),)
    sgn = -1 if erode else 1
    base = _shift(m, tuple(sgn * n_lo * c for c in v))
    count = n_hi - n_lo + 1
    L = 1
    while L < count:
        step = min(L, count - L)
        sh = _shift(base, tuple(sgn * step * c for c in v))
        base = (base & sh) if erode else (base | sh)
        L += step
    return base


def _rows(m, off, lo, hi, erode):
    acc = None
    for o, a, b in zip(off, lo, hi):
        x = _x_window(m, int(a), int(b), erode)
        sgn = -1 if erode else 1
        x = _shift(x, tuple(sgn * int(c) for c in o) + (0,))
        acc = x if acc is None else ((acc & x) if erode else (acc | x))
    return acc if acc is not None else np.zeros_like(m)


def morph(mask, se, erode):
    """Dilation (``erode=False``) or erosion of a boolean array by an integer element."""
    lead_r, xr = se.reach()
    pad = [(int(r), int(r)) for r in lead_r] + [(int(np.ceil(xr)),) * 2]
    m = np.pad(np.asarray(mask, bool), pad)
    out = None
    for term in se.terms:
        cur = m
        for f in term:
            if f[0] == "x":
                cur = _x_window(cur, int(f[1]), int(f[2]), erode)
            elif f[0] == "line":
                cur = _line(cur, f[1], f[2], f[3], f[4], erode)
            else:
                cur = _rows(cur, f[1], f[2], f[3], erode)
        out = cur if out is None else ((out & cur) if erode else (out | cur))
    crop = tuple(slice(a, a + n) for (a, _), n in zip(pad, np.shape(mask)))
    return out[crop]
