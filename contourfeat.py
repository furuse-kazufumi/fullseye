# -*- coding: utf-8 -*-
"""contourfeat — measure every contour (XLD) or line segment of a list, and select by conditions on the values.

* :func:`contour_features` — a table with one row per contour: length, area, roundness, direction, distance from a
  straight line or a circle, enclosing circle, tilted rectangle, closed or not. The names are in
  :data:`CONTOUR_ITEMS`, each with its unit, range, meaning, and the cases in which there is no value.
* :func:`contour_select` — the contours that satisfy a condition such as ``"closed and circularity > 0.8"``. The
  language is the one of :mod:`selectcond`, the same for every kind of object.
* :func:`line_features`, :func:`line_select` — the same for straight segments ``(row1, col1, row2, col2)``.
* :func:`line_parallel_pairs` — the pairs of parallel segments with their distance and how much they face each other.

A contour is one entry of ``contour["cs"]``: an ``(N, 2)`` array of (row, col). Coordinates are pixel positions, pixel
centres are whole numbers. Directions are in degrees, 0 to the right and positive counterclockwise on the screen,
``atan2(-rows, columns)``, in (-90, 90]: a line that rises to the right has a positive one. This is the sense of
HALCON's ``orientation_xld`` (in radians there); ``blob_features`` turns the other way.

A value that does not exist is ``nan`` and never a stand-in number: an open contour has no area. ``closed`` means that
the last point repeats the first one (up to the rounding of float64); ``close_gap`` allows a gap between the ends (in
pixels), and ``close_gap=inf``
closes everything.
"""
from __future__ import annotations

import difflib
from functools import cached_property
import math
from typing import Any, Iterable, Optional, Union

import numpy as np

import selectcond
from region_axis import binary_contour_mask, isotropic_outline

__all__ = ["CONTOUR_ITEMS", "LINE_ITEMS", "contour_features", "contour_select", "line_features", "line_select",
           "line_parallel_pairs"]

_CLOSED = "open contour"
_ROUND = "all directions alike (circle, square, a single point)"


def _items(*rows):
    out = {}
    for name, unit, low, high, group, missing, meaning, halcon in rows:
        out[name] = {"unit": unit, "min": low, "max": high, "period": 180.0 if unit == "deg" else None,
                     "missing": missing, "meaning": meaning, "halcon": halcon, "group": group}
    return out


