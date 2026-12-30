# -*- coding: utf-8 -*-
"""objtable — one table of features for all regions of a picture or a volume, and the choice of regions by any of them.

:func:`object_table` measures: one row per region, one column per item. :func:`object_select` keeps the regions that satisfy a
condition such as ``"area > 200 and circularity > 0.8"``. :func:`object_items` is the dictionary: what each item means, its unit,
its range and from which size on it says something. :func:`object_suggest` proposes a condition from good and bad samples.

The numbering of the regions never changes unless it is asked for. A value that a region cannot have (the direction of a single
pixel, the roundness of three) is ``nan`` and the table says why; it is never filled with 0 or 1.

The measuring itself is in :mod:`objruns`, the list of the items in :mod:`objitems`.
"""
from __future__ import annotations

import difflib
import math
import time
import warnings
from typing import Any, Iterable, Optional

import numpy as np

import selectcond
from objitems import GROUPS, ITEMS, LANGUAGES, WOBBLE, WOBBLE_SIZES, _wobble, item_text
from objruns import RegionRuns, _next, regions_as_runs
from region_axis import gap_within_sampling_bound, isotropic_outline

__all__ = ["object_table", "object_select", "object_items", "object_suggest"]

_HEAVY_SECONDS = 10.0
_PORTION = 25000
_SHUFFLES = 199
_ALIGNED = 10.0                   # degrees: samples that differ less lie the same way


# --------------------------------------------------------------------------------------------------------------------- #
# Measuring: each function gives some items for all regions, in pixels                                                    #
# --------------------------------------------------------------------------------------------------------------------- #
class _Job:
    """Regions with everything that the measuring functions need."""

    def __init__(self, runs: RegionRuns, image, spacing, pattern, op):
        self.r, self.op, self.pattern = runs, op, pattern
        self.spacing = spacing                             # (z, y, x) or None
        self.image, self.notes = image, []
        self.kept: dict = {}                               # pictures made from the image, shared by all portions
        self.everyone = runs                               # also those that are not asked for: they are not background
        self.share = 1.0                                   # all regions / regions of this portion

    def grey(self) -> np.ndarray:
        """The picture as grey values; a colour picture through its brightness."""
        a = self.image
        if a.ndim == self.r.ndim + 1:
            self.say("grey items of a colour picture use its brightness 0.299 R + 0.587 G + 0.114 B")
            a = self.once("grey", lambda: self.image[..., :3].astype(np.float64) @ np.array([0.299, 0.587, 0.114]))
        return a

    def once(self, name, make):
        if name not in self.kept:
            self.kept[name] = make()
        return self.kept[name]

    def levels(self) -> np.ndarray:
        """The grey values on the scale 0 .. 255 that entropy, fuzzy and texture items use."""
        return self.once("levels", self._make_levels)

    def _make_levels(self) -> np.ndarray:
        a = self.grey()
        low, high = float(np.nanmin(a)), float(np.nanmax(a))
        if self.image.dtype == np.uint8:
            return a.astype(np.float64)
        if self.image.dtype.kind == "f" and low >= 0.0 and high <= 1.0:
            return a * 255.0
        self.say("entropy, fuzzy and texture items use 256 levels between the smallest and the largest value of the "
                 "picture (%g .. %g)" % (low, high))
        return (a - low) * (255.0 / (high - low)) if high > low else np.zeros(a.shape)

    def say(self, text: str) -> None:
        if text not in self.notes:
            self.notes.append(text)


_GIVES: dict = {}


def _gives(names: str, ndim: tuple = (2,), cost: int = 0):
    """Marks a measuring function with its items; *cost* 0 runs only, 1 hull, 2 every pixel, 3 one region after the other."""
    def mark(fn):
        for name in names.split():
            for d in ndim:
                _GIVES[name, d] = (fn, cost)
        return fn
    return mark


def _ratio(a, b):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(np.asarray(b) > 0, np.asarray(a, np.float64) / b, np.nan)


@_gives("area row col row_min row_max col_min col_max width height ratio extent touches_border equiv_diameter")
def _basic2(j):
    r, b = j.r, j.r.box
    w, h = b["x1"] - b["x0"], b["y1"] - b["y0"]
    return {"area": r.area.astype(np.float64), "row": r.centre[1], "col": r.centre[2], "row_min": b["y0"].astype(np.int32), "col_min": b["x0"].astype(np.int32),
            "row_max": (b["y1"] - 1).astype(np.int32), "col_max": (b["x1"] - 1).astype(np.int32), "width": w.astype(np.float64), "height": h.astype(np.float64),
            "ratio": h / w, "extent": r.area / (w * h), "equiv_diameter": 2 * np.sqrt(r.area / math.pi),
            "touches_border": (b["y0"] == 0) | (b["x0"] == 0) | (b["y1"] == r.shape[0]) | (b["x1"] == r.shape[1])}


@_gives("perimeter circularity")
def _perimeter(j):
    p = j.r.crofton
    return {"perimeter": p, "circularity": np.minimum(1.0, 4 * math.pi * j.r.area / (p * p))}


@_gives("contlength compactness")
def _chain(j):
    length = j.r.chain_length
    return {"contlength": length, "compactness": np.maximum(1.0, length ** 2 / (4 * math.pi * j.r.area))}


@_gives("holes area_holes connect_num euler_number")
def _topology2(j):
    r = j.r
    return {"holes": r.holes, "area_holes": r.hole_area.astype(np.float64), "connect_num": r.pieces, "euler_number": r.pieces - r.holes}


def _axes(m20, m02, m11):
    """Larger and smaller eigenvalue of the moments (rows, columns, mixed) and the angle of the long axis, clockwise on the screen."""
    d = np.hypot(m20 - m02, 2 * m11)
    big, small = (m20 + m02 + d) / 2, np.maximum((m20 + m02 - d) / 2, 0.0)
    small = np.where(small < 1e-12 * big, 0.0, small)
    return big, small, np.where(d > 1e-9 * np.maximum(big, 1e-300), 0.5 * np.arctan2(2 * m11, m02 - m20), np.nan)


def _ccw(angle):
    """A clockwise angle of an axis as the counter-clockwise one in (-pi/2, pi/2]."""
    return np.where(angle >= math.pi / 2 - 1e-15, math.pi / 2, 0.0 - angle)


@_gives("major minor elongation orientation_deg eccentricity ra rb phi anisometry bulkiness struct_factor")
def _ellipse(j):
    r, a = j.r, j.r.area
    m20, m02, m11 = (r.moment(p, q) / a for p, q in ((2, 0), (0, 2), (1, 1)))
    big, small, angle = _axes(m20, m02, m11)
    major, minor = 4 * np.sqrt(big + 1 / 12), 4 * np.sqrt(small + 1 / 12)          # a pixel is a square, not a point
    ra, rb = 2 * np.sqrt(big), 2 * np.sqrt(small)
    long_ = _ratio(ra, rb)
    bulk = np.where(rb > 0, math.pi * ra * rb / a, np.nan)
    return {"major": major, "minor": minor, "elongation": major / minor, "orientation_deg": np.degrees(_ccw(angle)),
            "eccentricity": np.sqrt(np.maximum(1 - (small + 1 / 12) / (big + 1 / 12), 0.0)), "ra": ra, "rb": rb, "phi": _ccw(angle),
            "anisometry": long_, "bulkiness": bulk, "struct_factor": long_ * bulk - 1}


@_gives("solidity convexity circularity_farthest max_diameter feret_max orientation direction_deg", cost=1)
def _hull_items(j):
    r = j.r
    row, col, first, count = r.hull
    if not r.n:
        return dict.fromkeys(("solidity", "convexity", "circularity_farthest", "max_diameter", "feret_max", "orientation", "direction_deg"), np.zeros(0))
    e = np.repeat(np.arange(r.n), count)
    dy, dx = row - r.centre[1][e], col - r.centre[2][e]
    far2 = dy * dy + dx * dx
    most = np.maximum.reduceat(far2, first)
    points, solid = np.zeros(r.n), np.zeros(r.n)
    for part, a, b, _ in r.corner_pairs():
        at = np.cumsum(count[part] ** 2) - count[part] ** 2
        h, w = np.abs(row[a] - row[b]), np.abs(col[a] - col[b])
        points[part] = np.maximum.reduceat(h * h + w * w, at)
        solid[part] = np.maximum.reduceat((h + 1) ** 2 + (w + 1) ** 2, at)
    a = r.area
    phi = _ccw(_axes(r.moment(2, 0) / a, r.moment(0, 2) / a, r.moment(1, 1) / a)[2])
    along = dx * np.cos(phi[e]) - dy * np.sin(phi[e])
    end = far2 >= most[e] * (1 - 1e-9)
    ahead = np.maximum.reduceat(end & (along > 0), first)
    behind = np.maximum.reduceat(end & (along < 0), first)
    turned = np.where(behind & ~ahead, phi + math.pi, np.where(ahead & ~behind, phi, np.nan))
    turned = np.where(turned > math.pi, turned - 2 * math.pi, turned)
    return {"solidity": a / r.hull_pixels, "convexity": a / r.hull_area, "circularity_farthest": np.minimum(1.0, _ratio(a, math.pi * most)),
            "max_diameter": np.sqrt(points), "feret_max": np.sqrt(solid),
            "orientation": turned, "direction_deg": np.degrees(turned)}


@_gives("feret_min rect_length rect_width rect_angle_deg rect_row rect_col rect_fill rect2_len1 rect2_len2 rect2_phi", cost=1)
def _calipers(j, *, for_overlap=False):
    """The narrowest strip and the smallest rectangle lie along an edge of the hull; the hull of the pixel squares has the edges
    of the hull of the centres and the two axes besides."""
    r = j.r
    row, col, first, count = r.hull
    out = {k: np.full(r.n, np.nan) for k in ("feret_min", "rect_length", "rect_width", "rect_angle_deg", "rect_row", "rect_col",
                                             "rect2_len1", "rect2_len2", "rect2_phi")}
    if not r.n:
        return {**out, "rect_fill": np.zeros(0)}
    nxt = _next(first, count)
    er, ec = (row[nxt] - row).astype(np.float64), (col[nxt] - col).astype(np.float64)
    size = np.hypot(er, ec)
    some = size > 0
    er, ec = np.where(some, er / np.where(some, size, 1), 0.0), np.where(some, ec / np.where(some, size, 1), 1.0)
    b = r.box
    best = {}
    for part, a, v, at in r.corner_pairs():
        along, across = er[a] * row[v] + ec[a] * col[v], ec[a] * row[v] - er[a] * col[v]
        lu, hu = np.minimum.reduceat(along, at), np.maximum.reduceat(along, at)
        lv, hv = np.minimum.reduceat(across, at), np.maximum.reduceat(across, at)
        k = a[at]                                          # the edge itself
        elem = np.repeat(np.arange(part.start, part.stop), count[part])
        grow = np.abs(er[k]) + np.abs(ec[k])
        for name, g in (("solid", grow), ("points", 0.0)):
            u, w = hu - lu + g, hv - lv + g
            area = u * w
            start = np.cumsum(count[part]) - count[part]
            least = np.minimum.reduceat(area, start)[elem - part.start]
            pick = np.flatnonzero(area <= least * (1 + 1e-12) + 1e-300)
            _, one = np.unique(elem[pick], return_index=True)
            pick = pick[one]
            best.setdefault(name, []).append((u[pick], w[pick], er[k[pick]], ec[k[pick]], (lu + hu)[pick] / 2, (lv + hv)[pick] / 2))
            if name == "solid":
                out["feret_min"][part] = np.minimum(np.minimum.reduceat(np.minimum(u, w), start),
                                                    np.minimum(b["x1"] - b["x0"], b["y1"] - b["y0"])[part])
    h, w = (b["y1"] - b["y0"]).astype(np.float64), (b["x1"] - b["x0"]).astype(np.float64)
    for name, less, keys in (("solid", 0, ("rect_length", "rect_width", "rect_angle_deg")), ("points", 1, ("rect2_len1", "rect2_len2", "rect2_phi"))):
        u, v, dr, dc, cu, cv = (np.concatenate(c) for c in zip(*best[name]))
        upright = (h - less) * (w - less) <= u * v * (1 + 1e-9)          # the upright box is at least as small
        u, v = np.where(upright, w - less, u), np.where(upright, h - less, v)
        dr, dc = np.where(upright, 0.0, dr), np.where(upright, 1.0, dc)
        cr, cc = dr * cu + dc * cv, dc * cu - dr * cv
        cr, cc = np.where(upright, (b["y0"] + b["y1"] - 1) / 2, cr), np.where(upright, (b["x0"] + b["x1"] - 1) / 2, cc)
        turn = v > u
        u, v, dr, dc = np.where(turn, v, u), np.where(turn, u, v), np.where(turn, dc, dr), np.where(turn, -dr, dc)
        flip = (dc < 0) | ((dc == 0) & (dr < 0))
        angle = np.arctan2(np.where(flip, -dr, dr), np.where(flip, -dc, dc))
        if not for_overlap:
            angle = np.where(u - v > 1e-9 * u, angle, np.nan)  # Equal sides have no long axis / 等辺なら長軸はない。
        if less:
            out.update(rect2_len1=u / 2, rect2_len2=v / 2, rect2_phi=_ccw(angle))
        else:
            out.update(rect_length=u, rect_width=v, rect_angle_deg=np.degrees(_ccw(angle)), rect_row=cr, rect_col=cc, rect_fill=r.area / (u * v))
    return out


