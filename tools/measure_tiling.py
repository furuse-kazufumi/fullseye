# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Measure how operators behave in tiles and print their rows for ``tile_data.py``.

    python tools/measure_tiling.py NAME [NAME ...]

An operator that is not in ``tile_data.py`` is refused by ``fullseye.run_tiled``. This script measures its reach on
two image sizes, the alignment, the whole-image statistics and the work memory, compares ``run_tiled`` with
``run_pipeline`` bit for bit, and prints either the row or the reason why there is none.

A whole-image statistic can only be supplied from outside if the operator asks ``tilestat`` for it (``absmax``,
``mean``, ``histogram`` ...). If it does not, the measurement finds no finite reach.

**Read the source as well.** A filter that repeats many times has an influence that fades below rounding before a
measurement sees it: enter steps x radius then, and the measured value in ``MEASURED``. An operator that follows
connected structures (regions, geodesic paths, flooding) has no finite reach whatever the measurement says. An operator
with a periodic border at some knobs (``gaussian``, ``median``, ``mean_box`` for b > 5/6) is measured without them by hand.
"""
from __future__ import annotations

import itertools
import math
import os
import sys
import tracemalloc
import warnings

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fullseye  # noqa: E402,F401  (registers the operators)
import backend_safe as _bs  # noqa: E402
import ops as _ops  # noqa: E402
import tile_data  # noqa: E402
import tiled  # noqa: E402
import tilestat as _ts  # noqa: E402
from lazy_scipy import ndimage  # noqa: E402


class _NoComparison(BaseException):
    """The changed image takes a path the whole image did not take. (``guard`` would turn an Exception into an image.)"""


class _Record:
    """Statistics of the whole image: recorded on it, then replayed on a changed image."""

    def __init__(self, values=None):
        self.values, self.replay, self.k = [] if values is None else values, values is not None, 0
        self.running = 0

    def stat(self, kind, extra, x, reduce):
        i, self.k = self.k, self.k + 1
        if self.replay and i >= len(self.values):
            raise _NoComparison                              # a flat image can stop earlier than the changed one
        if not self.replay:
            self.values.append(float(np.mean(x)) if reduce is None else reduce(x))
        return self.values[i]

    def running_sum(self, x, size, mode):
        # The same window with every pixel summed on its own: the reach without the carried rounding.
        self.running += 1
        return ndimage.correlate1d(x, np.full(size, 1.0 / size), axis=0, mode=mode)

    def row_sum(self, x, size, mode):
        return ndimage.correlate1d(x, np.full(size, 1.0 / size), axis=1, mode=mode)


def _frozen(name, v, a, b, values=None):
    """``(result, statistics, number of running sums)`` with the whole-image statistics recorded / replayed."""
    rec = _Record(values)
    with _ts.active(rec), _bs.current_op(name), _bs.strict_mode(True), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = np.array(_ops.RT[name](v, a, b))
    return r, rec.values, rec.running


def probe_images(h: int, w: int, seed: int = 0) -> dict:
    """Images whose structure makes operators look far: noise, long thin paths, large plates, holes and dots of all
    sizes in both polarities, a flat field, a ramp, values outside [0, 1]."""
    r = np.random.default_rng(seed)
    y, x = np.mgrid[:h, :w]
    im = {"noise": r.random((h, w)),
          "smooth": np.clip(.5 + .25 * np.sin(x / 7.) * np.cos(y / 9.) + .05 * r.standard_normal((h, w)), 0, 1),
          "binary": (r.random((h, w)) > .5) * 1.0}
    snake = np.zeros((h, w))
    snake[1::4, 1:-1] = 1
    for j in range(1, h - 5, 8):
        snake[j:j + 5, -2] = 1
        snake[j + 4:j + 9, 1] = 1
    im["snake"], im["weak_snake"] = snake, .45 + .12 * snake
    im["plate"] = np.full((h, w), .1)
    im["plate"][6:-6, 6:-6] = .9
    ring = np.zeros((h, w))
    ring[3:-3, 3:-3] = 1
    ring[h // 2 - 1:h // 2 + 1, w // 2 - 1:w // 2 + 1] = 0
    im["ring"] = ring
    holes = np.zeros((h, w))
    for _ in range(h * w // 180):
        cy, cx, n = r.integers(0, h), r.integers(0, w), r.integers(1, 9)
        dy, dx = np.abs(y - cy), np.abs(x - cx)
        d = (dy + dx, np.maximum(dy, dx), np.hypot(dy, dx))[r.integers(0, 3)]
        holes[d <= n] = r.integers(0, 2)
    im["discs"] = holes
    dots = (r.random((h, w)) < .02) * 1.0
    im["dots"], im["pits"] = dots, 1 - dots
    im["lone_dot"] = np.zeros((h, w))                    # the first tiles of these two hold one value, the image two
    im["lone_dot"][-20:-7, -20:-7] = 1
    im["lone_pit"] = 1 - im["lone_dot"]
    im["flat"] = np.full((h, w), .4)
    im["ramp"] = .2 + .6 * (x + 2 * y) / (w + 2 * h)
    im["loud"] = 60 * r.random((h, w)) - 5               # outside [0, 1]: allowed, and some windows grow with it
    return im


def _spread(diff, axis, cut):
    """Distance from the changed side ``[0, cut)`` to the farthest differing row / column."""
    hit = np.nonzero(diff.any(axis=1 - axis))[0]
    return max(0, int(hit.max()) - cut + 1) if hit.size else 0


def measure_reach(name: str, a_values, b_values, size=(96, 101), seed: int = 0) -> dict:
    """Measure how far a result pixel of *name* depends on input pixels.

    For every ``a``, ``b`` and probe image, with the whole-image statistics held, three experiments report the largest
    distance at which the result changes in any bit: change one pixel (centre, near the corner); replace all pixels on
    one side of a line; cut them off, which is what a tile does and which also finds operators that depend on the
    position or on the size of the image. One pixel alone is not enough: for ``remove_small`` it shows 4, the other two
    show twice the image height.

    Returns ``reach`` (``None`` if the result has another shape), ``statistics`` (number, running sums included) and
    ``strips`` (whether there are running sums).
    """
    h, w = size
    res = dict(reach=0, statistics=0, strips=False)
    images, other = probe_images(h, w, seed), probe_images(h, w, seed + 1)
    fill = [other["noise"], other["discs"], np.zeros((h, w)), np.ones((h, w))]
    k = 0
    for a, b, v in itertools.product(a_values, b_values, images.values()):
        whole, stats, running = _frozen(name, v.copy(), a, b)
        if whole.shape != v.shape:
            return dict(res, reach=None)

        def after(changed):
            try:
                return _frozen(name, changed, a, b, stats)[0]
            except _NoComparison:
                return whole

        res["statistics"] = max(res["statistics"], len(stats) + running)
        res["strips"] |= running > 0
        edge = (1, 3, 4, 6, 8, 10, 12, 15, 18, 24)[k // 4 % 10]      # one-sided windows at the border
        for p in ((h // 2, w // 2), (edge, edge)):
            k += 1
            u, new = v.copy(), (0.0, 1.0, 0.37)[k % 3]
            u[p] = new if v[p] != new else 1.0 - v[p]
            ys, xs = np.nonzero(after(u) != whole)
            if len(ys):
                res["reach"] = max(res["reach"], int(max(abs(ys - p[0]).max(), abs(xs - p[1]).max())))
        for axis in (0, 1):
            k += 1
            cut = size[axis] // 3 // 16 * 16
            lead = (slice(0, cut), slice(None))[::1 - 2 * axis]
            rest = (slice(cut, None), slice(None))[::1 - 2 * axis]
            u = v.copy()
            u[lead] = fill[k % 4][lead]
            part = _frozen(name, v[rest].copy(), a, b, stats)[0]
            if part.shape != whole[rest].shape:
                return dict(res, reach=None)
            res["reach"] = max(res["reach"], _spread(after(u) != whole, axis, cut),
                               _spread(part != whole[rest], axis, 0))
    return res


def differing_bits(name, images, knobs, tiles, **kw):
    """The first case in which ``run_tiled`` is not ``run_pipeline`` bit for bit, or ``None``."""
    for (key, v), (a, b), tile in itertools.product(images.items(), knobs, tiles):
        want = fullseye.run_pipeline(v, name, a, b, on_error="raise")
        got = fullseye.run_tiled(v, name, a, b, tile=tile, memory_limit=2**32, **kw)
        if got.dtype != want.dtype or not np.array_equal(got, want):
            return key, a, b, tile
    return None


def _align(name, reach, knobs):
    vs = probe_images(96 + 2 * reach, 101 + 2 * reach, 5)
    for step in (1, 2, 4, 8, 16, 32):
        def same(v, a, b, c):
            whole, stats, _ = _frozen(name, v, a, b)
            part = _frozen(name, v[c:, c:].copy(), a, b, stats)[0]
            return np.array_equal(part[reach:, reach:], whole[c + reach:, c + reach:])
        if all(same(vs[key], a, b, k * step) for key in ("noise", "smooth") for a, b in knobs for k in (1, 2, 3, 5)
               if k * step <= 40):
            return step
    return None


def _work(name, knobs):
    v, most = probe_images(256, 1024, 2)["smooth"], 0
    for a, b in knobs:
        _ops.RT[name](v[:32, :32].copy(), a, b)
        tracemalloc.start()
        _ops.RT[name](v, a, b)
        most = max(most, tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    return math.ceil(most / v.size) + 8


def measure(name: str) -> tuple:
    """The row of *name* for ``tile_data.TILE_CLASSES``; raises ``ValueError`` with the reason if there is none."""
    grid = (0., .3, .5, .6, .75, 1.)
    small, large = (96, 101), (160, 163)
    first = measure_reach(name, (0., 1.), (0., .5, 1.), small)
    if first["reach"] is not None and first["reach"] > 30:
        small, large = (288, 301), (400, 403)
        first = measure_reach(name, (0., 1.), (0., .5, 1.), small)
    if first["reach"] is None:
        raise ValueError("the result has another shape than the input")
    full = measure_reach(name, grid, grid, small, seed=3)
    reach = max(first["reach"], full["reach"])
    if reach > small[0] / 2.5 or measure_reach(name, (0., 1.), (0., .5, 1.), large)["reach"] > reach:
        raise ValueError("no finite reach: %d pixels in an image of %d x %d" % ((reach,) + small))
    knobs = [(0., 0.), (1., 1.), (.5, .5), (1., .5), (.3, .7)]
    align = _align(name, reach, knobs)
    if align is None:
        raise ValueError("the result depends on the position of the tile")
    images = probe_images(131, 157, 9)
    row, old = None, tile_data.TILE_CLASSES.get(name)
    try:
        for strips in (1, 2, 3) if full["strips"] else (0,):
            row = ("two_pass" if full["statistics"] else "exact", reach, align,
                   full["statistics"], strips, 0, _work(name, knobs), tiled._module_of(name))
            tile_data.TILE_CLASSES[name] = row
            bad = differing_bits(name, images, knobs, (37, (16, 53)))
            if bad is None:
                return row
    finally:
        tile_data.TILE_CLASSES.pop(name)
        if old is not None:
            tile_data.TILE_CLASSES[name] = old
    raise ValueError("tiles differ from the whole image: %s, a=%g, b=%g, tile %s" % bad)


def main(names):
    warnings.simplefilter("ignore")
    for name in names:
        try:
            print("    %r: %r," % (name, measure(name)), flush=True)
        except Exception as e:
            print("    # %s: not in tiles: %s" % (name, e), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
