# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Surface area and sphericity of 3-D real-run regions, measured on an iso-surface.

The region is sampled at voxel centres (``rule="center"``: voxel ``c`` is in iff
``c + 0.5`` is inside a run) and the 0.5 iso-surface of those samples is built by
marching cubes:

* on an edge along a leading axis the vertex is the midpoint (the linear
  interpolation of 0 and 1);
* on an edge along the last axis the vertex is moved by the covered length of the
  edge, measured from the inside sample, so a single real endpoint between the two
  centres is hit exactly (on pixel boundaries this is the midpoint again);
* on a cube face with two diagonal inside corners the inside corners are kept apart;
* each polygon of a cube is cut into triangles around the mean of its vertices.

The surface is closed and wound outward.  ``surface_area`` is the sum of the triangle
areas and ``mesh_volume`` the volume it encloses; ``sphericity`` is
``pi**(1/3) * (6 V)**(2/3) / A`` with both taken from that surface, so it is at most 1.
Coordinates are run coordinates (rows and columns); the pitch is not applied.

A real-run region is stored as runs, not as a mesh of triangles, so it has no surface
of its own: the area is an approximation measured on a surface built from the runs, and
it is biased.  The surface keeps the staircase of the voxels, so it does not converge
to the smooth area.  On digital balls of radius 10 to 80 the area stays about 6 % above
``4 pi r**2`` (1.057 to 1.062) and the sphericity levels off near 0.94 (0.934 when the
endpoints are whole pixels); a cube of side 16 gives 0.96 of ``6 a**2`` and one of side
64 gives 0.99.  The volume inside the surface does converge, and the region's own
volume (the summed run lengths, ``area()``) is exact.  Compare these values between
regions measured the same way, not with the smooth figures.