@_gives("outer_radius outer_row outer_col", cost=1)
def _outer_circle(j):
    """Smallest circle round the pixel centres: from a circle through two or three corners, take in the corner farthest outside,
    choose the smallest circle of these four, and go on until none is outside. The radius only grows, so it ends."""
    r = j.r
    row, col, first, count = r.hull
    p = np.stack([row, col], 1).astype(np.float64)
    if not r.n:
        return {k: np.zeros(0) for k in ("outer_radius", "outer_row", "outer_col")}
    base = p[first]
    support = np.repeat(base[:, None], 3, 1)
    centre, radius = base.copy(), np.zeros(r.n)
    live = np.flatnonzero(count > 1)
    while live.size:
        n = count[live]
        at = np.cumsum(n) - n
        e = np.repeat(np.arange(len(live)), n)
        v = np.repeat(first[live] - at, n) + np.arange(int(n.sum()))
        d = np.hypot(*(p[v] - centre[live][e]).T)
        most = np.maximum.reduceat(d, at)
        out = most > radius[live] * (1 + 1e-12) + 1e-9
        far = np.flatnonzero(d >= most[e])
        _, one = np.unique(e[far], return_index=True)
        new = p[v[far[one]]]
        live, new = live[out], new[out]
        if not live.size:
            break
        four = np.concatenate([support[live], new[:, None]], 1)
        centre[live], radius[live], support[live] = _circle_of_four(four)
    return {"outer_radius": radius + 0.5, "outer_row": centre[:, 0], "outer_col": centre[:, 1]}


def _circle_of_four(q):
    """Smallest circle round four points, for many quadruples: ``centre, radius, three points that carry it``."""
    tries = []
    for a, b in ((0, 3), (1, 3), (2, 3)):
        c = (q[:, a] + q[:, b]) / 2
        tries.append((c, np.hypot(*(q[:, a] - c).T), (a, b, b)))
    for a, b in ((0, 1), (0, 2), (1, 2)):
        o = q[:, 3]
        u, v = q[:, a] - o, q[:, b] - o
        d = 2 * (u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0])
        uu, vv = (u * u).sum(1), (v * v).sum(1)
        with np.errstate(divide="ignore", invalid="ignore"):
            c = np.stack([(v[:, 1] * uu - u[:, 1] * vv) / d, (u[:, 0] * vv - v[:, 0] * uu) / d], 1)
        bad = d == 0
        c[bad] = 0
        tries.append((o + c, np.where(bad, np.inf, np.hypot(c[:, 0], c[:, 1])), (a, b, 3)))
    centres, radii = np.stack([t[0] for t in tries], 1), np.stack([t[1] for t in tries], 1)
    reach = np.sqrt(((q[:, None] - centres[:, :, None]) ** 2).sum(-1)).max(-1)
    cost = np.where(reach <= radii * (1 + 1e-10) + 1e-10, radii, np.inf)
    k = np.argmin(cost, 1)
    i = np.arange(len(q))
    return centres[i, k], radii[i, k], q[i[:, None], np.array([t[2] for t in tries])[k]]


@_gives("dist_mean dist_deviation roundness num_sides", cost=2)
def _border_distance(j):
    r = j.r
    mean, dev = np.zeros(r.n), np.zeros(r.n)
    for part, s in r.portions():
        rim = s.rim
        e, _, y, x = (v[rim] for v in s.pixels)
        d = np.hypot(y - s.centre[1][e], x - s.centre[2][e])
        n = np.bincount(e, minlength=s.n)
        mean[part] = np.bincount(e, d, s.n) / n
        dev[part] = np.sqrt(np.bincount(e, (d - mean[part][e]) ** 2, s.n) / n)
    quotient = _ratio(mean, np.where(dev > 1e-12 * mean, dev, 0.0))
    return {"dist_mean": mean, "dist_deviation": dev, "roundness": np.where(mean > 0, 1 - _ratio(dev, mean), np.nan),
            "num_sides": 1.4111 * quotient ** 0.4724}


@_gives("inner_radius inner_row inner_col", cost=2)
def _inner_circle(j):
    r = j.r
    out = np.zeros((3, r.n))
    b = r.box
    room = (b["y1"] - b["y0"] + 2) * (b["x1"] - b["x0"] + 2)
    for part, s in r.portions(room):
        d = s.depth()
        most = np.maximum.reduceat(d, s.first_pixel)
        hit = np.flatnonzero(d >= most[s.pixels[0]] - 1e-9)
        _, one = np.unique(s.pixels[0][hit], return_index=True)
        at = hit[one]                                     # the uppermost, then the leftmost of the best places
        out[:, part] = most - 0.5, s.pixels[2][at], s.pixels[3][at]
    return dict(zip(("inner_radius", "inner_row", "inner_col"), out))


@_gives("rectangularity", cost=2)
def _rectangularity(j):
    """1 - |region xor rectangle| / rectangle, for the rectangle with the same moments; along the axes and along the smallest
    rectangle, the better of the two (a square has no axes)."""
    r, a = j.r, j.r.area
    m20, m02, m11 = (r.moment(p, q) / a for p, q in ((2, 0), (0, 2), (1, 1)))
    _, _, angle = _axes(m20, m02, m11)
    box = -_calipers(j, for_overlap=True)["rect_angle_deg"]
    best = np.zeros(r.n)
    for t in (np.nan_to_num(angle), np.radians(np.nan_to_num(box))):
        c, s = np.cos(t), np.sin(t)
        half_u = np.sqrt(3 * (m02 * c * c + 2 * m11 * s * c + m20 * s * s + 1 / 12))
        half_v = np.sqrt(3 * np.maximum(m02 * s * s - 2 * m11 * s * c + m20 * c * c + 1 / 12, 0))
        size = 4 * half_u * half_v
        for part, q in r.portions():
            e, _, y, x = q.pixels
            dy, dx = y - q.centre[1][e], x - q.centre[2][e]
            cc, ss = c[part][e], s[part][e]
            inside = (np.abs(dx * cc + dy * ss) <= half_u[part][e]) & (np.abs(dy * cc - dx * ss) <= half_v[part][e])
            common = np.bincount(e, inside, q.n)
            best[part] = np.maximum(best[part], 1 - (q.area + size[part] - 2 * common) / size[part])
    return {"rectangularity": np.clip(best, 0.0, 1.0)}


def _one_by_one(j, names, measure, easy=None):
    """Items that are measured region by region, equal shapes only once; says beforehand when that will take long."""
    r = j.r
    out = np.full((len(names), r.n), np.nan)
    b = r.box
    todo = np.arange(r.n)
    if easy is not None:
        done, values = easy
        out[:, done] = values[:, done]
        todo = np.flatnonzero(~done)
    ends = np.append(r.first[1:], len(r.elem)) if r.n else r.first
    seen: dict = {}
    clock = j.once(("clock", *names), lambda: {"spent": 0.0, "count": 0, "told": False})             # one for all portions
    begun = time.perf_counter() - clock["spent"]
    for count, i in enumerate(todo.tolist()):
        a, e = int(r.first[i]), int(ends[i])
        rows, low, high = r.y[a:e] - b["y0"][i], r.start[a:e] - b["x0"][i], r.end[a:e] - b["x0"][i]
        key = rows.tobytes() + low.tobytes() + high.tobytes()
        if key not in seen:
            seen[key] = measure(rows, low, high)
        out[:, i] = seen[key]
        if not clock["told"] and not count % 16:
            spent = time.perf_counter() - begun
            need = spent / (clock["count"] + count + 1) * len(todo) * j.share
            if spent > 0.5 and need > _HEAVY_SECONDS:
                warnings.warn("%s: %s are measured region by region; %d regions will take about %d seconds. Choose regions first "
                              "(only=, or a condition on area) or leave these items out" % (
                                  j.op, " / ".join(names), round(len(todo) * j.share), round(need)), stacklevel=2)
                clock["told"] = True
    clock["spent"], clock["count"] = time.perf_counter() - begun, clock["count"] + len(todo)
    return dict(zip(names, out))


def _runset(rows, low, high):
    from realrun import family_of, from_labels, only
    del family_of
    shape = (int(rows.max()) + 1, int(high.max()))
    steps = np.zeros((shape[0], shape[1] + 1), np.int32)
    np.add.at(steps, (rows, low), 1)
    np.add.at(steps, (rows, high), -1)
    return only(from_labels((np.cumsum(steps, 1)[:, :-1] > 0).astype(np.int32)))


@_gives("inner_width inner_height", cost=3)
def _inner_rectangle(j):
    from realrun import inner_rectangle1
    b = j.r.box
    w, h = b["x1"] - b["x0"], b["y1"] - b["y0"]

    def measure(rows, low, high):
        found = inner_rectangle1(_runset(rows, low, high))
        return found["cols"][1] - found["cols"][0], found["rows"][1] - found["rows"][0]
    return _one_by_one(j, ("inner_width", "inner_height"), measure, (j.r.area == w * h, np.stack([w, h]).astype(np.float64)))


@_gives("thickness_mean thickness_max", cost=3)
def _thickness(j):
    from realrun import region_thickness

    def measure(rows, low, high):
        t = region_thickness(_runset(rows, low, high))[0]
        t = t[t > 0]
        return (float(t.mean()), float(t.max())) if t.size else (math.nan, math.nan)
    return _one_by_one(j, ("thickness_mean", "thickness_max"), measure)