#: Every feature of a contour: ``unit`` (``px`` and ``px2`` follow ``spacing``; ``position`` is a pixel coordinate and does
#: not), ``min`` / ``max``, ``period`` of an angle, ``missing`` (when there is no value), ``meaning``, ``halcon`` (the
#: HALCON feature with the same meaning, or None) and ``group`` (what is computed together).
CONTOUR_ITEMS: dict[str, dict] = _items(
    ("points", "count", 0, math.inf, "basic", None, "number of stored points", None),
    ("length", "px", 0, math.inf, "basic", "no points", "length along the points, with the closing step if closed",
     "contlength"),
    ("gap", "px", 0, math.inf, "basic", "no points", "distance between the first and the last point", None),
    ("closed", "yes/no", 0, 1, "basic", None, "the last point repeats the first, or lies within close_gap of it",
     "closed"),
    ("row_points", "position", -math.inf, math.inf, "basic", "no points", "mean row of the points", "row_points"),
    ("col_points", "position", -math.inf, math.inf, "basic", "no points", "mean column of the points",
     "column_points"),
    ("row_min", "position", -math.inf, math.inf, "basic", "no points", "smallest row", "row1"),
    ("row_max", "position", -math.inf, math.inf, "basic", "no points", "largest row", "row2"),
    ("col_min", "position", -math.inf, math.inf, "basic", "no points", "smallest column", "column1"),
    ("col_max", "position", -math.inf, math.inf, "basic", "no points", "largest column", "column2"),
    ("height", "px", 0, math.inf, "basic", "no points", "row_max - row_min", None),
    ("width", "px", 0, math.inf, "basic", "no points", "col_max - col_min", None),
    ("border_distance", "px", -math.inf, math.inf, "basic", "no points, or no image size",
     "smallest distance of a point to the outermost pixel centres of the image (negative outside)", None),
    ("area", "px2", 0, math.inf, "area", _CLOSED, "enclosed area of the polygon through the points", "area"),
    ("row", "position", -math.inf, math.inf, "area", _CLOSED + ", or area 0", "row of the centre of the area", "row"),
    ("col", "position", -math.inf, math.inf, "area", _CLOSED + ", or area 0", "column of the centre of the area",
     "column"),
    ("equiv_diameter", "px", 0, math.inf, "area", _CLOSED, "diameter of the circle with the same area", None),
    ("major", "px", 0, math.inf, "area", _CLOSED + ", or area 0",
     "long axis (whole length) of the ellipse with the same second moments", None),
    ("minor", "px", 0, math.inf, "area", _CLOSED + ", or area 0", "short axis of the same ellipse", None),
    ("orientation_deg", "deg", -90, 90, "area", _CLOSED + ", area 0, or " + _ROUND,
     "direction of the long axis, counterclockwise from the right", None),
    ("eccentricity", "-", 0, 1, "area", _CLOSED + ", or area 0", "sqrt(1 - minor^2 / major^2)", None),
    ("elongation", "-", 1, math.inf, "area", _CLOSED + ", or area 0", "major / minor", "anisometry"),
    ("bulkiness", "-", 0, math.inf, "area", _CLOSED + ", or area 0", "pi * major * minor / (4 * area)", "bulkiness"),
    ("struct_factor", "-", 0, math.inf, "area", _CLOSED + ", or area 0", "elongation * bulkiness - 1", "struct_factor"),
    ("circularity", "-", 0, 1, "area", _CLOSED + ", or length 0", "4 * pi * area / length^2, 1 for a circle. "
     "About 10 % lower than circularity of the same region, whose outline is measured in another way: do not use one limit "
     "for both", None),
    ("compactness", "-", 1, math.inf, "area", _CLOSED + ", or area 0", "length^2 / (4 * pi * area), 1 for a circle",
     "compactness"),
    ("disc_share", "-", 0, 1, "area", _CLOSED + ", or area 0",
     "area / area of the circle around (row, col) through the farthest point", "circularity"),
    ("solidity", "-", 0, 1, "hull", _CLOSED + ", or hull without area", "area / area of the convex hull", "convexity"),
    ("extent", "-", 0, 1, "area", _CLOSED + ", or box without area", "area / (height * width)", None),
    ("max_diameter", "px", 0, math.inf, "hull", "no points", "largest distance between two points", "max_diameter"),
    ("outer_radius", "px", 0, math.inf, "circle", "no points", "radius of the smallest enclosing circle",
     "outer_radius"),
    ("rect_length", "px", 0, math.inf, "rect", "no points",
     "long side (whole length) of the enclosing tilted rectangle of least area (of equal ones the longest)", None),
    ("rect_width", "px", 0, math.inf, "rect", "no points", "short side of the same rectangle", None),
    ("rect_angle_deg", "deg", -90, 90, "rect", "no points, or " + _ROUND,
     "direction of its long side, counterclockwise from the right", None),
    ("rect_fill", "-", 0, 1, "rect", _CLOSED + ", or rectangle without area", "area / area of the tilted rectangle",
     None),
    ("line_angle_deg", "deg", -90, 90, "line", "fewer than 2 different points, or " + _ROUND,
     "direction of the straight line fitted to the points, counterclockwise from the right", None),
    ("line_mean", "px", 0, math.inf, "line", "fewer than 2 different points",
     "mean distance of the points from that line", None),
    ("line_rms", "px", 0, math.inf, "line", "fewer than 2 different points",
     "root mean square distance of the points from that line", None),
    ("line_max", "px", 0, math.inf, "line", "fewer than 2 different points", "largest distance from that line", None),
    ("circle_row", "position", -math.inf, math.inf, "arc", "fewer than 3 points, or points on a straight line",
     "row of the centre of the circle fitted to the points", None),
    ("circle_col", "position", -math.inf, math.inf, "arc", "as circle_row", "column of that centre", None),
    ("circle_radius", "px", 0, math.inf, "arc", "as circle_row", "radius of that circle", None),
    ("circle_rms", "px", 0, math.inf, "arc", "as circle_row",
     "root mean square distance of the points from that circle", None),
    ("circle_max", "px", 0, math.inf, "arc", "as circle_row", "largest distance from that circle", None),
    ("crosses_itself", "yes/no", 0, 1, "cross", None,
     "two steps of the contour cross; the area then means little", None),
)

#: Every feature of a line segment, in the form of :data:`CONTOUR_ITEMS`.
LINE_ITEMS: dict[str, dict] = _items(
    ("length", "px", 0, math.inf, "", None, "distance between the ends", "length"),
    ("row", "position", -math.inf, math.inf, "", None, "row of the middle", "row"),
    ("col", "position", -math.inf, math.inf, "", None, "column of the middle", "column"),
    ("angle_deg", "deg", -90, 90, "", "length 0", "direction, counterclockwise from the right", None),
    ("origin_distance", "px", 0, math.inf, "", "length 0",
     "distance of the endless line through the segment from position (0, 0)", None),
    ("row_min", "position", -math.inf, math.inf, "", None, "smallest row", None),
    ("row_max", "position", -math.inf, math.inf, "", None, "largest row", None),
    ("col_min", "position", -math.inf, math.inf, "", None, "smallest column", None),
    ("col_max", "position", -math.inf, math.inf, "", None, "largest column", None),
    ("row_start", "position", -math.inf, math.inf, "", None, "row of the first end", None),
    ("col_start", "position", -math.inf, math.inf, "", None, "column of the first end", None),
    ("row_end", "position", -math.inf, math.inf, "", None, "row of the second end", None),
    ("col_end", "position", -math.inf, math.inf, "", None, "column of the second end", None),
)

#: Names of the enclosing box that a condition on contours takes as well. A segment has two ends, so ``row1`` could mean
#: the first end there: :data:`_LINE_WORDS` asks which one is wanted.
_BOX_WORDS = {"row1": "row_min", "row2": "row_max", "column1": "col_min", "column2": "col_max",
              "col1": "col_min", "col2": "col_max"}
