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
(see its docstring); the defaults above stay the iso-surface.
"""
from __future__ import annotations

import itertools
import math

import numpy as np

from . import _keys as K
from . import family as FM
from .runset import RunSet, symmetric_difference, translate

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


def _each(X, family, name, fn):
    FM.check_mode(family)
    if FM.is_family(X):
        if family is None:
            FM.refuse(name)
        if family == "each":
            return [fn(r) for r in X]
        X = FM.union_all(X)
    if not isinstance(X, RunSet):
        raise TypeError("%s takes a RunSet or a RunFamily" % name)
    if X.ndim != 3:
        raise ValueError("%s takes a 3-D region (got %d-D)" % (name, X.ndim))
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