@_gives("moments_m11 moments_m20 moments_m02 moments_ia moments_ib moments_m21 moments_m12 moments_m03 moments_m30 "
        "moments_m11_invar moments_m20_invar moments_m02_invar moments_m21_invar moments_m12_invar moments_m03_invar "
        "moments_m30_invar moments_phi1 moments_phi2 moments_i1 moments_i2 moments_i3 moments_i4 "
        "moments_psi1 moments_psi2 moments_psi3 moments_psi4 hu1 hu2 hu3 hu4 hu5 hu6 hu7")
def _moments(j):
    r = j.r
    a = r.area.astype(np.float64)
    m = {(p, q): r.moment(p, q) for p, q in ((1, 1), (2, 0), (0, 2), (2, 1), (1, 2), (0, 3), (3, 0))}
    out = {"moments_m%d%d" % k: v for k, v in m.items()}
    h = (m[2, 0] + m[0, 2]) / 2
    root = np.sqrt(np.maximum(h * h - m[2, 0] * m[0, 2] + m[1, 1] ** 2, 0))
    out["moments_ia"], out["moments_ib"] = h + root, h - root
    for k, v in m.items():
        out["moments_m%d%d_invar" % k] = v / a ** (2 if sum(k) == 2 else 3)
    s, d, x = (m[2, 0] + m[0, 2]) / a ** 2, (m[2, 0] - m[0, 2]) / a ** 2, m[1, 1] / a ** 2
    out["moments_phi1"], out["moments_phi2"] = s, d * d + 4 * x * x
    u20, u02, u11, u30, u03, u21, u12 = m[2, 0], m[0, 2], m[1, 1], m[3, 0], m[0, 3], m[2, 1], m[1, 2]
    one = u20 * u02 - u11 ** 2
    two = (u30 * u03 - u21 * u12) ** 2 - 4 * (u30 * u12 - u21 ** 2) * (u21 * u03 - u12 ** 2)
    three = u20 * (u21 * u03 - u12 ** 2) - u11 * (u30 * u03 - u21 * u12) + u02 * (u30 * u12 - u21 ** 2)
    four = (u30 ** 2 * u02 ** 3 - 6 * u30 * u21 * u11 * u02 ** 2 + 6 * u30 * u12 * u02 * (2 * u11 ** 2 - u20 * u02)
            + u30 * u03 * (6 * u20 * u11 * u02 - 8 * u11 ** 3) + 9 * u21 ** 2 * u20 * u02 ** 2 - 18 * u21 * u12 * u20 * u11 * u02
            + 6 * u21 * u03 * u20 * (2 * u11 ** 2 - u20 * u02) + 9 * u12 ** 2 * u20 ** 2 * u02 - 6 * u12 * u03 * u11 * u20 ** 2
            + u03 ** 2 * u20 ** 3)
    for i, (v, power) in enumerate(((one, 4), (two, 10), (three, 7), (four, 11)), 1):
        out["moments_i%d" % i], out["moments_psi%d" % i] = v, v / a ** power
    # Hu's seven from the pixel centres, x the column and y the row, as OpenCV and the existing moments_hu have them (scikit-image swaps
    # the axes: its 7th has the other sign; realrun.hu_moments takes pixels as squares: 1 / (6 area) more in the first)
    n20, n02, n11 = u02 / a ** 2, u20 / a ** 2, u11 / a ** 2
    n30, n03, n21, n12 = (v / a ** 2.5 for v in (u03, u30, u12, u21))
    p, q, f, g = n30 + n12, n21 + n03, n30 - 3 * n12, 3 * n21 - n03
    out["hu1"], out["hu2"], out["hu3"], out["hu4"] = n20 + n02, (n20 - n02) ** 2 + 4 * n11 ** 2, f * f + g * g, p * p + q * q
    out["hu5"] = f * p * (p * p - 3 * q * q) + g * q * (3 * p * p - q * q)
    out["hu6"] = (n20 - n02) * (p * p - q * q) + 4 * n11 * p * q
    out["hu7"] = g * p * (p * p - 3 * q * q) - f * q * (3 * p * p - q * q)
    return out


# ---- space ------------------------------------------------------------------------------------------------------------ #
@_gives("voxel_count volume z y x z_min z_max y_min y_max x_min x_max size_z size_y size_x box_fill touches_border "
        "equivalent_diameter", (3,))
def _basic3(j):
    r, b = j.r, j.r.box
    sz, sy, sx = j.spacing or (1.0, 1.0, 1.0)
    d, h, w = (b[k + "1"] - b[k + "0"] for k in "zyx")
    volume = r.area * (sz * sy * sx)
    out = {**{k + "_min": b[k + "0"] for k in "zyx"}, **{k + "_max": b[k + "1"] - 1 for k in "zyx"}}
    border = (b["z0"] == 0) | (b["y0"] == 0) | (b["x0"] == 0)
    border |= (b["z1"] == r.shape[0]) | (b["y1"] == r.shape[1]) | (b["x1"] == r.shape[2])
    return {**out, "voxel_count": r.area, "volume": volume, "z": r.centre[0], "y": r.centre[1], "x": r.centre[2], "size_z": d * sz,
            "size_y": h * sy, "size_x": w * sx, "box_fill": r.area / (d * h * w), "touches_border": border,
            "equivalent_diameter": np.cbrt(6 * volume / math.pi)}


def _direction_shares(steps: np.ndarray) -> np.ndarray:
    """Share of all directions in space that lie nearest to each of the axes *steps* (their cells on the sphere)."""
    n = 200000
    k = np.arange(n) + 0.5
    z = 1 - 2 * k / n
    ring = np.sqrt(1 - z * z)
    turn = k * (math.pi * (3 - math.sqrt(5)))
    points = np.stack([ring * np.cos(turn), ring * np.sin(turn), z], 1)
    unit = steps / np.linalg.norm(steps, axis=1)[:, None]
    return np.bincount(np.argmax(np.abs(points @ unit.T), 1), minlength=len(steps)) / n


@_gives("surface_area_crofton sphericity_crofton", (3,))
def _surface(j):
    r = j.r
    sp = np.array(j.spacing or (1.0, 1.0, 1.0))
    steps = [(0, 0, 1)] + [(0, 1, k) for k in (-1, 0, 1)] + [(1, i, k) for i in (-1, 0, 1) for k in (-1, 0, 1)]
    if np.all(sp == sp[0]):                                # the weights of realrun.surface_area_crofton
        axis, edge = 0.0915558, 0.0739612
        share = np.array([(axis, edge, (1 - 3 * axis - 6 * edge) / 4)[sum(map(abs, s)) - 1] for s in steps])
    else:
        share = _direction_shares(np.array(steps) * sp)
    total = np.zeros(r.n)
    for s, w in zip(steps, share):
        total += w * (r.area - r.shared(*s)) / np.linalg.norm(np.array(s) * sp)
    surface = 4 * total * sp.prod()
    return {"surface_area_crofton": surface, "sphericity_crofton": math.pi ** (1 / 3) * (6 * r.area * sp.prod()) ** (2 / 3) / surface}


@_gives("cavities tunnels connect_num euler_number", (3,))
def _topology3(j):
    r = j.r
    return {"cavities": r.holes, "connect_num": r.pieces, "euler_number": r.euler3, "tunnels": r.pieces + r.holes - r.euler3}


@_gives("axis1 axis2 axis3 axis1_z axis1_y axis1_x axis3_z axis3_y axis3_x linearity planarity isotropy elongation form", (3,))
def _axes3(j):
    r = j.r
    names = ("axis1", "axis2", "axis3", "axis1_z", "axis1_y", "axis1_x", "axis3_z", "axis3_y", "axis3_x", "linearity", "planarity",
             "isotropy", "elongation")
    if not r.n:
        return {**{k: np.zeros(0) for k in names}, "form": np.zeros(0, "<U5")}
    sp = np.array(j.spacing or (1.0, 1.0, 1.0))
    c = r.spread3 / r.area[:, None, None] * np.outer(sp, sp)
    solid, vectors = np.linalg.eigh(c + np.diag(sp ** 2 / 12))           # a voxel is a small box, not a point
    a3, a2, a1 = (2 * np.sqrt(5 * solid)).T
    l3, l2, l1 = np.maximum(np.linalg.eigvalsh(c), 0).T
    l1, l2, l3 = (np.where(v < 1e-12 * np.maximum(l1, 1e-300), 0.0, v) for v in (l1, l2, l3))
    out = {"axis1": a1, "axis2": a2, "axis3": a3, "linearity": _ratio(l1 - l2, l1), "planarity": _ratio(l2 - l3, l1),
           "isotropy": _ratio(l3, l1), "elongation": np.sqrt(_ratio(l1, l2))}
    for name, k, other in (("axis1", 2, a2), ("axis3", 0, a2)):
        v = vectors[:, :, k]
        v = v * np.sign(v[np.arange(r.n), np.argmax(np.abs(v) + np.array([2e-9, 1e-9, 0]), 1)])[:, None]
        mine = a1 if k == 2 else a3
        v = np.where((np.abs(mine - other) > 1e-9 * a1)[:, None], v, np.nan)
        out.update({"%s_%s" % (name, d): v[:, i] for i, d in enumerate("zyx")})
    long_, flat = a2 / a1 <= 2 / 3, a3 / a2 <= 2 / 3
    out["form"] = np.where(long_, np.where(flat, "blade", "long"), np.where(flat, "flat", "round"))
    return out


# ---- grey values, colour, texture --------------------------------------------------------------------------------------- #
def _values(j, picture):
    """Portions of regions with the value of *picture* at every pixel."""
    r = j.r
    flat = np.asarray(picture).reshape(-1, *picture.shape[r.ndim:])
    for part, s in r.portions():
        e, z, y, x = s.pixels
        yield part, s, e, flat[(z * r.shape[-2] + y) * r.shape[-1] + x].astype(np.float64)


_BOTH = (2, 3)
_PERCENT = {"p05_gray": 0.05, "p25_gray": 0.25, "median_gray": 0.5, "p75_gray": 0.75, "p95_gray": 0.95}


@_gives("mean_gray deviation_gray min_gray max_gray sum_gray", _BOTH, 2)
def _grey(j):
    r = j.r
    grey_rail = j.kept.get("grey_rail")
    total, dev, low, high = (np.zeros(r.n) for _ in range(4))
    for part, s, e, v in _values(j, j.grey()):
        f, n = s.first_pixel, s.area
        total[part] = np.add.reduceat(v, f)
        dev[part] = np.sqrt(np.add.reduceat((v - (total[part] / n)[e]) ** 2, f) / n)
        low[part], high[part] = np.minimum.reduceat(v, f), np.maximum.reduceat(v, f)
        if grey_rail is not None and high[part].max() >= grey_rail[0]:
            _grey_rails(j, v, f, n, part, s, high[part])
    return {"mean_gray": total / r.area, "deviation_gray": dev, "min_gray": low, "max_gray": high, "sum_gray": total}


def _grey_rails(job, values, first, sizes, part, runs, maxima):
    """上限に達した部品だけを記録する。 / Record only parts at or above the rail."""
    from image_gray import _CLIPPED_FRACTION_DENOMINATOR

    state = job.kept.get("grey_rail")
    ceiling, _, explicit = state
    hits = np.flatnonzero(maxima >= ceiling)
    if not hits.size:
        return
    if job.image.dtype.kind in "iu" and job.image.dtype.itemsize >= 8:
        _, z, y, x = runs.pixels
        values = job.image.reshape(-1)[(z * job.r.shape[-2] + y) * job.r.shape[-1] + x]
    counts = np.add.reduceat(values == ceiling, first)
    over = np.add.reduceat(values > ceiling, first) if explicit else None
    labels = job.r.labels[part]
    rows = job.kept.setdefault("saturation", {})
    for k in hits:
        at, size = int(counts[k]), int(sizes[k])
        above = int(over[k]) if over is not None else 0
        clipped = at * _CLIPPED_FRACTION_DENOMINATOR >= size
        if clipped or above:
            label = int(labels[k])
            rows[label] = {"label": label, "at_full_scale": at, "pixels": size,
                           "above_full_scale": above, "clipped": clipped}