_LINE_WORDS = {"row1": "row_min, or row_start for the first end", "row2": "row_max, or row_end for the second end"}
_LINE_WORDS.update({k: v.replace("row", "col") for a, v in list(_LINE_WORDS.items())
                    for k in ("col" + a[3:], "column" + a[3:])})
_LINE_WORDS.update(dict.fromkeys(("phi", "angle", "orientation", "orientation_deg", "direction"), "angle_deg"))

#: Other words for a feature: what the message about an unknown name suggests.
_OTHER_WORDS = {"contlength": "length", "contour_length": "length", "perimeter": "length", "column": "col",
                "column_points": "col_points", **_BOX_WORDS, "ratio": "height, width or rect_length, rect_width", "ra": "major (whole axis)",
                "rb": "minor (whole axis)", "phi": "orientation_deg", "angle": "orientation_deg", "orientation": "orientation_deg",
                "angle_deg": "orientation_deg",
                "direction": "line_angle_deg", "maximum_extent": "max_diameter", "curvature": "line_mean, line_rms",
                "open": "not closed", "convexity": "solidity", "rectangularity": "rect_fill",
                "anisometry": "elongation", "structure": "struct_factor", "rect2_phi": "rect_angle_deg",
                "rect2_len1": "rect_length (whole side)", "rect2_len2": "rect_width (whole side)"}


def _names(op, items, names):
    """The names to compute, checked; ``None`` is all of them."""
    if names is None:
        return list(items)
    names = [names] if isinstance(names, str) else list(names)
    lost = [n for n in names if n not in items]
    if lost:
        said = []
        for n in lost:
            word = str(n).lower()
            other = (_LINE_WORDS.get(word) if items is LINE_ITEMS else None) or _OTHER_WORDS.get(word)
            if other is None or (other.split()[0].rstrip(",") not in items and other != "not closed"):
                other = " / ".join(difflib.get_close_matches(str(n), list(items), 3))
            said.append("%r%s" % (n, " (here: %s)" % other if other else ""))
        raise selectcond.ConditionError("%s: unknown name %s. The names are: %s"
                                        % (op, ", ".join(said), ", ".join(items)))
    return list(dict.fromkeys(names))


def _positive(op, name, v, zero=False):
    v = float(v) if isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool) else math.nan
    if not (v > 0 or (zero and v == 0)):
        raise ValueError("%s: %s must be a number %s 0" % (op, name, ">=" if zero else ">"))
    return v


def _contours(op, contour):
    if not isinstance(contour, dict) or "cs" not in contour:
        raise ValueError("%s: contour must be an XLD contour, a dict {'shape': (H, W), 'cs': [(N, 2) arrays of "
                         "(row, col)]}, got %s" % (op, type(contour).__name__))
    out = []
    for k, c in enumerate(contour["cs"]):
        a = np.asarray(c, np.float64)
        if a.size == 0:
            a = a.reshape(0, 2)
        if a.ndim != 2 or a.shape[1] != 2:
            raise ValueError("%s: contour %d must be an (N, 2) array of (row, col), got shape %s" % (op, k, a.shape))
        if not np.isfinite(a).all():
            raise ValueError("%s: contour %d contains non-finite coordinates" % (op, k))
        out.append(a)
    return out


# --------------------------------------------------------------------------- #
# Measuring one contour                                                        #
# --------------------------------------------------------------------------- #
def _angle(dr, dc):
    """Direction of an axis in degrees, counterclockwise on the screen, in (-90, 90]."""
    a = np.degrees(np.arctan2(-np.asarray(dr, np.float64), dc))
    return np.where(a > 90.0, a - 180.0, np.where(a <= -90.0, a + 180.0, a)) + 0.0


