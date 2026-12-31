# -*- coding: utf-8 -*-
"""objruns — regions of a picture or of a volume as runs, and what can be measured on all of them at once.

The part below :mod:`objtable`. A region is a set of horizontal runs ``start .. end - 1`` on a line; all regions share four
arrays, so a million regions of one pixel are four arrays of a million numbers and not a million masks. Regions may overlap.
Every function answers for all regions in one go; there is no Python loop over regions.

Pixels are unit squares (voxels unit cubes) whose centres have whole coordinates.
"""
from __future__ import annotations

import math
from functools import cached_property
from typing import Any

import numpy as np

__all__ = ["RegionRuns", "regions_as_runs"]

#: So many pixels (or point pairs) are expanded at a time.
BUDGET = 1 << 21


def _span(first: np.ndarray, count: np.ndarray) -> np.ndarray:
    """``first[0] .. first[0] + count[0] - 1, first[1] ..`` as one array."""
    total = int(count.sum())
    if not total:
        return np.zeros(0, np.int64)
    out = np.repeat(first - (np.cumsum(count) - count), count)
    out += np.arange(total, dtype=np.int64)
    return out


def _roots(n: int, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The number of the connected group of each of *n* nodes with edges ``a[i] - b[i]``."""
    if not a.size:
        return np.arange(n)
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    return connected_components(coo_matrix((np.ones(a.size, np.int8), (a, b)), shape=(n, n)), directed=False)[1]


class RegionRuns:
    """Regions as runs, sorted by region, line and column. ``labels[i]`` is the number of region ``i`` (from 0); none is empty."""

    def __init__(self, ndim: int, shape: tuple, labels, elem, z, y, start, end):
        self.ndim, self.shape = ndim, tuple(int(v) for v in shape)
        self.labels = labels
        self.elem, self.z, self.y, self.start, self.end = elem, z, y, start, end
        self.n = int(len(labels))
        self.length = end - start
        d, h = (self.shape[0] if ndim == 3 else 1), self.shape[-2]
        self.lines = (d + 2) * (h + 2)                     # lines are numbered with a rim, so that a step never wraps
        self.step_z = h + 2
        self.first = np.searchsorted(elem, np.arange(self.n))

    def take(self, chosen: np.ndarray) -> "RegionRuns":
        """Only the regions where *chosen* (one yes/no per region) holds."""
        keep = chosen[self.elem]
        new = np.cumsum(chosen) - 1
        return RegionRuns(self.ndim, self.shape, self.labels[chosen], new[self.elem[keep]], self.z[keep], self.y[keep],
                          self.start[keep], self.end[keep])

    def total(self, values: np.ndarray) -> np.ndarray:
        """Sum of a value per run, for each region."""
        return np.bincount(self.elem, values, self.n) if self.n else np.zeros(0)

    # ---- size and place --------------------------------------------------------------------------------------- #
    @cached_property
    def area(self) -> np.ndarray:
        return self.total(self.length).astype(np.int64)

    @cached_property
    def box(self) -> dict:
        """``z0 z1 y0 y1 x0 x1``, ends excluded."""
        if not self.n:
            return {k: np.zeros(0, np.int64) for k in ("z0", "z1", "y0", "y1", "x0", "x1")}
        low, high = np.minimum.reduceat, np.maximum.reduceat
        f = self.first
        return {"z0": low(self.z, f), "z1": high(self.z, f) + 1, "y0": low(self.y, f), "y1": high(self.y, f) + 1,
                "x0": low(self.start, f), "x1": high(self.end, f)}

    @cached_property
    def centre(self) -> tuple:
        """Mean ``z, y, x`` of the pixel centres."""
        a = self.area
        return (self.total(self.z * self.length) / a, self.total(self.y * self.length) / a,
                self.total((self.start + self.end - 1) * self.length) / (2.0 * a))

    @cached_property
    def _off(self) -> tuple:
        """Per run: distance of its line from the centre, and sums of ``(x - cx) ** q`` over its pixels, q = 0 .. 3."""
        cz, cy, cx = (c[self.elem] for c in self.centre)
        n = self.length.astype(np.float64)
        u = self.start - cx
        k1, k2 = n * (n - 1) / 2, (n - 1) * n * (2 * n - 1) / 6
        return (self.z - cz, self.y - cy,
                (n, n * u + k1, n * u * u + 2 * u * k1 + k2, n * u ** 3 + 3 * u * u * k1 + 3 * u * k2 + k1 * k1))

    def moment(self, p: int, q: int) -> np.ndarray:
        """Central moment: the sum of ``(row - row_c) ** p * (col - col_c) ** q`` over the pixel centres."""
        _, dy, s = self._off
        return self.total(dy ** p * s[q])

    @cached_property
    def spread3(self) -> np.ndarray:
        """Sums of products of the ``z, y, x`` distances from the centre, ``(n, 3, 3)``."""
        dz, dy, s = self._off
        zz, yy, xx = self.total(dz * dz * s[0]), self.total(dy * dy * s[0]), self.total(s[2])
        zy, zx, yx = self.total(dz * dy * s[0]), self.total(dz * s[1]), self.total(dy * s[1])
        return np.stack([zz, zy, zx, zy, yy, yx, zx, yx, xx], 1).reshape(-1, 3, 3)

    # ---- neighbours ------------------------------------------------------------------------------------------- #
    @cached_property
    def _groups(self) -> tuple:
        """Runs of one region on one line form a group: group of each run, key of each group, its first run, its last run."""
        key = self.elem * self.lines + (self.z + 1) * self.step_z + self.y + 1
        new = np.ones(len(key), bool)
        new[1:] = key[1:] != key[:-1]
        first = np.flatnonzero(new)
        return np.cumsum(new) - 1, key[first], first, np.append(first[1:], len(key)) - 1

    def _partner(self, dz: int, dy: int) -> np.ndarray:
        """For each group the group of the same region *dz*, *dy* lines on, or -1."""
        key = self._groups[1]
        want = key + dz * self.step_z + dy
        at = np.minimum(np.searchsorted(key, want), max(len(key) - 1, 0))
        return np.where(key[at] == want, at, -1) if len(key) else at

    def pairs(self, dz: int, dy: int) -> tuple:
        """Runs ``k, m`` of one region, ``m`` *dz*, *dy* lines on, that overlap or touch at a corner."""
        name = "_pairs_%d_%d" % (dz, dy)
        if name not in self.__dict__:
            group = self._groups[0]
            there = self._partner(dz, dy)[group] if len(group) else group
            k = np.flatnonzero(there >= 0)
            wide = self.shape[-1] + 2
            base = there[k] * wide
            lo = np.searchsorted(group * wide + self.end, base + self.start[k])
            hi = np.searchsorted(group * wide + self.start, base + self.end[k], "right")
            count = np.maximum(hi - lo, 0)
            self.__dict__[name] = (np.repeat(k, count), _span(lo, count))
        return self.__dict__[name]

    def overlap(self, dz: int, dy: int, dx: int) -> tuple:
        """The pairs with their common stretch: ``k, m, low, high`` such that ``x`` in k and ``x + dx`` in m for ``low <= x < high``."""
        k, m = self.pairs(dz, dy)
        low = np.maximum(self.start[k], self.start[m] - dx)
        high = np.minimum(self.end[k], self.end[m] - dx)
        ok = high > low
        return k[ok], m[ok], low[ok], high[ok]

    def shared(self, dz: int, dy: int, dx: int) -> np.ndarray:
        """How many pixels of each region have a pixel of the same region at the offset *dz, dy, dx*."""
        if dz == 0 and dy == 0:
            if dx != 1:
                raise ValueError("shared: on the same line only the next pixel is counted")
            return self.area - np.bincount(self.elem, minlength=self.n)
        k, _, low, high = self.overlap(dz, dy, dx)
        return np.bincount(self.elem[k], high - low, self.n)

    # ---- pieces and holes ------------------------------------------------------------------------------------- #
    @property
    def _ahead(self) -> tuple:
        return ((0, 1),) if self.ndim == 2 else ((0, 1), (1, -1), (1, 0), (1, 1))

    @cached_property
    def pieces(self) -> np.ndarray:
        """Connected pieces of each region, corners count as connected (8 in the plane, 26 in space)."""
        k, m = (np.concatenate(v) for v in zip(*(self.pairs(*d) for d in self._ahead)))
        root = _roots(len(self.elem), k, m)
        _, first = np.unique(root, return_index=True)
        return np.bincount(self.elem[first], minlength=self.n)

    @cached_property
    def _enclosed(self) -> tuple:
        """The gaps between runs that belong to a hole: ``elem, z, y, start, end, hole number``."""
        group, _, gfirst, glast = self._groups
        g = np.flatnonzero(group[1:] == group[:-1]) if len(group) else np.zeros(0, np.int64)
        of, low, high = group[g], self.end[g], self.start[g + 1]
        out = np.zeros(len(g), bool)
        wide = self.shape[-1] + 2
        edges = []
        for dz, dy in (((0, 1),) if self.ndim == 2 else ((0, 1), (1, 0))):
            for sign in (1, -1):
                there = self._partner(sign * dz, sign * dy)[of] if len(g) else of
                out |= there < 0
                t = np.maximum(there, 0)
                out |= (low < self.start[gfirst[t]]) | (high > self.end[glast[t]]) if len(g) else out
                if sign > 0 and len(g):
                    k = np.flatnonzero(there >= 0)
                    base = there[k] * wide
                    lo = np.searchsorted(of * wide + high, base + low[k], "right")
                    hi = np.searchsorted(of * wide + low, base + high[k])
                    count = np.maximum(hi - lo, 0)
                    edges.append((np.repeat(k, count), _span(lo, count)))
        root = _roots(len(g), *(np.concatenate(v) for v in zip(*edges))) if edges else np.zeros(0, np.int64)
        open_ = np.zeros(len(g) + 1, bool)
        open_[root[out]] = True
        keep = ~open_[root]
        return self.elem[g][keep], self.z[g][keep], self.y[g][keep], low[keep], high[keep], root[keep]

    @cached_property
    def holes(self) -> np.ndarray:
        """Holes of each region (in space: closed cavities); a hole that opens over a corner only still counts as closed."""
        elem, *_, root = self._enclosed
        _, first = np.unique(root, return_index=True)
        return np.bincount(elem[first], minlength=self.n)

    @cached_property
    def hole_area(self) -> np.ndarray:
        elem, _, _, low, high, _ = self._enclosed
        return np.bincount(elem, high - low, self.n).astype(np.int64)

    @property
    def filled(self) -> "RegionRuns":
        """The regions without their holes."""
        whole = self._without_holes
        return self if whole is None else whole              # not kept as an attribute: a ring to itself would hold the memory

    @cached_property
    def _without_holes(self) -> "RegionRuns | None":
        elem, z, y, low, high, _ = self._enclosed
        if not len(elem):
            return None
        e, z, y = (np.concatenate(v) for v in ((self.elem, elem), (self.z, z), (self.y, y)))
        return _joined(self.ndim, self.shape, self.labels, e, z, y, np.concatenate([self.start, low]), np.concatenate([self.end, high]))

    @cached_property
    def euler3(self) -> np.ndarray:
        """Euler number of the closed voxel cubes of each region: corners - edges + faces - cubes."""
        total = -self.area.astype(np.int64)
        for sz in (0, 1):
            for sy in (0, 1):
                for sx in (0, 1):
                    if sz + sy + sx:
                        size = _union_size(self, sz, sy, sx)
                        total += size if sz + sy + sx != 2 else -size
        return total

    # ---- outline ---------------------------------------------------------------------------------------------- #
    @cached_property
    def crofton(self) -> np.ndarray:
        """Perimeter by the Crofton formula in 4 directions, the same number as ``blob_features`` gives."""
        a = 2.0 * self.area - self.shared(0, 0, 1) - self.shared(0, 1, 0)
        b = 2.0 * self.area - self.shared(0, 1, 1) - self.shared(0, 1, -1)
        return math.pi / 4 * (a + b / math.sqrt(2))

    @cached_property
    def chain_length(self) -> np.ndarray:
        """Length of the outer outline through the centres of the border pixels: 1 per straight step, sqrt(2) per diagonal one.

        Counted from the 2x2 windows of the region without its holes. With H, V, D the neighbouring pairs, Q4 the full windows
        and c the pieces, the number of windows with 3 pixels, with 2 side by side and with 2 on a diagonal follow."""
        f = self.filled
        side = f.shared(0, 0, 1) + f.shared(0, 1, 0)
        diagonal = f.shared(0, 1, 1) + f.shared(0, 1, -1)
        k, _, low, high = f.overlap(0, 1, 0)
        full = np.bincount(f.elem[k], high - low - 1, f.n)
        s = diagonal - 2 * full
        two = 2 * (f.area - f.pieces - s - full)
        three = side - 2 * full - two / 2
        return two + math.sqrt(2) * three + 2 * math.sqrt(2) * (s - three)

    @cached_property
    def hull(self) -> tuple:
        """Corners of the convex hull of the pixel centres: ``row, col`` one region after the other, going round, and the
        first corner and the number of corners of each region."""
        _, _, gfirst, glast = self._groups
        elem, row = self.elem[gfirst], self.y[gfirst]
        left, right = self.start[gfirst], self.end[glast] - 1
        ends = np.ones(len(elem), bool)
        ends[1:-1] = (elem[1:-1] != elem[:-2]) | (elem[1:-1] != elem[2:])
        a, b = _bent(elem, row, left, -1), _bent(elem, row, right, 1)
        b = b[~(ends[b] & (left[b] == right[b]))][::-1]
        e = np.concatenate([elem[a], elem[b]])
        order = np.argsort(e, kind="stable")
        e, r, c = e[order], np.concatenate([row[a], row[b]])[order], np.concatenate([left[a], right[b]])[order]
        count = np.bincount(e, minlength=self.n)
        return r, c, np.cumsum(count) - count, count

    @cached_property
    def hull_pixels(self) -> np.ndarray:
        """Pixel centres in the convex hull of the pixel centres (Pick's theorem on the whole-number corners)."""
        r, c, first, count = self.hull
        if not self.n:
            return np.zeros(0)
        nr, nc = r[_next(first, count)], c[_next(first, count)]
        twice = np.abs(np.add.reduceat(r * nc - nr * c, first))
        rim = np.add.reduceat(np.gcd(np.abs(nr - r), np.abs(nc - c)), first)
        return (twice + rim) / 2.0 + 1                     # pixels on one line: the way there and back counts it twice

    @cached_property
    def hull_area(self) -> np.ndarray:
        """Area of the convex hull of the pixel squares: that of the pixel centres, grown by half a pixel to each side."""
        r, c, first, count = self.hull
        if not self.n:
            return np.zeros(0)
        nr, nc = r[_next(first, count)], c[_next(first, count)]
        b = self.box
        return np.abs(np.add.reduceat(r * nc - nr * c, first)) / 2.0 + (b["x1"] - b["x0"]) + (b["y1"] - b["y0"]) - 1

    def corner_pairs(self):
        """All pairs of hull corners of each region in portions: ``regions, i, j, first pair of each i``."""
        r, _, first, count = self.hull
        cost = np.cumsum(count.astype(np.int64) ** 2)
        lo = 0
        while lo < self.n:
            hi = max(lo + 1, int(np.searchsorted(cost, (cost[lo - 1] if lo else 0) + BUDGET, "right")))
            n = count[lo:hi]
            i = _span(first[lo:hi], n)
            m = np.repeat(n, n)
            j = _span(np.repeat(first[lo:hi], n), m)
            yield slice(lo, hi), np.repeat(i, m), j, np.cumsum(m) - m
            lo = hi

    # ---- pixels ------------------------------------------------------------------------------------------------ #
    def portions(self, size=None):
        """Slices of regions with about :data:`BUDGET` pixels each, as ``(slice, RegionRuns)``; a larger region comes alone."""
        cost = np.cumsum(self.area if size is None else size)
        lo = 0
        while lo < self.n:
            hi = max(lo + 1, int(np.searchsorted(cost, (cost[lo - 1] if lo else 0) + BUDGET, "right")))
            yield slice(lo, hi), self.cut(lo, hi)
            lo = hi

    def cut(self, lo: int, hi: int) -> "RegionRuns":
        """The regions ``lo .. hi - 1``, their places as int64."""
        if lo == 0 and hi == self.n and self.start.dtype == np.int64:
            return self
        a, b = np.searchsorted(self.elem, (lo, hi))
        return RegionRuns(self.ndim, self.shape, self.labels[lo:hi], self.elem[a:b] - lo,
                          *(v[a:b].astype(np.int64) for v in (self.z, self.y, self.start, self.end)))

    @cached_property
    def begin(self) -> np.ndarray:
        """Place of the first pixel of each run in :attr:`pixels`."""
        return np.cumsum(self.length) - self.length

    @cached_property
    def pixels(self) -> tuple:
        """Every pixel: ``region, z, y, x``, region by region."""
        return (np.repeat(self.elem, self.length), np.repeat(self.z, self.length), np.repeat(self.y, self.length),
                _span(self.start, self.length))

    @cached_property
    def first_pixel(self) -> np.ndarray:
        return np.cumsum(self.area) - self.area

    @cached_property
    def rim(self) -> np.ndarray:
        """Yes for each pixel with one of its 4 neighbours outside its region (in the plane)."""
        size = int(self.length.sum())
        inner = np.ones(size, bool)
        inner[self.begin] = False
        inner[self.begin + self.length - 1] = False
        k, m, low, high = self.overlap(0, 1, 0)
        for run in (k, m):
            steps = np.zeros(size + 1, np.int32)
            at = self.begin[run] - self.start[run]
            np.add.at(steps, at + low, 1)
            np.add.at(steps, at + high, -1)
            inner &= np.cumsum(steps[:-1]) > 0
        return ~inner

    def neighbours(self, dy: int, dx: int) -> tuple:
        """Places in :attr:`pixels` of each pixel and of its neighbour at *dy, dx* in the same region (in the plane, or in a slice)."""
        if dy == 0:
            a = _span(self.begin, self.length - 1)
            return a, a + 1
        k, m, low, high = self.overlap(0, dy, dx)
        return (_span(self.begin[k] + low - self.start[k], high - low),
                _span(self.begin[m] + low + dx - self.start[m], high - low))

    def depth(self) -> np.ndarray:
        """Distance from the centre of each pixel to the nearest pixel centre outside its region."""
        from scipy.ndimage import distance_transform_edt
        b = self.box
        h, w = b["y1"] - b["y0"] + 2, b["x1"] - b["x0"] + 2
        e, _, y, x = self.pixels
        out = np.ones(len(e))
        # Cells of similar size stand on shelves in one picture, so that one transform serves many regions.
        order = np.lexsort((w, h))
        cost = np.cumsum((h * w)[order])
        lo = 0
        while lo < self.n:
            hi = max(lo + 1, int(np.searchsorted(cost, (cost[lo - 1] if lo else 0) + BUDGET, "right")))
            some = order[lo:hi]
            wide = max(int(w[some].max()), int(math.isqrt(int(cost[hi - 1] - (cost[lo - 1] if lo else 0)))) + 1)
            top, left = _shelves(h[some], w[some], wide)
            place = np.full(self.n, -1)
            place[some] = np.arange(len(some))
            mine = place[e]
            here = mine >= 0
            mine = mine[here]
            r = y[here] - b["y0"][e[here]] + 1 + top[mine]
            c = x[here] - b["x0"][e[here]] + 1 + left[mine]
            sheet = np.zeros((int((top + h[some]).max()), wide), bool)
            sheet[r, c] = True
            out[here] = distance_transform_edt(sheet)[r, c]
            lo = hi
        return out


def _shelves(h: np.ndarray, w: np.ndarray, wide: int) -> tuple:
    """Top left corners that put cells of heights *h* (rising) and widths *w* on shelves of width *wide*."""
    right = np.cumsum(w)
    top, left = np.zeros(len(h), np.int64), np.zeros(len(h), np.int64)
    lo, y = 0, 0
    while lo < len(h):
        before = int(right[lo - 1]) if lo else 0
        hi = max(lo + 1, int(np.searchsorted(right, before + wide, "right")))
        top[lo:hi], left[lo:hi] = y, right[lo:hi] - w[lo:hi] - before
        y += int(h[lo:hi].max())
        lo = hi
    return top, left


def _next(first: np.ndarray, count: np.ndarray) -> np.ndarray:
    """Index of the following corner, going round inside each region."""
    out = np.arange(1, int(count.sum()) + 1)
    out[first + count - 1] = first
    return out


def _bent(elem, row, col, sign) -> np.ndarray:
    """Indices of the points of each region that are corners of its hull on one side (*sign* -1 left, 1 right).

    A point on or inside the line between two others is no corner whatever else happens, so all of them go at once."""
    keep = np.arange(len(elem))
    while len(keep) > 2:
        p, i, n = keep[:-2], keep[1:-1], keep[2:]
        same = (elem[p] == elem[i]) & (elem[n] == elem[i])
        bulge = (col[i] - col[p]) * (row[n] - row[p]) - (col[n] - col[p]) * (row[i] - row[p])
        gone = same & (sign * bulge <= 0)
        if not gone.any():
            break
        keep = keep[np.concatenate([[True], ~gone, [True]])]
    return keep


def _joined(ndim, shape, labels, elem, z, y, start, end) -> RegionRuns:
    """Runs in any order, touching or overlapping ones of a region made one."""
    d, h = (shape[0] if ndim == 3 else 1), shape[-2]
    wide = shape[-1] + 3
    base = (elem * ((d + 2) * (h + 2)) + z * (h + 2) + y) * wide
    order = np.argsort(base + start, kind="stable")
    low, high = (base + start)[order], np.maximum.accumulate((base + end)[order])
    new = np.ones(len(low), bool)
    new[1:] = low[1:] > high[:-1]
    at = np.flatnonzero(new)
    last = np.append(at[1:], len(low)) - 1
    pick = order[at]
    return RegionRuns(ndim, shape, labels, elem[pick], z[pick], y[pick], start[pick], high[last] - base[pick])


def _union_size(r: RegionRuns, sz: int, sy: int, sx: int) -> np.ndarray:
    """Size of each region grown by one step in the directions that are 1 (the runs of all shifts joined)."""
    lows, highs, elems = [], [], []
    wide = r.shape[-1] + 3
    base = (r.elem * r.lines + (r.z + 1) * r.step_z + r.y + 1) * wide
    for a in range(sz + 1):
        for b in range(sy + 1):
            at = base + (a * r.step_z + b) * wide
            lows.append(at + r.start)
            highs.append(at + r.end + sx)
            elems.append(r.elem)
    low, high, elem = (np.concatenate(v) for v in (lows, highs, elems))
    order = np.argsort(low, kind="stable")
    low, high, elem = low[order], np.maximum.accumulate(high[order]), elem[order]
    before = np.concatenate([[-1], high[:-1]])
    return np.bincount(elem, np.maximum(high - np.maximum(low, before), 0), r.n).astype(np.int64)


# --------------------------------------------------------------------------------------------------------------------- #
# Input                                                                                                                 #
# --------------------------------------------------------------------------------------------------------------------- #
def _from_labels(a: np.ndarray, op: str) -> RegionRuns:
    low, top = int(a.min()), int(a.max())
    if low < 0:
        raise ValueError(f"{op}: the label image has negative labels (min={low})")
    if top > np.iinfo(np.int32).max:
        raise ValueError(f"{op}: the label image has numbers above the int32 range (max={top}); renumber them first, "
                         "e.g. np.unique(labels, return_inverse=True)")
    f = a.reshape(-1, a.shape[-1])
    here = f != 0
    edge = here.copy()
    edge[:, 1:] &= f[:, 1:] != f[:, :-1]
    at = np.flatnonzero(edge)
    edge = here
    edge[:, :-1] &= f[:, 1:] != f[:, :-1]
    end = np.flatnonzero(edge)
    del here, edge
    label = f.reshape(-1)[at].astype(np.int64)
    order = np.argsort(label, kind="stable")
    label, at, end = label[order], at[order], end[order]
    new = np.ones(len(label), bool)
    new[1:] = label[1:] != label[:-1]
    line, start = np.divmod(at, a.shape[-1])
    end -= line * a.shape[-1] - 1
    z, y = np.divmod(line, a.shape[-2]) if a.ndim == 3 else (np.broadcast_to(np.int32(0), line.shape), line)
    small = np.int32 if max(a.shape) < 2 ** 31 - 1 else np.int64             # places fit; cut() widens them before anything is computed
    del at, order, line
    return RegionRuns(a.ndim, a.shape, label[new], np.cumsum(new) - 1, z.astype(small, copy=False), y.astype(small), start.astype(small),
                      end.astype(small))


def _from_family(family: Any, op: str) -> RegionRuns:
    if family.ndim not in (2, 3) or family.extent is None:
        raise ValueError(f"{op}: a region family must be 2-D or 3-D and have an extent (with_extent) to say how large the picture is")
    if any(low != 0 for low, _ in family.extent):
        raise ValueError(f"{op}: the extent of the region family must start at 0 in every direction, got {family.extent!r}")
    if not family.on_pixel_boundaries():
        raise ValueError(f"{op}: the runs of the region family do not end on pixel limits; snap them first")
    shape = tuple(int(high) for _, high in family.extent)
    per_pixel = int(round(1.0 / family.quantum))
    start, end = (np.asarray(v, np.int64) // per_pixel for v in (family.ustarts, family.uends))
    lead = np.asarray(family.coords, np.int64)
    y, z = lead[:, -1], lead[:, 0] if family.ndim == 3 else np.zeros(len(start), np.int64)
    if len(start) and (min(int(z.min()), int(y.min()), int(start.min())) < 0 or int(y.max()) >= shape[-2]
                       or int(end.max()) > shape[-1] or (family.ndim == 3 and int(z.max()) >= shape[0])):
        raise ValueError(f"{op}: the region family reaches beyond its extent {family.extent!r}")
    return _packed(family.ndim, shape, np.asarray(family.elem, np.int64), z, y, start, end)


def _packed(ndim, shape, place, z, y, start, end) -> RegionRuns:
    """Regions of a list: the number is the place in the list from 1; a region without a pixel gets no row."""
    there, elem = np.unique(place, return_inverse=True)
    if not len(place):
        return RegionRuns(ndim, shape, place, place, z, y, start, end)
    return _joined(ndim, shape, there + 1, elem.reshape(-1).astype(np.int64), z, y, start, end)


def _from_masks(masks: Any, op: str) -> RegionRuns:
    shapes = {m.shape for m in masks}
    if len(shapes) > 1:
        raise ValueError(f"{op}: the masks differ in size: {sorted(shapes)}")
    shape = next(iter(shapes))
    parts = []
    for i, m in enumerate(masks):
        if m.dtype != bool:
            if m.dtype.kind not in "iuf":
                raise ValueError(f"{op}: mask {i + 1} holds {m.dtype}, a mask is yes/no or numbers (> 0 is inside)")
            m = m > 0
        steps = np.diff(np.pad(m.reshape(-1, shape[-1]), ((0, 0), (1, 1))).astype(np.int8), axis=1)
        (line, start), end = np.nonzero(steps == 1), np.nonzero(steps == -1)[1]
        parts.append((np.full(len(line), i), line, start, end))
    place, line, start, end = (np.concatenate(v).astype(np.int64) for v in zip(*parts))
    z, y = np.divmod(line, shape[-2])
    return _packed(len(shape), shape, place, z, y, start, end)


def _integral_labels(value):
    """MCP の handle に実数で入ったラベル(``fullseye_import_json`` などは実数で持つ)を整数にする。

    全部が有限の整数値のときだけ写す。小数を含む配列はそのまま渡し、op 自身の検査に断らせる(丸めない)。"""
    if isinstance(value, np.ndarray) and value.dtype.kind == "f" and value.size and np.isfinite(value).all():
        rounded = np.rint(value)
        if np.array_equal(rounded, value) and np.abs(rounded).max() < 2 ** 31:
            return rounded.astype(np.int32)
    return value


def regions_as_runs(regions: Any, op: str) -> RegionRuns:
    """A label image, a label volume, a list of masks or a ``realrun`` family as :class:`RegionRuns`."""
    if hasattr(regions, "elem_ptr") and hasattr(regions, "ustarts"):           # realrun.RunFamily, without importing it
        return _from_family(regions, op)
    if isinstance(regions, (list, tuple)) and len(regions) and all(isinstance(r, np.ndarray) and r.ndim in (2, 3) for r in regions):
        if regions[0].size == 0:
            raise ValueError(f"{op}: the masks have no pixel")
        return _from_masks(regions, op)
    if isinstance(regions, (list, tuple)) and not len(regions):        # a list that nothing was put into
        regions = np.zeros((0, 0, 0), bool)
    a = np.asarray(regions)
    if a.ndim not in (2, 3):
        raise ValueError(f"{op}: give a label image (2-D), a label volume (3-D) or a list of masks, got {a.ndim} dimensions")
    if a.size == 0:                                                      # no pixel, or a stack of 0 masks: 0 regions
        shape = a.shape[1:] if a.ndim == 3 and a.dtype == bool else a.shape
        none = np.zeros(0, np.int64)
        return RegionRuns(len(shape), shape, none, none, none, none, none, none)
    if a.dtype == bool and a.ndim == 3:
        return _from_masks(a, op)
    if a.dtype == bool or (a.dtype.kind == "f" and ((a == 0) | (a == 1)).all()):
        raise ValueError(f"{op}: this is a mask, not a label image. Call blob_label(mask) first: a mask with several separate "
                         "objects would be measured as one. For one region as a whole pass [mask]")
    if a.dtype.kind == "f":
        if not np.isfinite(a).all() or not (a == np.trunc(a)).all():
            raise ValueError(f"{op}: a label image holds finite whole numbers, got non-finite or fractional values")
    elif a.dtype.kind not in "iu":
        raise ValueError(f"{op}: a label image holds whole numbers, got {a.dtype} (blob_label and vol_label give int32)")
    return _from_labels(a, op)