_RING = 3


def _around(job) -> np.ndarray:
    """Mean grey value of the background up to ``_RING`` steps around each region of the picture. A pixel near two regions belongs to
    the nearer one, at the same distance to the first; where regions overlap, the first one covers the others."""
    r, grey = job.everyone, np.asarray(job.grey()).reshape(-1)
    size = tuple(n + 2 for n in r.shape)
    name = np.full(size, -1, np.int32)                       # -1 outside the picture, 0 background
    inner = (slice(1, -1),) * r.ndim
    name[inner] = 0
    steps = [int(np.prod(size[k + 1:])) for k in range(r.ndim)]
    flat = name.ravel()
    for part, s in r.portions():
        e, z, y, x = s.pixels
        at = ((z + 1) * size[-2] if r.ndim == 3 else 0) + y + 1
        at = at * size[-1] + x + 1
        free = flat[at] == 0
        flat[at[free][::-1]] = (np.arange(r.n)[part][e[free]] + 1)[::-1]
    edge = np.zeros(size, bool)
    for k in range(r.ndim):
        for shift in (slice(None, -2), slice(2, None)):
            near = list(inner)
            near[k] = shift
            edge[inner] |= name[tuple(near)] == 0
    edge &= name > 0
    front = np.flatnonzero(edge)
    del edge
    total, number, top = np.zeros(r.n + 1), np.zeros(r.n + 1), np.iinfo(np.int32).max
    for _ in range(_RING):
        near = np.concatenate([front + d for step in steps for d in (-step, step)])
        whose = np.tile(flat[front], 2 * r.ndim)
        free = flat[near] == 0
        near, whose = near[free], whose[free]
        flat[near] = top
        np.minimum.at(flat, near, whose)
        front = np.unique(near)
        if not len(front):
            break
        at = np.unravel_index(front, size)
        v = grey[np.ravel_multi_index(tuple(a - 1 for a in at), r.shape)].astype(np.float64)
        good = np.isfinite(v)
        total += np.bincount(flat[front][good], v[good], minlength=r.n + 1)
        number += np.bincount(flat[front][good], minlength=r.n + 1)
    return _ratio(total, number)[1:]


@_gives("contrast_gray", _BOTH, 2)
def _contrast(j):
    ring = j.once("around", lambda: _around(j))
    return {"contrast_gray": _grey(j)["mean_gray"] - ring[np.searchsorted(j.everyone.labels, j.r.labels)]}


@_gives(" ".join(_PERCENT), _BOTH, 2)
def _percentiles(j):
    out = {k: np.zeros(j.r.n) for k in _PERCENT}
    for part, s, e, v in _values(j, j.grey()):
        v = v[np.lexsort((v, e))]
        for name, share in _PERCENT.items():
            at = share * (s.area - 1)
            low = np.floor(at).astype(np.int64)
            a = v[s.first_pixel + low]
            b = v[s.first_pixel + np.minimum(low + 1, s.area - 1)]
            out[name][part] = a + (b - a) * (at - low)
    return out


@_gives("entropy_gray anisotropy_gray", _BOTH, 2)
def _entropy(j):
    out = {"entropy_gray": np.zeros(j.r.n), "anisotropy_gray": np.zeros(j.r.n)}
    for part, s, e, v in _values(j, j.levels()):
        code, n = np.unique(e * 256 + np.clip(np.floor(v + 0.5), 0, 255).astype(np.int64), return_counts=True)
        e = code >> 8
        share = n / s.area[e]
        bits = -share * np.log2(share)
        before = np.cumsum(n) - n
        before = (before - before[np.searchsorted(e, np.arange(s.n))][e]) / s.area[e]
        whole = np.bincount(e, bits, s.n) + 0.0
        out["entropy_gray"][part] = whole
        out["anisotropy_gray"][part] = _ratio(np.bincount(e, np.where(before < 0.5, bits, 0.0), s.n), whole)
    return out


@_gives("fuzzy_entropy fuzzy_perimeter", (2,), 2)
def _fuzzy(j):
    out = {"fuzzy_entropy": np.zeros(j.r.n), "fuzzy_perimeter": np.zeros(j.r.n)}
    for part, s, e, v in _values(j, j.levels()):
        t = np.clip(v / 255.0, 0, 1)
        t = np.where(t <= 0.5, 2 * t * t, 1 - 2 * (1 - t) ** 2)
        with np.errstate(divide="ignore", invalid="ignore"):
            bits = -np.where(t > 0, t * np.log2(t), 0.0) - np.where(t < 1, (1 - t) * np.log2(1 - t), 0.0)
        out["fuzzy_entropy"][part] = np.bincount(e, bits, s.n) / s.area
        for step in ((0, 1), (1, 0)):
            a, b = s.neighbours(*step)
            out["fuzzy_perimeter"][part] += np.bincount(e[a], np.abs(t[a] - t[b]), s.n)
    return out


@_gives("row_gray col_gray ra_gray rb_gray phi_gray alpha_gray beta_gray plane_deviation moments_row_gray moments_col_gray", (2,), 2)
def _grey_place(j):
    out = {k: np.full(j.r.n, np.nan) for k in ("row_gray", "col_gray", "ra_gray", "rb_gray", "phi_gray", "alpha_gray", "beta_gray",
                                               "plane_deviation", "moments_row_gray", "moments_col_gray")}
    for part, s, e, v in _values(j, j.grey()):
        a = s.area
        dy, dx = s.pixels[2] - s.centre[1][e], s.pixels[3] - s.centre[2][e]

        def total(w):
            return np.bincount(e, w, s.n)
        mass = total(v)
        fair = (np.minimum.reduceat(v, s.first_pixel) >= 0) & (mass > 0)          # a negative weight has no centre of gravity
        mass = np.where(fair, mass, np.nan)
        gy, gx = total(v * dy) / mass, total(v * dx) / mass
        ey, ex = dy - gy[e], dx - gx[e]
        big, small, angle = _axes(total(v * ey * ey) / mass, total(v * ex * ex) / mass, total(v * ex * ey) / mass)
        d = v - (total(v) / a)[e]
        my, mx = total(dy * d), total(dx * d)
        m20, m02, m11 = s.moment(2, 0), s.moment(0, 2), s.moment(1, 1)
        det = m20 * m02 - m11 * m11
        det = np.where(det > 1e-9 * m20 * m02, det, np.nan)                       # the pixels lie on one line: no plane
        alpha, beta = (my * m02 - m11 * mx) / det, (m20 * mx - my * m11) / det
        for k, val in {"row_gray": s.centre[1] + gy, "col_gray": s.centre[2] + gx, "ra_gray": 2 * np.sqrt(big), "rb_gray": 2 * np.sqrt(small),
                       "phi_gray": _ccw(angle), "alpha_gray": alpha, "beta_gray": beta, "moments_row_gray": my / a / a,
                       "moments_col_gray": mx / a / a,
                       "plane_deviation": np.sqrt(total((d - alpha[e] * dy - beta[e] * dx) ** 2) / a)}.items():
            out[k][part] = val
    return out


@_gives("texture_energy texture_contrast texture_correlation texture_homogeneity", (2,), 2)
def _texture(j):
    """``image_gray.gen_cooc_matrix`` (8 levels) with ``cooc_feature_matrix`` in the 4 directions, averaged."""
    names = ("energy", "contrast", "correlation", "homogeneity")
    out = {k: np.zeros(j.r.n) for k in names}
    seen = {k: np.zeros(j.r.n) for k in names}
    for part, s, e, v in _values(j, j.levels()):
        q = np.clip(np.rint(v / 255.0 * 7), 0, 7).astype(np.int64)
        for dy, dx in ((0, 1), (1, -1), (1, 0), (1, 1)):
            a, b = s.neighbours(dy, dx)
            if dy:                                         # the existing directions go up, not down
                a, b = b, a
            at, qa, qb = e[a], q[a], q[b]

            def total(w=None):
                return np.bincount(at, w, s.n)
            n = total()
            code, times = np.unique(at * 64 + qa * 8 + qb, return_counts=True)
            ma, mb = _ratio(total(qa), n), _ratio(total(qb), n)
            va, vb = _ratio(total(qa * qa), n) - ma * ma, _ratio(total(qb * qb), n) - mb * mb
            one = {"energy": _ratio(np.bincount(code >> 6, times.astype(np.float64) ** 2, s.n), n.astype(np.float64) ** 2),
                   "contrast": _ratio(total((qa - qb) ** 2), n), "homogeneity": _ratio(total(1 / (1 + np.abs(qa - qb))), n),
                   "correlation": _ratio(_ratio(total(qa * qb), n) - ma * mb, np.where((va > 1e-12) & (vb > 1e-12), np.sqrt(np.maximum(va * vb, 0)), 0))}
            for k in names:
                good = np.isfinite(one[k])
                out[k][part] += np.where(good, one[k], 0)
                seen[k][part] += good
    return {"texture_" + k: _ratio(out[k], seen[k]) for k in names}


@_gives("mean_r mean_g mean_b deviation_r deviation_g deviation_b", _BOTH, 2)
def _colour(j):
    mean, dev = np.zeros((3, j.r.n)), np.zeros((3, j.r.n))
    for part, s, e, v in _values(j, j.image[..., :3]):
        for c in range(3):
            mean[c, part] = np.add.reduceat(v[:, c], s.first_pixel) / s.area
            dev[c, part] = np.sqrt(np.add.reduceat((v[:, c] - mean[c, part][e]) ** 2, s.first_pixel) / s.area)
    return {**{"mean_" + k: mean[i] for i, k in enumerate("rgb")}, **{"deviation_" + k: dev[i] for i, k in enumerate("rgb")}}


@_gives("hue saturation hue_spread", _BOTH, 2)
def _hue(j):
    """The hue as the direction of the summed colour vectors, so that grey pixels do not count and red does not split at 0."""
    out = {k: np.zeros(j.r.n) for k in ("hue", "saturation", "hue_spread")}
    for part, s, e, v in _values(j, j.image[..., :3]):
        most, least = v.max(1), v.min(1)
        alpha, beta = v[:, 0] - (v[:, 1] + v[:, 2]) / 2, math.sqrt(3) / 2 * (v[:, 1] - v[:, 2])
        a, b, strength = (np.bincount(e, w, s.n) for w in (alpha, beta, np.hypot(alpha, beta)))
        length = np.hypot(a, b)
        clear = length > 1e-9 * np.maximum(np.bincount(e, most, s.n), 1e-300)
        out["hue"][part] = np.where(clear, np.degrees(np.arctan2(b, a)) % 360.0, np.nan)
        # hues that cancel out have no mean hue but the largest spread; only a grey region has neither
        coloured = strength > 1e-9 * np.maximum(np.bincount(e, most, s.n), 1e-300)
        out["hue_spread"][part] = np.where(coloured, 1 - _ratio(length, strength), np.nan)
        out["saturation"][part] = np.bincount(e, np.where(most > 0, (most - least) / np.where(most > 0, most, 1), 0.0), s.n) / s.area
    return out