class _One:
    """One contour. ``p``: the points without a repeated end."""

    def __init__(self, a, close_gap, shape):
        self.a, self.shape = a, shape
        self.gap = float(np.hypot(*(a[-1] - a[0]))) if len(a) else math.nan
        # the same point up to the rounding of float64 (a circle through cos(2 pi)); any real gap is close_gap's to allow
        repeated = len(a) > 2 and self.gap <= 8.0 * np.finfo(np.float64).eps * float(np.abs(a).max())
        self.p = a[:-1] if repeated else a
        self.closed = len(self.p) >= 3 and (repeated or self.gap <= close_gap)
        self._box = None

    @cached_property
    def _sampled_region(self):
        """Recover pixel data for a binary outline / 二値の輪郭に限って元の画素を読む。"""
        from backends_auto import _region_props

        mask = binary_contour_mask(self.a)
        return _region_props(mask) if mask is not None and mask.any() else None

    def _sampled_no_axis(self, *, square_box=False):
        """Check the sampled outline / 画素から一意の向きが得られるか調べる。"""
        pr = self._sampled_region
        if pr is None:
            return False
        mm = pr.moments_central
        return isotropic_outline(pr.image, mm[0, 0], mm[2, 0], mm[0, 2], mm[1, 1], square_box=square_box)

    def basic(self):
        a, p = self.a, self.p
        out = {"points": len(a), "closed": self.closed}
        if not len(a):
            return out
        length = float(np.hypot(*np.diff(a, axis=0).T).sum())
        lo, hi = p.min(0), p.max(0)
        out.update(length=length + (self.gap if self.closed else 0.0), gap=self.gap,
                   row_points=float(p[:, 0].mean()), col_points=float(p[:, 1].mean()),
                   row_min=float(lo[0]), col_min=float(lo[1]), row_max=float(hi[0]), col_max=float(hi[1]),
                   height=float(hi[0] - lo[0]), width=float(hi[1] - lo[1]))
        if self.shape is not None:
            out["border_distance"] = float(min(lo[0], lo[1], self.shape[0] - 1 - hi[0], self.shape[1] - 1 - hi[1]))
        return out

    def _polygon_area(self):
        """(area, centre, second moments per area) of the closed polygon; the centre is nan when the area is 0."""
        at = self.p.mean(0)
        y, x = (self.p - at).T
        y1, x1 = np.roll(y, -1), np.roll(x, -1)
        w = x * y1 - x1 * y
        s = float(w.sum()) / 2.0
        size = float(np.ptp(x) + np.ptp(y))
        if abs(s) <= 1e-12 * size * size:              # points on a line: only rounding is left
            return 0.0, None, None
        cx, cy = float(((x + x1) * w).sum()) / (6 * s), float(((y + y1) * w).sum()) / (6 * s)
        xx = float(((x * x + x * x1 + x1 * x1) * w).sum()) / (12 * s) - cx * cx
        yy = float(((y * y + y * y1 + y1 * y1) * w).sum()) / (12 * s) - cy * cy
        xy = float(((2 * x * y + x * y1 + x1 * y + 2 * x1 * y1) * w).sum()) / (24 * s) - cx * cy
        return abs(s), (at[0] + cy, at[1] + cx), (yy, xx, xy)

    def area(self):
        if not self.closed:
            return {}
        b = self.basic()
        area, at, m = self._polygon_area()
        out = {"area": area, "equiv_diameter": 2.0 * math.sqrt(area / math.pi)}
        if b["length"] > 0:
            out["circularity"] = 4.0 * math.pi * area / b["length"] ** 2
        if b["height"] * b["width"] > 0:
            out["extent"] = area / (b["height"] * b["width"])
        if at is None:
            return out
        yy, xx, xy = m
        root = math.hypot(xx - yy, 2.0 * xy)
        big, small = 0.5 * (xx + yy + root), 0.5 * (xx + yy - root)
        out.update(row=at[0], col=at[1], compactness=b["length"] ** 2 / (4.0 * math.pi * area),
                   disc_share=area / (math.pi * float(((self.p - at) ** 2).sum(1).max())))
        if small > 0:                                  # a polygon that crosses itself can have no such ellipse
            major, minor = 4.0 * math.sqrt(big), 4.0 * math.sqrt(small)
            bulk = math.pi * major * minor / (4.0 * area)
            out.update(major=major, minor=minor, eccentricity=math.sqrt(1.0 - small / big), elongation=major / minor,
                       bulkiness=bulk, struct_factor=major / minor * bulk - 1.0)
            if root > 1e-9 * (xx + yy) and not self._sampled_no_axis():
                out["orientation_deg"] = _angle(math.sin(0.5 * math.atan2(2 * xy, xx - yy)),
                                          math.cos(0.5 * math.atan2(2 * xy, xx - yy)))
        return out

    def _hull(self):
        from backends_halcon_ext import _convex_hull_2d
        return np.asarray(_convex_hull_2d(self.p), np.float64).reshape(-1, 2) if len(self.p) > 2 else self.p

    def hull(self):
        if not len(self.p):
            return {}
        h = self._hull()
        far = 0.0
        for i in range(0, len(h), 256):
            d = h[i:i + 256, None, :] - h[None, :, :]
            far = max(far, float(np.sqrt((d ** 2).sum(-1).max())))
        out = {"max_diameter": far}
        if self.closed and len(h) > 2:
            y, x = (h - h[0]).T
            whole = abs(float((x * np.roll(y, -1) - np.roll(x, -1) * y).sum())) / 2.0
            if whole > 0:
                out["solidity"] = self._polygon_area()[0] / whole
        return out

    def circle(self):
        if not len(self.p):
            return {}
        return {"outer_radius": _enclosing_radius(self._hull())}

    def rect(self):
        if not len(self.p):
            return {}
        long, short, along = _least_rect(self._hull())
        out = {"rect_length": long, "rect_width": short}
        if long - short > 1e-9 * long and not self._sampled_no_axis(square_box=True):
            out["rect_angle_deg"] = _angle(along[0], along[1])
        if self.closed and short > 1e-12 * long:
            out["rect_fill"] = self._polygon_area()[0] / (long * short)
        return out

    def line(self):
        d = self.p - self.p.mean(0) if len(self.p) > 1 else np.zeros((1, 2))
        big = float(np.abs(d).max())
        if not big > 0:
            return {}
        val, vec = np.linalg.eigh((d / big).T @ (d / big))
        off = np.abs(d @ vec[:, 0])
        out = {"line_mean": float(off.mean()), "line_rms": math.sqrt(float((off ** 2).mean())),
               "line_max": float(off.max())}
        if val[1] - val[0] > 1e-9 * val[1] and not self._sampled_no_axis():
            out["line_angle_deg"] = _angle(vec[0, 1], vec[1, 1])
        return out

    def arc(self):
        if len(self.p) < 3:
            return {}
        import measure
        try:
            f = measure.fit_circle_geometric(self.p)
        except ValueError:                             # on a straight line
            return {}
        off = np.abs(np.hypot(self.p[:, 0] - f["cy"], self.p[:, 1] - f["cx"]) - f["r"])
        return {"circle_row": float(f["cy"]), "circle_col": float(f["cx"]), "circle_radius": float(f["r"]),
                "circle_rms": math.sqrt(float((off ** 2).mean())), "circle_max": float(off.max())}

    def cross(self):
        p = np.vstack([self.p, self.p[:1]]) if self.closed else self.p
        n = len(p) - 1
        if n < 3:
            return {"crosses_itself": False}
        a, b = p[:-1], p[1:]
        lo, hi = np.minimum(a, b), np.maximum(a, b)

        def side(p0, p1, q):
            return np.sign((p1[..., 0] - p0[..., 0]) * (q[..., 1] - p0[..., 1])
                           - (p1[..., 1] - p0[..., 1]) * (q[..., 0] - p0[..., 0]))
        for i in range(0, n, 256):
            ii = np.arange(i, min(i + 256, n))
            meet = ((lo[ii, None] <= hi[None]) & (hi[ii, None] >= lo[None])).all(-1)
            meet &= np.arange(n)[None] >= ii[:, None] + 2
            u, v = np.nonzero(meet)
            u = ii[u]
            if u.size and ((side(a[u], b[u], a[v]) * side(a[u], b[u], b[v]) < 0)
                           & (side(a[v], b[v], a[u]) * side(a[v], b[v], b[u]) < 0)).any():
                return {"crosses_itself": True}
        return {"crosses_itself": False}