:func:`surface_area_crofton` and :func:`sphericity_crofton` are a second, separate
measure: the Cauchy-Crofton formula on 13 lattice directions, computed with set
operations on the runs.  It is faster, uses real endpoints, and converges on balls
(see its docstring); the defaults above stay the iso-surface.  :func:`mean_breadth`
uses the same directions for the Euler numbers of planar sections, and
:func:`intrinsic_volumes` gathers the four Minkowski functionals (the three of a 2-D
region too).
"""
from __future__ import annotations

import itertools
import math

import numpy as np

from . import _keys as K
from . import family as FM
from .runset import RunSet, intersection, symmetric_difference, translate, union

__all__ = ["surface_area", "mesh_volume", "sphericity", "iso_surface"]

_CORNER = np.array([[a, b, c] for a in (0, 1) for b in (0, 1) for c in (0, 1)], np.int64)
_EDGES = [(p, p | (1 << (2 - d)), d) for d in range(3) for p in range(8)
          if not p & (1 << (2 - d))]
_EDGE_ID = {(p, q): i for i, (p, q, _) in enumerate(_EDGES)}
_EDGE_ID.update({(q, p): i for (p, q), i in list(_EDGE_ID.items())})


def _faces():
    """Corner cycles of the six cube faces, counter-clockwise seen from outside."""
    out = []
    for d in range(3):
        for s in (0, 1):
            ks = [k for k in range(8) if _CORNER[k, d] == s]
            n = np.zeros(3)
            n[d] = 2 * s - 1
            u = np.eye(3)[(d + 1) % 3]
            w = np.cross(n, u)
            c = _CORNER[ks] - 0.5
            ang = np.arctan2(c @ w, c @ u)
            out.append([ks[i] for i in np.argsort(ang)])
    return out


def _polygons(cfg):
    """Closed polygons (lists of edge ids) of one cube configuration."""
    inside = [(cfg >> k) & 1 for k in range(8)]
    nxt = {}
    for f in _FACES:
        v = [inside[k] for k in f]
        for i in range(4):
            if v[i] and not v[i - 1]:
                j = i
                while v[(j + 1) % 4]:
                    j = (j + 1) % 4
                a = _EDGE_ID[(f[j], f[(j + 1) % 4])]
                b = _EDGE_ID[(f[i - 1], f[i])]
                nxt[b] = a
    polys = []
    while nxt:
        e0, p = next(iter(nxt)), []
        e = e0
        while True:
            p.append(e)
            e = nxt.pop(e)
            if e == e0:
                break
        polys.append(p)
    return polys


_FACES = _faces()
_POLYS = [_polygons(c) for c in range(256)]


def _coverage(X, x0, rows, cols):
    """Covered length (pixels) of ``[c + 0.5, c + 1.5)`` in each queried row, ``c`` the
    pixel column ``x0 + cols``."""
    q = X.quantum
    one = int(round(1 / q))
    a = np.round((x0 + cols + 0.5) / q).astype(np.int64)
    ordk, ordr = np.unique(X.keys, return_inverse=True)
    lo = min(int(X.ustarts.min()), int(a.min()))
    span = max(int(X.uends.max()), int(a.max()) + one) - lo + 2
    s = ordr * span + (X.ustarts - lo)
    e = ordr * span + (X.uends - lo)
    cum = np.concatenate([[0], np.cumsum(e - s)])
    base = np.searchsorted(ordk, K.encode(rows, X.space)) * span - lo

    def C(xu):
        xp = base + xu
        j = np.searchsorted(s, xp, side="right") - 1
        jj = np.maximum(j, 0)
        return np.where(j >= 0, cum[jj] + np.minimum(xp, e[jj]) - s[jj], 0)

    return (C(a + one) - C(a)) * q


def iso_surface(X):
    """The iso-surface as ``(triangles (m, 3, 3) as (row0, row1, x) points, outward)``;
    see the module text."""
    if X.ndim != 3:
        raise ValueError("iso_surface takes a 3-D region (got %d-D)" % X.ndim)
    if not len(X):
        return np.zeros((0, 3, 3))
    (r0, r1), (s0, s1), (xa, xb) = X.bbox()
    x0, x1 = int(math.floor(xa)) - 1, int(math.ceil(xb)) + 1
    box = ((r0 - 1, r1 + 1), (s0 - 1, s1 + 1), (x0, x1))
    F = X.to_dense(box, rule="center").astype(np.uint8)
    n0, n1, n2 = (v - 1 for v in F.shape)
    cfg = np.zeros((n0, n1, n2), np.int64)
    for k, (a, b, c) in enumerate(_CORNER):
        cfg |= F[a:a + n0, b:b + n1, c:c + n2].astype(np.int64) << k
    tris = []
    for c in np.unique(cfg):
        if c in (0, 255):
            continue
        cell = np.argwhere(cfg == c)
        verts = {}
        for poly in _POLYS[c]:
            for eid in poly:
                if eid in verts:
                    continue
                p, qq, d = _EDGES[eid]
                v = (cell + _CORNER[p]).astype(np.float64)
                if d < 2:
                    v[:, d] += 0.5
                else:
                    ins = p if (c >> p) & 1 else qq
                    sgn = 1.0 if ins == p else -1.0
                    at = cell + _CORNER[ins]
                    rows = np.stack([r0 - 1 + at[:, 0], s0 - 1 + at[:, 1]], axis=1)
                    L = _coverage(X, x0, rows, cell[:, 2])
                    v = (cell + _CORNER[ins]).astype(np.float64)
                    v[:, 2] += sgn * L
                verts[eid] = v
            P = np.stack([verts[e] for e in poly], axis=1)
            m = P.mean(axis=1)
            for i in range(len(poly)):
                tris.append(np.stack([m, P[:, i], P[:, (i + 1) % len(poly)]], axis=1))
    T = np.concatenate(tris)
    T += np.array([r0 - 0.5, s0 - 0.5, x0 + 0.5])
    return T


def _area_volume(X):
    T = iso_surface(X)
    if not len(T):
        return 0.0, 0.0
    o = T.reshape(-1, 3).min(axis=0)
    a, b, c = T[:, 0] - o, T[:, 1] - o, T[:, 2] - o
    cr = np.cross(b - a, c - a)
    A = float(np.sum(np.sqrt(np.einsum("ij,ij->i", cr, cr)))) / 2.0
    V = float(np.sum(np.einsum("ij,ij->i", a, np.cross(b, c)))) / 6.0
    return A, V


def _each(X, family, name, fn, dims=(3,)):
    FM.check_mode(family)
    if FM.is_family(X):
        if family is None:
            FM.refuse(name)
        if family == "each":
            return [fn(r) for r in X]
        X = FM.union_all(X)
    if not isinstance(X, RunSet):
        raise TypeError("%s takes a RunSet or a RunFamily" % name)
    if X.ndim not in dims:
        raise ValueError("%s takes a %s region (got %d-D)"
                         % (name, " or ".join("%d-D" % d for d in dims), X.ndim))
    return fn(X)


def surface_area(X, *, family=None):
    """Area of the iso-surface (run coordinates); 0 for an empty region."""
    return _each(X, family, "surface_area", lambda r: _area_volume(r)[0])


def mesh_volume(X, *, family=None):
    """Volume enclosed by the iso-surface (run coordinates); 0 for an empty region."""
    return _each(X, family, "mesh_volume", lambda r: _area_volume(r)[1])


def _sph(X):
    A, V = _area_volume(X)
    return math.pi ** (1 / 3) * (6 * V) ** (2 / 3) / A if A > 0 else float("nan")


def sphericity(X, *, family=None):
    """``pi**(1/3) * (6 V)**(2/3) / A`` on the iso-surface: at most 1, about 0.94 on
    digital balls (see the module text); NaN for an empty region."""
    return _each(X, family, "sphericity", _sph)


# Cauchy-Crofton: for a direction ``u`` the volume swept between X and X moved by a short
# step ``v`` along ``u`` is ``integral |n . v| dA``, and the mean of ``|n . u|`` over the
# sphere is 1/2.  The 13 lattice directions of the 3x3x3 neighbourhood are averaged with
# the areas of their Voronoi cells on the sphere (axes, face diagonals, body diagonals;
# Ohser and Muecklich give the same values), so the mean over all plane orientations is
# exact and a ball converges to its area.
_CROFTON_W = (0.0915558, 0.0739612)
_CROFTON_W = _CROFTON_W + ((1.0 - 3 * _CROFTON_W[0] - 6 * _CROFTON_W[1]) / 4,)
_CROFTON_DIRS = [v for v in itertools.product((-1, 0, 1), repeat=3) if v > (0, 0, 0)]


def _crofton(X):
    Y = X.with_extent(None)
    tot = 0.0
    for v in _CROFTON_DIRS:
        k = sum(map(abs, v))
        swept = symmetric_difference(Y, translate(Y, v)).area()
        tot += _CROFTON_W[k - 1] * swept / math.sqrt(k)
    return 2.0 * tot


def surface_area_crofton(X, *, family=None):
    """Area by the Cauchy-Crofton formula on 13 lattice directions (run coordinates).

    For each direction ``v`` the volume of ``X`` symmetric-difference ``X`` moved by ``v``
    is measured exactly on the runs (so real endpoints count), divided by ``|v|`` and
    averaged with fixed weights; the result is ``2 *`` that mean.  Same input, same
    value.  Digital balls converge to ``4 pi r**2`` (within 0.2 % from radius 20); on a
    plane of one orientation the error lies between -7.3 % and +2.3 % (mean 0), so
    rotated cubes measure 1 % to 3 % low.  Parts thinner than two pixels are undercounted.
    It is not the default: :func:`surface_area` stays the iso-surface."""
    return _each(X, family, "surface_area_crofton", _crofton)


def _sph_crofton(X):
    A = _crofton(X)
    return math.pi ** (1 / 3) * (6 * X.area()) ** (2 / 3) / A if A > 0 else float("nan")


def sphericity_crofton(X, *, family=None):
    """``pi**(1/3) * (6 V)**(2/3) / A`` with ``A`` from :func:`surface_area_crofton` and
    ``V`` the exact volume of the runs: near 1 on digital balls, and it can exceed 1
    slightly because both are estimates of different kinds.  NaN for an empty region."""
    return _each(X, family, "sphericity_crofton", _sph_crofton)


# Mean breadth by the Crofton formula for planar sections: for a direction ``v`` the
# width of a convex body is the integral over the planes normal to ``v`` of the Euler
# number of the section, and the mean breadth is the mean width over all directions.
# The planes are the lattice planes ``v . p = c`` (spacing ``1 / |v|``) on the same 13
# directions and weights as above.  A section is taken with the adjacency that the
# 26-neighbourhood leaves in its plane: the 8-neighbourhood of a rectangular lattice
# (axis and face-diagonal normals; the solid is the union of closed cells) or the
# 6-neighbourhood of a triangular lattice (body-diagonal normals; vertices, edges and
# triangles).  Summed over all planes, each count is a volume of unions or intersections
# of ``X`` with copies moved within the plane, so real endpoints count as in
# ``surface_area_crofton``.
def _plane_basis(v):
    nb = [w for w in itertools.product((-1, 0, 1), repeat=3) if any(w) and np.dot(w, v) == 0]
    s = set(nb)

    def add(a, b, k=1):
        return tuple(x + k * y for x, y in zip(a, b))

    if len(nb) == 6:
        a, b = next((a, b) for a in nb for b in nb if add(a, b) in s and add(a, b, 2) not in s
                    and b != a and add(a, b) != (0, 0, 0))
        return False, a, b
    a, b = min(((a, b) for a in nb for b in nb if add(a, b) in s and add(a, b, -1) in s),
               key=lambda ab: (np.dot(ab[0], ab[0]) + np.dot(ab[1], ab[1]), ab))
    return True, a, b


_BREADTH = [(v, sum(map(abs, v))) + _plane_basis(v) for v in _CROFTON_DIRS]


def _section_euler(Y, square, a, b):
    """Sum over the planes spanned by ``a`` and ``b`` of the Euler numbers of the sections."""
    Ya, Yb, Yab = (translate(Y, tuple(-x for x in t))
                   for t in (a, b, tuple(x + y for x, y in zip(a, b))))
    if square:
        return (union(union(Y, Ya), union(Yb, Yab)).area() - union(Y, Ya).area()
                - union(Y, Yb).area() + Y.area())
    edges = intersection(Y, Ya).area() + intersection(Y, Yb).area() + intersection(Y, Yab).area()
    tris = (intersection(intersection(Y, Ya), Yab).area()
            + intersection(intersection(Y, Yb), Yab).area())
    return Y.area() - edges + tris


def _breadth(X):
    Y = X.with_extent(None)
    return sum(_CROFTON_W[k - 1] * _section_euler(Y, sq, a, b) / math.sqrt(k)
               for v, k, sq, a, b in _BREADTH)


def mean_breadth(X, *, family=None):
    """Mean breadth (the mean width over all directions) by the Crofton formula for
    planar sections on 13 lattice directions (run coordinates).

    For each direction the Euler numbers of the sections by the lattice planes are summed
    (26-neighbourhood, as :func:`euler_number`) and multiplied by the plane spacing; the
    13 widths are averaged with the weights of :func:`surface_area_crofton`.  Exact on
    the runs (real endpoints count), same input, same value, 0 for an empty region.
    Digital balls converge to ``2 r`` (within 0.6 % from radius 3, 0.3 % from radius 10).
    The planes pass through voxel centres, so a box of ``n`` voxels counts ``n`` along an
    axis and one plane spacing less along a diagonal; like the area, the error depends on
    the direction of the edges: a large box with edges along the axes measures about 7 %
    low, cubes of side 40 in random orientations from -4 % to +4 %.  Parts thinner than
    one voxel are undercounted.  The integrated mean curvature is ``2 pi`` times the mean
    breadth."""
    return _each(X, family, "mean_breadth", _breadth)


def _ivols(X):
    from .region import euler_number
    from .shape import _perimeter_one
    if X.ndim == 2:
        if not len(X):
            return (0.0, 0.0, 0.0)
        return (float(euler_number(X)), 0.5 * _perimeter_one(X), float(X.area()))
    if not len(X):
        return (0.0, 0.0, 0.0, 0.0)
    return (float(euler_number(X)), 2.0 * _breadth(X), 0.5 * _crofton(X), float(X.area()))


def intrinsic_volumes(X, *, family=None):
    """``(V0, V1, V2, V3)``: Euler number (26-neighbourhood), twice the mean breadth, half
    the Cauchy-Crofton area and the volume of the runs (run coordinates).  These are the
    Minkowski functionals up to constants: the area is ``2 V2``, the integrated mean
    curvature ``pi V1`` and the mean breadth ``V1 / 2``.  Zeros for an empty region.

    A 2-D region gives ``(V0, V1, V2)``: Euler number (8-neighbourhood), half the
    Cauchy-Crofton perimeter (:func:`realrun.shape.perimeter_crofton`) and the area."""
    return _each(X, family, "intrinsic_volumes", _ivols, dims=(2, 3))