# ---- relation to a sample region ----------------------------------------------------------------------------------------- #
@_gives("pattern_distance_center pattern_overlap pattern_overlap_share", (2,), 2)
def _pattern_place(j):
    y, x = np.nonzero(j.pattern)
    common = np.zeros(j.r.n)
    for part, s, e, v in _values(j, j.pattern):
        common[part] = np.bincount(e, v, s.n)
    return {"pattern_distance_center": np.hypot(j.r.centre[1] - y.mean(), j.r.centre[2] - x.mean()), "pattern_overlap": common,
            "pattern_overlap_share": common / j.r.area}


@_gives("pattern_distance pattern_distance_max", (2,), 2)
def _pattern_gap(j):
    from scipy.ndimage import distance_transform_cdt, distance_transform_edt
    p = np.pad(j.pattern, 1)
    away = ~j.pattern | (p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:])          # everything but the border of the sample
    out = {}
    for name, make in (("pattern_distance", distance_transform_edt), ("pattern_distance_max", lambda v: distance_transform_cdt(v, "chessboard"))):
        field = j.once(name, lambda make=make: make(away))
        out[name] = np.zeros(j.r.n)
        for part, s, e, v in _values(j, field):
            out[name][part] = np.minimum.reduceat(np.where(s.rim, v, np.inf), s.first_pixel)
    return out


@_gives("pattern_fits pattern_covers", (2,), 3)
def _pattern_fit(j):
    from scipy.signal import fftconvolve
    y, x = np.nonzero(j.pattern)
    tool = j.pattern[y.min():y.max() + 1, x.min():x.max() + 1].astype(np.float64)
    b = j.r.box
    small = (b["y1"] - b["y0"] < tool.shape[0]) | (b["x1"] - b["x0"] < tool.shape[1]) | (j.r.area < len(y))

    def measure(rows, low, high):
        mask = np.zeros((int(rows.max()) + 1, int(high.max())))
        for r, a, e in zip(rows.tolist(), low.tolist(), high.tolist()):
            mask[r, a:e] = 1
        places = fftconvolve(mask, tool[::-1, ::-1], "valid") > len(y) - 0.5
        if not places.any():
            return 0.0, 0.0
        return 1.0, float((fftconvolve(places.astype(np.float64), tool) > 0.5).sum() / mask.sum())
    found = _one_by_one(j, ("pattern_fits", "pattern_covers"), measure, (small, np.zeros((2, j.r.n))))
    return {"pattern_fits": found["pattern_fits"] > 0, "pattern_covers": found["pattern_covers"]}


# --------------------------------------------------------------------------------------------------------------------- #
# Names                                                                                                                 #
# --------------------------------------------------------------------------------------------------------------------- #
def _known(ndim: int, job=None) -> list:
    """The items that can be measured, in the order of the dictionary."""
    names = [n for n, d in _GIVES if d == ndim]
    names = [n for n in ITEMS if n in set(names)]
    if job is not None:
        names = [n for n in names if _lacks(n, job) is None]
    return names


def _lacks(name: str, job: _Job) -> Optional[str]:
    need = ITEMS[name].needs
    if need == "image" and job.image is None:
        return "needs the picture: pass image="
    if need == "color" and (job.image is None or job.image.ndim != job.r.ndim + 1):
        return "needs a colour picture (H, W, 3): pass image="
    if need == "pattern" and job.pattern is None:
        return "needs a sample region: pass pattern="
    return None


#: names of HALCON that a condition may use; the tables show ours
_ALIASES = {"row1": "row_min", "row2": "row_max", "column1": "col_min", "column2": "col_max", "column": "col"}


#: How the window with the table of regions calls the same items (``fullseye_view_conditions.ITEM_OF``): a condition copied there is read here.
_WINDOW_NAMES = {
    "euler": "euler_number", "x": "col", "y": "row", "box_x": "col_min", "box_y": "row_min", "box_w": "width", "box_h": "height", "rect_x":
    "rect_col", "rect_y": "rect_row", "border": "touches_border", "mean": "mean_gray", "min": "min_gray", "max": "max_gray", "deviation":
    "deviation_gray", "contrast": "contrast_gray", "red": "mean_r", "green": "mean_g", "blue": "mean_b"}


def _ours(name: str) -> str:
    return _ALIASES.get(name, name)


def _named(cond, job: _Job) -> tuple:
    """The columns that *cond* asks for, under the names that it uses."""
    asked = [n for n in cond.names if n != "label"]
    cols, _ = _measure(job, [_ours(n) for n in asked])
    return {"label": job.r.labels, **{n: cols[_ours(n)] for n in asked}}


def _check_name(name: Any, job: _Job) -> str:
    known = _known(job.r.ndim)
    if name in known:
        why = _lacks(name, job)
        if why:
            raise ValueError(f"{job.op}: {name!r} {why}")
        return name
    if name in ITEMS:
        twin = {"area": "volume", "volume": "area", "circularity": "sphericity_crofton", "sphericity_crofton": "circularity",
                "extent": "box_fill", "box_fill": "extent"}.get(name)
        raise ValueError(f"{job.op}: {name!r} is not defined for {job.r.ndim}-D regions" + (f"; there it is {twin!r}" if twin else ""))
    near = [n for n in known if ITEMS[n].halcon == name] + difflib.get_close_matches(str(name), known, 4, 0.6)
    if near:
        raise ValueError(f"{job.op}: unknown item {name!r} (did you mean {' / '.join(dict.fromkeys(near))}?). object_items() lists all "
                         f"{len(known)}; the groups are {', '.join(GROUPS)}")
    raise ValueError(f"{job.op}: unknown item {name!r}. Groups: {', '.join(GROUPS)}; the items are {', '.join(known)}")


def _wanted(features: Any, job: _Job) -> list:
    """Item names of a request made of groups and names; without one, basic and shape."""
    if isinstance(features, str):
        features = features.replace(",", " ").split()
    out = []
    for f in ("basic", "shape") if features is None else features:
        if f == "all":
            out += _known(job.r.ndim, job)
        elif f in GROUPS:
            mine = [n for n in _known(job.r.ndim) if ITEMS[n].group == f]
            if not mine:
                raise ValueError(f"{job.op}: the group {f!r} has no items for {job.r.ndim}-D regions")
            why = [_lacks(n, job) for n in mine]
            if all(why):
                raise ValueError(f"{job.op}: the group {f!r} {why[0]}")
            out += [n for n, w in zip(mine, why) if w is None and ITEMS[n].default]
        elif f != "label":
            out.append(_check_name(f, job))
    return list(dict.fromkeys(out))


def _in_portions(job: _Job):
    """The job in portions of some 25,000 runs, so that only the answer grows with the number of regions."""
    r = job.r
    ends = np.append(r.first[1:], len(r.elem))
    lo = 0
    while True:
        hi = max(lo + 1, int(np.searchsorted(ends, (r.first[lo] if r.n else 0) + _PORTION, "right"))) if r.n else 0
        if lo == 0 and hi == r.n and r.start.dtype == np.int64:
            yield job, slice(None)
            return
        part = _Job(r.cut(lo, hi), job.image, job.spacing, job.pattern, job.op)
        part.notes, part.kept, part.everyone, part.share = job.notes, job.kept, job.everyone, r.n / max(1, hi - lo)
        yield part, slice(lo, hi)
        del part
        lo = hi
        if lo >= r.n:
            return


def _nothing(job: _Job) -> _Job:
    """One pixel to measure instead of no region at all: its columns, cut to length 0, have the right kinds."""
    one = np.ones((1,) * job.r.ndim, np.int32)
    image = None if job.image is None else np.zeros(one.shape + job.image.shape[job.r.ndim:], job.image.dtype)
    return _Job(regions_as_runs(one, job.op), image, job.spacing, None if job.pattern is None else one.astype(bool), job.op)


def _missing_sampled_axes(job, raw):
    """Remove unsupported directions from the requested columns / 求めた列のうち、画素で区別できない向きを欠測にする。"""
    axes = raw.keys() & {"orientation_deg", "phi", "orientation", "direction_deg", "phi_gray"}
    boxes = raw.keys() & {"rect_angle_deg", "rect2_phi"}
    if job.r.ndim != 2 or not (axes or boxes):
        return
    r = job.r
    large = r.area >= 3
    if not large.any():
        return
    b = r.box
    rr, cc, rc = r.moment(2, 0), r.moment(0, 2), r.moment(1, 1)
    width = np.minimum(b["x1"] - b["x0"], b["y1"] - b["y0"])
    possible = gap_within_sampling_bound(width, r.area, np.hypot(rr - cc, 2 * rc))
    present = np.logical_or.reduce([np.isfinite(raw[name]) for name in axes | boxes])
    ends = np.append(r.first[1:], len(r.elem))
    grey = job.grey() if "phi_gray" in axes else None
    for i in np.flatnonzero(possible & present & large):
        size = (b["y1"][i] - b["y0"][i], b["x1"][i] - b["x0"][i])
        steps = np.zeros((size[0], size[1] + 1), np.int32)
        run = slice(r.first[i], ends[i])
        row, left = r.y[run] - b["y0"][i], b["x0"][i]
        np.add.at(steps, (row, r.start[run] - left), 1)
        np.add.at(steps, (row, r.end[run] - left), -1)
        mask = np.cumsum(steps[:, :-1], axis=1) > 0
        if axes and isotropic_outline(mask, r.area[i], rr[i], cc[i], rc[i]):
            for name in axes - {"phi_gray"}:
                raw[name][i] = np.nan
            if grey is not None and np.isfinite(raw["phi_gray"][i]):
                part = grey[b["y0"][i]:b["y1"][i], left:b["x1"][i]][mask]
                if np.all(part == part[0]):
                    raw["phi_gray"][i] = np.nan
        if any(np.isfinite(raw[name][i]) for name in boxes) and isotropic_outline(
            mask, r.area[i], rr[i], cc[i], rc[i], square_box=True
        ):
            for name in boxes:
                raw[name][i] = np.nan


def _measure_raw(job: _Job, names: list) -> dict:
    if not job.r.n:
        return {n: np.asarray(v)[:0] for n, v in _measure_raw(_nothing(job), names).items()}
    raw: dict = {}
    for fn, _ in dict.fromkeys(_GIVES[n, job.r.ndim] for n in names):
        found = fn(job)
        raw.update({n: found[n] for n in names if n in found})
    _missing_sampled_axes(job, raw)
    return raw


def _measure_all(job: _Job, names: list) -> dict:
    """The raw columns, each an array of its own, filled portion by portion: only one portion exists twice."""
    raw: dict = {}
    for part, at in _in_portions(job):
        found = _measure_raw(part, names)
        del part
        for n in names:
            v = np.asarray(found.pop(n))
            if n not in raw:
                raw[n] = np.empty(job.r.n, v.dtype)
            elif raw[n].dtype != v.dtype:                      # texts of another length
                raw[n] = raw[n].astype(np.promote_types(raw[n].dtype, v.dtype))
            raw[n][at] = v
    return raw