def _least_rect(h):
    """(long side, short side, direction of the long side) of the enclosing rectangle of least area of the hull ``h``.

    One side lies on a side of the hull. Several sides can give the same least area (two sides of a triangle always
    do): the longest rectangle is then taken, so that the answer does not depend on where the contour starts."""
    e = np.roll(h, -1, axis=0) - h
    size = np.hypot(e[:, 0], e[:, 1])
    e = e[size > 0] / size[size > 0][:, None]
    if not len(e):
        return 0.0, 0.0, np.zeros(2)
    n = np.column_stack([-e[:, 1], e[:, 0]])
    p = h - h.mean(0)
    u, w = np.ptp(p @ e.T, axis=0), np.ptp(p @ n.T, axis=0)
    long, short = np.maximum(u, w), np.minimum(u, w)
    area = long * short
    tie = np.flatnonzero(area <= area.min() + 1e-9 * float(long.max()) ** 2)
    i = tie[np.argmax(long[tie])]
    return float(long[i]), float(short[i]), e[i] if u[i] >= w[i] else n[i]


def _enclosing_radius(p):
    """Radius of the smallest circle around the points ``p`` (Welzl's method without recursion)."""
    p = p[np.random.default_rng(0).permutation(len(p))] - p.mean(0)
    slack = 1e-12 * (float(np.abs(p).max()) or 1.0)

    def around(q):
        """Centre and radius of the circle through 1, 2 or 3 points."""
        if len(q) == 1:
            return q[0], 0.0
        if len(q) == 3:
            m = 2.0 * (q[1:] - q[0])
            det = m[0, 0] * m[1, 1] - m[0, 1] * m[1, 0]
            if det != 0:
                r = ((q[1:] - q[0]) ** 2).sum(1)
                c = np.array([r[0] * m[1, 1] - r[1] * m[0, 1], m[0, 0] * r[1] - m[1, 0] * r[0]]) / det
                return q[0] + c, float(np.hypot(*c))
            i = np.argmax([np.hypot(*(q[0] - q[1])), np.hypot(*(q[1] - q[2])), np.hypot(*(q[2] - q[0]))])
            q = q[[i, (i + 1) % 3]]
        return q.mean(0), float(np.hypot(*(q[1] - q[0]))) / 2.0

    def first_outside(c, r, end, start=0):
        out = np.hypot(*(p[start:end] - c).T) > r + slack
        return start + int(np.argmax(out)) if out.any() else -1

    c, r = p[0], 0.0
    i = first_outside(c, r, len(p))
    while i >= 0:
        c, r = p[i], 0.0
        j = first_outside(c, r, i)
        while j >= 0:
            c, r = around(p[[i, j]])
            k = first_outside(c, r, j)
            while k >= 0:
                c, r = around(p[[i, j, k]])
                k = first_outside(c, r, j, k + 1)
            j = first_outside(c, r, i, j + 1)
        i = first_outside(c, r, len(p), i + 1)
    return r


