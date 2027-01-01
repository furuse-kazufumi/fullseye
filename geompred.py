# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Robust geometry queries built on the exact predicates in :mod:`predicates`.

The predicates decide the *sign* of an orientation/in-circle/in-sphere determinant
correctly for any float64 input. This module spends those correct signs on the
combinatorial questions that actually break under naive float arithmetic:

* :func:`point_in_polygon` / :func:`point_in_convex_polygon` — inside / on / out,
  via a robust winding number whose edge-crossing decisions use ``orient2d``.
* :func:`is_convex_polygon` — every vertex turns the same way (exact).
* :func:`point_in_tetrahedron` / :func:`point_in_convex_polytope` — 3-D inside /
  on / out from the signs of the face determinants (``orient3d``).
* :func:`is_delaunay_2d` — every triangle's circumcircle is empty (``incircle``);
  returns the offending (triangle, point) pairs so a caller can see *why* not.
* :func:`mesh_orientation_consistent` — adjacent faces traverse their shared edge
  in opposite directions (a topological check; reports the offending edges).

A naive float version of the *same* winding/incircle tests flips its answer on
near-degenerate inputs (points on an edge, cocircular quadruples); these functions
do not, because the sign they branch on is the true sign. Only numpy + stdlib.

Convention: all "inside" queries return a 3-valued int — ``+1`` strictly inside,
``0`` exactly on the boundary, ``-1`` strictly outside — so a caller can treat the
boundary explicitly instead of having it fall arbitrarily to one side.
"""
from __future__ import annotations

import numpy as np

import predicates as _P
from backend_safe import require_int_param

__all__ = [
    "point_in_polygon", "point_in_convex_polygon", "is_convex_polygon",
    "points_in_polygon", "polygon_select_at", "polygon_select_in", "angle_wrap",
    "point_in_tetrahedron", "point_in_convex_polytope",
    "is_delaunay_2d", "mesh_orientation_consistent",
]


def _pts2(poly) -> np.ndarray:
    a = np.asarray(poly, dtype=np.float64)
    if a.ndim != 2 or a.shape[1] != 2:
        raise ValueError(f"expected an (N,2) array of 2-D points, got {a.shape}")
    return a


def _signed_ring_area(points) -> float:
    """Signed area of one closed outline (N, 2): positive when (first, second) column runs counter-clockwise as (x, y).

    The first point is taken off before the products are made. Without that, two products of the size of the coordinates
    squared are subtracted, and a small outline on map coordinates loses most of its digits. The one place for this sum.
    """
    if not len(points):
        return 0.0
    x, y = points[1:, 0] - points[0, 0], points[1:, 1] - points[0, 1]      # the two products with the first point are 0
    return 0.5 * float(np.dot(x[:-1], y[1:]) - np.dot(x[1:], y[:-1]))


def _ring_centroid(points):
    """``(signed area, centre of the enclosed area)`` of one closed outline (N, 2); the centre is None when the area is 0."""
    at = points[0]
    q = points - at
    n = np.roll(q, -1, axis=0)
    cross = q[:, 0] * n[:, 1] - n[:, 0] * q[:, 1]
    twice = float(cross.sum())
    if twice == 0.0:
        return 0.0, None
    return 0.5 * twice, at + ((q + n) * cross[:, None]).sum(axis=0) / (3.0 * twice)


def _on_segment(a, b, p) -> bool:
    """True if p lies on the closed segment a--b (a, b, p already collinear)."""
    return (min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and
            min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))

# --------------------------------------------------------------------------- #
# crossing core: one place for every point-in-polygon question                #
# --------------------------------------------------------------------------- #
#: point x edge pairs held in memory at once
_PAIRS = 1 << 20


def _sides(a, b, c, whole=False):
    """Exact sign of ``orient2d(a[k], b[k], c[k])`` for arrays ``(K, 2)``. *whole*: the products are known to be exact."""
    left = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1])
    right = (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    side = np.sign(left - right)
    if not whole:
        sure = (((left > 0) & (right <= 0)) | ((left < 0) & (right >= 0)) | (left == 0)
                | (np.abs(left - right) >= _P._ORIENT2D_A * (np.abs(left) + np.abs(right))))
        for k in np.flatnonzero(~sure):
            side[k] = _P.orient2d_exact(a[k], b[k], c[k])
    return side


def _ring_crossings(pts, ring, *, boundary=True, tol=0.0):
    """``(winding, crossings, on)`` of the points ``(N, 2)`` against one closed ring ``(M, 2)``.

    An edge is counted when it passes the height of the point (lower end included, upper end not) to the right of it. The side is
    the exact sign of ``orient2d``: the plain product decides where its error bound allows it, rational arithmetic decides the rest.
    ``on`` (``None`` without *boundary*) marks points on an edge, or no farther than *tol* from one.
    """
    n, m = len(pts), len(ring)
    wind, cross = np.zeros(n, np.int64), np.zeros(n, np.int64)
    on = np.zeros(n, bool) if boundary else None
    a, b = ring, np.roll(ring, -1, axis=0)
    ax, ay, bx, by = a[:, 0], a[:, 1], b[:, 0], b[:, 1]
    whole = (n > 0 and max(np.abs(pts).max(), np.abs(ring).max()) < 2.0 ** 25
             and np.array_equal(pts, np.floor(pts)) and np.array_equal(ring, np.floor(ring)))    # products of such numbers are exact
    step = max(1, _PAIRS // m)
    for s in range(0, n, step):
        q = pts[s:s + step]
        px, py = q[:, :1], q[:, 1:]
        above, below = ay <= py, by > py
        need = above == below                          # the edge passes the height of the point
        if boundary:
            need |= ((np.minimum(ax, bx) <= px) & (px <= np.maximum(ax, bx))
                     & (np.minimum(ay, by) <= py) & (py <= np.maximum(ay, by)))
        i, j = np.divmod(np.flatnonzero(need), m)      # only these pairs can matter: few per point
        qx, qy = q[i, 0], q[i, 1]
        side = _sides(a[j], b[j], q[i], whole)
        start, end = ay[j] <= qy, by[j] > qy
        ups = np.bincount(i[start & end & (side > 0)], minlength=len(q))
        downs = np.bincount(i[~start & ~end & (side < 0)], minlength=len(q))
        wind[s:s + step], cross[s:s + step] = ups - downs, ups + downs
        if boundary:
            box = ((np.minimum(ax[j], bx[j]) <= qx) & (qx <= np.maximum(ax[j], bx[j]))
                   & (np.minimum(ay[j], by[j]) <= qy) & (qy <= np.maximum(ay[j], by[j])))
            hit = np.zeros(len(q), bool)
            hit[i[box & (side == 0)]] = True
            if tol > 0:
                hit |= _ring_distance(q, ring) <= tol
            on[s:s + step] = hit
    return wind, cross, on


def _ring_distance(pts, ring):
    """Distance of every point ``(N, 2)`` to the closest edge of the closed ring ``(M, 2)``."""
    d = np.roll(ring, -1, axis=0) - ring
    length2 = np.einsum("ij,ij->i", d, d)
    out = np.empty(len(pts))
    step = max(1, _PAIRS // len(ring))
    for s in range(0, len(pts), step):
        rel = pts[s:s + step, None, :] - ring
        t = np.clip(np.einsum("ijk,jk->ij", rel, d) / np.where(length2 > 0, length2, 1.0), 0.0, 1.0)
        out[s:s + step] = np.hypot(rel[..., 0] - t * d[:, 0], rel[..., 1] - t * d[:, 1]).min(axis=1)
    return out


def _is_ring(value) -> bool:
    """Is this one list of ``(x, y)`` pairs, and not a list of such lists?"""
    if isinstance(value, np.ndarray) and value.dtype != object:
        return value.ndim == 2
    try:
        return np.ndim(value[0][0]) == 0
    except (IndexError, TypeError, KeyError):
        return True                                    # let _ring name what is wrong


def _ring(value, op: str) -> np.ndarray:
    try:
        ring = np.asarray(value, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{op}: a polygon must be an (N, 2) list of numbers (x, y)") from exc
    if ring.ndim != 2 or ring.shape[1] != 2 or len(ring) < 3:
        raise ValueError(f"{op}: a polygon must be an (N, 2) list of (x, y) with at least 3 corners, got shape {ring.shape}")
    if not np.isfinite(ring).all():
        raise ValueError(f"{op}: a polygon holds NaN or infinity")
    return ring


def _rings(polygon, op: str) -> list:
    """The closed rings of one polygon: ``(N, 2)``, a list of those, or a contour (``{"cs": [(row, col), ...]}``)."""
    if isinstance(polygon, dict):
        if "cs" not in polygon:
            raise ValueError(f"{op}: a contour needs the key 'cs'; got {sorted(map(str, polygon))}")
        rings = [_ring(c, op)[:, ::-1] for c in polygon["cs"]]     # a contour holds (row, col)
    elif _is_ring(polygon):
        rings = [_ring(polygon, op)]
    else:
        rings = [_ring(r, op) for r in polygon]
    if not rings:
        raise ValueError(f"{op}: the polygon is empty")
    return rings


def _rule_and_tol(rule, tol, op: str) -> float:
    if rule not in ("evenodd", "winding"):
        raise ValueError(f"{op}: rule must be 'evenodd' or 'winding', got {rule!r}")
    return _finite(tol, "tol", op, low=0.0)


def _finite(value, name: str, op: str, low=None) -> float:
    if isinstance(value, (bool, np.bool_)) or np.ndim(value) != 0:
        raise ValueError(f"{op}: {name} must be one number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{op}: {name} must be a number, got {value!r}") from exc
    if not np.isfinite(number) or (low is not None and number < low):
        raise ValueError(f"{op}: {name} must be finite" + ("" if low is None else f" and at least {low:g}") + f", got {value!r}")
    return number


def _classify(pts, rings, rule, tol):
    wind = np.zeros(len(pts), np.int64)
    cross, on = wind.copy(), np.zeros(len(pts), bool)
    for ring in rings:
        w, c, o = _ring_crossings(pts, ring, tol=tol)
        wind, cross, on = wind + w, cross + c, on | o
    inside = (cross & 1).astype(bool) if rule == "evenodd" else wind != 0
    return np.where(on, 0, np.where(inside, 1, -1)).astype(np.int64)


def points_in_polygon(points_xy, polygon_xy, rule: str = "evenodd", tol: float = 0.0):
    """Tell for each point whether it lies inside a polygon (+1), on its border (0) or outside (-1).

    Works for concave outlines, holes, several outlines and outlines that cross themselves. The direction in which the corners
    are listed does not matter for one outline. The sign of every side test is exact, so a point on an edge is never pushed to
    one side by rounding.

    Parameters
    ----------
    points_xy : array_like
        One point ``(x, y)`` or many ``(N, 2)``. **x is the column and y the row** of an image; the centre of the pixel in column 3
        and row 5 is ``(3, 5)``. The point that a person clicked in a window (``marked=x,y``) goes in as it is.
    polygon_xy : array_like
        Corners ``(M, 2)`` as ``(x, y)``, closed by itself. A list of such arrays is one shape of several outlines: with
        ``"evenodd"`` an outline inside another one is a hole. A contour (``{"cs": ...}``, points as row, column) is accepted too.
    rule : str
        ``"evenodd"``: inside when a ray from the point meets the outline an odd number of times. ``"winding"``: inside when the
        outline runs around the point at least once. They differ where an outline crosses or covers itself: the middle of a
        five-pointed star is outside by the first and inside by the second. With ``"winding"`` a hole must run the other way round.
    tol : float
        Width of the border: points no farther than this from an edge answer 0. ``0`` means exactly on the edge.

    Returns
    -------
    int or ndarray
        +1, 0 or -1; an ``int`` for one point, an integer array ``(N,)`` for many. ``result >= 0`` counts the border as inside.
        Empty input (``points_xy`` with 0 points) returns an empty array (reason: no point was asked about).

    The same answer comes from adding up the angles from corner to corner as seen from the point, each brought to ±180 degrees
    with :func:`angle_wrap`: ±360 inside, 0 outside. This op needs no angles and is therefore faster and exact.
    To choose the polygons inside a rectangle use :func:`polygon_select_in`.
    To choose one of several polygons with a click use :func:`polygon_select_at`; for a label image or a mask
    ``blob_select_at`` and ``region_select_at``.
    """
    op = "points_in_polygon"
    tol = _rule_and_tol(rule, tol, op)
    try:
        pts = np.asarray(points_xy, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{op}: points_xy must be (x, y) or an (N, 2) list of numbers") from exc
    if pts.size == 0 and pts.ndim in (1, 2):
        pts = pts.reshape(0, 2)
    if pts.ndim not in (1, 2) or pts.shape[-1] != 2:
        raise ValueError(f"{op}: points_xy must be (x, y) or an (N, 2) list, got shape {pts.shape}")
    if not np.isfinite(pts).all():
        raise ValueError(f"{op}: points_xy holds NaN or infinity")
    out = _classify(pts.reshape(-1, 2), _rings(polygon_xy, op), rule, tol)
    return int(out[0]) if pts.ndim == 1 else out


def _clicked(x, y, row, col, op: str):
    """The point as ``(x, y)``, from ``x`` and ``y`` or from ``row`` and ``col``: never from both and never by position."""
    given = [k for k, v in (("x", x), ("y", y), ("row", row), ("col", col)) if v is not None]
    if given not in (["x", "y"], ["row", "col"]):
        raise ValueError(f"{op}: give the point as x= and y=, or as row= and col=; got {', '.join(given) or 'neither'}")
    return (_finite(x, "x", op), _finite(y, "y", op)) if x is not None else (_finite(col, "col", op), _finite(row, "row", op))


def _polygon_area(rings) -> float:
    """Area of a polygon; an outline inside an odd number of the others is a hole."""
    total = 0.0
    for i, ring in enumerate(rings):
        rel = ring - ring[0]
        nx, ny = np.roll(rel[:, 0], -1), np.roll(rel[:, 1], -1)
        depth = sum(int(_ring_crossings(ring[:1], other, boundary=False)[1][0]) & 1 for j, other in enumerate(rings) if j != i)
        total += (-1.0 if depth & 1 else 1.0) * 0.5 * abs(float(np.sum(rel[:, 0] * ny - nx * rel[:, 1])))
    return abs(total)


def _polygons(polygons_xy, op: str):
    """``(as given, rings)`` of every polygon of a list; a contour holds one polygon per line of points."""
    if isinstance(polygons_xy, dict):
        given = list(polygons_xy.get("cs", ()))
        return given, ([[r] for r in _rings(polygons_xy, op)] if given or "cs" not in polygons_xy else [])
    given = list(polygons_xy)
    if given and _is_ring(polygons_xy):
        given = [polygons_xy]
    return given, [_rings(p, op) for p in given]


def _pick(found: dict, area: dict, pick, op: str) -> tuple[list, list]:
    """All that match, in order, and the picked ones. *found* maps a number to its distance."""
    order = sorted(found, key=lambda k: (found[k], area[k], k))
    if isinstance(pick, str) and pick in ("smallest", "largest", "all"):
        near = [k for k in order if found[k] == found[order[0]]] if order else []
        # among equals in area the smaller number wins, for the largest as well
        return order, order if pick == "all" else near[:1] if pick == "smallest" else sorted(near, key=lambda k: (-area[k], k))[:1]
    if isinstance(pick, str):
        raise ValueError(f"{op}: pick must be 'smallest', 'largest', 'all' or a position from 1, got {pick!r}")
    n = require_int_param(pick, "pick", op, minimum=1)
    if order and n > len(order):
        raise ValueError(f"{op}: pick={n}, but only {len(order)} match at this point: {order}")
    return order, order[n - 1:n]


def polygon_select_at(polygons_xy, *, x: float | None = None, y: float | None = None, row: float | None = None,
                      col: float | None = None, tol: float = 0.0, rule: str = "evenodd", pick="smallest") -> dict:
    """Choose the polygon that contains a point, for example the one a person clicked.

    When several contain the point, ``indices`` names them all and the smallest one is chosen, which is the inner one of nested
    outlines. A point on the border counts as contained. When none contains it the answer is ``found=False``: the nearest one is
    not guessed, unless *tol* allows a distance.

    Parameters
    ----------
    polygons_xy : list
        Polygons, each ``(N, 2)`` as ``(x, y)`` or a list of outlines (a hole is an outline inside another). A contour
        (``{"cs": [...]}``, points as row, column) counts as one polygon per line of points.
    x, y : float, optional
        The point: x = column, y = row, as in ``marked=x,y`` of a window.
    row, col : float, optional
        The same point the other way round. Give one pair or the other, always by name, so that they cannot be mixed up.
    tol : float
        When no polygon contains the point, polygons whose border is at most this far away count too, the nearest one first.
    rule : str
        ``"evenodd"`` or ``"winding"``, see :func:`points_in_polygon`.
    pick : str or int
        Which of the matching ones is chosen: ``"smallest"``, ``"largest"``, ``"all"``, or its position in ``indices``, from 1.

    Returns
    -------
    dict
        ``found``; ``indices``, the places in the list (from 0) of all that match, the smallest area first and the lower place
        first among equals (with *tol*: the nearest first); ``chosen``, the list of the picked ones; ``index``, the first of
        them (``None`` when there is none), and ``polygon``, as it was given; its ``distance``, 0 when it contains the point,
        and its ``area``.
        Empty input (``polygons_xy`` with 0 polygons) returns ``found=False`` (reason: nothing contains the point).

    ``hx_select_xld_point`` answers another question: it takes the point as fractions 0..1 of the image and tests the box around
    each contour, not the contour.
    """
    op = "polygon_select_at"
    point = np.array([_clicked(x, y, row, col, op)])
    tol = _rule_and_tol(rule, tol, op)
    given, shapes = _polygons(polygons_xy, op)
    hits = [i for i, rings in enumerate(shapes) if _classify(point, rings, rule, 0.0)[0] >= 0]
    distance, area = dict.fromkeys(hits, 0.0), {}
    if not hits and tol > 0:
        for i, rings in enumerate(shapes):
            d = min(float(_ring_distance(point, r)[0]) for r in rings)
            if d <= tol:
                distance[i] = d
    for i in distance:
        area[i] = _polygon_area(shapes[i])
    order, chosen = _pick(distance, area, pick, op)
    best = chosen[0] if chosen else None
    return {"found": bool(chosen), "index": best, "indices": order, "chosen": chosen,
            "polygon": given[best] if chosen else None, "distance": distance.get(best), "area": area.get(best)}


def _area_ring(area, op: str):
    """The outline ``(M, 2)`` of a dragged area as closed points ``(x, y)``; ``None`` when it covers no pixel.

    ``(x, y, width, height)`` counts whole pixels, two corners or an outline are points, border included.
    """
    try:
        a = np.asarray(area, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{op}: area must be (x, y, width, height), two corners or an outline of (x, y)") from exc
    if a.shape != (4,) and not (a.ndim == 2 and a.shape[1] == 2 and len(a) >= 2):
        raise ValueError(f"{op}: area must be (x, y, width, height), two corners [(x, y), (x, y)] or an outline (N, 2), got shape {a.shape}")
    if not np.isfinite(a).all():
        raise ValueError(f"{op}: area holds NaN or infinity")
    if a.shape == (4,):
        x, y, width, height = a
        if width < 0 or height < 0:
            raise ValueError(f"{op}: width and height must not be negative, got {width:g} and {height:g}; "
                             "give two corners [(x, y), (x, y)] to start from any corner")
        if width == 0 or height == 0:
            return None
        a = np.array([(x - 0.5, y - 0.5), (x - 0.5 + width, y - 0.5 + height)])
    if len(a) == 2:
        (x0, y0), (x1, y1) = a.min(axis=0), a.max(axis=0)
        a = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    return a


def _is_box(ring) -> bool:
    return len(ring) == 4 and set(map(tuple, ring)) == {(x, y) for x in ring[:, 0] for y in ring[:, 1]}


def _edge_pairs(rings, area):
    """All pairs of an edge of *rings* and an edge of *area*: their four end points, each ``(K, 2)``."""
    a = np.concatenate(rings)
    b = np.concatenate([np.roll(r, -1, axis=0) for r in rings])
    c, d = area, np.roll(area, -1, axis=0)
    i, j = np.divmod(np.arange(len(a) * len(c)), len(c))
    return a[i], b[i], c[j], d[j]


def _touches(rings, area, rule) -> bool:
    """Do the polygon and the closed area share at least one point?"""
    corners = np.concatenate(rings)
    if (_classify(corners, [area], "evenodd", 0.0) >= 0).any() or (_classify(area, rings, rule, 0.0) >= 0).any():
        return True
    a, b, c, d = _edge_pairs(rings, area)
    near = ((np.minimum(a, b) <= np.maximum(c, d)) & (np.minimum(c, d) <= np.maximum(a, b))).all(axis=1)
    a, b, c, d = a[near], b[near], c[near], d[near]
    return bool(((_sides(a, b, c) * _sides(a, b, d) <= 0) & (_sides(c, d, a) * _sides(c, d, b) <= 0)).any())


def _lies_in(rings, area) -> bool:
    """Does the whole outline of the polygon lie in the closed area?"""
    corners = np.concatenate(rings)
    if _is_box(area):
        return bool(((corners >= area.min(axis=0)) & (corners <= area.max(axis=0))).all())
    if (_classify(corners, [area], "evenodd", 0.0) < 0).any():
        return False
    # the area may be concave: cut every edge where it meets the area's outline and look at the middle of each piece
    a, b, c, d = _edge_pairs(rings, area)
    u, v, w = b - a, d - c, c - a
    cross = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        cut = (w[:, 0] * v[:, 1] - w[:, 1] * v[:, 0]) / cross
    cut = np.where(np.isfinite(cut) & (cut > 0) & (cut < 1), cut, 0.0).reshape(-1, len(area))
    cut = np.sort(np.concatenate([cut, np.ones((len(cut), 1))], axis=1), axis=1)
    cut = np.concatenate([np.zeros((len(cut), 1)), cut], axis=1)
    middle = 0.5 * (cut[:, 1:] + cut[:, :-1])
    start, step = a[::len(area)], u[::len(area)]
    points = (start[:, None] + middle[..., None] * step[:, None]).reshape(-1, 2)
    slack = 1e-12 * max(1.0, float(np.abs(area).max()), float(np.abs(corners).max()))
    return bool((_classify(points, [area], "evenodd", slack) >= 0).all())


def _near_boxes(shapes, area, inside: bool) -> list:
    """Places of the polygons whose upright box lies in the box of the area (*inside*) or meets it; only these can be hits."""
    if not shapes:
        return []
    corners = np.concatenate([ring for rings in shapes for ring in rings])
    count = np.array([sum(len(ring) for ring in rings) for rings in shapes])
    first = np.cumsum(count) - count
    low, high = np.minimum.reduceat(corners, first), np.maximum.reduceat(corners, first)
    top, bottom = area.min(axis=0), area.max(axis=0)
    near = (low >= top) & (high <= bottom) if inside else (low <= bottom) & (high >= top)
    return np.flatnonzero(near.all(axis=1)).tolist()


def _how(how, op: str) -> bool:
    if how not in ("inside", "touch"):
        raise ValueError(f"{op}: how must be 'inside' or 'touch', got {how!r}")
    return how == "inside"


def polygon_select_in(polygons_xy, area, how: str = "inside", rule: str = "evenodd") -> dict:
    """Choose the polygons that lie in a rectangle, for example the one a person dragged, or that it touches.

    The real shapes are compared, not the boxes around them: a rectangle in the empty corner of an L touches nothing.

    Parameters
    ----------
    polygons_xy : list
        As for :func:`polygon_select_at`; they may overlap.
    area : array_like
        ``(x, y, width, height)`` in whole pixels, as in ``marked=x,y,width,height`` of a window: it reaches half a pixel beyond the
        centres of its outer pixels, and with a width or height of 0 it holds nothing. Or two opposite corners
        ``[(x, y), (x, y)]``, in any order; the same number twice makes a line or a point. Or an outline ``(N, 2)`` with at
        least 3 corners. It may reach beyond the picture.
    how : str
        ``"inside"``: the whole polygon lies in the area. ``"touch"``: they share at least one point; so does an area that lies
        completely within the polygon, but not one in its hole. The border belongs to both.
    rule : str
        ``"evenodd"`` or ``"winding"`` for the polygons, see :func:`points_in_polygon`.

    Returns
    -------
    dict
        ``found``; ``indices`` and ``chosen``, the same list of places in the list (from 0), in rising order; ``polygons``, the
        chosen ones as they were given.
        Empty input (``polygons_xy`` with 0 polygons) returns ``found=False`` (reason: nothing lies in the area).
    """
    op = "polygon_select_in"
    inside = _how(how, op)
    _rule_and_tol(rule, 0.0, op)
    ring = _area_ring(area, op)
    given, shapes = _polygons(polygons_xy, op)
    hits = [] if ring is None else [i for i in _near_boxes(shapes, ring, inside)
                                    if (_lies_in(shapes[i], ring) if inside else _touches(shapes[i], ring, rule))]
    return {"found": bool(hits), "indices": hits, "chosen": list(hits), "polygons": [given[i] for i in hits]}


# --------------------------------------------------------------------------- #
# angles around a reference                                                   #
# --------------------------------------------------------------------------- #
def _wrap_low(a, period):
    """Into ``[-period/2, period/2)``."""
    return (a + period / 2.0) % period - period / 2.0


def angle_wrap(angle, ref: float = 0.0, period: float | None = None, unit: str = "deg"):
    """Bring angles into the range of half a turn on either side of a reference angle.

    The result differs from the input by whole turns only and lies in ``[ref - period/2, ref + period/2)``: **the lower limit
    belongs to the range, the upper one does not**, so with ``ref=0`` both 180 and -180 give -180. An angle that is already in
    the range comes back unchanged.

    Parameters
    ----------
    angle : float or array_like
        One angle, an array of any shape or a column of a table.
    ref : float or array_like
        The reference, the middle of the range; an array is matched to *angle* element by element.
    period : float, optional
        What counts as the same direction, in *unit*. Left out: one full turn (360 degrees). For a line or the main axis of an
        ellipse, which has no front end, give 180 (pi in radians): the range is then 90 on either side.
    unit : str
        ``"deg"`` or ``"rad"``, for *angle*, *ref*, *period* and the result.

    Returns
    -------
    float or ndarray
        A ``float`` for one angle, otherwise a float64 array. NaN and infinity are refused.
        Empty input (``angle`` with 0 elements) returns an empty array (reason: a column of a table may have no rows).

    The signed shortest way from angle *a* to angle *b* is ``angle_wrap(b - a)``: from 350 to 10 degrees it is 20, not -340.
    Added up from corner to corner of a polygon as seen from a point, these differences give ±360 inside and 0 outside;
    :func:`points_in_polygon` answers that without angles.
    """
    op = "angle_wrap"
    if unit not in ("deg", "rad"):
        raise ValueError(f"{op}: unit must be 'deg' or 'rad', got {unit!r}")
    period = (360.0 if unit == "deg" else 2.0 * np.pi) if period is None else _finite(period, "period", op)
    if period <= 0:
        raise ValueError(f"{op}: period must be greater than 0, got {period!r}")
    values = []
    for name, value in (("angle", angle), ("ref", ref)):
        raw = np.asarray(value)
        if raw.dtype.kind not in "iuf" and raw.size:
            raise ValueError(f"{op}: {name} must hold real numbers, got dtype {raw.dtype}")
        raw = raw.astype(np.float64)
        if not np.isfinite(raw).all():
            raise ValueError(f"{op}: {name} holds NaN or infinity")
        values.append(raw)
    try:
        a, r = np.broadcast_arrays(*values)
    except ValueError as exc:
        raise ValueError(f"{op}: angle {values[0].shape} and ref {values[1].shape} do not fit together") from exc
    half = period / 2.0
    low, high = r - half, r + half
    turn = np.fmod(a - r, period)                      # exact remainder, so many turns do not add up errors
    turn = np.where(turn >= half, turn - period, np.where(turn < -half, turn + period, turn))
    out = r + turn
    out = np.where(out >= high, out - period, out)     # the sum may round up to the open end
    out = np.where((a >= low) & (a < high), a, np.maximum(out, low))
    return float(out) if out.ndim == 0 else out


# --------------------------------------------------------------------------- #
# 2-D point-in-polygon                                                        #
# --------------------------------------------------------------------------- #
def point_in_polygon(pt, poly) -> int:
    """Robust point-in-polygon for a simple polygon (any winding, convex or not).

    Returns +1 inside, 0 on the boundary, -1 outside. Uses a winding-number rule
    whose "is the crossing to the left?" test is the exact :func:`predicates.orient2d`
    sign, so a point sitting exactly on an edge or vertex is reported as boundary
    (0) rather than being pushed inside or outside by rounding.
    """
    v = _pts2(poly)
    if v.shape[0] < 3:
        raise ValueError("polygon needs at least 3 vertices")
    p = np.asarray(pt, dtype=np.float64).reshape(-1)[:2]
    wind, _, on = _ring_crossings(p[None, :], v)
    return 0 if on[0] else 1 if wind[0] != 0 else -1


def is_convex_polygon(poly) -> bool:
    """True if the polygon is convex (all vertices turn the same way; collinear
    vertices allowed). Exact — uses :func:`predicates.orient2d_exact`."""
    v = _pts2(poly)
    n = v.shape[0]
    if n < 3:
        return False
    sign = 0
    for i in range(n):
        s = _P.orient2d_exact(v[i], v[(i + 1) % n], v[(i + 2) % n])
        if s == 0:
            continue                                   # collinear triple: allowed
        if sign == 0:
            sign = s
        elif s != sign:
            return False                               # a turn the other way: concave
    return True


def point_in_convex_polygon(pt, poly) -> int:
    """Fast robust query for a *convex* polygon (vertices in either orientation).

    Returns +1 / 0 / -1. Determines the polygon's orientation with an exact signed
    area so the caller need not pass CCW; every edge must keep the query point on
    the interior side (``orient2d`` sign), with a boundary hit giving 0.
    """
    v = _pts2(poly)
    n = v.shape[0]
    if n < 3:
        raise ValueError("polygon needs at least 3 vertices")
    p = np.asarray(pt, dtype=np.float64).reshape(-1)[:2]
    # exact orientation of the polygon (sign of twice its signed area, fan from v0)
    area2 = 0
    for i in range(1, n - 1):
        area2 += _P.orient2d_exact(v[0], v[i], v[i + 1])
    poly_sign = (area2 > 0) - (area2 < 0)
    if poly_sign == 0:
        raise ValueError("degenerate (zero-area) polygon")
    on_boundary = False
    for i in range(n):
        a, b = v[i], v[(i + 1) % n]
        s = _P.orient2d(a, b, p)
        if s == poly_sign:
            continue
        if s == 0:
            if _on_segment(a, b, p):
                on_boundary = True
                continue
            return -1                                  # collinear but off the edge
        return -1                                      # wrong side of an edge
    return 0 if on_boundary else 1


# --------------------------------------------------------------------------- #
# 3-D point-in-tetrahedron / convex polytope                                  #
# --------------------------------------------------------------------------- #
def point_in_tetrahedron(pt, tet) -> int:
    """Robust point-in-tetrahedron. Returns +1 inside, 0 on the boundary
    (face/edge/vertex), -1 outside. Uses the four face determinants (``orient3d``);
    raises on a degenerate (flat) tetrahedron."""
    t = np.asarray(tet, dtype=np.float64)
    if t.shape != (4, 3):
        raise ValueError(f"tetrahedron needs shape (4,3), got {t.shape}")
    a, b, c, d = t
    p = np.asarray(pt, dtype=np.float64).reshape(-1)[:3]
    d0 = _P.orient3d(a, b, c, d)
    if d0 == 0:
        raise ValueError("degenerate (coplanar) tetrahedron")
    # sign, relative to the tet's own orientation, of p against each face
    s = (_P.orient3d(p, b, c, d), _P.orient3d(a, p, c, d),
         _P.orient3d(a, b, p, d), _P.orient3d(a, b, c, p))
    ref = 1 if d0 > 0 else -1
    boundary = False
    for si in s:
        rel = si * ref
        if rel < 0:
            return -1                                  # p on the far side of a face
        if rel == 0:
            boundary = True
    return 0 if boundary else 1


def point_in_convex_polytope(pt, verts, faces) -> int:
    """Robust query for a convex polytope given ``verts`` (N,3) and triangular
    ``faces`` (M,3 indices). Face winding need not be supplied: the interior side
    of each face is fixed by the polytope's centroid. Returns +1 / 0 / -1."""
    V = np.asarray(verts, dtype=np.float64)
    from mesh import _integer_faces
    F = _integer_faces(faces, "faces", "point_in_convex_polytope")
    if V.ndim != 2 or V.shape[1] != 3:
        raise ValueError("verts must be (N,3)")
    if F.ndim != 2 or F.shape[1] != 3:
        raise ValueError("faces must be (M,3) triangle indices")
    p = np.asarray(pt, dtype=np.float64).reshape(-1)[:3]
    centroid = V.mean(axis=0)
    boundary = False
    for (i, j, k) in F:
        a, b, c = V[i], V[j], V[k]
        s_in = _P.orient3d(a, b, c, centroid)          # which side is the interior
        if s_in == 0:
            continue                                   # centroid on face plane: skip
        s_p = _P.orient3d(a, b, c, p)
        rel = s_p * s_in
        if rel < 0:
            return -1                                  # p outside this face's halfspace
        if rel == 0:
            boundary = True
    return 0 if boundary else 1