def _measure(job: _Job, names: Iterable) -> tuple:
    """Columns (in the asked unit) and why values are missing: ``{name: [(reason, yes/no per region)]}``."""
    names = list(dict.fromkeys(names))
    raw = _measure_all(job, names)
    s = 1.0 if job.spacing is None or job.r.ndim == 3 else job.spacing[-1]        # the 3-D functions have used it already
    cols, lost, few = {}, {}, {}
    for n in names:
        item, v = ITEMS[n], np.asarray(raw.pop(n))
        if item.least not in few:
            few[item.least] = job.r.area < item.least          # one array for all items with this limit
        if v.dtype.kind == "f":
            v = v * s ** item.power if item.power and s != 1.0 else v
            empty = ~np.isfinite(v)
            small = few[item.least]
            if item.least > 1 and small.any():
                v[small] = np.nan
                lost[n] = [("fewer than %d pixels: too small to tell" % item.least, small)]
            empty &= ~small
            if empty.any():
                v[empty] = np.nan
                lost.setdefault(n, []).append((item.why or "not defined for this region", empty))
        elif v.dtype.kind == "U" and item.least > 1:
            small = few[item.least]
            if small.any():
                v = np.where(small, None, v.astype(object))
                lost[n] = [("fewer than %d pixels: too small to tell" % item.least, small)]
        cols[n] = v
    return cols, lost


def _spacing(spacing: Any, ndim: int, op: str):
    if spacing is None:
        return None
    v = getattr(spacing, "spacing", spacing)
    v = np.asarray(v, np.float64).reshape(-1)
    if v.size == 1:
        v = np.repeat(v, ndim)
    if v.size != ndim or not np.isfinite(v).all() or (v <= 0).any():
        raise ValueError(f"{op}: spacing must be one size > 0 or {ndim} of them, got {spacing!r}")
    if ndim == 2 and v[0] != v[1]:
        raise ValueError(f"{op}: the pixels are not square ({v[0]:g} x {v[1]:g}); resize the picture to square pixels first, "
                         "a length in both directions has no single scale otherwise")
    return tuple(float(x) for x in v)


def _job(regions, image, spacing, pattern, op) -> _Job:
    runs = regions_as_runs(regions, op)
    if image is not None:
        image = np.asarray(image)
        if image.dtype.kind not in "biuf":
            raise ValueError(f"{op}: the picture must hold numbers, got {image.dtype}")
        if image.shape[:runs.ndim] != runs.shape or not (image.ndim == runs.ndim or (image.ndim == runs.ndim + 1 and image.shape[-1] in (3, 4))):
            raise ValueError(f"{op}: the picture has the size {image.shape}, the regions belong to one of {runs.shape}")
    if pattern is not None:
        pattern = np.asarray(pattern) > 0
        if runs.ndim != 2 or pattern.shape != runs.shape or not pattern.any():
            raise ValueError(f"{op}: pattern must be a mask of the size {runs.shape} with at least one pixel")
    return _Job(runs, image, _spacing(spacing, runs.ndim, op), pattern, op)


def _narrow(job: _Job, only, op) -> _Job:
    if only is None:
        return job
    from blob2d import _chosen_labels
    chosen = _chosen_labels(only, job.r.labels, op)
    return _part(job, np.isin(job.r.labels, np.array(sorted(chosen), np.int64)))


def _part(job: _Job, keep) -> _Job:
    if keep.all():
        return job
    new = _Job(job.r.take(keep), job.image, job.spacing, job.pattern, job.op)
    new.notes, new.kept, new.everyone = job.notes, job.kept, job.everyone
    return new


def _order(sort: str, cols: dict) -> np.ndarray:
    """Row order for ``"area"`` (rising) or ``"-area"`` (falling); missing values last, equal ones by number."""
    v = cols[sort.lstrip("-")]
    if v.dtype.kind in "UO":
        text = np.array([str(x) if x is not None else "~" for x in v.tolist()], dtype=str)
        v = np.unique(text, return_inverse=True)[1]
    v = np.asarray(v, np.float64)
    return np.argsort(-v if sort.startswith("-") else v, kind="stable")


def _unit(name: str, job: _Job) -> str:
    base = "unit" if job.spacing is not None else ("px" if job.r.ndim == 2 else "voxel")
    return ITEMS[name].unit.replace("{L}", base)


def _as_table(job: _Job, cols: dict, lost: dict, sort) -> dict:
    labels = job.r.labels
    order = slice(None) if sort is None else _order(sort, {"label": labels, **cols})
    notes = list(job.notes)
    if job.spacing is None:
        notes.insert(0, "no spacing given: lengths, areas and volumes are in %s" % ("pixels" if job.r.ndim == 2 else "voxels, not in mm"))
    if not job.r.n:
        notes.append("there is no region")
    numbers = {id(hit): labels[hit] for parts in lost.values() for _, hit in parts}
    missing = {n: [{"reason": why, "labels": numbers[id(hit)]} for why, hit in parts] for n, parts in lost.items()}
    names = list(cols)
    ordered = {"label": labels[order], **{n: cols.pop(n)[order] for n in names}}                  # never two copies of the table
    return {"n": job.r.n, "columns": ["label", *names], "spacing": job.spacing, "units": {"label": "-", **{n: _unit(n, job) for n in names}},
            **ordered, "missing": missing, "notes": notes}


def _sort_name(sort, job):
    if sort is None:
        return []
    if not isinstance(sort, str):
        raise ValueError(f"{job.op}: sort is the name of an item, with a minus sign for falling order, got {sort!r}")
    return [] if sort.lstrip("-") == "label" else [_check_name(sort.lstrip("-"), job)]


# --------------------------------------------------------------------------------------------------------------------- #
# The four functions                                                                                                     #
# --------------------------------------------------------------------------------------------------------------------- #
def object_table(regions: Any, image: Any = None, features: str | list[str] | None = None, spacing: Any = None, only: Any = None,
                 sort: str | None = None, pattern: Any = None, *, full_scale: float | None = None) -> dict:
    """Measure every region of a picture or a volume: one row per region, one column per item, from area to texture.

    Region features as in HALCON's ``region_features`` and scikit-image's ``regionprops``, for all regions at once.

    Parameters
    ----------
    regions : array_like
        A label image (2-D whole numbers, 0 = background), a label volume (3-D), or regions that may overlap: a list of masks,
        an ``(N, H, W)`` bool array or a ``realrun.RunFamily``. The number of a region is its label, or its place in the list from 1.
    image : ndarray, optional
        The picture itself, grey or ``(H, W, 3)``, for the groups ``gray``, ``color`` and ``texture``.
    features : str or list, optional
        Groups and single items, for example ``"basic gray circularity"``. Groups: ``basic``, ``shape``, ``moments``, ``gray``,
        ``color``, ``texture``, ``pattern``; ``"all"`` takes all that is possible. Default ``basic`` and ``shape``. Only what is asked
        for is computed. :func:`object_items` explains each item.
    spacing : float or tuple, optional
        Size of a pixel, or ``(z, y, x)`` of a voxel, e.g. in mm. Lengths, areas and volumes are then in this unit; places stay in
        pixels. Without it everything is in pixels, and ``notes`` says so.
    only : int or list, optional
        Measure these numbers only, for example ``chosen`` of :func:`blob_select_at`.
    sort : str, optional
        Order of the rows: ``"area"`` rising, ``"-area"`` falling. Default by number.
    pattern : ndarray, optional
        A sample region (mask of the same size) for the group ``pattern``: distance, overlap, does it fit in.
    full_scale : float, optional
        灰色原画像の上限。上限に達した部品と超過を ``saturation`` に記録する。
        White level in stored grayscale sample units. Defaults to the integer type's ceiling.
        The table reports the labels and pixel shares of clipped parts when measuring grey
        means or sums, and reports samples above a declared full scale. RGB grey items use BT.601.

    Returns
    -------
    dict
        ``label`` and one array per item, all of length ``n``; ``columns`` (their order), ``units``, ``spacing``, ``notes`` and
        ``missing``: for each item with values that a region cannot have (``nan`` in the column) the reason and the numbers.
        Empty input (``regions`` with 0 regions) returns ``n = 0`` and empty columns (reason: there is nothing to measure).

    Notes
    -----
    A million regions of one pixel are measured in about a second (``basic``). Items that go region by region (``inner_width``,
    ``inner_height``, ``thickness_mean``, ``thickness_max``, ``pattern_fits``, ``pattern_covers``) are only computed when they are named,
    and a warning tells the time beforehand when it is more than ten seconds.

    ``width``, ``height``, ``ratio``, ``extent`` and some others change when a part is turned: see ``turning`` in :func:`object_items`.

    ``circularity`` is ``4 pi area / perimeter**2`` as in ``blob_features``. HALCON's quantity of that name is ``circularity_farthest``.

    Examples
    --------
    >>> import numpy as np
    >>> lab = np.zeros((40, 60), np.int32); lab[5:25, 5:15] = 1; lab[30, 30] = 2
    >>> t = object_table(lab, features="area height circularity")
    >>> t["area"].tolist(), t["height"].tolist()
    ([200.0, 1.0], [20.0, 1.0])
    >>> t["missing"]["circularity"][0]["labels"].tolist()
    [2]
    """
    job = _job(regions, image, spacing, pattern, "object_table")
    names = _wanted(features, job)
    extra = _sort_name(sort, job)
    job = _narrow(job, only, "object_table")
    if job.image is not None and job.image.ndim == job.r.ndim:
        from operator_options import rail

        state = rail(job.image, full_scale, job.op)
        if state[0] is not None:
            job.kept["grey_rail"] = state
    elif full_scale is not None:
        raise ValueError("object_table: full_scale requires a grayscale image")
    cols, lost = _measure(job, names + [n for n in extra if n not in names])
    table = _as_table(job, cols, lost, sort)
    if saturation := job.kept.get("saturation"):
        from image_gray import _report_full_scale

        rows = list(saturation.values())
        scale = job.kept["grey_rail"][1]
        table["saturation"] = rows
        table["full_scale"] = scale
        for key, selected in (
            ("at_full_scale", [row for row in rows if row["clipped"]]),
            ("above_full_scale", [row for row in rows if row["above_full_scale"]]),
        ):
            if selected:
                notice = _report_full_scale(
                    job.op, "both", scale,
                    sum(row[key] for row in selected) if key == "at_full_scale" else 0,
                    sum(row["pixels"] for row in selected),
                    sum(row[key] for row in selected) if key == "above_full_scale" else 0,
                    picture=job.image, part_count=len(selected),
                )
                table["notes"].append(notice["en"])
    table["columns"] = ["label", *names]
    for n in extra:
        if n not in names:
            del table[n], table["units"][n]
            table["missing"].pop(n, None)
    return table


def _periods(names) -> dict:
    return {n: ITEMS[_ours(n)].period for n in names if _ours(n) in ITEMS and ITEMS[_ours(n)].period}


_RANKED = ("top", "bottom", "nearest", "outlier")


def _ranks(node) -> bool:
    """Does the answer for one row depend on the other rows?"""
    if node[0] in ("and", "or", "then"):
        return any(_ranks(c) for c in node[1])
    return _ranks(node[1]) if node[0] == "not" else node[0] in _RANKED


def _cheap_part(cond, ndim: int):
    """The conditions joined by *and* that need no more than the runs, when asking them first cannot change the answer."""
    node = cond._node[1][0] if cond._node[0] == "then" else cond._node
    parts = node[1] if node[0] == "and" else (node,)
    if any(_ranks(p) for p in parts):
        return None
    cheap, dear = [], []
    for p in parts:
        names = selectcond.Condition(p).names
        (cheap if all(n == "label" or _GIVES[_ours(n), ndim][1] == 0 for n in names) else dear).append(p)
    if not cheap or not (dear or cond._node[0] == "then"):
        return None
    return selectcond.Condition(("and", tuple(cheap)) if len(cheap) > 1 else cheap[0])