# --------------------------------------------------------------------------- #
# Tables                                                                       #
# --------------------------------------------------------------------------- #
def contour_features(contour: dict, names: Union[str, Iterable[str], None] = None, *, spacing: float = 1.0,
                     close_gap: float = 0.0) -> dict:
    """Measure every contour of an XLD contour list: a table with one value per contour for each feature name.

    Parameters
    ----------
    contour : dict
        XLD contours ``{"shape": (H, W), "cs": [(N, 2) arrays of (row, col), ...]}``, for example from
        ``threshold_sub_pix`` or ``gen_contour_region_xld``. Row ``k`` of the table is ``cs[k]``.
    names : str or list of str, optional
        The features wanted (default: all). :data:`CONTOUR_ITEMS` lists them with unit, range and meaning. Only what
        is asked for is computed.
    spacing : float
        Size of a pixel. Lengths are multiplied by it and areas by its square; positions stay pixel coordinates.
    close_gap : float
        A contour whose ends are at most this far apart (in pixels) counts as closed. With the default 0 the last
        point has to repeat the first one, which is how the contour ops store a closed contour.

    Returns
    -------
    dict
        Name → array with one entry per contour. A value that does not exist is ``nan``: an open contour has no area,
        a circle has no direction. ``closed`` and ``crosses_itself`` are yes/no, ``points`` is a whole number.
        No contours in ``cs`` give an empty table.

        For a closed binary marching-squares outline, the angle checks use the recovered centre samples.
        二値マーチングスクエアの閉輪郭では、元の画素中心で向きの有無を判定する。

    Examples
    --------
        >>> square = {"shape": (50, 50), "cs": [[(10, 10), (10, 30), (20, 30), (20, 10), (10, 10)], [(0, 0), (3, 4)]]}
        >>> t = contour_features(square, ["length", "area", "closed"])
        >>> t["length"].tolist(), t["area"].tolist(), t["closed"].tolist()
        ([60.0, 5.0], [200.0, nan], [True, False])
    """
    op = "contour_features"
    names = _names(op, CONTOUR_ITEMS, names)
    cs = _contours(op, contour)
    spacing = _positive(op, "spacing", spacing)
    close_gap = _positive(op, "close_gap", close_gap, zero=True)
    shape = contour.get("shape")
    out = {}
    for n in names:
        unit = CONTOUR_ITEMS[n]["unit"]
        out[n] = (np.zeros(len(cs), bool) if unit == "yes/no" else np.zeros(len(cs), np.int64) if unit == "count"
                  else np.full(len(cs), np.nan))
    groups = list(dict.fromkeys(CONTOUR_ITEMS[n]["group"] for n in names))
    for k, a in enumerate(cs):
        one = _One(a, close_gap, shape)
        for g in groups:
            got = getattr(one, g)()
            for n in names:
                if n in got:
                    out[n][k] = got[n]
    for n in names:
        unit = CONTOUR_ITEMS[n]["unit"]
        if spacing != 1.0 and unit in ("px", "px2"):
            out[n] = out[n] * (spacing if unit == "px" else spacing * spacing)
    return out


def _periods(items):
    return {n: i["period"] for n, i in items.items() if i["period"]}


def _pick(op, features, items, condition, missing, before, count):
    """(selection, the numbers in the first list) for an object list that may itself be a selection."""
    cond = selectcond.condition(condition)
    also = _BOX_WORDS if items is CONTOUR_ITEMS else {}
    names = _names(op, items, [also.get(n, n) for n in cond.names])
    table = features(names)
    sel = selectcond.select_rows({n: table[also.get(n, n)] for n in cond.names}, cond, missing=missing, periods=_periods(items))
    index = np.arange(count, dtype=np.int64) if before is None else np.asarray(before, np.int64).reshape(-1)
    if index.size != count:
        raise ValueError("%s: 'index' has %d entries for %d objects" % (op, index.size, count))
    return sel, {"index": index[sel.kept], "dropped": index[sel.dropped], "undecided": index[sel.missing],
                 "reasons": sel.reasons(), "notes": sel.notes, "condition": sel.condition}