# --------------------------------------------------------------------------- #
# Delaunay validity (2-D) and mesh orientation                                #
# --------------------------------------------------------------------------- #
def is_delaunay_2d(points, triangles):
    """Check whether a 2-D triangulation is Delaunay: no vertex lies strictly
    inside any triangle's circumcircle. Returns ``(ok, violations)`` where
    ``violations`` is a list of ``(triangle_index, point_index)`` pairs whose point
    is strictly inside that triangle's circumcircle. Uses exact :func:`incircle`,
    so a point exactly *on* a circumcircle (a valid, common degeneracy) is not
    flagged. O(#triangles * #points)."""
    P = _pts2(points)
    T = np.asarray(triangles, dtype=np.int64)
    if T.ndim != 2 or T.shape[1] != 3:
        raise ValueError("triangles must be (M,3) vertex indices")
    n = P.shape[0]
    violations = []
    for ti, (i, j, k) in enumerate(T):
        a, b, c = P[i], P[j], P[k]
        # incircle expects CCW (a,b,c); flip the last two if this triangle is CW so
        # a positive result always means "strictly inside".
        if _P.orient2d(a, b, c) < 0:
            b, c = c, b
            j, k = k, j
        if _P.orient2d(a, b, c) == 0:
            continue                                   # degenerate triangle: skip
        tri_v = {int(i), int(j), int(k)}
        for m in range(n):
            if m in tri_v:
                continue
            if _P.incircle(a, b, c, P[m]) > 0:
                violations.append((ti, m))
    return (len(violations) == 0, violations)