def _by_number(node, job: _Job):
    """``like`` and ``nearest`` speak of a sample by its number; put the values of that region in its place."""
    k = node[0]
    if k in ("and", "or", "then"):
        return (k, tuple(_by_number(c, job) for c in node[1]))
    if k == "not":
        return (k, _by_number(node[1], job))
    if k in ("like", "nearest") and node[1][0] == "row":
        number = node[1][1]
        at = np.flatnonzero(job.r.labels == number)
        if not at.size:
            raise ValueError(f"{job.op}: the sample {number} of {k}(...) is not among the regions ({_have(job.r.labels)})")
        one = _part(job, job.r.labels == number)
        cols, lost = _measure(one, [_ours(n) for n in node[3] if n != "label"])
        cols, lost = ({n: d[_ours(n)] for n in node[3] if _ours(n) in d} for d in (cols, lost))
        for n in cols:
            if n in lost:
                raise ValueError(f"{job.op}: region {number} cannot be a sample for {n}: {lost[n][0][0]}")
        return (k, ("values", tuple((n, float(cols[n][0]) if n in cols else float(number)) for n in node[3])), *node[2:])
    return node


def _have(labels) -> str:
    return "none" if not len(labels) else "%d regions, %d to %d" % (len(labels), labels.min(), labels.max())


def object_select(regions: Any, where: str | dict, image: Any = None, features: str | list[str] | None = None, spacing: Any = None, only: Any = None,
                  sort: str | None = None, pattern: Any = None, renumber: bool = False, reasons: int = 100) -> dict:
    """Keep the regions that satisfy a condition on any of their features, such as ``"area > 200 and circularity > 0.8"``.

    What HALCON's ``select_shape``, ``select_gray``, ``select_shape_std`` and ``select_shape_proto`` do, in one place: every feature of
    shape, grey value, colour and texture, ranges, and / or / not, the n largest, the most similar, in 2-D and 3-D.

    Parameters
    ----------
    regions, image, spacing, only, pattern
        As in :func:`object_table`: a label image, a label volume or a list of regions that may overlap.
    where : str or mapping
        The condition over the items of :func:`object_items`: ``< <= > >= == !=``, ``area in [100, 500]``, ``not in``, ``and``, ``or``,
        ``not``, parentheses; ``area > 50 then top(circularity, 3)`` for the three best among those left; ``nearest(7, 5, area, major)`` for
        the five most similar to region number 7, ``like(7, 10%, area)`` for those within 10 %; ``not outlier(area, 5)``. A mapping
        ``{"area": (200, None)}`` asks for every range. The text is read by a small parser, never run as code. HALCON's ``row1``,
        ``row2``, ``column1``, ``column2`` and ``column`` are understood as ``row_min``, ``row_max``, ``col_min``, ``col_max``, ``col``.
    features : str or list, optional
        Items to show in ``table`` besides ``area`` and those in the condition.
    sort : str, optional
        Order of the rows of the table and of ``labels``: ``"-area"`` = largest first. Default by number.
    renumber : bool
        Give the kept regions the numbers 1, 2, 3 ... in this order. ``labels`` still holds the old numbers in the same order.
    reasons : int
        For so many of the dropped regions the reason is put into words.

    Returns
    -------
    dict
        ``found``, ``labels`` (numbers of the kept regions, also as ``chosen`` for ``only=``), ``dropped`` (all others), ``undecided`` (those
        among the dropped that went because a value is missing, a single pixel has no roundness), ``reasons`` (number to words),
        ``regions`` (the kept ones in the form of the input: label image with the others 0, or list of masks), ``table`` (rows of the kept
        ones), ``condition`` (as it was understood) and ``notes``. When nothing is kept ``found`` is False and ``notes`` says so.

    Notes
    -----
    Only the items in the condition are computed, the cheap ones first and the dear ones for the regions that are left; the
    answer does not depend on it. Empty input (``regions`` with 0 regions) returns ``found=False`` (reason: nothing to choose from).
    The older ops ``blob_select`` and ``select_shape`` ask for one item at a time.

    Examples
    --------
    >>> import numpy as np
    >>> lab = np.zeros((40, 60), np.int32); lab[5:25, 5:15] = 1; lab[5:15, 30:40] = 2; lab[30, 30] = 5
    >>> r = object_select(lab, "area > 50 and ratio < 1.5")
    >>> r["labels"].tolist(), r["dropped"].tolist()
    ([2], [1, 5])
    >>> r["reasons"][1]
    'ratio = 2 (asked: ratio < 1.5)'
    """
    op = "object_select"
    job = _job(regions, image, spacing, pattern, op)
    limit = int(reasons)
    if limit < 0:
        raise ValueError(f"{op}: reasons must be 0 or more, got {reasons!r}")
    cond = selectcond.condition(where)
    if job.r.ndim == 2:
        cond = cond.renamed(lambda n: _WINDOW_NAMES.get(n, n))
    for n in cond.names:
        if n != "label":
            _check_name(_ours(n), job)
    show = [] if features is None else _wanted(features, job)
    extra = _sort_name(sort, job)
    everything = job.r
    job = _narrow(job, only, op)
    whole = job
    cond = selectcond.Condition(_by_number(cond._node, job))
    words: dict = {}
    undecided = np.zeros(0, np.int64)

    def explain(sel, labels, rows):
        for i, text in zip(rows.tolist(), sel.reasons(rows)):
            if len(words) < limit:
                words[int(labels[i])] = text

    cheap = _cheap_part(cond, job.r.ndim)
    if cheap is not None:
        cols = _named(cheap, job)
        first = selectcond.select_rows(cols, cheap, periods=_periods(cheap.names))
        keep = first.keep.copy()
        keep[first.missing] = True                        # the full condition judges them
        explain(first, job.r.labels, np.flatnonzero(~keep)[:limit])
        job = _part(job, keep)
        del cols, first
    cols = _named(cond, job)
    need = list(dict.fromkeys(_ours(n) for n in cond.names if n != "label"))
    sel = selectcond.select_rows(cols, cond, periods=_periods(cond.names))
    explain(sel, job.r.labels, sel.dropped[:limit])
    undecided = job.r.labels[sel.missing]
    left = _part(job, sel.keep)
    said = list(sel.notes)
    del cols, sel, job
    names = list(dict.fromkeys((["area"] if whole.r.ndim == 2 else ["volume"]) + need + show))
    cols, lost = _measure(left, names + [n for n in extra if n not in names])
    table = _as_table(left, cols, lost, sort)
    table["columns"] = ["label", *names]
    kept = table["label"]
    notes = [*table["notes"], *said]
    gone = np.ones(whole.r.n, bool)
    gone[np.searchsorted(whole.r.labels, kept)] = False
    dropped = whole.r.labels[gone]
    if whole.r.n and not len(kept):
        notes.remove("there is no region")
        notes.append("no region satisfies the condition: all %d are dropped" % whole.r.n)
    if len(undecided):
        notes.append("%d regions are dropped because a value is missing (see undecided)" % len(undecided))
    if len(dropped) > len(words):
        notes.append("reasons for %d of the %d dropped regions; reasons=%d gives all" % (len(words), len(dropped), len(dropped)))
    return {"found": bool(len(kept)), "labels": kept, "chosen": kept, "dropped": dropped, "undecided": undecided,
            "reasons": dict(sorted(words.items())), "regions": _kept_regions(regions, everything, kept, renumber), "table": table,
            "condition": str(selectcond.condition(where)), "notes": notes}


def _kept_regions(regions, runs: RegionRuns, kept, renumber: bool):
    """The kept regions in the form in which they came."""
    if hasattr(regions, "elem_ptr"):
        from realrun import select
        return select(regions, np.asarray(kept) - 1)
    a = None if isinstance(regions, (list, tuple)) and len(regions) and isinstance(regions[0], np.ndarray) and regions[0].ndim >= 2 else np.asarray(regions)
    if a is None or a.dtype == bool:
        return [np.asarray(regions[int(k) - 1]) > 0 for k in kept]
    new = np.zeros(len(runs.labels), np.int32)
    place = np.searchsorted(runs.labels, kept)
    new[place] = np.arange(1, len(kept) + 1) if renumber else kept
    out = np.zeros(a.size, np.int32)
    value = new[runs.elem]
    k = np.flatnonzero(value)
    first = (runs.z[k].astype(np.int64) * runs.shape[-2] + runs.y[k]) * runs.shape[-1] + runs.start[k]
    from objruns import _span
    out[_span(first, runs.length[k])] = np.repeat(value[k], runs.length[k])
    return out.reshape(a.shape)


def object_items(group: str | None = None, lang: str = "en", ndim: int | None = None) -> dict:
    """The dictionary of the items that :func:`object_table` measures: meaning, unit, range and smallest size of each.

    Parameters
    ----------
    group : str, optional
        Only this group (``basic``, ``shape``, ``moments``, ``gray``, ``color``, ``texture``, ``pattern``) or this one item.
    lang : str
        Language of the definition: ``en``, ``ja``, ``zh``, ``tw``, ``ko``, ``de`` or ``hi``.
    ndim : int, optional
        2 or 3: only the items for pictures or for volumes.

    Returns
    -------
    dict
        Columns of equal length: ``name``, ``group``, ``ndim`` (``"2"``, ``"3"`` or ``"2 3"``), ``unit`` ({L} is the length unit), ``range``,
        ``period`` (of an angle; 0 = does not repeat), ``least_pixels`` (smaller regions get no value), ``halcon`` (the name there when the
        definition is the same), ``definition``, and what happens when the part lies in another direction: ``turning`` (``"same"``: only
        the pixels make it swing a little; ``"turns"``: it gets another value, as ``width`` does; ``"follows"``: a place or an angle, it
        moves with the part), ``instead`` (for ``"turns"``: items that say nearly the same and do not turn), ``wobble_10``, ``wobble_30``,
        ``wobble_100``, ``wobble_300`` (for ``"same"``: how far turning and shifting alone moves the value, as a share of it, for a part so
        many pixels long; the largest of seven measured parts, ``nan`` = no guide), ``mirrored`` (the same for a mirrored copy; ``"sign"``:
        the value changes its sign) and ``scaling`` (a copy twice as large has 2 to this power times the value; ``nan`` = no such rule).

    Examples
    --------
    >>> object_items("circularity")["definition"]
    ['4 pi area / perimeter^2, at most 1: 1 for a disc, pi/4 for a square']
    """
    if lang not in LANGUAGES:
        raise ValueError(f"object_items: lang must be one of {', '.join(LANGUAGES)}, got {lang!r}")
    if ndim not in (None, 2, 3):
        raise ValueError(f"object_items: ndim must be 2 or 3, got {ndim!r}")
    dims = {n: [d for d in (2, 3) if (n, d) in _GIVES] for n in ITEMS}
    names = [n for n in ITEMS if (ndim is None or ndim in dims[n]) and (group is None or group in (n, ITEMS[n].group))]
    if group is not None and not names:
        near = difflib.get_close_matches(str(group), [*GROUPS, *ITEMS], 3, 0.6)
        raise ValueError("object_items: no group or item %r%s; the groups are %s" % (
            group, " (did you mean %s?)" % " / ".join(near) if near else "", ", ".join(GROUPS)))
    row = [ITEMS[n] for n in names]
    return {"n": len(names), "name": names, "group": [i.group for i in row], "ndim": [" ".join(map(str, dims[n])) for n in names],
            "unit": [i.unit for i in row], "range": [i.range for i in row],
            "period": np.array([i.period or 0.0 for i in row], np.float64), "least_pixels": np.array([i.least for i in row], np.int64),
            "halcon": [i.halcon for i in row], "definition": [item_text(n, lang) for n in names], "turning": [i.turning for i in row],
            "instead": [i.instead for i in row], **{"wobble_%d" % d: np.array([WOBBLE[n][k] if n in WOBBLE else np.nan for n in names], np.float64)
                                                    for k, d in enumerate(WOBBLE_SIZES)},
            "mirrored": [i.mirrored for i in row], "scaling": np.array([i.scaling for i in row], np.float64)}