def contour_select(contour: dict, condition: Any, *, missing: str = "drop", spacing: float = 1.0,
                   close_gap: float = 0.0) -> dict:
    """Select contours by conditions on their features, for example ``"closed and circularity > 0.8"``.

    Parameters
    ----------
    contour : dict
        XLD contours ``{"shape": (H, W), "cs": [(N, 2) arrays of (row, col), ...]}``.
    condition : str
        A condition on the names of :data:`CONTOUR_ITEMS`: ``"length > 50 and line_rms < 0.5"``,
        ``"line_angle_deg in [-10, 10]"`` (nearly level; directions repeat after 180), ``"top(area, 3)"``,
        ``"not outlier(circle_rms, 5)"``. The language is described in :mod:`selectcond`. Only the features that it
        names are computed. ``row1, row2, column1, column2`` are taken for ``row_min, row_max, col_min, col_max``.
    missing : str
        A contour without a value that the condition needs is dropped (``"drop"``, default), kept (``"keep"``) or
        refused (``"error"``); it is listed in ``undecided`` in any case.
    spacing, close_gap : float
        As in :func:`contour_features`.

    Returns
    -------
    dict
        A contour list with the selected contours (``shape``, ``cs``) that goes on into every contour op, and with it
        ``index`` (the number of each one in the input), ``dropped``, ``undecided``, ``reasons`` (one text per entry
        of ``dropped``), ``notes`` and ``condition``. When the input is itself a selection, the numbers are still
        those of the first list. Nothing selected gives an empty ``cs``.
        No contours in the input is an ordinary case, not an error.

    Examples
    --------
        >>> c = {"shape": (50, 50), "cs": [[(0, 0), (3, 4)], [(10, 10), (10, 30), (20, 30), (20, 10), (10, 10)]]}
        >>> r = contour_select(c, "closed and area > 100")
        >>> len(r["cs"]), r["index"].tolist(), r["reasons"]
        (1, [1], ['closed = false (asked: closed); area has no value (asked: area > 100)'])
    """
    op = "contour_select"
    cs = _contours(op, contour)
    sel, more = _pick(op, lambda names: contour_features(contour, names, spacing=spacing, close_gap=close_gap),
                      CONTOUR_ITEMS, condition, missing, contour.get("index"), len(cs))
    return {"shape": contour.get("shape"), "cs": [contour["cs"][i] for i in sel.kept.tolist()], **more}


def _segments(op, segments):
    a = segments.get("segments") if isinstance(segments, dict) else segments
    if a is None:
        raise ValueError("%s: a dict must have the segments under 'segments'" % op)
    a = np.asarray(a, np.float64)
    if a.size == 0:
        a = a.reshape(0, 4)
    if a.ndim != 2 or a.shape[1] != 4:
        raise ValueError("%s: segments must be an (N, 4) array of (row1, col1, row2, col2), got shape %s"
                         % (op, a.shape))
    if not np.isfinite(a).all():
        raise ValueError("%s: segments contain non-finite coordinates" % op)
    return a


def line_features(segments: Any, names: Union[str, Iterable[str], None] = None, *, spacing: float = 1.0) -> dict:
    """Measure straight line segments: length, middle, direction and distance from the origin, one value per segment.

    Parameters
    ----------
    segments : array (N, 4)
        One segment per row: ``(row1, col1, row2, col2)``. The answer of :func:`line_select` is taken as well.
    names : str or list of str, optional
        The features wanted (default: all), see :data:`LINE_ITEMS`.
    spacing : float
        Size of a pixel, for ``length`` and ``origin_distance``.

    Returns
    -------
    dict
        Name → array with one entry per segment. A segment of length 0 has no direction (``nan``).
        An empty input (``segments`` with no rows) returns an empty table
        (reason: an image without any is an ordinary case).

    Examples
    --------
        >>> t = line_features([(0, 0, 3, 4), (10, 5, 10, 25)], ["length", "angle_deg"])
        >>> t["length"].tolist(), t["angle_deg"].round(2).tolist()
        ([5.0, 20.0], [-36.87, 0.0])
    """
    op = "line_features"
    names = _names(op, LINE_ITEMS, names)
    a = _segments(op, segments)
    spacing = _positive(op, "spacing", spacing)
    d = a[:, 2:] - a[:, :2]
    length = np.hypot(d[:, 0], d[:, 1])
    some = length > 0
    angle = np.full(len(a), np.nan)
    angle[some] = _angle(d[some, 0], d[some, 1])
    off = np.full(len(a), np.nan)
    off[some] = np.abs(d[some, 0] * a[some, 1] - d[some, 1] * a[some, 0]) / length[some]
    every = {"length": length * spacing, "row": (a[:, 0] + a[:, 2]) / 2.0, "col": (a[:, 1] + a[:, 3]) / 2.0,
             "angle_deg": angle, "origin_distance": off * spacing,
             "row_min": np.minimum(a[:, 0], a[:, 2]), "row_max": np.maximum(a[:, 0], a[:, 2]),
             "col_min": np.minimum(a[:, 1], a[:, 3]), "col_max": np.maximum(a[:, 1], a[:, 3]),
             "row_start": a[:, 0].copy(), "col_start": a[:, 1].copy(), "row_end": a[:, 2].copy(),
             "col_end": a[:, 3].copy()}
    return {n: every[n] for n in names}