def mesh_orientation_consistent(faces):
    """Check that a triangle mesh is consistently oriented: every interior edge is
    traversed in *opposite* directions by its two incident faces. Returns
    ``(ok, bad_edges)``; ``bad_edges`` lists ``(u, v)`` edges that are either
    traversed the same way by two faces (an orientation flip) or shared by more
    than two faces (non-manifold). Topological — no coordinates needed."""
    from mesh import _integer_faces
    F = _integer_faces(faces, "faces", "mesh_orientation_consistent")
    if F.ndim != 2 or F.shape[1] != 3:
        raise ValueError("faces must be (M,3) vertex indices")
    directed = {}                                      # (u,v) -> count
    for (i, j, k) in F:
        for u, v in ((int(i), int(j)), (int(j), int(k)), (int(k), int(i))):
            directed[(u, v)] = directed.get((u, v), 0) + 1
    bad = []
    seen = set()
    for (u, v), cnt in directed.items():
        key = (min(u, v), max(u, v))
        if key in seen:
            continue
        seen.add(key)
        fwd = directed.get((u, v), 0)
        rev = directed.get((v, u), 0)
        if fwd + rev > 2:
            bad.append(key)                            # non-manifold edge
        elif fwd == 2 or rev == 2:
            bad.append(key)                            # both faces traverse it alike
    return (len(bad) == 0, bad)