def object_suggest(regions: Any, good: Any, bad: Any, image: Any = None, features: str | list[str] | None = None, spacing: Any = None,
                   terms: int = 3, turned: bool | None = None) -> dict:
    """Propose a condition for :func:`object_select` that keeps the good samples and drops the bad ones.

    The proposal is a starting point to look at, not a finding: with few samples many items separate them by chance, and
    ``chance`` says how many.

    Parameters
    ----------
    regions, image, spacing
        As in :func:`object_table`.
    good, bad : list of int
        Numbers of regions that must stay and of regions that must go, at least one each.
    features : str or list, optional
        Items to consider; default ``basic``, ``shape`` and what the picture allows, without places and angles.
    terms : int
        At most so many items are joined with *and*.
    turned : bool, optional
        Do the parts lie in any direction? ``True``: items that change when a part is turned (``width``, ``extent``, places and angles, see
        ``turning`` in :func:`object_items`) are left out. ``False``: they always lie the same way, nothing is said about turning.
        Default: all items are considered, and ``notes`` warns when the good samples lie in different directions.

    Returns
    -------
    dict
        ``where`` (the condition; empty text when nothing helps), ``separable`` (does it divide all samples correctly), ``wrong`` (numbers of
        bad samples that it still keeps), ``options`` (single items that divide the samples alone, widest gap first, each with ``where``,
        ``margin`` = gap between the groups in units of their own spread, ``good`` and ``bad`` ranges), ``chance`` (how often a
        condition as good as this is found when good and bad are mixed up at random), ``sure`` (False when that is 0.05 or more),
        ``turn_risk`` (item of the condition to what turning a part does to it: another value, or a swing by the pixels alone that is wider
        than the distance between the limit and the nearest sample; empty with ``turned=False``) and ``notes``.

    Examples
    --------
    >>> import numpy as np
    >>> lab = np.zeros((30, 80), np.int32)
    >>> for k, w in enumerate((10, 11, 12, 20, 21), 1): lab[5:15, 15 * k - 14:15 * k - 14 + min(w, 14)] = k
    >>> object_suggest(lab, good=[1, 2, 3], bad=[4, 5], features="width")["where"]
    'width < 13'
    """
    op = "object_suggest"
    if not 1 <= int(terms) <= 10:
        raise ValueError(f"{op}: terms must be 1 to 10, got {terms!r}")
    good, bad = (np.unique(np.asarray(v, np.int64).reshape(-1)) for v in (good, bad))
    if not good.size or not bad.size:
        raise ValueError(f"{op}: give at least one good and one bad sample")
    both = np.intersect1d(good, bad)
    if both.size:
        raise ValueError(f"{op}: the regions {both.tolist()} are given as good and as bad")
    job = _job(regions, image, spacing, None, op)
    if features is None:
        groups = ["basic", "shape"] + (["gray"] if image is not None else []) + (["color"] if job.image is not None and job.image.ndim > job.r.ndim else [])
        names = [n for n in _wanted(groups, job) if not ITEMS[n].place]
    else:
        names = _wanted(features, job)
    notes, tests, blank = [], {}, []
    if turned:
        names = _unturned(names, notes)
    job = _narrow(job, np.concatenate([good, bad]), op)
    is_good = np.isin(job.r.labels, good)
    cols, lost = _measure(job, names)
    for n in names:
        v = cols[n]
        if v.dtype.kind not in "iufb" or ITEMS[n].period:
            continue
        v = v.astype(np.float64)
        if np.isnan(v).any():
            blank.append(n)
            continue
        tests[n] = v
    cuts = []
    for n, v in tests.items():
        g, b = v[is_good], v[~is_good]
        width = _own_spread(g, b)
        cuts += [c for c in (_cut(n, g, b, width, 1), _cut(n, g, b, width, -1)) if c is not None]
    options = sorted((c for c in cuts if c["keeps"] == 0), key=lambda c: -c["margin"])
    names = list(tests)
    values = np.array([tests[n] for n in names]).reshape(len(names), job.r.n)
    steps, left = _divide(values, is_good, int(terms))
    chosen = [_cut(names[k], values[k][is_good], values[k][out], _own_spread(values[k][is_good], values[k][~is_good]), side)
              for k, side, out in steps]
    where = " and ".join(c["where"] for c in chosen)
    rng = np.random.default_rng(0)
    alike = sum(len(_divide(values, rng.permutation(is_good), int(terms))[1]) <= len(left) for _ in range(_SHUFFLES))
    chance = (alike + 1) / (_SHUFFLES + 1)
    sure = bool(chosen) and chance < 0.05
    if blank:
        notes.append("left out, because a sample has no value: %s" % ", ".join(blank))
    if left.size:
        notes.append("these items cannot divide the samples: %d of %d bad ones look like the good ones" % (left.size, bad.size))
    risk = {} if turned is False else _turn_risk(chosen, _length(job))
    if turned is None:
        spread = _directions(job, is_good)
        moving = [n for n in risk if ITEMS[n].turning != "same"]
        if spread > _ALIGNED and moving:
            notes.append("the good samples lie in different directions (%.0f degrees apart), and %s; turned=True leaves such items out"
                         % (spread, "; ".join("%s %s" % (n, risk[n]) for n in moving)))
    notes += ["%s: %s" % (n, why) for n, why in risk.items() if ITEMS[n].turning == "same"]
    if not sure:
        notes.append("not certain: with good and bad mixed up at random, a condition as good as this is found in %.0f %% of the cases (%d good, %d bad "
                     "samples, %d items); add samples and look at the result" % (100 * chance, good.size, bad.size, len(names)))
    for c in options + chosen:
        c.pop("keeps", None)
        c.pop("limit", None)
    return {"where": where, "separable": bool(chosen) and not left.size, "wrong": job.r.labels[left], "options": options[:10],
            "chance": chance, "sure": sure, "turn_risk": risk, "notes": notes}


def _unturned(names: list, notes: list) -> list:
    """The items that keep their value when the part lies in another direction; *notes* learns which ones were left out."""
    gone = [n for n in names if ITEMS[n].turning != "same"]
    if gone:
        other = list(dict.fromkeys(w for n in gone for w in ITEMS[n].instead.split()))
        notes.append("left out, because they change when a part is turned: %s%s" % (
            ", ".join(gone), "; these do not: %s" % ", ".join(other) if other else ""))
    return [n for n in names if n not in gone]


def _length(job: _Job) -> float:
    """Usual length of the regions in pixels: the longer side of their boxes."""
    b = job.r.box
    axes = "yx" if job.r.ndim == 2 else "zyx"
    return float(np.median(np.max([b[k + "1"] - b[k + "0"] for k in axes], axis=0))) if job.r.n else math.nan


def _directions(job: _Job, which) -> float:
    """Largest angle between two of the long regions among *which*, in degrees (0 .. 90); 0 when fewer than two have a direction."""
    if job.r.ndim != 2:
        return 0.0
    cols, _ = _measure(job, ["orientation_deg", "elongation"])
    return _spread_of_angles(cols["orientation_deg"][which], cols["elongation"][which])


def _spread_of_angles(angle, elongation) -> float:
    with np.errstate(invalid="ignore"):
        angle = angle[elongation >= 1.2]
    angle = np.sort(angle[np.isfinite(angle)])
    if angle.size < 2:
        return 0.0
    gap = np.diff(np.append(angle, angle[0] + 180.0)).max()              # the widest empty part of the half circle
    return float(min(180.0 - gap, 90.0))


def _turn_risk(cuts: list, size: float) -> dict:
    """What turning a part can do to the items of a condition; *cuts* as :func:`_cut` gives them."""
    risk = {}
    for c in cuts:
        item = ITEMS[c["item"]]
        if item.turning != "same":
            risk[c["item"]] = ("moves with the part" if item.turning == "follows" else "changes when a part is turned") + (
                " (instead: %s)" % ", ".join(item.instead.split()) if item.instead else "")
            continue
        limit = c["limit"]
        near = min(abs(limit - v) for v in (*c["good"], *c["bad"]))
        swing = _wobble(c["item"], size) * abs(limit)
        if near < swing:
            risk[c["item"]] = "the limit is %.3g from the nearest sample, and turning a part of this size alone can move the value by %.3g" % (near, swing)
    return risk


def _divide(values, is_good, terms) -> tuple:
    """Item after item, the one-sided limit that removes the most bad samples and keeps all good ones: ``[(item, side, removed)], left``."""
    g = values[:, is_good]
    if not len(values):
        return [], np.flatnonzero(~is_good)
    low, high = g.min(axis=1), g.max(axis=1)
    spread = np.array([_own_spread(v[is_good], v[~is_good]) for v in values])
    left, steps = np.flatnonzero(~is_good), []
    while left.size and len(steps) < terms:
        v = values[:, left]
        rank = []
        for out, gap in ((v < low[:, None], low[:, None] - v), (v > high[:, None], v - high[:, None])):
            rank.append((out.sum(axis=1), np.where(out, gap, np.inf).min(axis=1) / spread))
        count, gap = np.concatenate([r[0] for r in rank]), np.concatenate([r[1] for r in rank])
        k = int(np.lexsort((-np.where(count > 0, gap, 0.0), -count))[0])
        if not count[k]:
            break
        item, side = k % len(values), 1 if k < len(values) else -1
        gone = v[item] < low[item] if side > 0 else v[item] > high[item]
        steps.append((item, side, left[gone]))
        left = left[~gone]
    return steps, left


def _own_spread(g, b) -> float:
    """Spread inside the two groups, against which a gap between them is wide or narrow."""
    dev = [np.sqrt(((v - v.mean()) ** 2).sum() / (len(v) - 1)) for v in (g, b) if len(v) > 1]
    size = max(np.abs(g).max(), np.abs(b).max())
    return max(max(dev, default=0.0), 0.01 * size, 1e-300)


def _limit_between(low: float, high: float, middle: Optional[float] = None) -> float:
    """A number with few digits between two samples, near their middle."""
    middle = (low + high) / 2 if middle is None else middle
    limit = round(middle, max(0, 1 - int(math.floor(math.log10(high - low)))))
    return float(limit if low < limit < high else middle)


def _limit_text(limit: float) -> str:
    return repr(int(limit)) if limit == int(limit) else repr(float(limit))


def _cut(name, g, b, width, side):
    """Limit in the middle of the gap between the good ones and the bad ones below (*side* 1) or above (-1) them."""
    low, high = (b.max(), g.min()) if side > 0 else (g.max(), b.min())
    if high <= low:
        return None
    limit = _limit_between(low, high)
    text = "%s %s %s" % (name, ">" if side > 0 else "<", _limit_text(limit))
    return {"item": name, "where": text, "margin": float((high - low) / width), "good": (float(g.min()), float(g.max())),
            "bad": (float(b.min()), float(b.max())), "keeps": 0, "limit": float(limit)}