def line_select(segments: Any, condition: Any, *, missing: str = "drop", spacing: float = 1.0) -> dict:
    """Select line segments by length, direction or position, for example ``"length > 40 and angle_deg in [80, 100]"``.

    Parameters
    ----------
    segments : array (N, 4)
        One segment per row: ``(row1, col1, row2, col2)``; or the answer of an earlier call.
    condition : str
        A condition on the names of :data:`LINE_ITEMS`, in the language of :mod:`selectcond`: ``"top(length, 10)"``
        are the ten longest, ``"angle_deg in [-5, 5]"`` the horizontal ones (directions repeat after 180: ``[80, 100]`` is around the vertical).
    missing : str
        ``"drop"`` (default), ``"keep"`` or ``"error"``, as in :func:`contour_select`.
    spacing : float
        Size of a pixel, as in :func:`line_features`.

    Returns
    -------
    dict
        ``segments`` (K, 4), ``index`` (the number of each one in the first list), ``dropped``, ``undecided``,
        ``reasons`` (one text per entry of ``dropped``), ``notes`` and ``condition``.
        An empty input (``segments`` with no rows) returns an empty selection
        (reason: an image without any is an ordinary case).

    Examples
    --------
        >>> r = line_select([(0, 0, 3, 4), (10, 5, 10, 25), (0, 0, 9, 0)], "top(length, 2)")
        >>> r["index"].tolist()
        [1, 2]
    """
    op = "line_select"
    a = _segments(op, segments)
    sel, more = _pick(op, lambda names: line_features(a, names, spacing=spacing), LINE_ITEMS, condition, missing,
                      segments.get("index") if isinstance(segments, dict) else None, len(a))
    return {"segments": a[sel.kept], **more}


def line_parallel_pairs(segments: Any, max_angle: float = 2.0, *, spacing: float = 1.0) -> dict:
    """The pairs of parallel line segments, with their distance and how far they lie side by side.

    Parameters
    ----------
    segments : array (N, 4)
        One segment per row: ``(row1, col1, row2, col2)``; or the answer of :func:`line_select`.
    max_angle : float
        Largest angle between the two, in degrees (0 to 90).
    spacing : float
        Size of a pixel, for ``distance``.

    Returns
    -------
    dict
        A table with one entry per pair: ``first`` and ``second`` (row numbers of ``segments``, first < second),
        ``angle_deg`` between them (0 to 90), ``distance`` across (measured in the middle of the stretch where they lie
        side by side, or of the gap between them), ``overlap`` (the share of the shorter one that lies beside the
        other, 0 to 1) and ``length_ratio`` (shorter / longer). ``selectcond.select_rows`` selects from it, for
        example ``"distance in [8, 12] and overlap > 0.5"``. Segments of length 0 take no part.
        An empty input (``segments`` with no rows) returns an empty table
        (reason: an image without any is an ordinary case).

    Examples
    --------
        >>> t = line_parallel_pairs([(0, 0, 0, 40), (10, 20, 10, 60), (0, 0, 30, 0)])
        >>> t["first"].tolist(), t["second"].tolist(), t["distance"].tolist(), t["overlap"].tolist()
        ([0], [1], [10.0], [0.5])
    """
    op = "line_parallel_pairs"
    a = _segments(op, segments)
    spacing = _positive(op, "spacing", spacing)
    max_angle = _positive(op, "max_angle", max_angle, zero=True)
    if max_angle > 90:
        raise ValueError("%s: max_angle must be at most 90 degrees" % op)
    d = a[:, 2:] - a[:, :2]
    length = np.hypot(d[:, 0], d[:, 1])
    u = d / np.where(length > 0, length, 1.0)[:, None]
    mid = (a[:, 2:] + a[:, :2]) / 2.0
    limit = math.radians(max_angle) + 1e-12
    keep = []
    for i in range(len(a) - 1):
        if length[i] == 0:
            continue
        j = i + 1 + np.flatnonzero(length[i + 1:] > 0)
        dot = u[j] @ u[i]
        across = u[i, 0] * u[j, 1] - u[i, 1] * u[j, 0]
        t = np.arctan2(np.abs(across), np.abs(dot))
        j, t, dot = j[t <= limit], t[t <= limit], dot[t <= limit]
        if not j.size:
            continue
        # the common direction halves the angle between the two
        w = u[i] + np.where(dot < 0, -1.0, 1.0)[:, None] * u[j]
        w /= np.hypot(w[:, 0], w[:, 1])[:, None]
        m = mid[j] - mid[i]                            # everything is measured from the middle of segment i
        half_i, half_j = length[i] / 2.0 * np.abs(w @ u[i]), length[j] / 2.0 * np.abs((w * u[j]).sum(1))
        at_j = (m * w).sum(1)
        lo, hi = np.maximum(-half_i, at_j - half_j), np.minimum(half_i, at_j + half_j)
        s = (lo + hi) / 2.0                            # the middle of the shared stretch, or of the gap
        n = np.column_stack([-w[:, 1], w[:, 0]])

        def height(v, start_s, start_n):
            along, over = (v * w).sum(1), (v * n).sum(1)
            return start_n + (s - start_s) * over / along
        ui = np.broadcast_to(u[i], w.shape)
        dist = np.abs(height(u[j], at_j, (m * n).sum(1)) - height(ui, 0.0, 0.0))
        share = np.clip((hi - lo) / (2.0 * np.minimum(half_i, half_j)), 0.0, 1.0)
        keep.append(np.column_stack([np.full(j.size, i), j, np.degrees(t), dist * spacing, share,
                                     np.minimum(length[i], length[j]) / np.maximum(length[i], length[j])]))
    t = np.vstack(keep) if keep else np.zeros((0, 6))
    return {"first": t[:, 0].astype(np.int64), "second": t[:, 1].astype(np.int64), "angle_deg": t[:, 2],
            "distance": t[:, 3], "overlap": t[:, 4], "length_ratio": t[:, 5]}
