# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Whole-image statistics that a tiled run can supply from outside.

An operator such as ``sobel_mag`` is a finite-reach filter followed by a division by
the maximum *of the whole image*.  Run on a tile it divides by the maximum of the tile
and is silently wrong.  The operators therefore ask this module for such statistics.

* Outside a tiled run (no context on this thread, the normal case) every function here
  evaluates exactly the NumPy / SciPy expression the operator used before.
* Inside :func:`tiled.run_tiled` a context is active.  A statistic that is not known yet
  is reduced over the *core* of the tile (never the overlap, which would count pixels
  twice and includes invalid border values) and :class:`Collected` ends the tile early.
  Once all tiles are reduced, the next pass gets the whole-image value and goes on.

The number of passes is therefore 1 + the number of statistics on the path, and an
operator needs no second implementation for the tiled case.
"""
from __future__ import annotations

import threading

import numpy as np
from lazy_scipy import ndimage

__all__ = ["absmax", "amax", "ptp", "minmax", "nanminmax", "mean", "std", "histogram", "histogram_threshold", "in_tile",
           "uniform_filter"]

_TL = threading.local()


class Collected(BaseException):
    """Ends a tile in a statistics pass.

    A ``BaseException`` on purpose: ``backend_safe.guard`` turns every ``Exception`` into
    a fallback image, and this one must reach the tile engine.
    """

    def __init__(self, signature, partial):
        super().__init__(signature)
        self.signature, self.partial = signature, partial


def _ctx():
    return getattr(_TL, "ctx", None)


def in_tile() -> bool:
    """True while a tiled run executes an operator on this thread."""
    return _ctx() is not None


class active:
    """``with active(ctx):`` installs a tile context on this thread only."""

    def __init__(self, ctx):
        self.ctx = ctx

    def __enter__(self):
        self.prev = _ctx()
        _TL.ctx = self.ctx
        return self.ctx

    def __exit__(self, *exc):
        _TL.ctx = self.prev
        return False


def _like(x, *values):
    """Numbers in the decimal type of *x*, in which NumPy computes when it has the whole image."""
    kind = np.asarray(x).dtype
    return tuple(kind.type(v) for v in values) if kind.kind == "f" else values


def absmax(x) -> float:
    """``float(np.max(np.abs(x)))`` of the whole image."""
    c = _ctx()
    if c is None:
        return float(np.max(np.abs(x)))
    return c.stat("max", (), x, lambda core: float(np.max(np.abs(core))))


def amax(x) -> float:
    """``float(np.max(x))`` of the whole image."""
    c = _ctx()
    if c is None:
        return float(np.max(x))
    return c.stat("max", (), x, lambda core: float(np.max(core)))


def minmax(x) -> tuple:
    """``(float(x.min()), float(x.max()))`` of the whole image."""
    c = _ctx()
    if c is None:
        return float(x.min()), float(x.max())
    return c.stat("minmax", (), x, lambda core: (float(core.min()), float(core.max())))


def nanminmax(x) -> tuple:
    """``(float(np.nanmin(x)), float(np.nanmax(x)))`` of the whole image."""
    if _ctx() is None:
        return float(np.nanmin(x)), float(np.nanmax(x))
    return minmax(x)                             # a tiled run refuses NaN at the entry


def ptp(x) -> float:
    """``float(np.ptp(x))`` of the whole image."""
    if _ctx() is None:
        return float(np.ptp(x))
    lo, hi = _like(x, *minmax(x))
    return float(hi - lo)


def mean(x) -> float:
    """``float(np.mean(x))`` of the whole image, including its rounding.

    ``np.mean`` adds pairwise in raster order, so sums of tiles give another last bit.
    The context stores the values and repeats the same tree of additions.
    """
    c = _ctx()
    if c is None:
        return float(np.mean(x))
    kind = np.asarray(x).dtype
    if kind.kind == "f" and kind.itemsize not in (4, 8):
        from tiled import TilingError
        raise TilingError("run_tiled: the mean of a %s image cannot be repeated in tiles bit for bit; convert the image to "
                          "float32 or float64 first" % kind)
    return c.stat("mean", ("f4" if kind == np.float32 else "f8",), x, None)


def std(x) -> float:
    """``float(np.std(x))`` of the whole image, including its rounding."""
    if _ctx() is None:
        return float(np.std(x))
    d = x - mean(x)
    return float(np.sqrt(_like(x, mean(d * d))[0]))          # the steps of ``np.std``, in its type


def histogram(x, bins: int, span):
    """``np.histogram(x, bins, span)`` of the whole image (fixed *span*: counts add up)."""
    c = _ctx()
    if c is None:
        return np.histogram(x, bins, span)
    counts = c.stat("sum", (int(bins), float(span[0]), float(span[1])), x,
                    lambda core: np.histogram(core, bins, span)[0])
    return counts, np.histogram_bin_edges(np.zeros(0, np.asarray(x).dtype), bins, span)


def histogram_threshold(method, x) -> float:
    """``method(x)`` for a scikit-image threshold that only needs the 256-bin histogram.

    *method* also accepts ``hist=(counts, centres)``; scikit-image builds the same pair from
    the image, between its minimum and maximum.
    """
    if _ctx() is None:
        return method(x)
    lo, hi = minmax(x)
    if np.asarray(x).dtype.kind in "iu":                     # there scikit-image counts every level, without 256 bins
        lo, n = int(lo), int(hi) - int(lo) + 1
        if n > 2 ** 22:
            from tiled import TilingError
            raise TilingError("run_tiled: a threshold over %d whole-number levels would need a count for each; convert the "
                              "image to float64 first" % n)
        if n > 1:
            counts = _ctx().stat("sum", ("levels", lo, n), x,
                                 lambda core: np.bincount(core.ravel().astype(np.int64) - lo, minlength=n))
            return method(hist=(counts, np.arange(lo, lo + n)))
    if lo == hi:
        return method(np.full((1, 1), lo, np.asarray(x).dtype))
    counts, edges = histogram(x, 256, _like(x, lo, hi))      # NumPy takes the limits from x, in the type of x
    return method(hist=(counts, (edges[:-1] + edges[1:]) / 2.0))


def uniform_filter(x, size=3, mode="reflect"):
    """``ndimage.uniform_filter`` whose running sum continues across tiles.

    SciPy adds the entering and subtracts the leaving sample along each line, so the last
    bits of a pixel depend on every sample before it on the line.  A tile that restarts
    the sum differs by about 1e-16, which breaks bit identity.  In a tiled run the tiles
    are full-width strips; the vertical sum starts from the state of the strip above.
    SciPy sums in float64 and stores each axis in the type of the image; so does this.
    """
    c = _ctx()
    if c is None:
        return ndimage.uniform_filter(x, size=size, mode=mode)
    sizes = tuple(int(s) for s in size) if np.iterable(size) else (int(size),) * 2
    y = np.asarray(x)
    if sizes[0] > 1:
        total = c.running_sum(y.astype(np.float64, copy=False), sizes[0], mode)
        # SciPy cuts the decimals off for yes/no as for whole numbers; NumPy would make every value above 0 a yes.
        y = total.astype(np.uint8).astype(bool) if y.dtype == bool else total.astype(y.dtype, copy=False)
    return c.row_sum(y, sizes[1], mode) if sizes[1] > 1 else y


def finite_unit_image(v):
    """Coerce input to a finite 2-D float64 image in [0,1] (fail-soft)."""
    x = np.asarray(v, np.float64)
    if x.ndim == 3:                       # accidental colour -> luma
        x = x.mean(axis=-1)
    elif x.ndim != 2:
        x = np.atleast_2d(x).astype(np.float64)
    x = np.nan_to_num(x, nan=0.0, posinf=1.0, neginf=0.0)
    return np.clip(x, 0.0, 1.0)


def resize_bilinear(x, H, W):
    """Deterministic bilinear resample of a 2-D image to exactly (H, W)."""
    x = np.asarray(x, np.float64)
    h, w = x.shape[:2]
    if h < 1 or w < 1:
        return np.zeros((H, W), np.float64)
    if (h, w) == (H, W):
        return x.copy()
    rr = np.linspace(0.0, h - 1, H)
    cc = np.linspace(0.0, w - 1, W)
    R, C = np.meshgrid(rr, cc, indexing="ij")
    out = ndimage.map_coordinates(
        x, np.vstack([R.ravel(), C.ravel()]), order=1, mode="nearest",
    )
    return out.reshape(H, W)


def divide_by_absmax(x):
    x = np.asarray(x, np.float64)
    mx = absmax(x)
    return x / mx if mx > 1e-8 else x


def clip01_finite(out, v):
    arr = np.asarray(out, np.float64)
    arr = np.nan_to_num(arr, nan=0.0, posinf=1.0, neginf=0.0)
    return np.clip(arr, 0.0, 1.0)


def forward_gradient(u):
    gx = np.zeros_like(u)
    gy = np.zeros_like(u)
    gx[:, :-1] = u[:, 1:] - u[:, :-1]
    gy[:-1, :] = u[1:, :] - u[:-1, :]
    return gx, gy
