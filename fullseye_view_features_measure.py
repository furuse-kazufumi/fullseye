# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The numbers of the feature window: every region of a label image measured at once. NumPy, no Qt.

**No new definitions.** Each column names the function of Fullseye whose definition it follows (``COLUMNS[...].source``) and
``tests/test_measure.py`` compares the results with that function, region by region. The functions themselves measure one region
after another (``blob2d.blob_features``: about 36 s for 100,000 regions), so the same formulas are written here for all regions together.
What the package has no function for says so: ``source`` is then "" (the contrast against the surroundings, the smallest Feret diameter).

Regions are handled as runs (row, first column, end column), sorted by region: lengths, moments, boxes and hulls follow from the runs
without looking at the pixels again.
"""
from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

RING = 3                                                         # pixels around a region that count as its surroundings


class Column(NamedTuple):
    key: str                                                     # the name in conditions, CSV and JSON
    group: str                                                   # shape, position, grey, moments
    power: int                                                   # of the length unit: 1 mm, 2 mm², 4 mm⁴; 0 = no length
    unit: str                                                    # unit when power is 0: "", "°", "grey"
    whole: bool                                                  # a count: shown without decimals (positions only in pixels)
    source: str                                                  # whose definition in Fullseye
    text: str                                                    # the definition in one sentence
    least: int = 1                                               # regions with fewer pixels have no value, as in object_table


def _c(key, group, power, source, text, unit="", whole=False, least=1):
    return Column(key, group, power, unit, whole, source, text, least)


#: Coordinates: the centre of the first pixel is 0, x to the right, y down. Angles: counter-clockwise from the x axis, -90 < a <= 90.
COLUMNS = {c.key: c for c in (
    _c("area", "shape", 2, "blob2d.blob_features", "number of pixels", whole=True),
    _c("rect_length", "shape", 1, "realrun.hull.smallest_rectangle2", "long side of the smallest rotated box", least=3),
    _c("rect_width", "shape", 1, "realrun.hull.smallest_rectangle2", "short side of the smallest rotated box", least=3),
    _c("orientation_deg", "shape", 0, "realrun.region.moments", "main axis of the sampled second moments, counter-clockwise from the x axis. "
       "A round shape, whose axes differ by less than the pixels can tell, shows –; a condition still gets the measured angle", "°", least=3),
    _c("perimeter", "shape", 1, "blob2d.blob_features", "length of the outline by the formula of Crofton in 4 directions, holes included", least=3),
    _c("circularity", "shape", 0, "blob2d.blob_features", "4 pi area / perimeter^2, at most 1", least=9),
    _c("convexity", "shape", 0, "realrun.hull.convexity", "area / area of the convex hull of the pixel squares"),
    _c("solidity", "shape", 0, "blob2d.blob_features", "area / number of pixels whose centres lie in the convex hull of the pixel centres", least=3),
    _c("holes", "shape", 0, "blob2d.blob_features", "number of holes (background joined over 4 neighbours)", whole=True),
    _c("euler", "shape", 0, "realrun.region.euler_number", "number of parts minus number of holes (region joined over 8 neighbours)", whole=True),
    _c("feret_max", "shape", 1, "realrun.hull.diameter", "largest distance of two points of the region (pixel corners)", least=3),
    _c("feret_min", "shape", 1, "", "smallest distance of two parallel lines that hold the region (pixel corners)", least=3),
    _c("major", "shape", 1, "blob2d.blob_features", "long axis of the ellipse with the same second moments", least=3),
    _c("minor", "shape", 1, "blob2d.blob_features", "short axis of the ellipse with the same second moments", least=3),
    _c("eccentricity", "shape", 0, "blob2d.blob_features", "eccentricity of that ellipse: 0 circle, 1 line", least=3),
    _c("extent", "shape", 0, "blob2d.blob_features", "area / area of the upright box", least=3),
    _c("equiv_diameter", "shape", 1, "blob2d.blob_features", "diameter of the circle with the same area"),
    _c("x", "position", 1, "blob2d.blob_features", "centre of gravity, to the right"),
    _c("y", "position", 1, "blob2d.blob_features", "centre of gravity, down"),
    _c("box_x", "position", 1, "blob2d.blob_features", "first column of the upright box", whole=True),
    _c("box_y", "position", 1, "blob2d.blob_features", "first row of the upright box", whole=True),
    _c("box_w", "position", 1, "blob2d.blob_features", "width of the upright box", whole=True),
    _c("box_h", "position", 1, "blob2d.blob_features", "height of the upright box", whole=True),
    _c("rect_x", "position", 1, "realrun.hull.smallest_rectangle2", "centre of the smallest rotated box, to the right"),
    _c("rect_y", "position", 1, "realrun.hull.smallest_rectangle2", "centre of the smallest rotated box, down"),
    _c("rect_angle_deg", "position", 0, "realrun.hull.smallest_rectangle2", "long side of the smallest rotated box, counter-clockwise from the x axis", "°", least=3),
    _c("border", "position", 0, "blob2d.blob_features", "1 when the region touches the border of the picture: it may be cut", whole=True),
    _c("pattern_overlap", "pattern", 2, "objtable.object_table", "number of its pixels in the reference area", whole=True),
    _c("pattern_overlap_share", "pattern", 0, "objtable.object_table", "that number / area: 1 = it lies completely in the reference area"),
    _c("mean", "grey", 0, "image_gray.gray_features", "mean grey value", "grey"),
    _c("min", "grey", 0, "image_gray.gray_features", "smallest grey value", "grey"),
    _c("max", "grey", 0, "image_gray.gray_features", "largest grey value", "grey"),
    _c("deviation", "grey", 0, "image_gray.gray_features", "standard deviation of the grey values (divided by n)", "grey"),
    _c("contrast", "grey", 0, "", "mean grey value minus that of the %d pixels around, other regions left out" % RING, "grey"),
    _c("red", "grey", 0, "image_gray.gray_features", "mean of the red channel", "grey"),
    _c("green", "grey", 0, "image_gray.gray_features", "mean of the green channel", "grey"),
    _c("blue", "grey", 0, "image_gray.gray_features", "mean of the blue channel", "grey"),
    _c("mu_xx", "moments", 4, "realrun.shape.central_moments", "second central moment along x (mu02 there)"),
    _c("mu_xy", "moments", 4, "realrun.shape.central_moments", "mixed second central moment, y down (mu11 there)"),
    _c("mu_yy", "moments", 4, "realrun.shape.central_moments", "second central moment along y (mu20 there)"),
    _c("hu1", "moments", 0, "", "first invariant of Hu, from the centres of the pixels", least=3),
    _c("hu2", "moments", 0, "", "second invariant of Hu, from the centres of the pixels", least=3),
)}
COLOUR = ("red", "green", "blue")


# --------------------------------------------------------------------------- #
# runs
# --------------------------------------------------------------------------- #
def encode(index):
    """``(values, lengths)``: the picture of region numbers as runs, row by row (no run goes over the end of a row)."""
    height, width = index.shape
    new = np.empty(index.shape, bool)
    new[:, 0] = True
    np.not_equal(index[:, 1:], index[:, :-1], out=new[:, 1:])
    start = np.flatnonzero(new)
    return index.ravel()[start].astype(np.int32), np.diff(start, append=height * width).astype(np.uint32)


def decode(values, lengths, shape):
    """The picture of region numbers back from :func:`encode`."""
    if int(lengths.sum(dtype=np.int64)) != shape[0] * shape[1]:
        raise ValueError("the runs do not fill a picture of %d x %d pixels" % (shape[1], shape[0]))
    return np.repeat(values, lengths).reshape(shape)


# --------------------------------------------------------------------------- #
# regions that lie on top of each other
# --------------------------------------------------------------------------- #
def _filled(contour, shape):
    """The pixels of a picture of *shape* whose centre lies inside of a closed contour (N x 2 points: row, column) or on its line, as bool.
    Where the contour crosses itself a point is inside when a ray from it meets the line an odd number of times."""
    height, width = shape
    y, x = np.asarray(contour, np.float64).T
    y2, x2 = np.roll(y, -1), np.roll(x, -1)
    reach = 1e-9                                                 # a corner at 2.9999999999 is meant to be on the pixel 3
    top = np.clip(np.ceil(np.minimum(y, y2) - reach), 0, height).astype(np.int64)
    end = np.clip(np.floor(np.maximum(y, y2) + reach) + 1, 0, height).astype(np.int64)
    times = np.where(y == y2, 0, np.maximum(end - top, 0))
    edge = np.repeat(np.arange(len(y)), times)
    row = np.arange(len(edge)) - np.repeat(np.cumsum(times) - times, times) + np.repeat(top, times)
    share = np.clip((row - y[edge]) / (y2 - y)[edge], 0, 1)
    at = x[edge] + share * (x2 - x)[edge]
    inner = (row >= np.minimum(y, y2)[edge]) & (row < np.maximum(y, y2)[edge])      # each corner counts for one of its two edges
    order = np.lexsort((at[inner], row[inner]))
    crossing, line = at[inner][order], row[inner][order]
    near, flat = np.abs(at - np.rint(at)) <= reach, np.flatnonzero((y == y2) & (np.abs(y - np.rint(y)) <= reach) & (y > -0.5) & (y < height - 0.5))
    rows = np.concatenate([line[::2], row[near], np.rint(y[flat]).astype(np.int64)])
    first = np.concatenate([crossing[::2], at[near], np.minimum(x, x2)[flat]])
    last = np.concatenate([crossing[1::2], at[near], np.maximum(x, x2)[flat]])
    first = np.clip(np.ceil(first - reach), 0, width).astype(np.int64)
    last = np.clip(np.floor(last + reach) + 1, 0, width).astype(np.int64)
    good = last > first
    change = np.bincount(rows[good] * (width + 1) + first[good], minlength=height * (width + 1))
    change = change - np.bincount(rows[good] * (width + 1) + last[good], minlength=height * (width + 1))
    return np.cumsum(change.reshape(height, width + 1), axis=1)[:, :width] > 0


def layers_of(regions, shape=None):
    """``(layers, numbers)`` for a list of regions that may overlap: masks (H, W), or contours as N x 2 points (row, column):
    of a contour the pixels whose centre lies inside or on the line (:func:`_filled`).

    ``layers`` is (L, H, W): each layer holds regions that do not touch the same pixel, counted 1..n over all layers. ``numbers`` are
    the places in the list, from 1; an empty region has no entry. *shape* is needed when there are only contours."""
    regions = [np.asarray(r) for r in regions]
    masks = [r for r in regions if r.ndim == 2 and (r.dtype == bool or r.shape[1] != 2)]
    shape = tuple(masks[0].shape) if masks else shape
    if shape is None:
        raise ValueError("contours alone do not say how large the picture is: give the picture as image=, or masks")
    layers, numbers = [], []
    for number, region in enumerate(regions, 1):
        if region.ndim == 2 and region.shape == tuple(shape) and (region.dtype == bool or region.dtype.kind in "ui" and region.max(initial=0) in (0, 1, 255)):
            mask = region != 0
        elif region.ndim == 2 and region.shape[1] == 2 and region.dtype.kind in "fiu" and len(region) >= 3 and np.isfinite(region).all():
            mask = _filled(region, tuple(shape))
        else:
            raise ValueError("region %d of the list is neither a mask of %d x %d pixels (0 and 1) nor a contour of at least 3 points (row, column)"
                             % (number, shape[1], shape[0]))
        rows = np.flatnonzero(mask.any(1))
        if not len(rows):
            continue
        cols = np.flatnonzero(mask.any(0))
        part = slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)
        inside = mask[part]
        numbers.append(number)
        for layer in layers:
            if not (layer[part][inside] > 0).any():
                break
        else:
            layer = np.zeros(shape, np.int32)
            layers.append(layer)
        layer[part][inside] = len(numbers)
    return np.stack(layers) if layers else np.zeros((1, *shape), np.int32), np.asarray(numbers, np.int64)


def top_of(layers, area, wanted=None):
    """One picture of region numbers from the layers: the smallest region of each pixel (of those *wanted*, a mask over the regions)."""
    rank = np.zeros(len(area) + 1, np.int64)                     # 0 = nothing, else larger = smaller region
    rank[1:][by_size(np.arange(len(area)), area)] = np.arange(len(area), 0, -1)
    if wanted is not None:
        rank[1:][~wanted] = 0
    best, at = layers[0], rank[layers[0]]
    for layer in layers[1:]:
        here = rank[layer]
        best, at = np.where(here > at, layer, best), np.maximum(here, at)
    return np.where(at > 0, best, 0).astype(np.int32)


def by_size(rows, area):
    """The rows from the smallest region to the largest; with the same area the one with the smaller number is first."""
    rows = np.asarray(rows, np.int64)
    return rows[np.lexsort((rows, area[rows]))]


def regions_at(layers, area, x, y):
    """The rows of all regions at a pixel, the smallest first; ``[]`` outside of the picture and on the background.

    The only place where a window asks which region lies at a point."""
    height, width = layers.shape[1:]
    if not (0 <= x < width and 0 <= y < height):
        return []
    found = layers[:, int(y), int(x)]
    return by_size(found[found > 0] - 1, area).tolist()


class Runs:
    """The runs of the regions 0..n-1, sorted by region, row and column."""

    def __init__(self, values, lengths, shape, count):
        self.values, self.start, self.shape, self.count = values, np.cumsum(lengths, dtype=np.int64) - lengths, shape, count
        self.used = np.flatnonzero(values)
        region = values[self.used].astype(np.int64) - 1
        self.order = np.argsort(region, kind="stable")
        self.chosen = self.used[self.order]                      # position of each sorted run in the runs of the whole picture
        self.region = region[self.order]
        flat = self.start[self.chosen]
        self.row, self.first = np.divmod(flat, shape[1])
        self.end = self.first + lengths[self.chosen]
        self.head = np.flatnonzero(np.diff(self.region, prepend=-1))      # the first run of each region
        if len(self.head) != count:
            raise ValueError("%d regions were announced, %d are in the picture" % (count, len(self.head)))

    def total(self, numbers):
        return np.bincount(self.region, numbers, minlength=self.count)


# --------------------------------------------------------------------------- #
# convex hulls of all regions
# --------------------------------------------------------------------------- #
def _chain(region, h, x, left):
    """The corners of the convex hull on one side. All points that do not lie outside of the line between their neighbours go at once,
    until none is left: such a point can never be a corner, whatever happens to its neighbours."""
    side = 1 if left else -1
    while len(h) > 2:
        inner = (region[1:-1] == region[:-2]) & (region[1:-1] == region[2:])
        turn = (h[1:-1] - h[:-2]) * (x[2:] - x[:-2]) - (x[1:-1] - x[:-2]) * (h[2:] - h[:-2])
        keep = np.ones(len(h), bool)
        keep[1:-1] = ~(inner & (side * turn <= 0))
        if keep.all():
            break
        region, h, x = region[keep], h[keep], x[keep]
    return region, h, x


def _solid_side(region, row, x, pick):
    """Points of one side for pixels taken as squares: each row gives its upper and its lower corner, the outer one counts."""
    follows = np.zeros(len(row), bool)                           # the row above belongs to the same region
    follows[1:] = (region[1:] == region[:-1]) & (row[1:] == row[:-1] + 1)
    upper = x.copy()
    upper[follows] = pick(x[follows], x[np.flatnonzero(follows) - 1])
    last = np.ones(len(row), bool)
    last[:-1] = ~follows[1:]
    times = 1 + last
    at = np.repeat(np.arange(len(row)), times)
    lower = np.zeros(len(at), bool)
    lower[np.cumsum(times)[last] - 1] = True
    return region[at], row[at] + lower, np.where(lower, x[at], upper[at])


def _trapezoids(region, h, x, count):
    """Integral of x over the height, for each region."""
    same = region[1:] == region[:-1]
    return np.bincount(region[1:][same], ((x[1:] + x[:-1]) * (h[1:] - h[:-1]))[same] * 0.5, minlength=count)


def _row_ends(region, h, x, left):
    """The first (last) whole column inside of the hull in every row from the top to the bottom of the regions, in order."""
    last = np.append(region[1:] != region[:-1], True)
    following = np.append(np.arange(1, len(h)), len(h) - 1)
    times = np.where(last, 1, h[following] - h)
    at = np.repeat(np.arange(len(h)), times)
    step = np.arange(len(at)) - np.repeat(np.cumsum(times) - times, times)
    down = np.where(last, 1, h[following] - h)[at]
    along = np.where(last, 0, x[following] - x)[at] * step
    return region[at], x[at] + (-((-along) // down) if left else along // down)


def _boxes(count, sides):
    """Smallest rotated box and Feret diameters: for each edge of the hull the extent along and across it."""
    (rl, hl, xl), (rr, hr, xr) = sides
    nl, nr = np.bincount(rl, minlength=count), np.bincount(rr, minlength=count)
    corners = nl + nr
    offset = np.cumsum(corners) - corners
    h, x = np.empty(int(corners.sum())), np.empty(int(corners.sum()))
    place = offset[rl] + np.arange(len(rl)) - (np.cumsum(nl) - nl)[rl]
    h[place], x[place] = hl, xl
    place = (offset + corners - 1)[rr] - (np.arange(len(rr)) - (np.cumsum(nr) - nr)[rr])
    h[place], x[place] = hr, xr                                  # down the left side, up the right side
    out = {k: np.full(count, np.nan) for k in ("rect_length", "rect_width", "rect_x", "rect_y", "rect_angle_deg", "feret_max", "feret_min")}
    for number in np.unique(corners):
        all_of = np.flatnonzero(corners == number)
        for start in range(0, len(all_of), max(1, 2_000_000 // int(number) ** 2)):
            group = all_of[start:start + max(1, 2_000_000 // int(number) ** 2)]
            at = offset[group][:, None] + np.arange(number)
            y, z = h[at], x[at]
            ey, ez = np.roll(y, -1, 1) - y, np.roll(z, -1, 1) - z
            size = np.hypot(ey, ez)
            uy, uz = ey / size, ez / size
            along = uy[:, :, None] * y[:, None, :] + uz[:, :, None] * z[:, None, :]
            across = -uz[:, :, None] * y[:, None, :] + uy[:, :, None] * z[:, None, :]
            a0, a1, c0, c1 = along.min(2), along.max(2), across.min(2), across.max(2)
            wide, high = a1 - a0, c1 - c0
            size = wide * high
            best = np.argmax(size <= size.min(1, keepdims=True) * (1 + 1e-9), axis=1)      # equally small boxes: the first edge
            pick = (np.arange(len(group)), best)
            uy, uz, wide_, high_ = uy[pick], uz[pick], wide[pick], high[pick]
            ma, mc = (a0[pick] + a1[pick]) / 2, (c0[pick] + c1[pick]) / 2
            swap = high_ > wide_
            out["rect_y"][group], out["rect_x"][group] = uy * ma - uz * mc, uz * ma + uy * mc
            dy, dx = np.where(swap, -uz, uy), np.where(swap, uy, uz)
            angle = _half_turn(np.degrees(np.arctan2(-dy, dx)))
            long_, short = np.maximum(wide_, high_), np.minimum(wide_, high_)
            out["rect_angle_deg"][group] = np.where(long_ - short > 1e-9 * long_, angle, np.nan)      # a square has no long side
            out["rect_length"][group], out["rect_width"][group] = long_, short
            out["feret_min"][group] = high.min(1)
            apart = (y[:, :, None] - y[:, None, :]) ** 2 + (z[:, :, None] - z[:, None, :]) ** 2
            out["feret_max"][group] = np.sqrt(apart.max((1, 2)))
    return out


def has_direction(major, minor, area):
    """Whether the main axis of a region says something about the region, and not only about where the pixels fell.

    *major*, *minor*: the whole axes of the ellipse with the same second moments, *area*, all in pixels. A disc of the diameter d that is
    drawn at any place has axes that differ by up to about 4 / sqrt(d) pixels, and by one pixel when it is small: below that the angle is
    chance. One row more than columns makes 1.15 pixels, so an upright rectangle always has its direction. A shape of a few pixels (up to 12)
    is taken as it is. Only for what a window shows: the measured column keeps its number (``measure``)."""
    major, minor, area = (np.asarray(v, np.float64) for v in (major, minor, area))
    with np.errstate(divide="ignore", invalid="ignore"):
        limit = np.minimum(1.0, 4 / np.sqrt(2 * np.sqrt(area / math.pi)))
        return (area <= 12) | ~(major - minor < limit)


def _half_turn(degrees):
    """An axis has no direction: -90 < angle <= 90. A rounding error away from a round angle must not turn 90 into -90."""
    degrees = np.where(degrees <= -90 + 1e-9, degrees + 180, degrees)
    return np.where(degrees > 90 + 1e-9, degrees - 180, degrees) + 0.0


# --------------------------------------------------------------------------- #
# shape
# --------------------------------------------------------------------------- #
def _corners(index, count):
    """How often each of the 16 patterns of 2 x 2 pixels occurs at each region (the code of ``blob2d._PERIM_KERNEL``)."""
    padded = np.pad(index, 1)
    a, b, c, d = padded[:-1, :-1], padded[:-1, 1:], padded[1:, :-1], padded[1:, 1:]
    mixed = a != b
    mixed |= a != c
    mixed |= a != d
    at = np.flatnonzero(mixed)
    row, col = np.divmod(at, mixed.shape[1])
    at = row * padded.shape[1] + col
    flat = padded.ravel()
    a, b, c, d = (flat[at + k].astype(np.int64) for k in (0, 1, padded.shape[1], padded.shape[1] + 1))
    codes = []
    for mine, seen, parts in ((a, (), ((8, a), (2, b), (4, c), (1, d))), (b, (a,), ((2, b), (4, c), (1, d))),
                              (c, (a, b), ((4, c), (1, d))), (d, (a, b, c), ((1, d),))):
        good = mine > 0
        for other in seen:                                       # each region once per 2 x 2 pixels
            good &= mine != other
        code = sum(weight * (part == mine) for weight, part in parts)
        codes.append(((mine - 1) * 16 + code)[good])
    return np.bincount(np.concatenate(codes), minlength=16 * count).reshape(count, 16)


def _parts(runs):
    """Number of 8-connected parts of each region: runs of neighbouring rows that touch belong together."""
    from scipy.sparse import coo_array
    from scipy.sparse.csgraph import connected_components

    height, width = runs.shape
    line = runs.region * (height + 1) + runs.row
    wide = width + 2
    low = np.searchsorted(line * wide + runs.end, (line + 1) * wide + runs.first, "left")
    high = np.searchsorted(line * wide + runs.first, (line + 1) * wide + runs.end, "right")
    times = np.maximum(high - low, 0)
    one = np.repeat(np.arange(len(low)), times)
    two = np.arange(len(one)) - np.repeat(np.cumsum(times) - times, times) + np.repeat(low, times)
    size = len(low)
    _, part = connected_components(coo_array((np.ones(len(one), np.int8), (one, two)), shape=(size, size)), directed=False)
    first = np.unique(part, return_index=True)[1]
    return np.bincount(runs.region[first], minlength=runs.count)


def _shape(index, runs, joined):
    """The features of the shape. Regions of one pixel are all alike: one of them is measured, the others differ only in their place."""
    single = np.bincount(runs.region, runs.end - runs.first, minlength=runs.count) == 1
    if np.count_nonzero(single) < 1000:
        return _shape_all(index, runs, joined)
    dot = np.ones((1, 1), np.int32)
    out = {k: np.full(runs.count, np.asarray(v, np.float64)[0]) for k, v in _shape_all(dot, Runs(*encode(dot), (1, 1), 1), True).items()}
    first, (height, width) = runs.head[single], index.shape
    row, column = runs.row[first], runs.first[first]
    for key in ("x", "box_x", "rect_x"):
        out[key][single] = column
    for key in ("y", "box_y", "rect_y"):
        out[key][single] = row
    out["border"][single] = (row == 0) | (column == 0) | (row == height - 1) | (column == width - 1)
    many = np.flatnonzero(~single)
    if len(many):
        table = np.zeros(runs.count + 1, np.int32)
        table[many + 1] = np.arange(1, len(many) + 1)
        rest = table[index]
        for key, values in _shape_all(rest, Runs(*encode(rest), rest.shape, len(many)), joined).items():
            out[key][many] = values
    return out


def _shape_all(index, runs, joined):
    from blob2d import _PERIM_COEF

    n, head = runs.count, runs.head
    region, row, first, end = runs.region, runs.row, runs.first, runs.end
    length = end - first
    area = runs.total(length)
    top, bottom = row[head], row[np.append(head[1:], len(row)) - 1]
    left, right = np.minimum.reduceat(first, head), np.maximum.reduceat(end, head)
    y, x0, x1 = (row - top[region]).astype(np.float64), (first - left[region]).astype(np.float64), (end - left[region]).astype(np.float64)
    middle = (x0 + x1 - 1) / 2                                   # near to 0, so that the squares keep their digits
    cy, cx = runs.total(length * y) / area, runs.total(length * middle) / area
    dy, dx = y - cy[region], middle - cx[region]
    myy = runs.total(length * dy * dy) + area / 12               # a pixel is a square, not a point: + 1/12
    mxx = runs.total(length * dx * dx + length * (length.astype(np.float64) ** 2 - 1) / 12) + area / 12
    mxy = runs.total(length * dx * dy)
    vxx, vyy, vxy = mxx / area, myy / area, mxy / area
    root = np.sqrt((vxx - vyy) ** 2 + 4 * vxy ** 2)
    big, small = (vxx + vyy + root) / 2, np.maximum((vxx + vyy - root) / 2, 0)

    codes = _corners(index, n)
    perimeter = codes @ _PERIM_COEF
    euler = (codes[:, [1, 2, 4, 8]].sum(1) - codes[:, [7, 11, 13, 14]].sum(1) - 2 * codes[:, [6, 9]].sum(1)) // 4
    parts = np.ones(n, np.int64) if joined else _parts(runs)
    round_ = 4 * math.pi * area / perimeter ** 2

    line = np.flatnonzero((np.diff(region, prepend=-1) != 0) | (np.diff(row, prepend=-1) != 0))      # one entry per region and row
    reg, rows = region[line], row[line] - top[region[line]]
    lo, hi = first[line] - left[reg], end[np.append(line[1:], len(row)) - 1] - left[reg]
    solid = _chain(*_solid_side(reg, rows, lo, np.minimum), True), _chain(*_solid_side(reg, rows, hi, np.maximum), False)
    hull = _trapezoids(*solid[1], n) - _trapezoids(*solid[0], n)
    dots = _chain(reg, rows, lo, True), _chain(reg, rows, hi - 1, False)
    flat = _trapezoids(*dots[1], n) - _trapezoids(*dots[0], n) == 0           # all pixels on one line
    tail = np.append(np.flatnonzero(np.diff(reg)), len(reg) - 1)               # last row of each region
    span = np.gcd(rows[tail], np.abs(np.where(rows[tail] == 0, hi[tail] - 1 - lo[tail], lo[tail] - lo[np.append(0, tail[:-1] + 1)]))) + 1
    which, begin = _row_ends(*dots[0], True)
    inside = np.bincount(which, np.maximum(_row_ends(*dots[1], False)[1] - begin + 1, 0), minlength=n)
    height, width = index.shape
    out = {
        "area": area, "perimeter": perimeter, "circularity": np.minimum(round_, 1),
        "orientation_deg": np.where(root > 1e-9 * np.maximum(big - 1 / 12, 1e-300), _half_turn(np.degrees(0.5 * np.arctan2(-2 * vxy, vxx - vyy))), np.nan),
        "convexity": area / hull, "solidity": area / np.where(flat, span, np.maximum(inside, 1)), "holes": parts - euler, "euler": euler,
        "major": 4 * np.sqrt(big), "minor": 4 * np.sqrt(small), "eccentricity": np.sqrt(np.maximum(1 - small / big, 0)),
        "extent": area / ((bottom - top + 1) * (right - left)), "equiv_diameter": 2 * np.sqrt(area / math.pi),
        "x": cx + left, "y": cy + top, "box_x": left, "box_y": top, "box_w": right - left, "box_h": bottom - top + 1,
        "border": (top == 0) | (left == 0) | (bottom == height - 1) | (right == width),
        "mu_xx": mxx, "mu_xy": mxy, "mu_yy": myy, "hu1": (vxx + vyy - 1 / 6) / area, "hu2": ((vxx - vyy) ** 2 + 4 * vxy ** 2) / area ** 2,
    }
    out.update(_boxes(n, solid))
    out["rect_x"] += left - 0.5                                  # corners of pixels -> centres of pixels
    out["rect_y"] += top - 0.5
    wide, high = (right - left).astype(np.float64), (bottom - top + 1).astype(np.float64)
    upright = wide * high <= out["rect_length"] * out["rect_width"] * (1 + 1e-9)      # the upright box is as small: it is the answer
    for key, value in (("rect_length", np.maximum(wide, high)), ("rect_width", np.minimum(wide, high)), ("rect_x", (left + right - 1) / 2),
                       ("rect_y", (top + bottom) / 2), ("rect_angle_deg", np.where(wide > high, 0.0, np.where(high > wide, 90.0, np.nan)))):
        out[key] = np.where(upright, value, out[key])
    for key, column in COLUMNS.items():                          # too small to tell
        if column.least > 1:
            out[key] = np.where(area < column.least, np.nan, out[key])
    return out


# --------------------------------------------------------------------------- #
# grey values
# --------------------------------------------------------------------------- #
def grey_of(picture):
    """(H, W) as the package makes grey from colour (``imgio.ensure_gray``); alpha is left out."""
    if picture.ndim == 2:
        return picture
    from imgio import ensure_gray
    return np.asarray(ensure_gray(picture[:, :, :3].astype(np.float32)))


def _channel(grey, runs, only_mean=False):
    """``{"mean", "min", "max", "deviation"}`` of the regions; pixels without a finite number are left out."""
    flat, good = np.ascontiguousarray(grey).ravel(), None
    if flat.dtype.kind == "b":
        flat = flat.astype(np.uint8)
    if flat.dtype.kind == "f":
        finite = np.isfinite(flat)
        if not finite.all():
            good, flat = finite, np.where(finite, flat, 0)
    wide = np.int64 if flat.dtype.kind in "ui" and flat.dtype.itemsize <= 2 else np.float64
    start, take = runs.start, runs.chosen

    def collect(numbers, how=np.add, **options):
        part = how.reduceat(numbers, start, **options)[take]
        return runs.total(part) if how is np.add else how.reduceat(part, runs.head)

    count = runs.total(runs.end - runs.first) if good is None else collect(good, dtype=np.int64)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = collect(flat, dtype=wide) / count
        if only_mean:
            return {"mean": mean}
        low = collect(flat if good is None else np.where(good, flat, np.inf), np.minimum).astype(np.float64)
        high = collect(flat if good is None else np.where(good, flat, -np.inf), np.maximum).astype(np.float64)
        base = np.zeros(len(start))
        base[runs.chosen] = np.nan_to_num(mean)[runs.region]
        lengths = np.diff(start, append=len(flat))
        away = flat - np.repeat(base, lengths)
        away *= away
        if good is not None:
            away[~good] = 0
        deviation = np.sqrt(collect(away) / count)
    none = count == 0
    low[none] = high[none] = deviation[none] = np.nan
    return {"mean": mean, "min": low, "max": high, "deviation": deviation}


def _around(index, grey, count, taken=None):
    """Mean of the grey values in the ring of ``RING`` pixels around each region. A pixel near two regions belongs to the nearer one,
    at the same distance to the one with the smaller number. *taken*: pixels of regions that are not in *index* (of other layers); they
    are left out like those of the regions that are."""
    if taken is not None:
        index = np.where(taken & (index == 0), -1, index)
    padded = np.pad(index, 1, constant_values=-1)                # -1: outside of the picture
    wide, flat = padded.shape[1], padded.ravel()
    inside = padded[1:-1, 1:-1]
    edge = np.zeros(padded.shape, bool)
    for shifted in (padded[1:-1, :-2], padded[1:-1, 2:], padded[:-2, 1:-1], padded[2:, 1:-1]):
        edge[1:-1, 1:-1] |= (shifted == 0)
    edge[1:-1, 1:-1] &= inside > 0
    front = np.flatnonzero(edge)
    values = np.asarray(grey).ravel()
    total, number = np.zeros(count + 1), np.zeros(count + 1)
    top = np.iinfo(flat.dtype).max
    for _ in range(RING):
        near = np.concatenate([front + step for step in (-1, 1, -wide, wide)])
        name = np.tile(flat[front], 4)
        free = flat[near] == 0
        near, name = near[free], name[free]
        flat[near] = top
        np.minimum.at(flat, near, name)
        front = np.unique(near) if len(near) < 4096 else np.flatnonzero(_marked(near, len(flat)))
        if not len(front):
            break
        y, x = np.divmod(front, wide)
        number_here = values[(y - 1) * (wide - 2) + x - 1].astype(np.float64)
        good = np.isfinite(number_here)
        total += np.bincount(flat[front][good], number_here[good], minlength=count + 1)
        number += np.bincount(flat[front][good], minlength=count + 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (total / number)[1:]


def _marked(at, size):
    marks = np.zeros(size, bool)
    marks[at] = True
    return marks


# --------------------------------------------------------------------------- #
# all
# --------------------------------------------------------------------------- #
def measure(index, count, picture=None, joined=False, runs=None, taken=None):
    """``{key: float64 array}`` for the regions 1..*count* of *index* (every number occurs), lengths in pixels.

    *picture*: (H, W) or (H, W, 3 or 4) for the grey values. *joined*: every region is known to be one part (it comes from a mask).
    *taken*: where regions lie that are not in *index*, as bool: no background for the contrast.
    """
    runs = runs or Runs(*encode(index), index.shape, count)
    if not count:
        keys = [k for k, c in COLUMNS.items() if c.group != "pattern" and c.group != "grey" or c.group == "grey" and picture is not None and (k not in COLOUR or picture.ndim == 3)]
        return {k: np.zeros(0) for k in keys}
    out = _shape(index, runs, joined)
    if picture is not None:
        grey = grey_of(picture)
        out.update(_channel(grey, runs))
        out["contrast"] = out["mean"] - _around(index, grey, count, taken)
        if picture.ndim == 3:
            for channel, key in enumerate(COLOUR):
                out[key] = _channel(picture[:, :, channel], runs, only_mean=True)["mean"]
    return {key: np.asarray(out[key], np.float64) for key in COLUMNS if key in out}
